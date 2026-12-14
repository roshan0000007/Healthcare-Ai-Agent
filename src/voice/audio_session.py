"""
Audio Session Management with Strict Half-Duplex Audio State Machine
Manages language selection, locking, and state for individual call sessions
Implements strict audio input gating during AI playback and processing
"""

import logging
import asyncio
from typing import Optional, Dict, List
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class AudioState(Enum):
    """
    Strict audio state machine states.
    
    Only LISTENING and explicitly authorized DTMF input should accept caller input.
    During all other states, normal caller audio must be blocked.
    """
    INITIALIZING = "INITIALIZING"              # Initial state, audio gated
    DTMF_SELECTION = "DTMF_SELECTION"         # Waiting for DTMF input, caller audio gated
    GREETING = "GREETING"                     # Playing greeting, audio gated
    LISTENING = "LISTENING"                   # Accepting caller input, audio OPEN
    PROCESSING_STT = "PROCESSING_STT"         # STT in progress, audio gated
    PROCESSING_INTENT = "PROCESSING_INTENT"   # Intent routing in progress, audio gated
    PROCESSING_LLM = "PROCESSING_LLM"         # LLM processing in progress, audio gated
    PROCESSING_TOOL = "PROCESSING_TOOL"       # Tool execution in progress, audio gated
    GENERATING_TTS = "GENERATING_TTS"         # TTS synthesis in progress, audio gated
    PLAYING_RESPONSE = "PLAYING_RESPONSE"     # Audio response being transmitted, audio gated
    WAITING_FOR_NEXT_TURN = "WAITING_FOR_NEXT_TURN"  # Transition state, audio gated
    TRANSFERRING = "TRANSFERRING"             # Operator/emergency transfer, audio gated
    COMPLETED = "COMPLETED"                   # Call completed, audio gated
    TERMINATED = "TERMINATED"                 # Call terminated, audio gated


class AudioGateReason(Enum):
    """Reasons why audio input is gated (blocked)"""
    LANGUAGE_NOT_SELECTED = "LANGUAGE_NOT_SELECTED"
    DTMF_SELECTION_ACTIVE = "DTMF_SELECTION_ACTIVE"
    GREETING_PLAYBACK = "GREETING_PLAYBACK"
    STT_PROCESSING = "STT_PROCESSING"
    INTENT_PROCESSING = "INTENT_PROCESSING"
    LLM_PROCESSING = "LLM_PROCESSING"
    TOOL_EXECUTION = "TOOL_EXECUTION"
    TTS_SYNTHESIS = "TTS_SYNTHESIS"
    AI_PLAYBACK = "AI_PLAYBACK"
    TRANSFER_IN_PROGRESS = "TRANSFER_IN_PROGRESS"
    CALL_COMPLETED = "CALL_COMPLETED"
    CALL_TERMINATED = "CALL_TERMINATED"


# Global dictionary to track audio sessions per call
_audio_sessions: Dict[str, 'AudioSession'] = {}
_audio_sessions_lock = asyncio.Lock()


