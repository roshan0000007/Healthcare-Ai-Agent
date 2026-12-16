"""
PHASE 6: Unified Booking Orchestrator
Single source of truth for booking workflow
Integrates PHASE 4 (Intent Router), PHASE 5 (Semantic Understanding), and persistent state
Replaces: BookingStateManager, BookingConversationManager, BookingWorkflowOrchestrator
"""

import logging
import json
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


# =================================================================
# DATA STRUCTURES
# =================================================================

class BookingPhase(str, Enum):
    """Unified booking workflow phases"""
    GREETING = "greeting"
    SERVICE_SELECTION = "service_selection"
    DATE_SELECTION = "date_selection"
    TIME_SELECTION = "time_selection"
    PATIENT_INFO = "patient_info"
    COLLECTION_MODE = "collection_mode"
    ADDRESS_COLLECTION = "address_collection"
    CONFIRMATION = "confirmation"
    BOOKING_COMPLETE = "booking_complete"


@dataclass
class UnifiedBookingState:
    """
    Single source of truth for booking state
    Replaces BookingState, BookingDetails, etc.
    """
    
    # Call metadata
    call_id: str
    tenant_id: int
    caller_number: str
    language: str = 'en'
    
    # Workflow state
    phase: BookingPhase = BookingPhase.GREETING
    turn_number: int = 0
    
    # Extracted entities (from PHASE 5)
    detected_service: Optional[Dict[str, Any]] = None      # Service entity
    detected_date: Optional[Dict[str, Any]] = None         # Date entity
    detected_time: Optional[Dict[str, Any]] = None         # Time entity
    detected_health_domain: Optional[Dict[str, Any]] = None  # Health domain entity
    
    # Canonical booking data (after validation/lookup)
    service_id: Optional[int] = None        # Validated against DB
    service_name: Optional[str] = None      # Test/package name
    date: Optional[str] = None              # ISO format: YYYY-MM-DD
    time_slot_id: Optional[int] = None      # Slot ID
    time_display: Optional[str] = None      # Human readable: "10:00 AM"
    
    # Patient info
    patient_id: Optional[int] = None        # Existing or newly created
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None     # May differ from caller_number
    patient_age: Optional[int] = None
    patient_gender: Optional[str] = None    # 'M', 'F', 'O'
    patient_email: Optional[str] = None
    is_new_patient: bool = False
    
    # Collection details
    collection_mode: Optional[str] = None   # 'center' or 'home'
    collection_address: Optional[str] = None  # For home collection
    collection_city: Optional[str] = None
    collection_pin: Optional[str] = None
    
    # Validation & errors
    validation_errors: List[str] = field(default_factory=list)
    missing_fields: List[str] = field(default_factory=list)
    
    # Persistence
    booking_ref: Optional[str] = None       # Generated when complete
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.now)
    last_updated: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize for Redis storage"""
        data = asdict(self)
        data['phase'] = self.phase.value
        data['created_at'] = self.created_at.isoformat()
        data['last_updated'] = self.last_updated.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UnifiedBookingState':
        """Deserialize from Redis"""
        if isinstance(data.get('phase'), str):
            data['phase'] = BookingPhase(data['phase'])
        if isinstance(data.get('created_at'), str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if isinstance(data.get('last_updated'), str):
            data['last_updated'] = datetime.fromisoformat(data['last_updated'])
        return cls(**data)


# =================================================================
# BOOKING ORCHESTRATOR
# =================================================================

class UnifiedBookingOrchestrator:
    """
    Unified orchestrator for booking workflow
    
    Single turn flow:
    1. Load state from Redis
    2. Extract semantic entities (PHASE 5)
    3. Validate against database
    4. Update state
    5. Determine next phase
    6. Generate response
    7. Persist to Redis
    """
    
    # Multilingual prompts
    PROMPTS = {
        'en': {
            'SERVICE_SELECTION': "Which test or service would you like to book? You can say CBC, Thyroid, X-Ray, Ultrasound, etc.",
            'DATE_SELECTION': "What date would you prefer? You can say today, tomorrow, or any specific date.",
            'TIME_SELECTION': "What time slot works best for you?",
            'PATIENT_NAME': "May I have your full name, please?",
            'PATIENT_AGE': "How old are you?",
            'PATIENT_GENDER': "What is your gender? Please say Male, Female, or Other.",
            'COLLECTION_MODE': "Would you prefer home collection or collection at our center?",
            'ADDRESS_COLLECTION': "What is your collection address?",
            'CONFIRMATION': "Let me confirm your booking details:\nService: {service}\nDate: {date}\nTime: {time}\nCollection: {collection}\n\nIs everything correct? Please say yes to confirm.",
            'ERROR_SERVICE': "I didn't recognize that service. Could you try again or say CBC, Thyroid, X-Ray?",
            'ERROR_DATE': "Please choose a date within the next 30 days.",
            'ERROR_AGE': "Please tell me your age in numbers (1-120).",
            'ERROR_NAME': "Could you please provide your full name?",
            'SUCCESS': "Great! Your booking is confirmed. Your booking reference is: {ref}\nWe'll call you to confirm the details."
        },
        'hi': {
            'SERVICE_SELECTION': "आप कौन सी टेस्ट या सर्विस बुक करवाना चाहते हैं? सीबीसी, थायरायड, एक्सरे आदि कह सकते हैं।",
            'DATE_SELECTION': "आप कौन सी तारीख को बुकिंग करवाना चाहेंगे? कल, परसों, या कोई भी तारीख कह सकते हैं।",
            'TIME_SELECTION': "कौन सा समय आपको सुविधाजनक है?",
            'PATIENT_NAME': "कृपया बताइए, आपका पूरा नाम क्या है?",
            'PATIENT_AGE': "आपकी उम्र कितनी है?",
            'PATIENT_GENDER': "आपका लिंग क्या है? कृपया पुरुष, महिला, या अन्य कहें।",
            'COLLECTION_MODE': "क्या आप घर पर कलेक्शन करवाना चाहेंगे या सेंटर से?",
            'ADDRESS_COLLECTION': "आपका एड्रेस क्या है?",
            'CONFIRMATION': "आपकी बुकिंग की जानकारी:\nटेस्ट: {service}\nतारीख: {date}\nसमय: {time}\nकलेक्शन: {collection}\n\nक्या सब ठीक है? हाँ कहें।",
            'ERROR_SERVICE': "मैं वह सर्विस नहीं समझ पाई। कृपया दोबारा कहें या सीबीसी, थायरायड, एक्सरे कहें।",
            'ERROR_DATE': "कृपया अगले 30 दिनों की तारीख चुनिए।",
            'ERROR_AGE': "कृपया अपनी उम्र बताइए (1-120)।",
            'ERROR_NAME': "कृपया अपना पूरा नाम बताइए।",
            'SUCCESS': "बहुत अच्छा! आपकी बुकिंग पूरी हो गई। बुकिंग रेफरेंस: {ref}\nहम आपको कन्फर्मेशन के लिए कॉल करेंगे।"
        }
    }
    
    @staticmethod
    async def process_booking_turn(
        state: UnifiedBookingState,
        caller_input: str,
        language: str = 'en'
    ) -> Tuple[UnifiedBookingState, str, Dict[str, Any]]:
        """
        Process single turn of booking conversation
        
        Args:
            state: Current booking state
            caller_input: Caller's speech input
            language: Language code
        
        Returns:
            (updated_state, response_text, context_dict)
        """
        
        state.turn_number += 1
        logger.info(f"[BookingOrch] Turn {state.turn_number}: {caller_input[:50]}")
        
        try:
            # [STEP 1] Extract semantic entities
            from src.semantic import (
                SemanticUnderstandingEngine,
                ContextInterpreter,
                ConversationContext
            )
            
            entities = SemanticUnderstandingEngine.analyze(caller_input, language)
            
            # [STEP 2] Create semantic context
            context = ConversationContext(
                booking_phase=state.phase,
                pending_field=UnifiedBookingOrchestrator._get_pending_field(state),
                language=language,
                call_id=state.call_id,
                collected_info=state.to_dict()
            )
            
            # [STEP 3] Interpret input based on context
            interpretation = ContextInterpreter.interpret(caller_input, context)
            
            # [STEP 4] Update state with extracted information
            await UnifiedBookingOrchestrator._apply_interpretation(state, interpretation, entities)
            
            # [STEP 5] Validate extracted values
            errors = await UnifiedBookingOrchestrator._validate_state(state)
            state.validation_errors = errors
            
            if errors:
                # Validation failed - ask for clarification
                response = UnifiedBookingOrchestrator._generate_error_prompt(
                    state, errors[0], language
                )
                context_dict = {'error': errors[0], 'phase': state.phase.value}
                return state, response, context_dict
            
            # [STEP 6] Advance to next phase if current complete
            state = UnifiedBookingOrchestrator._advance_phase(state)
            
            # [STEP 7] Generate next response
            if state.phase == BookingPhase.BOOKING_COMPLETE:
                # Booking complete
                response, context_dict = await UnifiedBookingOrchestrator._generate_completion_response(
                    state, language
                )
            else:
                # More questions needed
                response, context_dict = UnifiedBookingOrchestrator._generate_next_question(
                    state, language
                )
            
            state.last_updated = datetime.now()
            
            # [STEP 8] Persist state
            await UnifiedBookingOrchestrator._persist_state(state)
            
            return state, response, context_dict
        
        except Exception as e:
            logger.error(f"[BookingOrch] Error: {str(e)}", exc_info=True)
            response = "Sorry, I had an issue processing your request. Could you please repeat?"
            return state, response, {'error': str(e)}
    
    # ================================================================
    # Private Helpers
    # ================================================================
    
    @staticmethod
    def _get_pending_field(state: UnifiedBookingState) -> Optional[str]:
        """Determine what field needs to be collected next"""
        
        if state.phase == BookingPhase.SERVICE_SELECTION:
            return 'SERVICE_SELECTION' if not state.service_id else None
        elif state.phase == BookingPhase.DATE_SELECTION:
            return 'DATE_SELECTION' if not state.date else None
        elif state.phase == BookingPhase.TIME_SELECTION:
            return 'TIME_SELECTION' if not state.time_slot_id else None
        elif state.phase == BookingPhase.PATIENT_INFO:
            if not state.patient_name:
                return 'PATIENT_NAME'
            elif not state.patient_age:
                return 'PATIENT_AGE'
            elif not state.patient_gender:
                return 'PATIENT_GENDER'
        elif state.phase == BookingPhase.COLLECTION_MODE:
            return 'COLLECTION_MODE' if not state.collection_mode else None
        elif state.phase == BookingPhase.ADDRESS_COLLECTION:
            return 'ADDRESS_COLLECTION' if not state.collection_address else None
        
        return None
    
    @staticmethod
    async def _apply_interpretation(
        state: UnifiedBookingState,
        interpretation: Dict,
        entities: Dict[str, List[Any]]
    ):
        """Update state based on interpretation"""
        
        field = interpretation.get('booking_field')
        value = interpretation.get('value')
        confidence = interpretation.get('confidence', 0.0)
        
        if field == 'service':
            state.detected_service = {
                'value': value,
                'confidence': confidence,
                'service_id': interpretation.get('service_id')
            }
            state.service_name = value
            state.service_id = interpretation.get('service_id')
        
        elif field == 'date':
            state.detected_date = {
                'value': value,
                'confidence': confidence,
                'normalized': interpretation.get('normalized_value')
            }
            state.date = interpretation.get('normalized_value', value)
        
        elif field == 'time':
            state.detected_time = {
                'value': value,
                'confidence': confidence
            }
            state.time_display = value
        
        elif field == 'patient_name':
            state.patient_name = value
        
        elif field == 'patient_age':
            state.patient_age = int(value) if value else None
        
        elif field == 'patient_gender':
            state.patient_gender = value
        
        elif field == 'collection_mode':
            state.collection_mode = value
        
        elif field == 'health_domain':
            state.detected_health_domain = interpretation.get('entities', [None])[0]
    
    @staticmethod
    async def _validate_state(state: UnifiedBookingState) -> List[str]:
        """Validate current state against business rules"""
        
        errors = []
        
        # Validate service
        if state.service_name and not state.service_id:
            # Look up service (would use database in production)
            from src.semantic import SemanticVectorSearch
            try:
                service_id = await SemanticVectorSearch.translate_to_service_id(
                    state.service_name,
                    state.language
                )
                if service_id:
                    state.service_id = service_id
                else:
                    errors.append(f"Service '{state.service_name}' not found")
            except Exception as e:
                logger.error(f"Service lookup error: {e}")
        
        # Validate date
        if state.date:
            try:
                date_obj = datetime.fromisoformat(state.date)
                if date_obj.date() < datetime.now().date():
                    errors.append("Date must be in the future")
                days_ahead = (date_obj.date() - datetime.now().date()).days
                if days_ahead > 30:
                    errors.append("Cannot book more than 30 days in advance")
            except Exception as e:
                errors.append("Invalid date format")
        
        # Validate patient age
        if state.patient_age:
            if state.patient_age < 1 or state.patient_age > 120:
                errors.append("Invalid age (must be 1-120)")
        
        # Validate patient name
        if state.patient_name:
            if len(state.patient_name.strip()) < 2:
                errors.append("Patient name too short")
        
        # Validate collection mode
        if state.collection_mode:
            if state.collection_mode not in ['center', 'home']:
                errors.append("Collection mode must be 'center' or 'home'")
        
        return errors
    
    @staticmethod
    def _advance_phase(state: UnifiedBookingState) -> UnifiedBookingState:
        """Advance to next phase if current is complete"""
        
        pending = UnifiedBookingOrchestrator._get_pending_field(state)
        
        if pending:
            # Still collecting in current phase
            return state
        
        # Phase complete, advance
        phase_sequence = [
            BookingPhase.GREETING,
            BookingPhase.SERVICE_SELECTION,
            BookingPhase.DATE_SELECTION,
            BookingPhase.TIME_SELECTION,
            BookingPhase.PATIENT_INFO,
            BookingPhase.COLLECTION_MODE,
            BookingPhase.ADDRESS_COLLECTION,
            BookingPhase.CONFIRMATION,
            BookingPhase.BOOKING_COMPLETE
        ]
        
        try:
            current_idx = phase_sequence.index(state.phase)
            next_idx = current_idx + 1
            
            # Handle conditional phases
            if state.phase == BookingPhase.COLLECTION_MODE:
                if state.collection_mode == 'center':
                    # Skip address collection for center pickup
                    next_idx = phase_sequence.index(BookingPhase.CONFIRMATION)
            
            if next_idx < len(phase_sequence):
                state.phase = phase_sequence[next_idx]
                logger.info(f"[BookingOrch] Advanced to phase: {state.phase.value}")
        except (ValueError, IndexError):
            pass
        
        return state
    
    @staticmethod
    def _generate_next_question(
        state: UnifiedBookingState,
        language: str
    ) -> Tuple[str, Dict[str, Any]]:
        """Generate question for next field to collect"""
        
        pending = UnifiedBookingOrchestrator._get_pending_field(state)
        
        prompts = UnifiedBookingOrchestrator.PROMPTS.get(language, UnifiedBookingOrchestrator.PROMPTS['en'])
        
        if not pending:
            question = "I need more information."
        else:
            question = prompts.get(pending, "Could you please repeat that?")
        
        context = {
            'phase': state.phase.value,
            'pending_field': pending,
            'turn_number': state.turn_number
        }
        
        return question, context
    
    @staticmethod
    def _generate_error_prompt(
        state: UnifiedBookingState,
        error: str,
        language: str
    ) -> str:
        """Generate clarification prompt for validation error"""
        
        prompts = UnifiedBookingOrchestrator.PROMPTS.get(language, UnifiedBookingOrchestrator.PROMPTS['en'])
        
        # Map error to helpful prompt
        if 'Service' in error:
            return prompts.get('ERROR_SERVICE', "I didn't understand that service.")
        elif 'Date' in error or 'date' in error:
            return prompts.get('ERROR_DATE', "Please choose a valid date.")
        elif 'Age' in error or 'age' in error:
            return prompts.get('ERROR_AGE', "Please tell me your age.")
        elif 'name' in error:
            return prompts.get('ERROR_NAME', "Please provide your name.")
        else:
            return error
    
    @staticmethod
    async def _generate_completion_response(
        state: UnifiedBookingState,
        language: str
    ) -> Tuple[str, Dict[str, Any]]:
        """Generate completion message after booking confirmed"""
        
        # In production, would persist booking to database here
        # For now, just generate reference
        from datetime import datetime as dt
        booking_ref = f"BK-{dt.now().strftime('%Y%m%d%H%M%S')}-{state.call_id[-4:]}"
        state.booking_ref = booking_ref
        
        prompts = UnifiedBookingOrchestrator.PROMPTS.get(language, UnifiedBookingOrchestrator.PROMPTS['en'])
        response = prompts['SUCCESS'].format(ref=booking_ref)
        
        context = {
            'booking_complete': True,
            'booking_ref': booking_ref,
            'service': state.service_name,
            'date': state.date,
            'patient_name': state.patient_name
        }
        
        return response, context
    
    @staticmethod
    async def _persist_state(state: UnifiedBookingState):
        """Save state to Redis for multi-turn conversation"""
        
        try:
            # In production, integrate with actual Redis
            # For now, just log persistence
            key = f"booking:{state.call_id}"
            logger.info(f"[BookingOrch] Persisting state to Redis: {key}")
        except Exception as e:
            logger.error(f"[BookingOrch] Persistence error: {e}")
    
    @staticmethod
    async def load_state(call_id: str) -> Optional[UnifiedBookingState]:
        """Load state from Redis"""
        
        try:
            # In production, load from actual Redis
            # For now, return None (new booking)
            logger.info(f"[BookingOrch] Loading state from Redis: booking:{call_id}")
            return None
        except Exception as e:
            logger.error(f"[BookingOrch] Load error: {e}")
            return None
    
    @staticmethod
    def create_new_state(
        call_id: str,
        tenant_id: int,
        caller_number: str,
        language: str = 'en'
    ) -> UnifiedBookingState:
        """Create new booking state for call"""
        
        return UnifiedBookingState(
            call_id=call_id,
            tenant_id=tenant_id,
            caller_number=caller_number,
            language=language,
            phase=BookingPhase.GREETING,
            turn_number=0
        )
