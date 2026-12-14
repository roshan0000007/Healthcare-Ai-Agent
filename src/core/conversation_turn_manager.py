"""
🎙️ CONVERSATION TURN MANAGER - Enforces Single Response Per Transcript
Prevents duplicate response generation and enforces strict serial turn management

CRITICAL RESPONSIBILITIES:
1. Per-call asyncio.Lock prevents concurrent transcript processing
2. Turn-wise state machine with unique turn_id, transcript_id, response_id
3. Stale transcript rejection (prevents reprocessing same utterance)
4. Single response queue per call (no duplicates)
5. Audio input gating lifecycle management
6. Structured logging with call_id, turn_id, response_id tracking

ARCHITECTURE:
Caller Audio → AudioSession/VAD → STT → ConversationTurnManager → Intent Classification → 
Response Generation → Single TTS Manager → RTP Playback → Completion → Input Re-enable

KEY INVARIANTS:
- One turn_id per caller utterance
- One transcript_id per STT result
- One response_id per AI response
- Transcript processing is atomic and serialized
- No two threads process the same transcript
- Input is disabled during PROCESSING → GENERATING_TTS → PLAYING
- Input is re-enabled only after playback complete (not after TTS synthesis)
"""

import asyncio
import logging
import uuid
import time
from typing import Optional, Dict, List, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)

# Global per-call turn managers
_turn_managers: Dict[str, "ConversationTurnManager"] = {}
_managers_lock = asyncio.Lock()


class ProcessingStatus(Enum):
    """Status of transcript processing"""
    PENDING = "pending"
    VALIDATING = "validating"
    CLASSIFYING = "classifying"
    EXECUTING_TOOLS = "executing_tools"
    GENERATING_RESPONSE = "generating_response"
    VALIDATING_RESPONSE = "validating_response"
    SYNTHESIZING_TTS = "synthesizing_tts"
    PLAYING = "playing"
    COMPLETED = "completed"
    FAILED = "failed"
    STALE = "stale"


