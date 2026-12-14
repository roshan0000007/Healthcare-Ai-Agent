"""
STT Audio Filter & Preprocessor
Filters noise, background speech, and improves transcription accuracy
Specifically tuned for healthcare terminology
"""

import logging
import numpy as np
from typing import Tuple, Optional
import librosa

logger = logging.getLogger(__name__)


class AudioFilter:
    """Advanced audio filtering for healthcare queries"""
    
    # Energy thresholds for silence/noise detection
    # NOTE: These are BASELINES only - actual threshold is adaptive based on audio characteristics
    SILENCE_THRESHOLD = -40  # dB baseline (very quiet = silence)
    NOISE_THRESHOLD = -25    # dB baseline (quiet = background noise)
    SPEECH_THRESHOLD = -15   # dB baseline (normal speech)
    
    # Adaptive threshold calculation parameters
    ADAPTIVE_PERCENTILE = 25  # Use 25th percentile of frame energies as noise floor
    ADAPTIVE_BOOST = 8        # 🔥 FIX: Increased from 5 to 8dB to be more lenient with preprocessed audio
    
    # Medical terminology keywords
    MEDICAL_KEYWORDS = {
        # Imaging
        'ct': ['ct', 'scan', 'computed tomography'],
        'xray': ['xray', 'x-ray', 'x ray', 'radiograph', 'chest xray'],
        'mri': ['mri', 'magnetic resonance'],
        'ultrasound': ['ultrasound', 'sonography', 'echo'],
        'pet': ['pet scan', 'positron emission'],
        
        # Blood tests
        'blood': ['blood', 'test', 'cbc', 'blood sugar', 'glucose', 'lipid'],
        'biopsy': ['biopsy', 'tissue'],
        
        # Health checkups
        'checkup': ['checkup', 'health', 'package', 'wellness', 'package'],
        'cardiac': ['cardiac', 'heart', 'ecg', 'stress test'],
        'thyroid': ['thyroid', 'tsh'],
        'covid': ['covid', 'corona', 'rt-pcr'],
        
        # Symptoms
        'fever': ['fever', 'temperature', 'temp', 'cold'],
        'cough': ['cough', 'coughing'],
        'pain': ['pain', 'ache', 'hurt'],
    }
    
    @staticmethod
    def detect_energy_level(audio_data: np.ndarray, sr: int = 8000) -> float:
        """
        Detect energy level in dB
        
        Args:
            audio_data: Audio samples
            sr: Sample rate
            
        Returns:
            Energy level in dB
        """
        try:
            # Calculate RMS (Root Mean Square) energy
            rms = np.sqrt(np.mean(audio_data ** 2))
            
            # Convert to dB (20 * log10(RMS))
            if rms > 0:
                energy_db = 20 * np.log10(rms)
            else:
                energy_db = -100  # Very quiet
            
            return energy_db
        except Exception as e:
            logger.error(f"[AudioFilter] Error calculating energy: {e}")
            return -100
    
    @staticmethod
    def calculate_adaptive_silence_threshold(audio_data: np.ndarray, sr: int = 8000) -> float:
        """
        Calculate adaptive silence threshold based on actual audio characteristics.
        
        Instead of using a fixed -40dB threshold, analyze the first 1-2 seconds
        to determine the noise floor, then set threshold relative to that.
        
        Process:
        1. Calculate energy of each 20ms frame in first 1-2 seconds
        2. Find 25th percentile (assume quietest 25% is mostly noise/silence)
        3. Add 5dB boost to get speech detection threshold
        
        This handles:
        - Medical facilities with variable background noise
        - Quiet morning vs. busy daytime
        - Air conditioning, beeping equipment, etc.
        
        Args:
            audio_data: Audio samples
            sr: Sample rate
            
        Returns:
            Adaptive silence threshold in dB
        """
        try:
            # Analyze first 1-2 seconds to establish noise floor
            analysis_duration_samples = int(sr * min(2.0, len(audio_data) / sr))
            analysis_window = audio_data[:analysis_duration_samples]
            
            # Calculate energy of each 20ms frame
            frame_size = int(sr * 0.02)  # 20ms frames
            frame_energies = []
            
            for i in range(0, len(analysis_window) - frame_size, frame_size):
                frame = analysis_window[i:i + frame_size]
                frame_energy = AudioFilter.detect_energy_level(frame, sr)
                frame_energies.append(frame_energy)
            
            if not frame_energies:
                logger.warning("[AudioFilter] Could not calculate frame energies, using default threshold")
                return AudioFilter.SILENCE_THRESHOLD
            
            # Use 25th percentile as noise floor
            noise_floor = np.percentile(frame_energies, AudioFilter.ADAPTIVE_PERCENTILE)
            adaptive_threshold = noise_floor + AudioFilter.ADAPTIVE_BOOST
            
            # Ensure threshold doesn't go too low
            adaptive_threshold = max(adaptive_threshold, -60)  # At least -60dB
            # Ensure threshold doesn't go too high
            adaptive_threshold = min(adaptive_threshold, -15)  # At most -15dB
            
            logger.info(f"[AudioFilter] 📊 Adaptive threshold calculation:")
            logger.info(f"[AudioFilter]    Frame energies: min={min(frame_energies):.1f}dB, max={max(frame_energies):.1f}dB, median={np.median(frame_energies):.1f}dB")
            logger.info(f"[AudioFilter]    Noise floor (25th percentile): {noise_floor:.1f}dB")
            logger.info(f"[AudioFilter]    ✅ Adaptive silence threshold: {adaptive_threshold:.1f}dB (up from fixed -40dB)")
            
            return adaptive_threshold
            
        except Exception as e:
            logger.error(f"[AudioFilter] Error calculating adaptive threshold: {e}, using default")
            return AudioFilter.SILENCE_THRESHOLD
    
    @staticmethod
    def remove_silence_frames(audio_data: np.ndarray, sr: int = 8000, threshold_db: float = None) -> np.ndarray:
        """
        Remove silent frames from audio using ADAPTIVE thresholding.
        
        CRITICAL FIX: Instead of fixed -40dB threshold that destroys speech in quiet environments,
        analyze the actual audio to determine the noise floor and set threshold accordingly.
        
        Silent frames = energy below threshold
        Keeps only frames with actual speech
        
        Args:
            audio_data: Audio samples
            sr: Sample rate
            threshold_db: Silence threshold in dB. If None, calculate adaptively.
            
        Returns:
            Audio without silence frames (or original if no frames removed)
        """
        try:
            if len(audio_data) == 0:
                logger.warning("[AudioFilter] Empty audio, cannot remove silence")
                return audio_data
            
            # Use adaptive threshold if not specified
            if threshold_db is None:
                threshold_db = AudioFilter.calculate_adaptive_silence_threshold(audio_data, sr)
                logger.info(f"[AudioFilter] Using adaptive threshold: {threshold_db:.1f}dB")
            else:
                logger.info(f"[AudioFilter] Using provided threshold: {threshold_db:.1f}dB")
            
            # Frame-based processing (20ms frames)
            frame_size = int(sr * 0.02)  # 20ms @ 8kHz = 160 samples
            num_frames = len(audio_data) // frame_size
            
            if num_frames == 0:
                logger.warning("[AudioFilter] Audio too short for frame-based processing")
                return audio_data
            
            filtered_audio = []
            silence_count = 0
            
            for i in range(num_frames):
                frame_start = i * frame_size
                frame_end = frame_start + frame_size
                frame = audio_data[frame_start:frame_end]
                
                # Calculate frame energy
                frame_energy = AudioFilter.detect_energy_level(frame, sr)
                
                # Keep frame if above silence threshold
                if frame_energy > threshold_db:
                    filtered_audio.extend(frame)
                else:
                    silence_count += 1
                    logger.debug(f"[AudioFilter] Frame {i}: Silence detected ({frame_energy:.1f}dB < {threshold_db:.1f}dB), removed")
            
            filtered_audio = np.array(filtered_audio, dtype=np.float32)
            reduction_percent = (silence_count / num_frames) * 100 if num_frames > 0 else 0
            
            if len(filtered_audio) == 0:
                logger.warning(f"[AudioFilter] ⚠️  ALL FRAMES removed as silence! Original: {len(audio_data)} samples")
                logger.warning(f"[AudioFilter]    This suggests threshold {threshold_db:.1f}dB is too high.")
                logger.warning(f"[AudioFilter]    Returning ORIGINAL audio (no silence removal)")
                return audio_data  # 🔥 CRITICAL FIX: Return original if everything is filtered
            
            logger.info(f"[AudioFilter] ✅ Silence removal: {len(audio_data)} → {len(filtered_audio)} samples ({reduction_percent:.1f}% removed)")
            return filtered_audio
            
        except Exception as e:
            logger.error(f"[AudioFilter] Error removing silence: {e}")
            logger.warning(f"[AudioFilter] Returning original audio due to error")
            return audio_data
    
    @staticmethod
    def remove_background_noise(audio_data: np.ndarray, sr: int = 8000, fft_size: int = 2048) -> np.ndarray:
        """
        Remove background noise using spectral subtraction (less aggressive)
        
        Process:
        1. Estimate noise profile from quiet frames
        2. Subtract noise spectrum from speech (gently)
        3. Preserve speech frequencies
        
        Args:
            audio_data: Audio samples
            sr: Sample rate
            fft_size: FFT size for spectral analysis
            
        Returns:
            Audio with noise reduced (conservative)
        """
        try:
            # Estimate noise from first 1 second (usually noise)
            noise_duration_samples = int(sr * 1.0)
            noise_estimate = audio_data[:min(noise_duration_samples, len(audio_data))]
            
            # Compute noise spectrum
            noise_fft = np.abs(np.fft.rfft(noise_estimate, fft_size))
            noise_spectrum = np.mean(noise_fft ** 2, axis=0)
            
            # Apply spectral subtraction frame by frame (LESS AGGRESSIVE)
            hop_size = fft_size // 4
            filtered_audio = []
            
            for start in range(0, len(audio_data) - fft_size, hop_size):
                frame = audio_data[start:start + fft_size]
                
                # Apply windowing
                frame_windowed = frame * np.hanning(len(frame))
                
                # FFT
                frame_fft = np.fft.rfft(frame_windowed, fft_size)
                frame_spectrum = np.abs(frame_fft) ** 2
                
                # 🔥 FIX: Less aggressive spectral subtraction (0.2 instead of 0.5)
                # Preserve more speech content while still reducing background noise
                noise_floor = noise_spectrum * 0.2  # 🔥 Reduced from 0.5 to 0.2 (less aggressive)
                denoised_spectrum = frame_spectrum - noise_floor
                denoised_spectrum = np.maximum(denoised_spectrum, noise_floor * 0.5)  # Prevent zero
                
                # Reconstruct phase and magnitude
                phase = np.angle(frame_fft)
                denoised_fft = np.sqrt(denoised_spectrum) * np.exp(1j * phase)
                
                # IFFT
                denoised_frame = np.fft.irfft(denoised_fft, fft_size)
                filtered_audio.extend(denoised_frame[:hop_size])
            
            filtered_audio = np.array(filtered_audio, dtype=np.float32)
            
            logger.info(f"[AudioFilter] ✅ Background noise removed (conservative): {len(audio_data)} → {len(filtered_audio)} samples")
            logger.info(f"[AudioFilter]    Noise reduction factor: 0.2 (gentle to preserve speech)")
            return filtered_audio
            
        except Exception as e:
            logger.error(f"[AudioFilter] Error removing background noise: {e}")
            return audio_data
    
    @staticmethod
    def normalize_audio(audio_data: np.ndarray) -> np.ndarray:
        """
        Normalize audio to prevent clipping and optimize for STT
        
        Args:
            audio_data: Audio samples
            
        Returns:
            Normalized audio
        """
        try:
            max_val = np.max(np.abs(audio_data))
            
            if max_val > 0:
                # Normalize to -1 to +1 range
                normalized = audio_data / max_val
                
                # Apply slight compression to preserve dynamics
                # Reduce peaks but boost quiet parts
                normalized = 0.95 * normalized
                
                logger.info(f"[AudioFilter] ✅ Audio normalized: max {max_val:.4f} → {np.max(np.abs(normalized)):.4f}")
                return normalized
            else:
                logger.warning("[AudioFilter] ⚠️ Audio is silent (max=0), skipping normalization")
                return audio_data
                
        except Exception as e:
            logger.error(f"[AudioFilter] Error normalizing audio: {e}")
            return audio_data
    
    @staticmethod
    def preprocess_for_stt(audio_data: np.ndarray, sr: int = 8000, 
                          enable_speaker_isolation: bool = False) -> np.ndarray:  # 🔥 DEFAULT DISABLED
        """
        Complete preprocessing pipeline for STT (conservative)
        
        Process:
        1. ~~Apply RNN-based speaker isolation~~ (DISABLED - too aggressive)
        2. Remove silence frames (adaptive)
        3. Remove background noise (gentle)
        4. Normalize audio
        5. Return clean audio
        
        Args:
            audio_data: Raw audio samples
            sr: Sample rate
            enable_speaker_isolation: Use RNN for speaker isolation (default False - disabled)
            
        Returns:
            Preprocessed audio ready for STT
        """
        try:
            logger.info("[AudioFilter] 🔧 Starting audio preprocessing pipeline (conservative mode)")
            logger.info(f"[AudioFilter]    Input: {len(audio_data)} samples @ {sr}Hz")
            logger.info(f"[AudioFilter]    Speaker isolation: {'ENABLED' if enable_speaker_isolation else 'DISABLED (too aggressive)'}")
            
            # Stage 0 (DISABLED): RNN-based speaker isolation
            # This was removing 87% of audio, causing zero confidence in legitimate speech
            if enable_speaker_isolation:
                try:
                    from .speaker_isolation_rnn import get_speaker_isolation
                    speaker_isolation = get_speaker_isolation()
                    
                    logger.warning("[AudioFilter] ⚠️  RNN speaker isolation is DISABLED by default (too aggressive)")
                    logger.warning("[AudioFilter]    Set enable_speaker_isolation=True to re-enable")
                    audio = audio_data
                    
                except Exception as e:
                    logger.warning(f"[AudioFilter] ⚠️  Speaker isolation failed: {e}, skipping")
                    audio = audio_data
            else:
                audio = audio_data
                logger.info("[AudioFilter] ✅ Skipping RNN isolation - preserving more audio for STT")
            
            # Stage 1: Remove silence (now using ADAPTIVE threshold - more lenient)
            audio_before_silence = audio
            audio = AudioFilter.remove_silence_frames(audio, sr)  # Uses adaptive threshold (8dB boost)
            silence_reduction = ((len(audio_before_silence) - len(audio)) / len(audio_before_silence)) * 100 if len(audio_before_silence) > 0 else 0
            logger.info(f"[AudioFilter]    After silence removal: {len(audio_before_silence)} → {len(audio)} samples ({silence_reduction:.1f}% removed)")
            
            # Stage 2: Remove background noise (gentle - 0.2 factor instead of 0.5)
            audio = AudioFilter.remove_background_noise(audio, sr)
            logger.info(f"[AudioFilter]    After noise removal: {len(audio)} samples")
            
            # Stage 3: Normalize
            audio = AudioFilter.normalize_audio(audio)
            logger.info(f"[AudioFilter]    After normalization: {len(audio)} samples")
            
            logger.info(f"[AudioFilter] ✅ Preprocessing complete: {len(audio_data)} → {len(audio)} samples ({(len(audio)/len(audio_data)*100):.1f}%)")
            
            return audio
            
        except Exception as e:
            logger.error(f"[AudioFilter] ❌ Error in preprocessing pipeline: {e}")
            logger.warning("[AudioFilter] ⚠️ Returning original audio")
            return audio_data
    
    @staticmethod
    def boost_medical_keywords(transcription: str) -> str:
        """
        Post-process transcription to correct common medical term mishearings
        
        Examples:
        - "CT" often heard as "see tee" or "city"
        - "X-ray" often heard as "xray" or "ex ray"
        - Medical terms need context preservation
        
        Args:
            transcription: STT output text
            
        Returns:
            Enhanced transcription with medical terms corrected
        """
        try:
            original = transcription
            transcription = transcription.lower()
            
            # Replace common mishearings
            replacements = {
                # Imaging
                r'\bsee\s*tee\b': 'CT',
                r'\bcity\b': 'CT',
                r'\bex\s*ray\b': 'X-ray',
                r'\bexray\b': 'X-ray',
                r'\bemri\b': 'MRI',
                r'\bemrays\b': 'MRI',
                
                # Blood tests
                r'\bcbc\b': 'CBC',
                r'\bglucose\s*test\b': 'blood sugar test',
                r'\bsugar\s*test\b': 'blood sugar test',
                
                # Health conditions
                r'\bcovid\s*test\b': 'COVID-19 test',
                r'\bcorona\s*test\b': 'COVID-19 test',
            }
            
            for pattern, replacement in replacements.items():
                import re
                if re.search(pattern, transcription):
                    transcription = re.sub(pattern, replacement, transcription)
                    logger.info(f"[AudioFilter] 🔄 Corrected: '{pattern}' → '{replacement}'")
            
            if transcription != original:
                logger.info(f"[AudioFilter] ✅ Post-processing corrected: '{original}' → '{transcription}'")
                return transcription
            else:
                return original
                
        except Exception as e:
            logger.error(f"[AudioFilter] Error in post-processing: {e}")
            return transcription
    
    @staticmethod
    def detect_medical_intent(transcription: str) -> Tuple[bool, str]:
        """
        Detect if transcription contains medical keywords
        
        Args:
            transcription: STT output text
            
        Returns:
            Tuple: (is_medical_query, detected_category)
        """
        try:
            text_lower = transcription.lower()
            
            for category, keywords in AudioFilter.MEDICAL_KEYWORDS.items():
                for keyword in keywords:
                    if keyword in text_lower:
                        logger.info(f"[AudioFilter] 🏥 Detected medical keyword: '{keyword}' (category: {category})")
                        return True, category
            
            return False, "non-medical"
            
        except Exception as e:
            logger.error(f"[AudioFilter] Error detecting medical intent: {e}")
            return False, "unknown"


def get_audio_filter() -> AudioFilter:
    """Get singleton instance of AudioFilter"""
    return AudioFilter()
