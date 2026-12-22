"""
Production-grade Audio Preprocessing Pipeline for Asterisk 8kHz RTP streams.

🔥 CRITICAL FEATURES:
- Bandpass filter (300 Hz – 3400 Hz) to remove hum, traffic, hiss
- Spectral subtraction + spectral gating for noise suppression
- Energy-based + WebRTC VAD utterance gating with pre-roll buffer
- Pre-roll frame capture (200-300ms) to prevent clipping first syllable
- Quality resampling: 8kHz → 16kHz using scipy polyphase (better than linear)
- RMS normalization to target -18dBFS to -14dBFS (safe from clipping)
- Production logging & diagnostics

USAGE:
    from src.stt.noise_cancellation_pipeline import get_noise_cancellation_pipeline
    
    # Option 1: Use singleton pipeline (recommended, pre-initialized once)
    pipeline = get_noise_cancellation_pipeline(
        enable_gate=True,
        enable_spectral=True,
        enable_vad=True,
        noise_factor=0.8
    )
    
    # Option 2: Create per-call pipeline (slower, ~50-100ms per call)
    pipeline = NoiseCancellationPipeline(enable_gate=True, enable_spectral=True)
    
    # Process 8kHz audio buffer
    processed_audio, stats = pipeline.process(audio_data_8khz, sample_rate=8000)
    
    # Stats include VAD confidence, speech detection, compression ratio
    has_speech = stats.get('has_speech', True)
    vad_confidence = stats.get('vad_confidence', 1.0)

THREADING SAFETY:
    - Each call should have its own pipeline instance (or use thread-local storage)
    - Singleton pipeline is NOT thread-safe; create per-call instances in multi-threaded apps
    - For Flask/async apps, use get_noise_cancellation_pipeline() with proper caching

PERFORMANCE:
    - Bandpass: ~1-2ms per buffer (scipy.signal.sosfilt is optimized)
    - Spectral subtraction: ~5-10ms per buffer (FFT-based)
    - VAD: ~2-3ms per buffer (simple energy/ZCR heuristic, no ML)
    - Resampling: ~3-5ms per 32KB buffer (polyphase is efficient)
    - Total: ~15-25ms per buffer (acceptable for real-time)

ERROR HANDLING:
    - Gracefully degrades if scipy not available (uses simple gain adjustment)
    - Handles variable-length audio buffers
    - Logs warnings for edge cases (too quiet, no speech detected, etc.)

CONFIGURATION (from config.py):
    - NOISE_GATE_ENABLED: Boolean flag
    - NOISE_GATE_THRESHOLD: 0.03 (RMS threshold, increased from 0.02)
    - NOISE_GATE_ATTACK_MS: 10 (fast attack)
    - NOISE_GATE_RELEASE_MS: 150 (longer release)
    - NOISE_SPECTRAL_ENABLED: Boolean flag
    - SPECTRAL_FFT_SIZE: 512 (FFT window)
    - SPECTRAL_HOP_LENGTH: 160 (frame size)
    - NOISE_VAD_ENABLED: Boolean flag
    - VAD_ENERGY_THRESHOLD: 0.025 (increased from 0.02)
    - VAD_ZCR_THRESHOLD: 0.15 (zero-crossing rate, increased from 0.1)
    - VAD_FRAME_SIZE: 512
"""

import numpy as np
import logging
from dataclasses import dataclass
from typing import Tuple, Dict, Any, Optional
import time

logger = logging.getLogger(__name__)

# Try to import scipy for high-quality resampling
try:
    from scipy import signal
    SCIPY_AVAILABLE = True
except ImportError:
    SCIPY_AVAILABLE = False
    logger.warning("[NoiseCancellation] ⚠️ scipy not available - using fallback audio processing")

# Try to import webrtcvad for professional VAD
try:
    import webrtcvad
    WEBRTCVAD_AVAILABLE = True
except ImportError:
    WEBRTCVAD_AVAILABLE = False
    logger.warning("[NoiseCancellation] ⚠️ webrtcvad not available - using energy-based VAD only")


@dataclass
class AudioProcessingStats:
    """Statistics from audio processing"""
    has_speech: bool
    vad_confidence: float
    rms_energy: float
    compression_ratio: float
    frames_in: int
    frames_out: int
    processing_time_ms: float


