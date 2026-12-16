"""
Response Guard - Prevents duplicate TTS calls for the same response

Maintains a cache of responses being processed to detect accidental double calls
"""

import logging
import threading
from typing import Dict, Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ResponseGuard:
    """
    Guards against duplicate TTS synthesis for the same response
    
    Tracks responses in-flight to detect if same text is being synthesized twice.
    Uses per-call tracking to avoid false positives when multiple calls happen simultaneously.
    
    Usage:
        guard = ResponseGuard(call_id)
        guard.start_synthesis(response_id, response_text)
        # ... do TTS synthesis ...
        guard.finish_synthesis(response_id)
        
        # If synthesis attempted again:
        guard.start_synthesis(response_id, response_text)  # Raises RuntimeError!
    """
    
    _guards: Dict[str, 'ResponseGuard'] = {}
    _lock = threading.Lock()
    
    def __init__(self, call_id: str):
        """Initialize response guard for a call"""
        self.call_id = call_id
        self.active_responses: Dict[str, dict] = {}  # response_id → {text, started_at}
        self.completed_responses: Dict[str, dict] = {}  # response_id → {text, completed_at}
        
        logger.debug(f"[ResponseGuard] Created for call {call_id}")
    
    def start_synthesis(self, response_id: str, response_text: str) -> bool:
        """
        Mark response synthesis as started
        
        Args:
            response_id: Unique response identifier
            response_text: Response text being synthesized
            
        Returns:
            True if synthesis can proceed, raises RuntimeError if duplicate attempt
            
        Raises:
            RuntimeError: If synthesis already started for this response
        """
        try:
            # Check if already in progress
            if response_id in self.active_responses:
                existing = self.active_responses[response_id]
                started_at = existing['started_at']
                elapsed = (datetime.now() - started_at).total_seconds()
                
                logger.error(f"[ResponseGuard] 🚫 DUPLICATE TTS ATTEMPT DETECTED")
                logger.error(f"[ResponseGuard]    ├─ Call ID: {self.call_id}")
                logger.error(f"[ResponseGuard]    ├─ Response ID: {response_id}")
                logger.error(f"[ResponseGuard]    ├─ Already started: {elapsed:.1f}s ago")
                logger.error(f"[ResponseGuard]    ├─ Original text: {existing['text'][:60]}...")
                logger.error(f"[ResponseGuard]    ├─ New attempt text: {response_text[:60]}...")
                logger.error(f"[ResponseGuard]    └─ This prevents accidental double TTS!")
                
                raise RuntimeError(
                    f"Duplicate TTS attempt for response {response_id} in call {self.call_id}. "
                    f"Synthesis already started {elapsed:.1f}s ago. "
                    f"This indicates a logic error in conversation flow."
                )
            
            # Check if recently completed (within 30 seconds)
            if response_id in self.completed_responses:
                completed = self.completed_responses[response_id]
                completed_at = completed['completed_at']
                elapsed = (datetime.now() - completed_at).total_seconds()
                
                if elapsed < 30:  # Recently completed
                    logger.warning(f"[ResponseGuard] ⚠️ Attempting to re-synthesize recently completed response")
                    logger.warning(f"[ResponseGuard]    ├─ Response ID: {response_id}")
                    logger.warning(f"[ResponseGuard]    ├─ Completed: {elapsed:.1f}s ago")
                    logger.warning(f"[ResponseGuard]    └─ Rejecting to prevent duplicate playback")
                    
                    raise RuntimeError(
                        f"Attempting to re-synthesize recently completed response {response_id}. "
                        f"Synthesis completed {elapsed:.1f}s ago. "
                        f"Use different response_id for new synthesis."
                    )
            
            # Mark as active
            self.active_responses[response_id] = {
                'text': response_text,
                'started_at': datetime.now()
            }
            
            logger.debug(f"[ResponseGuard] ✅ Synthesis started for {response_id}")
            return True
        
        except RuntimeError:
            raise
        except Exception as e:
            logger.error(f"[ResponseGuard] Error in start_synthesis: {e}")
            return False
    
    def finish_synthesis(self, response_id: str) -> bool:
        """
        Mark response synthesis as finished
        
        Args:
            response_id: Unique response identifier
            
        Returns:
            True if marked successfully
        """
        try:
            if response_id not in self.active_responses:
                logger.warning(f"[ResponseGuard] ⚠️ Attempt to finish synthesis for unknown response {response_id}")
                return False
            
            # Move from active to completed
            response_data = self.active_responses.pop(response_id)
            self.completed_responses[response_id] = {
                'text': response_data['text'],
                'started_at': response_data['started_at'],
                'completed_at': datetime.now()
            }
            
            # Clean up old completed responses (older than 60 seconds)
            cutoff_time = datetime.now() - timedelta(seconds=60)
            old_responses = [
                rid for rid, data in self.completed_responses.items()
                if data['completed_at'] < cutoff_time
            ]
            for rid in old_responses:
                del self.completed_responses[rid]
            
            logger.debug(f"[ResponseGuard] ✅ Synthesis finished for {response_id}")
            return True
        
        except Exception as e:
            logger.error(f"[ResponseGuard] Error in finish_synthesis: {e}")
            return False
    
    def cancel_synthesis(self, response_id: str) -> bool:
        """Cancel an in-progress synthesis (on error)"""
        try:
            if response_id in self.active_responses:
                del self.active_responses[response_id]
                logger.info(f"[ResponseGuard] 🚫 Synthesis cancelled for {response_id}")
                return True
            return False
        except Exception as e:
            logger.error(f"[ResponseGuard] Error cancelling synthesis: {e}")
            return False
    
    def get_status(self) -> dict:
        """Get guard status"""
        return {
            'call_id': self.call_id,
            'active_responses': len(self.active_responses),
            'completed_responses': len(self.completed_responses),
        }
    
    @staticmethod
    def get_or_create(call_id: str) -> 'ResponseGuard':
        """Get or create response guard for a call"""
        with ResponseGuard._lock:
            if call_id not in ResponseGuard._guards:
                ResponseGuard._guards[call_id] = ResponseGuard(call_id)
            return ResponseGuard._guards[call_id]
    
    @staticmethod
    def cleanup(call_id: str):
        """Clean up guard for a call"""
        with ResponseGuard._lock:
            if call_id in ResponseGuard._guards:
                del ResponseGuard._guards[call_id]
                logger.info(f"[ResponseGuard] Cleaned up guard for {call_id}")
