"""
Booking Orchestrator - Main workflow controller for booking conversations

Coordinates:
- Phase transitions (greeting → service → patient → collection → date → slot → confirmation)
- Field extraction using context extractors
- Next question generation
- Booking validation and persistence
- Error handling and retry logic
"""

import logging
from typing import Optional, Tuple, Dict, Any
from datetime import datetime

from .booking_models import (
    BookingPhase,
    BookingField,
    BookingState,
    BookingSession,
    PatientInfo,
    FieldExtractionResult,
)
from .booking_constants import (
    FIELD_PROMPTS,
    BOOKING_FIELDS_ORDER,
    BOOKING_PHASES,
)
from .booking_context_extractor import (
    BookingContextExtractor,
    get_field_extractor,
)
from .booking_intent_router import BookingIntentRouter
from .patient_service import PatientService

logger = logging.getLogger(__name__)


class BookingOrchestrator:
    """
    Main workflow orchestrator for booking conversations
    
    Responsibilities:
    - Initialize booking sessions
    - Process caller responses
    - Determine next field to collect
    - Generate prompts for fields
    - Manage phase transitions
    - Validate complete bookings
    """
    
    # ================================================================
    # SESSION INITIALIZATION
    # ================================================================
    
    @staticmethod
    def initialize_booking_session(
        call_id: str,
        tenant_id: int,
        patient_phone: str,
        language: str = "en",
    ) -> BookingSession:
        """
        Initialize a new booking session
        
        Args:
            call_id: Unique call identifier
            tenant_id: Tenant/organization ID
            patient_phone: Caller's phone number (from ARI/Asterisk)
            language: Conversation language (en, hi, hinglish)
        
        Returns:
            BookingSession ready for conversation
        """
        logger.info(f"[BookingOrchestrator] Initializing booking session: call_id={call_id}, language={language}")
        
        # Create initial booking state
        booking_state = BookingState(
            call_id=call_id,
            tenant_id=tenant_id,
            patient_phone=patient_phone,
            language=language,
            phase=BookingPhase.GREETING,
        )
        
        # Create session
        session = BookingSession(
            booking_state=booking_state,
            session_id=f"booking:{call_id}",
        )
        
        logger.info(f"[BookingOrchestrator] ✅ Booking session initialized")
        return session
    
    # ================================================================
    # RESPONSE PROCESSING
    # ================================================================
    
    @staticmethod
    def process_caller_response(
        booking_session: BookingSession,
        caller_text: str,
    ) -> Tuple[bool, Optional[BookingField], Optional[Any], Optional[str]]:
        """
        Process caller response and extract field value
        
        Args:
            booking_session: Current booking session
            caller_text: What the caller said
        
        Returns:
            Tuple of (success, field, value, error_message)
            - success: True if field extracted successfully
            - field: Which field was extracted (or None if error)
            - value: Extracted value (or None if error)
            - error_message: Error description if failed
        """
        logger.info(f"[BookingOrchestrator] Processing response: {caller_text[:60]}")
        
        booking_state = booking_session.booking_state
        
        # Increment turn count
        booking_state.turn_count += 1
        booking_state.last_updated = datetime.now()
        
        # Determine which field we're currently expecting
        expected_field = booking_state.get_next_field_to_collect()
        
        if not expected_field:
            # All fields collected
            logger.info(f"[BookingOrchestrator] ℹ️ All fields already collected")
            return False, None, None, "All fields already collected"
        
        logger.info(f"[BookingOrchestrator] Expected field: {expected_field.value}")
        
        # Get extractor for this field
        extractor_func = get_field_extractor(expected_field)
        if not extractor_func:
            logger.error(f"[BookingOrchestrator] ❌ No extractor for field: {expected_field.value}")
            return False, None, None, f"No extractor for field: {expected_field.value}"
        
        # Extract field using context-specific extractor
        result: FieldExtractionResult = extractor_func(
            caller_text=caller_text,
            language=booking_state.language,
        )
        
        logger.info(f"[BookingOrchestrator] Extraction result: field={result.field}, confidence={result.confidence}, valid={result.is_valid()}")
        
        if result.is_valid():
            # Successfully extracted field
            logger.info(f"[BookingOrchestrator] ✅ Field extracted: {expected_field.value} = {result.value}")
            
            # Store in booking state
            booking_state.extracted_fields[expected_field] = result.value
            
            # Clear any validation error for this field
            if expected_field in booking_state.validation_errors:
                del booking_state.validation_errors[expected_field]
            
            # Update specific fields in booking state based on field type
            BookingOrchestrator._update_booking_state_field(booking_state, expected_field, result.value)
            
            return True, expected_field, result.value, None
        
        else:
            # Extraction failed
            logger.warning(f"[BookingOrchestrator] ⚠️ Field extraction failed: {result.validation_error}")
            
            # Store validation error
            booking_state.validation_errors[expected_field] = result.validation_error or "Extraction failed"
            
            return False, expected_field, None, result.validation_error or "Could not extract field"
    
    # ================================================================
    # STATE FIELD UPDATES
    # ================================================================
    
    @staticmethod
    def _update_booking_state_field(
        booking_state: BookingState,
        field: BookingField,
        value: Any,
    ) -> None:
        """Update booking state with extracted field value"""
        
        if field == BookingField.SERVICE:
            booking_state.service_name = value.get("name") if isinstance(value, dict) else value
            if isinstance(value, dict):
                booking_state.service_id = value.get("id")
                booking_state.service_type = value.get("type")  # 'test' or 'package'
        
        elif field == BookingField.PATIENT_NAME:
            booking_state.patient.name = value
        
        elif field == BookingField.PATIENT_AGE:
            booking_state.patient.age = value
        
        elif field == BookingField.PATIENT_GENDER:
            booking_state.patient.gender = value
        
        elif field == BookingField.PATIENT_EMAIL:
            booking_state.patient.email = value
        
        elif field == BookingField.COLLECTION_MODE:
            booking_state.collection_mode = value
        
        elif field == BookingField.COLLECTION_ADDRESS:
            booking_state.collection_address = value
        
        elif field == BookingField.COLLECTION_PIN:
            booking_state.collection_pin = value
        
        elif field == BookingField.BOOKING_DATE:
            booking_state.booking_date = value
        
        elif field == BookingField.BOOKING_TIME:
            # TODO: When slot selection is implemented, store slot_id
            pass
    
    # ================================================================
    # NEXT QUESTION GENERATION
    # ================================================================
    
    @staticmethod
    def get_next_question(booking_session: BookingSession) -> Optional[str]:
        """
        Get the next question to ask the caller
        
        Args:
            booking_session: Current booking session
        
        Returns:
            Question text in appropriate language, or None if booking complete
        """
        booking_state = booking_session.booking_state
        
        # Determine next field to collect
        next_field = booking_state.get_next_field_to_collect()
        
        if not next_field:
            # Booking is complete
            logger.info(f"[BookingOrchestrator] Booking complete - no more fields to collect")
            return None
        
        logger.info(f"[BookingOrchestrator] Getting prompt for field: {next_field.value}")
        
        # Get prompt for this field
        prompts = FIELD_PROMPTS.get(next_field, {})
        prompt = prompts.get(booking_state.language, prompts.get("en", ""))
        
        # If there's a validation error for this field, include it in the prompt
        if next_field in booking_state.validation_errors:
            error = booking_state.validation_errors[next_field]
            prompt = f"I didn't understand that ({error}). {prompt}"
        
        logger.info(f"[BookingOrchestrator] Generated prompt: {prompt[:60]}")
        return prompt
    
    # ================================================================
    # BOOKING STATUS CHECKS
    # ================================================================
    
    @staticmethod
    def is_booking_complete(booking_session: BookingSession) -> bool:
        """
        Check if all required fields are collected
        
        Args:
            booking_session: Current booking session
        
        Returns:
            True if booking ready to confirm
        """
        return booking_session.booking_state.is_complete()
    
    @staticmethod
    def get_completion_status(booking_session: BookingSession) -> Dict[str, Any]:
        """
        Get detailed completion status
        
        Args:
            booking_session: Current booking session
        
        Returns:
            Dict with completion info
        """
        booking_state = booking_session.booking_state
        
        # Determine which fields are required
        if booking_state.patient.is_existing and booking_state.patient.is_complete():
            required_fields = set(BOOKING_FIELDS_ORDER["existing_patient"])
        else:
            required_fields = set(BOOKING_FIELDS_ORDER["new_patient"])
        
        # Add conditional fields
        if booking_state.collection_mode == "home":
            required_fields.add(BookingField.COLLECTION_ADDRESS)
            required_fields.add(BookingField.COLLECTION_PIN)
        
        # Check which fields are collected
        collected_fields = set(booking_state.extracted_fields.keys())
        missing_fields = required_fields - collected_fields
        
        return {
            "is_complete": len(missing_fields) == 0,
            "required_fields": [f.value for f in required_fields],
            "collected_fields": [f.value for f in collected_fields],
            "missing_fields": [f.value for f in missing_fields],
            "completion_percentage": int((len(collected_fields) / len(required_fields) * 100)) if required_fields else 0,
            "turn_count": booking_state.turn_count,
        }
    
    # ================================================================
    # BOOKING CONFIRMATION
    # ================================================================
    
    @staticmethod
    def generate_booking_confirmation(booking_session: BookingSession, language: Optional[str] = None) -> str:
        """
        Generate confirmation message for completed booking
        
        Args:
            booking_session: Current booking session
            language: Language for confirmation (use booking language if None)
        
        Returns:
            Confirmation message text
        """
        booking_state = booking_session.booking_state
        lang = language or booking_state.language
        
        # Build confirmation summary
        lines = []
        
        lines.append("=== Booking Confirmation ===")
        lines.append("")
        
        # Patient info
        if booking_state.patient.name:
            lines.append(f"Patient: {booking_state.patient.name}")
        if booking_state.patient.age:
            lines.append(f"Age: {booking_state.patient.age}")
        if booking_state.patient.gender:
            gender_map = {"M": "Male", "F": "Female", "O": "Other"}
            lines.append(f"Gender: {gender_map.get(booking_state.patient.gender, booking_state.patient.gender)}")
        
        lines.append("")
        
        # Service info
        if booking_state.service_name:
            lines.append(f"Service: {booking_state.service_name}")
        
        lines.append("")
        
        # Collection info
        if booking_state.collection_mode:
            mode_map = {"center": "At Collection Center", "home": "Home Collection"}
            lines.append(f"Collection: {mode_map.get(booking_state.collection_mode, booking_state.collection_mode)}")
        
        if booking_state.collection_mode == "home":
            if booking_state.collection_address:
                lines.append(f"Address: {booking_state.collection_address}")
            if booking_state.collection_pin:
                lines.append(f"PIN: {booking_state.collection_pin}")
        
        lines.append("")
        
        # Booking date/time
        if booking_state.booking_date:
            lines.append(f"Date: {booking_state.booking_date.strftime('%Y-%m-%d')}")
        if booking_state.selected_slot:
            lines.append(f"Time: {booking_state.selected_slot.time.strftime('%H:%M')}")
        
        lines.append("")
        
        if booking_state.total_amount:
            lines.append(f"Total Amount: ₹{booking_state.total_amount:.2f}")
        
        lines.append("")
        lines.append("Your booking will be confirmed shortly.")
        
        return "\n".join(lines)
    
    # ================================================================
    # ERROR RECOVERY
    # ================================================================
    
    @staticmethod
    def retry_field_extraction(
        booking_session: BookingSession,
        field: BookingField,
    ) -> str:
        """
        Generate retry prompt for failed field extraction
        
        Args:
            booking_session: Current booking session
            field: Field to retry
        
        Returns:
            Retry prompt text
        """
        booking_state = booking_session.booking_state
        
        prompts = FIELD_PROMPTS.get(field, {})
        prompt = prompts.get(booking_state.language, prompts.get("en", ""))
        
        error = booking_state.validation_errors.get(field, "Could not understand")
        
        return f"I didn't quite catch that ({error}). {prompt}"
    
    # ================================================================
    # HELPER METHODS
    # ================================================================
    
    @staticmethod
    def lookup_and_validate_patient(
        booking_session: BookingSession,
    ) -> Tuple[bool, Optional[str]]:
        """
        Look up patient by phone and validate status
        
        Args:
            booking_session: Current booking session
        
        Returns:
            Tuple of (found, error_message)
        """
        booking_state = booking_session.booking_state
        
        logger.info(f"[BookingOrchestrator] Looking up patient: {booking_state.patient_phone}")
        
        # Lookup patient
        found, patient_info = PatientService.lookup_patient(
            phone=booking_state.patient_phone,
            tenant_id=booking_state.tenant_id,
        )
        
        if found:
            logger.info(f"[BookingOrchestrator] ✅ Existing patient found: {patient_info.name}")
            # Update booking state with patient info
            booking_state.patient = patient_info
            return True, None
        else:
            logger.info(f"[BookingOrchestrator] ℹ️ New patient - will collect details")
            # Mark as new patient, will collect details
            booking_state.patient = patient_info
            return False, None
    
    @staticmethod
    def save_session_to_redis(
        booking_session: BookingSession,
        redis_client,
    ) -> bool:
        """
        Save booking session to Redis for persistence
        
        Args:
            booking_session: Booking session to save
            redis_client: Redis client
        
        Returns:
            True if saved successfully
        """
        try:
            session_key = booking_session.session_id
            json_data = booking_session.to_json()
            
            # Store with 30-minute TTL
            redis_client.setex(session_key, 1800, json_data)
            
            logger.info(f"[BookingOrchestrator] ✅ Session saved to Redis: {session_key}")
            return True
        
        except Exception as e:
            logger.error(f"[BookingOrchestrator] ❌ Error saving to Redis: {e}", exc_info=True)
            return False
    
    @staticmethod
    def load_session_from_redis(
        call_id: str,
        redis_client,
    ) -> Optional[BookingSession]:
        """
        Load booking session from Redis
        
        Args:
            call_id: Call ID to look up
            redis_client: Redis client
        
        Returns:
            BookingSession if found, None otherwise
        """
        try:
            session_key = f"booking:{call_id}"
            json_data = redis_client.get(session_key)
            
            if not json_data:
                logger.info(f"[BookingOrchestrator] ℹ️ No session found in Redis: {session_key}")
                return None
            
            # Decode if bytes
            if isinstance(json_data, bytes):
                json_data = json_data.decode('utf-8')
            
            booking_session = BookingSession.from_json(json_data, session_key)
            
            logger.info(f"[BookingOrchestrator] ✅ Session loaded from Redis: {session_key}")
            return booking_session
        
        except Exception as e:
            logger.error(f"[BookingOrchestrator] ❌ Error loading from Redis: {e}", exc_info=True)
            return None
    
    @staticmethod
    def clear_session_from_redis(
        call_id: str,
        redis_client,
    ) -> bool:
        """
        Clear booking session from Redis (after booking complete or failed)
        
        Args:
            call_id: Call ID
            redis_client: Redis client
        
        Returns:
            True if cleared successfully
        """
        try:
            session_key = f"booking:{call_id}"
            redis_client.delete(session_key)
            
            logger.info(f"[BookingOrchestrator] ✅ Session cleared from Redis: {session_key}")
            return True
        
        except Exception as e:
            logger.error(f"[BookingOrchestrator] ❌ Error clearing from Redis: {e}", exc_info=True)
            return False


def get_booking_orchestrator() -> type:
    """Get booking orchestrator class"""
    return BookingOrchestrator
