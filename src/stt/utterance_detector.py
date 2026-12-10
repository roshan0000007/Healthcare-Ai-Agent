"""
🎙️ END-OF-UTTERANCE DETECTION
Detects when caller stops speaking and finalizes utterance for transcription

Key improvements over simple timeout:
- Consecutive silence frame detection (600-900ms threshold)
- Minimum utterance duration (avoid transcribing noise fragments)
- VAD confidence tracking across frames
- Explicit utterance boundary marking
- Frame watermark for circular buffer consumption
"""

import logging
from typing import Optional, Dict, List
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque

logger = logging.getLogger(__name__)


@dataclass
class SilenceFrame:
    """Represents a frame with silence detection result"""
    frame_number: int
    timestamp: datetime
    has_speech: bool  # True if VAD detected speech
    vad_confidence: float  # 0.0-1.0
    audio_size_bytes: int
    
    def duration_ms_since(self, previous_frame: Optional['SilenceFrame']) -> float:
        """Calculate duration since previous frame (assume 20ms per frame @ 8kHz)"""
        if previous_frame is None:
            return 0.0
        frame_diff = self.frame_number - previous_frame.frame_number
        return frame_diff * 20.0  # 20ms per RTP frame


@dataclass
class UtteranceState:
    """Tracks state of current utterance being accumulated"""
    
    # Utterance identification
    utterance_id: str = ""
    call_id: str = ""
    start_time: datetime = field(default_factory=datetime.utcnow)
    start_frame_number: int = 0
    
    # Speech activity tracking
    has_started: bool = False  # True after first speech frame detected
    speech_frames: List[SilenceFrame] = field(default_factory=list)  # Only frames with speech
    total_frames: List[SilenceFrame] = field(default_factory=list)  # All frames (including silence)
    
    # Silence tracking
    consecutive_silence_frames: int = 0
    last_speech_frame: Optional[SilenceFrame] = None
    silence_start_frame_number: int = 0
    
    # Utterance metrics
    total_duration_ms: float = 0.0
    speech_duration_ms: float = 0.0
    is_finalized: bool = False
    finalize_reason: str = ""
    
    def get_stats(self) -> Dict:
        """Get utterance statistics for logging"""
        return {
            'utterance_id': self.utterance_id,
            'call_id': self.call_id,
            'has_started': self.has_started,
            'num_speech_frames': len(self.speech_frames),
            'num_total_frames': len(self.total_frames),
            'consecutive_silence_frames': self.consecutive_silence_frames,
            'total_duration_ms': self.total_duration_ms,
            'speech_duration_ms': self.speech_duration_ms,
            'is_finalized': self.is_finalized,
            'finalize_reason': self.finalize_reason,
        }


