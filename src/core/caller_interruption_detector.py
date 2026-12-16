"""
Caller Interruption Detector - Detects and handles caller speaking during AI response playback

Prevents silent drops of caller input and provides feedback:
- Counts dropped RTP frames while audio input is gated
- Triggers acknowledgement if threshold exceeded
- Gives caller feedback that their speech was detected
"""

import logging
from enum import Enum
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class InterruptionLevel(str, Enum):
    """Level of caller interruption"""
    NONE = "none"
    DETECTED = "detected"  # 1-5 frames dropped
    MODERATE = "moderate"  # 5-15 frames dropped
    STRONG = "strong"  # 15+ frames dropped


class CallerInterruptionDetector:
    """
    Detects when caller speaks during AI response playback
    
    Tracks dropped RTP frames to infer caller speech during gating.
    When enough frames dropped, infers caller tried to interrupt.
    Provides appropriate feedback to acknowledge their attempt.
    """
    
    # Frame drop thresholds
    FRAMES_PER_SECOND = 50  # 20ms frames at 8kHz
    MIN_FRAMES_FOR_DETECTION = 5  # ~100ms of dropped frames
    MIN_FRAMES_FOR_MODERATE = 15  # ~300ms of dropped frames
    MIN_FRAMES_FOR_STRONG = 30  # ~600ms of dropped frames
    
    def __init__(self, call_id: str):
        """
        Initialize interruption detector
        
        Args:
            call_id: Call identifier
        """
        self.call_id = call_id
        self.frames_dropped_during_playback = 0
        self.last_playback_session_start: Optional[datetime] = None
        self.interruption_events: list = []
        
        logger.debug(f"[InterruptionDetector] Initialized for {call_id}")
    
    def mark_playback_started(self):
        """Mark audio playback as started"""
        self.frames_dropped_during_playback = 0
        self.last_playback_session_start = datetime.now()
        logger.debug(f"[InterruptionDetector] Playback started for {self.call_id}")
    
    def frame_dropped_while_gated(self, reason: str = "audio_gated"):
        """
        Record a frame drop while audio input is gated
        
        Args:
            reason: Why frame was dropped
        """
        self.frames_dropped_during_playback += 1
        
        # Log at debug level to avoid spam
        if self.frames_dropped_during_playback % 10 == 0:
            logger.debug(f"[InterruptionDetector] Frames dropped: {self.frames_dropped_during_playback} (reason: {reason})")
    
    def mark_playback_ended(self) -> Optional['InterruptionEvent']:
        """
        Mark playback as ended and check for interruption
        
        Returns:
            InterruptionEvent if interruption detected, else None
        """
        interruption_level = self.get_interruption_level()
        
        if interruption_level != InterruptionLevel.NONE:
            event = InterruptionEvent(
                detected_at=datetime.now(),
                frames_dropped=self.frames_dropped_during_playback,
                interruption_level=interruption_level,
                duration_ms=int((self.frames_dropped_during_playback / self.FRAMES_PER_SECOND) * 1000)
            )
            
            self.interruption_events.append(event)
            
            logger.info(f"[InterruptionDetector] 🔔 Caller interruption detected")
            logger.info(f"[InterruptionDetector]    ├─ Level: {interruption_level.value}")
            logger.info(f"[InterruptionDetector]    ├─ Frames dropped: {self.frames_dropped_during_playback}")
            logger.info(f"[InterruptionDetector]    ├─ Approximate duration: {event.duration_ms}ms")
            logger.info(f"[InterruptionDetector]    └─ Caller was trying to speak during playback")
            
            return event
        
        return None
    
    def get_interruption_level(self) -> InterruptionLevel:
        """
        Determine interruption level based on frames dropped
        
        Returns:
            InterruptionLevel classification
        """
        if self.frames_dropped_during_playback >= self.MIN_FRAMES_FOR_STRONG:
            return InterruptionLevel.STRONG
        elif self.frames_dropped_during_playback >= self.MIN_FRAMES_FOR_MODERATE:
            return InterruptionLevel.MODERATE
        elif self.frames_dropped_during_playback >= self.MIN_FRAMES_FOR_DETECTION:
            return InterruptionLevel.DETECTED
        else:
            return InterruptionLevel.NONE
    
    def get_acknowledgement_message(self, language: str = 'en') -> str:
        """
        Get acknowledgement message based on interruption level
        
        Args:
            language: Language code (en, hi, bn)
            
        Returns:
            Acknowledgement message to play
        """
        level = self.get_interruption_level()
        
        # Acknowledgement messages by language and level
        messages = {
            'en': {
                InterruptionLevel.DETECTED: "I heard you. Let me finish this and then you can tell me more.",
                InterruptionLevel.MODERATE: "I sense you wanted to say something. Let me complete my response and then I'll listen.",
                InterruptionLevel.STRONG: "I noticed you were speaking. My apologies. Please give me one more moment to finish.",
            },
            'hi': {
                InterruptionLevel.DETECTED: "मैं आपकी सुन रहा हूँ। बस मुझे अपनी बात पूरी करने दीजिए, फिर मैं आपकी सुनूंगा।",
                InterruptionLevel.MODERATE: "मुझे लगता है आप कुछ कहना चाहते हैं। कृपया मुझे एक पल दीजिए, फिर मैं आपकी सुनूंगा।",
                InterruptionLevel.STRONG: "मुझे पता है कि आप बोल रहे थे। माफ कीजिए। बस एक पल का समय दीजिए।",
            },
            'bn': {
                InterruptionLevel.DETECTED: "আমি আপনাকে শুনছি। আমাকে শেষ করতে দিন তারপর আপনি বলতে পারেন।",
                InterruptionLevel.MODERATE: "আমি অনুভব করছি আপনি কিছু বলতে চান। আমাকে শেষ করার সময় দিন।",
                InterruptionLevel.STRONG: "আমি জানি আপনি বলছিলেন। দুঃখিত। এক মুহূর্ত দিন।",
            }
        }
        
        lang_messages = messages.get(language, messages['en'])
        return lang_messages.get(level, lang_messages[InterruptionLevel.DETECTED])
    
    def should_acknowledge(self) -> bool:
        """Check if acknowledgement should be sent"""
        level = self.get_interruption_level()
        return level in [InterruptionLevel.MODERATE, InterruptionLevel.STRONG]
    
    def get_metrics(self) -> dict:
        """Get metrics for interruption detection"""
        return {
            'call_id': self.call_id,
            'total_interruptions': len(self.interruption_events),
            'current_session_frames_dropped': self.frames_dropped_during_playback,
            'interruption_level': self.get_interruption_level().value,
            'interruption_history': [
                {
                    'timestamp': e.detected_at.isoformat(),
                    'level': e.interruption_level.value,
                    'frames': e.frames_dropped,
                    'duration_ms': e.duration_ms
                }
                for e in self.interruption_events[-5:]  # Last 5 interruptions
            ]
        }


