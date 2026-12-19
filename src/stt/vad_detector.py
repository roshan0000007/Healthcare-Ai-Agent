"""
Voice Activity Detection (VAD) Module
Detects speaker voice vs. background noise and silence using energy and zero-crossing rate.

This replaces the simple RMS-only detection with a more robust multi-feature VAD that:
1. Analyzes frame-by-frame energy and zero-crossing rate
2. Adapts to ambient noise floor during first 1 second
3. Requires sustained speech (3+ consecutive frames) to declare speech
4. Uses noise floor × 2.5 threshold for speech detection
"""

import logging
import numpy as np
from typing import Tuple, List, Optional
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class VADResult:
    """Result of VAD analysis"""
    is_speech: bool                 # True if frame contains speech
    probability: float              # 0.0-1.0 confidence (0=silence, 1=speech)
    energy_db: float                # Frame energy in dB
    zcr: float                      # Zero-crossing rate (0-0.5)
    noise_floor_db: Optional[float] = None  # Estimated ambient noise level


class VADDetector:
    """
    Detects voice activity in audio frames using energy and ZCR analysis.
    
    Features:
    - Per-frame speech/non-speech decision
    - Noise floor adaptation during first 1 second
    - Multi-frame confirmation (3+ frames) for speech declaration
    - Customizable thresholds via config
    """
    
    def __init__(
        self,
        sample_rate: int = 16000,
        frame_duration_ms: int = 20,
        energy_threshold_db: float = -40,
        zcr_threshold: float = 0.1,
        speech_frames_required: int = 3,
        adaptation_frames: int = 50,  # ~1 second at 20ms frames
    ):
        """
        Initialize VAD detector.
        
        Args:
            sample_rate: Audio sample rate (Hz)
            frame_duration_ms: Duration of each frame (ms)
            energy_threshold_db: Energy threshold relative to noise floor (dB)
            zcr_threshold: Zero-crossing rate threshold (0-0.5)
            speech_frames_required: Consecutive frames needed to declare speech
            adaptation_frames: Number of frames for noise floor adaptation
        """
        self.sample_rate = sample_rate
        self.frame_duration_ms = frame_duration_ms
        self.frame_size = int(sample_rate * frame_duration_ms / 1000)
        self.energy_threshold_db = energy_threshold_db
        self.zcr_threshold = zcr_threshold
        self.speech_frames_required = speech_frames_required
        self.adaptation_frames = adaptation_frames
        
        # Noise floor estimation
        self.noise_floor_db: Optional[float] = None
        self.frame_count = 0
        self.energy_history: List[float] = []
        
        # Speech continuity tracking
        self.consecutive_speech_frames = 0
        self.last_frame_was_speech = False
        
        logger.info(f"[VAD] Initialized VAD detector")
        logger.info(f"[VAD]    ├─ Sample rate: {sample_rate} Hz")
        logger.info(f"[VAD]    ├─ Frame duration: {frame_duration_ms} ms")
        logger.info(f"[VAD]    ├─ Frame size: {self.frame_size} samples")
        logger.info(f"[VAD]    ├─ Energy threshold: {energy_threshold_db} dB")
        logger.info(f"[VAD]    ├─ ZCR threshold: {zcr_threshold}")
        logger.info(f"[VAD]    ├─ Speech frames required: {speech_frames_required}")
        logger.info(f"[VAD]    └─ Adaptation frames: {adaptation_frames} (~{adaptation_frames * frame_duration_ms / 1000:.1f}s)")
    
    def _compute_energy_db(self, frame: np.ndarray) -> float:
        """
        Compute frame energy in dB.
        
        Args:
            frame: Audio frame (numpy array)
            
        Returns:
            Energy in dB (reference: 1.0)
        """
        if len(frame) == 0:
            return -np.inf
        
        # RMS energy
        rms = np.sqrt(np.mean(frame ** 2))
        
        # Convert to dB (avoid log(0))
        if rms < 1e-10:
            return -np.inf
        
        energy_db = 20 * np.log10(rms)
        return energy_db
    
    def _compute_zcr(self, frame: np.ndarray) -> float:
        """
        Compute zero-crossing rate.
        
        ZCR measures how often the signal crosses zero.
        High ZCR = high-frequency content = noise/unvoiced
        Low ZCR = low-frequency content = voiced/silence
        
        Args:
            frame: Audio frame (numpy array)
            
        Returns:
            ZCR value (0-0.5)
        """
        if len(frame) < 2:
            return 0.0
        
        # Count zero crossings
        sign_changes = np.sum(np.abs(np.diff(np.sign(frame)))) / 2
        zcr = sign_changes / len(frame)
        
        return zcr
    
    def _adapt_noise_floor(self, energy_db: float) -> None:
        """
        Adapt noise floor estimate during first few frames.
        
        Args:
            energy_db: Current frame energy in dB
        """
        # During first adaptation_frames, track minimum energy as noise floor
        if self.frame_count < self.adaptation_frames:
            self.energy_history.append(energy_db)
            
            if len(self.energy_history) >= 10:
                # Use lower quartile as noise floor (more robust than min)
                sorted_energies = sorted(self.energy_history)
                lower_quartile_idx = max(0, len(sorted_energies) // 4)
                self.noise_floor_db = sorted_energies[lower_quartile_idx]
                
                # Log progress during adaptation
                if self.frame_count % 10 == 0:
                    logger.debug(f"[VAD] Adapting noise floor: {self.noise_floor_db:.1f} dB (frame {self.frame_count})")
    
    def process_frame(self, pcm_frame: np.ndarray) -> VADResult:
        """
        Process a single audio frame and determine if it contains speech.
        
        Args:
            pcm_frame: Audio frame as numpy array (int16 or float32)
            
        Returns:
            VADResult with speech decision and confidence
        """
        # Normalize to float32 if needed
        if pcm_frame.dtype == np.int16:
            frame = pcm_frame.astype(np.float32) / 32768.0
        else:
            frame = pcm_frame.astype(np.float32)
        
        # Compute features
        energy_db = self._compute_energy_db(frame)
        zcr = self._compute_zcr(frame)
        
        # Adapt noise floor during first second
        self._adapt_noise_floor(energy_db)
        self.frame_count += 1
        
        # Set default noise floor if not yet estimated
        if self.noise_floor_db is None:
            self.noise_floor_db = energy_db - 10  # Assume current is 10dB above noise
        
        # Determine if frame contains speech
        # Speech decision based on:
        # 1. Energy above noise floor × 2.5
        # 2. ZCR not too high (not pure noise/unvoiced)
        
        energy_threshold = self.noise_floor_db + self.energy_threshold_db
        is_speech = False
        probability = 0.0
        
        if energy_db > energy_threshold:
            # Energy is above threshold
            if zcr < self.zcr_threshold:
                # ZCR is low enough (not pure noise)
                is_speech = True
                # Probability based on how much above threshold
                excess_energy = energy_db - energy_threshold
                probability = min(1.0, 0.5 + excess_energy / 10.0)
            else:
                # High ZCR suggests noise
                probability = 0.2 + 0.3 * (1.0 - zcr)
        else:
            # Below energy threshold
            probability = max(0.0, (energy_db - self.noise_floor_db) / 10.0)
        
        result = VADResult(
            is_speech=is_speech,
            probability=max(0.0, min(1.0, probability)),
            energy_db=energy_db,
            zcr=zcr,
            noise_floor_db=self.noise_floor_db
        )
        
        return result
    
    def process_frames_continuous(self, pcm_frames: np.ndarray) -> Tuple[bool, float]:
        """
        Process multiple frames and determine if sustained speech is present.
        
        Requires speech_frames_required consecutive frames of speech to declare speech.
        
        Args:
            pcm_frames: Audio data (can be single frame or multiple)
            
        Returns:
            (has_speech, mean_probability)
            - has_speech: True if sustained speech detected
            - mean_probability: Average probability across frames
        """
        # Reshape to frames if needed
        if len(pcm_frames) <= self.frame_size:
            frames_list = [pcm_frames]
        else:
            frames_list = [
                pcm_frames[i:i+self.frame_size]
                for i in range(0, len(pcm_frames), self.frame_size)
            ]
        
        probabilities = []
        for frame in frames_list:
            if len(frame) > 0:
                result = self.process_frame(frame)
                probabilities.append(result.probability)
                
                if result.is_speech:
                    self.consecutive_speech_frames += 1
                else:
                    self.consecutive_speech_frames = 0
                
                self.last_frame_was_speech = result.is_speech
        
        mean_prob = np.mean(probabilities) if probabilities else 0.0
        has_speech = self.consecutive_speech_frames >= self.speech_frames_required
        
        return has_speech, mean_prob
    
    def reset(self) -> None:
        """Reset the VAD detector state between utterances"""
        self.consecutive_speech_frames = 0
        self.last_frame_was_speech = False
        logger.debug(f"[VAD] Detector reset")
    
    def reset_noise_floor(self) -> None:
        """Reset noise floor adaptation (call after TTS playback ends)"""
        self.noise_floor_db = None
        self.energy_history.clear()
        self.frame_count = 0
        logger.debug(f"[VAD] Noise floor reset - will re-adapt on next audio")


class VADAnalyzer:
    """
    Analyzes a complete utterance using VAD and provides statistics.
    """
    
    @staticmethod
    def analyze_utterance(
        pcm_data: np.ndarray,
        sample_rate: int = 16000,
        frame_duration_ms: int = 20,
    ) -> dict:
        """
        Analyze complete audio utterance and return VAD statistics.
        
        Args:
            pcm_data: Complete audio data
            sample_rate: Sample rate
            frame_duration_ms: Frame duration in ms
            
        Returns:
            Dictionary with:
            - total_frames: Total number of frames
            - speech_frames: Number of frames with speech
            - silence_frames: Number of frames without speech
            - speech_percentage: Percent of time with speech
            - mean_probability: Average speech probability
            - duration_ms: Total duration in ms
            - speech_duration_ms: Duration of speech portions in ms
            - decision: 'speech', 'silence', or 'mixed'
        """
        detector = VADDetector(
            sample_rate=sample_rate,
            frame_duration_ms=frame_duration_ms
        )
        
        frame_size = int(sample_rate * frame_duration_ms / 1000)
        frames = [
            pcm_data[i:i+frame_size]
            for i in range(0, len(pcm_data), frame_size)
        ]
        
        results = []
        for frame in frames:
            if len(frame) > 0:
                result = detector.process_frame(frame)
                results.append(result)
        
        if not results:
            return {
                'total_frames': 0,
                'speech_frames': 0,
                'silence_frames': 0,
                'speech_percentage': 0.0,
                'mean_probability': 0.0,
                'duration_ms': 0.0,
                'speech_duration_ms': 0.0,
                'decision': 'silence',
            }
        
        total_frames = len(results)
        speech_frames = sum(1 for r in results if r.is_speech)
        silence_frames = total_frames - speech_frames
        speech_percentage = (speech_frames / total_frames * 100) if total_frames > 0 else 0.0
        mean_probability = np.mean([r.probability for r in results])
        duration_ms = total_frames * frame_duration_ms
        speech_duration_ms = speech_frames * frame_duration_ms
        
        # Decision
        if speech_percentage > 70:
            decision = 'speech'
        elif speech_percentage < 30:
            decision = 'silence'
        else:
            decision = 'mixed'
        
        return {
            'total_frames': total_frames,
            'speech_frames': speech_frames,
            'silence_frames': silence_frames,
            'speech_percentage': speech_percentage,
            'mean_probability': mean_probability,
            'duration_ms': duration_ms,
            'speech_duration_ms': speech_duration_ms,
            'decision': decision,
            'results': results,  # Detailed per-frame results
        }
