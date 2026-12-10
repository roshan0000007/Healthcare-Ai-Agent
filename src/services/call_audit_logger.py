"""
Call Audit Logger - Structured logging for all call lifecycle events

Logs critical events with call_id, tenant_id, and event metadata.
Used for diagnostics, compliance, and performance monitoring.
"""

import logging
import json
from typing import Optional, Dict, Any
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class AuditEvent(str, Enum):
    """Call lifecycle audit events"""
    # Call initialization
    CALL_SESSION_CREATED = "CALL_SESSION_CREATED"
    CALL_SESSION_DESTROYED = "CALL_SESSION_DESTROYED"
    
    # Greeting & audio setup
    GREETING_STARTED = "GREETING_STARTED"
    GREETING_COMPLETED = "GREETING_COMPLETED"
    AUDIO_INPUT_GATED = "AUDIO_INPUT_GATED"
    AUDIO_INPUT_UNGATED = "AUDIO_INPUT_UNGATED"
    
    # Listening & speech detection
    LISTENING_STARTED = "LISTENING_STARTED"
    LISTENING_PAUSED = "LISTENING_PAUSED"
    SPEECH_STARTED = "SPEECH_STARTED"
    SPEECH_ENDED = "SPEECH_ENDED"
    UTTERANCE_READY = "UTTERANCE_READY"
    
    # STT processing
    STT_STARTED = "STT_STARTED"
    STT_COMPLETED = "STT_COMPLETED"
    STT_FAILED = "STT_FAILED"
    STT_EMPTY_RESULT = "STT_EMPTY_RESULT"
    STT_LOW_CONFIDENCE = "STT_LOW_CONFIDENCE"
    
    # LLM processing
    LLM_STARTED = "LLM_STARTED"
    LLM_COMPLETED = "LLM_COMPLETED"
    LLM_FAILED = "LLM_FAILED"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    
    # TTS processing
    TTS_STARTED = "TTS_STARTED"
    TTS_COMPLETED = "TTS_COMPLETED"
    TTS_FAILED = "TTS_FAILED"
    
    # Playback
    RTP_PLAYBACK_STARTED = "RTP_PLAYBACK_STARTED"
    RTP_PLAYBACK_COMPLETED = "RTP_PLAYBACK_COMPLETED"
    RTP_PLAYBACK_FAILED = "RTP_PLAYBACK_FAILED"
    
    # Conversation flow
    TURN_STARTED = "TURN_STARTED"
    TURN_COMPLETED = "TURN_COMPLETED"
    
    # Booking
    BOOKING_INTENT_DETECTED = "BOOKING_INTENT_DETECTED"
    BOOKING_FIELD_CAPTURED = "BOOKING_FIELD_CAPTURED"
    BOOKING_CONFIRMATION_REQUESTED = "BOOKING_CONFIRMATION_REQUESTED"
    BOOKING_CONFIRMED = "BOOKING_CONFIRMED"
    BOOKING_FAILED = "BOOKING_FAILED"
    BOOKING_PENDING = "BOOKING_PENDING"
    
    # Call end
    CALLER_DISCONNECTED = "CALLER_DISCONNECTED"
    CONVERSATION_HISTORY_SAVED = "CONVERSATION_HISTORY_SAVED"
    CALL_SESSION_FINALIZED = "CALL_SESSION_FINALIZED"
    SESSION_CLEANUP_COMPLETED = "SESSION_CLEANUP_COMPLETED"
    
    # Errors
    ERROR_OCCURRED = "ERROR_OCCURRED"
    CONCURRENT_TURN_DETECTED = "CONCURRENT_TURN_DETECTED"
    DUPLICATE_EVENT = "DUPLICATE_EVENT"