class InterruptionEvent:
    """Single caller interruption event"""
    
    def __init__(self, detected_at: datetime, frames_dropped: int, 
                 interruption_level: InterruptionLevel, duration_ms: int):
        """
        Initialize interruption event
        
        Args:
            detected_at: When interruption was detected
            frames_dropped: Number of RTP frames dropped
            interruption_level: Classification of interruption
            duration_ms: Approximate duration of attempted speech in milliseconds
        """
        self.detected_at = detected_at
        self.frames_dropped = frames_dropped
        self.interruption_level = interruption_level
        self.duration_ms = duration_ms


def get_or_create_interruption_detector(call_id: str) -> CallerInterruptionDetector:
    """Get or create interruption detector for a call"""
    if not hasattr(get_or_create_interruption_detector, '_detectors'):
        get_or_create_interruption_detector._detectors = {}
    
    if call_id not in get_or_create_interruption_detector._detectors:
        get_or_create_interruption_detector._detectors[call_id] = CallerInterruptionDetector(call_id)
    
    return get_or_create_interruption_detector._detectors[call_id]


def cleanup_interruption_detector(call_id: str):
    """Clean up interruption detector for a call"""
    if hasattr(get_or_create_interruption_detector, '_detectors'):
        if call_id in get_or_create_interruption_detector._detectors:
            del get_or_create_interruption_detector._detectors[call_id]
            logger.info(f"[InterruptionDetector] Cleaned up detector for {call_id}")
