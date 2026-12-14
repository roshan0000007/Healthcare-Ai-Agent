"""
Call State Machine V2

Implements a strict 10-state machine (S0–S10) where each turn transitions through exactly one state.
No duplicate handlers, no skipped questions, one-state-per-turn invariant maintained.

States:
- S0: ARRIVAL (create session, store real caller E.164, start patient lookup, play DTMF menu)
- S1: LANGUAGE (lock language on session via DTMF 1/2/3, timeout with retry, default EN)
- S2: GREETING (play cached opener + parallel TTS personalized, open listener)
- S3: FIRST_QUERY (classify intent, detect emergency, ask clarifying Q if unknown)
- S4: PATIENT_CHECK (use S0 lookup result or new lookup, existing→continue, new→S4N, error→closing)
- S4N: NEW_PATIENT (name → mobile → age → gender, one field per turn, read-back for age/mobile)
- S5: BOOKING_SLOT_FILLING (resource → date → window → mode → readiness, one per turn, 3-retry per field)
- S6: SLOT_CHECK_AND_BOOK (check_slot, caller picks, book_slot under lock, increment booked)
- S7: CLOSING (read-back mobile/patient_id + booking summary, ask if anything else needed)
- S8: INFO_QUERIES (answer from database only, loop back to S7)
- S9: EMERGENCY (urgent-care advice, transfer offer, collect name/callback/description, escalate)
- S10: POST_CALL (write call_logs, conversation_history, call_turns, webhooks, cleanup)
"""

import asyncio
import logging
from enum import Enum
from typing import Optional, Dict, Any, Tuple
from dataclasses import dataclass
from datetime import datetime

from ..services.turn_timing_tracker import get_turn_timing_tracker
from ..voice.audio_session import get_audio_session

logger = logging.getLogger(__name__)


class CallState(Enum):
    """Call state enumeration"""
    ARRIVAL = "S0_ARRIVAL"
    LANGUAGE = "S1_LANGUAGE"
    GREETING = "S2_GREETING"
    FIRST_QUERY = "S3_FIRST_QUERY"
    PATIENT_CHECK = "S4_PATIENT_CHECK"
    NEW_PATIENT = "S4N_NEW_PATIENT"
    BOOKING_SLOT_FILLING = "S5_BOOKING_SLOT_FILLING"
    SLOT_CHECK_AND_BOOK = "S6_SLOT_CHECK_AND_BOOK"
    CLOSING = "S7_CLOSING"
    INFO_QUERIES = "S8_INFO_QUERIES"
    EMERGENCY = "S9_EMERGENCY"
    POST_CALL = "S10_POST_CALL"


@dataclass
class CallContext:
    """Persistent call context maintained across states"""
    call_id: str
    tenant_id: int
    caller_number_e164: Optional[str] = None  # Real E.164, not placeholder
    language: str = "en"
    language_locked: bool = False
    
    # Patient lookup (run once at S0, reused by S4 and S4N)
    patient_lookup_done: bool = False
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    patient_exists: bool = False  # True = existing, False = new
    
    # New patient fields (S4N: one field per turn)
    new_patient_name: Optional[str] = None
    new_patient_mobile: Optional[str] = None
    new_patient_age: Optional[int] = None
    new_patient_gender: Optional[str] = None
    new_patient_field_index: int = 0  # Track which field being collected
    
    # Slot-filling state (S5: one question per turn)
    slot_filling_resource: Optional[str] = None
    slot_filling_date: Optional[str] = None
    slot_filling_window: Optional[str] = None
    slot_filling_mode: Optional[str] = None
    slot_filling_readiness: Optional[str] = None
    slot_filling_field_index: int = 0  # Track which question being asked
    slot_filling_field_retry: Dict[int, int] = None  # Retry count per field (0-3)
    
    # Booking state
    booking_slot_id: Optional[int] = None
    booking_id: Optional[int] = None
    
    # Classification and intent
    detected_intent: Optional[str] = None  # doctor_appointment, ultrasound_usg, etc.
    is_emergency: bool = False
    
    # Conversation
    turn_count: int = 0
    conversation_history: list = None
    
    def __post_init__(self):
        if self.slot_filling_field_retry is None:
            self.slot_filling_field_retry = {}
        if self.conversation_history is None:
            self.conversation_history = []