class UtteranceDetector:
    """
    Detects end-of-utterance based on silence and VAD confidence
    
    Configuration:
    - Min utterance duration: 300ms (avoid transcribing single noise clicks)
    - Silence threshold: 600-900ms of consecutive no-speech frames
    - VAD confidence threshold: 0.3 (conservative - accepts marginal speech)
    - Max utterance duration: 30s (prevent infinite accumulation)
    """
    
    def __init__(
        self,
        min_utterance_duration_ms: float = 300.0,
        silence_threshold_ms: float = 700.0,  # 700ms (midpoint of 600-900ms range)
        max_utterance_duration_ms: float = 30000.0,
        vad_confidence_threshold: float = 0.3
    ):
        """Initialize utterance detector
        
        Args:
            min_utterance_duration_ms: Minimum speech duration to consider as utterance
            silence_threshold_ms: Duration of silence to mark utterance as complete
            max_utterance_duration_ms: Maximum utterance duration before force-finalize
            vad_confidence_threshold: VAD confidence threshold for speech detection
        """
        self.min_utterance_duration_ms = min_utterance_duration_ms
        self.silence_threshold_ms = silence_threshold_ms
        self.max_utterance_duration_ms = max_utterance_duration_ms
        self.vad_confidence_threshold = vad_confidence_threshold
        
        # Frame window for silence detection (sliding window)
        self.silence_frame_window: deque = deque(maxlen=int(silence_threshold_ms / 20.0) + 1)
        
        logger.info(f"[UtteranceDetector] Initialized:")
        logger.info(f"[UtteranceDetector]    Min utterance: {min_utterance_duration_ms}ms")
        logger.info(f"[UtteranceDetector]    Silence threshold: {silence_threshold_ms}ms")
        logger.info(f"[UtteranceDetector]    Max utterance: {max_utterance_duration_ms}ms")
        logger.info(f"[UtteranceDetector]    VAD threshold: {vad_confidence_threshold:.2f}")
    
    def process_frame(
        self,
        utterance_state: UtteranceState,
        frame_number: int,
        has_speech: bool,
        vad_confidence: float,
        audio_size_bytes: int
    ) -> Optional[str]:
        """
        Process a frame and detect if utterance is complete
        
        Args:
            utterance_state: Current utterance state to update
            frame_number: RTP frame number (increments each 20ms)
            has_speech: VAD result - True if speech detected
            vad_confidence: VAD confidence score 0.0-1.0
            audio_size_bytes: Byte size of this frame
        
        Returns:
            "utterance_complete" if utterance is finalized, None otherwise
        """
        try:
            current_frame = SilenceFrame(
                frame_number=frame_number,
                timestamp=datetime.utcnow(),
                has_speech=has_speech,
                vad_confidence=vad_confidence,
                audio_size_bytes=audio_size_bytes
            )
            
            # Add to total frames
            utterance_state.total_frames.append(current_frame)
            
            # Update total duration
            if len(utterance_state.total_frames) > 1:
                prev_frame = utterance_state.total_frames[-2]
                frame_diff = frame_number - prev_frame.frame_number
                utterance_state.total_duration_ms += frame_diff * 20.0
            
            # ========== PHASE 1: DETECT SPEECH START ==========
            if not utterance_state.has_started:
                if has_speech and vad_confidence >= self.vad_confidence_threshold:
                    utterance_state.has_started = True
                    utterance_state.start_frame_number = frame_number
                    utterance_state.speech_frames.append(current_frame)
                    utterance_state.last_speech_frame = current_frame
                    
                    logger.debug(f"[UtteranceDetector] 🎤 Speech START detected: frame {frame_number}, confidence {vad_confidence:.2f}")
                    return None  # Still waiting for more speech or silence
                else:
                    # No speech yet, continue waiting
                    return None
            
            # ========== PHASE 2: ACCUMULATE SPEECH ==========
            if has_speech and vad_confidence >= self.vad_confidence_threshold:
                # Speech continues
                utterance_state.speech_frames.append(current_frame)
                utterance_state.last_speech_frame = current_frame
                utterance_state.consecutive_silence_frames = 0  # Reset silence counter
                utterance_state.speech_duration_ms += 20.0  # Add 20ms per frame
                
                logger.debug(f"[UtteranceDetector] 🗣️  Speech continues: frame {frame_number}, confidence {vad_confidence:.2f}")
                return None  # Continue accumulating
            
            # ========== PHASE 3: DETECT SILENCE ==========
            else:
                # Silence frame
                utterance_state.consecutive_silence_frames += 1
                silence_duration_ms = utterance_state.consecutive_silence_frames * 20.0
                
                # Check if silence threshold exceeded
                if silence_duration_ms >= self.silence_threshold_ms:
                    # Enough silence - check utterance duration
                    if utterance_state.speech_duration_ms >= self.min_utterance_duration_ms:
                        # Valid utterance
                        utterance_state.is_finalized = True
                        utterance_state.finalize_reason = f"End-of-utterance: {silence_duration_ms:.0f}ms silence + {utterance_state.speech_duration_ms:.0f}ms speech"
                        
                        logger.info(f"[UtteranceDetector] ✅ UTTERANCE COMPLETE:")
                        logger.info(f"[UtteranceDetector]    Reason: {utterance_state.finalize_reason}")
                        logger.info(f"[UtteranceDetector]    Frames: {len(utterance_state.speech_frames)} speech, {len(utterance_state.total_frames)} total")
                        logger.info(f"[UtteranceDetector]    Duration: {utterance_state.speech_duration_ms:.0f}ms speech, {utterance_state.total_duration_ms:.0f}ms total")
                        
                        return "utterance_complete"
                    else:
                        # Too short - discard
                        logger.debug(f"[UtteranceDetector] ⏭️  Utterance too short ({utterance_state.speech_duration_ms:.0f}ms < {self.min_utterance_duration_ms:.0f}ms), discarding")
                        # Reset to waiting for new utterance
                        utterance_state.has_started = False
                        utterance_state.speech_frames.clear()
                        utterance_state.total_frames.clear()
                        utterance_state.consecutive_silence_frames = 0
                        return None
                else:
                    # Still accumulating silence, not yet at threshold
                    logger.debug(f"[UtteranceDetector] 🔇 Silence: {silence_duration_ms:.0f}ms (need {self.silence_threshold_ms}ms)")
                    return None
            
            # ========== PHASE 4: MAX DURATION TIMEOUT ==========
            if utterance_state.total_duration_ms >= self.max_utterance_duration_ms:
                if utterance_state.speech_duration_ms >= self.min_utterance_duration_ms:
                    utterance_state.is_finalized = True
                    utterance_state.finalize_reason = f"Max utterance duration exceeded: {utterance_state.total_duration_ms:.0f}ms"
                    
                    logger.warning(f"[UtteranceDetector] ⏱️  UTTERANCE TIMEOUT:")
                    logger.warning(f"[UtteranceDetector]    Reason: {utterance_state.finalize_reason}")
                    
                    return "utterance_complete"
        
        except Exception as e:
            logger.error(f"[UtteranceDetector] Error processing frame: {e}", exc_info=True)
        
        return None
    
    def get_stats(self) -> Dict:
        """Get detector statistics"""
        return {
            'min_utterance_duration_ms': self.min_utterance_duration_ms,
            'silence_threshold_ms': self.silence_threshold_ms,
            'max_utterance_duration_ms': self.max_utterance_duration_ms,
            'vad_confidence_threshold': self.vad_confidence_threshold,
        }


# Global singleton
_utterance_detector: Optional[UtteranceDetector] = None


def get_utterance_detector() -> UtteranceDetector:
    """Get or create global utterance detector instance"""
    global _utterance_detector
    
    if _utterance_detector is None:
        _utterance_detector = UtteranceDetector(
            min_utterance_duration_ms=300.0,
            silence_threshold_ms=700.0,  # 700ms silence = end of utterance
            max_utterance_duration_ms=30000.0,
            vad_confidence_threshold=0.3
        )
    
    return _utterance_detector


def init_utterance_detector() -> UtteranceDetector:
    """Initialize global utterance detector"""
    return get_utterance_detector()
