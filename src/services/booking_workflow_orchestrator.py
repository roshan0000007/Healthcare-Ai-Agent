"""
Booking Workflow Orchestrator
Integrates all booking services into a unified workflow
Manages the complete booking journey from intent detection to confirmation
"""

import logging
import json
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

from ..models import db
from .booking_state_manager import BookingStateManager, BookingPhase, BookingState
from .patient_lookup_service import PatientLookupService
from .test_package_matching_service import TestPackageMatchingService
from .slot_query_service import SlotQueryService
from .booking_persistence_service import BookingPersistenceService
from .booking_confirmation_generator import BookingConfirmationGenerator
from .booking_context_manager import BookingContextManager

logger = logging.getLogger(__name__)


class BookingWorkflowOrchestrator:
    """
    Orchestrates complete booking workflow
    
    Flow:
    1. Detect booking intent
    2. Instant patient lookup by phone
    3. One-by-one field collection (name, age, test, date, time, collection mode, address)
    4. Slot availability check and reservation
    5. Atomic booking persistence
    6. Natural confirmation
    """
    
    # After this many failed answers, these fields are filled with "N/A" and the flow moves on
    MAX_FIELD_RETRIES = 3
    AUTO_FILL_AFTER_RETRIES = ('collection_pin', 'collection_address')
    
    @staticmethod
    def initialize_booking_session(
        call_id: str,
        tenant_id: int,
        caller_number: str,
        language: str = 'en',
    ) -> BookingStateManager:
        """
        Initialize booking session when intent detected
        
        🔥 PHASE 5 FIX: Wrapped with Flask app context for patient lookup
        
        Args:
            call_id: Unique call ID
            tenant_id: Tenant ID
            caller_number: Caller's phone number (E164)
            language: Language (en/hi/bn)
        
        Returns:
            BookingStateManager instance
        """
        from ..app import app
        
        # 🔥 CRITICAL: Wrap with Flask app context to ensure patient lookup works
        with app.app_context():
            logger.info(f"[BookingOrch] 🆕 Initializing booking session")
            logger.info(f"[BookingOrch]    ├─ Call ID: {call_id}")
            logger.info(f"[BookingOrch]    ├─ Tenant ID: {tenant_id}")
            logger.info(f"[BookingOrch]    ├─ Caller: {caller_number}")
            logger.info(f"[BookingOrch]    └─ Language: {language}")
            
            # Create initial booking state
            booking_state = BookingState(
                call_id=call_id,
                tenant_id=tenant_id,
                caller_number=caller_number,
                language=language,
                phase=BookingPhase.PATIENT_LOOKUP,
            )
            
            # Create manager
            manager = BookingStateManager(booking_state)
            
            # 🔥 PHASE 12 FIX: Always go to SERVICE_SELECTION first
            # This ensures we ask "which service" before collecting patient details
            # Then we can collect patient details during booking after service is selected
            
            # Try patient lookup but don't use it to skip service selection
            patient_lookup = PatientLookupService.lookup_by_phone(caller_number, tenant_id)
            
            if patient_lookup.found:
                # Existing patient - populate info but still ask for service first
                logger.info(f"[BookingOrch] ✅ Existing patient found: {patient_lookup.name}")
                manager.state.patient_id = patient_lookup.patient_id
                # Older records may hold a whole sentence ("कि मेरा नाम अजय") → use the name only
                from .patient_lookup_service import sanitize_stored_name
                manager.state.patient_name = sanitize_stored_name(patient_lookup.name)
                manager.state.patient_phone = patient_lookup.phone
                manager.state.patient_age = patient_lookup.age
                manager.state.patient_gender = patient_lookup.gender
                manager.state.is_new_patient = False
            else:
                # New patient - will collect details after service selection
                logger.info(f"[BookingOrch] 🆕 New patient - will collect details after service")
                manager.state.is_new_patient = True
                
                # 🔥 CRITICAL FIX: Ensure caller_number is from ARI cache, never empty/None
                if not caller_number or caller_number == "unknown":
                    from ..handlers.call_handler import get_cached_ari_caller_number
                    cached_number = get_cached_ari_caller_number(call_id)
                    if cached_number:
                        caller_number = cached_number
                        logger.info(f"[BookingOrch] ✅ Using ARI cached caller number: {caller_number}")
                    else:
                        logger.error(f"[BookingOrch] ❌ WARNING: Caller number is empty/unknown and ARI cache is also empty!")
                
                manager.state.patient_phone = caller_number
                logger.info(f"[BookingOrch]    Patient phone set to: {manager.state.patient_phone}")
            
            # 🔥 PHASE 12 FIX: ALWAYS go to SERVICE_SELECTION first
            manager.advance_phase(BookingPhase.SERVICE_SELECTION)
            
            logger.info(f"[BookingOrch] ✅ Session initialized, phase: {manager.state.phase.value}")
            logger.info(f"[BookingOrch]    Is new patient: {manager.state.is_new_patient}")
            logger.info(f"[BookingOrch]    Will collect: service, name (if new), age, gender, date, time")
            return manager
    
    @staticmethod
    def _get_field_default_value(field_name: str, caller_response: str) -> Optional[Any]:
        """
        🔥 PHASE 15 FIX: Get intelligent default value for a field after 3 retries
        
        When caller has been asked a field 3 times and still can't provide valid input,
        auto-accept with a sensible default based on the field type.
        
        Args:
            field_name: Name of the field being collected
            caller_response: What the caller said (for context)
        
        Returns:
            Default value to use, or None if no suitable default exists
        """
        import re
        
        caller_lower = caller_response.lower().strip()
        
        if field_name == 'preferred_time':
            # 🔥 PHASE 15: For timing, check if any AM/PM indicator present
            is_am = any(word in caller_lower for word in ['am', 'morning', 'सुबह', 'সকাল', 'morning'])
            is_pm = any(word in caller_lower for word in ['pm', 'afternoon', 'evening', 'शाम', 'সন্ধ্যা', 'दोपहर'])
            
            if is_am:
                # Default to 10:00 AM (middle of 9-11:59 AM range)
                return "10:00"
            elif is_pm:
                # Default to 15:00 (3:00 PM, middle of 12-6:30 PM range)
                return "15:00"
            else:
                # No time indicator - default to morning
                return "10:00"
        
        elif field_name == 'collection_mode':
            # 🔥 Default to center if caller keeps saying unclear things
            return "center"
        
        elif field_name == 'patient_gender':
            # Default to 'O' (Other) if extraction keeps failing
            return 'O'
        
        # For other fields (name, age, date), there's no sensible default
        return None
    
    @staticmethod
    def process_caller_response(
        manager: BookingStateManager,
        caller_response: str,
        llm_understanding: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Process caller's response in current booking phase
        
        🔥 PHASE 18 FIX: Detect side-questions BEFORE field extraction
        - If caller asks informational question (timings, fasting, etc.), answer it and preserve state
        - Then re-prompt for the exact missing booking field
        - Implements strict sequential slot collection
        
        Args:
            manager: BookingStateManager instance
            caller_response: Transcribed caller response
            llm_understanding: Optional LLM-extracted entities (name, age, etc.)
        
        Returns:
            Tuple: (success, field_extracted, field_data)
        """
        from ..app import app
        
        # 🔥 CRITICAL: Wrap with Flask app context for all database operations
        with app.app_context():
            try:
                language = manager.state.language or 'en'
                response_lower = caller_response.lower().strip()
                
                # ========== STEP 0: Explicit confirmation (yes / no) ==========
                # 🔥 FIX: Once every field is collected the caller is asked "Shall I confirm?".
                # Previously nothing handled the answer, so the phase never reached
                # BOOKING_COMPLETE and the booking was never saved or confirmed.
                if (manager.get_next_field_to_collect() is None
                        and manager.state.phase == BookingPhase.CONFIRMATION):
                    decision = BookingWorkflowOrchestrator._classify_confirmation(response_lower)
                    logger.info(f"[BookingOrch] ✅ Confirmation answer: '{caller_response}' → {decision}")
                    if decision == 'yes':
                        manager.advance_phase(BookingPhase.BOOKING_COMPLETE)
                        manager.persist_to_redis()
                        return True, 'CONFIRMED', {'confirmed': True}
                    if decision == 'no':
                        return False, 'CONFIRMATION_DECLINED', {'original_response': caller_response}
                    return False, 'CONFIRMATION_UNCLEAR', {'original_response': caller_response}
                
                # ========== STEP 1: Detect Side-Questions (FAQ/Informational) ==========
                # 🔥 FIX: Check for side-questions BEFORE attempting field extraction
                # This prevents "What is clinic timing?" from being misclassified as a collection_mode answer
                
                logger.info(f"[BookingOrch] 🔍 STEP 1: Checking for side-questions (FAQ/informational)")
                
                # Side-question keywords mapped by intent
                side_question_patterns = {
                    'en': {
                        'timing': ['timing', 'time', 'open', 'close', 'hours', 'available', 'when', 'schedule'],
                        'fasting': ['fasting', 'fast', 'empty', 'stomach', 'eat', 'breakfast', 'prepare', 'requirement'],
                        'address': ['address', 'location', 'where', 'center', 'branch', 'facility', 'place'],
                        'pricing': ['price', 'cost', 'charge', 'fee', 'rate', 'expensive', 'discount'],
                        'report': ['report', 'result', 'when', 'delivery', 'ready', 'days', 'get'],
                        'procedure': ['procedure', 'how', 'process', 'steps', 'what', 'during', 'blood'],
                    },
                    'hi': {
                        'timing': ['समय', 'कब', 'खुला', 'बंद', 'घंटे', 'उपलब्ध', 'शेड्यूल'],
                        'fasting': ['उपवास', 'खाली', 'पेट', 'खाना', 'नाश्ता', 'तैयारी', 'आवश्यकता'],
                        'address': ['पता', 'स्थान', 'कहां', 'केंद्र', 'शाखा', 'सुविधा'],
                        'pricing': ['कीमत', 'लागत', 'शुल्क', 'दर', 'महंगा', 'छूट'],
                        'report': ['रिपोर्ट', 'परिणाम', 'कब', 'डिलीवरी', 'तैयार', 'दिन'],
                        'procedure': ['प्रक्रिया', 'कैसे', 'चरण', 'क्या', 'रक्त'],
                    },
                    'bn': {
                        'timing': ['সময়', 'কখন', 'খোলা', 'বন্ধ', 'ঘন্টা', 'উপলব্ধ', 'সময়সূচী'],
                        'fasting': ['উপবাস', 'খালি', 'পেট', 'খাওয়া', 'নাস্তা', 'প্রস্তুতি', 'প্রয়োজন'],
                        'address': ['ঠিকানা', 'অবস্থান', 'কোথায়', 'কেন্দ্র', 'শাখা', 'সুবিধা'],
                        'pricing': ['মূল্য', 'খরচ', 'চার্জ', 'ফি', 'হার', 'দামী', 'ছাড়'],
                        'report': ['রিপোর্ট', 'ফলাফল', 'কখন', 'ডেলিভারি', 'প্রস্তুত', 'দিন'],
                        'procedure': ['পদ্ধতি', 'কীভাবে', 'পদক্ষেপ', 'কী', 'রক্ত'],
                    }
                }
                
                patterns = side_question_patterns.get(language, side_question_patterns['en'])
                detected_intent = None
                
                # 🔥 FIX: Only treat input as a side-question when it is phrased as a question.
                # Plain answers like "center", "morning time", "blood test", "10 am" contain
                # keywords ('center', 'time', 'blood') and were wrongly diverted to FAQ,
                # so collection mode / time / service were never captured.
                question_starters = ('what', 'when', 'where', 'how', 'which', 'why', 'is ', 'are ',
                                     'do ', 'does ', 'can ', 'could ', 'will ', 'should ',
                                     'kya', 'kab', 'kahan', 'kaise', 'kitna', 'kitne', 'kaun',
                                     'क्या', 'कब', 'कहां', 'कहाँ', 'कैसे', 'कितना', 'कौन',
                                     'কি', 'কখন', 'কোথায়', 'কীভাবে', 'কত')
                is_question = ('?' in caller_response
                               or response_lower.startswith(question_starters)
                               or any(f" {q}" in f" {response_lower}" for q in ('kya hai', 'kab hai', 'kitna hai', 'kitne ka')))
                if not is_question:
                    patterns = {}
                
                for intent, keywords in patterns.items():
                    for keyword in keywords:
                        if keyword.lower() in response_lower:
                            detected_intent = intent
                            logger.info(f"[BookingOrch] 💡 Side-question DETECTED: '{intent}' (keyword: '{keyword}')")
                            break
                    if detected_intent:
                        break
                
                # If side-question detected, handle it
                if detected_intent:
                    logger.info(f"[BookingOrch] 🎯 SIDE-QUESTION HANDLING:")
                    logger.info(f"[BookingOrch]    ├─ Intent: {detected_intent}")
                    logger.info(f"[BookingOrch]    ├─ Question: {caller_response}")
                    logger.info(f"[BookingOrch]    └─ Current booking phase: {manager.state.phase}")
                    
                    # Return special flag to trigger FAQ answer in receptionist_flow
                    # WITHOUT modifying booking state
                    return False, 'SIDE_QUESTION', {
                        'is_side_question': True,
                        'intent': detected_intent,
                        'original_question': caller_response,
                        'current_phase': str(manager.state.phase),
                        'pending_field': manager.get_next_field_to_collect(),
                    }
                
                logger.info(f"[BookingOrch] ✅ No side-question detected - proceeding with field extraction")
                
                # ========== STEP 2: Farewell Detection ==========
                # 🔥 FIX: Check for farewell intent FIRST
                farewell_keywords = {
                    'en': ['bye', 'goodbye', 'exit', 'quit', 'cancel', 'nevermind', 'forget it', 'later'],
                    'hi': ['bye', 'अलविदा', 'बाय', 'निकलो', 'खत्म करो', 'भूल जाओ'],
                    'bn': ['bye', 'বাই', 'বিদায়', 'বাদ দিন', 'থেকে আসব']
                }
                
                farewell_words = [w for w in farewell_keywords.get(language, farewell_keywords['en'])
                                  if w != 'later']  # "come later in the evening" is not an exit
                
                import re as _re
                _padded = ' ' + _re.sub(r"[^\w\s\u0900-\u097F\u0980-\u09FF]", ' ', response_lower) + ' '
                for farewell_word in farewell_words:
                    # 🔥 FIX: whole-word match only (substring matched e.g. "bye" in other words)
                    if f" {farewell_word.lower()} " in _padded:
                        logger.warning(f"[BookingOrch] 👋 FAREWELL DETECTED: '{caller_response}'")
                        logger.warning(f"[BookingOrch]    Caller wants to exit booking flow")
                        return False, "FAREWELL", {"reason": "caller_exit", "original_response": caller_response}
                
                next_field = manager.get_next_field_to_collect()
                
                if not next_field:
                    logger.info(f"[BookingOrch] ✅ All fields collected")
                    return True, None, None
                
                logger.info(f"[BookingOrch] 📝 Processing response for field: {next_field}")
                logger.info(f"[BookingOrch]    Caller said: '{caller_response}'")
                
                # ========== STEP 3: Extract Field Value ==========
                # Extract field value
                if llm_understanding and next_field in llm_understanding:
                    # Use LLM extraction if provided
                    field_value = llm_understanding.get(next_field)
                    logger.info(f"[BookingOrch]    Using LLM extraction: {field_value}")
                else:
                    # 🔥 PHASE 16 FIX: Use context manager extraction
                    field_value = BookingContextManager.extract_field_from_response(
                        manager, caller_response, manager.state.language
                    )
                
                # 🔥 FIX: Handle SUGGESTIONS_NEEDED marker from service extraction
                # This occurs when caller says "blood test" but exact match fails
                # Instead of looping, we provide service suggestions
                if (isinstance(field_value, dict) and 
                    field_value.get('type') == 'SUGGESTIONS_NEEDED' and
                    next_field == 'selected_service'):
                    
                    logger.info(f"[BookingOrch] 💡 SUGGESTIONS_NEEDED marker detected")
                    logger.info(f"[BookingOrch]    Original input: {field_value.get('original_input')}")
                    
                    # Return special flag that triggers service suggestions in receptionist flow
                    return False, next_field, {
                        'needs_suggestions': True,
                        'reason': 'service_not_recognized',
                        'intent_confirmed': True,
                        'original_input': field_value.get('original_input'),
                    }
                
                # 🔥 PHASE 16 FIX: If service extraction failed, don't just return failure
                # Instead, ask for confirmation or move to next field
                if field_value is None and next_field == 'selected_service':
                    logger.warning(f"[BookingOrch] ⚠️  Service not extracted - checking for implied intent")
                    
                    # Check if caller is expressing BOOKING intent (even without specific service)
                    booking_keywords = {
                        'en': ['book', 'appointment', 'schedule', 'test', 'check', 'want', 'need'],
                        'hi': ['बुक', 'अपॉइंटमेंट', 'टेस्ट', 'चाहते', 'चाहती', 'करना', 'है'],
                        'bn': ['বুক', 'অ্যাপয়েন্টমেন্ট', 'পরীক्षা', 'চান', 'প्রয়োজন']
                    }
                    
                    keywords = booking_keywords.get(language, booking_keywords['en'])
                    caller_lower = caller_response.lower()
                    
                    # If booking intent detected, return a flag to ask for service suggestions again
                    if any(kw.lower() in caller_lower for kw in keywords):
                        logger.info(f"[BookingOrch] 🎯 Booking intent detected, need service specification")
                        # Return special flag to ask for service with options
                        return False, next_field, {'needs_suggestions': True, 'reason': 'incomplete_service'}
                    
                    logger.warning(f"[BookingOrch] ❌ Could not extract {next_field}")
                    return False, next_field, None
                
                if field_value is None:
                    # 🔥 FIX: don't loop forever on optional address details. After 3 failed
                    # answers for PIN / address, store "N/A" and move on to the next question.
                    retries = manager.state.field_retry_counts.get(next_field, 0) + 1
                    manager.state.field_retry_counts[next_field] = retries
                    if next_field in BookingWorkflowOrchestrator.AUTO_FILL_AFTER_RETRIES and \
                            retries >= BookingWorkflowOrchestrator.MAX_FIELD_RETRIES:
                        logger.warning(f"[BookingOrch] ⚠️ {next_field} not understood after {retries} attempts "
                                       f"→ filling 'N/A' and moving to next question")
                        field_value = 'N/A'
                    else:
                        logger.warning(f"[BookingOrch] ❌ Could not extract {next_field} "
                                       f"(attempt {retries}/{BookingWorkflowOrchestrator.MAX_FIELD_RETRIES})")
                        manager.persist_to_redis()
                        return False, next_field, {
                            'error': f'{next_field}_not_extracted',
                            'tried_text': caller_response,
                            'attempt': retries,
                        }
                
                # 🔥 PHASE 17: For service selection with dict field_value, don't validate strict requirements
                # (selected_service_id being None is acceptable for keyword-captured services)
                if next_field == 'selected_service' and isinstance(field_value, dict):
                    # Skip strict validation - keyword-captured services may not have ID yet
                    logger.info(f"[BookingOrch] ⏭️  Skipping strict validation for service field (keyword capture OK)")
                    is_valid = True
                else:
                    # Validate field for other fields
                    is_valid, error = BookingContextManager.validate_field_value(next_field, field_value)
                    
                    if not is_valid:
                        logger.warning(f"[BookingOrch] ❌ Validation failed: {error}")
                        return False, next_field, {'error': error}
                
                # 🔥 PHASE 17: Handle KEYWORD_CAPTURED and SUGGESTIONS_NEEDED markers
                # These don't block state persistence - they just provide context
                if isinstance(field_value, dict):
                    if field_value.get('type') == 'KEYWORD_CAPTURED':
                        logger.info(f"[BookingOrch] 🔑 KEYWORD_CAPTURED detected - no service_id yet, but keyword captured")
                        logger.info(f"[BookingOrch]    ├─ Keyword type: {field_value.get('keyword_type')}")
                        logger.info(f"[BookingOrch]    ├─ Service name: {field_value.get('service_name')}")
                        logger.info(f"[BookingOrch]    └─ Requires Vector DB response: {field_value.get('requires_vector_db_response')}")
                        
                        # Return marker to trigger Vector DB/LLM response in receptionist_flow
                        # DON'T block state persistence
                        return False, next_field, field_value
                    
                    if field_value.get('type') == 'SUGGESTIONS_NEEDED':
                        logger.info(f"[BookingOrch] 💡 SUGGESTIONS_NEEDED marker - service not specific enough")
                        logger.info(f"[BookingOrch]    ├─ Reason: {field_value.get('reason')}")
                        logger.info(f"[BookingOrch]    └─ Original input: {field_value.get('original_input')}")
                        
                        # Return marker for suggestions (don't block on service_id being None)
                        return False, next_field, {
                            'needs_suggestions': True,
                            'reason': field_value.get('reason', 'service_not_specific'),
                            'original_input': field_value.get('original_input')
                        }
                
                # Store collected value
                turn_number = manager.state.turn_number + 1
                manager.collect_response(next_field, field_value, turn_number, confidence=0.95)
                
                logger.info(f"[BookingOrch] ✅ Collected {next_field} = {str(field_value)[:50]}")
                
                # 🔥 FIX: Persist booking state to Redis after each response
                # Safe to persist even if selected_service_id is None (PHASE 17 FIX)
                manager.persist_to_redis()
                logger.info(f"[BookingOrch]    Booking state persisted to Redis")
                
                # 🔥 PHASE 16 FIX: Properly advance phases based on field collected
                if next_field == 'patient_name' and manager.state.is_new_patient:
                    manager.state.patient_name = field_value
                
                elif next_field == 'selected_service' and isinstance(field_value, dict):
                    # 🔥 PHASE 17: Service selected - handle both full match and keyword-only capture
                    # Even if service_id is None, we can still persist the captured service_name and proceed
                    logger.info(f"[BookingOrch] 📦 Service field handling:")
                    logger.info(f"[BookingOrch]    ├─ Type: {field_value.get('type')}")
                    logger.info(f"[BookingOrch]    ├─ ID: {field_value.get('id')}")
                    logger.info(f"[BookingOrch]    ├─ Name: {field_value.get('name')}")
                    
                    manager.state.selected_service_type = field_value.get('type')
                    manager.state.selected_service_id = field_value.get('id')  # May be None if only keyword captured
                    manager.state.selected_service_name = field_value.get('name')
                    manager.state.selected_service_price = field_value.get('price')
                    
                    # Doctor/OPD consultation, ultrasound and radiology are visits at the
                    # center - skip the "home collection or center?" question for them.
                    if field_value.get('type') == 'service':
                        manager.state.collection_mode = 'center'
                        logger.info(f"[BookingOrch]    ├─ Service visit at center (collection_mode=center, no home collection)")
                    
                    # Advance phase regardless of whether service_id was resolved
                    # (selected_service_id being None doesn't block progression)
                    if manager.state.is_new_patient:
                        manager.advance_phase(BookingPhase.PATIENT_DETAILS)
                        logger.info(f"[BookingOrch] ✅ Service captured (ID={field_value.get('id')}) for NEW patient → advancing to PATIENT_DETAILS phase")
                    else:
                        manager.advance_phase(BookingPhase.DATE_SELECTION)
                        logger.info(f"[BookingOrch] ✅ Service captured (ID={field_value.get('id')}) for EXISTING patient → advancing to DATE_SELECTION phase")
                
                elif next_field == 'patient_age':
                    manager.state.patient_age = field_value
                
                elif next_field == 'patient_gender':
                    manager.state.patient_gender = field_value
                    # After all patient details collected, move to date selection
                    manager.advance_phase(BookingPhase.DATE_SELECTION)
                
                elif next_field == 'preferred_date':
                    # Date selected - validate slots are available
                    manager.state.preferred_date = field_value
                    
                    # 🔥 PHASE 4 FIX: Validate available slots for this date
                    slots_result = BookingWorkflowOrchestrator.get_available_slots_for_date(
                        manager, field_value
                    )
                    
                    if not slots_result.get('available'):
                        logger.warning(f"[BookingOrch] ⚠️  No slots available on {field_value}")
                        # 🔥 FIX: clear the date so the date question is asked again
                        # (otherwise flow moved on to time with a date that has no slots)
                        manager.state.preferred_date = None
                        manager.state.available_slots = []
                        # Return flag to ask for different date
                        return False, next_field, {
                            'needs_retry': True,
                            'reason': 'no_slots_available',
                            'message': slots_result.get('message', 'No slots available for that date')
                        }
                    
                    # Slots are available - store them and prepare for time selection
                    manager.state.available_slots = slots_result.get('slots', [])
                    logger.info(f"[BookingOrch] ✅ Slots available: {len(manager.state.available_slots)}")
                    manager.advance_phase(BookingPhase.TIME_SELECTION)
                
                elif next_field == 'preferred_time':
                    # Time selected - validate it's one of the available slots
                    manager.state.preferred_time = field_value
                    
                    # 🔥 PHASE 4 FIX: Validate time matches available slots
                    # Try to find a slot with this time
                    matching_slot = None
                    for slot in manager.state.available_slots:
                        if slot.get('time') == field_value or field_value in str(slot.get('text', '')):
                            matching_slot = slot
                            break
                    
                    # 🔥 FIX: normalised time match against ALL bookable slots for the date
                    # (offered list is only top-3; formats differ e.g. '10:00' vs '10:00:00' / '10 AM')
                    if not matching_slot:
                        from .booking_persistence_service import BookingPersistenceService
                        db_slot = BookingPersistenceService.resolve_slot(
                            manager.state.tenant_id, manager.state.preferred_date, field_value,
                            mode=manager.state.collection_mode, require_capacity=True, allow_nearest=False)
                        if db_slot:
                            matching_slot = {'slot_id': db_slot.id, 'time': db_slot.start.strftime('%H:%M')}
                            manager.state.preferred_time = db_slot.start.strftime('%H:%M')
                            logger.info(f"[BookingOrch] ✅ Time '{field_value}' matched DB slot {db_slot.id} "
                                        f"({db_slot.start.strftime('%H:%M')}-{db_slot.end.strftime('%H:%M')})")
                    
                    if not matching_slot:
                        logger.warning(f"[BookingOrch] ⚠️  Time {field_value} not in available slots")
                        # Undo the stored time so the same field is asked again
                        manager.state.preferred_time = None
                        manager.state.slot_id = None
                        if not manager.state.available_slots:
                            # No slot list for this date (e.g. date restored from Redis) → re-ask date
                            manager.state.preferred_date = None
                            manager.advance_phase(BookingPhase.DATE_SELECTION)
                            return False, 'preferred_date', {
                                'needs_retry': True,
                                'reason': 'no_slots_available',
                                'message': 'Sorry, I could not find an open slot for that day. Which other date would suit you?'
                            }
                        offered = ", ".join(s.get('time', '') for s in manager.state.available_slots if s.get('time'))
                        # Return flag to ask for different time
                        return False, next_field, {
                            'needs_retry': True,
                            'reason': 'invalid_time',
                            'message': f'That time is not available. Available times are {offered}. Which one would you like?'
                        }
                    
                    # Store slot ID if matched
                    if matching_slot:
                        manager.state.slot_id = matching_slot.get('slot_id')
                    
                    logger.info(f"[BookingOrch] ✅ Time selected: {field_value}")
                    if manager.state.collection_mode == 'center' and manager.get_next_field_to_collect() is None:
                        # Mode already fixed (center visit service) → go straight to confirmation
                        manager.advance_phase(BookingPhase.CONFIRMATION)
                    else:
                        manager.advance_phase(BookingPhase.COLLECTION_MODE)
                
                elif next_field == 'collection_mode':
                    # 🔥 FIX #3: STRICT COLLECTION_MODE VALIDATION
                    # Only accept explicit "home" keyword - everything else stays null until confirmed
                    # This prevents "What is timing?" from being misclassified as "center"
                    
                    if field_value == 'home':
                        manager.state.collection_mode = 'home'
                        manager.advance_phase(BookingPhase.ADDRESS_COLLECTION)
                        logger.info(f"[BookingOrch] ✅ Collection mode: HOME → advancing to ADDRESS_COLLECTION")
                    elif field_value == 'center':
                        manager.state.collection_mode = 'center'
                        manager.advance_phase(BookingPhase.CONFIRMATION)
                        logger.info(f"[BookingOrch] ✅ Collection mode: CENTER → advancing to CONFIRMATION")
                    else:
                        logger.warning(f"[BookingOrch] ⚠️  Invalid collection_mode value: {field_value}")
                        return False, next_field, {'error': 'invalid_collection_mode', 'value': field_value}
                
                elif next_field == 'collection_address':
                    manager.state.collection_address = field_value
                
                elif next_field == 'collection_pin':
                    # All address details collected
                    manager.state.collection_pin = field_value
                    manager.advance_phase(BookingPhase.CONFIRMATION)
                
                # ========== STEP 4: Check if Ready for Confirmation ==========
                # 🔥 FIX #2: EXPLICIT CONFIRMATION REQUIRED
                # Don't auto-transition CONFIRMATION → BOOKING_COMPLETE
                # Always ask "Should I confirm this booking?" to the caller
                
                next_field_to_collect = manager.get_next_field_to_collect()
                if next_field_to_collect is None and manager.state.phase == BookingPhase.CONFIRMATION:
                    logger.info(f"[BookingOrch] ✅ ALL FIELDS COLLECTED - Ready for explicit customer confirmation")
                    logger.info(f"[BookingOrch]    ├─ Patient: {manager.state.patient_name}")
                    logger.info(f"[BookingOrch]    ├─ Service: {manager.state.selected_service_name}")
                    logger.info(f"[BookingOrch]    ├─ Date/Time: {manager.state.preferred_date} {manager.state.preferred_time}")
                    logger.info(f"[BookingOrch]    ├─ Collection: {manager.state.collection_mode}")
                    logger.info(f"[BookingOrch]    └─ ⚠️  AWAITING explicit confirmation from caller (DO NOT auto-complete)")
                    
                    # Return special marker that tells receptionist_flow to ask for explicit confirmation
                    return True, 'READY_FOR_CONFIRMATION', {
                        'booking_summary': {
                            'patient_name': manager.state.patient_name,
                            'service': manager.state.selected_service_name,
                            'date': manager.state.preferred_date,
                            'time': manager.state.preferred_time,
                            'collection_mode': manager.state.collection_mode,
                            'address': manager.state.collection_address if manager.state.collection_mode == 'home' else None,
                            'pin': manager.state.collection_pin if manager.state.collection_mode == 'home' else None,
                        }
                    }
                
                return True, next_field, {'field': next_field, 'value': field_value}
            
            except Exception as e:
                logger.error(f"[BookingOrch] Error processing response: {e}")
                import traceback
                logger.error(f"[BookingOrch] Traceback: {traceback.format_exc()}")
                return False, None, {'error': str(e)}
    
    @staticmethod
    def get_next_question(manager: BookingStateManager) -> Optional[str]:
        """
        Get the next question to ask the caller
        
        Args:
            manager: BookingStateManager instance
        
        Returns:
            Question string in target language
        """
        
        question_info = manager.get_next_question()
        if not question_info:
            return None
        
        logger.info(f"[BookingOrch] ❓ Next question: {question_info['field']}")
        return question_info['prompt']
    
    @staticmethod
    def get_available_slots_for_date(
        manager: BookingStateManager,
        date_str: str,
    ) -> Dict[str, Any]:
        """
        Get available slots for a specific date
        
        Args:
            manager: BookingStateManager instance
            date_str: Date in YYYY-MM-DD format
        
        Returns:
            Dict with available slots
        """
        from ..app import app
        
        # 🔥 PHASE 4 FIX: Wrap with Flask app context for database queries
        with app.app_context():
            try:
                slots = SlotQueryService.get_available_slots(
                    tenant_id=manager.state.tenant_id,
                    date=date_str,
                    collection_mode=manager.state.collection_mode,
                )
                
                if not slots:
                    logger.warning(f"[BookingOrch] ❌ No slots available for {date_str}")
                    return {
                        'available': False,
                        'date': date_str,
                        'message': f"Sorry, no slots available on {date_str}. Please choose another date."
                    }
                
                # 🔥 FIX: one entry per distinct time (center+home rows share times) and a
                # spread across the day instead of only the first 3 morning slots
                unique = {}
                for slot in slots:
                    unique.setdefault(slot.time, slot)
                distinct = list(unique.values())
                if len(distinct) > 4:
                    step = (len(distinct) - 1) / 3
                    distinct = [distinct[round(i * step)] for i in range(4)]
                
                # Format slots naturally
                formatted_slots = []
                for slot in distinct:
                    slot_text = SlotQueryService.format_slot_naturally(
                        slot, manager.state.language
                    )
                    formatted_slots.append({
                        'slot_id': slot.slot_id,
                        'text': slot_text,
                        'time': slot.time,
                    })
                
                logger.info(f"[BookingOrch] ✅ Found {len(formatted_slots)} available slots")
                
                return {
                    'available': True,
                    'date': date_str,
                    'slots': formatted_slots,
                }
            
            except Exception as e:
                logger.error(f"[BookingOrch] Error getting slots: {e}")
                return {
                    'available': False,
                    'error': str(e),
                }
    
    @staticmethod
    def confirm_and_persist_booking(
        manager: BookingStateManager,
    ) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """
        Persist complete booking to database with full conversation logging
        
        🔥 COMPLETE FLOW:
        1. Validate all required fields collected
        2. Create patient if new (with UHID)
        3. Atomic booking transaction:
           - Reserve slot (increment booked counter)
           - Create booking record
           - Create booking items
           - Update call log
        4. Log booking completion with all details
        5. Save full conversation history
        6. Export to Google Sheets (async, non-blocking)
        7. Return booking reference with full details
        
        Args:
            manager: BookingStateManager instance with all details collected
        
        Returns:
            Tuple: (success, booking_ref, booking_details_dict)
        """
        from ..app import app
        from ..services.booking_conversation_logger import BookingConversationLogger
        from ..services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
        
        # 🔥 CRITICAL: Wrap with Flask app context for all database operations
        with app.app_context():
            try:
                logger.info(f"[BookingOrch] 💾 Starting booking confirmation and persistence")
                logger.info(f"[BookingOrch]    Call ID: {manager.state.call_id}")
                logger.info(f"[BookingOrch]    Patient: {manager.state.patient_name} (new: {manager.state.is_new_patient})")
                logger.info(f"[BookingOrch]    Service: {manager.state.selected_service_name}")
                logger.info(f"[BookingOrch]    Date: {manager.state.preferred_date}, Time: {manager.state.preferred_time}")
                logger.info(f"[BookingOrch]    Slot ID: {manager.state.slot_id}")
                
                # ===== STEP 1: Validate all required fields =====
                logger.info(f"[BookingOrch] ✅ Step 1: Validating required fields")
                if not manager.mark_complete():
                    logger.error(f"[BookingOrch] ❌ Booking incomplete: missing {manager.state.missing_fields}")
                    missing_text = ", ".join(manager.state.missing_fields)
                    return False, None, {'error': f"Missing fields: {missing_text}"}
                
                logger.info(f"[BookingOrch] ✅ All required fields present")
                
                # ===== STEP 2: Create patient if new =====
                logger.info(f"[BookingOrch] ✅ Step 2: Patient creation/lookup")
                
                if manager.state.is_new_patient and not manager.state.patient_id:
                    logger.info(f"[BookingOrch] 🆕 New patient detected - creating record")
                    logger.info(f"[BookingOrch]    Name: {manager.state.patient_name}")
                    logger.info(f"[BookingOrch]    Age: {manager.state.patient_age}")
                    logger.info(f"[BookingOrch]    Gender: {manager.state.patient_gender}")
                    logger.info(f"[BookingOrch]    Phone: {manager.state.patient_phone}")
                    
                    success, patient_id, error = PatientLookupService.create_new_patient(
                        tenant_id=manager.state.tenant_id,
                        caller_number=manager.state.patient_phone,
                        name=manager.state.patient_name,
                        age=manager.state.patient_age,
                        gender=manager.state.patient_gender,
                    )
                    
                    if not success:
                        logger.error(f"[BookingOrch] ❌ Patient creation failed: {error}")
                        return False, None, {'error': f"Patient registration failed: {error}"}
                    
                    manager.state.patient_id = patient_id
                    logger.info(f"[BookingOrch] ✅ Patient created successfully: ID {patient_id}")
                
                elif manager.state.patient_id:
                    logger.info(f"[BookingOrch] ✅ Using existing patient: ID {manager.state.patient_id}")
                else:
                    logger.error(f"[BookingOrch] ❌ No patient ID available")
                    return False, None, {'error': "Patient information missing"}
                
                # ===== STEP 3: Persist booking (atomic transaction) =====
                logger.info(f"[BookingOrch] ✅ Step 3: Persisting booking to database (ATOMIC)")
                
                # 🔥 FIX #8: Use requested_items instead of single service
                # This preserves all tests/packages requested across the conversation
                logger.info(f"[BookingOrch] 📋 Requested items to persist:")
                for idx, item in enumerate(manager.state.requested_items, 1):
                    logger.info(f"[BookingOrch]    {idx}. {item['name']} (type: {item['type']}, matched: {item['matched']}, price: ₹{item['price'] or 'TBD'})")
                
                # For backward compatibility, use first matched item as primary service
                primary_item = None
                for item in manager.state.requested_items:
                    if item['matched'] and item['id']:
                        primary_item = item
                        break
                
                # If no matched items, use first item (even if unmatched)
                if not primary_item and manager.state.requested_items:
                    primary_item = manager.state.requested_items[0]
                
                # Fallback: service captured directly on state (requested_items not populated)
                if (not primary_item or not primary_item.get('id')) and manager.state.selected_service_id:
                    primary_item = {
                        'type': manager.state.selected_service_type or 'test',
                        'id': manager.state.selected_service_id,
                        'name': manager.state.selected_service_name,
                        'price': manager.state.selected_service_price,
                        'matched': True,
                    }
                
                if not primary_item:
                    logger.error(f"[BookingOrch] ❌ No items in requested_items")
                    return False, None, {'error': "No services requested"}
                
                result = BookingPersistenceService.persist_complete_booking(
                    tenant_id=manager.state.tenant_id,
                    call_id=manager.state.call_id,
                    patient_id=manager.state.patient_id,
                    patient_name=manager.state.patient_name,
                    patient_phone=manager.state.patient_phone,
                    patient_age=manager.state.patient_age,
                    patient_gender=manager.state.patient_gender,
                    service_type=primary_item.get('type', 'test'),
                    service_id=primary_item.get('id'),
                    service_name=primary_item.get('name'),
                    service_price=primary_item.get('price'),
                    slot_id=manager.state.slot_id,
                    collection_mode=manager.state.collection_mode,
                    collection_address=manager.state.collection_address,
                    collection_pin=manager.state.collection_pin,
                    # 🔥 FIX #8: Pass all requested items (new parameter)
                    requested_items=manager.state.requested_items,
                    preferred_date=manager.state.preferred_date,
                    preferred_time=manager.state.preferred_time,
                )
                
                if not result.success:
                    logger.error(f"[BookingOrch] ❌ Booking persistence failed")
                    logger.error(f"[BookingOrch]    Error: {result.error}")
                    return False, None, {
                        'error': f"Booking failed: {result.error}",
                        'slot_problem': result.error in ("Slot not selected", "Slot not found")
                                        or 'full' in (result.error or '').lower(),
                    }
                
                # Store booking reference and ID
                manager.state.booking_ref = result.booking_ref
                if result.details.get('slot_id'):
                    manager.state.slot_id = result.details.get('slot_id')
                
                logger.info(f"[BookingOrch] ✅✅✅ BOOKING PERSISTED SUCCESSFULLY")
                logger.info(f"[BookingOrch]    Booking ID: {result.booking_id}")
                logger.info(f"[BookingOrch]    Reference: {result.booking_ref}")
                logger.info(f"[BookingOrch]    Patient: {manager.state.patient_id}")
                logger.info(f"[BookingOrch]    Slot: {manager.state.slot_id}")
                logger.info(f"[BookingOrch]    Total: ₹{manager.state.selected_service_price}")
                
                # 🔥 VERIFICATION: Query actual saved booking from DB to ensure commit succeeded
                try:
                    from ..models import Booking, Patient, Slot, Test, Package
                    
                    # Query actual booking from DB
                    booking = Booking.query.filter_by(id=result.booking_id, tenant_id=manager.state.tenant_id).first()
                    if booking:
                        logger.info(f"[BookingOrch] ✅ Booking verified in DB: {booking.booking_ref}")
                        logger.info(f"[BookingOrch]    DB Patient ID: {booking.patient_id}")
                        logger.info(f"[BookingOrch]    DB Slot ID: {booking.slot_id}")
                        logger.info(f"[BookingOrch]    DB Amount: ₹{booking.total}")
                        logger.info(f"[BookingOrch]    DB Status: {booking.status}")
                        
                        # Verify slot was updated
                        slot = Slot.query.get(booking.slot_id)
                        if slot:
                            logger.info(f"[BookingOrch] ✅ Slot verified in DB:")
                            logger.info(f"[BookingOrch]    Booked count: {slot.booked}/{slot.capacity}")
                    else:
                        logger.error(f"[BookingOrch] ❌ WARNING: Booking not found in DB after commit!")
                        logger.error(f"[BookingOrch]    Booking ID: {result.booking_id}")
                        logger.error(f"[BookingOrch]    This should NOT happen if DB commit succeeded!")
                except Exception as verify_error:
                    logger.error(f"[BookingOrch] ⚠️  Could not verify booking in DB: {verify_error}")
                
                manager.advance_phase(BookingPhase.BOOKING_COMPLETE)
                
                # ===== STEP 4: Log booking completion =====
                logger.info(f"[BookingOrch] ✅ Step 4: Logging booking completion")
                
                booking_summary = {
                    'patient_name': manager.state.patient_name,
                    'service': manager.state.selected_service_name,
                    'date': manager.state.preferred_date,
                    'time': manager.state.preferred_time,
                    'amount': manager.state.selected_service_price,
                    'mode': manager.state.collection_mode,
                }
                
                log_success = BookingConversationLogger.log_booking_complete(
                    call_id=manager.state.call_id,
                    booking_id=result.booking_id,
                    booking_ref=result.booking_ref,
                    booking_summary=booking_summary,
                )
                
                if log_success:
                    logger.info(f"[BookingOrch] ✅ Booking completion logged to database")
                else:
                    logger.warning(f"[BookingOrch] ⚠️  Failed to log booking completion (non-critical)")
                
                # ===== STEP 5: Save conversation history =====
                logger.info(f"[BookingOrch] ✅ Step 5: Saving conversation history")
                
                # Get all collected details from manager state
                turn_number = manager.state.turn_number
                logger.info(f"[BookingOrch]    Total turns: {turn_number}")
                logger.info(f"[BookingOrch]    Conversation saved with booking reference: {result.booking_ref}")
                
                # Conversation is already logged per-turn via BookingConversationLogger.log_booking_turn()
                # This just confirms all conversation data is properly linked to booking
                logger.info(f"[BookingOrch]    ✅ All {turn_number} turns linked to booking {result.booking_ref}")
                
                # ===== STEP 6: Export to Google Sheets (async, non-blocking) =====
                logger.info(f"[BookingOrch] ✅ Step 6: Preparing Google Sheets export (async)")
                
                BookingWorkflowOrchestrator._export_to_google_sheets_async(
                    result.to_dict() if hasattr(result, 'to_dict') else result.details,
                    manager
                )
                
                # ===== STEP 7: Push booking to Spark CRM (async, non-blocking) =====
                logger.info(f"[BookingOrch] ✅ Step 7: Pushing booking to CRM (async)")
                try:
                    from .crm_booking_exporter import CRMBookingExporter
                    CRMBookingExporter.push_booking_async(
                        result.to_dict() if hasattr(result, 'to_dict') else result.details,
                        manager
                    )
                except Exception as crm_error:
                    logger.warning(f"[BookingOrch] ⚠️  Could not start CRM push (non-critical): {crm_error}")
                
                # ===== BUILD COMPREHENSIVE DETAILS RESPONSE =====
                booking_details = {
                    'booking_id': result.booking_id,
                    'booking_ref': result.booking_ref,
                    'patient_id': manager.state.patient_id,
                    'patient_name': manager.state.patient_name,
                    'patient_phone': manager.state.patient_phone,
                    'patient_age': manager.state.patient_age,
                    'patient_gender': manager.state.patient_gender,
                    'appointment_date': manager.state.preferred_date,
                    'appointment_time': manager.state.preferred_time,
                    'service_type': manager.state.selected_service_type,
                    'service_id': manager.state.selected_service_id,
                    'service_name': manager.state.selected_service_name,
                    'service_price': manager.state.selected_service_price,
                    'collection_type': manager.state.collection_mode,
                    'collection_address': manager.state.collection_address,
                    'collection_pin': manager.state.collection_pin,
                    'total_amount': manager.state.selected_service_price,
                    'slot_id': manager.state.slot_id,
                    'is_new_patient': manager.state.is_new_patient,
                    'call_id': manager.state.call_id,
                    'tenant_id': manager.state.tenant_id,
                }
                
                logger.info(f"[BookingOrch] ✅ BOOKING CONFIRMATION COMPLETE")
                logger.info(f"[BookingOrch]    Status: SUCCESS")
                logger.info(f"[BookingOrch]    Booking Ref: {result.booking_ref}")
                logger.info(f"[BookingOrch]    Patient: {manager.state.patient_name}")
                logger.info(f"[BookingOrch]    Service: {manager.state.selected_service_name}")
                logger.info(f"[BookingOrch]    Amount: ₹{manager.state.selected_service_price}")
                logger.info(f"[BookingOrch]    DB Status: SAVED ✓")
                logger.info(f"[BookingOrch]    Logs Status: SAVED ✓")
                logger.info(f"[BookingOrch]    Google Sheets: QUEUED FOR EXPORT ✓")
                
                # Return success with all details
                return True, result.booking_ref, booking_details
            
            except Exception as e:
                logger.error(f"[BookingOrch] ❌ Unexpected error during booking confirmation")
                logger.error(f"[BookingOrch]    Exception: {str(e)}")
                logger.error(f"[BookingOrch]    Type: {type(e).__name__}")
                import traceback
                logger.error(f"[BookingOrch]    Traceback: {traceback.format_exc()}")
                return False, None, {'error': f"Booking error: {str(e)}"}
    
    @staticmethod
    def generate_confirmation_message(
        manager: BookingStateManager,
        booking_details: Dict[str, Any],
    ) -> str:
        """
        Generate comprehensive confirmation message with all booking details
        
        🔥 ENHANCED BOOKING CONFIRMATION:
        - Shows all collected details (name, service, date, time, collection mode, address)
        - Includes booking reference for customer's records
        - Multi-language support (EN, HI, BN)
        - Displays total amount
        - Includes preparation instructions if applicable
        
        Args:
            manager: BookingStateManager instance
            booking_details: Details from booking persistence result with booking_id, booking_ref, etc.
        
        Returns:
            Confirmation message text with all booking details
        """
        
        try:
            from datetime import datetime
            
            # 🔥 FIX #8: Use requested_items instead of single service
            # Build service list from all requested items
            if manager.state.requested_items:
                services_list = []
                total_price = 0
                
                for item in manager.state.requested_items:
                    services_list.append(f"  • {item['name']}" + (f" (₹{item['price']})" if item['price'] else ""))
                    if item['price']:
                        total_price += item['price']
                
                services_text = "\n".join(services_list)
                service_summary = f"{len(manager.state.requested_items)} service(s)"
                display_price = total_price if total_price > 0 else manager.state.selected_service_price or 0
            else:
                # Fallback to single service if no requested_items
                services_text = f"  • {manager.state.selected_service_name}"
                service_summary = "Service"
                display_price = manager.state.selected_service_price or 0
            
            # Extract all details from manager state
            booking_ref = manager.state.booking_ref or booking_details.get('booking_ref', 'N/A')
            patient_name = manager.state.patient_name or 'Patient'
            appointment_date = manager.state.preferred_date or 'N/A'
            appointment_time = manager.state.preferred_time or 'N/A'
            collection_mode = manager.state.collection_mode or 'center'
            collection_address = manager.state.collection_address or ''
            
            language = manager.state.language or 'en'
            
            # Parse date for display
            try:
                date_obj = datetime.strptime(appointment_date, '%Y-%m-%d').date()
                date_display = date_obj.strftime('%d-%b-%Y')  # e.g., "18-Dec-2026"
            except:
                date_display = appointment_date
            
            # Build confirmation message based on language
            if language == 'hi':
                confirmation = f"""
आपकी बुकिंग सफलतापूर्वक पूरी हो गई है!

बुकिंग विवरण:
📋 संदर्भ नंबर: {booking_ref}
👤 रोगी का नाम: {patient_name}
🏥 सेवाएं ({service_summary}):
{services_text}
💰 कुल राशि: ₹{display_price}
📅 तारीख: {date_display}
⏰ समय: {appointment_time}
📍 संग्रह विधि: {'घर पर संग्रह' if collection_mode == 'home' else 'केंद्र पर'}
"""
                if collection_mode == 'home' and collection_address:
                    confirmation += f"📬 पता: {collection_address}\n"
                
                confirmation += f"""
कृपया अपने संदर्भ नंबर {booking_ref} को नोट करें।
आपको कुछ समय में एक पुष्टि एसएमएस प्राप्त होगा।
धन्यवाद! अपॉलो हेल्थकेयर में आपका स्वागत है।
"""
            
            elif language == 'bn':
                confirmation = f"""
আপনার বুকিং সফলভাবে সম্পন্ন হয়েছে!

বুকিং বিবরণ:
📋 রেফারেন্স নম্বর: {booking_ref}
👤 রোগীর নাম: {patient_name}
🏥 সেবা ({service_summary}):
{services_text}
💰 মোট পরিমাণ: ₹{display_price}
📅 তারিখ: {date_display}
⏰ সময়: {appointment_time}
📍 সংগ্রহ পদ্ধতি: {'বাড়িতে সংগ্রহ' if collection_mode == 'home' else 'কেন্দ্রে'}
"""
                if collection_mode == 'home' and collection_address:
                    confirmation += f"📬 ঠিকানা: {collection_address}\n"
                
                confirmation += f"""
অনুগ্রহ করে আপনার রেফারেন্স নম্বর {booking_ref} মনে রাখুন।
আপনি শীঘ্রই একটি নিশ্চিতকরণ এসএমএস পাবেন।
ধন্যবাদ! অ্যাপোলো হেলথকেয়ারে আপনাকে স্বাগতম।
"""
            
            else:  # English
                confirmation = f"""
Your booking has been confirmed successfully!

Booking Details:
📋 Reference Number: {booking_ref}
👤 Patient Name: {patient_name}
🏥 Services ({service_summary}):
{services_text}
💰 Total Amount: ₹{display_price}
📅 Date: {date_display}
⏰ Time: {appointment_time}
📍 Collection Mode: {'Home Collection' if collection_mode == 'home' else 'Center'}
"""
                if collection_mode == 'home' and collection_address:
                    confirmation += f"📬 Address: {collection_address}\n"
                
                confirmation += f"""
Please save your reference number {booking_ref} for your records.
You will receive a confirmation SMS shortly.
Thank you for choosing Apollo Healthcare!
"""
            
            logger.info(f"[BookingOrch] 📢 Generated detailed confirmation message")
            logger.info(f"[BookingOrch]    Booking Ref: {booking_ref}")
            logger.info(f"[BookingOrch]    Patient: {patient_name}")
            logger.info(f"[BookingOrch]    Service: {manager.state.selected_service_name}")
            logger.info(f"[BookingOrch]    Date: {date_display}, Time: {appointment_time}")
            logger.info(f"[BookingOrch]    Collection: {collection_mode}")
            if collection_mode == 'home':
                logger.info(f"[BookingOrch]    Address: {collection_address}")
            
            # 🔥 FIX: This text is spoken by TTS - strip emojis/bullets and flatten lines
            import re as _re
            spoken = _re.sub(r'[\U0001F000-\U0001FFFF\u2300-\u23FF\u2600-\u27BF\u2022\uFE0F]', '', confirmation)
            spoken = _re.sub(r'₹\s*(\d+)(?:\.0+)?', r'\1 rupees', spoken)
            spoken = _re.sub(r'\s*\n\s*', '. ', spoken.strip())
            spoken = _re.sub(r'(\.\s*){2,}', '. ', spoken)
            spoken = _re.sub(r':\.\s*', ': ', spoken)
            spoken = _re.sub(r'!\.', '!', spoken)
            spoken = _re.sub(r'\s{2,}', ' ', spoken).strip()
            return spoken
        
        except Exception as e:
            logger.error(f"[BookingOrch] ❌ Error generating confirmation: {e}", exc_info=True)
            return "Your booking has been confirmed. Thank you for choosing Apollo Healthcare!"
    
    @staticmethod
    def _classify_confirmation(response_lower: str) -> str:
        """Classify caller's answer to 'Shall I confirm?' as 'yes' / 'no' / 'unclear'."""
        import re as _re
        cleaned = _re.sub(r"[^\w\s'\u0900-\u097F\u0980-\u09FF]", ' ', response_lower)
        text = ' ' + _re.sub(r'\s+', ' ', cleaned) + ' '
        no_words = [' no ', ' nope ', ' not ', ' dont ', " don't ", ' change ', ' wrong ', ' cancel ',
                    ' nahi ', ' nahin ', ' mat ', ' galat ', ' badlo ', ' नहीं ', ' नही ', ' मत ', ' না ', ' ना ']
        yes_words = [' yes ', ' yeah ', ' yep ', ' sure ', ' ok ', ' okay ', ' confirm ', ' confirmed ',
                     ' correct ', ' right ', ' fine ', ' go ahead ', ' book it ', ' please do ', ' done ',
                     ' haan ', ' han ', ' ha ', ' ji ', ' theek ', ' thik ', ' bilkul ', ' sahi ', ' kar do ',
                     ' हाँ ', ' हां ', ' जी ', ' ठीक ', ' बिल्कुल ', ' सही ', ' হ্যাঁ ', ' ঠিক ']
        if any(w in text for w in no_words):
            return 'no'
        if any(w in text for w in yes_words):
            return 'yes'
        return 'unclear'
    
    @staticmethod
    def generate_confirmation_prompt(manager: BookingStateManager) -> str:
        """Spoken summary + explicit 'shall I confirm?' question before saving the booking."""
        s = manager.state
        language = s.language or 'en'
        try:
            date_display = datetime.strptime(s.preferred_date, '%Y-%m-%d').strftime('%d %B %Y')
        except Exception:
            date_display = s.preferred_date or ''
        service = s.selected_service_name or 'your test'
        price = f" for {int(float(s.selected_service_price))} rupees" if s.selected_service_price else ""
        if s.collection_mode == 'home':
            # "N/A" (auto-filled after 3 failed attempts) is not read out to the caller
            addr = s.collection_address if s.collection_address and s.collection_address != 'N/A' else ''
            pin = s.collection_pin if s.collection_pin and s.collection_pin != 'N/A' else ''
            # PIN spoken digit by digit ("2 2 2 3 0 2") so TTS doesn't read it as a large number
            pin_spoken = ' '.join(pin) if pin else ''
            where_en = "home sample collection" + (f" at {addr}" if addr else "") + (f", PIN {pin_spoken}" if pin else "")
            where_hi = "घर पर सैंपल कलेक्शन" + (f", पता {addr}" if addr else "") + (f", पिन {pin_spoken}" if pin else "")
        else:
            where_en = "a visit to our center"
            where_hi = "सेंटर पर विज़िट"
        prompts = {
            'en': (f"Let me confirm your booking. {service}{price} for {s.patient_name or 'the patient'}, "
                   f"on {date_display} at {s.preferred_time}, with {where_en}. "
                   f"Shall I confirm this booking? Please say yes or no."),
            'hi': (f"मैं आपकी बुकिंग की पुष्टि करती हूँ। {s.patient_name or 'मरीज़'} के लिए {service}, "
                   f"{date_display} को {s.preferred_time} बजे, {where_hi}। "
                   f"क्या मैं यह बुकिंग कन्फर्म कर दूँ? कृपया हाँ या ना कहें।"),
        }
        return prompts.get(language, prompts['en'])
    
    @staticmethod
    def generate_field_acknowledgment(
        manager: BookingStateManager,
        field_name: str,
        field_data: Dict[str, Any],
    ) -> Optional[str]:
        """
        Generate contextual acknowledgment after field extraction
        Confirms what was extracted so customer knows their input was understood
        
        Args:
            manager: BookingStateManager instance
            field_name: Name of field that was extracted (e.g., 'selected_service', 'patient_name')
            field_data: Extracted data (depends on field type)
        
        Returns:
            Acknowledgment message text, or None if no specific acknowledgment needed
        """
        
        try:
            language = manager.state.language or 'en'
            logger.info(f"[BookingOrch] 📢 Generating acknowledgment for field: {field_name}")
            
            if field_name == 'selected_service':
                # Confirm service selection with name and price
                # 🔥 FIX: field_data is the wrapper {'field', 'value': service_dict}; the old code
                # read field_data['name'/'price'] → "your selected service package (₹0)".
                service = field_data.get('value', field_data) if isinstance(field_data, dict) else {}
                if not isinstance(service, dict):
                    service = {}
                service_name = service.get('name') or manager.state.selected_service_name or 'the selected test'
                service_price = service.get('price') or manager.state.selected_service_price
                service_type = service.get('type') or manager.state.selected_service_type or 'test'
                
                price_en = f" It costs {int(float(service_price))} rupees." if service_price else ""
                price_hi = f" इसकी कीमत {int(float(service_price))} रुपये है।" if service_price else ""
                price_bn = f" এর মূল্য {int(float(service_price))} টাকা।" if service_price else ""
                kind_en = {'package': ' package', 'service': ''}.get(service_type, ' test')
                
                # Ask the question for the field that is actually next
                next_field = manager.get_next_field_to_collect()
                next_q = BookingStateManager.FIELD_PROMPTS.get(next_field, {}) if next_field else {}
                q_en = next_q.get('en', '')
                q_hi = next_q.get('hi', q_en)
                q_bn = next_q.get('bn', q_en)
                
                acknowledgments = {
                    'en': f"Great! You selected the {service_name}{kind_en}.{price_en} {q_en}".strip(),
                    'hi': f"बढ़िया! आपने {service_name} चुना है।{price_hi} {q_hi}".strip(),
                    'bn': f"দুর্দান্ত! আপনি {service_name} নির্বাচন করেছেন।{price_bn} {q_bn}".strip(),
                }
                return acknowledgments.get(language, acknowledgments['en'])
            
            elif field_name == 'patient_name':
                # Confirm name
                name = field_data.get('value') if isinstance(field_data, dict) else field_data
                
                acknowledgments = {
                    'en': f"Thank you, {name}. How old are you?",
                    'hi': f"धन्यवाद, {name}। आप कितने साल के हैं?",
                    'bn': f"ধন্যবাদ, {name}। আপনার বয়স কত?",
                }
                return acknowledgments.get(language, acknowledgments['en'])
            
            elif field_name == 'patient_age':
                # Confirm age
                age = field_data.get('value') if isinstance(field_data, dict) else field_data
                
                acknowledgments = {
                    'en': f"Got it, you're {age} years old. What's your gender?",
                    'hi': f"ठीक है, आप {age} साल के हैं। आपका लिंग क्या है?",
                    'bn': f"বুঝেছি, আপনি {age} বছর বয়সী। আপনার লিঙ্গ কী?",
                }
                return acknowledgments.get(language, acknowledgments['en'])
            
            elif field_name == 'patient_gender':
                # Confirm gender
                gender_map = {'M': 'Male', 'F': 'Female', 'O': 'Other',
                             'hi_M': 'पुरुष', 'hi_F': 'महिला', 'hi_O': 'अन्य',
                             'bn_M': 'পুরুষ', 'bn_F': 'মহিলা', 'bn_O': 'অন্য'}
                gender_display = gender_map.get(f"{language}_{field_data}" if isinstance(field_data, str) else field_data)
                gender_display = gender_display or field_data
                
                acknowledgments = {
                    'en': f"Perfect! Now, when would you like to book the test?",
                    'hi': f"बहुत अच्छा! अब, आप परीक्षण कब बुक करना चाहते हैं?",
                    'bn': f"নিখুঁত! এখন, আপনি পরীক্ষা কখন বুক করতে চান?",
                }
                return acknowledgments.get(language, acknowledgments['en'])
            
            elif field_name == 'preferred_date':
                # Confirm date
                date_str = field_data.get('value') if isinstance(field_data, dict) else field_data
                times = ", ".join(s.get('time', '') for s in (manager.state.available_slots or []) if s.get('time'))
                if times:
                    return {
                        'en': f"Great! Date set to {date_str}. Available times are {times}. Which time would you prefer?",
                        'hi': f"बढ़िया! तारीख {date_str} तय की गई है। उपलब्ध समय हैं {times}। आप कौन सा समय चाहेंगे?",
                        'bn': f"দুর্দান্ত! তারিখ {date_str} ঠিক করা হয়েছে। উপলব্ধ সময় {times}। আপনি কোন সময় চান?",
                    }.get(language, f"Great! Date set to {date_str}. Available times are {times}. Which time would you prefer?")
                
                acknowledgments = {
                    'en': f"Great! Date set to {date_str}. What time would you prefer?",
                    'hi': f"बढ़िया! तारीख {date_str} पर सेट कर दी गई है। आप कौन सा समय पसंद करते हैं?",
                    'bn': f"দুর্দান্ত! তারিখ {date_str} তে সেট করা হয়েছে। আপনি কোন সময় পছন্দ করেন?",
                }
                return acknowledgments.get(language, acknowledgments['en'])
            
            elif field_name == 'preferred_time':
                # Confirm time
                time_str = field_data.get('value') if isinstance(field_data, dict) else field_data
                
                acknowledgments = {
                    'en': f"Perfect! Time set to {time_str}. Do you prefer home collection or center visit?",
                    'hi': f"शानदार! समय {time_str} पर सेट कर दिया गया है। क्या आप घर पर संग्रह या केंद्र पर जाना पसंद करते हैं?",
                    'bn': f"নিখুঁত! সময় {time_str} তে সেট করা হয়েছে। আপনি বাড়িতে সংগ্রহ বা কেন্দ্র পরিদর্শন পছন্দ করেন?",
                }
                return acknowledgments.get(language, acknowledgments['en'])
            
            elif field_name == 'collection_mode':
                # Confirm collection mode
                mode = field_data.get('value') if isinstance(field_data, dict) else field_data
                mode_display = 'home collection' if mode == 'home' else 'center'
                
                acknowledgments = {
                    'en': f"Good! {mode_display} confirmed. Can you provide your address?",
                    'hi': f"ठीक है! {mode_display} की पुष्टि की गई। क्या आप अपना पता दे सकते हैं?",
                    'bn': f"ভাল! {mode_display} নিশ্চিত করা হয়েছে। আপনি আপনার ঠিকানা দিতে পারেন?",
                }
                
                if mode == 'center':
                    acknowledgments = {
                        'en': f"Great! Center visit confirmed. Let me summarize your booking.",
                        'hi': f"बहुत अच्छा! केंद्र पर जाने की पुष्टि की गई। मैं आपकी बुकिंग का सारांश दूंगा।",
                        'bn': f"দুর্দান্ত! কেন্দ্র পরিদর্শন নিশ্চিত করা হয়েছে। আমি আপনার বুকিং সংক্ষিপ্ত করছি।",
                    }
                
                return acknowledgments.get(language, acknowledgments['en'])
            
            # No specific acknowledgment for other fields
            return None
        
        except Exception as e:
            logger.error(f"[BookingOrch] Error generating acknowledgment: {e}")
            return None
    
    @staticmethod
    def save_session_state(manager: BookingStateManager, redis_client) -> bool:
        """
        Save booking state to Redis for persistence across turns
        
        Args:
            manager: BookingStateManager instance
            redis_client: Redis client
        
        Returns:
            True if saved successfully
        """
        
        try:
            key = f"booking:{manager.state.call_id}"
            state_dict = manager.to_dict()
            
            redis_client.setex(
                key,
                86400,  # 24 hour expiry
                json.dumps(state_dict)
            )
            
            logger.info(f"[BookingOrch] 💾 Session saved to Redis: {key}")
            return True
        
        except Exception as e:
            logger.error(f"[BookingOrch] Error saving session: {e}")
            return False
    
    @staticmethod
    def load_session_state(call_id: str, redis_client) -> Optional[BookingStateManager]:
        """
        Load booking state from Redis
        
        Args:
            call_id: Call ID
            redis_client: Redis client
        
        Returns:
            BookingStateManager instance or None
        """
        
        try:
            key = f"booking:{call_id}"
            state_json = redis_client.get(key)
            
            if not state_json:
                logger.info(f"[BookingOrch] ℹ️ No session found for: {call_id}")
                return None
            
            state_dict = json.loads(state_json)
            manager = BookingStateManager.from_dict(state_dict)
            
            logger.info(f"[BookingOrch] 📂 Session loaded from Redis: {key}")
            return manager
        
        except Exception as e:
            logger.error(f"[BookingOrch] Error loading session: {e}")
            return None
    
    @staticmethod
    def _export_to_google_sheets_async(booking_details: Dict[str, Any], manager: BookingStateManager):
        """
        Export booking to Google Sheets asynchronously (non-blocking).
        
        🔥 ASYNC OPERATION: Doesn't block the booking confirmation response.
        Uses threading to send data in background.
        
        Args:
            booking_details: Booking details from persistence result
            manager: BookingStateManager with all collected data
        """
        import asyncio
        import threading
        from .. import config
        from .google_sheets_booking_exporter import GoogleSheetsBookingExporter
        
        def export_in_background():
            """Background export function"""
            try:
                # Get webhook URL from config
                webhook_url = getattr(config, 'GOOGLE_SHEETS_WEBHOOK_URL', None)
                
                import os as _os
                has_direct_creds = bool(_os.getenv('GOOGLE_APPLICATION_CREDENTIALS') and _os.getenv('GOOGLE_SHEET_ID'))
                if not webhook_url and not has_direct_creds:
                    logger.warning(f"[BookingOrch] ⚠️  No Google Sheets webhook or service-account credentials configured - skipping export")
                    return
                
                logger.info(f"[BookingOrch] 🔄 Starting background Google Sheets export...")
                
                # Prepare export data
                export_data = GoogleSheetsBookingExporter.prepare_booking_export_data(
                    booking_details=booking_details,
                    manager=manager,
                    call_data={
                        'call_duration': 0,  # Can be calculated if available
                        'call_language': manager.state.language,
                    }
                )
                
                # Create exporter and export
                exporter = GoogleSheetsBookingExporter(webhook_url=webhook_url)
                
                # Run async operation in new event loop (since we're in a thread)
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                
                try:
                    success = loop.run_until_complete(exporter.export_booking(export_data))
                    
                    if success:
                        logger.info(f"[BookingOrch] ✅ Google Sheets export completed successfully")
                        logger.info(f"[BookingOrch]    Booking Ref: {booking_details.get('booking_ref')}")
                    else:
                        logger.warning(f"[BookingOrch] ⚠️  Google Sheets export failed")
                        logger.warning(f"[BookingOrch]    Booking Ref: {booking_details.get('booking_ref')}")
                        logger.warning(f"[BookingOrch]    Will retry on next background job")
                
                finally:
                    loop.run_until_complete(exporter.close())
                    loop.close()
            
            except Exception as e:
                logger.error(f"[BookingOrch] ❌ Background export error: {str(e)}")
                logger.error(f"[BookingOrch]    Booking Ref: {booking_details.get('booking_ref')}")
                import traceback
                logger.error(f"[BookingOrch]    Traceback: {traceback.format_exc()}")
        
        # Launch in background thread (don't wait for it)
        thread = threading.Thread(target=export_in_background, daemon=True)
        thread.start()
        
        logger.info(f"[BookingOrch] 🚀 Background Google Sheets export thread started")
        logger.info(f"[BookingOrch]    Booking Ref: {booking_details.get('booking_ref')}")
    
    @staticmethod
    def _export_partial_to_google_sheets_async(call_id: str, manager: BookingStateManager):
        """
        Export PARTIAL booking data to Google Sheets when call ends.
        
        🔥 ASYNC OPERATION: Called on call hangup, doesn't block termination.
        Saves whatever data was collected, even if booking incomplete.
        Uses threading to send data in background (direct gspread, NO webhook).
        
        Args:
            call_id: Call ID
            manager: BookingStateManager with partially collected data
        """
        import asyncio
        import threading
        from .google_sheets_booking_exporter import GoogleSheetsBookingExporter
        
        # Guard: never write a Sheet / bookings row for a call where the caller gave
        # no booking details (general enquiry), whoever calls this method
        if not manager.has_booking_data():
            logger.info(f"[BookingOrch] ℹ️ No booking details collected for call {call_id} - "
                        f"skipping partial Google Sheets + MySQL save (general enquiry)")
            return
        
        def export_partial_in_background():
            """Background export function for partial data - direct gspread (no webhook)"""
            try:
                logger.info(f"[BookingOrch] 🔄 Starting background partial Google Sheets export (call end)...")
                logger.info(f"[BookingOrch]    Call ID: {call_id}")
                logger.info(f"[BookingOrch]    Mode: DIRECT GSPREAD (credentials-only, no webhook)")
                
                # Prepare PARTIAL export data (use whatever is available)
                export_data = GoogleSheetsBookingExporter.prepare_partial_export_data(
                    call_id=call_id,
                    manager=manager,
                )
                
                # Create exporter (no webhook_url - uses direct gspread)
                exporter = GoogleSheetsBookingExporter(webhook_url=None)
                
                # Run async operation in new event loop (since we're in a thread)
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                
                try:
                    # Export with allow_partial=True to accept missing fields
                    success = loop.run_until_complete(
                        exporter.export_booking(export_data, allow_partial=True)
                    )
                    
                    # 🔥 NEW: ALWAYS save to MySQL (not just fallback)
                    # Save partial booking to database with status='partial'
                    logger.info(f"[BookingOrch] 💾 Saving partial booking to MySQL database...")
                    try:
                        from .booking_persistence_service import BookingPersistenceService
                        mysql_success = BookingPersistenceService.persist_partial_booking(
                            call_id=call_id,
                            manager=manager
                        )
                        if mysql_success:
                            logger.info(f"[BookingOrch] ✅ Partial booking saved to MySQL (status='partial')")
                        else:
                            logger.warning(f"[BookingOrch] ⚠️  Failed to save partial booking to MySQL")
                    except Exception as db_e:
                        logger.error(f"[BookingOrch] ❌ Error saving partial booking to MySQL: {str(db_e)}")
                    
                    # Google Sheets export status
                    if success:
                        logger.info(f"[BookingOrch] ✅ Partial Google Sheets export completed (call end)")
                        logger.info(f"[BookingOrch]    Call ID: {call_id}")
                        logger.info(f"[BookingOrch]    Booking Ref: {export_data.get('booking_ref')}")
                        logger.info(f"[BookingOrch]    Patient: {export_data.get('patient_name', 'N/A')}")
                        logger.info(f"[BookingOrch]    Service: {export_data.get('service_name', 'N/A')}")
                    else:
                        logger.warning(f"[BookingOrch] ⚠️  Partial Google Sheets export failed (call end)")
                        logger.warning(f"[BookingOrch]    Call ID: {call_id}")
                        logger.warning(f"[BookingOrch]    Booking Ref: {export_data.get('booking_ref')}")
                
                finally:
                    loop.run_until_complete(exporter.close())
                    loop.close()
            
            except Exception as e:
                logger.error(f"[BookingOrch] ❌ Background partial export error: {str(e)}")
                logger.error(f"[BookingOrch]    Call ID: {call_id}")
                import traceback
                logger.error(f"[BookingOrch]    Traceback: {traceback.format_exc()}")
        
        # Launch in background thread (don't wait for it - non-blocking call end)
        thread = threading.Thread(target=export_partial_in_background, daemon=True)
        thread.start()
        
        logger.info(f"[BookingOrch] 🚀 Background partial Google Sheets export thread started (call end)")
        logger.info(f"[BookingOrch]    Call ID: {call_id}")


def get_booking_workflow_orchestrator() -> BookingWorkflowOrchestrator:
    """Get singleton instance"""
    return BookingWorkflowOrchestrator()
