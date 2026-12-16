"""
Error Recovery Handler - Systematic recovery from conversation errors

Handles various error scenarios with appropriate recovery strategies:
- STT failures → Ask for repetition
- LLM timeouts → Use fallback response
- TTS failures → Fallback or retry
- Network errors → Exponential backoff
- Audio gating stuck → Force reset
"""

import logging
import asyncio
from enum import Enum
from typing import Optional, Callable, Coroutine, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ErrorSeverity(str, Enum):
    """Severity of error"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ErrorRecoveryStrategy(str, Enum):
    """Recovery strategy for error"""
    RETRY_SAME = "retry_same"  # Retry with same parameters
    RETRY_EXPONENTIAL = "retry_exponential"  # Retry with exponential backoff
    RETRY_FALLBACK = "retry_fallback"  # Retry with fallback parameters
    ASK_REPEAT = "ask_repeat"  # Ask user to repeat
    FALLBACK_RESPONSE = "fallback_response"  # Use fallback response
    SKIP_PHASE = "skip_phase"  # Skip this phase and continue
    END_CALL = "end_call"  # End call cleanly
    FORCE_RESET = "force_reset"  # Force reset state and continue


class ErrorRecoveryHandler:
    """
    Handles error recovery in conversation flows
    
    Tracks error history per call to prevent endless loops
    Applies increasing backoff and fallback strategies
    """
    
    def __init__(self, call_id: str):
        """
        Initialize error recovery handler
        
        Args:
            call_id: Call identifier
        """
        self.call_id = call_id
        self.error_history: list = []  # Track all errors
        self.phase_error_count: dict = {}  # Errors per phase
        self.last_error_time: Optional[datetime] = None
    
    def record_error(self, phase: str, error_type: str, error_msg: str, 
                    severity: ErrorSeverity = ErrorSeverity.ERROR) -> int:
        """
        Record an error occurrence
        
        Args:
            phase: Which phase of conversation (STT, LLM, TTS, etc.)
            error_type: Type of error (timeout, network, etc.)
            error_msg: Error message
            severity: Severity level
            
        Returns:
            Number of times this phase has errored
        """
        try:
            error_record = {
                'timestamp': datetime.now().isoformat(),
                'phase': phase,
                'error_type': error_type,
                'error_msg': error_msg,
                'severity': severity.value
            }
            
            self.error_history.append(error_record)
            self.last_error_time = datetime.now()
            
            # Track errors per phase
            if phase not in self.phase_error_count:
                self.phase_error_count[phase] = 0
            self.phase_error_count[phase] += 1
            
            phase_error_count = self.phase_error_count[phase]
            
            logger.warning(f"[ErrorRecovery] ⚠️ Error recorded for {self.call_id}")
            logger.warning(f"[ErrorRecovery]    ├─ Phase: {phase}")
            logger.warning(f"[ErrorRecovery]    ├─ Type: {error_type}")
            logger.warning(f"[ErrorRecovery]    ├─ Count in phase: {phase_error_count}")
            logger.warning(f"[ErrorRecovery]    └─ Severity: {severity.value}")
            
            return phase_error_count
        
        except Exception as e:
            logger.error(f"[ErrorRecovery] Error recording error: {e}")
            return 0
    
    def suggest_recovery(self, phase: str, error_type: str) -> ErrorRecoveryStrategy:
        """
        Suggest recovery strategy based on error history
        
        Args:
            phase: Which phase errored
            error_type: Type of error
            
        Returns:
            Suggested ErrorRecoveryStrategy
        """
        try:
            phase_errors = self.phase_error_count.get(phase, 0)
            
            # Strategy based on error type
            if error_type == "timeout":
                if phase_errors >= 2:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: ASK_REPEAT (timeout x{phase_errors})")
                    return ErrorRecoveryStrategy.ASK_REPEAT
                else:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: RETRY_EXPONENTIAL (first timeout)")
                    return ErrorRecoveryStrategy.RETRY_EXPONENTIAL
            
            elif error_type == "network":
                if phase_errors >= 3:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: END_CALL (network error x{phase_errors})")
                    return ErrorRecoveryStrategy.END_CALL
                else:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: RETRY_EXPONENTIAL (network retry)")
                    return ErrorRecoveryStrategy.RETRY_EXPONENTIAL
            
            elif error_type == "empty_result":
                logger.info(f"[ErrorRecovery] 📋 Suggesting: ASK_REPEAT (empty result)")
                return ErrorRecoveryStrategy.ASK_REPEAT
            
            elif error_type == "audio_gating_stuck":
                logger.info(f"[ErrorRecovery] 📋 Suggesting: FORCE_RESET (audio gating stuck)")
                return ErrorRecoveryStrategy.FORCE_RESET
            
            elif error_type == "low_confidence":
                if phase_errors >= 2:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: ASK_REPEAT (low confidence x{phase_errors})")
                    return ErrorRecoveryStrategy.ASK_REPEAT
                else:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: RETRY_SAME (low confidence, first attempt)")
                    return ErrorRecoveryStrategy.RETRY_SAME
            
            else:
                # Default
                if phase_errors >= 2:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: ASK_REPEAT (generic error x{phase_errors})")
                    return ErrorRecoveryStrategy.ASK_REPEAT
                else:
                    logger.info(f"[ErrorRecovery] 📋 Suggesting: RETRY_EXPONENTIAL (generic error, retryable)")
                    return ErrorRecoveryStrategy.RETRY_EXPONENTIAL
        
        except Exception as e:
            logger.error(f"[ErrorRecovery] Error suggesting recovery: {e}")
            return ErrorRecoveryStrategy.ASK_REPEAT
    
    def get_backoff_duration(self, retry_count: int) -> float:
        """
        Get exponential backoff duration in seconds
        
        Args:
            retry_count: Number of retries attempted
            
        Returns:
            Backoff duration in seconds
        """
        # Exponential backoff: 1s, 2s, 4s, 8s, etc. (capped at 10s)
        backoff = min(2 ** retry_count, 10.0)
        logger.debug(f"[ErrorRecovery] ⏳ Backoff duration: {backoff}s (retry #{retry_count})")
        return backoff
    
    async def execute_with_recovery(self,
                                   func: Callable[..., Coroutine[Any, Any, Any]],
                                   phase: str,
                                   error_type: str,
                                   *args,
                                   max_retries: int = 2,
                                   **kwargs) -> Any:
        """
        Execute function with automatic error recovery
        
        Args:
            func: Async function to execute
            phase: Phase name for error tracking
            error_type: Type of error expected
            args: Function arguments
            max_retries: Maximum retry attempts
            kwargs: Function keyword arguments
            
        Returns:
            Function result or None if all retries failed
        """
        retry_count = 0
        
        while retry_count <= max_retries:
            try:
                logger.info(f"[ErrorRecovery] 🚀 Executing {phase} (attempt #{retry_count + 1})")
                result = await func(*args, **kwargs)
                return result
            
            except asyncio.TimeoutError:
                retry_count += 1
                self.record_error(phase, "timeout", f"Timeout on attempt #{retry_count}", ErrorSeverity.WARNING)
                
                if retry_count <= max_retries:
                    backoff = self.get_backoff_duration(retry_count)
                    logger.warning(f"[ErrorRecovery] ⏳ Timeout - backing off {backoff}s before retry")
                    await asyncio.sleep(backoff)
                else:
                    logger.error(f"[ErrorRecovery] ❌ Failed after {max_retries} retries")
                    return None
            
            except Exception as e:
                retry_count += 1
                error_type_actual = type(e).__name__
                self.record_error(phase, error_type_actual, str(e), ErrorSeverity.ERROR)
                
                if retry_count <= max_retries:
                    backoff = self.get_backoff_duration(retry_count)
                    logger.warning(f"[ErrorRecovery] ⚠️ Error: {e} - backing off {backoff}s before retry")
                    await asyncio.sleep(backoff)
                else:
                    logger.error(f"[ErrorRecovery] ❌ Failed after {max_retries} retries")
                    return None
        
        return None
    
    def get_error_summary(self) -> dict:
        """Get summary of errors for this call"""
        total_errors = len(self.error_history)
        critical_errors = sum(1 for e in self.error_history if e['severity'] == 'critical')
        
        return {
            'call_id': self.call_id,
            'total_errors': total_errors,
            'critical_errors': critical_errors,
            'errors_per_phase': self.phase_error_count,
            'error_timeline': self.error_history[-10:],  # Last 10 errors
            'recovery_attempted': len([e for e in self.error_history if 'recovery' in str(e)])
        }
    
    def should_abandon_call(self) -> bool:
        """Check if call should be abandoned due to too many errors"""
        # Abandon if 3+ critical errors
        critical_errors = sum(1 for e in self.error_history if e['severity'] == 'critical')
        if critical_errors >= 3:
            logger.error(f"[ErrorRecovery] 🛑 Abandoning call - {critical_errors} critical errors")
            return True
        
        # Abandon if same phase errors 4+ times
        for phase, count in self.phase_error_count.items():
            if count >= 4:
                logger.error(f"[ErrorRecovery] 🛑 Abandoning call - phase {phase} failed {count} times")
                return True
        
        return False


class ErrorRecoveryContext:
    """Context manager for error recovery during operation"""
    
    def __init__(self, handler: ErrorRecoveryHandler, phase: str):
        """
        Initialize recovery context
        
        Args:
            handler: ErrorRecoveryHandler instance
            phase: Phase name
        """
        self.handler = handler
        self.phase = phase
        self.error_occurred = False
        self.error_message = None
    
    async def __aenter__(self):
        """Enter context"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit context - record error if occurred"""
        if exc_type is not None:
            self.error_occurred = True
            self.error_message = str(exc_val)
            
            error_type = exc_type.__name__
            self.handler.record_error(
                self.phase,
                error_type,
                self.error_message,
                ErrorSeverity.ERROR if exc_type != asyncio.TimeoutError else ErrorSeverity.WARNING
            )
            
            # Return False to propagate exception
            return False
        
        return None


def get_or_create_error_handler(call_id: str) -> ErrorRecoveryHandler:
    """Get or create error handler for a call"""
    if not hasattr(get_or_create_error_handler, '_handlers'):
        get_or_create_error_handler._handlers = {}
    
    if call_id not in get_or_create_error_handler._handlers:
        get_or_create_error_handler._handlers[call_id] = ErrorRecoveryHandler(call_id)
    
    return get_or_create_error_handler._handlers[call_id]


def cleanup_error_handler(call_id: str):
    """Clean up error handler for a call"""
    if hasattr(get_or_create_error_handler, '_handlers'):
        if call_id in get_or_create_error_handler._handlers:
            del get_or_create_error_handler._handlers[call_id]
            logger.info(f"[ErrorRecovery] Cleaned up error handler for {call_id}")
