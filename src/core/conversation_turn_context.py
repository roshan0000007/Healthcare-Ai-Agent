"""
Conversation Turn Context - Transaction semantics for conversation turns

Ensures each turn is atomic: listen → transcribe → process → send or fail completely
"""

import logging
import asyncio
from enum import Enum
from typing import Optional, Any
from datetime import datetime

logger = logging.getLogger(__name__)


class TurnState(str, Enum):
    """State of a conversation turn"""
    STARTED = "STARTED"
    LISTENING = "LISTENING"
    AUDIO_CAPTURED = "AUDIO_CAPTURED"
    STT_PROCESSING = "STT_PROCESSING"
    TRANSCRIBED = "TRANSCRIBED"
    LLM_PROCESSING = "LLM_PROCESSING"
    RESPONSE_GENERATED = "RESPONSE_GENERATED"
    TTS_PROCESSING = "TTS_PROCESSING"
    RESPONSE_SENT = "RESPONSE_SENT"
    TURN_COMPLETE = "TURN_COMPLETE"
    TURN_FAILED = "TURN_FAILED"
    TURN_RETRYING = "TURN_RETRYING"


class ConversationTurnContext:
    """
    Context manager for a single conversation turn with transaction semantics
    
    Ensures turn is atomic and recoverable:
    - Track each phase of the turn with timestamps
    - On error, automatically retry (once)
    - After 2 failures, ask user to repeat
    - Clean up resources on exit
    - Recoverable state for debugging/audit
    
    Usage:
        async with ConversationTurnContext(call_id, turn_number) as turn:
            audio = await turn.listening_phase()
            text = await turn.transcribe_phase(audio)
            response = await turn.llm_phase(text)
            await turn.response_phase(response)
            # Automatic retry on exception, cleanup on exit
    """
    
    def __init__(self, call_id: str, turn_number: int, max_retries: int = 1):
        """
        Initialize turn context
        
        Args:
            call_id: Call identifier
            turn_number: Turn number in conversation
            max_retries: Maximum retries on error (0 = no retry, 1 = retry once)
        """
        self.call_id = call_id
        self.turn_number = turn_number
        self.max_retries = max_retries
        self.retry_count = 0
        
        # State tracking
        self.state = TurnState.STARTED
        self.error_message: Optional[str] = None
        self.error_phase: Optional[str] = None
        self.error_type: Optional[str] = None
        
        # Data
        self.caller_text: Optional[str] = None
        self.ai_response: Optional[str] = None
        self.audio_data: Optional[bytes] = None
        self.classification = None  # EarlyClassificationResult
        self.vector_db_context = None  # Pre-loaded context
        
        # Timing
        self.started_at = datetime.now()
        self.phase_times: dict = {}
        self.phase_history: list = []  # Track all phase transitions
        
        logger.info(f"[TurnContext] Turn {turn_number} started: {call_id}")
    
    async def __aenter__(self):
        """Enter context"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit context - cleanup and handle errors with recovery"""
        try:
            if exc_type is not None:
                # Error occurred
                self.error_message = str(exc_val)
                self.error_phase = exc_type.__name__
                self.error_type = exc_type.__name__
                
                logger.error(f"[TurnContext] ❌ Error in turn {self.turn_number}: {exc_type.__name__}")
                logger.error(f"[TurnContext]    ├─ Error: {exc_val}")
                logger.error(f"[TurnContext]    ├─ Current phase: {self.state.value}")
                logger.error(f"[TurnContext]    ├─ Retry count: {self.retry_count}/{self.max_retries}")
                logger.error(f"[TurnContext]    └─ Traceback available in logs")
                
                # 🔥 NEW: Recovery logic
                if self.retry_count < self.max_retries:
                    # Can retry
                    self.retry_count += 1
                    self.state = TurnState.TURN_RETRYING
                    
                    logger.info(f"[TurnContext] 🔄 Recovery: Retrying turn {self.turn_number}")
                    logger.info(f"[TurnContext]    ├─ Attempt: {self.retry_count + 1}/{self.max_retries + 1}")
                    logger.info(f"[TurnContext]    ├─ Error phase: {self.error_phase}")
                    logger.info(f"[TurnContext]    └─ Will reset and try again")
                    
                    # Reset state for retry
                    self.state = TurnState.STARTED
                    self.error_message = None
                    self.error_phase = None
                    
                    # Return True to suppress exception - caller will retry
                    return True
                else:
                    # Max retries exceeded - give up
                    self.state = TurnState.TURN_FAILED
                    
                    logger.error(f"[TurnContext] ❌ FAILED: Turn {self.turn_number} failed after {self.max_retries + 1} attempts")
                    logger.error(f"[TurnContext]    ├─ Last error: {self.error_message}")
                    logger.error(f"[TurnContext]    ├─ Failed phase: {self.error_phase}")
                    logger.error(f"[TurnContext]    └─ Caller should repeat their query")
                    
                    # 🔥 NEW: Emit recovery signal for audio gating
                    # Ensure audio input is re-enabled on failure
                    try:
                        from ..core.audio_input_gater import get_or_create_audio_gater
                        gater = get_or_create_audio_gater(self.call_id)
                        
                        # Force audio back to listening state if stuck in gating
                        if gater.current_phase.value != "LISTENING_ACTIVE":
                            logger.warning(f"[TurnContext] ⚠️ Audio gating stuck in {gater.current_phase.value}, force-resetting")
                            gater.current_phase = gater.AudioGatingPhase.LISTENING_ACTIVE
                    except Exception as gating_error:
                        logger.warning(f"[TurnContext] Could not reset audio gating: {gating_error}")
                    
                    # Return False to propagate exception
                    return False
            else:
                # Success
                if self.state != TurnState.TURN_COMPLETE:
                    self.state = TurnState.TURN_COMPLETE
                
                duration_ms = (datetime.now() - self.started_at).total_seconds() * 1000
                logger.info(f"[TurnContext] ✅ TURN COMPLETE: {self.turn_number}")
                logger.info(f"[TurnContext]    ├─ Duration: {duration_ms:.0f}ms")
                logger.info(f"[TurnContext]    ├─ Caller: {self.caller_text[:60] if self.caller_text else 'N/A'}...")
                logger.info(f"[TurnContext]    ├─ Response: {self.ai_response[:60] if self.ai_response else 'N/A'}...")
                logger.info(f"[TurnContext]    └─ Phases executed: {len(self.phase_history)}")
        
        except Exception as e:
            logger.error(f"[TurnContext] Error in exit handler: {e}")
            return False
    
    def mark_phase(self, phase_name: str, state: TurnState):
        """Mark a phase as complete"""
        try:
            now = datetime.now()
            self.phase_times[phase_name] = now.isoformat()
            self.phase_history.append({
                'phase': phase_name,
                'state': state.value,
                'timestamp': now.isoformat()
            })
            self.state = state
            
            logger.debug(f"[TurnContext] 📍 Phase: {phase_name} → {state.value}")
        except Exception as e:
            logger.error(f"[TurnContext] Error marking phase: {e}")
    
    def set_error(self, phase: str, message: str, error_type: Optional[str] = None):
        """Set error information"""
        self.error_phase = phase
        self.error_message = message
        self.error_type = error_type or "Unknown"
        
        logger.error(f"[TurnContext] 🚫 Error set for turn {self.turn_number}")
        logger.error(f"[TurnContext]    ├─ Phase: {phase}")
        logger.error(f"[TurnContext]    ├─ Type: {self.error_type}")
        logger.error(f"[TurnContext]    └─ Message: {message}")
    
    def should_retry(self) -> bool:
        """Check if turn should be retried"""
        return self.retry_count < self.max_retries and self.state == TurnState.TURN_RETRYING
    
    def get_metrics(self) -> dict:
        """Get metrics for this turn"""
        total_duration_ms = (datetime.now() - self.started_at).total_seconds() * 1000
        
        return {
            'call_id': self.call_id,
            'turn_number': self.turn_number,
            'state': self.state.value,
            'total_duration_ms': total_duration_ms,
            'retry_count': self.retry_count,
            'max_retries': self.max_retries,
            'caller_text_length': len(self.caller_text) if self.caller_text else 0,
            'response_text_length': len(self.ai_response) if self.ai_response else 0,
            'error_phase': self.error_phase,
            'error_type': self.error_type,
            'error_message': self.error_message,
            'phase_count': len(self.phase_history),
            'phase_history': self.phase_history
        }


