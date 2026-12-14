"""
Call Session Model - Core state machine for session-based healthcare voice conversations

This module defines the unified CallSession that tracks:
- Conversation state (INITIALIZING → GREETING → LISTENING → PROCESSING_STT → PROCESSING_LLM → PROCESSING_TTS → SPEAKING → BOOKING → FINALIZING → ENDED)
- Per-call audio buffer and VAD state
- Conversation history and turn tracking
- Booking state if applicable
- LLM context and detected language
"""

import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import asyncio

logger = logging.getLogger(__name__)


class CallState(str, Enum):
    """Call session states"""
    INITIALIZING = "INITIALIZING"      # Session created, waiting for audio setup
    GREETING = "GREETING"              # Playing opening greeting
    LISTENING = "LISTENING"            # Accepting caller audio
    PROCESSING_STT = "PROCESSING_STT"  # Transcribing audio to text
    PROCESSING_LLM = "PROCESSING_LLM"  # Generating LLM response
    PROCESSING_TTS = "PROCESSING_TTS"  # Synthesizing response to speech
    SPEAKING = "SPEAKING"              # Playing AI response to caller
    BOOKING = "BOOKING"                # In booking workflow (collecting details)
    FINALIZING = "FINALIZING"          # Preparing to end call (saving data)
    ENDED = "ENDED"                    # Call terminated and cleaned up


class BookingStatus(str, Enum):
    """Booking workflow states"""
    NOT_INITIATED = "not_initiated"
    COLLECTING = "collecting"          # Collecting booking details
    CONFIRMING = "confirming"          # Waiting for customer confirmation
    PENDING = "pending"                # Booking submitted, awaiting backend confirmation
    CONFIRMED = "confirmed"            # Booking confirmed successfully
    FAILED = "failed"                  # Booking failed or not completed


@dataclass
class BookingState:
    """Current booking state for a call session"""
    status: BookingStatus = BookingStatus.NOT_INITIATED
    
    # Collected booking details
    patient_name: Optional[str] = None
    phone_number: Optional[str] = None
    tests: List[str] = field(default_factory=list)
    packages: List[str] = field(default_factory=list)
    appointment_date: Optional[str] = None
    appointment_slot: Optional[str] = None
    slot_id: Optional[int] = None  # Actual slot ID from database
    collection_type: Optional[str] = None  # 'center' or 'home'
    collection_address: Optional[str] = None
    
    # 🔥 NEW: Clinical Readiness Fields
    fasting_status: Optional[bool] = None  # True if fasting, False if not, None if unknown
    fasting_hours: int = 0  # Hours of fasting required
    medical_history: Optional[str] = None  # Relevant medical conditions
    current_medications: List[str] = field(default_factory=list)  # List of medications being taken
    allergies: Optional[str] = None  # Known allergies
    pregnancy_status: Optional[bool] = None  # For female patients
    test_preparation: Optional[str] = None  # Special preparation instructions acknowledged
    medical_reports_available: Optional[bool] = None  # Whether patient has medical reports
    
    # Booking reference
    booking_ref: Optional[str] = None
    booking_id: Optional[int] = None
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    confirmed_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            'status': self.status.value,
            'patient_name': self.patient_name,
            'phone_number': self.phone_number,
            'tests': self.tests,
            'packages': self.packages,
            'appointment_date': self.appointment_date,
            'appointment_slot': self.appointment_slot,
            'slot_id': self.slot_id,
            'collection_type': self.collection_type,
            'collection_address': self.collection_address,
            'fasting_status': self.fasting_status,
            'fasting_hours': self.fasting_hours,
            'medical_history': self.medical_history,
            'current_medications': self.current_medications,
            'allergies': self.allergies,
            'pregnancy_status': self.pregnancy_status,
            'test_preparation': self.test_preparation,
            'medical_reports_available': self.medical_reports_available,
            'booking_ref': self.booking_ref,
            'booking_id': self.booking_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'confirmed_at': self.confirmed_at.isoformat() if self.confirmed_at else None,
        }


