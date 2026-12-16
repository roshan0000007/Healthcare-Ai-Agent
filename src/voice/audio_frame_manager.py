"""
Audio Frame Manager
Manages incoming RTP audio frames with strict gating and stale audio prevention.
Implements VAD, silence detection, and utterance aggregation.
"""

import logging
import numpy as np
from typing import Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class VADConfig:
    """Voice Activity Detection configuration"""
    min_speech_duration_ms: int = 300          # Minimum speech duration
    silence_timeout_ms: int = 1200             # Silence timeout between utterances
    max_utterance_duration_ms: int = 15000     # Max utterance length (safety)
    noise_floor_percentile: int = 10           # Percentile for noise estimation
    threshold_multiplier: float = 2.5          # Threshold = noise_floor * multiplier
    min_threshold: int = 400                   # Minimum threshold (safety)
    max_threshold: int = 3000                  # Maximum threshold (safety)
    sample_rate: int = 8000                    # Sample rate (8 kHz)
    frame_duration_ms: int = 20                # RTP frame duration (20ms)


class FrameAnalyzer:
    """Analyzes audio frames for VAD and silence detection"""
    
    @staticmethod
    def frame_to_pcm(ulaw_frame: bytes) -> np.ndarray:
        """
        Convert µ-law frame to PCM samples.
        
        Args:
            ulaw_frame: µ-law encoded audio frame
        
        Returns:
            NumPy array of PCM samples
        """
        # µ-law decoding table (256 values)
        ULAW_TABLE = [
            -32124, -31100, -30076, -29052, -28028, -27004, -25980, -24956,
            -23932, -22908, -21884, -20860, -19836, -18812, -17788, -16764,
            -15996, -15484, -14972, -14460, -13948, -13436, -12924, -12412,
            -11900, -11388, -10876, -10364, -9852, -9340, -8828, -8316,
            -7932, -7676, -7420, -7164, -6908, -6652, -6396, -6140,
            -5884, -5628, -5372, -5116, -4860, -4604, -4348, -4092,
            -3908, -3772, -3636, -3500, -3364, -3228, -3092, -2956,
            -2820, -2684, -2548, -2412, -2276, -2140, -2004, -1868,
            -1820, -1756, -1692, -1628, -1564, -1500, -1436, -1372,
            -1308, -1244, -1180, -1116, -1052, -988, -924, -860,
            -830, -798, -766, -734, -702, -670, -638, -606,
            -574, -542, -510, -478, -446, -414, -382, -350,
            -319, -287, -255, -223, -191, -159, -127, -95,
            -63, -31, 0, 32, 64, 96, 128, 160,
            192, 224, 256, 288, 320, 352, 384, 416,
            448, 480, 512, 544, 576, 608, 640, 672,
            704, 736, 768, 800, 832, 864, 896, 928,
            960, 992, 1024, 1056, 1088, 1120, 1152, 1184,
            1216, 1248, 1280, 1312, 1344, 1376, 1408, 1440,
            1472, 1504, 1536, 1568, 1600, 1632, 1664, 1696,
            1728, 1760, 1792, 1824, 1856, 1888, 1920, 1952,
            2016, 2080, 2144, 2208, 2272, 2336, 2400, 2464,
            2528, 2592, 2656, 2720, 2784, 2848, 2912, 2976,
            3040, 3104, 3168, 3232, 3296, 3360, 3424, 3488,
            3552, 3616, 3680, 3744, 3808, 3872, 3936, 4000,
            4064, 4128, 4192, 4256, 4320, 4384, 4448, 4512,
            4576, 4640, 4704, 4768, 4832, 4896, 4960, 5024,
            5088, 5152, 5216, 5280, 5344, 5408, 5472, 5536,
            5600, 5664, 5728, 5792, 5856, 5920, 5984, 6048,
            6112, 6176, 6240, 6304, 6368, 6432, 6496, 6560,
            6624, 6688, 6752, 6816, 6880, 6944, 7008, 7072,
            7136, 7200, 7264, 7328, 7392, 7456, 7520, 7584,
            7648, 7712, 7776, 7840, 7904, 7968, 8032, 8096
        ]
        
        try:
            pcm = np.array([ULAW_TABLE[byte] for byte in ulaw_frame], dtype=np.int16)
            return pcm
        except Exception as e:
            logger.error(f"[AUDIO-FRAME] Error decoding µ-law: {e}")
            return np.array([], dtype=np.int16)
    
    @staticmethod
    def calculate_amplitude(pcm_frame: np.ndarray) -> int:
        """
        Calculate RMS amplitude of PCM frame.
        
        Args:
            pcm_frame: PCM audio samples
        
        Returns:
            RMS amplitude (0-32768)
        """
        if len(pcm_frame) == 0:
            return 0
        
        try:
            rms = np.sqrt(np.mean(np.square(pcm_frame.astype(np.float32))))
            return int(rms)
        except Exception as e:
            logger.error(f"[AUDIO-FRAME] Error calculating amplitude: {e}")
            return 0
    
    @staticmethod
    def estimate_noise_floor(amplitudes: List[int], config: VADConfig) -> int:
        """
        Estimate noise floor from amplitude history.
        
        Uses percentile-based estimation.
        
        Args:
            amplitudes: List of frame amplitudes
            config: VAD configuration
        
        Returns:
            Estimated noise floor level
        """
        if len(amplitudes) < 10:
            return config.min_threshold  # Not enough data
        
        try:
            noise_floor = int(np.percentile(amplitudes, config.noise_floor_percentile))
            noise_floor = max(config.min_threshold, min(noise_floor, config.max_threshold))
            return noise_floor
        except Exception as e:
            logger.error(f"[AUDIO-FRAME] Error estimating noise floor: {e}")
            return config.min_threshold
    
    @staticmethod
    def calculate_vad_threshold(noise_floor: int, config: VADConfig) -> int:
        """
        Calculate VAD threshold from noise floor.
        
        Args:
            noise_floor: Estimated noise floor
            config: VAD configuration
        
        Returns:
            VAD threshold
        """
        threshold = int(noise_floor * config.threshold_multiplier)
        threshold = max(config.min_threshold, min(threshold, config.max_threshold))
        return threshold
    
    @staticmethod
    def is_speech_frame(amplitude: int, vad_threshold: int) -> bool:
        """
        Determine if frame contains speech (VAD decision).
        
        Args:
            amplitude: Frame amplitude
            vad_threshold: VAD threshold
        
        Returns:
            True if frame likely contains speech
        """
        return amplitude > vad_threshold