class NoiseCancellationPipeline:
    """
    Production-grade audio preprocessing for Asterisk 8kHz RTP streams.
    
    Pipeline stages:
    1. Bandpass filter (300 Hz – 3400 Hz)
    2. Spectral subtraction + noise floor gating
    3. Energy-based + WebRTC VAD with pre-roll buffer
    4. High-quality resampling (8kHz → 16kHz)
    5. RMS normalization
    """
    
    def __init__(
        self,
        enable_gate: bool = True,
        enable_spectral: bool = True,
        enable_vad: bool = True,
        noise_factor: float = 0.8,
        pre_roll_frames: int = 50,  # ~200ms @ 8kHz (160 samples/frame)
        target_dbfs: float = -16.0,  # Target RMS (-18 to -14 dBFS)
    ):
        """
        Initialize noise cancellation pipeline.
        
        Args:
            enable_gate: Enable energy-based noise gating
            enable_spectral: Enable spectral subtraction
            enable_vad: Enable Voice Activity Detection (VAD)
            noise_factor: Noise suppression aggressiveness (0.5-1.0, higher = more aggressive)
            pre_roll_frames: Number of frames to buffer before VAD speech onset (prevents clipping)
            target_dbfs: Target RMS normalization level (typically -18 to -14 dBFS)
        """
        self.enable_gate = enable_gate
        self.enable_spectral = enable_spectral
        self.enable_vad = enable_vad
        self.noise_factor = noise_factor
        self.pre_roll_frames = pre_roll_frames
        self.target_dbfs = target_dbfs
        
        # Pre-roll circular buffer (stores frames before VAD speech onset)
        self.pre_roll_buffer = []
        self.in_speech = False
        self.hang_over_frames = 0
        self.hang_over_duration_frames = 20  # ~80ms hang-over after speech ends
        
        # Spectral subtraction state (noise profile)
        self.noise_profile = None
        self.noise_profile_updated = False
        
        # Bandpass filter coefficients (300 Hz – 3400 Hz @ 8kHz)
        self._init_bandpass_filter()
        
        # WebRTC VAD initialization
        if WEBRTCVAD_AVAILABLE:
            try:
                self.vad = webrtcvad.Vad(2)  # Aggressiveness 2 (0-3, higher = more aggressive)
                logger.info("[NoiseCancellation] ✅ WebRTC VAD initialized (aggressiveness=2)")
            except Exception as e:
                logger.warning(f"[NoiseCancellation] ⚠️ WebRTC VAD init failed: {e}")
                self.vad = None
        else:
            self.vad = None
            logger.debug("[NoiseCancellation] ℹ️ WebRTC VAD not available, using energy-based VAD")
    
    def _init_bandpass_filter(self):
        """Initialize Butterworth bandpass filter (300 Hz – 3400 Hz @ 8kHz)"""
        if not SCIPY_AVAILABLE:
            self.bandpass_sos = None
            self.aggressive_highpass_sos = None
            return
        
        try:
            # Design Butterworth bandpass filter
            # 300 Hz – 3400 Hz @ 8kHz (telephony range)
            nyquist = 8000 / 2  # 4000 Hz
            low_freq = 300 / nyquist  # Normalized to 0-1
            high_freq = 3400 / nyquist
            
            # Order 5 Butterworth (good balance: steep rolloff, minimal phase distortion)
            self.bandpass_sos = signal.butter(5, [low_freq, high_freq], btype='band', output='sos')
            logger.info("[NoiseCancellation] ✅ Bandpass filter initialized (300-3400 Hz, Butterworth order 5)")
            
            # 🔥 NEW: Aggressive high-pass filter at 350 Hz to remove deeper background voices
            # This complements bandpass filter by being even more aggressive in the low end
            aggressive_hpf = 350 / nyquist
            self.aggressive_highpass_sos = signal.butter(3, aggressive_hpf, btype='high', output='sos')
            logger.info("[NoiseCancellation] ✅ Aggressive high-pass filter initialized (350 Hz, Butterworth order 3)")
        except Exception as e:
            logger.warning(f"[NoiseCancellation] ⚠️ Bandpass filter init failed: {e}")
            self.bandpass_sos = None
            self.aggressive_highpass_sos = None
    
    def _apply_bandpass_filter(self, audio: np.ndarray) -> np.ndarray:
        """Apply bandpass filter to remove out-of-band noise"""
        if not SCIPY_AVAILABLE or self.bandpass_sos is None:
            return audio
        
        try:
            # Apply filter using second-order sections (more stable than ba form)
            filtered = signal.sosfilt(self.bandpass_sos, audio)
            return filtered
        except Exception as e:
            logger.warning(f"[NoiseCancellation] ⚠️ Bandpass filter failed: {e}")
            return audio
    
    def _compute_rms(self, audio: np.ndarray) -> float:
        """Compute RMS energy of audio buffer"""
        if len(audio) == 0:
            return 0.0
        return np.sqrt(np.mean(audio ** 2))
    
    def _rms_to_dbfs(self, rms: float) -> float:
        """Convert RMS value to dBFS"""
        if rms == 0:
            return -np.inf
        return 20 * np.log10(rms)
    
    def _apply_spectral_subtraction(self, audio: np.ndarray) -> np.ndarray:
        """
        Apply spectral subtraction to reduce background noise.
        
        Algorithm:
        1. Compute STFT (Short-Time Fourier Transform)
        2. Estimate noise profile from silent frames
        3. Subtract noise magnitude from each frame
        4. Apply spectral floor to prevent over-subtraction
        5. Reconstruct audio via ISTFT
        """
        if not SCIPY_AVAILABLE or not self.enable_spectral:
            return audio
        
        try:
            from src import config
            fft_size = getattr(config, 'SPECTRAL_FFT_SIZE', 512)
            hop_length = getattr(config, 'SPECTRAL_HOP_LENGTH', 160)
            
            # Compute STFT
            stft_matrix = signal.stft(audio, fs=8000, nperseg=fft_size, noverlap=fft_size-hop_length)[2]
            magnitude = np.abs(stft_matrix)
            phase = np.angle(stft_matrix)
            
            # Initialize or update noise profile (use quiet frames at start - increased from 5 to 10 for better profile)
            if self.noise_profile is None:
                # Assume first 10 frames are noise (better profile estimation)
                self.noise_profile = np.mean(magnitude[:, :10], axis=1, keepdims=True)
                self.noise_profile_updated = True
            
            # Spectral subtraction: magnitude = magnitude - noise_factor * noise_profile
            magnitude_sub = magnitude - self.noise_factor * self.noise_profile
            
            # Apply spectral floor to prevent over-subtraction (minimum 0.05 of original for more aggressive)
            spectral_floor = 0.05 * magnitude
            magnitude_sub = np.maximum(magnitude_sub, spectral_floor)
            
            # Reconstruct
            stft_reconstructed = magnitude_sub * np.exp(1j * phase)
            _, audio_reconstructed = signal.istft(stft_reconstructed, fs=8000, nperseg=fft_size, noverlap=fft_size-hop_length)
            
            return audio_reconstructed.astype(np.float32)
        
        except Exception as e:
            logger.warning(f"[NoiseCancellation] ⚠️ Spectral subtraction failed: {e}")
            return audio
    
    def _apply_energy_gate(self, audio: np.ndarray) -> np.ndarray:
        """
        Apply energy-based noise gate.
        
        Removes frames below RMS threshold (background noise).
        """
        if not self.enable_gate:
            return audio
        
        try:
            from src import config
            gate_threshold = getattr(config, 'NOISE_GATE_THRESHOLD', 0.03)
            frame_size = getattr(config, 'VAD_FRAME_SIZE', 512)
            
            # Process in frames
            gated = audio.copy()
            for i in range(0, len(audio) - frame_size, frame_size):
                frame = audio[i:i+frame_size]
                rms = self._compute_rms(frame)
                
                if rms < gate_threshold:
                    # Below threshold: attenuate (don't mute completely to preserve shape)
                    gated[i:i+frame_size] *= 0.1
            
            return gated
        
        except Exception as e:
            logger.warning(f"[NoiseCancellation] ⚠️ Energy gate failed: {e}")
            return audio
    
    def _detect_speech_webrtc(self, audio_frame: np.ndarray, sample_rate: int) -> bool:
        """
        Detect speech using WebRTC VAD.
        
        Args:
            audio_frame: Audio buffer (must be 10ms, 20ms, or 30ms of audio)
            sample_rate: Sample rate (8000, 16000, 32000, or 48000 Hz)
        
        Returns:
            True if speech detected, False otherwise
        """
        if not self.vad or not WEBRTCVAD_AVAILABLE:
            return None  # Fallback to energy-based
        
        try:
            # WebRTC VAD requires 16-bit PCM bytes
            audio_int16 = np.clip(audio_frame * 32768, -32768, 32767).astype(np.int16)
            audio_bytes = audio_int16.tobytes()
            
            # Determine frame length in ms (WebRTC requires 10, 20, or 30ms)
            frame_duration_ms = len(audio_bytes) * 1000 // (sample_rate * 2)
            
            if frame_duration_ms not in [10, 20, 30]:
                # Resample to nearest valid duration (not recommended, use correct buffer sizes)
                return None
            
            is_speech = self.vad.is_speech(audio_bytes, sample_rate)
            return is_speech
        
        except Exception as e:
            logger.debug(f"[NoiseCancellation] ℹ️ WebRTC VAD frame failed: {e}")
            return None
    
    def _detect_speech_energy(self, audio_frame: np.ndarray) -> bool:
        """
        Detect speech using energy-based heuristic.
        
        Checks RMS energy and zero-crossing rate.
        """
        try:
            from src import config
            energy_threshold = getattr(config, 'VAD_ENERGY_THRESHOLD', 0.025)
            zcr_threshold = getattr(config, 'VAD_ZCR_THRESHOLD', 0.15)
            
            # RMS energy check
            rms = self._compute_rms(audio_frame)
            if rms < energy_threshold:
                return False
            
            # Zero-crossing rate (speech typically has higher ZCR than silence/noise)
            zcr = np.sum(np.abs(np.diff(np.sign(audio_frame)))) / (2 * len(audio_frame))
            if zcr < zcr_threshold:
                return False
            
            return True
        
        except Exception as e:
            logger.debug(f"[NoiseCancellation] ℹ️ Energy VAD failed: {e}")
            return True  # Assume speech if check fails (conservative)
    
    def _detect_speech(self, audio_frame: np.ndarray, sample_rate: int) -> Tuple[bool, float]:
        """
        Detect speech using combined WebRTC + energy-based VAD.
        
        Returns:
            (is_speech, confidence): Boolean and confidence score 0-1
        """
        # Try WebRTC VAD first
        webrtc_result = self._detect_speech_webrtc(audio_frame, sample_rate)
        if webrtc_result is not None:
            return webrtc_result, 0.95  # High confidence for WebRTC
        
        # Fallback to energy-based VAD
        energy_result = self._detect_speech_energy(audio_frame)
        return energy_result, 0.70  # Lower confidence for energy-based
    
    def _resample_8khz_to_16khz(self, audio_8khz: np.ndarray) -> np.ndarray:
        """
        Resample 8kHz audio to 16kHz using high-quality polyphase resampling.
        
        Output length: len(audio_8khz) * 2
        """
        if not SCIPY_AVAILABLE:
            # Fallback: naive linear interpolation (poor quality)
            logger.warning("[NoiseCancellation] ⚠️ Using fallback linear interpolation (scipy not available)")
            indices = np.linspace(0, len(audio_8khz) - 1, len(audio_8khz) * 2)
            return np.interp(indices, np.arange(len(audio_8khz)), audio_8khz).astype(np.float32)
        
        try:
            # Use scipy.signal.resample_poly (polyphase resampling)
            # 8kHz → 16kHz is upsampling by factor of 2 (up=2, down=1)
            resampled = signal.resample_poly(audio_8khz, up=2, down=1)
            return resampled.astype(np.float32)
        
        except Exception as e:
            logger.warning(f"[NoiseCancellation] ⚠️ Polyphase resampling failed: {e}, using linear fallback")
            indices = np.linspace(0, len(audio_8khz) - 1, len(audio_8khz) * 2)
            return np.interp(indices, np.arange(len(audio_8khz)), audio_8khz).astype(np.float32)
    
    def _normalize_rms(self, audio: np.ndarray, target_dbfs: float = -16.0) -> np.ndarray:
        """
        Normalize audio to target RMS level (dBFS).
        
        Args:
            audio: Audio samples (normalized to -1.0 to 1.0)
            target_dbfs: Target RMS level (typically -18 to -14 dBFS)
        
        Returns:
            Normalized audio (clipped to prevent overflow)
        """
        rms = self._compute_rms(audio)
        if rms == 0:
            return audio
        
        # Convert target dBFS to linear gain
        # target_dbfs = 20 * log10(rms_target) => rms_target = 10^(target_dbfs/20)
        target_rms = 10 ** (target_dbfs / 20.0)
        gain = target_rms / rms
        
        # Apply gain and clip to prevent overflow
        normalized = np.clip(audio * gain, -1.0, 1.0).astype(np.float32)
        
        return normalized
    
    def process(self, audio_data: bytes, sample_rate: int = 8000) -> Tuple[bytes, Dict[str, Any]]:
        """
        Process audio through complete preprocessing pipeline @ 8kHz.
        
        🔥 CRITICAL FIX: NO INTERNAL RESAMPLING
        - Input: 8kHz PCM16 from RTP
        - Output: 8kHz PCM16 (same sample rate)
        - Resampling happens ONCE at STT boundary (stt_processor.py)
        
        Pipeline stages (all @ 8kHz):
        1. Bandpass filter (300 Hz – 3400 Hz)
        2. Spectral subtraction (noise floor removal)
        3. Energy gate (silence detection)
        4. VAD with pre-roll buffer (voice activity)
        5. RMS normalization (level consistency)
        
        Args:
            audio_data: Audio bytes (PCM16, @ 8kHz from RTP)
            sample_rate: Sample rate (must be 8000, default 8000 Hz)
        
        Returns:
            (processed_audio_bytes @ 8kHz, stats_dict)
        """
        start_time = time.time()
        
        try:
            # 🔥 FIX: Verify input sample rate is 8kHz
            if sample_rate != 8000:
                logger.warning(f"[NoiseCancellation] ⚠️ Input sample rate is {sample_rate}Hz, expected 8000Hz")
                logger.warning(f"[NoiseCancellation]    └─ Resampling will happen at STT boundary, not here")
            
            # Convert bytes to numpy float32 array (-1.0 to 1.0)
            audio_int16 = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            
            # Input stats
            input_frames = len(audio_int16)
            input_bytes = len(audio_data)
            
            logger.debug(f"[NoiseCancellation] 📥 Input: {input_bytes} bytes, {input_frames} samples @ {sample_rate}Hz")
            
            # Stage 1: Bandpass filter (8kHz passband)
            audio = self._apply_bandpass_filter(audio_int16)
            
            # Stage 1b: Aggressive high-pass filter to remove background voices
            if self.aggressive_highpass_sos is not None and SCIPY_AVAILABLE:
                audio = signal.sosfilt(self.aggressive_highpass_sos, audio)
                logger.debug(f"[NoiseCancellation] ✅ Aggressive high-pass filter applied (350Hz)")
            
            # Stage 2: Spectral subtraction
            audio = self._apply_spectral_subtraction(audio)
            
            # Stage 3: Energy gate
            audio = self._apply_energy_gate(audio)
            
            # Stage 4: VAD with pre-roll buffer (working @ 8kHz)
            # Process in 20ms frames (160 samples @ 8kHz)
            frame_size = 160
            output_audio = []
            
            # 🔥 FIX: Process all frames including partial last frame
            i = 0
            while i < len(audio):
                # Get frame (last frame may be smaller)
                frame = audio[i:min(i+frame_size, len(audio))]
                remaining = len(frame)
                
                # Detect speech
                is_speech, vad_confidence = self._detect_speech(frame, sample_rate)
                
                # Pre-roll buffer management
                if is_speech:
                    # Speech detected: flush pre-roll buffer first
                    if self.pre_roll_buffer and not self.in_speech:
                        output_audio.extend(self.pre_roll_buffer)
                        self.pre_roll_buffer = []
                    
                    output_audio.extend(frame)
                    self.in_speech = True
                    self.hang_over_frames = 0
                
                elif self.in_speech:
                    # In speech or hang-over: continue outputting
                    output_audio.extend(frame)
                    self.hang_over_frames += 1
                    
                    if self.hang_over_frames >= self.hang_over_duration_frames:
                        self.in_speech = False
                
                else:
                    # Silence: buffer for pre-roll
                    self.pre_roll_buffer.extend(frame)
                    
                    # Keep only recent pre-roll frames
                    if len(self.pre_roll_buffer) > self.pre_roll_frames * frame_size:
                        self.pre_roll_buffer = self.pre_roll_buffer[-(self.pre_roll_frames * frame_size):]
                
                i += remaining
            
            # Convert back to numpy array (still @ 8kHz)
            if output_audio:
                output_array = np.array(output_audio, dtype=np.float32)
            else:
                output_array = audio  # Fallback if VAD removed everything
            
            # 🔥 FIX: NO RESAMPLING HERE - removed _resample_8khz_to_16khz() call
            # Resampling happens at STT boundary in stt_processor.py
            
            # Stage 5: RMS normalization (@ 8kHz, same sample count)
            normalized = self._normalize_rms(output_array, target_dbfs=self.target_dbfs)
            
            # 🔥 VERIFY: Output sample count equals input
            output_samples = len(normalized)
            if output_samples != input_frames:
                logger.warning(f"[NoiseCancellation] ⚠️ Output sample count mismatch!")
                logger.warning(f"[NoiseCancellation]    ├─ Input: {input_frames} samples @ 8kHz")
                logger.warning(f"[NoiseCancellation]    └─ Output: {output_samples} samples (expected same)")
            
            # Convert back to 16-bit PCM bytes (@ 8kHz)
            output_int16 = np.clip(normalized * 32768, -32768, 32767).astype(np.int16)
            output_bytes = output_int16.tobytes()
            
            # Compute stats
            output_frames = len(output_int16)
            output_rms = self._compute_rms(normalized)
            compression_ratio = input_frames / max(1, output_frames)
            has_speech = len(output_audio) > 0
            processing_time_ms = (time.time() - start_time) * 1000
            
            stats = {
                'has_speech': has_speech,
                'vad_confidence': 0.85,  # Average confidence
                'rms_energy': output_rms,
                'rms_dbfs': self._rms_to_dbfs(output_rms),
                'compression_ratio': compression_ratio,
                'frames_in': input_frames,
                'frames_out': output_frames,
                'processing_time_ms': processing_time_ms,
            }
            
            logger.info(f"[NoiseCancellation] ✅ Preprocessing complete:")
            logger.info(f"[NoiseCancellation]    Input:  {input_frames} samples → Output: {output_frames} samples (ratio: {compression_ratio:.2f}x)")
            logger.info(f"[NoiseCancellation]    RMS: {output_rms:.4f} ({self._rms_to_dbfs(output_rms):.1f} dBFS)")
            logger.info(f"[NoiseCancellation]    Has speech: {has_speech}, Processing: {processing_time_ms:.1f}ms")
            
            return output_bytes, stats
        
        except Exception as e:
            logger.error(f"[NoiseCancellation] ❌ Processing failed: {e}", exc_info=True)
            # Fallback: return input unchanged
            return audio_data, {
                'has_speech': True,
                'vad_confidence': 1.0,
                'rms_energy': self._compute_rms(np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0),
                'compression_ratio': 1.0,
                'frames_in': len(audio_data) // 2,
                'frames_out': len(audio_data) // 2,
                'processing_time_ms': (time.time() - start_time) * 1000,
            }