class CallAuditLogger:
    """Structured logging for call events"""
    
    @staticmethod
    def log_event(
        call_id: str,
        event: AuditEvent,
        tenant_id: Optional[int] = None,
        **details
    ) -> None:
        """
        Log a call event with structured metadata
        
        Args:
            call_id: Call identifier
            event: AuditEvent enum
            tenant_id: Tenant ID (optional)
            **details: Additional event-specific details
        """
        try:
            # Build structured log entry
            log_entry = {
                'timestamp': datetime.utcnow().isoformat(),
                'call_id': call_id,
                'event': event.value,
                'tenant_id': tenant_id,
                **details
            }
            
            # Log with appropriate level
            if event in [
                AuditEvent.ERROR_OCCURRED,
                AuditEvent.STT_FAILED,
                AuditEvent.LLM_FAILED,
                AuditEvent.TTS_FAILED,
                AuditEvent.RTP_PLAYBACK_FAILED,
                AuditEvent.BOOKING_FAILED,
            ]:
                log_level = logging.ERROR
                prefix = "❌"
            elif event in [
                AuditEvent.STT_EMPTY_RESULT,
                AuditEvent.STT_LOW_CONFIDENCE,
                AuditEvent.LLM_TIMEOUT,
            ]:
                log_level = logging.WARNING
                prefix = "⚠️ "
            else:
                log_level = logging.INFO
                prefix = "✅"
            
            # Format message
            message = f"[AUDIT] {prefix} {event.value}: {call_id}"
            
            if tenant_id:
                message += f" (tenant={tenant_id})"
            
            # Log with structured data as JSON
            logger.log(log_level, message, extra={'audit_data': log_entry})
        
        except Exception as e:
            logger.error(f"Error logging audit event: {e}")
    
    @staticmethod
    def log_session_created(
        call_id: str,
        tenant_id: int,
        caller_number: str,
        dnid: str
    ) -> None:
        """Log session creation"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.CALL_SESSION_CREATED,
            tenant_id=tenant_id,
            caller_number=caller_number,
            dnid=dnid,
        )
    
    @staticmethod
    def log_greeting_started(call_id: str, tenant_id: int, language: str) -> None:
        """Log greeting started"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.GREETING_STARTED,
            tenant_id=tenant_id,
            language=language,
        )
    
    @staticmethod
    def log_greeting_completed(call_id: str, tenant_id: int, duration_ms: float) -> None:
        """Log greeting completed"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.GREETING_COMPLETED,
            tenant_id=tenant_id,
            duration_ms=duration_ms,
        )
    
    @staticmethod
    def log_listening_started(call_id: str, tenant_id: int) -> None:
        """Log listening started"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.LISTENING_STARTED,
            tenant_id=tenant_id,
        )
    
    @staticmethod
    def log_speech_started(call_id: str) -> None:
        """Log speech started"""
        CallAuditLogger.log_event(call_id, AuditEvent.SPEECH_STARTED)
    
    @staticmethod
    def log_speech_ended(call_id: str, duration_ms: float) -> None:
        """Log speech ended"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.SPEECH_ENDED,
            duration_ms=duration_ms,
        )
    
    @staticmethod
    def log_utterance_ready(
        call_id: str,
        frame_count: int,
        duration_ms: float,
        silence_ms: float
    ) -> None:
        """Log utterance ready for processing"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.UTTERANCE_READY,
            frame_count=frame_count,
            duration_ms=duration_ms,
            silence_ms=silence_ms,
        )
    
    @staticmethod
    def log_stt_started(call_id: str, audio_bytes: int) -> None:
        """Log STT processing started"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.STT_STARTED,
            audio_bytes=audio_bytes,
        )
    
    @staticmethod
    def log_stt_completed(
        call_id: str,
        text: str,
        confidence: float,
        duration_ms: float
    ) -> None:
        """Log STT completed successfully"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.STT_COMPLETED,
            text=text[:100],  # Truncate for log
            confidence=confidence,
            duration_ms=duration_ms,
        )
    
    @staticmethod
    def log_stt_failed(call_id: str, error: str) -> None:
        """Log STT failure"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.STT_FAILED,
            error=str(error)[:200],
        )
    
    @staticmethod
    def log_stt_empty_result(call_id: str) -> None:
        """Log empty STT result"""
        CallAuditLogger.log_event(call_id, AuditEvent.STT_EMPTY_RESULT)
    
    @staticmethod
    def log_stt_low_confidence(call_id: str, confidence: float) -> None:
        """Log low confidence STT result"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.STT_LOW_CONFIDENCE,
            confidence=confidence,
        )
    
    @staticmethod
    def log_llm_started(call_id: str, query_text: str) -> None:
        """Log LLM processing started"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.LLM_STARTED,
            query=query_text[:100],
        )
    
    @staticmethod
    def log_llm_completed(call_id: str, response_text: str, duration_ms: float) -> None:
        """Log LLM completed successfully"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.LLM_COMPLETED,
            response=response_text[:100],
            duration_ms=duration_ms,
        )
    
    @staticmethod
    def log_llm_failed(call_id: str, error: str) -> None:
        """Log LLM failure"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.LLM_FAILED,
            error=str(error)[:200],
        )
    
    @staticmethod
    def log_booking_intent_detected(call_id: str, tenant_id: int) -> None:
        """Log booking intent detected"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.BOOKING_INTENT_DETECTED,
            tenant_id=tenant_id,
        )
    
    @staticmethod
    def log_booking_field_captured(
        call_id: str,
        field_name: str,
        value: str
    ) -> None:
        """Log booking field captured"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.BOOKING_FIELD_CAPTURED,
            field=field_name,
            value=value[:50],  # Truncate
        )
    
    @staticmethod
    def log_booking_confirmed(
        call_id: str,
        tenant_id: int,
        booking_ref: str,
        booking_id: int
    ) -> None:
        """Log booking confirmed"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.BOOKING_CONFIRMED,
            tenant_id=tenant_id,
            booking_ref=booking_ref,
            booking_id=booking_id,
        )
    
    @staticmethod
    def log_conversation_history_saved(
        call_id: str,
        tenant_id: int,
        turn_count: int
    ) -> None:
        """Log conversation history saved"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.CONVERSATION_HISTORY_SAVED,
            tenant_id=tenant_id,
            turn_count=turn_count,
        )
    
    @staticmethod
    def log_caller_disconnected(call_id: str, reason: str = "unknown") -> None:
        """Log caller disconnection"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.CALLER_DISCONNECTED,
            reason=reason,
        )
    
    @staticmethod
    def log_error(call_id: str, error: str) -> None:
        """Log error"""
        CallAuditLogger.log_event(
            call_id,
            AuditEvent.ERROR_OCCURRED,
            error=str(error)[:300],
        )


# Global audit logger instance
_audit_logger = CallAuditLogger()


def get_audit_logger() -> CallAuditLogger:
    """Get audit logger instance"""
    return _audit_logger