class UtteranceDetector:
    """Detects complete utterances with VAD and silence detection"""
    
    def __init__(self, config: Optional[VADConfig] = None):
        """
        Initialize utterance detector.
        
        Args:
            config: VAD configuration
        """
        self.config = config or VADConfig()
        self.frames: List[bytes] = []
        self.amplitudes: List[int] = []
        self.last_speech_time: Optional[datetime] = None
        self.first_speech_time: Optional[datetime] = None
        self.silence_frames_count = 0
        self.speech_frames_count = 0
        
        # Analyzer instance
        self.analyzer = FrameAnalyzer()
    
    def add_frame(self, ulaw_frame: bytes) -> None:
        """
        Add audio frame to detector.
        
        Args:
            ulaw_frame: µ-law encoded frame
        """
        # Decode and analyze
        pcm = self.analyzer.frame_to_pcm(ulaw_frame)
        amplitude = self.analyzer.calculate_amplitude(pcm)
        
        self.frames.append(ulaw_frame)
        self.amplitudes.append(amplitude)
        
        # Update VAD state
        noise_floor = self.analyzer.estimate_noise_floor(self.amplitudes, self.config)
        vad_threshold = self.analyzer.calculate_vad_threshold(noise_floor, self.config)
        
        if self.analyzer.is_speech_frame(amplitude, vad_threshold):
            self.speech_frames_count += 1
            self.last_speech_time = datetime.utcnow()
            if not self.first_speech_time:
                self.first_speech_time = datetime.utcnow()
            self.silence_frames_count = 0
            
            logger.debug(
                f"[AUDIO-VAD] SPEECH amplitude={amplitude} threshold={vad_threshold} "
                f"speech_frames={self.speech_frames_count}"
            )
        else:
            self.silence_frames_count += 1
            logger.debug(
                f"[AUDIO-VAD] SILENCE amplitude={amplitude} threshold={vad_threshold} "
                f"silence_frames={self.silence_frames_count}"
            )
    
    def is_utterance_complete(self) -> bool:
        """
        Check if complete utterance has been detected.
        
        Returns:
            True if utterance is complete
        """
        if not self.first_speech_time or not self.last_speech_time:
            return False
        
        # Check minimum duration
        speech_duration = (self.last_speech_time - self.first_speech_time).total_seconds() * 1000
        if speech_duration < self.config.min_speech_duration_ms:
            return False
        
        # Check silence timeout
        silence_duration = (datetime.utcnow() - self.last_speech_time).total_seconds() * 1000
        if silence_duration < self.config.silence_timeout_ms:
            return False
        
        # Check max duration
        total_duration = (datetime.utcnow() - self.first_speech_time).total_seconds() * 1000
        if total_duration > self.config.max_utterance_duration_ms:
            logger.warning(
                f"[AUDIO-VAD] Max utterance duration reached: {total_duration}ms"
            )
            return True
        
        return True
    
    def get_utterance(self) -> bytes:
        """
        Get complete utterance audio.
        
        Returns:
            Concatenated audio bytes
        """
        return b''.join(self.frames)
    
    def reset(self) -> None:
        """Reset detector for next utterance"""
        self.frames.clear()
        self.amplitudes.clear()
        self.last_speech_time = None
        self.first_speech_time = None
        self.silence_frames_count = 0
        self.speech_frames_count = 0
        
        logger.debug(f"[AUDIO-VAD] Detector reset for next utterance")
    
    def get_stats(self) -> dict:
        """
        Get current detector statistics.
        
        Returns:
            Statistics dictionary
        """
        return {
            'frames_total': len(self.frames),
            'speech_frames': self.speech_frames_count,
            'silence_frames': self.silence_frames_count,
            'first_speech_time': self.first_speech_time.isoformat() if self.first_speech_time else None,
            'last_speech_time': self.last_speech_time.isoformat() if self.last_speech_time else None,
            'silence_duration_ms': (
                (datetime.utcnow() - self.last_speech_time).total_seconds() * 1000
                if self.last_speech_time else 0
            ),
            'total_duration_ms': (
                (self.last_speech_time - self.first_speech_time).total_seconds() * 1000
                if self.first_speech_time and self.last_speech_time else 0
            )
        }
    
    def __repr__(self) -> str:
        """String representation"""
        return (
            f"<UtteranceDetector frames={len(self.frames)} "
            f"speech={self.speech_frames_count} silence={self.silence_frames_count}>"
        )