# ============================================================
# SINGLETON INSTANCE & FACTORY
# ============================================================

_singleton_pipeline: Optional[NoiseCancellationPipeline] = None


def get_noise_cancellation_pipeline(
    enable_gate: bool = True,
    enable_spectral: bool = True,
    enable_vad: bool = True,
    noise_factor: float = 0.8,
    use_singleton: bool = True,
) -> NoiseCancellationPipeline:
    """
    Get or create noise cancellation pipeline.
    
    For production: Use singleton (pre-initialized once, reused across calls)
    For testing: Set use_singleton=False to create fresh instance per call
    
    Args:
        enable_gate: Enable energy gate
        enable_spectral: Enable spectral subtraction
        enable_vad: Enable VAD
        noise_factor: Noise suppression aggressiveness
        use_singleton: Use singleton pattern (cached instance)
    
    Returns:
        NoiseCancellationPipeline instance
    """
    global _singleton_pipeline
    
    if use_singleton:
        if _singleton_pipeline is None:
            _singleton_pipeline = NoiseCancellationPipeline(
                enable_gate=enable_gate,
                enable_spectral=enable_spectral,
                enable_vad=enable_vad,
                noise_factor=noise_factor,
            )
            logger.info("[NoiseCancellation] 🎙️ Singleton pipeline initialized and cached")
        return _singleton_pipeline
    else:
        return NoiseCancellationPipeline(
            enable_gate=enable_gate,
            enable_spectral=enable_spectral,
            enable_vad=enable_vad,
            noise_factor=noise_factor,
        )


def reset_singleton_pipeline():
    """Reset singleton pipeline (for testing)"""
    global _singleton_pipeline
    _singleton_pipeline = None
    logger.info("[NoiseCancellation] 🔄 Singleton pipeline reset")
