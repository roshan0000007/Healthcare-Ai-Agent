"""
Noise Cancellation Module
Removes background noise and isolates caller voice for cleaner transcription
Uses spectral subtraction and voice activity detection (VAD)
"""

import logging
import numpy as np
from typing import Tuple, Optional
from dataclasses import dataclass
import struct

logger = logging.getLogger(__name__)


@dataclass
class NoiseProfile:
    """Noise profile for spectral subtraction"""
    
    noise_spectrum: np.ndarray = None
    sample_rate: int = 16000
    fft_size: int = 512
    hop_length: int = 160
    num_frames: int = 0
    
    def __post_init__(self):
        if self.noise_spectrum is None:
            # Initialize with small values to avoid division by zero
            self.noise_spectrum = np.ones(self.fft_size // 2 + 1) * 0.001


class NoiseGate:
    """Simple noise gate - mutes audio below threshold"""
    
    def __init__(self, threshold: float = 0.02, attack_ms: float = 10, release_ms: float = 100):
        """Initialize noise gate
        
        Args:
            threshold: Gate threshold (0-1)
            attack_ms: Attack time in milliseconds
            release_ms: Release time in milliseconds
        """
        self.threshold = threshold
        self.attack_ms = attack_ms
        self.release_ms = release_ms
        self.gate_state = 0.0  # 0 = open, 1 = closed
        
        logger.info(f"[NoiseGate] Initialized: threshold={threshold}, attack={attack_ms}ms, release={release_ms}ms")
    
    def process(self, audio_data: bytes, sample_rate: int = 16000) -> bytes:
        """Apply noise gate to audio
        
        Args:
            audio_data: Audio bytes (PCM 16-bit)
            sample_rate: Sample rate in Hz
        
        Returns:
            Gate audio as bytes
        """
        try:
            # Convert bytes to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32)
            
            if len(audio_array) == 0:
                return audio_data
            
            # Normalize to -1 to 1
            audio_array = audio_array / 32768.0
            
            # Calculate RMS for gate decision
            rms = np.sqrt(np.mean(audio_array ** 2))
            
            # Update gate state
            if rms > self.threshold:
                # Open gate
                target_state = 1.0
            else:
                # Close gate
                target_state = 0.0
            
            # Smooth state change
            attack_coef = 2.0 / (1.0 + (self.attack_ms / 1000.0 * sample_rate) / 512)
            release_coef = 2.0 / (1.0 + (self.release_ms / 1000.0 * sample_rate) / 512)
            
            if target_state > self.gate_state:
                self.gate_state += attack_coef * (target_state - self.gate_state)
            else:
                self.gate_state += release_coef * (target_state - self.gate_state)
            
            # Apply gate
            gated_audio = audio_array * self.gate_state
            
            # Convert back to int16
            gated_audio = np.clip(gated_audio * 32768, -32768, 32767).astype(np.int16)
            
            return gated_audio.tobytes()
        
        except Exception as e:
            logger.error(f"[NoiseGate] Error processing audio: {e}")
            return audio_data


class SpectralSubtraction:
    """Spectral subtraction for noise reduction"""
    
    def __init__(self, fft_size: int = 512, hop_length: int = 160, noise_factor: float = 0.8):
        """Initialize spectral subtraction
        
        Args:
            fft_size: FFT size
            hop_length: Hop length for STFT
            noise_factor: Noise over-subtraction factor (higher = more aggressive)
        """
        self.fft_size = fft_size
        self.hop_length = hop_length
        self.noise_factor = noise_factor
        self.noise_profile = NoiseProfile(fft_size=fft_size, hop_length=hop_length)
        
        logger.info(f"[SpectralSubtraction] Initialized: fft_size={fft_size}, hop={hop_length}, noise_factor={noise_factor}")
    
    def _create_window(self, size: int) -> np.ndarray:
        """Create Hann window
        
        Args:
            size: Window size
        
        Returns:
            Window array
        """
        return np.hanning(size)
    
    def _compute_stft(self, audio_array: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Compute Short-Time Fourier Transform
        
        Args:
            audio_array: Audio samples
        
        Returns:
            Magnitude and phase arrays
        """
        # Ensure audio is float32
        audio_array = audio_array.astype(np.float32)
        
        # Pad audio
        pad_len = self.fft_size // 2
        audio_array = np.pad(audio_array, (pad_len, pad_len), mode='reflect')
        
        # Create window
        window = self._create_window(self.fft_size)
        
        # Compute STFT
        num_frames = (len(audio_array) - self.fft_size) // self.hop_length + 1
        magnitude = np.zeros((num_frames, self.fft_size // 2 + 1))
        phase = np.zeros((num_frames, self.fft_size // 2 + 1))
        
        for i in range(num_frames):
            # Extract frame
            start = i * self.hop_length
            frame = audio_array[start:start + self.fft_size]
            
            if len(frame) < self.fft_size:
                frame = np.pad(frame, (0, self.fft_size - len(frame)), mode='constant')
            
            # Apply window
            windowed_frame = frame * window
            
            # Compute FFT
            spectrum = np.fft.rfft(windowed_frame)
            
            # Store magnitude and phase
            magnitude[i, :] = np.abs(spectrum)
            phase[i, :] = np.angle(spectrum)
        
        return magnitude, phase
    
    def _inverse_stft(self, magnitude: np.ndarray, phase: np.ndarray) -> np.ndarray:
        """Inverse STFT
        
        Args:
            magnitude: Magnitude spectrogram
            phase: Phase spectrogram
        
        Returns:
            Audio samples
        """
        # Create window
        window = self._create_window(self.fft_size)
        
        # Reconstruct audio
        num_frames = magnitude.shape[0]
        audio_len = (num_frames - 1) * self.hop_length + self.fft_size
        audio_array = np.zeros(audio_len)
        window_sum = np.zeros(audio_len)
        
        for i in range(num_frames):
            # Reconstruct spectrum
            spectrum = magnitude[i, :] * np.exp(1j * phase[i, :])
            
            # Inverse FFT
            frame = np.fft.irfft(spectrum)
            
            # Apply window
            windowed_frame = frame * window
            
            # Add to output (overlap-add)
            start = i * self.hop_length
            audio_array[start:start + self.fft_size] += windowed_frame
            window_sum[start:start + self.fft_size] += window ** 2
        
        # Normalize by window sum
        audio_array = audio_array / (window_sum + 1e-8)
        
        # Remove padding
        pad_len = self.fft_size // 2
        audio_array = audio_array[pad_len:-pad_len]
        
        return audio_array
    
    def update_noise_profile(self, audio_data: bytes, sample_rate: int = 16000, num_frames: int = 50):
        """Update noise profile from audio (assumes audio is noise)
        
        Args:
            audio_data: Noise audio bytes (PCM 16-bit)
            sample_rate: Sample rate in Hz
            num_frames: Number of frames to average
        """
        try:
            # Convert to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Compute STFT
            magnitude, _ = self._compute_stft(audio_array)
            
            # Average magnitude spectrum (noise profile)
            if magnitude.shape[0] > 0:
                self.noise_profile.noise_spectrum = np.mean(magnitude[:min(num_frames, magnitude.shape[0])], axis=0)
                self.noise_profile.num_frames = magnitude.shape[0]
                
                logger.info(f"[SpectralSubtraction] Updated noise profile from {magnitude.shape[0]} frames")
        
        except Exception as e:
            logger.error(f"[SpectralSubtraction] Error updating noise profile: {e}")
    
    def process(self, audio_data: bytes, sample_rate: int = 16000) -> bytes:
        """Apply spectral subtraction to audio
        
        Args:
            audio_data: Audio bytes (PCM 16-bit)
            sample_rate: Sample rate in Hz
        
        Returns:
            Denoised audio as bytes
        """
        try:
            if not audio_data or len(audio_data) < self.fft_size * 2:
                return audio_data
            
            # Convert to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Compute STFT
            magnitude, phase = self._compute_stft(audio_array)
            
            # Spectral subtraction
            # Subtract noise spectrum from signal spectrum
            denoised_magnitude = magnitude - self.noise_factor * self.noise_profile.noise_spectrum
            
            # Clip to prevent negative values
            denoised_magnitude = np.maximum(denoised_magnitude, 0.1 * magnitude)
            
            # Inverse STFT
            denoised_audio = self._inverse_stft(denoised_magnitude, phase)
            
            # Convert back to int16
            denoised_audio = np.clip(denoised_audio * 32768, -32768, 32767).astype(np.int16)
            
            return denoised_audio.tobytes()
        
        except Exception as e:
            logger.error(f"[SpectralSubtraction] Error processing audio: {e}")
            return audio_data


class VoiceActivityDetection:
    """Voice Activity Detection (VAD) - detects speech vs silence"""
    
    def __init__(self, 
                 energy_threshold: float = 0.00001,  # 🔥 ULTRA-LOWERED: 0.0001 → 0.00001 (100x lower!)
                 zcr_threshold: float = 0.01,        # 🔥 ULTRA-LOWERED: 0.05 → 0.01 (5x lower!)
                 frame_size: int = 512):
        """Initialize VAD
        
        Args:
            energy_threshold: Energy threshold for speech detection (LOWERED - too aggressive before)
            zcr_threshold: Zero-crossing rate threshold (LOWERED - too conservative before)
            frame_size: Frame size for analysis
        """
        self.energy_threshold = energy_threshold
        self.zcr_threshold = zcr_threshold
        self.frame_size = frame_size
        
        logger.info(f"[VAD] Initialized: energy_thresh={energy_threshold} (LOWERED for sensitivity), zcr_thresh={zcr_threshold}")
    
    def _compute_energy(self, frame: np.ndarray) -> float:
        """Compute frame energy
        
        Args:
            frame: Audio frame
        
        Returns:
            Energy value
        """
        return np.sum(frame ** 2) / len(frame)
    
    def _compute_zcr(self, frame: np.ndarray) -> float:
        """Compute zero-crossing rate
        
        Args:
            frame: Audio frame
        
        Returns:
            ZCR value
        """
        sign_changes = np.sum(np.abs(np.diff(np.sign(frame)))) / 2
        return sign_changes / len(frame)
    
    def detect(self, audio_data: bytes, sample_rate: int = 16000) -> Tuple[bool, float]:
        """Detect voice activity in audio
        
        Args:
            audio_data: Audio bytes (PCM 16-bit)
            sample_rate: Sample rate in Hz
        
        Returns:
            Tuple of (is_speech: bool, confidence: float)
        """
        try:
            if not audio_data or len(audio_data) < self.frame_size * 2:
                return False, 0.0
            
            # Convert to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Analyze frames
            num_speech_frames = 0
            total_frames = 0
            
            for i in range(0, len(audio_array) - self.frame_size, self.frame_size // 2):
                frame = audio_array[i:i + self.frame_size]
                
                if len(frame) < self.frame_size:
                    continue
                
                # Compute features
                energy = self._compute_energy(frame)
                zcr = self._compute_zcr(frame)
                
                # 🔥 FIXED: More lenient speech detection
                # Speech can have varying energy/ZCR - check if EITHER metric suggests speech
                # Original: (energy > 0.02) OR (zcr > 0.05) - too strict
                # New: (energy > 0.0001) OR (zcr > 0.025) - catches quiet speech
                is_speech = (energy > self.energy_threshold) or (zcr > self.zcr_threshold * 0.5)
                
                if is_speech:
                    num_speech_frames += 1
                
                total_frames += 1
            
            # Calculate confidence
            confidence = num_speech_frames / total_frames if total_frames > 0 else 0.0
            
            # Determine if audio contains speech
            # 🔥 ULTRA-LOWERED: 0.1 → 0.01 (10% → 1% of frames need speech - catch ANY voice activity!)
            is_speech = confidence > 0.01  
            
            logger.debug(f"[VAD] Detection: is_speech={is_speech}, confidence={confidence:.2f}, speech_frames={num_speech_frames}/{total_frames}")
            
            return is_speech, confidence
        
        except Exception as e:
            logger.error(f"[VAD] Error detecting voice activity: {e}")
            return False, 0.0


class SilenceRemover:
    """🔥 FIX #2: Removes leading and trailing silence from audio"""
    
    def __init__(self, threshold: float = 0.02, frame_size: int = 512):
        """Initialize silence remover
        
        Args:
            threshold: RMS threshold for silence (0-1)
            frame_size: Frame size for analysis
        """
        self.threshold = threshold
        self.frame_size = frame_size
        logger.info(f"[SilenceRemover] Initialized: threshold={threshold}, frame_size={frame_size}")
    
    def remove_silence(self, audio_data: bytes, sample_rate: int = 8000) -> Tuple[bytes, dict]:
        """Remove leading and trailing silence from audio
        
        Args:
            audio_data: Audio bytes (PCM 16-bit)
            sample_rate: Sample rate in Hz
        
        Returns:
            Tuple of (audio without silence, stats dict)
        """
        try:
            if not audio_data or len(audio_data) < self.frame_size * 2:
                return audio_data, {'silence_removed': 0, 'original_size': len(audio_data), 'final_size': len(audio_data)}
            
            # Convert to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Identify silent frames (RMS < threshold)
            silent_frames = []
            for i in range(0, len(audio_array) - self.frame_size, self.frame_size // 2):
                frame = audio_array[i:i + self.frame_size]
                if len(frame) < self.frame_size:
                    continue
                
                rms = np.sqrt(np.mean(frame ** 2))
                is_silent = rms < self.threshold
                silent_frames.append(is_silent)
            
            if not silent_frames:
                return audio_data, {'silence_removed': 0, 'original_size': len(audio_data), 'final_size': len(audio_data)}
            
            # Find first and last speech frame
            first_speech_idx = 0
            last_speech_idx = len(silent_frames) - 1
            
            for i, is_silent in enumerate(silent_frames):
                if not is_silent:
                    first_speech_idx = i
                    break
            
            for i in range(len(silent_frames) - 1, -1, -1):
                if not silent_frames[i]:
                    last_speech_idx = i
                    break
            
            # Calculate sample positions
            first_sample = max(0, first_speech_idx * (self.frame_size // 2))
            last_sample = min(len(audio_array), (last_speech_idx + 1) * (self.frame_size // 2) + self.frame_size)
            
            # Extract speech portion
            speech_array = audio_array[first_sample:last_sample]
            
            # Convert back to int16
            speech_audio = np.clip(speech_array * 32768, -32768, 32767).astype(np.int16)
            silence_removed = len(audio_array) - len(speech_array)
            
            stats = {
                'silence_removed': silence_removed,
                'original_size': len(audio_array),
                'final_size': len(speech_array),
                'first_speech_frame': first_speech_idx,
                'last_speech_frame': last_speech_idx
            }
            
            logger.debug(f"[SilenceRemover] Removed {silence_removed} silent samples (kept {len(speech_array)})")
            
            return speech_audio.tobytes(), stats
        
        except Exception as e:
            logger.error(f"[SilenceRemover] Error removing silence: {e}")
            return audio_data, {'error': str(e), 'original_size': len(audio_data)}


class NoiseCancellationPipeline:
    """Complete noise cancellation pipeline"""
    
    def __init__(self, 
                 enable_gate: bool = True,
                 enable_spectral: bool = True,
                 enable_vad: bool = True,
                 noise_factor: float = 0.8,
                 enable_silence_removal: bool = True):
        """Initialize noise cancellation pipeline
        
        Args:
            enable_gate: Enable noise gate
            enable_spectral: Enable spectral subtraction
            enable_vad: Enable voice activity detection
            noise_factor: Noise over-subtraction factor
            enable_silence_removal: Enable leading/trailing silence removal
        """
        self.enable_gate = enable_gate
        self.enable_spectral = enable_spectral
        self.enable_vad = enable_vad
        self.enable_silence_removal = enable_silence_removal
        
        self.noise_gate = NoiseGate() if enable_gate else None
        self.spectral_subtraction = SpectralSubtraction(noise_factor=noise_factor) if enable_spectral else None
        self.vad = VoiceActivityDetection() if enable_vad else None
        self.silence_remover = SilenceRemover() if enable_silence_removal else None
        
        logger.info(f"[NoiseCancellationPipeline] Initialized:")
        logger.info(f"  Gate: {enable_gate}")
        logger.info(f"  Spectral: {enable_spectral}")
        logger.info(f"  VAD: {enable_vad}")
        logger.info(f"  Silence removal: {enable_silence_removal}")
    
    def update_noise_profile(self, audio_data: bytes, sample_rate: int = 16000):
        """Update noise profile from audio
        
        Args:
            audio_data: Noise audio bytes
            sample_rate: Sample rate in Hz
        """
        if self.spectral_subtraction:
            self.spectral_subtraction.update_noise_profile(audio_data, sample_rate)
            logger.info("[NoiseCancellationPipeline] Noise profile updated")
    
    def process(self, audio_data: bytes, sample_rate: int = 8000) -> Tuple[bytes, dict]:
        """Process audio through noise cancellation pipeline
        
        🔥 CRITICAL FIX: Default sample_rate changed from 16000 to 8000
        - RTP input arrives at 8kHz (from µ-law decoded frames)
        - Noise filters must work at 8kHz for correct spectral processing
        - After noise cancellation, resampling to 16kHz happens in STT processor
        
        🔥 FIX #2: Added silence removal to prevent sending silent utterances to Sarvam
        
        Args:
            audio_data: Audio bytes (PCM 16-bit)
            sample_rate: Sample rate in Hz (default 8000 for telephony input)
        
        Returns:
            Tuple of (processed audio bytes, stats dict)
        """
        try:
            stats = {
                'original_size': len(audio_data),
                'has_speech': True,
                'vad_confidence': 1.0,
                'sample_rate': sample_rate,  # Log the sample rate being used
                'rejection_reason': None,
            }
            
            if not audio_data:
                stats['has_speech'] = False
                stats['rejection_reason'] = 'Empty audio'
                logger.warning(f"[NoiseCancellationPipeline] ⚠️ No audio data received")
                return audio_data, stats
            
            processed_audio = audio_data
            
            logger.info(f"[NoiseCancellationPipeline] 🎙️ Processing {len(audio_data)} bytes @ {sample_rate}Hz")
            
            # Step 1: Noise Gate (remove very quiet audio)
            if self.noise_gate:
                processed_audio = self.noise_gate.process(processed_audio, sample_rate)
                logger.debug(f"[NoiseCancellationPipeline] ✅ Applied noise gate @ {sample_rate}Hz")
            
            # Step 2: Spectral Subtraction (remove noise spectrum)
            if self.spectral_subtraction:
                processed_audio = self.spectral_subtraction.process(processed_audio, sample_rate)
                logger.debug(f"[NoiseCancellationPipeline] ✅ Applied spectral subtraction @ {sample_rate}Hz")
            
            # Step 3: Remove leading/trailing silence (FIX #2)
            if self.silence_remover:
                processed_audio, silence_stats = self.silence_remover.remove_silence(processed_audio, sample_rate)
                stats['silence_removed'] = silence_stats.get('silence_removed', 0)
                logger.debug(f"[NoiseCancellationPipeline] ✅ Removed leading/trailing silence: {silence_stats.get('silence_removed', 0)} samples")
            
            # Step 4: Voice Activity Detection (verify speech present)
            if self.vad:
                has_speech, vad_confidence = self.vad.detect(processed_audio, sample_rate)
                stats['has_speech'] = has_speech
                stats['vad_confidence'] = vad_confidence
                
                if not has_speech:
                    stats['rejection_reason'] = f'No speech detected (VAD confidence: {vad_confidence:.2f})'
                    logger.warning(f"[NoiseCancellationPipeline] ⚠️ No speech detected @ {sample_rate}Hz (confidence: {vad_confidence:.2f})")
                    # Return empty signal - will be caught by STT processor
            
            # Step 5: Check if audio is too short (less than ~200ms of actual content)
            min_audio_samples = int(sample_rate * 0.2)  # 200ms @ given sample rate
            audio_array = np.frombuffer(processed_audio, dtype=np.int16)
            if len(audio_array) < min_audio_samples:
                stats['rejection_reason'] = f'Audio too short: {len(audio_array)} samples < {min_audio_samples} samples (200ms)'
                logger.warning(f"[NoiseCancellationPipeline] ⚠️ Audio too short: {len(audio_array)} samples (< {min_audio_samples} for 200ms @ {sample_rate}Hz)")
            
            stats['processed_size'] = len(processed_audio)
            stats['compression_ratio'] = stats['processed_size'] / stats['original_size'] if stats['original_size'] > 0 else 1.0
            
            logger.info(f"[NoiseCancellationPipeline] ✅ Processing complete @ {sample_rate}Hz:")
            logger.info(f"[NoiseCancellationPipeline]    Input: {stats['original_size']} bytes")
            logger.info(f"[NoiseCancellationPipeline]    Output: {stats['processed_size']} bytes")
            logger.info(f"[NoiseCancellationPipeline]    Has speech: {stats['has_speech']}")
            logger.info(f"[NoiseCancellationPipeline]    VAD confidence: {stats['vad_confidence']:.2f}")
            if stats['rejection_reason']:
                logger.info(f"[NoiseCancellationPipeline]    ⚠️ Rejection reason: {stats['rejection_reason']}")
            
            return processed_audio, stats
        
        except Exception as e:
            logger.error(f"[NoiseCancellationPipeline] Error processing audio: {e}", exc_info=True)
            return audio_data, {'error': str(e), 'rejection_reason': f'Exception: {str(e)}'}


# Global instance
_noise_cancellation_pipeline: Optional[NoiseCancellationPipeline] = None


def get_noise_cancellation_pipeline(
    enable_gate: bool = True,
    enable_spectral: bool = True,
    enable_vad: bool = True,
    enable_silence_removal: bool = True,
    noise_factor: float = 0.8
) -> NoiseCancellationPipeline:
    """Get global noise cancellation pipeline instance
    
    Args:
        enable_gate: Enable noise gate
        enable_spectral: Enable spectral subtraction
        enable_vad: Enable voice activity detection
        enable_silence_removal: Enable leading/trailing silence removal (FIX #2)
        noise_factor: Noise over-subtraction factor
    
    Returns:
        NoiseCancellationPipeline instance
    """
    global _noise_cancellation_pipeline
    
    if _noise_cancellation_pipeline is None:
        _noise_cancellation_pipeline = NoiseCancellationPipeline(
            enable_gate=enable_gate,
            enable_spectral=enable_spectral,
            enable_vad=enable_vad,
            enable_silence_removal=enable_silence_removal,
            noise_factor=noise_factor
        )
    
    return _noise_cancellation_pipeline


def init_noise_cancellation_pipeline(
    enable_gate: bool = True,
    enable_spectral: bool = True,
    enable_vad: bool = True,
    enable_silence_removal: bool = True,
    noise_factor: float = 0.8
) -> NoiseCancellationPipeline:
    """Initialize global noise cancellation pipeline
    
    Args:
        enable_gate: Enable noise gate
        enable_spectral: Enable spectral subtraction
        enable_vad: Enable voice activity detection
        enable_silence_removal: Enable leading/trailing silence removal (FIX #2)
        noise_factor: Noise over-subtraction factor
    
    Returns:
        NoiseCancellationPipeline instance
    """
    global _noise_cancellation_pipeline
    
    _noise_cancellation_pipeline = NoiseCancellationPipeline(
        enable_gate=enable_gate,
        enable_spectral=enable_spectral,
        enable_vad=enable_vad,
        enable_silence_removal=enable_silence_removal,
        noise_factor=noise_factor
    )
    
    return _noise_cancellation_pipeline