class AudioSession:
    """
    Manages audio and language state for a single call with strict half-duplex audio gating.
    
    Key Features:
    - Language selection and locking
    - Strict audio input gating (mute/unmute) with proper state machine
    - Audio state tracking with logging
    - Stale audio buffer management
    - VAD-ready architecture
    - Per-call audio frame queuing and discarding
    
    State Transitions:
    INITIALIZING
      → DTMF_SELECTION (after initialization)
        → GREETING (after DTMF, playing greeting)
          → LISTENING (after greeting finishes)
            ↔ LISTENING ↔ PROCESSING_STT
            ↔ PROCESSING_STT ↔ PROCESSING_INTENT
            ↔ PROCESSING_INTENT ↔ PROCESSING_LLM
            ↔ PROCESSING_LLM ↔ PROCESSING_TOOL
            ↔ PROCESSING_TOOL ↔ GENERATING_TTS
            ↔ GENERATING_TTS ↔ PLAYING_RESPONSE
            ↔ PLAYING_RESPONSE ↔ WAITING_FOR_NEXT_TURN
            ↔ WAITING_FOR_NEXT_TURN ↔ LISTENING
      → TRANSFERRING (emergency or agent request)
        → COMPLETED or TERMINATED
      → TERMINATED (on call hangup)
    """
    
    def __init__(self, call_id: str, language: str = "en"):
        """
        Initialize audio session for a call with strict audio gating.
        
        Args:
            call_id: Unique call identifier
            language: Initial language (default: 'en')
        """
        self.call_id = call_id
        self.language = language
        self.language_selected = False
        self.language_locked = False
        
        # State machine
        self.current_state = AudioState.INITIALIZING
        self.state_transition_history: List[tuple] = []  # List of (old_state, new_state, timestamp, reason)
        
        # Audio gating (strict half-duplex)
        self.audio_input_gated = True  # Start with audio input gated (blocked)
        self.gating_reason = AudioGateReason.LANGUAGE_NOT_SELECTED
        
        # Threading/async safety
        self.audio_gate_lock = asyncio.Lock()
        self.state_lock = asyncio.Lock()
        
        # Stale audio prevention
        self.rx_audio_buffer: List[bytes] = []  # Incoming audio frames from RTP
        self.rx_buffer_lock = asyncio.Lock()
        self.last_utterance_start: Optional[datetime] = None
        self.turn_id = 0
        self.response_id = 0
        
        # Audio statistics
        self.created_at = datetime.utcnow()
        self.language_selected_at: Optional[datetime] = None
        self.frames_received_total = 0
        self.frames_discarded_total = 0
        self.frames_processed_total = 0
        
        # Timing
        self.last_listening_start: Optional[datetime] = None
        self.last_tts_start: Optional[datetime] = None
        
        logger.info(
            f"[AUDIO-STATE] INITIALIZING call={self.call_id} language={language} "
            f"audio_state={self.current_state.value} gated=True reason=LANGUAGE_NOT_SELECTED"
        )
    
    async def transition_state(
        self,
        new_state: AudioState,
        reason: str = "",
        gating_reason: Optional[AudioGateReason] = None
    ) -> bool:
        """
        Transition audio state with atomic lock and logging.
        
        Validates state transitions and prevents invalid state changes.
        Updates audio gating based on new state.
        
        Args:
            new_state: Target audio state
            reason: Human-readable reason for transition
            gating_reason: Reason audio is gated (if gated)
        
        Returns:
            True if transition successful, False if invalid
        """
        async with self.state_lock:
            old_state = self.current_state
            
            # Validate transition
            if not self._is_valid_transition(old_state, new_state):
                logger.warning(
                    f"[AUDIO-STATE] Invalid transition for {self.call_id}: "
                    f"{old_state.value} → {new_state.value}"
                )
                return False
            
            # Update gating based on new state
            new_gated = self._should_audio_be_gated(new_state)
            new_reason = gating_reason or self._get_default_gating_reason(new_state)
            
            # Store transition history
            self.state_transition_history.append((
                old_state,
                new_state,
                datetime.utcnow(),
                reason
            ))
            
            # Perform transition
            self.current_state = new_state
            
            if new_gated != self.audio_input_gated:
                self.audio_input_gated = new_gated
                self.gating_reason = new_reason
            
            gate_status = "GATED" if self.audio_input_gated else "OPEN"
            
            logger.info(
                f"[AUDIO-STATE] Transition: {self.call_id} "
                f"{old_state.value} → {new_state.value} | "
                f"audio={gate_status} reason={new_reason.value if isinstance(new_reason, AudioGateReason) else new_reason} | "
                f"{reason}"
            )
            
            return True
    
    def _is_valid_transition(self, from_state: AudioState, to_state: AudioState) -> bool:
        """
        Validate state transition is allowed.
        
        Args:
            from_state: Current state
            to_state: Target state
        
        Returns:
            True if transition is valid
        """
        # Same state is always allowed (idempotent)
        if from_state == to_state:
            return True
        
        # Terminal states: no transitions out
        if from_state in (AudioState.COMPLETED, AudioState.TERMINATED):
            return False
        
        # From INITIALIZING: can go to DTMF_SELECTION
        if from_state == AudioState.INITIALIZING:
            return to_state in (AudioState.DTMF_SELECTION, AudioState.TERMINATED)
        
        # From DTMF_SELECTION: can go to GREETING or LISTENING (or TERMINATED)
        if from_state == AudioState.DTMF_SELECTION:
            return to_state in (AudioState.GREETING, AudioState.LISTENING, AudioState.TERMINATED)
        
        # From GREETING: can go to LISTENING or TERMINATED
        if from_state == AudioState.GREETING:
            return to_state in (AudioState.LISTENING, AudioState.TERMINATED)
        
        # From LISTENING: can go to PROCESSING_STT or TERMINATED
        if from_state == AudioState.LISTENING:
            return to_state in (AudioState.PROCESSING_STT, AudioState.TERMINATED)
        
        # From PROCESSING_STT: can go to PROCESSING_INTENT or LISTENING
        if from_state == AudioState.PROCESSING_STT:
            return to_state in (AudioState.PROCESSING_INTENT, AudioState.LISTENING, AudioState.WAITING_FOR_NEXT_TURN, AudioState.TERMINATED)
        
        # From PROCESSING_INTENT: can go to PROCESSING_LLM, TRANSFERRING, or LISTENING
        if from_state == AudioState.PROCESSING_INTENT:
            return to_state in (
                AudioState.PROCESSING_LLM,
                AudioState.TRANSFERRING,
                AudioState.LISTENING,
                AudioState.WAITING_FOR_NEXT_TURN,
                AudioState.TERMINATED
            )
        
        # From PROCESSING_LLM: can go to PROCESSING_TOOL, GENERATING_TTS, or LISTENING
        if from_state == AudioState.PROCESSING_LLM:
            return to_state in (
                AudioState.PROCESSING_TOOL,
                AudioState.GENERATING_TTS,
                AudioState.LISTENING,
                AudioState.WAITING_FOR_NEXT_TURN,
                AudioState.TERMINATED
            )
        
        # From PROCESSING_TOOL: can go to PROCESSING_LLM, GENERATING_TTS, or LISTENING
        if from_state == AudioState.PROCESSING_TOOL:
            return to_state in (
                AudioState.PROCESSING_LLM,
                AudioState.GENERATING_TTS,
                AudioState.LISTENING,
                AudioState.WAITING_FOR_NEXT_TURN,
                AudioState.TERMINATED
            )
        
        # From GENERATING_TTS: can go to PLAYING_RESPONSE or LISTENING
        if from_state == AudioState.GENERATING_TTS:
            return to_state in (
                AudioState.PLAYING_RESPONSE,
                AudioState.LISTENING,
                AudioState.WAITING_FOR_NEXT_TURN,
                AudioState.TERMINATED
            )
        
        # From PLAYING_RESPONSE: can go to WAITING_FOR_NEXT_TURN or LISTENING
        if from_state == AudioState.PLAYING_RESPONSE:
            return to_state in (
                AudioState.WAITING_FOR_NEXT_TURN,
                AudioState.LISTENING,
                AudioState.TERMINATED
            )
        
        # From WAITING_FOR_NEXT_TURN: can go to LISTENING or TERMINATED
        if from_state == AudioState.WAITING_FOR_NEXT_TURN:
            return to_state in (AudioState.LISTENING, AudioState.TERMINATED)
        
        # From TRANSFERRING: can go to COMPLETED, TERMINATED, or LISTENING
        if from_state == AudioState.TRANSFERRING:
            return to_state in (AudioState.COMPLETED, AudioState.TERMINATED, AudioState.LISTENING)
        
        # Other transitions not allowed
        return False
    
    def _should_audio_be_gated(self, state: AudioState) -> bool:
        """
        Determine if audio input should be gated (blocked) for a state.
        
        Only LISTENING state should allow audio input.
        
        Args:
            state: Audio state to check
        
        Returns:
            True if audio should be gated
        """
        # Only LISTENING allows audio input
        return state != AudioState.LISTENING
    
    def _get_default_gating_reason(self, state: AudioState) -> AudioGateReason:
        """
        Get default gating reason for a state.
        
        Args:
            state: Audio state
        
        Returns:
            Default gating reason
        """
        reason_map = {
            AudioState.INITIALIZING: AudioGateReason.LANGUAGE_NOT_SELECTED,
            AudioState.DTMF_SELECTION: AudioGateReason.DTMF_SELECTION_ACTIVE,
            AudioState.GREETING: AudioGateReason.GREETING_PLAYBACK,
            AudioState.LISTENING: AudioGateReason.LANGUAGE_NOT_SELECTED,  # Won't be used (not gated)
            AudioState.PROCESSING_STT: AudioGateReason.STT_PROCESSING,
            AudioState.PROCESSING_INTENT: AudioGateReason.INTENT_PROCESSING,
            AudioState.PROCESSING_LLM: AudioGateReason.LLM_PROCESSING,
            AudioState.PROCESSING_TOOL: AudioGateReason.TOOL_EXECUTION,
            AudioState.GENERATING_TTS: AudioGateReason.TTS_SYNTHESIS,
            AudioState.PLAYING_RESPONSE: AudioGateReason.AI_PLAYBACK,
            AudioState.WAITING_FOR_NEXT_TURN: AudioGateReason.AI_PLAYBACK,
            AudioState.TRANSFERRING: AudioGateReason.TRANSFER_IN_PROGRESS,
            AudioState.COMPLETED: AudioGateReason.CALL_COMPLETED,
            AudioState.TERMINATED: AudioGateReason.CALL_TERMINATED,
        }
        return reason_map.get(state, AudioGateReason.LANGUAGE_NOT_SELECTED)
    
    async def discard_rx_buffer(self) -> int:
        """
        Discard all stale audio frames from receive buffer.
        Call this before transitioning to LISTENING to clear old audio.
        
        Returns:
            Number of frames discarded
        """
        async with self.rx_buffer_lock:
            discarded = len(self.rx_audio_buffer)
            self.rx_audio_buffer.clear()
            self.frames_discarded_total += discarded
            
            if discarded > 0:
                logger.info(
                    f"[AUDIO-RX] Flushed receive buffer for {self.call_id}: "
                    f"discarded={discarded} total_discarded={self.frames_discarded_total}"
                )
            
            return discarded
    
    async def queue_rx_frame(self, audio_frame: bytes) -> bool:
        """
        Queue incoming audio frame from RTP for processing.
        Only queues if audio input is not gated.
        
        Args:
            audio_frame: PCM audio frame bytes
        
        Returns:
            True if queued, False if discarded (gated)
        """
        async with self.rx_buffer_lock:
            if self.audio_input_gated:
                self.frames_discarded_total += 1
                logger.debug(
                    f"[AUDIO-GATE] INPUT_BLOCKED call={self.call_id} "
                    f"reason={self.gating_reason.value} state={self.current_state.value}"
                )
                return False
            
            # Audio input is open
            self.rx_audio_buffer.append(audio_frame)
            self.frames_received_total += 1
            return True
    
    async def get_buffered_audio(self, max_frames: Optional[int] = None) -> bytes:
        """
        Get accumulated audio from receive buffer.
        
        Args:
            max_frames: Maximum frames to return (None = all)
        
        Returns:
            Concatenated audio bytes
        """
        async with self.rx_buffer_lock:
            if max_frames:
                frames = self.rx_audio_buffer[:max_frames]
            else:
                frames = self.rx_audio_buffer
            
            audio = b''.join(frames)
            self.frames_processed_total += len(frames)
            return audio
    
    async def clear_buffered_audio(self) -> None:
        """Clear receive buffer after processing."""
        async with self.rx_buffer_lock:
            self.rx_audio_buffer.clear()
    
    def select_language(self, language: str) -> bool:
        """
        Select language for the call (can be changed before lock).
        
        Args:
            language: Language code ('en', 'hi', 'bn')
        
        Returns:
            True if successful, False if already locked
        """
        if self.language_locked:
            logger.warning(
                f"[AUDIO-LANGUAGE] Cannot change language for {self.call_id}: "
                f"already locked ({self.language})"
            )
            return False
        
        self.language = language
        self.language_selected = True
        self.language_selected_at = datetime.utcnow()
        
        logger.info(f"[AUDIO-LANGUAGE] Language selected: {self.call_id} → {language}")
        return True
    
    def lock_call_language(self, language: str) -> bool:
        """
        Lock language for the entire call (cannot be changed after this).
        
        Args:
            language: Language code to lock
        
        Returns:
            True if successful
        """
        if self.language_locked:
            logger.warning(
                f"[AUDIO-LANGUAGE] Language already locked for {self.call_id}: {self.language}"
            )
            return False
        
        self.language = language
        self.language_locked = True
        self.language_selected = True
        self.language_selected_at = datetime.utcnow()
        
        logger.info(
            f"[AUDIO-LANGUAGE] 🔒 Language LOCKED: {self.call_id} → {language}"
        )
        return True
    
    async def unlock_audio_input_atomic(self) -> bool:
        """
        Atomically unblock audio input (after language is selected).
        
        Prevents race condition where multiple coroutines try to unblock simultaneously.
        
        Returns:
            True if successful
        """
        async with self.audio_gate_lock:
            if self.audio_input_gated:
                self.audio_input_gated = False
                self.gating_reason = AudioGateReason.LANGUAGE_NOT_SELECTED
                logger.info(
                    f"[AUDIO-GATE] INPUT_ENABLED call={self.call_id} "
                    f"state={self.current_state.value}"
                )
                return True
            
            logger.debug(f"[AUDIO-GATE] Audio input already unblocked: {self.call_id}")
            return True
    
    async def gate_audio_input_atomic(
        self,
        reason: AudioGateReason = AudioGateReason.AI_PLAYBACK
    ) -> bool:
        """
        Atomically block audio input.
        
        Args:
            reason: Reason audio is being gated
        
        Returns:
            True if successful
        """
        async with self.audio_gate_lock:
            if not self.audio_input_gated:
                self.audio_input_gated = True
                self.gating_reason = reason
                logger.info(
                    f"[AUDIO-GATE] INPUT_BLOCKED call={self.call_id} "
                    f"state={self.current_state.value} reason={reason.value}"
                )
                return True
            
            logger.debug(f"[AUDIO-GATE] Audio input already blocked: {self.call_id}")
            return True
    
    def get_state(self) -> dict:
        """
        Get current session state.
        
        Returns:
            Dictionary with session state
        """
        return {
            'call_id': self.call_id,
            'language': self.language,
            'language_selected': self.language_selected,
            'language_locked': self.language_locked,
            'current_state': self.current_state.value,
            'audio_input_gated': self.audio_input_gated,
            'gating_reason': self.gating_reason.value,
            'created_at': self.created_at.isoformat(),
            'language_selected_at': self.language_selected_at.isoformat() if self.language_selected_at else None,
            'duration_seconds': (datetime.utcnow() - self.created_at).total_seconds(),
            'turn_id': self.turn_id,
            'response_id': self.response_id,
            'frames_received': self.frames_received_total,
            'frames_discarded': self.frames_discarded_total,
            'frames_processed': self.frames_processed_total,
            'state_history': [
                {
                    'old_state': str(old.value),
                    'new_state': str(new.value),
                    'timestamp': ts.isoformat(),
                    'reason': reason
                }
                for old, new, ts, reason in self.state_transition_history[-10:]  # Last 10 transitions
            ]
        }
    
    def __repr__(self) -> str:
        """String representation"""
        status = "🔒" if self.language_locked else ("✅" if self.language_selected else "⏳")
        gated = "🔇" if self.audio_input_gated else "🔊"
        return f"<AudioSession {self.call_id} lang={self.language} {status} state={self.current_state.value} {gated}>"


