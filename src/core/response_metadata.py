"""
Response Metadata - Tracks response generation state to prevent duplicate TTS

Ensures responses are synthesized exactly once, with clear audit trail.
"""

import logging
from enum import Enum
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class ResponseSynthesisState(str, Enum):
    """State of response synthesis"""
    NOT_STARTED = "NOT_STARTED"
    SYNTHESIZING = "SYNTHESIZING"
    SYNTHESIS_COMPLETE = "SYNTHESIS_COMPLETE"
    SENDING = "SENDING"
    SENT = "SENT"
    PLAYED = "PLAYED"
    FAILED = "FAILED"


class ResponseMetadata:
    """
    Metadata for a single LLM response
    
    Tracks:
    - Response content and state
    - Synthesis completion (prevents duplicate TTS)
    - Transmission status
    - Error information
    
    Usage:
        metadata = ResponseMetadata(response_text="Hello")
        # Pass to LLM orchestrator
        # Orchestrator marks synthesis complete
        try:
            metadata.mark_synthesizing()
            # ... TTS synthesis ...
            metadata.mark_synthesis_complete(audio_bytes)
            # ... RTP transmission ...
            metadata.mark_sent()
            metadata.mark_played()
        except Exception as e:
            metadata.mark_failed(str(e))
    """
    
    def __init__(self, response_id: str, response_text: str, language: str = 'en'):
        """
        Initialize response metadata
        
        Args:
            response_id: Unique response identifier
            response_text: Response text to synthesize
            language: Response language (en, hi, bn, etc.)
        """
        self.response_id = response_id
        self.response_text = response_text
        self.language = language
        
        # State tracking
        self.state = ResponseSynthesisState.NOT_STARTED
        self.audio_bytes: Optional[bytes] = None
        self.error_message: Optional[str] = None
        
        # Timestamps for duration tracking
        self.created_at = datetime.now()
        self.synthesize_started_at: Optional[datetime] = None
        self.synthesis_complete_at: Optional[datetime] = None
        self.sent_at: Optional[datetime] = None
        self.played_at: Optional[datetime] = None
        self.failed_at: Optional[datetime] = None
        
        logger.debug(f"[ResponseMetadata] Created: {response_id[:12]}... (language={language})")
    
    def mark_synthesizing(self) -> bool:
        """Mark synthesis as started"""
        if self.state != ResponseSynthesisState.NOT_STARTED:
            logger.error(f"[ResponseMetadata] ❌ Cannot start synthesis from state {self.state.value}")
            return False
        
        self.state = ResponseSynthesisState.SYNTHESIZING
        self.synthesize_started_at = datetime.now()
        
        logger.info(f"[ResponseMetadata] 🎵 Starting synthesis: {self.response_id[:12]}...")
        return True
    
    def mark_synthesis_complete(self, audio_bytes: bytes) -> bool:
        """
        Mark synthesis as complete
        
        Args:
            audio_bytes: Synthesized audio data
            
        Returns:
            True if marked successfully, False if already synthesized
        """
        if self.state != ResponseSynthesisState.SYNTHESIZING:
            logger.error(f"[ResponseMetadata] ❌ Cannot mark synthesis complete from state {self.state.value}")
            logger.error(f"[ResponseMetadata]    ├─ Response ID: {self.response_id}")
            logger.error(f"[ResponseMetadata]    ├─ Current state: {self.state.value}")
            logger.error(f"[ResponseMetadata]    └─ This prevents duplicate TTS synthesis")
            return False
        
        self.state = ResponseSynthesisState.SYNTHESIS_COMPLETE
        self.audio_bytes = audio_bytes
        self.synthesis_complete_at = datetime.now()
        
        duration_ms = (self.synthesis_complete_at - self.synthesize_started_at).total_seconds() * 1000
        
        logger.info(f"[ResponseMetadata] ✅ Synthesis complete: {self.response_id[:12]}...")
        logger.info(f"[ResponseMetadata]    ├─ Audio size: {len(audio_bytes)} bytes")
        logger.info(f"[ResponseMetadata]    ├─ Synthesis time: {duration_ms:.0f}ms")
        logger.info(f"[ResponseMetadata]    └─ Ready for transmission")
        
        return True
    
    def mark_sending(self) -> bool:
        """Mark audio as being transmitted"""
        if self.state != ResponseSynthesisState.SYNTHESIS_COMPLETE:
            logger.error(f"[ResponseMetadata] ❌ Cannot mark sending from state {self.state.value}")
            return False
        
        self.state = ResponseSynthesisState.SENDING
        logger.debug(f"[ResponseMetadata] 📡 Transmitting: {self.response_id[:12]}...")
        return True
    
    def mark_sent(self) -> bool:
        """Mark audio as sent to caller"""
        if self.state not in [ResponseSynthesisState.SENDING, ResponseSynthesisState.SYNTHESIS_COMPLETE]:
            logger.error(f"[ResponseMetadata] ❌ Cannot mark sent from state {self.state.value}")
            return False
        
        self.state = ResponseSynthesisState.SENT
        self.sent_at = datetime.now()
        
        logger.info(f"[ResponseMetadata] ✅ Audio sent: {self.response_id[:12]}...")
        return True
    
    def mark_played(self) -> bool:
        """Mark audio as played (caller heard it)"""
        if self.state != ResponseSynthesisState.SENT:
            logger.error(f"[ResponseMetadata] ❌ Cannot mark played from state {self.state.value}")
            return False
        
        self.state = ResponseSynthesisState.PLAYED
        self.played_at = datetime.now()
        
        # Calculate total duration from start to finish
        total_duration_ms = (self.played_at - self.created_at).total_seconds() * 1000
        synthesis_duration_ms = (self.synthesis_complete_at - self.synthesize_started_at).total_seconds() * 1000 if self.synthesis_complete_at else 0
        
        logger.info(f"[ResponseMetadata] 📢 Playback complete: {self.response_id[:12]}...")
        logger.info(f"[ResponseMetadata]    ├─ Total latency: {total_duration_ms:.0f}ms")
        logger.info(f"[ResponseMetadata]    ├─ Synthesis time: {synthesis_duration_ms:.0f}ms")
        logger.info(f"[ResponseMetadata]    └─ State: {self.state.value}")
        
        return True
    
    def mark_failed(self, error_message: str) -> bool:
        """
        Mark response as failed
        
        Args:
            error_message: Error description
            
        Returns:
            True if marked successfully
        """
        self.state = ResponseSynthesisState.FAILED
        self.error_message = error_message
        self.failed_at = datetime.now()
        
        logger.error(f"[ResponseMetadata] ❌ Response failed: {self.response_id[:12]}...")
        logger.error(f"[ResponseMetadata]    ├─ State: {self.state.value}")
        logger.error(f"[ResponseMetadata]    ├─ Error: {error_message}")
        logger.error(f"[ResponseMetadata]    └─ Response text: {self.response_text[:60]}...")
        
        return True
    
    def can_synthesize(self) -> bool:
        """Check if synthesis is allowed (not already done)"""
        return self.state == ResponseSynthesisState.NOT_STARTED
    
    def has_synthesis_started(self) -> bool:
        """Check if synthesis has started"""
        return self.state != ResponseSynthesisState.NOT_STARTED
    
    def is_synthesis_complete(self) -> bool:
        """Check if synthesis is complete"""
        return self.state in [
            ResponseSynthesisState.SYNTHESIS_COMPLETE,
            ResponseSynthesisState.SENDING,
            ResponseSynthesisState.SENT,
            ResponseSynthesisState.PLAYED
        ]
    
    def is_failed(self) -> bool:
        """Check if response failed"""
        return self.state == ResponseSynthesisState.FAILED
    
    def get_metrics(self) -> dict:
        """Get performance metrics for this response"""
        metrics = {
            'response_id': self.response_id,
            'state': self.state.value,
            'response_length': len(self.response_text),
            'language': self.language,
            'audio_size_bytes': len(self.audio_bytes) if self.audio_bytes else 0,
        }
        
        # Add timing metrics if available
        if self.synthesize_started_at and self.synthesis_complete_at:
            metrics['synthesis_duration_ms'] = (self.synthesis_complete_at - self.synthesize_started_at).total_seconds() * 1000
        
        if self.created_at and self.sent_at:
            metrics['e2e_latency_ms'] = (self.sent_at - self.created_at).total_seconds() * 1000
        
        if self.created_at and self.played_at:
            metrics['total_latency_ms'] = (self.played_at - self.created_at).total_seconds() * 1000
        
        if self.error_message:
            metrics['error'] = self.error_message
        
        return metrics
    
    def to_dict(self) -> dict:
        """Convert to dictionary for logging/debugging"""
        return {
            'response_id': self.response_id,
            'state': self.state.value,
            'response_text': self.response_text,
            'language': self.language,
            'audio_bytes': len(self.audio_bytes) if self.audio_bytes else 0,
            'error_message': self.error_message,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'synthesis_duration_ms': (self.synthesis_complete_at - self.synthesize_started_at).total_seconds() * 1000 if self.synthesize_started_at and self.synthesis_complete_at else None,
            'metrics': self.get_metrics()
        }