@dataclass
class ConversationTurn:
    """Single turn in conversation (caller query + AI response)"""
    turn_number: int
    caller_text: str
    caller_language: str
    stt_confidence: float
    ai_response: str
    ai_language: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    processing_duration_ms: float = 0.0  # Total time from caller speech end to AI response complete
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'turn_number': self.turn_number,
            'caller_text': self.caller_text,
            'caller_language': self.caller_language,
            'stt_confidence': self.stt_confidence,
            'ai_response': self.ai_response,
            'ai_language': self.ai_language,
            'timestamp': self.timestamp.isoformat(),
            'processing_duration_ms': self.processing_duration_ms,
        }


@dataclass
class CallSession:
    """
    Complete session state for a single healthcare call.
    
    This is the unified state container that replaces fragmented session management.
    All call-related state is maintained here and periodically persisted to Redis/database.
    """
    
    # ========== CALL IDENTIFIERS ==========
    call_id: str
    tenant_id: int
    caller_number: str
    dnid: str  # Called number
    
    # ========== TIMESTAMPS ==========
    created_at: datetime = field(default_factory=datetime.utcnow)
    greeting_started_at: Optional[datetime] = None
    greeting_completed_at: Optional[datetime] = None
    listening_started_at: Optional[datetime] = None
    first_utterance_started_at: Optional[datetime] = None
    call_ended_at: Optional[datetime] = None
    
    # ========== CONVERSATION STATE MACHINE ==========
    state: CallState = CallState.INITIALIZING
    previous_state: Optional[CallState] = None
    state_changed_at: datetime = field(default_factory=datetime.utcnow)
    
    # ========== AUDIO & SPEECH DETECTION ==========
    language_locked: Optional[str] = None  # Set by DTMF (en, hi, bn)
    language_detected: Optional[str] = None  # Auto-detected from first utterance
    language_detection_confidence: float = 0.0  # Confidence of language detection (0-1)
    language_detection_turns: int = 0  # Number of consistent language detections
    current_utterance_frames: List[bytes] = field(default_factory=list)  # Current caller speech
    current_utterance_confidence: float = 0.0
    speech_started_at: Optional[datetime] = None
    speech_ended_at: Optional[datetime] = None
    silence_duration_ms: float = 0.0
    
    # ========== LANGUAGE PREFERENCES ==========
    preferred_language: Optional[str] = None  # Final language for this call (locked or detected)
    
    # ========== PATIENT INFORMATION ==========
    patient_id: Optional[int] = None  # Patient ID if known
    patient_name: Optional[str] = None  # Patient name
    patient_phone: Optional[str] = None  # Patient phone in E164 format
    is_existing_patient: Optional[bool] = None  # True if existing, False if new, None if unknown
    
    # ========== CONVERSATION HISTORY ==========
    turns: List[ConversationTurn] = field(default_factory=list)
    turn_count: int = 0
    conversation_text: str = ""  # Complete conversation for persistence
    
    # ========== LLM CONTEXT ==========
    llm_system_prompt: str = ""
    rag_context: str = ""  # Retrieved healthcare knowledge
    detected_intent: Optional[str] = None  # What is caller asking for
    
    # ========== BOOKING WORKFLOW ==========
    booking_state: BookingState = field(default_factory=BookingState)
    
    # ========== CONCURRENCY & LOCKS ==========
    _state_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    _utterance_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    
    # ========== FLAGS ==========
    greeting_played: bool = False
    audio_input_gated: bool = True  # Start gated, ungate after greeting + DTMF
    conversation_finalized: bool = False  # Conversation saved to DB (idempotency)
    is_error_state: bool = False
    
    # ========== PERFORMANCE METRICS ==========
    rtp_frames_received: int = 0
    rtp_bytes_received: int = 0
    stt_calls_made: int = 0
    stt_avg_duration_ms: float = 0.0
    tts_calls_made: int = 0
    tts_avg_duration_ms: float = 0.0
    llm_calls_made: int = 0
    llm_avg_duration_ms: float = 0.0
    
    # ========== ASYNC TASK TRACKING ==========
    active_tasks: Dict[str, asyncio.Task] = field(default_factory=dict)
    
    async def set_state(self, new_state: CallState) -> None:
        """
        Transition to new state with validation and logging
        
        Args:
            new_state: Target state
        """
        async with self._state_lock:
            if self.state == new_state:
                logger.debug(f"[CallSession] {self.call_id}: State already {new_state.value}")
                return
            
            old_state = self.state
            self.previous_state = old_state
            self.state = new_state
            self.state_changed_at = datetime.utcnow()
            
            logger.info(f"[CallSession] {self.call_id}: State transition {old_state.value} → {new_state.value}")
            
            # State-specific actions
            if new_state == CallState.LISTENING:
                self.listening_started_at = datetime.utcnow()
                if self.first_utterance_started_at is None:
                    logger.info(f"[CallSession] {self.call_id}: 🎤 Ready for first caller utterance")
            
            elif new_state == CallState.GREETING:
                self.greeting_started_at = datetime.utcnow()
            
            elif new_state == CallState.ENDED:
                self.call_ended_at = datetime.utcnow()
    
    async def add_utterance_frame(self, audio_data: bytes) -> None:
        """
        Add audio frame to current utterance buffer
        
        Args:
            audio_data: PCM16 audio bytes
        """
        async with self._utterance_lock:
            self.current_utterance_frames.append(audio_data)
            self.rtp_frames_received += 1
            self.rtp_bytes_received += len(audio_data)
            
            if self.speech_started_at is None:
                self.speech_started_at = datetime.utcnow()
                if self.first_utterance_started_at is None:
                    self.first_utterance_started_at = datetime.utcnow()
                logger.debug(f"[CallSession] {self.call_id}: 🎤 Speech started")
    
    async def get_current_utterance(self) -> Optional[bytes]:
        """
        Get complete audio for current utterance
        
        Returns:
            Concatenated audio bytes or None if no audio
        """
        async with self._utterance_lock:
            if not self.current_utterance_frames:
                return None
            
            return b''.join(self.current_utterance_frames)
    
    async def clear_current_utterance(self) -> None:
        """Clear current utterance buffer after processing"""
        async with self._utterance_lock:
            self.current_utterance_frames = []
            self.speech_ended_at = datetime.utcnow()
            if self.speech_started_at:
                duration = (self.speech_ended_at - self.speech_started_at).total_seconds() * 1000
                logger.debug(f"[CallSession] {self.call_id}: 🧹 Utterance cleared (duration: {duration:.0f}ms)")
            self.speech_started_at = None
    
    def add_turn(self, turn: ConversationTurn) -> None:
        """
        Add completed turn to conversation history
        
        Args:
            turn: ConversationTurn with caller query and AI response
        """
        self.turns.append(turn)
        self.turn_count += 1
        
        # Accumulate conversation text
        self.conversation_text += f"\nTurn {turn.turn_number}:\nCaller: {turn.caller_text}\nAI: {turn.ai_response}"
        
        logger.info(f"[CallSession] {self.call_id}: ✅ Turn {turn.turn_number} completed")
        logger.info(f"[CallSession] {self.call_id}:    Caller: {turn.caller_text[:50]}...")
        logger.info(f"[CallSession] {self.call_id}:    AI: {turn.ai_response[:50]}...")
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert session to dictionary for Redis/JSON serialization
        
        Returns:
            Serializable dictionary
        """
        return {
            'call_id': self.call_id,
            'tenant_id': self.tenant_id,
            'caller_number': self.caller_number,
            'dnid': self.dnid,
            'created_at': self.created_at.isoformat(),
            'state': self.state.value,
            'previous_state': self.previous_state.value if self.previous_state else None,
            'language_locked': self.language_locked,
            'turn_count': self.turn_count,
            'turns': [t.to_dict() for t in self.turns],
            'conversation_text': self.conversation_text,
            'detected_intent': self.detected_intent,
            'booking_state': self.booking_state.to_dict(),
            'greeting_played': self.greeting_played,
            'audio_input_gated': self.audio_input_gated,
            'conversation_finalized': self.conversation_finalized,
            'rtp_frames_received': self.rtp_frames_received,
            'rtp_bytes_received': self.rtp_bytes_received,
            'stt_calls_made': self.stt_calls_made,
            'tts_calls_made': self.tts_calls_made,
            'llm_calls_made': self.llm_calls_made,
            'greeting_started_at': self.greeting_started_at.isoformat() if self.greeting_started_at else None,
            'greeting_completed_at': self.greeting_completed_at.isoformat() if self.greeting_completed_at else None,
            'listening_started_at': self.listening_started_at.isoformat() if self.listening_started_at else None,
            'first_utterance_started_at': self.first_utterance_started_at.isoformat() if self.first_utterance_started_at else None,
            'call_ended_at': self.call_ended_at.isoformat() if self.call_ended_at else None,
        }
    
    @staticmethod
    def from_dict(data: Dict[str, Any]) -> 'CallSession':
        """
        Create CallSession from dictionary
        
        Args:
            data: Dictionary with session data
        
        Returns:
            CallSession instance
        """
        session = CallSession(
            call_id=data.get('call_id', ''),
            tenant_id=data.get('tenant_id', 0),
            caller_number=data.get('caller_number', ''),
            dnid=data.get('dnid', ''),
        )
        
        # Restore state
        state_str = data.get('state', 'INITIALIZING')
        try:
            session.state = CallState[state_str]
        except KeyError:
            session.state = CallState.INITIALIZING
        
        session.language_locked = data.get('language_locked')
        session.turn_count = data.get('turn_count', 0)
        session.conversation_text = data.get('conversation_text', '')
        session.detected_intent = data.get('detected_intent')
        session.greeting_played = data.get('greeting_played', False)
        session.audio_input_gated = data.get('audio_input_gated', True)
        session.conversation_finalized = data.get('conversation_finalized', False)
        session.rtp_frames_received = data.get('rtp_frames_received', 0)
        session.rtp_bytes_received = data.get('rtp_bytes_received', 0)
        session.stt_calls_made = data.get('stt_calls_made', 0)
        session.tts_calls_made = data.get('tts_calls_made', 0)
        session.llm_calls_made = data.get('llm_calls_made', 0)
        
        return session


# Global registry of active sessions (per call_id)
_ACTIVE_SESSIONS: Dict[str, CallSession] = {}


def create_call_session(
    call_id: str,
    tenant_id: int,
    caller_number: str,
    dnid: str
) -> CallSession:
    """
    Create and register new call session
    
    Args:
        call_id: Unique call identifier
        tenant_id: Tenant/organization ID
        caller_number: Caller's phone number
        dnid: Called number (DID)
    
    Returns:
        CallSession instance
    """
    session = CallSession(
        call_id=call_id,
        tenant_id=tenant_id,
        caller_number=caller_number,
        dnid=dnid,
    )
    
    _ACTIVE_SESSIONS[call_id] = session
    logger.info(f"[CallSession] Created session for {call_id} (tenant_id={tenant_id})")
    
    return session


def get_call_session(call_id: str) -> Optional[CallSession]:
    """
    Retrieve active call session
    
    Args:
        call_id: Call identifier
    
    Returns:
        CallSession or None if not found
    """
    return _ACTIVE_SESSIONS.get(call_id)


def delete_call_session(call_id: str) -> bool:
    """
    Remove call session from active registry
    
    Args:
        call_id: Call identifier
    
    Returns:
        True if session existed and was deleted
    """
    if call_id in _ACTIVE_SESSIONS:
        del _ACTIVE_SESSIONS[call_id]
        logger.info(f"[CallSession] Session deleted: {call_id}")
        return True
    
    return False


def get_active_session_count() -> int:
    """Get count of active sessions"""
    return len(_ACTIVE_SESSIONS)