async def create_audio_session(call_id: str, language: str = "en") -> AudioSession:
    """
    Create a new audio session for a call.
    
    Args:
        call_id: Unique call identifier
        language: Initial language
    
    Returns:
        AudioSession instance
    """
    global _audio_sessions
    
    async with _audio_sessions_lock:
        # Idempotency: return existing if already created
        if call_id in _audio_sessions:
            logger.info(f"[AUDIO-SESSION] Returning existing session: {call_id}")
            return _audio_sessions[call_id]
        
        session = AudioSession(call_id, language)
        _audio_sessions[call_id] = session
        
        logger.info(f"[AUDIO-SESSION] ✅ Created: {call_id}")
        return session


async def get_audio_session(call_id: str) -> Optional[AudioSession]:
    """
    Get audio session for a call.
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        AudioSession instance or None if not found
    """
    global _audio_sessions
    
    async with _audio_sessions_lock:
        session = _audio_sessions.get(call_id)
        
        if not session:
            logger.debug(f"[AUDIO-SESSION] ⚠️ Not found: {call_id}")
        
        return session


async def delete_audio_session(call_id: str) -> bool:
    """
    Delete audio session for a call (cleanup).
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        True if deleted, False if not found
    """
    global _audio_sessions
    
    async with _audio_sessions_lock:
        if call_id in _audio_sessions:
            del _audio_sessions[call_id]
            logger.info(f"[AUDIO-SESSION] 🧹 Deleted: {call_id}")
            return True
        
        logger.warning(f"[AUDIO-SESSION] ⚠️ Not found for deletion: {call_id}")
        return False