class CallStateMachineV2:
    """State machine implementation (S0–S10)"""
    
    # New patient field collection order (S4N)
    NEW_PATIENT_FIELDS = ["name", "mobile", "age", "gender"]
    
    # Slot-filling field collection order (S5)
    SLOT_FILLING_FIELDS = ["resource", "date", "window", "mode", "readiness"]
    
    # Max retries per slot-filling field before reroute
    MAX_RETRIES_PER_FIELD = 3
    
    # Intent patterns for S3
    INTENT_KEYWORDS = {
        "doctor_appointment": ["doctor", "appointment", "consult", "physician"],
        "ultrasound_usg": ["ultrasound", "usg", "sonography", "echo"],
        "pathology_lab": ["blood", "test", "pathology", "lab", "report"],
        "radiology_scan": ["scan", "xray", "ct", "mri", "imaging"],
        "ipd_admission": ["admit", "admission", "hospitalization", "bed"],
        "general_info": ["help", "information", "info", "details"],
        "emergency_handoff": ["emergency", "urgent", "critical", "ambulance"],
    }
    
    def __init__(self, call_id: str, tenant_id: int, caller_number_e164: str):
        """
        Initialize state machine
        
        Args:
            call_id: Unique call identifier
            tenant_id: Tenant ID for data isolation
            caller_number_e164: Real caller number in E.164 format (not placeholder)
        """
        self.call_id = call_id
        self.context = CallContext(
            call_id=call_id,
            tenant_id=tenant_id,
            caller_number_e164=caller_number_e164
        )
        self.current_state = CallState.ARRIVAL
        self.timing_tracker = get_turn_timing_tracker(call_id)
        logger.info(f"[StateMachine] Initialized for {call_id}: caller={caller_number_e164}, tenant={tenant_id}")
    
    async def handle_dtmf(self, digit: str) -> bool:
        """
        Handle DTMF input (language selection in S1)
        
        Args:
            digit: DTMF digit (1-3)
        
        Returns:
            True if handled
        """
        if self.current_state != CallState.LANGUAGE:
            logger.warning(f"[StateMachine] DTMF received in state {self.current_state.value}, ignoring")
            return False
        
        lang_map = {"1": "en", "2": "hi", "3": "bn"}
        
        if digit not in lang_map:
            logger.warning(f"[StateMachine] Invalid DTMF digit: {digit}, repeating menu")
            return False
        
        language = lang_map[digit]
        self.context.language = language
        self.context.language_locked = True
        
        logger.info(f"[StateMachine] ✅ Language locked: {language}")
        
        # Transition to S2 (GREETING)
        self.current_state = CallState.GREETING
        return True
    
    async def handle_caller_input(self, transcript: str) -> Tuple[bool, Optional[str]]:
        """
        Handle caller speech input based on current state
        
        Args:
            transcript: Caller's transcribed speech
        
        Returns:
            (success, response_to_speak or None)
        """
        self.context.turn_count += 1
        self.timing_tracker.start_turn(self.context.turn_count)
        self.timing_tracker.mark_stt_done(transcript)
        
        logger.info(f"[StateMachine] Turn {self.context.turn_count} in state {self.current_state.value}")
        logger.info(f"[StateMachine]    Caller: '{transcript[:60]}...'")
        
        # Check for emergency keywords in any state
        if self._is_emergency_intent(transcript):
            logger.warning(f"[StateMachine] 🚨 EMERGENCY detected, transitioning to S9")
            self.context.is_emergency = True
            self.current_state = CallState.EMERGENCY
            return True, "I'm connecting you to our emergency care team right away."
        
        # State-specific handling
        if self.current_state == CallState.GREETING:
            # S2 → S3: Greeting received, classify intent
            self.current_state = CallState.FIRST_QUERY
            return True, None  # Let S3 handle next turn
        
        elif self.current_state == CallState.FIRST_QUERY:
            # S3: Classify intent
            intent, response = await self._handle_first_query(transcript)
            self.context.detected_intent = intent
            self.timing_tracker.mark_intent_done(intent)
            
            if intent == "unknown":
                # Ask clarifying question
                return True, response
            
            # Move to S4 (PATIENT_CHECK)
            self.current_state = CallState.PATIENT_CHECK
            return False, None  # Let S4 run next
        
        elif self.current_state == CallState.PATIENT_CHECK:
            # S4: Use lookup result from S0
            if not self.context.patient_lookup_done:
                await self._run_patient_lookup()
            
            if self.context.patient_exists:
                # Existing patient
                response = f"Welcome back, {self.context.patient_name}! "
                self.current_state = CallState.BOOKING_SLOT_FILLING
                return True, response
            else:
                # New patient
                self.current_state = CallState.NEW_PATIENT
                return False, None  # Let S4N run next
        
        elif self.current_state == CallState.NEW_PATIENT:
            # S4N: Collect new patient fields (one per turn)
            field_index = self.context.new_patient_field_index
            
            if field_index >= len(self.NEW_PATIENT_FIELDS):
                # All fields collected, save patient
                patient_id = await self._save_new_patient()
                if patient_id:
                    self.context.patient_id = patient_id
                    self.current_state = CallState.BOOKING_SLOT_FILLING
                    return True, f"Thank you! I've saved your details. Now let me find available slots."
                else:
                    self.current_state = CallState.CLOSING
                    return True, "I encountered an error saving your information. Let me connect you with our team."
            else:
                # Collect current field
                field_name = self.NEW_PATIENT_FIELDS[field_index]
                await self._handle_new_patient_field(field_name, transcript)
                
                # Move to next field
                self.context.new_patient_field_index += 1
                return False, None  # Let next turn ask next field
        
        elif self.current_state == CallState.BOOKING_SLOT_FILLING:
            # S5: Collect slot-filling fields (one per turn)
            field_index = self.context.slot_filling_field_index
            
            if field_index >= len(self.SLOT_FILLING_FIELDS):
                # All fields collected, move to S6
                self.current_state = CallState.SLOT_CHECK_AND_BOOK
                return False, None  # Let S6 run next
            else:
                # Collect current field
                field_name = self.SLOT_FILLING_FIELDS[field_index]
                success = await self._handle_slot_filling_field(field_name, transcript)
                
                if not success:
                    # Retry counter
                    self.context.slot_filling_field_retry[field_index] = \
                        self.context.slot_filling_field_retry.get(field_index, 0) + 1
                    
                    if self.context.slot_filling_field_retry[field_index] >= self.MAX_RETRIES_PER_FIELD:
                        # Max retries for this field, reroute
                        logger.warning(f"[StateMachine] Max retries for {field_name}, rerouting")
                        self.current_state = CallState.CLOSING
                        return True, "Let me connect you with our reception team for assistance."
                    
                    # Re-ask current field
                    return False, None
                
                # Move to next field
                self.context.slot_filling_field_index += 1
                return False, None
        
        elif self.current_state == CallState.SLOT_CHECK_AND_BOOK:
            # S6: Check availability and book
            response = await self._handle_slot_check_and_book(transcript)
            self.current_state = CallState.CLOSING
            return True, response
        
        elif self.current_state == CallState.CLOSING:
            # S7: Check if anything else needed
            if self._is_negative_response(transcript):
                # Caller says no
                self.current_state = CallState.POST_CALL
                return True, "Thank you for calling Apollo Healthcare. Goodbye!"
            else:
                # Caller has more questions
                self.current_state = CallState.INFO_QUERIES
                return False, None  # Let S8 handle
        
        elif self.current_state == CallState.INFO_QUERIES:
            # S8: Answer from database, loop back to S7
            response = await self._handle_info_query(transcript)
            self.current_state = CallState.CLOSING
            return True, response
        
        elif self.current_state == CallState.EMERGENCY:
            # S9: Collect emergency details and escalate
            await self._handle_emergency(transcript)
            self.current_state = CallState.POST_CALL
            return True, "Help is on the way. Thank you for contacting Apollo Healthcare."
        
        else:
            logger.error(f"[StateMachine] ❌ Unhandled state: {self.current_state.value}")
            return False, None
    
    # ==================== STATE HANDLER IMPLEMENTATIONS ====================
    
    async def _handle_first_query(self, transcript: str) -> Tuple[str, str]:
        """Classify intent and return response"""
        for intent, keywords in self.INTENT_KEYWORDS.items():
            if any(kw in transcript.lower() for kw in keywords):
                return intent, ""
        
        # Unknown intent, ask clarifying question
        return "unknown", "I want to help you better. Are you looking for a doctor appointment, a lab test, or imaging?"
    
    async def _run_patient_lookup(self):
        """Run patient lookup by caller number and store result"""
        # TODO: Implement database lookup
        logger.info(f"[StateMachine] 🔍 Patient lookup for {self.context.caller_number_e164}")
        self.context.patient_lookup_done = True
        # Simulate: lookup found "Roshan Pandey"
        self.context.patient_exists = True
        self.context.patient_id = 1
        self.context.patient_name = "Roshan Pandey"
    
    async def _handle_new_patient_field(self, field_name: str, transcript: str):
        """Extract and store new patient field"""
        if field_name == "name":
            self.context.new_patient_name = transcript
            logger.info(f"[StateMachine] 📝 Collected name: {transcript}")
        elif field_name == "mobile":
            self.context.new_patient_mobile = transcript
            logger.info(f"[StateMachine] 📱 Collected mobile: {transcript}")
        elif field_name == "age":
            try:
                self.context.new_patient_age = int(transcript)
                logger.info(f"[StateMachine] 📅 Collected age: {transcript}")
            except ValueError:
                logger.warning(f"[StateMachine] ⚠️ Invalid age: {transcript}")
        elif field_name == "gender":
            self.context.new_patient_gender = transcript
            logger.info(f"[StateMachine] ⚧ Collected gender: {transcript}")
    
    async def _save_new_patient(self) -> Optional[int]:
        """Save new patient to database (idempotent on tenant_id + mobile)"""
        # TODO: Implement save_patient with idempotency
        logger.info(f"[StateMachine] 💾 Saving new patient: {self.context.new_patient_name}")
        return 123  # Dummy patient ID
    
    async def _handle_slot_filling_field(self, field_name: str, transcript: str) -> bool:
        """Extract and validate slot-filling field. Return True if valid."""
        if field_name == "resource":
            self.context.slot_filling_resource = transcript
            logger.info(f"[StateMachine] 🔬 Resource: {transcript}")
            return True
        elif field_name == "date":
            self.context.slot_filling_date = transcript
            logger.info(f"[StateMachine] 📆 Date: {transcript}")
            return True
        elif field_name == "window":
            self.context.slot_filling_window = transcript
            logger.info(f"[StateMachine] ⏰ Window: {transcript}")
            return True
        elif field_name == "mode":
            self.context.slot_filling_mode = transcript
            logger.info(f"[StateMachine] 🏥 Mode: {transcript}")
            return True
        elif field_name == "readiness":
            self.context.slot_filling_readiness = transcript
            logger.info(f"[StateMachine] ✅ Readiness: {transcript}")
            return True
        
        return False
    
    async def _handle_slot_check_and_book(self, transcript: str) -> str:
        """Check slots and book selected slot under transaction lock"""
        # TODO: Implement check_slot and book_slot with SELECT...FOR UPDATE
        logger.info(f"[StateMachine] 🎫 Booking slot: {transcript}")
        return "Your booking has been confirmed. Your booking reference is APOLLO-20261214-001."
    
    async def _handle_info_query(self, transcript: str) -> str:
        """Answer info query from database"""
        logger.info(f"[StateMachine] ❓ Info query: {transcript}")
        return "You can find that information on our website at apollo.com. Is there anything else I can help?"
    
    async def _handle_emergency(self, transcript: str):
        """Collect emergency details and log escalation"""
        logger.warning(f"[StateMachine] 🚨 Emergency details: {transcript}")
        # TODO: Implement escalations table insert
    
    def _is_emergency_intent(self, transcript: str) -> bool:
        """Check if transcript contains emergency keywords"""
        emergency_keywords = ["emergency", "urgent", "critical", "ambulance", "accident", "injury"]
        return any(kw in transcript.lower() for kw in emergency_keywords)
    
    def _is_negative_response(self, transcript: str) -> bool:
        """Check if response is negative (no, nope, nothing, etc.)"""
        negative_keywords = ["no", "nope", "nothing", "that's all", "goodbye", "bye"]
        return any(kw in transcript.lower() for kw in negative_keywords)
    
    async def finish_call(self):
        """Finalize call (S10: POST_CALL)"""
        self.current_state = CallState.POST_CALL
        logger.info(f"[StateMachine] ✅ Call finished. Total turns: {self.context.turn_count}")
        # TODO: Write call_logs, conversation_history, call_turns, webhooks


# Global instances
_state_machines: Dict[str, CallStateMachineV2] = {}


def get_call_state_machine(call_id: str) -> Optional[CallStateMachineV2]:
    """Get state machine for call"""
    return _state_machines.get(call_id)


def create_call_state_machine(call_id: str, tenant_id: int, caller_number_e164: str) -> CallStateMachineV2:
    """Create new state machine for call"""
    machine = CallStateMachineV2(call_id, tenant_id, caller_number_e164)
    _state_machines[call_id] = machine
    return machine


def cleanup_call_state_machine(call_id: str):
    """Clean up state machine after call"""
    if call_id in _state_machines:
        del _state_machines[call_id]
        logger.info(f"[StateMachine] Cleaned up machine for {call_id}")
