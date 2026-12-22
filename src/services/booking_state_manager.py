"""
Booking State Manager
Manages conversation state machine for appointment/test booking
Tracks collected details one-by-one, determines next question without repetition
Persists state in Redis/session for multi-turn conversations
"""

import logging
import json
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class BookingPhase(Enum):
    """Booking workflow phases"""
    GREETING = "greeting"
    PATIENT_LOOKUP = "patient_lookup"
    PATIENT_DETAILS = "patient_details"  # For new patients
    SERVICE_SELECTION = "service_selection"
    DATE_SELECTION = "date_selection"
    TIME_SELECTION = "time_selection"
    COLLECTION_MODE = "collection_mode"
    ADDRESS_COLLECTION = "address_collection"  # If home collection
    CONFIRMATION = "confirmation"
    BOOKING_COMPLETE = "booking_complete"


@dataclass
class CollectedDetail:
    """Represents a collected detail"""
    field_name: str
    value: Any
    timestamp: datetime = field(default_factory=datetime.now)
    turn_number: int = 0
    language: str = "en"
    confidence: float = 1.0  # 0-1 confidence in extraction
    

@dataclass
class BookingState:
    """Represents the current booking state machine state"""
    
    # Call metadata
    call_id: str
    tenant_id: int
    caller_number: str  # E164 format phone number
    language: str = "en"
    
    # Booking workflow state
    phase: BookingPhase = BookingPhase.GREETING
    turn_number: int = 0
    
    # Patient information (collect one by one)
    patient_id: Optional[int] = None  # Existing or created
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None  # May be same as caller_number
    patient_age: Optional[int] = None
    patient_gender: Optional[str] = None  # M/F/O
    patient_email: Optional[str] = None
    is_new_patient: bool = False
    
    # Service selection (match to test_id or package_id)
    selected_service_type: Optional[str] = None  # 'test', 'package' or 'service' (doctor/OPD, USG, radiology)
    selected_service_id: Optional[Any] = None  # test_id / package_id, or category key for type 'service'
    selected_service_name: Optional[str] = None
    selected_service_price: Optional[float] = None
    
    # 🔥 FIX #7: Multi-test/package booking support
    # Accumulates all requested tests/packages across conversation turns
    # Never overwrite, only append (preserves unmatched items too)
    requested_items: List[Dict[str, Any]] = field(default_factory=list)  # List of {type, id, name, price, matched}
    # Service options last read out to the caller ("1. Doctor OPD, 2. Ultrasound ...")
    # so an answer like "पहला" / "second" / "2" resolves to the option actually offered
    offered_service_options: List[Dict[str, Any]] = field(default_factory=list)
    # Booking details
    preferred_date: Optional[str] = None  # YYYY-MM-DD format
    preferred_time: Optional[str] = None  # HH:MM format
    slot_id: Optional[int] = None
    available_slots: List[Dict[str, Any]] = field(default_factory=list)  # 🔥 PHASE 4: Available slots for selected date
    collection_mode: Optional[str] = None  # 'center' or 'home'
    collection_address: Optional[str] = None
    collection_pin: Optional[str] = None
    collection_city: Optional[str] = None
    
    # Booking reference
    booking_ref: Optional[str] = None
    
    # Collected details history (for reference)
    collected_details: Dict[str, CollectedDetail] = field(default_factory=dict)
    
    # Errors/clarifications needed
    missing_fields: List[str] = field(default_factory=list)
    validation_errors: List[str] = field(default_factory=list)
    
    # 🔥 PHASE 15 FIX: Retry tracking for each field (auto-accept after 3 retries)
    # Maps field_name -> retry_count for fields that failed extraction
    field_retry_counts: Dict[str, int] = field(default_factory=dict)
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.now)
    last_updated: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Redis storage"""
        data = asdict(self)
        # Convert enums to strings
        data['phase'] = self.phase.value
        # Convert collected_details to serializable format
        data['collected_details'] = {
            k: {
                'field_name': v.field_name,
                'value': v.value,
                'timestamp': v.timestamp.isoformat(),
                'turn_number': v.turn_number,
                'language': v.language,
                'confidence': v.confidence,
            }
            for k, v in self.collected_details.items()
        }
        # Convert datetimes to ISO format
        data['created_at'] = self.created_at.isoformat()
        data['last_updated'] = self.last_updated.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BookingState':
        """Create from dictionary (from Redis)"""
        # Convert phase string back to enum
        if isinstance(data.get('phase'), str):
            data['phase'] = BookingPhase(data['phase'])
        
        # Convert collected_details back to CollectedDetail objects
        if 'collected_details' in data:
            details = {}
            for k, v in data['collected_details'].items():
                details[k] = CollectedDetail(
                    field_name=v['field_name'],
                    value=v['value'],
                    timestamp=datetime.fromisoformat(v['timestamp']),
                    turn_number=v['turn_number'],
                    language=v['language'],
                    confidence=v['confidence'],
                )
            data['collected_details'] = details
        
        # Convert ISO datetimes back
        if isinstance(data.get('created_at'), str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if isinstance(data.get('last_updated'), str):
            data['last_updated'] = datetime.fromisoformat(data['last_updated'])
        
        return cls(**data)


class BookingStateManager:
    """
    Manages booking state machine for a single call
    
    Key responsibilities:
    1. Track which details have been collected
    2. Determine next detail to collect (one per turn)
    3. Store responses with confidence scores
    4. Validate and persist state to Redis
    5. Generate prompts for next turn
    """
    
    # 🔥 PHASE 12 FIX: Reordered to ask SERVICE first, then patient details
    # This ensures "which test?" comes before "what's your name?"
    FIELD_ORDER = [
        'selected_service',   # 1st: "Which test/package?" (BOOKING INTENT)
        'patient_name',       # 2nd: "What's the patient's name?" (only if new patient)
        'patient_age',        # 3rd: "What's their age?"
        'patient_gender',     # 4th: "Male, female, or other?"
        'preferred_date',     # 5th: "What date?"
        'preferred_time',     # 6th: "What time?"
        'collection_mode',    # 7th: "Home or center?"
        'collection_address', # 8th: "What's your address?" (if home)
        'collection_pin',     # 9th: "PIN code?"
    ]
    
    # Multilingual prompts for each field
    FIELD_PROMPTS = {
        'patient_name': {
            'en': "May I have the patient's name, please?",
            'hi': "कृपया रोगी का नाम बताएं।",
            'bn': "দয়া করে রোগীর নাম বলুন।",
        },
        'patient_age': {
            'en': "What is the patient's age?",
            'hi': "रोगी की आयु क्या है?",
            'bn': "রোগীর বয়স কত?",
        },
        'patient_gender': {
            'en': "Is the patient male, female, or other?",
            'hi': "क्या रोगी पुरुष, महिला या अन्य है?",
            'bn': "রোগী পুরুষ, মহিলা বা অন্য?",
        },
        'selected_service': {
            'en': "Which test, health package or doctor appointment would you like to book?",
            'hi': "आप कौन सा टेस्ट, हेल्थ पैकेज या डॉक्टर अपॉइंटमेंट बुक करना चाहते हैं?",
            'bn': "আপনি কোন পরীক্ষা বা স্বাস্थ্য প্যাকেজ বুক করতে চান?",
        },
        'preferred_date': {
            'en': "What date would you prefer? For example, today, tomorrow, or a specific date?",
            'hi': "आप कौन सी तारीख पसंद करेंगे?",
            'bn': "আপনি কোন তারিখ পছন্দ করেন?",
        },
        'preferred_time': {
            'en': "What time would you prefer?",
            'hi': "आप कौन सा समय पसंद करेंगे?",
            'bn': "আপনি কোন সময় পছন্দ করেন?",
        },
        'collection_mode': {
            'en': "Would you prefer home collection or visiting our center?",
            'hi': "क्या आप घर पर संग्रह या हमारे केंद्र पर जाना पसंद करेंगे?",
            'bn': "আপনি বাড়িতে সংগ্রহ বা আমাদের কেন্দ্রে যেতে পছন্দ করেন?",
        },
        'collection_address': {
            'en': "Please provide your collection address.",
            'hi': "कृपया अपना संग्रह पता प्रदान करें।",
            'bn': "দয়া করে আপনার সংগ্রহ ঠিকানা প্রদান করুন।",
        },
        'collection_pin': {
            'en': "What is your PIN code?",
            'hi': "आपका पिन कोड क्या है?",
            'bn': "আপনার পিন কোড কী?",
        },
    }
    
    def __init__(self, booking_state: BookingState):
        """Initialize with booking state"""
        self.state = booking_state
        logger.info(f"[BookingStateManager] Initialized for call {booking_state.call_id}")
    
    def collect_response(self, field_name: str, value: Any, turn_number: int, 
                         confidence: float = 1.0) -> bool:
        """
        Record a collected response for a field
        
        Args:
            field_name: Which field this answers (e.g., 'patient_name')
            value: The extracted value
            turn_number: Which turn this was collected in
            confidence: Confidence score (0-1)
        
        Returns:
            True if recorded successfully
        """
        try:
            # Store collected detail
            self.state.collected_details[field_name] = CollectedDetail(
                field_name=field_name,
                value=value,
                turn_number=turn_number,
                language=self.state.language,
                confidence=confidence,
            )
            
            # Update state field based on field_name
            if field_name == 'patient_name':
                self.state.patient_name = value
            elif field_name == 'patient_age':
                self.state.patient_age = int(value) if isinstance(value, str) else value
            elif field_name == 'patient_gender':
                self.state.patient_gender = value  # M/F/O
            elif field_name == 'selected_service':
                # Value should be {'type': 'test'|'package', 'id': <id>, 'name': <name>, 'price': <price>}
                if isinstance(value, dict):
                    self.state.selected_service_type = value.get('type')
                    self.state.selected_service_id = value.get('id')
                    self.state.selected_service_name = value.get('name')
                    self.state.selected_service_price = value.get('price')
            elif field_name == 'preferred_date':
                self.state.preferred_date = value  # Should be YYYY-MM-DD
            elif field_name == 'preferred_time':
                self.state.preferred_time = value  # Should be HH:MM
            elif field_name == 'collection_mode':
                self.state.collection_mode = value  # 'center' or 'home'
            elif field_name == 'collection_address':
                self.state.collection_address = value
            elif field_name == 'collection_pin':
                self.state.collection_pin = value
            
            self.state.last_updated = datetime.now()
            self.state.turn_number = turn_number
            
            logger.info(f"[BookingStateManager] Recorded {field_name}={value} (confidence: {confidence:.2f})")
            return True
        
        except Exception as e:
            logger.error(f"[BookingStateManager] Error recording response: {e}")
            return False
    
    def get_next_field_to_collect(self) -> Optional[str]:
        """
        Determine which field to collect next
        
        🔥 PHASE 3 FIX: CORRECT ORDER IS: service → name → age → gender → date → time → collection_mode
        
        Returns:
            Field name to collect, or None if all done
        """
        # 🔥 PHASE 3 FIX: SERVICE SELECTION ALWAYS FIRST (before any patient details)
        if not self.state.selected_service_id:
            return 'selected_service'
        
        # After service selected, then collect patient details if new patient
        # Order: name → age → gender
        if self.state.is_new_patient:
            if not self.state.patient_name:
                return 'patient_name'
            
            if self.state.patient_age is None:
                return 'patient_age'
            
            if not self.state.patient_gender:
                return 'patient_gender'
        
        # For existing patients, we have their details - proceed to date/time
        
        # Date and time
        if not self.state.preferred_date:
            return 'preferred_date'
        
        if not self.state.preferred_time:
            return 'preferred_time'
        
        # Collection mode
        if not self.state.collection_mode:
            return 'collection_mode'
        
        # Address if home collection
        if self.state.collection_mode == 'home':
            if not self.state.collection_address:
                return 'collection_address'
            if not self.state.collection_pin:
                return 'collection_pin'
        
        # All fields collected
        return None
    
    def get_next_question(self) -> Optional[Dict[str, str]]:
        """
        Get the prompt for the next field to collect with LLM-GENERATED contextual response
        
        🔥 PHASE 14 FIX: Integrate LLM generation to avoid hardcoded repetitive questions
        Instead of returning same hardcoded prompt, calls LLM to generate contextual question
        based on booking workflow state and Vector DB context
        
        Returns:
            Dict with 'field' and 'prompt', or None if all done
        """
        field = self.get_next_field_to_collect()
        if not field:
            logger.info(f"[BookingStateManager] No more fields to collect")
            return None
        
        # 🔥 PHASE 14 FIX: Get LLM-generated question instead of hardcoded
        # Build context for LLM about current booking state
        booking_context = self._build_booking_context_for_llm()
        
        # Call LLM to generate contextual question
        llm_prompt = self._generate_llm_prompt_for_field(field, booking_context)
        
        # 🔥 FIX: Call LLM to get varied, contextual question
        from ..llm.orchestrator import ConversationManager
        
        try:
            logger.info(f"[BookingStateManager] 🤖 Generating LLM-contextual question for field: {field}")
            
            response = ConversationManager.process_message(
                call_id=self.state.call_id,
                tenant_id=self.state.tenant_id,
                language=self.state.language,
                caller_text=llm_prompt,
                conversation_history=[],  # Fresh context for each question
                routing_context={
                    "workflow_type": "booking_question_generation",
                    "booking_phase": self.state.phase.value,
                    "field": field,
                    "skip_acknowledgment": True,  # Just question, no prefix
                },
                system_prompt=self._get_booking_question_system_prompt(field),
            )
            
            # Extract text response from returned structure
            if isinstance(response, dict):
                generated_question = response.get('tts_text', '')
            else:
                generated_question = str(response)
            
            logger.info(f"[BookingStateManager] ✅ LLM generated question: '{generated_question[:60]}...'")
            
            return {
                'field': field,
                'prompt': generated_question,
                'language': self.state.language,
                'is_llm_generated': True,
            }
        
        except Exception as e:
            logger.warning(f"[BookingStateManager] ⚠️ LLM generation failed, using fallback: {e}")
            # Fallback to hardcoded prompt
            fallback_prompt = self.FIELD_PROMPTS.get(field, {}).get(
                self.state.language, 
                self.FIELD_PROMPTS[field].get('en')
            )
            
            logger.info(f"[BookingStateManager] ✅ NEXT_QUESTION (fallback): field={field}, prompt='{fallback_prompt[:60]}...'")
            
            return {
                'field': field,
                'prompt': fallback_prompt,
                'language': self.state.language,
                'is_llm_generated': False,
            }
    
    def _build_booking_context_for_llm(self) -> Dict[str, Any]:
        """
        Build comprehensive context about current booking for LLM question generation
        
        Returns:
            Dictionary with booking context
        """
        return {
            'phase': self.state.phase.value,
            'is_new_patient': self.state.is_new_patient,
            'patient_name': self.state.patient_name,
            'patient_age': self.state.patient_age,
            'patient_gender': self.state.patient_gender,
            'selected_service_name': self.state.selected_service_name,
            'selected_service_price': self.state.selected_service_price,
            'preferred_date': self.state.preferred_date,
            'preferred_time': self.state.preferred_time,
            'collection_mode': self.state.collection_mode,
            'collected_details': list(self.state.collected_details.keys()),
        }
    
    def _generate_llm_prompt_for_field(self, field: str, booking_context: Dict[str, Any]) -> str:
        """
        Generate system context for LLM to generate natural booking question
        
        Args:
            field: Field being collected
            booking_context: Current booking state context
        
        Returns:
            Prompt text for LLM
        """
        if field == 'selected_service':
            return """Generate a natural, conversational question asking which test or health package the customer 