def get_all_sessions() -> Dict[str, AudioSession]:
    """
    Get all active audio sessions.
    
    Returns:
        Dictionary of all sessions
    """
    global _audio_sessions
    return _audio_sessions.copy()


def get_session_count() -> int:
    """
    Get count of active audio sessions.
    
    Returns:
        Number of active sessions
    """
    global _audio_sessions
    return len(_audio_sessions)


def get_sessions_summary() -> dict:
    """
    Get summary of all active sessions.
    
    Returns:
        Summary dictionary
    """
    global _audio_sessions
    
    total_sessions = len(_audio_sessions)
    locked_sessions = sum(1 for s in _audio_sessions.values() if s.language_locked)
    selected_sessions = sum(1 for s in _audio_sessions.values() if s.language_selected)
    pending_sessions = total_sessions - selected_sessions
    gated_sessions = sum(1 for s in _audio_sessions.values() if s.audio_input_gated)
    listening_sessions = sum(1 for s in _audio_sessions.values() if s.current_state == AudioState.LISTENING)
    
    state_counts = {}
    for session in _audio_sessions.values():
        state_name = session.current_state.value
        state_counts[state_name] = state_counts.get(state_name, 0) + 1
    
    language_counts = {}
    for session in _audio_sessions.values():
        lang = session.language
        language_counts[lang] = language_counts.get(lang, 0) + 1
    
    return {
        'total_active_sessions': total_sessions,
        'language_locked': locked_sessions,
        'language_selected': selected_sessions,
        'language_pending': pending_sessions,
        'audio_gated': gated_sessions,
        'audio_listening': listening_sessions,
        'languages': language_counts,
        'states': state_counts
    }
