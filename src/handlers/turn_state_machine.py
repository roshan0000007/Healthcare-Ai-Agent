"""
🎙️ TURN STATE MACHINE - Manages conversation turn states

State Flow: LISTENING → THINKING_AND_SPEAKING → LISTENING
Prevents duplicate LLM/TTS calls and ensures proper buffer management
"""

import logging
from enum import Enum
from typing import Optional, Dict
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class TurnState(Enum):
    """Enumeration of turn states"""
    
    LISTENING = "LISTENING"  # Waiting for caller voice
    THINKING_AND_SPEAKING = "THINKING_AND_SPEAKING"  # Processing LLM + TTS
    RESUMING = "RESUMING"  # RTP transmission complete, preparing to listen


class TurnStateMachine:
    """
    Manages turn state transitions and prevents race conditions
    
    Responsibilities:
    - Enforce strict state transitions
    - Prevent duplicate LLM calls via state locking
    - Track RTP transmission completion
    - Coordinate buffer clearing with state changes
    """
    
    def __init__(self, call_id: str):
        """Initialize state machine for a call
        
        Args:
            call_id: Unique call identifier
        """
        self.call_id = call_id
        self.current_state = TurnState.LISTENING
        self.state_changed_at = datetime.utcnow()
        
        # Transcription tracking
        self.last_transcription_id: Optional[str] = None
        self.transcription_in_flight = False
        self.transcription_start_time: Optional[datetime] = None
        
        # RTP transmission tracking
        self.rtp_transmission_in_progress = False
        self.rtp_frames_sent = 0
        self.rtp_frames_expected = 0
        self.rtp_transmission_start_time: Optional[datetime] = None
        
        # Statistics
        self.turn_count = 0
        self.state_transition_count = 0
        
        logger.info(f"[TurnStateMachine] Initialized for {call_id}")
        logger.info(f"[TurnStateMachine]    Initial state: {TurnState.LISTENING.value}")
    
    def transition_to_thinking_and_speaking(self) -> bool:
        """
        Transition from LISTENING to THINKING_AND_SPEAKING
        
        Only allowed from LISTENING state to prevent duplicate LLM calls
        
        Returns:
            True if transition successful, False if invalid
        """
        if self.current_state != TurnState.LISTENING:
            logger.warning(f"[TurnStateMachine] ❌ Cannot transition to THINKING_AND_SPEAKING from {self.current_state.value}")
            return False
        
        self.current_state = TurnState.THINKING_AND_SPEAKING
        self.state_changed_at = datetime.utcnow()
        self.state_transition_count += 1
        self.turn_count += 1
        
        logger.info(f"[TurnStateMachine] ✅ Transition: LISTENING → THINKING_AND_SPEAKING")
        logger.info(f"[TurnStateMachine]    Turn #{self.turn_count}")
        logger.info(f"[TurnStateMachine]    State change time: {self.state_changed_at.isoformat()}")
        
        return True
    
    def transition_to_resuming(self) -> bool:
        """
        Transition from THINKING_AND_SPEAKING to RESUMING
        
        Only allowed from THINKING_AND_SPEAKING to prevent race conditions
        
        Returns:
            True if transition successful, False if invalid
        """
        if self.current_state != TurnState.THINKING_AND_SPEAKING:
            logger.warning(f"[TurnStateMachine] ❌ Cannot transition to RESUMING from {self.current_state.value}")
            return False
        
        self.current_state = TurnState.RESUMING
        self.state_changed_at = datetime.utcnow()
        
        logger.info(f"[TurnStateMachine] ✅ Transition: THINKING_AND_SPEAKING → RESUMING")
        logger.info(f"[TurnStateMachine]    RTP transmission starting")
        
        # Mark RTP transmission as in-progress
        self.rtp_transmission_in_progress = True
        self.rtp_transmission_start_time = datetime.utcnow()
        
        return True
    
    def transition_to_listening(self) -> bool:
        """
        Transition from RESUMING back to LISTENING
        
        Called after RTP transmission complete and buffer cleared
        
        Returns:
            True if transition successful, False if invalid
        """
        if self.current_state != TurnState.RESUMING:
            logger.warning(f"[TurnStateMachine] ❌ Cannot transition to LISTENING from {self.current_state.value}")
            return False
        
        self.current_state = TurnState.LISTENING
        self.state_changed_at = datetime.utcnow()
        
        # Mark RTP transmission as complete
        self.rtp_transmission_in_progress = False
        transmission_time = (datetime.utcnow() - self.rtp_transmission_start_time).total_seconds()
        
        logger.info(f"[TurnStateMachine] ✅ Transition: RESUMING → LISTENING")
        logger.info(f"[TurnStateMachine]    RTP transmission complete: {self.rtp_frames_sent}/{self.rtp_frames_expected} frames in {transmission_time:.2f}s")
        logger.info(f"[TurnStateMachine]    Ready for next turn")
        
        return True
    
    def mark_transcription_start(self, transcription_id: str) -> bool:
        """
        Mark transcription as in-flight (prevents duplicate calls)
        
        Args:
            transcription_id: Unique ID for this transcription attempt
        
        Returns:
            True if successful, False if already in-flight
        """
        if self.transcription_in_flight:
            logger.warning(f"[TurnStateMachine] ❌ Transcription already in-flight (ID: {self.last_transcription_id})")
            return False
        
        if self.current_state != TurnState.LISTENING:
            logger.warning(f"[TurnStateMachine] ❌ Cannot start transcription in {self.current_state.value} state")
            return False
        
        self.transcription_in_flight = True
        self.last_transcription_id = transcription_id
        self.transcription_start_time = datetime.utcnow()
        
        logger.debug(f"[TurnStateMachine] 🔄 Transcription started: {transcription_id}")
        
        return True
    
    def mark_transcription_complete(self) -> bool:
        """
        Mark transcription as complete
        
        Returns:
            True if successful
        """
        if not self.transcription_in_flight:
            logger.warning(f"[TurnStateMachine] ⚠️  No transcription in-flight")
            return False
        
        transcription_time = (datetime.utcnow() - self.transcription_start_time).total_seconds()
        
        self.transcription_in_flight = False
        
        logger.debug(f"[TurnStateMachine] ✅ Transcription complete: {self.last_transcription_id} ({transcription_time*1000:.0f}ms)")
        
        return True
    
    def mark_rtp_transmission_progress(self, frames_sent: int, frames_expected: int) -> None:
        """
        Update RTP transmission progress
        
        Args:
            frames_sent: Number of frames sent so far
            frames_expected: Total frames to send
        """
        self.rtp_frames_sent = frames_sent
        self.rtp_frames_expected = frames_expected
        
        logger.debug(f"[TurnStateMachine] 📊 RTP progress: {frames_sent}/{frames_expected} frames")
    
    def get_state(self) -> str:
        """Get current state as string"""
        return self.current_state.value
    
    def is_in_listening_state(self) -> bool:
        """Check if currently in LISTENING state"""
        return self.current_state == TurnState.LISTENING
    
    def is_in_thinking_state(self) -> bool:
        """Check if currently in THINKING_AND_SPEAKING state"""
        return self.current_state == TurnState.THINKING_AND_SPEAKING
    
    def is_in_resuming_state(self) -> bool:
        """Check if currently in RESUMING state"""
        return self.current_state == TurnState.RESUMING
    
    def get_stats(self) -> Dict:
        """Get state machine statistics"""
        return {
            'call_id': self.call_id,
            'current_state': self.current_state.value,
            'state_changed_at': self.state_changed_at.isoformat(),
            'turn_count': self.turn_count,
            'state_transitions': self.state_transition_count,
            'transcription_in_flight': self.transcription_in_flight,
            'last_transcription_id': self.last_transcription_id,
            'rtp_transmission_in_progress': self.rtp_transmission_in_progress,
            'rtp_frames_sent': self.rtp_frames_sent,
            'rtp_frames_expected': self.rtp_frames_expected,
        }
    
    def __repr__(self) -> str:
        """String representation"""
        return f"<TurnStateMachine {self.call_id} state={self.current_state.value} turn={self.turn_count}>"


# Global turn state machines
_turn_state_machines: Dict[str, TurnStateMachine] = {}


async def get_turn_state_machine(call_id: str) -> Optional[TurnStateMachine]:
    """Get or create turn state machine for a call
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        TurnStateMachine instance or None
    """
    global _turn_state_machines
    
    if call_id not in _turn_state_machines:
        _turn_state_machines[call_id] = TurnStateMachine(call_id)
    
    return _turn_state_machines.get(call_id)


async def delete_turn_state_machine(call_id: str) -> bool:
    """Delete turn state machine for a call (cleanup)
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        True if deleted, False if not found
    """
    global _turn_state_machines
    
    if call_id in _turn_state_machines:
        logger.info(f"[TurnStateMachine] 🧹 Deleted for {call_id}")
        del _turn_state_machines[call_id]
        return True
    
    return False


def cleanup_all_turn_state_machines() -> int:
    """Clean up all turn state machines (shutdown)
    
    Returns:
        Number of machines cleaned up
    """
    global _turn_state_machines
    
    count = len(_turn_state_machines)
    _turn_state_machines.clear()
    
    logger.info(f"[TurnStateMachine] 🧹 Cleaned up {count} state machines")
    
    return count