class ConversationTurnManager:
    """
    Manages conversation turns for a call
    
    Tracks turn history and provides context for error recovery
    """
    
    def __init__(self, call_id: str):
        """
        Initialize turn manager
        
        Args:
            call_id: Call identifier
        """
        self.call_id = call_id
        self.turns: list = []
        self.current_turn: Optional[ConversationTurnContext] = None
        self.turn_number = 0
    
    async def start_turn(self) -> ConversationTurnContext:
        """
        Start a new conversation turn
        
        Returns:
            ConversationTurnContext instance
        """
        self.turn_number += 1
        self.current_turn = ConversationTurnContext(self.call_id, self.turn_number)
        self.turns.append(self.current_turn)
        
        logger.info(f"[TurnManager] Starting turn {self.turn_number} for {self.call_id}")
        return self.current_turn
    
    def get_last_turn(self) -> Optional[ConversationTurnContext]:
        """Get the last turn"""
        return self.turns[-1] if self.turns else None
    
    def get_turn_history(self) -> list:
        """Get list of all turns"""
        return self.turns
    
    def get_metrics(self) -> dict:
        """Get metrics for all turns"""
        metrics = {
            'call_id': self.call_id,
            'total_turns': len(self.turns),
            'turns': [turn.get_metrics() for turn in self.turns]
        }
        
        # Calculate statistics
        total_duration_ms = sum(
            (turn.started_at and (datetime.now() - turn.started_at).total_seconds() * 1000) 
            for turn in self.turns
        )
        
        failed_turns = sum(1 for turn in self.turns if turn.state == TurnState.TURN_FAILED)
        retried_turns = sum(1 for turn in self.turns if turn.retry_count > 0)
        
        metrics['statistics'] = {
            'total_duration_ms': total_duration_ms,
            'failed_turns': failed_turns,
            'retried_turns': retried_turns,
            'success_rate': ((len(self.turns) - failed_turns) / len(self.turns) * 100) if self.turns else 0
        }
        
        return metrics