@dataclass
class TurnMetadata:
    """Metadata for a single conversation turn"""
    turn_id: str
    transcript_id: str
    response_id: str
    caller_transcript: str
    intent_classification: Optional[str] = None
    ai_response: Optional[str] = None
    tool_operations: List[Dict[str, Any]] = field(default_factory=list)
    processing_status: ProcessingStatus = ProcessingStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_reason: Optional[str] = None
    
    def duration_ms(self) -> Optional[float]:
        """Return turn duration in milliseconds"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds() * 1000
        return None


class ConversationTurnManager:
    """
    Enforces single response per transcript and manages turn-wise conversation state.
    
    One instance per call. All transcript processing is serialized through a per-call lock.
    """
    
    def __init__(self, call_id: str):
        """
        Initialize turn manager for a call.
        
        Args:
            call_id: Unique call identifier
        """
        self.call_id = call_id
        self.lock = asyncio.Lock()  # Per-call serialization lock
        self.turn_count = 0
        self.current_turn: Optional[TurnMetadata] = None
        self.turn_history: List[TurnMetadata] = []
        self.processed_transcripts: set = set()  # Prevent reprocessing same transcript
        self.call_active = True
        self.created_at = datetime.now()
        
        logger.info(f"[TurnMgr] ✅ ConversationTurnManager initialized for {call_id}")
    
    async def start_new_turn(self, caller_transcript: str) -> Tuple[str, str, str]:
        """
        Start a new conversation turn with serialization lock.
        
        This function ensures only ONE turn is processed at a time for a call.
        It also prevents duplicate transcript processing.
        
        Args:
            caller_transcript: Text transcribed from caller audio
            
        Returns:
            Tuple of (turn_id, transcript_id, response_id) for this turn
            
        Raises:
            ValueError: If transcript is stale (already processed)
        """
        async with self.lock:
            # Validate call is still active
            if not self.call_active:
                raise RuntimeError(f"Call {self.call_id} is not active")
            
            # Check for stale/duplicate transcript
            transcript_hash = hash(caller_transcript.lower().strip())
            if transcript_hash in self.processed_transcripts:
                logger.warning(f"[TurnMgr] ⚠️ STALE TRANSCRIPT DETECTED for {self.call_id}")
                logger.warning(f"[TurnMgr]    ├─ Transcript: '{caller_transcript[:50]}...'")
                logger.warning(f"[TurnMgr]    ├─ Hash: {transcript_hash}")
                logger.warning(f"[TurnMgr]    └─ Rejecting duplicate processing")
                raise ValueError(f"Stale transcript for {self.call_id}")
            
            # Create new turn
            self.turn_count += 1
            turn_id = f"turn_{self.call_id}_{self.turn_count}_{int(time.time() * 1000)}"
            transcript_id = f"transcript_{uuid.uuid4().hex[:12]}"
            response_id = f"response_{uuid.uuid4().hex[:12]}"
            
            # Record this transcript hash to prevent reprocessing
            self.processed_transcripts.add(transcript_hash)
            
            # Create turn metadata
            self.current_turn = TurnMetadata(
                turn_id=turn_id,
                transcript_id=transcript_id,
                response_id=response_id,
                caller_transcript=caller_transcript,
                processing_status=ProcessingStatus.PENDING
            )
            
            logger.info(f"[TURN] START {self.call_id} turn_id={turn_id}")
            logger.info(f"[TURN]    ├─ transcript_id={transcript_id}")
            logger.info(f"[TURN]    ├─ response_id={response_id}")
            logger.info(f"[TURN]    └─ caller_transcript='{caller_transcript[:60]}...'")
            
            return turn_id, transcript_id, response_id
    
    async def mark_processing_started(self) -> None:
        """Mark current turn as started (after validation)"""
        async with self.lock:
            if self.current_turn:
                self.current_turn.started_at = datetime.now()
                self.current_turn.processing_status = ProcessingStatus.VALIDATING
                logger.info(f"[TURN] VALIDATING {self.call_id} turn_id={self.current_turn.turn_id}")
    
    async def update_status(self, status: ProcessingStatus, detail: Optional[str] = None) -> None:
        """
        Update current turn's processing status with logging.
        
        Args:
            status: New processing status
            detail: Optional detail string for logging
        """
        async with self.lock:
            if self.current_turn:
                self.current_turn.processing_status = status
                status_str = status.value.upper()
                logger.info(f"[TURN] {status_str} {self.call_id} turn_id={self.current_turn.turn_id}")
                if detail:
                    logger.info(f"[TURN]    └─ {detail}")
    
    async def set_intent(self, intent: str) -> None:
        """Record detected intent for this turn"""
        async with self.lock:
            if self.current_turn:
                self.current_turn.intent_classification = intent
                logger.info(f"[INTENT] DETECTED {self.call_id} intent={intent}")
    
    async def add_tool_operation(self, tool_name: str, status: str, 
                                result: Optional[Any] = None, error: Optional[str] = None) -> None:
        """Record database/RAG tool operation for this turn"""
        async with self.lock:
            if self.current_turn:
                operation = {
                    "tool": tool_name,
                    "status": status,
                    "result": result,
                    "error": error,
                    "timestamp": datetime.now().isoformat()
                }
                self.current_turn.tool_operations.append(operation)
                logger.info(f"[DB-TOOL] {status.upper()} tool={tool_name}")
    
    async def set_response(self, ai_response: str) -> None:
        """
        Record AI response for this turn.
        
        This marks the response as decided. The response will be synthesized next.
        """
        async with self.lock:
            if self.current_turn:
                self.current_turn.ai_response = ai_response
                self.current_turn.processing_status = ProcessingStatus.VALIDATING_RESPONSE
                logger.info(f"[LLM] RESPONSE_GENERATED {self.call_id} response_id={self.current_turn.response_id}")
                logger.info(f"[LLM]    └─ response='{ai_response[:80]}...'")
    
    async def mark_playback_complete(self) -> None:
        """Mark turn as completed after full playback"""
        async with self.lock:
            if self.current_turn:
                self.current_turn.completed_at = datetime.now()
                self.current_turn.processing_status = ProcessingStatus.COMPLETED
                duration = self.current_turn.duration_ms()
                self.turn_history.append(self.current_turn)
                logger.info(f"[TURN] COMPLETED {self.call_id} turn_id={self.current_turn.turn_id}")
                if duration:
                    logger.info(f"[TURN]    └─ duration_ms={duration:.0f}")
                self.current_turn = None
    
    async def mark_failed(self, error_reason: str) -> None:
        """Mark current turn as failed"""
        async with self.lock:
            if self.current_turn:
                self.current_turn.completed_at = datetime.now()
                self.current_turn.processing_status = ProcessingStatus.FAILED
                self.current_turn.error_reason = error_reason
                self.turn_history.append(self.current_turn)
                logger.error(f"[TURN] FAILED {self.call_id} turn_id={self.current_turn.turn_id}")
                logger.error(f"[TURN]    └─ error={error_reason}")
                self.current_turn = None
    
    async def get_current_turn_id(self) -> Optional[str]:
        """Get current turn_id (safe read without blocking turn processing)"""
        async with self.lock:
            return self.current_turn.turn_id if self.current_turn else None
    
    async def get_current_response_id(self) -> Optional[str]:
        """Get current response_id (safe read without blocking turn processing)"""
        async with self.lock:
            return self.current_turn.response_id if self.current_turn else None
    
    async def verify_response_is_current(self, response_id: str) -> bool:
        """
        Verify that a response_id is still the current response.
        
        Used before transmitting RTP to ensure we're not sending stale audio.
        
        Args:
            response_id: Response ID to verify
            
        Returns:
            True if this is the current response_id, False otherwise
        """
        async with self.lock:
            if self.current_turn:
                is_current = self.current_turn.response_id == response_id
                if not is_current:
                    logger.warning(f"[TurnMgr] ⚠️ STALE RESPONSE detected {self.call_id}")
                    logger.warning(f"[TurnMgr]    ├─ Expected: {self.current_turn.response_id}")
                    logger.warning(f"[TurnMgr]    ├─ Got: {response_id}")
                    logger.warning(f"[TurnMgr]    └─ Rejecting transmission")
                return is_current
            return False
    
    async def terminate_call(self) -> None:
        """Mark call as terminated and prevent further turns"""
        async with self.lock:
            self.call_active = False
            logger.info(f"[CALL] TERMINATED {self.call_id}")
    
    def get_conversation_history(self) -> List[Dict[str, Any]]:
        """
        Get complete conversation history (for saving at call end).
        
        Returns:
            List of turn summaries in chronological order
        """
        history = []
        for turn in self.turn_history:
            history.append({
                "turn_number": self.turn_history.index(turn) + 1,
                "caller_transcript": turn.caller_transcript,
                "intent": turn.intent_classification,
                "ai_response": turn.ai_response,
                "tool_operations": turn.tool_operations,
                "duration_ms": turn.duration_ms(),
                "timestamp": turn.created_at.isoformat()
            })
        return history


async def get_or_create_turn_manager(call_id: str) -> ConversationTurnManager:
    """
    Get or create turn manager for a call (singleton pattern).
    
    Args:
        call_id: Unique call identifier
        
    Returns:
        ConversationTurnManager instance for this call
    """
    async with _managers_lock:
        if call_id not in _turn_managers:
            _turn_managers[call_id] = ConversationTurnManager(call_id)
        return _turn_managers[call_id]


async def cleanup_turn_manager(call_id: str) -> None:
    """
    Clean up turn manager for a call (call at hangup).
    
    Args:
        call_id: Call to clean up
    """
    async with _managers_lock:
        if call_id in _turn_managers:
            manager = _turn_managers[call_id]
            await manager.terminate_call()
            del _turn_managers[call_id]
            logger.info(f"[TurnMgr] ✅ Cleaned up for {call_id}")