wants to book. Make it sound like a real receptionist asking, not robotic. 
Include context that we have many tests and packages available. Keep it brief (1 sentence)."""
        
        elif field == 'patient_name':
            return """Generate a natural question asking for the patient's name. Sound friendly and professional. 
Make it short and natural (1 sentence)."""
        
        elif field == 'patient_age':
            return """Generate a natural question asking for the patient's age. Sound conversational. 
Keep it brief (1 sentence)."""
        
        elif field == 'patient_gender':
            return """Generate a natural question asking for the patient's gender. Provide options like 
'male, female, or other'. Make it sound natural (1 sentence)."""
        
        elif field == 'preferred_date':
            return """Generate a natural question asking when the customer wants to come for their test/appointment.
Mention options like 'today, tomorrow, or any specific date'. Sound like a real receptionist (1 sentence)."""
        
        elif field == 'preferred_time':
            return """Generate a natural question asking what time slot they prefer for their appointment.
Sound friendly and brief (1 sentence)."""
        
        elif field == 'collection_mode':
            return """Generate a natural question asking if they prefer home collection or visiting our center.
Make it sound like you're offering a helpful choice (1 sentence)."""
        
        elif field == 'collection_address':
            return """Generate a natural question asking for their address for home collection. 
Make it sound easy and natural (1 sentence)."""
        
        elif field == 'collection_pin':
            return """Generate a natural question asking for their PIN code/postal code for home collection.
Keep it brief (1 sentence)."""
        
        else:
            return f"Ask for {field} naturally"
    
    def _get_booking_question_system_prompt(self, field: str) -> str:
        """
        Get system prompt for LLM to generate natural booking question
        
        Args:
            field: Field being collected
        
        Returns:
            System prompt for question generation
        """
        return f"""You are a friendly healthcare receptionist in India booking appointments and tests.
Your task is to generate a SINGLE, natural, conversational question to ask the customer.

CRITICAL RULES:
1. Generate ONLY the question - no greeting, no explanation, no multiple options
2. Make it sound like a real person asking, not a robot
3. Keep it SHORT - maximum 1 sentence
4. Use the customer's language naturally
5. For {field}: Make the question specific and helpful
6. Sound warm, professional, and efficient

Generate the question NOW. Only the question, nothing else."""
    
    def advance_phase(self, new_phase: BookingPhase) -> None:
        """Move to next phase in booking workflow"""
        old_phase = self.state.phase
        self.state.phase = new_phase
        self.state.last_updated = datetime.now()
        logger.info(f"[BookingStateManager] Phase transition: {old_phase.value} → {new_phase.value}")
    
    # Placeholder service names set by keyword capture (not a real service choice)
    _PLACEHOLDER_SERVICE_NAMES = {'generic_test', 'clarification_requested', 'N/A', ''}
    
    def has_booking_data(self) -> bool:
        """
        True only if the caller actually gave booking details in this call's booking flow.
        
        Used to decide whether a call is saved to the bookings table / Google Sheet.
        Data pre-filled from patient lookup (name/age/gender of an existing patient)
        does NOT count - a general enquiry call must not create a booking row.
        """
        s = self.state
        if s.phase == BookingPhase.BOOKING_COMPLETE or s.booking_ref:
            return True
        if s.selected_service_id:
            return True
        if s.selected_service_name and s.selected_service_name not in self._PLACEHOLDER_SERVICE_NAMES:
            return True
        if s.preferred_date or s.preferred_time:
            return True
        # Any field the caller answered inside the booking flow (collect_response)
        return bool(s.collected_details)
    
    def mark_complete(self) -> bool:
        """
        Mark booking as ready for confirmation
        
        Returns:
            True if all required fields collected
        """
        # Validate all required fields
        required_fields = [
            'patient_name',
            'patient_age',
            'patient_gender',
            'selected_service_id',
            'preferred_date',
            'preferred_time',
            'collection_mode',
        ]
        
        # For home collection, also need address and pin
        if self.state.collection_mode == 'home':
            required_fields.extend(['collection_address', 'collection_pin'])
        
        # Check all required
        missing = []
        for field in required_fields:
            value = getattr(self.state, field, None)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(field)
        
        if missing:
            self.state.missing_fields = missing
            logger.warning(f"[BookingStateManager] Missing fields: {missing}")
            return False
        
        self.state.phase = BookingPhase.CONFIRMATION
        self.state.last_updated = datetime.now()
        logger.info(f"[BookingStateManager] Booking ready for confirmation")
        return True
    
    def to_dict(self) -> Dict[str, Any]:
        """Export state to dictionary"""
        return self.state.to_dict()
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BookingStateManager':
        """Create from dictionary"""
        state = BookingState.from_dict(data)
        return cls(state)
    
    def get_summary(self) -> Dict[str, Any]:
        """Get human-readable summary of booking state"""
        return {
            'call_id': self.state.call_id,
            'phase': self.state.phase.value,
            'patient_name': self.state.patient_name,
            'patient_age': self.state.patient_age,
            'service': self.state.selected_service_name,
            'date': self.state.preferred_date,
            'time': self.state.preferred_time,
            'collection': self.state.collection_mode,
            'missing_fields': self.state.missing_fields,
            'turn_number': self.state.turn_number,
        }
    
    def persist_to_redis(self, ttl_seconds: int = 3600) -> bool:
        """
        🔥 FIX: Persist booking state to Redis/memory for multi-turn conversation recovery
        
        Uses sync wrapper that falls back to in-memory store if Redis is unavailable.
        
        Args:
            ttl_seconds: Time to live in Redis (default 1 hour)
        
        Returns:
            True if persisted successfully to Redis or memory fallback
        """
        try:
            from ..redis import session_manager
            
            # Convert state to dictionary
            state_dict = self.state.to_dict()
            
            # Store in Redis/memory with key pattern: booking:{call_id}
            redis_key = f"booking:{self.state.call_id}"
            
            success = session_manager.set(redis_key, state_dict, ttl_seconds)
            
            if success:
                logger.info(f"[BookingStateManager] ✅ Persisted booking state: {redis_key}")
                logger.info(f"[BookingStateManager]    └─ Fallback: memory store (Redis unavailable or not in async context)")
                return True
            else:
                logger.warning(f"[BookingStateManager] ⚠️  Failed to persist booking state: {redis_key}")
                return False
        
        except Exception as e:
            logger.warning(f"[BookingStateManager] ⚠️  Could not persist to Redis: {e}")
            logger.warning(f"[BookingStateManager]    └─ Fallback: state remains in memory for this call")
            # Don't fail - just log warning, state is still in memory
            return False
    
    @staticmethod
    def retrieve_from_redis(call_id: str) -> Optional['BookingState']:
        """
        🔥 FIX: Retrieve booking state from Redis/memory for conversation recovery
        
        Args:
            call_id: Call ID to retrieve state for
        
        Returns:
            BookingState object if found, None if not found or expired
        """
        try:
            from ..redis import session_manager
            
            redis_key = f"booking:{call_id}"
            state_dict = session_manager.get(redis_key)
            
            if state_dict:
                logger.info(f"[BookingStateManager] ✅ Retrieved booking state from storage: {redis_key}")
                # Reconstruct BookingState from dictionary
                from .booking_state import BookingState
                state = BookingState(
                    call_id=state_dict.get('call_id'),
                    tenant_id=state_dict.get('tenant_id'),
                )
                # Restore all state attributes from dict
                for key, value in state_dict.items():
                    if hasattr(state, key):
                        setattr(state, key, value)
                return state
            else:
                logger.debug(f"[BookingStateManager] ⚠️  No booking state found in storage: {redis_key}")
                return None
        
        except Exception as e:
            logger.warning(f"[BookingStateManager] ⚠️  Could not retrieve from storage: {e}")
            return None
