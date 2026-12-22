"""
Receptionist Flow - Smooth conversational call handling for Apollo Healthcare AI Agent

FEATURES:
✅ Zero-delay voice conversation (listening → TTS → listening cycle)
✅ Booking workflow integration with one-by-one field collection
✅ Multilingual support (English, Hindi, Bengali)
✅ Natural language processing for customer input
✅ Comprehensive logging and conversation history
✅ Audio gating during TTS playback
"""

import asyncio
import logging
import random
import re
import time
from datetime import datetime
from typing import Dict, Any, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ============================================================
# CONFIG: RECEPTIONIST FLOW
# ============================================================
RECEPTIONIST_FLOW = {
    'en': {
        'opening_prompts': [
            "Thank you for contacting Apollo Clinic. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?",
            "Are you looking to book a doctor appointment or diagnostic tests?",
        ],
        'greeting': "Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant."
    },
    'hi': {
        'opening_prompts': [
            "अपोलो क्लिनिक में आपका स्वागत है। आज आपको कैसे मदद कर सकते हैं?",
            "आप डॉक्टर से अपॉइंटमेंट बुक करना चाहते हैं या किसी जाँच के लिए?",
        ],
        'greeting': "अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है।"
    },
    'bn': {
        'opening_prompts': [
            "অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আজ আপনাকে কীভাবে সাহায্য করতে পারি?",
            "আপনি ডাক্তারের অ্যাপয়েন্টমেন্ট বুক করতে চান বা কোন টেস্ট করাতে চান?",
        ],
        'greeting': "অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি।"
    }
}

RECEPTIONIST_VOICE = {
    'en': {'voice': 'shubh'},
    'hi': {'voice': 'shubh'},
    'bn': {'voice': 'shubh'}
}

CONVERSATION_TIMINGS = {
    'greeting_to_opening': 1.0,
    'between_prompts': 0.5,
    'thinking_pause': 0.2,
    'listening_window_ms': 20000,
}


# ============================================================
# CONVERSATION CONTEXT
# ============================================================
@dataclass
class ConversationContext:
    """Manages conversation state within a call"""
    call_id: str
    language: str
    turn_count: int = 0
    conversation_history: list = field(default_factory=list)
    full_conversation_text: str = ""
    customer_name: str = None
    customer_phone: str = None  # 🔥 PHASE 7 FIX: Add customer_phone field (from call_handler.on_call_end line 699)
    selected_package: str = None
    appointment_date: str = None
    preferred_location: str = None
    
    # 🔥 FIX #8: Add conversation state tracking to prevent repeated questions
    previous_question: str = None  # Last question asked to caller
    previous_response: str = None  # Last response from caller
    clarification_count: int = 0   # Number of times same question asked without valid response
    last_question_hash: str = None  # Hash of last question to detect repetition
    skip_next_repetition: bool = False  # Flag to skip next identical question
    
    # 🔥 NEW: Store last asked question for repeat prompts (booking flow)
    last_asked_question: str = None  # Last question asked during booking flow
    pending_repeat_prompt: bool = False  # Flag to indicate we should show repeat prompt next
    
    # 🔥 FIX #9: Add suggestion phase tracking to avoid false repetition detection
    suggestion_phase_active: bool = False  # Flag when in service suggestion phase
    # After a booking is confirmed: None | 'confirmed' (confirmation played) |
    # 'asked_more' ("anything else?" asked). Drives thank-you / follow-up handling.
    post_booking_stage: Optional[str] = None
    suggestion_attempts: int = 0  # Count of suggestion attempts for current field
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert context to dictionary for logging"""
        return {
            'call_id': self.call_id,
            'language': self.language,
            'turn_count': self.turn_count,
            'customer_name': self.customer_name,
            'customer_phone': self.customer_phone,  # 🔥 PHASE 7 FIX: Include in dict
            'conversation_history': self.conversation_history,
            'full_text': self.full_conversation_text,
            'previous_question': self.previous_question,  # 🔥 FIX #8: Include state tracking
            'clarification_count': self.clarification_count,
            'suggestion_phase_active': self.suggestion_phase_active,  # 🔥 FIX #9: Track suggestion phase
            'suggestion_attempts': self.suggestion_attempts,
        }


# ============================================================
# BOOKING STATE (simple data class)
# ============================================================
@dataclass
class BookingState:
    """Tracks booking details collected from caller"""
    call_id: str
    language: str
    patient_name: str = None
    phone_number: str = None
    tests: list = field(default_factory=list)
    appointment_date: str = None
    appointment_slot: str = None
    collection_type: str = None
    collection_address: str = None


# ============================================================
# CONVERSATION STATE TRACKING HELPER
# ============================================================
def _get_question_hash(question_text: str) -> str:
    """Generate hash of question text to detect repetition"""
    import hashlib
    # Normalize question: remove whitespace, convert to lowercase
    normalized = " ".join(question_text.lower().split())
    return hashlib.md5(normalized.encode()).hexdigest()[:8]


# ============================================================
# RECEPTIONIST FLOW CLASS
# ============================================================
class ReceptionistFlow:
    """Manages smooth receptionist conversation flow with zero delays"""
    
    def __init__(self, call_id: str, language: str = "en", tenant_id: int = 1, session_data: Optional[Dict] = None):
        """Initialize receptionist for a call
        
        🔥 NEW: Accepts session_data with patient lookup results
        
        Args:
            call_id: Unique call identifier
            language: Conversation language ('en', 'hi', 'bn')
            tenant_id: Tenant ID for multi-tenancy
            session_data: Session data from call_handler with patient lookup results
        """
        self.call_id = call_id
        self.language = language
        self.tenant_id = tenant_id
        self.session_data = session_data or {}
        self.context = ConversationContext(call_id=call_id, language=language)
        
        # 🔥 NEW: Patient state from lookup
        self.patient_verified = self.session_data.get('patient_verified', False)
        self.pending_patient_registration = self.session_data.get('pending_patient_registration', False)
        self.patient_id = self.session_data.get('patient_id')
        self.patient_name = self.session_data.get('patient_name')
        self.patient_age = self.session_data.get('patient_age')
        self.patient_gender = self.session_data.get('patient_gender')
        self.patient_phone = self.session_data.get('patient_phone')
        
        # TTS Service - Get from tts_service module, not MediaService
        from ..tts.tts_service import get_tts_service
        self.tts_service = get_tts_service()
        
        # Flow configuration
        self.flow_config = RECEPTIONIST_FLOW.get(language, RECEPTIONIST_FLOW['en'])
        self.voice_config = RECEPTIONIST_VOICE.get(language, RECEPTIONIST_VOICE['en'])
        self.timings = CONVERSATION_TIMINGS
        
        # 🔥 NEW: Booking workflow manager
        self.booking_manager = None
        
        logger.info(f"[ReceptionistFlow] Initialized for call {call_id} in {language}")
        logger.info(f"[ReceptionistFlow]    ├─ Patient verified: {self.patient_verified}")
        logger.info(f"[ReceptionistFlow]    ├─ Pending registration: {self.pending_patient_registration}")
        if self.patient_verified:
            logger.info(f"[ReceptionistFlow]    ├─ Patient: {self.patient_name} (ID: {self.patient_id})")
            logger.info(f"[ReceptionistFlow]    └─ SKIP patient intake → proceed to booking")
        else:
            logger.info(f"[ReceptionistFlow]    └─ NEW patient → enforce one-by-one intake")    
    async def start_call(self) -> str:
        """Start call with greeting and opening prompt
        
        🔥 CONDITIONAL LOGIC based on patient verification:
        - If patient_verified=True: Skip patient intake, proceed to booking
        - If pending_patient_registration=True: Enforce one-by-one intake (name → age → gender)
        """
        try:
            logger.info(f"[ReceptionistFlow] 📞 Starting call {self.call_id}")
            
            # 🔥 SKIP DUPLICATE GREETING - Already sent by DTMF handler
            # This prevents the duplicate greeting message that was playing twice
            logger.info(f"[ReceptionistFlow]    ├─ Greeting already sent (by DTMF handler)")
            logger.info(f"[ReceptionistFlow]    └─ Proceeding directly to opening prompt for speed")
            
            # 🔥 CHECK PATIENT STATUS and conditionally trigger intake
            if self.patient_verified:
                # ✅ EXISTING PATIENT: Skip patient intake
                logger.info(f"[ReceptionistFlow] ✅ EXISTING PATIENT - Skipping patient intake")
                logger.info(f"[ReceptionistFlow]    ├─ Patient: {self.patient_name}")
                logger.info(f"[ReceptionistFlow]    └─ Proceeding directly to booking intent")
                
                # Play acknowledgment for existing patient (brief version, no patient questions)
                # 🔥 FIX: Use language-specific prompt for existing patients
                if self.language == 'hi':
                    opening_prompt = "आपकी प्रोफाइल फाइल में है। आज मैं आपकी कैसे मदद कर सकता हूं - क्या आप अपॉइंटमेंट बुक करना चाहते हैं?"
                elif self.language == 'bn':
                    opening_prompt = "আপনার প্রোফাইল আমাদের কাছে আছে। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি - আপনি কি অ্যাপয়েন্টমেন্ট বুক করতে চান?"
                else:
                    opening_prompt = "I see your profile is on file. How may I help you today - would you like to book an appointment?"
                
            elif self.pending_patient_registration:
                # 🆕 NEW PATIENT: Enforce one-by-one patient intake
                logger.info(f"[ReceptionistFlow] 🆕 NEW PATIENT - Enforcing one-by-one intake")
                logger.info(f"[ReceptionistFlow]    ├─ Step 1: Collect patient name")
                logger.info(f"[ReceptionistFlow]    ├─ Step 2: Collect patient age")
                logger.info(f"[ReceptionistFlow]    └─ Step 3: Collect patient gender")
                
                # 🔥 SET INITIAL REGISTRATION STEP
                self.patient_registration_step = 'collect_name'
                
                # Play introduction for new patient registration
                if self.language == 'hi':
                    opening_prompt = "आपकी प्रोफाइल बनाने के लिए कुछ विवरण चाहिए। कृपया अपना नाम बताएं।"
                elif self.language == 'bn':
                    opening_prompt = "আপনার প্রোফাইল তৈরি করতে কিছু বিবরণ প্রয়োজন। দয়া করে আপনার নাম বলুন।"
                else:
                    opening_prompt = "I'll need some details to create your profile. What is your name, please?"
                
            else:
                # FALLBACK: Generic opening (shouldn't reach here if lookup worked)
                logger.warning(f"[ReceptionistFlow] ⚠️  Patient status unclear - using generic opening")
                opening_prompt = self._get_opening_prompt()
            
            logger.info(f"[ReceptionistFlow] 🎤 Opening prompt: {opening_prompt}")
            
            # 🔥 ONLY ADD OPENING PROMPT to history (not greeting, to avoid duplication in logs)
            self.context.conversation_history.append({
                "turn": 0,
                "speaker": "assistant",
                "text": opening_prompt  # Only opening, NOT greeting
            })
            self.context.full_conversation_text += f"Assistant: {opening_prompt}\n"
            
            # 🔥 IMMEDIATE SEND: Send opening prompt right away (no greeting delay)
            await self._synthesize_and_send(opening_prompt, "opening_prompt")
            
            return opening_prompt
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in opening sequence: {e}", exc_info=True)
    
    async def process_customer_response(self, response_text: str, 
                                      early_classification=None, 
                                      vector_db_context=None) -> Optional[str]:
        """Process customer input and generate contextual response (non-blocking)
        
        🔥 ENHANCED: Handles mandatory one-by-one patient intake for new patients
        
        Flow:
        1. If pending_patient_registration=True: collect name → age → gender (one field per turn)
        2. After all 3 fields collected: save to database, then proceed to booking
        3. If patient_verified=True: skip to booking flow directly
        
        Args:
            response_text: Customer's transcribed speech
            early_classification: EarlyClassificationResult from pattern matching
            vector_db_context: Pre-loaded Vector DB search results for context
        
        Returns:
            Response text to play back
        """
        import time
        
        # Stage timing for latency analysis
        stage_timers = {
            'turn_start_ms': int(time.time() * 1000),
        }
        
        try:
            self.context.turn_count += 1
            # ⏱️ turn start (caller text received) → used for "first RTP frame" stage timing
            self._turn_start_ms = stage_timers['turn_start_ms']
            self._last_llm_timings = None
            logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")
            logger.info(f"[ReceptionistFlow] Session: {self.call_id}")
            logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")
            
            # 🔥 PRIORITY 1: Handle mandatory patient registration for new patients
            if self.pending_patient_registration:
                logger.info(f"[ReceptionistFlow] 🆕 MANDATORY PATIENT INTAKE: Step = {getattr(self, 'patient_registration_step', 'unknown')}")
                
                sends_before = getattr(self, '_tts_send_count', 0)
                prompt = await self._handle_patient_registration_step(response_text)
                # Retry / error branches only RETURN their prompt - speak it so the caller
                # isn't left in silence (the orchestrator never plays returned text)
                if prompt and getattr(self, '_tts_send_count', 0) == sends_before:
                    await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            # 🔥 PRIORITY 2: Existing patient or registration complete - proceed to booking/general flow
            # (Rest of the original logic follows...)
            
            if early_classification:
                logger.info(f"[ReceptionistFlow] 🎯 Pre-classified: {early_classification.intent.value} (conf: {early_classification.confidence:.2f})")
            if vector_db_context:
                logger.info(f"[ReceptionistFlow] 📚 Vector DB context ready: {len(vector_db_context)} results")
            
            # 🔥 TRACK CONVERSATION - Customer input
            self.context.conversation_history.append({
                "turn": self.context.turn_count,
                "speaker": "customer",
                "text": response_text
            })
            self.context.full_conversation_text += f"Customer: {response_text}\n"
            
            # 🔥 POST-BOOKING FOLLOW-UP: after the confirmation message, "ok/yes/thank you"
            # gets a thank-you + "anything else?"; "no/that's all" gets a goodbye.
            # Any real new question falls through to normal processing.
            if self.context.post_booking_stage and not self.booking_manager:
                followup_reply = self._post_booking_followup_reply(response_text)
                if followup_reply:
                    self.last_asked_question = followup_reply
                    self.context.conversation_history.append({
                        "turn": self.context.turn_count, "speaker": "assistant", "text": followup_reply})
                    self.context.full_conversation_text += f"Assistant: {followup_reply}\n"
                    await self._synthesize_and_send(followup_reply, "post_booking_followup")
                    return followup_reply
            
            # 🔥 NEW: HEALTHCARE INTENT MATCHING - Check if query matches healthcare data
            # This ensures follow-up queries get correct data-driven responses
            # With graceful fallback if module not deployed yet
            logger.info(f"[ReceptionistFlow] 🏥 Healthcare intent matching...")
            try:
                from ..services.healthcare_intent_matcher import HealthcareIntentMatcher, get_healthcare_data_response
                
                # 🔥 ENHANCED: Pass booking state to prevent weak intent matches during slot filling
                active_booking_state = None
                min_confidence_threshold = 0.45  # Default threshold
                
                # If in active booking, increase confidence requirement to prevent spurious intent matches
                if self.booking_manager and self.booking_manager.state:
                    booking_state = self.booking_manager.state
                    if hasattr(booking_state, 'current_phase'):
                        active_booking_state = str(booking_state.current_phase.value) if booking_state.current_phase else None
                        # During date_selection, require higher confidence (min 0.50) to override
                        if active_booking_state and 'date' in active_booking_state.lower():
                            min_confidence_threshold = 0.50
                            logger.info(f"[ReceptionistFlow] 🔒 Date selection active - enforcing higher confidence threshold: {min_confidence_threshold}")
                
                intent_match = HealthcareIntentMatcher.match_intent(
                    query=response_text,
                    language=self.language,
                    active_state=active_booking_state,
                    min_confidence_threshold=min_confidence_threshold
                )
                
                logger.info(f"[ReceptionistFlow]    Intent: {intent_match.intent_tag.value}, Confidence: {intent_match.confidence:.2f}")
                
                # If healthcare data matched with high confidence, use it
                # 🔥 FIX: while a booking is in progress, answers ("Liver function test", "10 AM",
                # "center") must go to the booking flow, not be answered as FAQ data.
                # Real questions during booking are handled by the booking flow's side-question path.
                if self.booking_manager is not None:
                    logger.info(f"[ReceptionistFlow] 📋 Booking active - FAQ data response skipped, routing to booking flow")
                elif intent_match.should_query_database and intent_match.confidence >= 0.6:
                    logger.info(f"[ReceptionistFlow] 📚 Retrieving healthcare data for: {intent_match.intent_tag.value}")
                    
                    healthcare_response = await get_healthcare_data_response(
                        intent_match=intent_match,
                        language=self.language,
                        tenant_id=getattr(self, 'tenant_id', 1) or 1
                    )
                    
                    if healthcare_response:
                        logger.info(f"[ReceptionistFlow] ✅ Found healthcare data, using it instead of LLM")
                        logger.info(f"[ReceptionistFlow]    Response: {healthcare_response[:100]}...")
                        
                        # Add to conversation history
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": healthcare_response
                        })
                        self.context.full_conversation_text += f"Assistant: {healthcare_response}\n"
                        
                        # Synthesize and send
                        await self._synthesize_and_send(healthcare_response, "healthcare_data")
                        return healthcare_response
                    else:
                        logger.info(f"[ReceptionistFlow] ⚠️  No healthcare data found, falling back to LLM")
                
                logger.info(f"[ReceptionistFlow] 🔄 Proceeding with LLM for general queries")
            
            except (ImportError, ModuleNotFoundError):
                logger.warning(f"[ReceptionistFlow] ⚠️  Healthcare intent matcher not deployed yet, using LLM only")
                logger.info(f"[ReceptionistFlow] 🔄 Proceeding with LLM for query")
            
            # 🔥 CHECK IF BOOKING INTENT - HIGHEST PRIORITY!
            # Must be checked BEFORE LLM processing to prevent general conversation
            logger.info(f"[ReceptionistFlow] 🔍 Checking for booking intent in: '{response_text[:60]}...'")
            is_booking_intent = await self._detect_booking_intent(response_text, conversation_history=self.context.conversation_history)
            logger.info(f"[ReceptionistFlow]    ├─ Booking intent detected: {is_booking_intent}")
            
            if is_booking_intent and not self.booking_manager:
                logger.info(f"[ReceptionistFlow] 🎯 BOOKING INTENT DETECTED - Initializing booking workflow")
                from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
                from ..services.booking_state_manager import BookingPhase
                
                # Initialize booking manager
                try:
                    # 🔥 PHASE X FIX: Properly initialize booking manager with correct parameters
                    from ..handlers.call_handler import get_cached_ari_caller_number
                    from ..services.booking_state_manager import BookingState
                    
                    # Get actual caller number from ARI
                    actual_caller_number = get_cached_ari_caller_number(self.call_id)
                    if not actual_caller_number:
                        # Fallback to session or default
                        actual_caller_number = getattr(self, 'caller_number', None) or "unknown"
                    
                    actual_tenant_id = getattr(self, 'tenant_id', None) or 1
                    
                    logger.info(f"[ReceptionistFlow] 🎯 INITIALIZING BOOKING WORKFLOW")
                    logger.info(f"[ReceptionistFlow]    ├─ Call ID: {self.call_id}")
                    logger.info(f"[ReceptionistFlow]    ├─ Caller number: {actual_caller_number}")
                    logger.info(f"[ReceptionistFlow]    ├─ Tenant ID: {actual_tenant_id}")
                    logger.info(f"[ReceptionistFlow]    ├─ Language: {self.language}")
                    logger.info(f"[ReceptionistFlow]    └─ Initial input: '{response_text[:60]}...'")
                    
                    self.booking_manager = BookingWorkflowOrchestrator.initialize_booking_session(
                        call_id=self.call_id,
                        caller_number=actual_caller_number,
                        language=self.language,
                        tenant_id=actual_tenant_id,
                    )
                    
                    logger.info(f"[ReceptionistFlow] ✅ Booking workflow initialized")
                    logger.info(f"[ReceptionistFlow]    ├─ Booking manager created")
                    logger.info(f"[ReceptionistFlow]    ├─ Initial phase: {self.booking_manager.state.phase.value}")
                    logger.info(f"[ReceptionistFlow]    ├─ Ready to collect: {self.booking_manager.get_next_field_to_collect()}")
                    logger.info(f"[ReceptionistFlow]    └─ 🔥 Starting fresh booking flow - will ask for service next")
                    
                    # 🔥 FIX: DO NOT try to extract service from generic booking intent phrases like "Book my slot"
                    # These are intent indicators, not service specifications
                    # Instead, skip to asking for service immediately
                    logger.info(f"[ReceptionistFlow] 🔥 BOOKING DETECTED - Will ask for service next (not extracting from generic phrase)")
                    
                    # Mark that we're in booking workflow but DON'T try to extract service yet
                    # This will be handled in next turn when user responds to "which service?"
                    
                except Exception as booking_init_error:
                    logger.error(f"[ReceptionistFlow] ❌ Could not initialize booking: {booking_init_error}", exc_info=True)
                    self.booking_manager = None
            
            # 🔥 PROCESS BOOKING WORKFLOW IF ACTIVE
            if self.booking_manager:
                logger.info(f"[ReceptionistFlow] 📋 PROCESSING BOOKING WORKFLOW")
                logger.info(f"[ReceptionistFlow]    ├─ Current phase: {self.booking_manager.state.phase.value}")
                logger.info(f"[ReceptionistFlow]    ├─ Caller response: '{response_text[:60]}...'")
                logger.info(f"[ReceptionistFlow]    └─ Processing...")
                
                from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
                from ..services.booking_state_manager import BookingPhase, BookingStateManager
                
                try:
                    # 🔥 PHASE 17 FIX: Removed selected_service_id early-override gate
                    # - Service selection now works identically on Windows & CentOS
                    # - Keyword-based capture happens in process_caller_response
                    # - No early short-circuit based on None values
                    # - Process ALL caller responses through the booking workflow manager
                    
                    logger.info(f"[ReceptionistFlow] 📥 Calling BookingWorkflowOrchestrator.process_caller_response()")
                    success, field_name, field_data = BookingWorkflowOrchestrator.process_caller_response(
                        manager=self.booking_manager,
                        caller_response=response_text
                    )
                    
                    logger.info(f"[ReceptionistFlow] ✅ Processed field: {field_name}")
                    logger.info(f"[ReceptionistFlow]    ├─ Success: {success}")
                    logger.info(f"[ReceptionistFlow]    ├─ Field value: {field_data}")
                    logger.info(f"[ReceptionistFlow]    ├─ Current phase: {self.booking_manager.state.phase.value}")
                    logger.info(f"[ReceptionistFlow]    └─ Collected details: {len(self.booking_manager.state.collected_details)}")
                    
                    # Log collected details for debugging
                    for field, detail in self.booking_manager.state.collected_details.items():
                        logger.info(f"[ReceptionistFlow]        💾 {field}: {detail.value}")
                    
                    # Check if booking is complete
                    if self.booking_manager.state.phase == BookingPhase.BOOKING_COMPLETE:
                        logger.info(f"[ReceptionistFlow] 🎉 ALL BOOKING DETAILS COLLECTED - MOVING TO CONFIRMATION")
                        logger.info(f"[ReceptionistFlow]    ├─ Patient: {self.booking_manager.state.patient_name}")
                        logger.info(f"[ReceptionistFlow]    ├─ Service: {self.booking_manager.state.selected_service_name}")
                        logger.info(f"[ReceptionistFlow]    ├─ Date: {self.booking_manager.state.preferred_date}")
                        logger.info(f"[ReceptionistFlow]    ├─ Time: {self.booking_manager.state.preferred_time}")
                        logger.info(f"[ReceptionistFlow]    └─ Collection: {self.booking_manager.state.collection_mode}")
                        
                        # Persist booking to database
                        logger.info(f"[ReceptionistFlow] 💾 Persisting booking to database...")
                        db_success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(
                            self.booking_manager
                        )
                        
                        if db_success:
                            logger.info(f"[ReceptionistFlow] ✅ BOOKING SAVED SUCCESSFULLY")
                            logger.info(f"[ReceptionistFlow]    ├─ Booking reference: {booking_ref}")
                            logger.info(f"[ReceptionistFlow]    ├─ Booking ID: {details.get('booking_id')}")
                            logger.info(f"[ReceptionistFlow]    ├─ Patient ID: {details.get('patient_id')}")
                            logger.info(f"[ReceptionistFlow]    ├─ Slot ID: {details.get('slot_id')}")
                            logger.info(f"[ReceptionistFlow]    └─ 📊 Database saved: patient, booking, booking_items, slot, call_log")
                            
                            # 🔥 FIX: Google Sheets row is written ONCE by confirm_and_persist_booking()
                            # (background export, step 6). Exporting again here added a duplicate row
                            # for every confirmed booking.
                            logger.info(f"[ReceptionistFlow] 📊 Google Sheets export queued by confirm_and_persist_booking (single row)")
                            
                            # Generate confirmation message (multilingual)
                            confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(
                                self.booking_manager, details
                            )
                            
                            logger.info(f"[ReceptionistFlow] 📢 CONFIRMATION MESSAGE WITH ALL DETAILS:")
                            for line in confirmation.split('\n'):
                                logger.info(f"[ReceptionistFlow]    {line}")
                            
                            # Log to audit (signature: call_id, tenant_id, booking_ref, booking_id).
                            # 🔥 FIX: extra kwargs (patient_name/service_name) raised TypeError, so the
                            # confirmation was never played and "Sorry, could you say that again?" was.
                            # Audit logging must never break the call flow.
                            try:
                                from ..services.call_audit_logger import CallAuditLogger
                                CallAuditLogger.log_booking_confirmed(
                                    call_id=self.booking_manager.state.call_id,
                                    tenant_id=self.booking_manager.state.tenant_id,
                                    booking_ref=booking_ref,
                                    booking_id=details.get('booking_id'),
                                )
                            except Exception as audit_error:
                                logger.warning(f"[ReceptionistFlow] ⚠️  Audit log failed (non-critical): {audit_error}")
                            
                            # Add to conversation history
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count,
                                "speaker": "assistant",
                                "text": confirmation
                            })
                            self.context.full_conversation_text += f"Assistant: {confirmation}\n"
                            
                            # Clear booking manager
                            self.booking_manager = None
                            
                            # Next caller reply ("ok", "yes", "thank you") → thank-you + "anything else?"
                            self.context.post_booking_stage = 'confirmed'
                            
                            # Play confirmation
                            logger.info(f"[ReceptionistFlow] 🎙️ Playing booking confirmation (multilingual)")
                            await self._synthesize_and_send(confirmation, "booking_confirmation")
                            logger.info(f"[ReceptionistFlow] ✅✅✅ BOOKING FLOW COMPLETE - ALL DETAILS SAVED TO DATABASE AND GOOGLE SHEETS")
                            
                            return confirmation
                        else:
                            logger.error(f"[ReceptionistFlow] ❌ BOOKING DATABASE PERSISTENCE FAILED")
                            logger.error(f"[ReceptionistFlow]    Details: {details}")
                            # 🔥 FIX: keep booking_manager (collected data) so the caller can retry and
                            # hangup still saves a partial booking. Previously it was set to None → data lost.
                            state = self.booking_manager.state
                            if details and details.get('slot_problem'):
                                # Chosen time no longer bookable → ask for another time
                                state.preferred_time = None
                                state.slot_id = None
                                self.booking_manager.advance_phase(BookingPhase.TIME_SELECTION)
                                slots = BookingWorkflowOrchestrator.get_available_slots_for_date(
                                    self.booking_manager, state.preferred_date) if state.preferred_date else {}
                                state.available_slots = slots.get('slots', []) if slots.get('available') else []
                                if state.available_slots:
                                    times = ", ".join(s.get('time', '') for s in state.available_slots if s.get('time'))
                                    error_msg = (f"Sorry, that time slot is no longer available. "
                                                 f"Available times are {times}. Which time would you like?")
                                else:
                                    state.preferred_date = None
                                    self.booking_manager.advance_phase(BookingPhase.DATE_SELECTION)
                                    error_msg = "Sorry, there are no open slots on that day. Which other date would suit you?"
                            else:
                                self.booking_manager.advance_phase(BookingPhase.CONFIRMATION)
                                error_msg = ("I'm sorry, I could not complete the booking just now. "
                                             "Shall I try again? Please say yes or no.")
                            self.booking_manager.persist_to_redis()
                            await self._synthesize_and_send(error_msg, "booking_error")
                            return error_msg
                    
                    # 🔥 FIX: Explicit confirmation step (summary → yes/no)
                    if field_name in ('READY_FOR_CONFIRMATION', 'CONFIRMATION_UNCLEAR'):
                        prompt = BookingWorkflowOrchestrator.generate_confirmation_prompt(self.booking_manager)
                        if field_name == 'CONFIRMATION_UNCLEAR':
                            prompt = "Sorry, I didn't get that. " + prompt
                        logger.info(f"[ReceptionistFlow] 📋 Asking caller to confirm booking: {prompt[:100]}...")
                        self.last_asked_question = prompt
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count, "speaker": "assistant", "text": prompt})
                        self.context.full_conversation_text += f"Assistant: {prompt}\n"
                        await self._synthesize_and_send(prompt, "booking_confirmation")
                        return prompt
                    
                    if field_name == 'CONFIRMATION_DECLINED':
                        # Caller wants to change something → re-collect appointment details
                        state = self.booking_manager.state
                        state.preferred_date = None
                        state.preferred_time = None
                        state.slot_id = None
                        state.available_slots = []
                        state.collection_mode = None
                        state.collection_address = None
                        state.collection_pin = None
                        self.booking_manager.advance_phase(BookingPhase.DATE_SELECTION)
                        self.booking_manager.persist_to_redis()
                        prompt = ("No problem, let's update your appointment. "
                                  + BookingStateManager.FIELD_PROMPTS['preferred_date'].get(
                                      self.language, BookingStateManager.FIELD_PROMPTS['preferred_date']['en']))
                        logger.info(f"[ReceptionistFlow] ↩️ Caller declined confirmation - re-collecting date/time/mode")
                        self.last_asked_question = prompt
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count, "speaker": "assistant", "text": prompt})
                        self.context.full_conversation_text += f"Assistant: {prompt}\n"
                        await self._synthesize_and_send(prompt, "booking_question")
                        return prompt
                    
                    # Still collecting details - ask next question
                    logger.info(f"[ReceptionistFlow] 📝 Still collecting booking details...")
                    logger.info(f"[ReceptionistFlow]    Success: {success}, Field: {field_name}, Data: {field_data}")
                    
                    # 🔥 PHASE 17: Handle KEYWORD_CAPTURED marker - keyword-based service capture without blocking on service_id
                    if field_data and field_data.get('type') == 'KEYWORD_CAPTURED':
                        logger.info(f"[ReceptionistFlow] 🔑 KEYWORD_CAPTURED marker detected")
                        logger.info(f"[ReceptionistFlow]    ├─ Keyword type: {field_data.get('keyword_type')}")
                        logger.info(f"[ReceptionistFlow]    ├─ Service name: {field_data.get('service_name')}")
                        logger.info(f"[ReceptionistFlow]    ├─ Original input: {field_data.get('original_input')}")
                        
                        # Retrieve context from Vector DB / LLM for the captured keyword
                        from ..vector_db import VectorDatabase
                        from ..llm.orchestrator import ConversationManager
                        
                        keyword_type = field_data.get('keyword_type')
                        service_name = field_data.get('service_name')
                        original_input = field_data.get('original_input')
                        language = field_data.get('language', self.language)
                        
                        # Based on keyword type, get relevant response
                        vector_db_response = None
                        
                        if keyword_type == 'repeat':
                            # Caller asking for clarification/repeat - return previous context
                            logger.info(f"[ReceptionistFlow]    → Retrieving clarification context from previous turn...")
                            if len(self.context.conversation_history) > 1:
                                # Get the last question/context
                                prev_turn = self.context.conversation_history[-2:] if len(self.context.conversation_history) > 1 else []
                                vector_db_response = "Let me repeat that for you: " + (prev_turn[-1].get('text', '') if prev_turn else '')
                            else:
                                vector_db_response = "I want to help you book an appointment. What service would you like to book?"
                        
                        elif keyword_type == 'specific_test':
                            # Caller mentioned specific test - retrieve test details from Vector DB
                            logger.info(f"[ReceptionistFlow]    → Retrieving test info from Vector DB for: '{service_name}'")
                            test_context = VectorDatabase.search_tests(
                                query=service_name,
                                language=language,
                                tenant_id=getattr(self, 'tenant_id', 1) or 1,
                                n_results=1,
                            )
                            if test_context:
                                # Generate LLM response based on test context
                                llm_response = await ConversationManager.process_message(
                                    call_id=self.call_id,
                                    tenant_id=1,
                                    language=language,
                                    caller_text=f"User is asking about {service_name}. Provide brief, friendly info about this test.",
                                    conversation_history=[],
                                )
                                vector_db_response = llm_response if isinstance(llm_response, str) else str(llm_response)
                            else:
                                # Generate response in caller's language
                                if language == 'hi':
                                    vector_db_response = f"शानदार! {service_name} एक महत्वपूर्ण परीक्षा है। क्या आप बुकिंग के साथ आगे बढ़ना चाहते हैं?"
                                elif language == 'bn':
                                    vector_db_response = f"দুর্দান্ত! {service_name} একটি গুরুত্বপূর্ণ পরীক্ষা। আপনি কি বুকিংয়ের সাথে এগিয়ে যেতে চান?"
                                else:
                                    vector_db_response = f"Great! {service_name} is an important test. Would you like to proceed with booking?"
                        
                        elif keyword_type == 'package':
                            # Caller mentioned package - retrieve package details from Vector DB
                            logger.info(f"[ReceptionistFlow]    → Retrieving package info from Vector DB for: '{service_name}'")
                            package_context = VectorDatabase.search_packages(
                                query=service_name,
                                language=language,
                                tenant_id=getattr(self, 'tenant_id', 1) or 1,
                                n_results=1,
                            )
                            if package_context:
                                # Generate LLM response based on package context
                                llm_response = await ConversationManager.process_message(
                                    call_id=self.call_id,
                                    tenant_id=1,
                                    language=language,
                                    caller_text=f"User is interested in {service_name} package. Provide brief, friendly info.",
                                    conversation_history=[],
                                )
                                vector_db_response = llm_response if isinstance(llm_response, str) else str(llm_response)
                            else:
                                # Generate response in caller's language
                                if language == 'hi':
                                    vector_db_response = f"शानदार पसंद! {service_name} पैकेज बहुत लोकप्रिय है। बुकिंग के लिए तैयार हैं?"
                                elif language == 'bn':
                                    vector_db_response = f"চমৎকার পছন্দ! {service_name} প্যাকেজ খুবই জনপ্রিয়। বুকিংয়ের জন্য প্রস্তুত?"
                                else:
                                    vector_db_response = f"Excellent choice! The {service_name} package is very popular. Ready to book?"
                        
                        elif keyword_type == 'test':
                            # Caller mentioned generic test - ask for more specific test
                            logger.info(f"[ReceptionistFlow]    → Caller mentioned generic test, asking for specifics...")
                            
                            # Generate response in caller's language
                            if language == 'hi':
                                vector_db_response = "कौन सी विशिष्ट परीक्षा चाहते हैं? हमारे पास रक्त परीक्षण, शर्करा परीक्षण, थायराइड परीक्षण और कई अन्य परीक्षाएं हैं।"
                            elif language == 'bn':
                                vector_db_response = "আপনি কোন নির্দিষ্ট পরীক্ষা চান? আমাদের কাছে রক্ত পরীক্ষা, চিনি পরীক্ষা, থাইরয়েড পরীক্ষা এবং আরও অনেক কিছু আছে।"
                            else:  # Default to English
                                vector_db_response = "Which specific test would you like? We offer blood tests, sugar tests, thyroid tests, and many more."
                        
                        # Send Vector DB/LLM response
                        if vector_db_response:
                            logger.info(f"[ReceptionistFlow] 📢 Sending Vector DB/LLM contextual response")
                            logger.info(f"[ReceptionistFlow]    Response: {vector_db_response[:100]}...")
                            
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count,
                                "speaker": "assistant",
                                "text": vector_db_response
                            })
                            self.context.full_conversation_text += f"Assistant: {vector_db_response}\n"
                            
                            await self._synthesize_and_send(vector_db_response, "contextual_service_info")
                            
                            # Continue with next question (don't block on service_id being None)
                            # For now, return this response and let caller provide more info
                            return vector_db_response
                    
                    # 🔥 FIX: Side-question during booking → answer it, then resume the pending field
                    if field_name == 'SIDE_QUESTION':
                        question = (field_data or {}).get('original_question', response_text)
                        pending_field = (field_data or {}).get('pending_field')
                        logger.info(f"[ReceptionistFlow] 💬 Side-question during booking: '{question}' (pending: {pending_field})")
                        try:
                            answer = await self._generate_contextual_response(question)
                        except Exception as side_err:
                            logger.warning(f"[ReceptionistFlow] ⚠️ Side-question answer failed: {side_err}")
                            answer = None
                        pending_q = None
                        if pending_field:
                            prompts = BookingStateManager.FIELD_PROMPTS.get(pending_field, {})
                            pending_q = prompts.get(self.language, prompts.get('en'))
                        elif self.booking_manager.state.phase == BookingPhase.CONFIRMATION:
                            pending_q = BookingWorkflowOrchestrator.generate_confirmation_prompt(self.booking_manager)
                        resume = {'hi': "अब बुकिंग जारी रखते हैं।", 'bn': "এখন বুকিং চালিয়ে যাই।"}.get(
                            self.language, "Now, to continue your booking:")
                        reply = " ".join(p for p in [answer, resume if pending_q else None, pending_q] if p)
                        self.last_asked_question = pending_q or self.last_asked_question
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count, "speaker": "assistant", "text": reply})
                        self.context.full_conversation_text += f"Assistant: {reply}\n"
                        await self._synthesize_and_send(reply, "booking_question")
                        return reply
                    
                    # 🔥 FIX: Caller wants to stop booking → acknowledge; data is kept and saved
                    # as a partial booking at hangup (booking_manager is NOT cleared)
                    if field_name == 'FAREWELL':
                        reply = {
                            'hi': "कोई बात नहीं। मैंने आपकी जानकारी सेव कर ली है, हमारी टीम आपको बुकिंग पूरी करने के लिए कॉल करेगी। धन्यवाद!",
                        }.get(self.language,
                              "No problem. I have saved your details, and our team will call you to complete the booking. Thank you!")
                        logger.info(f"[ReceptionistFlow] 👋 Caller exited booking - details kept for partial save")
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count, "speaker": "assistant", "text": reply})
                        self.context.full_conversation_text += f"Assistant: {reply}\n"
                        await self._synthesize_and_send(reply, "farewell")
                        return reply
                    
                    # 🔥 CRITICAL FIX: Handle field extraction results properly
                    if not success and field_name:
                        logger.info(f"[ReceptionistFlow]    Field extraction FAILED: {field_name}")
                        logger.info(f"[ReceptionistFlow]    Reason: {field_data}")
                        
                        # 🔥 For service selection with needs_suggestions, provide suggestions
                        # Instead of just repeating the same question, offer actual service options
                        if field_data and field_data.get('needs_suggestions'):
                            logger.info(f"[ReceptionistFlow] 💡 Service not recognized - providing service suggestions")
                            
                            # Mark that we're in suggestion phase
                            self.context.suggestion_phase_active = True
                            self.context.suggestion_attempts += 1
                            
                            # Get suggested services based on original input or booking intent
                            from ..vector_db import VectorDatabase
                            from ..services.booking_context_manager import BookingContextManager
                            
                            original_input = field_data.get('original_input', response_text)
                            
                            # 🔥 FIX #4: Try Vector DB with broader n_results
                            logger.info(f"[ReceptionistFlow]    Attempting Vector DB search for: '{original_input}'")
                            suggestions = VectorDatabase.search_services(
                                query=original_input,
                                language=self.language,
                                n_results=5  # Request 5, take best 3
                            )
                            
                            # If Vector DB returns empty, use database fallback
                            if not suggestions:
                                logger.warning(f"[ReceptionistFlow] ⚠️  Vector DB returned empty suggestions, using database fallback")
                                suggestion_text = BookingContextManager.get_service_suggestion_response(
                                    self.booking_manager,
                                    self.language
                                )
                                
                                # This response already has service options
                                logger.info(f"[ReceptionistFlow]    ✅ Using database suggestions: {suggestion_text[:80]}...")
                                
                                self.context.conversation_history.append({
                                    "turn": self.context.turn_count,
                                    "speaker": "assistant",
                                    "text": suggestion_text
                                })
                                self.context.full_conversation_text += f"Assistant: {suggestion_text}\n"
                                
                                # 🔥 FIX #9: Reset question tracking for suggestion phase
                                self.context.last_question_hash = None
                                self.context.clarification_count = 0
                                
                                await self._synthesize_and_send(suggestion_text, "booking_question")
                                return suggestion_text
                            
                            if suggestions:
                                logger.info(f"[ReceptionistFlow]    ✅ Found {len(suggestions)} service suggestions from Vector DB")
                                
                                # Build response with service options
                                if self.language == 'hi':
                                    preamble = "कृपया निम्नलिखित में से चुनें:"
                                    separator = "या"
                                elif self.language == 'bn':
                                    preamble = "অনুগ্রহ করে নিম্নলিখিত থেকে নির্বাচন করুন:"
                                    separator = "বা"
                                else:
                                    preamble = "We offer several tests including:"
                                    separator = "or"
                                
                                # Keep only bookable options and remember them on the booking state,
                                # so "पहला" / "second" / "2" on the next turn selects the option spoken now
                                options = BookingContextManager.build_service_options(
                                    suggestions, self.booking_manager, self.language, limit=3
                                )
                                services_list = [f"{i}. {opt['name']}" for i, opt in enumerate(options, 1)]
                                
                                closing = {
                                    'hi': "आप कौन सा बुक करना चाहेंगे?",
                                    'bn': "আপনি কোনটি বুক করতে চান?",
                                }.get(self.language, "Which would you prefer?")
                                if self.language not in ('hi', 'bn'):
                                    preamble = "We can book:"
                                
                                if services_list:
                                    try:
                                        self.booking_manager.persist_to_redis()
                                    except Exception as persist_err:
                                        logger.debug(f"[ReceptionistFlow] Could not persist offered options: {persist_err}")
                                    suggestion_text = f"{preamble} {', '.join(services_list)}. {closing}"
                                else:
                                    # Fallback if service names are missing
                                    logger.warning(f"[ReceptionistFlow] ⚠️  Vector DB suggestions missing service names, using database fallback")
                                    suggestion_text = BookingContextManager.get_service_suggestion_response(
                                        self.booking_manager,
                                        self.language
                                    )
                                
                                logger.info(f"[ReceptionistFlow] ❓ SUGGESTIONS: {suggestion_text[:80]}...")
                                
                                self.context.conversation_history.append({
                                    "turn": self.context.turn_count,
                                    "speaker": "assistant",
                                    "text": suggestion_text
                                })
                                self.context.full_conversation_text += f"Assistant: {suggestion_text}\n"
                                
                                # 🔥 FIX #9: Reset question tracking for suggestion phase
                                self.context.last_question_hash = None
                                self.context.clarification_count = 0
                                
                                # Play suggestions
                                await self._synthesize_and_send(suggestion_text, "booking_question")
                                return suggestion_text
                            else:
                                # No suggestions found even with 5 results - escalate gracefully
                                logger.warning(f"[ReceptionistFlow] ⚠️  No suggestions found after {self.context.suggestion_attempts} attempts, escalating")
                                
                                if self.context.suggestion_attempts < 2:
                                    # First attempt failure - try asking with different phrasing
                                    logger.info(f"[ReceptionistFlow] 📝 Retrying with different phrasing...")
                                    next_question = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                                    if next_question:
                                        await self._synthesize_and_send(next_question, "booking_question")
                                        return next_question
                                
                                # Too many failed attempts - graceful escalation
                                logger.warning(f"[ReceptionistFlow] 🔄 Service suggestion failed after {self.context.suggestion_attempts} attempts, escalating...")
                                alt_response = "I'm having trouble finding the specific service you're looking for. Let me connect you with our team to help you better."
                                await self._synthesize_and_send(alt_response, "booking_error")
                                
                                # Reset suggestion phase
                                self.context.suggestion_phase_active = False
                                self.context.suggestion_attempts = 0
                                
                                return alt_response
                        
                        # 🔥 FIX: speak the specific retry reason (e.g. "That time is not available.
                        # Available times are 09:00, 10:00...") instead of a generic re-ask
                        if field_data and field_data.get('needs_retry') and field_data.get('message'):
                            retry_msg = field_data['message']
                            logger.info(f"[ReceptionistFlow] 🔁 Retry for {field_name}: {retry_msg}")
                            self.last_asked_question = retry_msg
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count, "speaker": "assistant", "text": retry_msg})
                            self.context.full_conversation_text += f"Assistant: {retry_msg}\n"
                            await self._synthesize_and_send(retry_msg, "booking_question")
                            return retry_msg
                        
                        # For other errors, ask same field again
                        logger.info(f"[ReceptionistFlow] ⚠️  Asking field again: {field_name}")
                        next_question = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                        if next_question:
                            # 🔥 FIX #8: Check if same question asked too many times
                            if self._check_and_track_question_repetition(next_question):
                                await self._synthesize_and_send(next_question, "booking_question")
                                return next_question
                            else:
                                # Too many repetitions - escalate to human or use different approach
                                logger.warning(f"[ReceptionistFlow] 🔄 Field extraction failing repeatedly, offering assistance...")
                                alt_response = f"I'm having trouble capturing that field. Let me connect you with our team for assistance."
                                await self._synthesize_and_send(alt_response, "booking_error")
                                return alt_response
                    
                    # 🔥 SUCCESS: Field extracted properly - move to next
                    logger.info(f"[ReceptionistFlow] ✅ Field extracted successfully: {field_name}")
                    logger.info(f"[ReceptionistFlow]    Data: {field_data}")
                    
                    # 🔥 NEW: Generate contextual acknowledgment message (combined with next question for better UX)
                    acknowledgment = BookingWorkflowOrchestrator.generate_field_acknowledgment(
                        self.booking_manager, field_name, field_data
                    )
                    
                    if acknowledgment:
                        logger.info(f"[ReceptionistFlow] 📢 FIELD ACKNOWLEDGMENT: {acknowledgment[:80]}...")
                        # Remember the pending question so silence/noise re-prompts repeat it
                        self.last_asked_question = acknowledgment
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": acknowledgment
                        })
                        self.context.full_conversation_text += f"Assistant: {acknowledgment}\n"
                        
                        # Play acknowledgment (which includes next question)
                        logger.info(f"[ReceptionistFlow] 🎙️ Playing field acknowledgment and next question via TTS")
                        await self._synthesize_and_send(acknowledgment, "booking_response")
                        logger.info(f"[ReceptionistFlow] ✅ Response played, waiting for caller response")
                        
                        return acknowledgment
                    else:
                        # No specific acknowledgment - just ask next question directly
                        next_question = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                        
                        if next_question:
                            # 🔥 FIX #8: Track question repetition before asking
                            self._check_and_track_question_repetition(next_question)
                            
                            # 🔥 NEW: Store last asked question for repeat prompts (booking flow)
                            self.last_asked_question = next_question
                            
                            logger.info(f"[ReceptionistFlow] ❓ NEXT BOOKING QUESTION: {next_question[:80]}...")
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count,
                                "speaker": "assistant",
                                "text": next_question
                            })
                            self.context.full_conversation_text += f"Assistant: {next_question}\n"
                            
                            # Play question
                            logger.info(f"[ReceptionistFlow] 🎙️ Playing booking question via TTS")
                            await self._synthesize_and_send(next_question, "booking_question")
                            logger.info(f"[ReceptionistFlow] ✅ Booking question played, waiting for caller response")
                            
                            return next_question
                        else:
                            logger.warning(f"[ReceptionistFlow] ⚠️ No next question available")
                
                except Exception as booking_error:
                    logger.error(f"[ReceptionistFlow] ❌ BOOKING WORKFLOW ERROR: {booking_error}", exc_info=True)
                    # 🔥 FIX: don't throw away the booking (was: booking_manager = None → flow lost,
                    # caller had to start again). Keep state and re-ask the pending question.
                    pending = None
                    try:
                        nf = self.booking_manager.get_next_field_to_collect()
                        if nf:
                            pending = BookingStateManager.FIELD_PROMPTS.get(nf, {}).get(
                                self.language, BookingStateManager.FIELD_PROMPTS.get(nf, {}).get('en'))
                    except Exception:
                        pending = None
                    pending = pending or getattr(self, 'last_asked_question', None)
                    error_msg = "Sorry, could you please say that again? " + (pending or "")
                    await self._synthesize_and_send(error_msg.strip(), "booking_question")
                    return error_msg
            
            # 🔥 NOT IN BOOKING - Use LLM for natural conversation
            response = await self._generate_contextual_response(response_text)
            
            logger.info(f"[ReceptionistFlow] 🤖 AI response: {response[:60]}..." if response else "No response")
            
            if response:
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": response
                })
                self.context.full_conversation_text += f"Assistant: {response}\n"
                
                await self._synthesize_and_send(response, "contextual")
            
            return response
            
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error processing response: {e}", exc_info=True)
            fallback = "I didn't quite catch that. Could you please repeat?"
            self.context.conversation_history.append({
                "turn": self.context.turn_count,
                "speaker": "assistant",
                "text": fallback
            })
            self.context.full_conversation_text += f"Assistant: {fallback}\n"
            return fallback
    
    # ------------------------------------------------------------------
    # Patient registration: pull name / age / gender out of full sentences
    # ------------------------------------------------------------------
    MAX_PATIENT_AGE = 120

    _NAME_LEADING_FILLERS = re.compile(
        r"^(?:hi|hello|hey|ok|okay|yes|yeah|yup|so|well|sure|ji|haan|han|ha|accha|achha|"
        r"हाँ|हां|जी|अच्छा|ठीक है)[\s,.!।]+",
        re.IGNORECASE,
    )
    _NAME_PREFIXES = re.compile(
        r"^(?:(?:my|mai|main)\s+(?:full\s+|good\s+|patient\s+)?name\s+(?:is\s+)?|my\s+name['’]s\s+|"
        r"(?:the\s+|patient\s+)?name\s+is\s+|name\s*[:\-]\s*|i\s+am\s+|i['’]m\s+|im\s+|this\s+is\s+|"
        r"it['’]s\s+|it\s+is\s+|call\s+me\s+|myself\s+|"
        r"(?:mera|meraa|mere|meri)\s+(?:naam|nam|name)\s+(?:hai\s+|he\s+)?|"
        r"(?:मेरा|मेरी)\s+नाम\s+(?:है\s+)?|नाम\s+|मैं\s+|"
        r"আমার\s+নাম\s+|আমি\s+)",
        re.IGNORECASE,
    )
    _NAME_SUFFIXES = re.compile(
        r"(?:\s+(?:hai|he|hu|hun|hoon|hoo|here|speaking|ji|है|हूँ|हूं|हु|जी|বলছি))+$",
        re.IGNORECASE,
    )
    # Where the name ends when the caller keeps talking ("Uday and I am 24")
    _NAME_STOP = re.compile(
        r"\s*(?:[,;।!?]|\.\s|\band\b|\baur\b|\bi\s+am\b|\bi['’]m\b|\bmy\s+age\b|\bage\b|\bumar\b|"
        r"\bwant\b|\bwanted\b|\bwould\b|\bfrom\b|\bmeri\b|\bmy\b|\d|और|मेरी|उम्र|বয়স)",
        re.IGNORECASE,
    )
    _NUMBER_WORDS = {
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7,
        'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'thirteen': 13,
        'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18,
        'nineteen': 19, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fourty': 40, 'fifty': 50,
        'sixty': 60, 'seventy': 70, 'eighty': 80, 'ninety': 90, 'hundred': 100,
    }
    _FEMALE_WORDS = {'female', 'woman', 'lady', 'girl', 'f', 'mahila', 'aurat', 'ladki', 'stri',
                     'महिला', 'औरत', 'लड़की', 'स्त्री', 'নারী', 'মহিলা', 'মেয়ে'}
    _MALE_WORDS = {'male', 'man', 'gent', 'gentleman', 'boy', 'm', 'purush', 'mard', 'ladka', 'aadmi',
                   'पुरुष', 'आदमी', 'लड़का', 'मर्द', 'পুরুষ', 'ছেলে'}
    _OTHER_GENDER_WORDS = {'other', 'others', 'transgender', 'anya', 'अन्य', 'অন্যান্য'}

    def _extract_patient_name(self, text: str) -> Optional[str]:
        """Return just the name from a caller sentence, or None if no usable name."""
        from ..services.patient_lookup_service import PatientLookupService

        if not text:
            return None
        cleaned = text.strip().strip('"\'')
        # Leading fillers can repeat ("Okay, yes, my name is ...")
        for _ in range(3):
            stripped = self._NAME_LEADING_FILLERS.sub('', cleaned)
            if stripped == cleaned:
                break
            cleaned = stripped
        cleaned = self._NAME_PREFIXES.sub('', cleaned, count=1)
        stop = self._NAME_STOP.search(cleaned)
        if stop:
            cleaned = cleaned[:stop.start()]
        cleaned = self._NAME_SUFFIXES.sub('', cleaned.strip())
        # Drop digits/punctuation only (\w would also strip Devanagari/Bengali vowel signs)
        cleaned = re.sub(r"[0-9_.,!?;:\"()\[\]{}।|/\\*#@&+=<>~`]", ' ', cleaned)
        cleaned = re.sub(r'\s+', ' ', cleaned).strip(" '-")

        if len(cleaned) < 2 or len(cleaned.split()) > 4:
            return None
        if PatientLookupService._is_filler_word(cleaned, self.language) or \
                PatientLookupService._is_filler_word(cleaned, 'en'):
            return None
        # Title-case Latin names; leave other scripts unchanged
        return ' '.join(w[:1].upper() + w[1:].lower() if w.isascii() else w for w in cleaned.split())

    def _extract_age(self, text: str) -> Optional[int]:
        """Find an age in a sentence: '24', 'I am 24 years old', 'twenty four'."""
        if not text:
            return None
        lowered = text.lower()
        match = re.search(r'\b(\d{1,3})\b', lowered)
        if match:
            age = int(match.group(1))
            return age if 1 <= age <= self.MAX_PATIENT_AGE else None
        total, found = 0, False
        for word in re.findall(r'[a-z]+', lowered.replace('-', ' ')):
            value = self._NUMBER_WORDS.get(word)
            if value is None:
                if found:
                    break  # number words ended
                continue
            found = True
            total = total * 100 if value == 100 and total else total + value
        if found and 1 <= total <= self.MAX_PATIENT_AGE:
            return total
        return None

    def _extract_gender(self, text: str) -> Optional[str]:
        """Whole-word gender match (M/F/O) so 'female' never reads as 'male'."""
        if not text:
            return None
        # Split on spaces/punctuation (not \w, which breaks Devanagari words at vowel signs)
        words = {w for w in re.split(r"[\s,.!?;:।\"'()\-]+", text.lower()) if w}
        # Single letters only count when they are the whole answer ("M" / "F")
        if len(words) > 1:
            words -= {'m', 'f'}
        if words & self._FEMALE_WORDS:
            return 'F'
        if words & self._MALE_WORDS:
            return 'M'
        if words & self._OTHER_GENDER_WORDS:
            return 'O'
        return None

    async def _accept_registration_name(self, name: str, customer_input: str) -> str:
        """Store the name; if age/gender were said in the same sentence, skip those questions."""
        self.patient_name = name
        self.registration_retry_count = 0
        logger.info(f"[ReceptionistFlow] ✅ Name accepted: {name} (from: '{customer_input}')")

        age = self._extract_age(customer_input)
        gender = self._extract_gender(customer_input)
        if age:
            self.patient_age = age
            logger.info(f"[ReceptionistFlow] ⚡ Age also captured from same sentence: {age}")
        if gender:
            self._prefilled_gender = gender
            logger.info(f"[ReceptionistFlow] ⚡ Gender also captured from same sentence: {gender}")

        self.context.conversation_history.append(
            {"turn": self.context.turn_count, "speaker": "customer", "text": customer_input})

        if age and gender:
            # Everything collected in one go → save patient right away
            self.patient_registration_step = 'collect_gender'
            return await self._handle_patient_registration_step(customer_input)

        if age:
            self.patient_registration_step = 'collect_gender'
            if self.language == 'hi':
                prompt = f"धन्यवाद {name}। कृपया अपना लिंग बताएं - पुरुष, महिला, या अन्य।"
            elif self.language == 'bn':
                prompt = f"ধন্যবাদ {name}। দয়া করে আপনার লিঙ্গ বলুন - পুরুষ, মহিলা বা অন্যান্য।"
            else:
                prompt = f"Thank you, {name}. What is your gender - male, female, or other?"
        else:
            self.patient_registration_step = 'collect_age'
            if self.language == 'hi':
                prompt = f"धन्यवाद {name}। अब कृपया अपनी उम्र बताएं।"
            elif self.language == 'bn':
                prompt = f"ধন্যবাদ {name}। এখন আপনার বয়স বলুন।"
            else:
                prompt = f"Thank you, {name}. How old are you?"

        self.context.conversation_history.append(
            {"turn": self.context.turn_count, "speaker": "assistant", "text": prompt})
        self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
        await self._synthesize_and_send(prompt, "patient_registration")
        return prompt

    async def _handle_patient_registration_step(self, customer_input: str) -> str:
        """🔥 MANDATORY ONE-BY-ONE PATIENT REGISTRATION WITH RETRY LOGIC
        
        Handles three-step new patient intake with max retries:
        1. collect_name: Validate name (min 2 chars, reject fillers) - 3 retries
        2. collect_age: Parse age (numeric or word forms, 1-150 range) - 3 retries
        3. collect_gender: Normalize gender (M/F/O, multilingual) - 3 retries
        
        After all 3 collected: Create patient record in DB via PatientLookupService
        
        Args:
            customer_input: Transcribed speech from customer
        
        Returns:
            Response prompt for next step or booking intro
        """
        from ..services.patient_lookup_service import PatientLookupService
        
        try:
            step = getattr(self, 'patient_registration_step', 'collect_name')
            retry_count = getattr(self, 'registration_retry_count', 0)
            MAX_RETRIES = 3
            
            logger.info(f"[ReceptionistFlow] 🔄 Patient registration step: {step} (retry: {retry_count}/{MAX_RETRIES})")
            
            if step == 'collect_name':
                # ===== STEP 1: Collect Patient Name =====
                logger.info(f"[ReceptionistFlow] 📝 Collecting patient name (attempt {retry_count + 1}/{MAX_RETRIES})")
                
                # Pull just the name out of a sentence ("My name is Uday" -> "Uday")
                extracted_name = self._extract_patient_name(customer_input)
                if extracted_name:
                    return await self._accept_registration_name(extracted_name, customer_input)
                
                # Reject filler words (ok, yes, hello, etc.)
                if PatientLookupService._is_filler_word(customer_input, self.language):
                    logger.warning(f"[ReceptionistFlow] ⚠️  Rejected filler word: '{customer_input}'")
                    retry_count += 1
                    self.registration_retry_count = retry_count
                    
                    if retry_count >= MAX_RETRIES:
                        # 🔥 AUTO-FILL: Use default name after max retries
                        logger.warning(f"[ReceptionistFlow] ⚠️  Max retries exceeded for name, using default")
                        self.patient_name = "Guest Patient"
                        self.patient_registration_step = 'collect_age'
                        self.registration_retry_count = 0
                        
                        if self.language == 'hi':
                            prompt = "आपकी उम्र बताएं।"
                        elif self.language == 'bn':
                            prompt = "আপনার বয়স বলুন।"
                        else:
                            prompt = "What is your age?"
                    else:
                        # Ask again
                        if self.language == 'hi':
                            prompt = "कृपया अपना पूरा नाम बताएं।"
                        elif self.language == 'bn':
                            prompt = "দয়া করে আপনার সম্পূর্ণ নাম বলুন।"
                        else:
                            prompt = "Please tell me your full name."
                    
                    return prompt
                
                # Validate name length (minimum 2 characters)
                if len(customer_input.strip()) < 2:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Name too short: '{customer_input}'")
                    retry_count += 1
                    self.registration_retry_count = retry_count
                    
                    if retry_count >= MAX_RETRIES:
                        # 🔥 AUTO-FILL: Use default name after max retries
                        logger.warning(f"[ReceptionistFlow] ⚠️  Max retries exceeded for name, using default")
                        self.patient_name = "Guest Patient"
                        self.patient_registration_step = 'collect_age'
                        self.registration_retry_count = 0
                        
                        if self.language == 'hi':
                            prompt = "आपकी उम्र बताएं।"
                        elif self.language == 'bn':
                            prompt = "আপনার বয়স বলুন।"
                        else:
                            prompt = "What is your age?"
                    else:
                        if self.language == 'hi':
                            prompt = "नाम कम से कम दो अक्षर का होना चाहिए। कृपया दोबारा कहें।"
                        elif self.language == 'bn':
                            prompt = "নাম কমপক্ষে দুটি অক্ষর হওয়া উচিত। দয়া করে আবার বলুন।"
                        else:
                            prompt = "The name should be at least 2 characters. Please say it again."
                    
                    return prompt
                
                # ✅ Valid name: Validate and clean before storing
                cleaned_name = customer_input.strip()
                
                # 🔥 FIX: Remove common STT artifacts from names
                # Problems: "That's", "okay", "yeah", extra spaces, punctuation
                name_artifacts = [
                    "that's", "thats", "okay", "ok", "yeah", "yes", "no", "nope",
                    "hello", "hi", "hey", "sure", "right", "okay okay", "um", "uh"
                ]
                
                # Check if transcription is likely a name or just an artifact
                name_lower = cleaned_name.lower()
                if name_lower in name_artifacts:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Input '{cleaned_name}' is likely an artifact, not a name")
                    logger.warning(f"[ReceptionistFlow]    Asking for clarification...")
                    
                    self.registration_retry_count += 1
                    if self.registration_retry_count > 2:
                        # Auto-fill after retries
                        logger.warning(f"[ReceptionistFlow] ⚠️  Max retries exceeded, using default")
                        self.patient_name = "Guest Patient"
                        self.patient_registration_step = 'collect_age'
                        self.registration_retry_count = 0
                        
                        if self.language == 'hi':
                            prompt = "धन्यवाद। अब कृपया अपनी उम्र बताएं।"
                        elif self.language == 'bn':
                            prompt = "ধন্যবাদ। এখন আপনার বয়স বলুন।"
                        else:
                            prompt = "Thank you. How old are you?"
                    else:
                        if self.language == 'hi':
                            prompt = "कृपया अपना नाम स्पष्ट रूप से बताएं।"
                        elif self.language == 'bn':
                            prompt = "দয়া করে আপনার নাম স্পষ্টভাবে বলুন।"
                        else:
                            prompt = "Could you please clearly state your name?"
                    
                    await self._synthesize_and_send(prompt, "patient_registration")
                    return prompt
                
                # Clean up: Remove trailing punctuation and extra spaces
                cleaned_name = cleaned_name.rstrip('.,!?;:')
                # Capitalize first letter of each word (name format)
                cleaned_name = ' '.join(word.capitalize() for word in cleaned_name.split())
                
                # A long sentence is not a name - ask again instead of saving the whole sentence
                if len(cleaned_name.split()) > 4:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Input looks like a sentence, not a name: '{cleaned_name}'")
                    self.registration_retry_count = retry_count + 1
                    if self.registration_retry_count < MAX_RETRIES:
                        if self.language == 'hi':
                            return "कृपया सिर्फ़ अपना नाम बताएं।"
                        elif self.language == 'bn':
                            return "দয়া করে শুধু আপনার নামটি বলুন।"
                        return "Please tell me just your name."
                    cleaned_name = "Guest Patient"
                
                self.patient_name = cleaned_name
                self.patient_registration_step = 'collect_age'
                self.registration_retry_count = 0  # Reset retry counter
                
                logger.info(f"[ReceptionistFlow] ✅ Name accepted: {self.patient_name}")
                logger.info(f"[ReceptionistFlow] 🔄 Moving to next step: collect_age")
                
                if self.language == 'hi':
                    prompt = f"धन्यवाद {self.patient_name}। अब कृपया अपनी उम्र बताएं।"
                elif self.language == 'bn':
                    prompt = f"ধন্যবাদ {self.patient_name}। এখন আপনার বয়স বলুন।"
                else:
                    prompt = f"Thank you, {self.patient_name}. How old are you?"
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "customer",
                    "text": customer_input
                })
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": prompt
                })
                self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
                
                await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            elif step == 'collect_age':
                # ===== STEP 2: Collect Patient Age =====
                logger.info(f"[ReceptionistFlow] 📋 Collecting patient age (attempt {retry_count + 1}/{MAX_RETRIES})")
                logger.info(f"[ReceptionistFlow]    ├─ Customer input: '{customer_input}'")
                logger.info(f"[ReceptionistFlow]    └─ Parsing age...")
                
                # Parse and validate age
                age = PatientLookupService.validate_age(customer_input)
                
                if age is None:
                    # Sentences like "I am 24 years old" / "twenty four"
                    age = self._extract_age(customer_input)
                elif age > self.MAX_PATIENT_AGE:
                    age = None  # e.g. STT "124" - ask again
                
                logger.info(f"[ReceptionistFlow] 🔍 Age parsing result: {age}")
                
                if age is None:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Invalid age: '{customer_input}'")
                    retry_count += 1
                    self.registration_retry_count = retry_count
                    
                    if retry_count >= MAX_RETRIES:
                        # 🔥 AUTO-FILL: Use default age after max retries
                        logger.warning(f"[ReceptionistFlow] ⚠️  Max retries exceeded for age, using default: 30")
                        self.patient_age = 30
                        self.patient_registration_step = 'collect_gender'
                        self.registration_retry_count = 0
                        
                        if self.language == 'hi':
                            prompt = "अपना लिंग बताएं - पुरुष, महिला, या अन्य।"
                        elif self.language == 'bn':
                            prompt = "আপনার লিঙ্গ বলুন - পুরুষ, মহিলা বা অন্যান্য।"
                        else:
                            prompt = "What is your gender - male, female, or other?"
                    else:
                        if self.language == 'hi':
                            prompt = "कृपया अपनी सही उम्र बताएं।"
                        elif self.language == 'bn':
                            prompt = "দয়া করে আপনার সঠিক বয়স বলুন।"
                        else:
                            prompt = "Please tell me your age in years."
                    
                    return prompt
                
                # ✅ Valid age: Store and move to gender
                self.patient_age = age
                self.patient_registration_step = 'collect_gender'
                self.registration_retry_count = 0  # Reset retry counter
                
                # Gender already given earlier (or in this sentence) → save now, skip the question
                if getattr(self, '_prefilled_gender', None) or self._extract_gender(customer_input):
                    return await self._handle_patient_registration_step(customer_input)
                
                logger.info(f"[ReceptionistFlow] ✅ Age accepted: {self.patient_age}")
                logger.info(f"[ReceptionistFlow] 🔄 Moving to next step: collect_gender")
                
                if self.language == 'hi':
                    prompt = "धन्यवाद। कृपया अपना लिंग बताएं - पुरुष, महिला, या अन्य।"
                elif self.language == 'bn':
                    prompt = "ধন্যবাদ। দয়া করে আপনার লিঙ্গ বলুন - পুরুষ, মহিলা বা অন্যান্য।"
                else:
                    prompt = "Thank you. What is your gender - male, female, or other?"
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "customer",
                    "text": customer_input
                })
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": prompt
                })
                self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
                
                await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            elif step == 'collect_gender':
                # ===== STEP 3: Collect Patient Gender =====
                logger.info(f"[ReceptionistFlow] 👥 Collecting patient gender (attempt {retry_count + 1}/{MAX_RETRIES})")
                
                # Normalize gender
                gender = PatientLookupService.normalize_gender(customer_input, self.language)
                
                # Word-level match first ("I am female" must not match "male")
                gender = self._extract_gender(customer_input) or getattr(self, '_prefilled_gender', None) or gender
                self._prefilled_gender = None
                
                # Even normalize_gender returns 'O' as default, so we accept it
                # (though we could add retry logic if needed)
                
                # ✅ Valid gender (normalized): All 3 fields collected
                self.patient_gender = gender
                
                logger.info(f"[ReceptionistFlow] ✅ Gender accepted: {self.patient_gender}")
                logger.info(f"[ReceptionistFlow] ✅ ALL PATIENT DATA COLLECTED:")
                logger.info(f"[ReceptionistFlow]    ├─ Name: {self.patient_name}")
                logger.info(f"[ReceptionistFlow]    ├─ Age: {self.patient_age}")
                logger.info(f"[ReceptionistFlow]    ├─ Gender: {self.patient_gender}")
                logger.info(f"[ReceptionistFlow]    └─ Phone: {self.patient_phone}")
                
                # 🔥 FIX: Ensure phone is set - GET FROM ARI CACHE (most authoritative source)
                if not self.patient_phone:
                    # Try to get from ARI cache first (most authoritative - set at call start)
                    from ..handlers.call_handler import get_cached_ari_caller_number
                    ari_cached_phone = get_cached_ari_caller_number(self.call_id)
                    if ari_cached_phone:
                        self.patient_phone = ari_cached_phone
                        logger.info(f"[ReceptionistFlow] ✅ Retrieved ACTUAL caller phone from ARI cache: {self.patient_phone}")
                    
                    # Fallback: Try to get from call session
                    if not self.patient_phone:
                        try:
                            from ..session_manager import get_call_session
                            call_session = get_call_session(self.call_id)
                            if call_session and hasattr(call_session, '_custom_data') and call_session._custom_data:
                                custom_phone = call_session._custom_data.get('caller_number')
                                if custom_phone and custom_phone != "unknown":
                                    self.patient_phone = custom_phone
                                    logger.info(f"[ReceptionistFlow] ✅ Retrieved phone from call_session._custom_data: {self.patient_phone}")
                            
                            # Also try direct attribute
                            if not self.patient_phone and hasattr(call_session, 'caller_number'):
                                self.patient_phone = call_session.caller_number
                                logger.info(f"[ReceptionistFlow] ✅ Retrieved phone from call_session.caller_number: {self.patient_phone}")
                        except Exception as e:
                            logger.warning(f"[ReceptionistFlow] ⚠️  Could not get phone from call_session: {e}")
                    
                    # Fallback: Try session_data
                    if not self.patient_phone and self.session_data and self.session_data.get('patient_phone'):
                        self.patient_phone = self.session_data['patient_phone']
                        logger.info(f"[ReceptionistFlow] ✅ Retrieved phone from session_data: {self.patient_phone}")
                    
                    # Last resort: Fail with error (don't use placeholder)
                    if not self.patient_phone:
                        error_msg = "Cannot create patient - caller phone number not found in ARI cache, session, or session_data"
                        logger.error(f"[ReceptionistFlow] ❌ {error_msg}")
                        
                        if self.language == 'hi':
                            prompt = "तकनीकी समस्या। कृपया बाद में कॉल करें।"
                        elif self.language == 'bn':
                            prompt = "প্রযুক্তিগত সমস্যা। দয়া করে পরে কল করুন।"
                        else:
                            prompt = "Technical issue - cannot verify your phone. Please try again later."
                        return prompt
                
                logger.info(f"[ReceptionistFlow]    ├─ Using phone: {self.patient_phone} for DB save")
                
                # 🔥 SAVE TO DATABASE
                logger.info(f"[ReceptionistFlow] 💾 Creating patient record in database...")
                
                try:
                    success, patient_id, uhid, error = PatientLookupService.create_new_patient(
                        tenant_id=self.tenant_id,
                        caller_number=self.patient_phone,
                        name=self.patient_name,
                        age=self.patient_age,
                        gender=self.patient_gender
                    )
                    
                    if success:
                        logger.info(f"[ReceptionistFlow] ✅ PATIENT CREATED IN DATABASE")
                        logger.info(f"[ReceptionistFlow]    ├─ Patient ID: {patient_id}")
                        logger.info(f"[ReceptionistFlow]    ├─ UHID: {uhid}")
                        logger.info(f"[ReceptionistFlow]    └─ Ready for booking flow")
                        
                        # Update session flags: Registration complete, now verified
                        self.patient_id = patient_id
                        self.patient_verified = True
                        self.pending_patient_registration = False
                        
                        # Acknowledge successful registration and move to booking
                        if self.language == 'hi':
                            prompt = f"धन्यवाद {self.patient_name}। आपकी प्रोफाइल सफलतापूर्वक बनाई गई है। अब आप किस के लिए अपॉइंटमेंट बुक करना चाहते हैं?"
                        elif self.language == 'bn':
                            prompt = f"ধন্যবাদ {self.patient_name}। আপনার প্রোফাইল সফলভাবে তৈরি করা হয়েছে। এখন আপনি কী জন্য অ্যাপয়েন্টমেন্ট বুক করতে চান?"
                        else:
                            prompt = f"Thank you, {self.patient_name}. Your profile has been created successfully. What would you like to book an appointment for?"
                        
                    else:
                        logger.error(f"[ReceptionistFlow] ❌ Failed to create patient: {error}")
                        
                        if self.language == 'hi':
                            prompt = "प्रोफाइल बनाने में त्रुटि हुई। कृपया बाद में पुनः प्रयास करें।"
                        elif self.language == 'bn':
                            prompt = "প্রোফাইল তৈরিতে ত্রুটি ঘটেছে। দয়া করে পরে আবার চেষ্টা করুন।"
                        else:
                            prompt = "There was an error creating your profile. Please try again later."
                        
                        return prompt
                
                except Exception as e:
                    logger.error(f"[ReceptionistFlow] ❌ Exception during patient creation: {e}", exc_info=True)
                    
                    if self.language == 'hi':
                        prompt = "तकनीकी समस्या। कृपया बाद में कॉल करें।"
                    elif self.language == 'bn':
                        prompt = "প্রযুক্তিগত সমস্যা। দয়া করে পরে কল করুন।"
                    else:
                        prompt = "Technical issue. Please call back later."
                    
                    return prompt
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "customer",
                    "text": customer_input
                })
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": prompt
                })
                self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
                
                await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            else:
                logger.error(f"[ReceptionistFlow] ❌ Unknown registration step: {step}")
                return "I encountered an error. Please try again."
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ Error in patient registration handler: {e}", exc_info=True)
            return "I encountered an error during registration. Please try again."
            
            if step == 'collect_name':
                # ===== STEP 1: Collect Patient Name =====
                logger.info(f"[ReceptionistFlow] 📝 Collecting patient name")
                
                # Reject filler words (ok, yes, hello, etc.)
                from ..services.patient_lookup_service import PatientLookupService
                if PatientLookupService._is_filler_word(customer_input, self.language):
                    logger.warning(f"[ReceptionistFlow] ⚠️  Rejected filler word: '{customer_input}'")
                    
                    if self.language == 'hi':
                        prompt = "कृपया अपना पूरा नाम बताएं।"
                    elif self.language == 'bn':
                        prompt = "দয়া করে আপনার সম্পূর্ণ নাম বলুন।"
                    else:
                        prompt = "Please tell me your full name."
                    
                    return prompt
                
                # Validate name length (minimum 2 characters)
                if len(customer_input.strip()) < 2:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Name too short: '{customer_input}'")
                    
                    if self.language == 'hi':
                        prompt = "नाम कम से कम दो अक्षर का होना चाहिए। कृपया दोबारा कहें।"
                    elif self.language == 'bn':
                        prompt = "নাম কমপক্ষে দুটি অক্ষর হওয়া উচিত। দয়া করে আবার বলুন।"
                    else:
                        prompt = "The name should be at least 2 characters. Please say it again."
                    
                    return prompt
                
                # ✅ Valid name: Validate and clean before storing
                cleaned_name = customer_input.strip()
                
                # 🔥 FIX: Remove common STT artifacts from names
                name_artifacts = [
                    "that's", "thats", "okay", "ok", "yeah", "yes", "no", "nope",
                    "hello", "hi", "hey", "sure", "right", "okay okay", "um", "uh"
                ]
                
                # Check if transcription is likely a name or just an artifact
                name_lower = cleaned_name.lower()
                if name_lower in name_artifacts:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Input '{cleaned_name}' is likely an artifact, not a name")
                    
                    if self.language == 'hi':
                        prompt = "कृपया अपना नाम स्पष्ट रूप से बताएं।"
                    elif self.language == 'bn':
                        prompt = "দয়া করে আপনার নাম স্পষ্টভাবে বলুন।"
                    else:
                        prompt = "Could you please clearly state your name?"
                    
                    return prompt
                
                # Clean up: Remove trailing punctuation and extra spaces
                cleaned_name = cleaned_name.rstrip('.,!?;:')
                # Capitalize first letter of each word (name format)
                cleaned_name = ' '.join(word.capitalize() for word in cleaned_name.split())
                
                self.patient_name = cleaned_name
                self.patient_registration_step = 'collect_age'
                
                logger.info(f"[ReceptionistFlow] ✅ Name accepted: {self.patient_name}")
                logger.info(f"[ReceptionistFlow] 🔄 Moving to next step: collect_age")
                
                if self.language == 'hi':
                    prompt = f"धन्यवाद {self.patient_name}। अब कृपया अपनी उम्र बताएं।"
                elif self.language == 'bn':
                    prompt = f"ধন্যবাদ {self.patient_name}। এখন আপনার বয়স বলুন।"
                else:
                    prompt = f"Thank you, {self.patient_name}. How old are you?"
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "customer",
                    "text": customer_input
                })
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": prompt
                })
                self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
                
                await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            elif step == 'collect_age':
                # ===== STEP 2: Collect Patient Age =====
                logger.info(f"[ReceptionistFlow] 📋 Collecting patient age")
                
                # Parse and validate age
                age = PatientLookupService.validate_age(customer_input)
                
                if age is None:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Invalid age: '{customer_input}'")
                    
                    if self.language == 'hi':
                        prompt = "कृपया अपनी सही उम्र बताएं।"
                    elif self.language == 'bn':
                        prompt = "দয়া করে আপনার সঠিক বয়স বলুন।"
                    else:
                        prompt = "Please tell me your age in years."
                    
                    return prompt
                
                # ✅ Valid age: Store and move to gender
                self.patient_age = age
                self.patient_registration_step = 'collect_gender'
                
                logger.info(f"[ReceptionistFlow] ✅ Age accepted: {self.patient_age}")
                logger.info(f"[ReceptionistFlow] 🔄 Moving to next step: collect_gender")
                
                if self.language == 'hi':
                    prompt = "धन्यवाद। कृपया अपना लिंग बताएं - पुरुष, महिला, या अन्य।"
                elif self.language == 'bn':
                    prompt = "ধন্যবাদ। দয়া করে আপনার লিঙ্গ বলুন - পুরুষ, মহিলা বা অন্যান্য।"
                else:
                    prompt = "Thank you. What is your gender - male, female, or other?"
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "customer",
                    "text": customer_input
                })
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": prompt
                })
                self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
                
                await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            elif step == 'collect_gender':
                # ===== STEP 3: Collect Patient Gender =====
                logger.info(f"[ReceptionistFlow] 👥 Collecting patient gender")
                
                # Normalize gender
                gender = PatientLookupService.normalize_gender(customer_input, self.language)
                
                if gender is None:
                    logger.warning(f"[ReceptionistFlow] ⚠️  Invalid gender: '{customer_input}'")
                    
                    if self.language == 'hi':
                        prompt = "कृपया पुरुष (M), महिला (F), या अन्य (O) चुनें।"
                    elif self.language == 'bn':
                        prompt = "দয়া করে পুরুষ (M), মহিলা (F), বা অন্যান্য (O) বেছে নিন।"
                    else:
                        prompt = "Please choose male (M), female (F), or other (O)."
                    
                    return prompt
                
                # ✅ Valid gender: All 3 fields collected
                self.patient_gender = gender
                
                logger.info(f"[ReceptionistFlow] ✅ Gender accepted: {self.patient_gender}")
                logger.info(f"[ReceptionistFlow] ✅ ALL PATIENT DATA COLLECTED:")
                logger.info(f"[ReceptionistFlow]    ├─ Name: {self.patient_name}")
                logger.info(f"[ReceptionistFlow]    ├─ Age: {self.patient_age}")
                logger.info(f"[ReceptionistFlow]    ├─ Gender: {self.patient_gender}")
                logger.info(f"[ReceptionistFlow]    └─ Phone: {self.patient_phone}")
                
                # 🔥 SAVE TO DATABASE
                logger.info(f"[ReceptionistFlow] 💾 Creating patient record in database...")
                
                try:
                    success, patient_id, uhid, error = PatientLookupService.create_new_patient(
                        tenant_id=self.tenant_id,
                        caller_number=self.patient_phone,
                        name=self.patient_name,
                        age=self.patient_age,
                        gender=self.patient_gender
                    )
                    
                    if success:
                        logger.info(f"[ReceptionistFlow] ✅ PATIENT CREATED IN DATABASE")
                        logger.info(f"[ReceptionistFlow]    ├─ Patient ID: {patient_id}")
                        logger.info(f"[ReceptionistFlow]    ├─ UHID: {uhid}")
                        logger.info(f"[ReceptionistFlow]    └─ Ready for booking flow")
                        
                        # Update session flags: Registration complete, now verified
                        self.patient_id = patient_id
                        self.patient_verified = True
                        self.pending_patient_registration = False
                        
                        # Acknowledge successful registration and move to booking
                        if self.language == 'hi':
                            prompt = f"धन्यवाद {self.patient_name}। आपकी प्रोफाइल सफलतापूर्वक बनाई गई है। अब आप किस के लिए अपॉइंटमेंट बुक करना चाहते हैं?"
                        elif self.language == 'bn':
                            prompt = f"ধন্যবাদ {self.patient_name}। আপনার প্রোফাইল সফলভাবে তৈরি করা হয়েছে। এখন আপনি কী জন্য অ্যাপয়েন্টমেন্ট বুক করতে চান?"
                        else:
                            prompt = f"Thank you, {self.patient_name}. Your profile has been created successfully. What would you like to book an appointment for?"
                        
                    else:
                        logger.error(f"[ReceptionistFlow] ❌ Failed to create patient: {error}")
                        
                        if self.language == 'hi':
                            prompt = "प्रोफाइल बनाने में त्रुटि हुई। कृपया बाद में पुनः प्रयास करें।"
                        elif self.language == 'bn':
                            prompt = "প্রোফাইল তৈরিতে ত্রুটি ঘটেছে। দয়া করে পরে আবার চেষ্টা করুন।"
                        else:
                            prompt = "There was an error creating your profile. Please try again later."
                        
                        return prompt
                
                except Exception as e:
                    logger.error(f"[ReceptionistFlow] ❌ Exception during patient creation: {e}", exc_info=True)
                    
                    if self.language == 'hi':
                        prompt = "तकनीकी समस्या। कृपया बाद में कॉल करें।"
                    elif self.language == 'bn':
                        prompt = "প্রযুক্তিগত সমস্যা। দয়া করে পরে কল করুন।"
                    else:
                        prompt = "Technical issue. Please call back later."
                    
                    return prompt
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "customer",
                    "text": customer_input
                })
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": prompt
                })
                self.context.full_conversation_text += f"Customer: {customer_input}\nAssistant: {prompt}\n"
                
                await self._synthesize_and_send(prompt, "patient_registration")
                return prompt
            
            else:
                logger.error(f"[ReceptionistFlow] ❌ Unknown registration step: {step}")
                return "I encountered an error. Please try again."
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ Error in patient registration handler: {e}", exc_info=True)
            return "I encountered an error during registration. Please try again."
    
    def _check_and_track_question_repetition(self, current_question: str) -> bool:
        """
        🔥 FIX #8: Check if same question is being asked repeatedly
        
        Returns True if question is new or acceptable repeat, False if excessive repetition
        """
        import hashlib
        
        current_hash = _get_question_hash(current_question)
        
        logger.info(f"[ReceptionistFlow] 🔥 FIX #8: Checking question repetition")
        logger.info(f"[ReceptionistFlow]    ├─ Current question hash: {current_hash}")
        logger.info(f"[ReceptionistFlow]    ├─ Previous question hash: {self.context.last_question_hash}")
        logger.info(f"[ReceptionistFlow]    ├─ Clarification count: {self.context.clarification_count}")
        
        # If this is a different question, reset counters
        if current_hash != self.context.last_question_hash:
            logger.info(f"[ReceptionistFlow]    └─ ✅ Different question, resetting counters")
            self.context.last_question_hash = current_hash
            self.context.clarification_count = 0
            self.context.previous_question = current_question
            return True
        
        # Same question is being asked again
        self.context.clarification_count += 1
        logger.info(f"[ReceptionistFlow]    └─ ⚠️  Same question asked {self.context.clarification_count} times")
        
        # Allow up to 2 repetitions (original + 2 retries = 3 times total)
        # After that, skip to next question or use alternative phrasing
        if self.context.clarification_count > 2:
            logger.warning(f"[ReceptionistFlow] ❌ Question repeated {self.context.clarification_count} times! Skipping repetition")
            return False  # Indicate excessive repetition
        
        return True  # Allow this repetition
    
    def _post_booking_followup_reply(self, caller_text: str) -> Optional[str]:
        """
        Reply for the turn(s) right after a booking confirmation.
        
        - Acknowledgement ("ok", "yes", "thank you", "ठीक है", "हाँ", "धन्यवाद")
            → thank-you + "Is there anything else I can help you with?"
        - Decline ("no", "nothing", "that's all", "नहीं", "बस")
            → goodbye
        - Anything else (a real new query) → None, so the normal flow handles it
        Updates self.context.post_booking_stage.
        """
        import re
        stage = self.context.post_booking_stage
        text = (caller_text or '').lower().strip()
        padded = ' ' + re.sub(r"[^\w\s'\u0900-\u097F\u0980-\u09FF]", ' ', text) + ' '
        words = padded.split()
        
        def has_any(phrases):
            return any(f" {p} " in padded for p in phrases)
        
        decline = ['no', 'nope', 'nothing', 'nothing else', "that's all", 'thats all', 'that is all',
                   'no thanks', 'no thank you', 'not now', 'bye', 'goodbye',
                   'nahi', 'nahin', 'kuch nahi', 'bas', 'bas itna',
                   'नहीं', 'नही', 'कुछ नहीं', 'बस', 'बस इतना', 'और कुछ नहीं', 'बाय',
                   'না', 'কিছু না', 'আর কিছু না', 'বাই']
        ack = ['yes', 'yeah', 'yep', 'ok', 'okay', 'okk', 'fine', 'sure', 'great', 'good', 'done',
               'thanks', 'thank you', 'thankyou', 'got it', 'alright', 'perfect',
               'haan', 'han', 'ha', 'ji', 'theek', 'thik', 'theek hai', 'accha', 'acha', 'shukriya', 'dhanyavad',
               'हाँ', 'हां', 'हा', 'जी', 'जी हाँ', 'ठीक', 'ठीक है', 'अच्छा', 'धन्यवाद', 'शुक्रिया', 'ओके',
               'হ্যাঁ', 'ঠিক আছে', 'ধন্যবাদ', 'আচ্ছা', 'ওকে']
        
        # Long sentences are real queries ("ok, and what is the fasting rule?")
        is_short = len(words) <= 6
        lang = self.language if self.language in ('en', 'hi', 'bn') else 'en'
        
        if is_short and has_any(decline):
            self.context.post_booking_stage = None
            logger.info(f"[ReceptionistFlow] 👋 Post-booking: caller has no further query → goodbye")
            return {
                'en': "Thank you for calling Apollo Healthcare. Take care, have a nice day!",
                'hi': "अपोलो हेल्थकेयर को कॉल करने के लिए धन्यवाद। अपना ख्याल रखें, आपका दिन शुभ हो!",
                'bn': "অ্যাপোলো হেলথকেয়ারে কল করার জন্য ধন্যবাদ। ভালো থাকবেন, আপনার দিন শুভ হোক!",
            }[lang]
        
        if is_short and has_any(ack):
            if stage == 'confirmed':
                self.context.post_booking_stage = 'asked_more'
                logger.info(f"[ReceptionistFlow] 🙏 Post-booking: acknowledgement → thank-you + follow-up question")
                return {
                    'en': "Thank you! Your booking is confirmed. Is there anything else I can help you with?",
                    'hi': "धन्यवाद! आपकी बुकिंग कन्फर्म हो गई है। क्या मैं आपकी किसी और चीज़ में मदद कर सकता हूँ?",
                    'bn': "ধন্যবাদ! আপনার বুকিং নিশ্চিত হয়েছে। আমি কি আপনাকে আর কিছুতে সাহায্য করতে পারি?",
                }[lang]
            # "yes" to "anything else?" → invite the next query
            self.context.post_booking_stage = None
            logger.info(f"[ReceptionistFlow] 💬 Post-booking: caller has another query → inviting it")
            return {
                'en': "Sure, please tell me how I can help you.",
                'hi': "जी ज़रूर, बताइए मैं आपकी क्या मदद कर सकता हूँ?",
                'bn': "অবশ্যই, বলুন আমি কীভাবে সাহায্য করতে পারি?",
            }[lang]
        
        # A real new query (test info, another booking, ...) → normal flow
        self.context.post_booking_stage = None
        return None
    
    async def _detect_booking_intent(self, caller_text: str, conversation_history: list = None) -> bool:
        """Detect if caller wants to book
        
        🔥 PHASE 13 FIX: Use conversation history context for follow-up queries
        When caller says "कल क्लियर नहीं" after booking was initiated, recognize it as booking-related
        
        🔥 Multiple detection layers:
        1. Check if booking already in progress (from conversation history)
        2. LLM tool call detection (book_appointment, book_service)
        3. MultilingualIntentEngine.detect_intent()
        4. Keyword matching (fallback)
        
        CRITICAL: "What packages do you have?" is INFORMATION, not BOOKING
        Only trigger booking if caller explicitly says "book", "schedule", "want", "need"
        OR if booking is already in progress from conversation history
        """
        try:
            from ..services.multilingual_intent_engine import MultilingualIntentEngine, PrimaryIntent
            
            logger.info(f"[ReceptionistFlow] 🔍 Detecting booking intent for: '{caller_text[:80]}'")
            
            # 🔥 PHASE 13 FIX: Check conversation history for booking context
            if conversation_history is None:
                conversation_history = self.context.conversation_history if hasattr(self, 'context') else []
            
            # Look back through conversation to see if booking was already initiated
            is_booking_in_progress = False
            # 🔥 FIX: Only trust history when a booking flow actually exists for this call.
            # Answering a general enquiry ("OPD का समय सुबह 9 बजे है") contains 'समय'/'time',
            # which previously marked the NEXT enquiry as booking and opened a booking
            # session → general enquiry calls were saved to bookings table + Sheet.
            if conversation_history and len(conversation_history) > 0 and getattr(self, 'booking_manager', None):
                # Check last 5 turns for booking context
                recent_turns = conversation_history[-10:] if len(conversation_history) > 10 else conversation_history
                
                for turn in recent_turns:
                    turn_text = turn.get('text', '').lower() if isinstance(turn, dict) else str(turn).lower()
                    turn_speaker = turn.get('speaker', '').lower() if isinstance(turn, dict) else ''
                    
                    # If assistant asked about booking dates/times/slots, we're in booking flow
                    booking_context_keywords = [
                        'किस तारीख', 'कौन सी तारीख', 'किस दिन',  # Hindi: which date
                        'कितने बजे', 'किस समय', 'कौन सा समय',  # Hindi: what time
                        'स्लॉट', 'slot', 'समय', 'तारीख', 'date', 'time',  # Time/date keywords
                        'confirm booking', 'बुकिंग कन्फर्म', 'confirm करें', 'कन्फर्म'  # Confirmation
                    ]
                    
                    if turn_speaker == 'assistant' and any(kw in turn_text for kw in booking_context_keywords):
                        is_booking_in_progress = True
                        logger.info(f"[ReceptionistFlow]    Layer 1: Booking context detected in conversation history")
                        break
            
            if is_booking_in_progress:
                logger.info(f"[ReceptionistFlow]    ✅ Booking already in progress - treating follow-up as booking query")
                return True
            
            # Layer 2: Check for EXPLICIT booking verbs (not just nouns)
            # Must have verb + noun, not just noun
            explicit_booking_verbs_en = ['book', 'booking', 'schedule', 'want to', 'like to', 'need to', 'can i', 'can you', 'could you', 'would you', 'appointment']
            explicit_booking_verbs_hi = ['बुक', 'करना', 'चाहता', 'चाहती', 'चाहते', 'दीजिए', 'करिए', 'क्रिया', 'करन्', 'crna', 'अपॉइंटमेंट', 'अपोइंटमेंट', 'दिखाना', 'मिलना']
            explicit_booking_verbs_bn = ['বুক', 'করতে', 'চাই', 'দিন', 'পারবেন', 'অ্যাপয়েন্টমেন্ট']
            
            text_lower = caller_text.lower()
            has_explicit_booking_verb = any(verb in text_lower for verb in explicit_booking_verbs_en)
            
            if self.language == 'hi':
                has_explicit_booking_verb = has_explicit_booking_verb or any(verb in caller_text for verb in explicit_booking_verbs_hi)
            elif self.language == 'bn':
                has_explicit_booking_verb = has_explicit_booking_verb or any(verb in caller_text for verb in explicit_booking_verbs_bn)
            
            if not has_explicit_booking_verb:
                logger.info(f"[ReceptionistFlow] ❌ No explicit booking verb detected - treating as INFORMATION query")
                logger.info(f"[ReceptionistFlow]    Text: '{caller_text[:80]}...'")
                return False
            
            logger.info(f"[ReceptionistFlow]    Layer 2: Explicit booking verb detected")
            
            # Layer 3: MultilingualIntentEngine detection (only if verb found)
            result = MultilingualIntentEngine.detect_intent(caller_text, language=self.language)
            logger.info(f"[ReceptionistFlow]    Layer 3: Intent={result.primary_intent.value if result.primary_intent else 'None'}, Confidence={result.confidence:.2f}")
            
            if result.confidence >= 0.65 and result.primary_intent == PrimaryIntent.BOOKING_REQUEST:
                logger.info(f"[ReceptionistFlow] ✅ Booking intent confirmed (confidence: {result.confidence:.2f})")
                return True
            
            logger.info(f"[ReceptionistFlow] ❌ No booking intent detected")
            return False
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error detecting booking intent: {e}", exc_info=True)
            return False
    
    async def _generate_contextual_response(self, customer_input: str) -> Optional[str]:
        """Generate natural response based on conversation state
        
        Routes to appropriate data sources:
        - PACKAGE_QUERY: Package table + PackageItem + Vector DB
        - TEST_QUERY: Test table + TestAlias + Vector DB
        - BOOKING_QUERY: All above + Slot + Vector DB for FAQ
        
        Args:
            customer_input: Customer's question
            language: Language code (en/hi/bn)
            query_type: "package", "test", "booking", "general"
        
        Returns:
            Dict with enhanced_context, relevant_data, tools_to_use
        """
        from ..vector_db import VectorDatabase
        from src.models import Test, Package, PackageItem, Slot
        from src.app import app
        from datetime import datetime, timedelta
        
        context_data = {
            "enhanced_context": "",
            "relevant_data": {},
            "recommended_tools": []
        }
        
        with app.app_context():
            try:
                tenant_id = self.tenant_id or 1
                
                # 🔥 ROUTE 1: PACKAGE INQUIRY
                if query_type == "package":
                    logger.info(f"[ReceptionistFlow] 📦 Building context for PACKAGE query")
                    
                    # 1. Vector DB search for similar services/packages (including Excel data)
                    vector_results = VectorDatabase.search_services(customer_input, language, n_results=3)
                    logger.info(f"[ReceptionistFlow] 🔍 VECTOR_DB_SEARCH: Packages/Services")
                    logger.info(f"[ReceptionistFlow]    ├─ Query: '{customer_input}' (language={language})")
                    logger.info(f"[ReceptionistFlow]    ├─ Found: {len(vector_results)} similar packages")
                    for idx, result in enumerate(vector_results[:3], 1):
                        logger.info(f"[ReceptionistFlow]    │  {idx}. {result.get('name', 'Unknown')} (score={result.get('score', 'N/A')}, source={result.get('source', 'unknown')})")
                    logger.info(f"[ReceptionistFlow]    └─ Vector DB search complete")
                    
                    # 2. Fetch full package details from MySQL
                    packages_context = []
                    for result in vector_results:
                        package_code = result.get('package_code') or result.get('code')
                        package = Package.query.filter_by(
                            tenant_id=tenant_id,
                            code=package_code
                        ).first()
                        
                        if package:
                            # Get items in this package (JOIN with tests)
                            package_items = db.session.query(Test).join(
                                PackageItem, PackageItem.test_id == Test.id
                            ).filter(
                                PackageItem.package_id == package.id
                            ).all()
                            
                            lang_key = 'name_' + language if language in ['en', 'hi', 'bn'] else 'name_en'
                            desc_key = 'description_' + language if language in ['en', 'hi', 'bn'] else 'description_en'
                            
                            packages_context.append({
                                "name": getattr(package, lang_key) or package.name_en,
                                "description": getattr(package, desc_key) or package.description_en,
                                "price": float(package.price),
                                "tests_included": [getattr(t, lang_key, t.name_en) for t in package_items],
                                "test_count": len(package_items),
                            })
                    
                    # Build package context string
                    package_text = "📦 AVAILABLE PACKAGES:\n"
                    for pkg in packages_context:
                        package_text += f"- {pkg['name']} (₹{pkg['price']}): {pkg['test_count']} tests\n"
                        package_text += f"  Includes: {', '.join(pkg['tests_included'][:3])}{'...' if len(pkg['tests_included']) > 3 else ''}\n"
                    
                    context_data["enhanced_context"] = package_text
                    context_data["relevant_data"]["packages"] = packages_context
                    context_data["recommended_tools"] = ["search_similar_packages", "get_package_info", "get_package_items"]
                
                # 🔥 ROUTE 2: TEST INQUIRY
                elif query_type == "test":
                    logger.info(f"[ReceptionistFlow] 🧪 Building context for TEST query")
                    
                    # 1. Vector DB search for similar tests (including Excel data)
                    vector_results = VectorDatabase.search_tests(customer_input, language, n_results=5)
                    logger.info(f"[ReceptionistFlow] 🔍 VECTOR_DB_SEARCH: Blood Tests")
                    logger.info(f"[ReceptionistFlow]    ├─ Query: '{customer_input}' (language={language})")
                    logger.info(f"[ReceptionistFlow]    ├─ Found: {len(vector_results)} similar tests")
                    for idx, result in enumerate(vector_results[:5], 1):
                        logger.info(f"[ReceptionistFlow]    │  {idx}. {result.get('name', 'Unknown')} (score={result.get('score', 'N/A')}, source={result.get('source', 'unknown')})")
                    logger.info(f"[ReceptionistFlow]    └─ Vector DB search complete")
                    
                    # 2. Fetch full test details from MySQL
                    tests_context = []
                    for result in vector_results:
                        test_code = result.get('test_code') or result.get('code')
                        test = Test.query.filter_by(
                            tenant_id=tenant_id,
                            code=test_code
                        ).first()
                        
                        if test:
                            lang_key = 'name_' + language if language in ['en', 'hi', 'bn'] else 'name_en'
                            prep_key = 'prep_' + language if language in ['en', 'hi', 'bn'] else 'prep_en'
                            
                            prep_text = getattr(test, prep_key) or getattr(test, 'prep_en', '')
                            
                            tests_context.append({
                                "code": test.code,
                                "name": getattr(test, lang_key) or test.name_en,
                                "price": float(test.price),
                                "fasting_required": test.fasting_hours > 0,
                                "fasting_hours": test.fasting_hours,
                                "preparation": prep_text,
                                "home_collection": test.home_ok,
                            })
                    
                    # Build test context string
                    test_text = "🧪 AVAILABLE TESTS:\n"
                    for t in tests_context:
                        fasting_note = f" (Fasting: {t['fasting_hours']}h)" if t['fasting_required'] else " (No fasting)"
                        test_text += f"- {t['name']}{fasting_note}: ₹{t['price']}\n"
                    
                    # Add FAQ context for preparation
                    faq_results = VectorDatabase.search_faq(customer_input, language, n_results=2)
                    logger.info(f"[ReceptionistFlow] 🔍 VECTOR_DB_SEARCH: FAQs (Test context)")
                    logger.info(f"[ReceptionistFlow]    ├─ Query: '{customer_input}' (language={language})")
                    logger.info(f"[ReceptionistFlow]    ├─ Found: {len(faq_results)} relevant FAQs")
                    if faq_results:
                        test_text += "\n❓ PREPARATION INFO:\n"
                        for faq in faq_results:
                            test_text += f"- {faq.get('answer', '')[:100]}...\n"
                    
                    context_data["enhanced_context"] = test_text
                    context_data["relevant_data"]["tests"] = tests_context
                    context_data["recommended_tools"] = ["search_similar_tests", "get_test_price", "search_faq", "get_related_tests"]
                
                # 🔥 ROUTE 3: BOOKING QUERY
                elif query_type == "booking":
                    logger.info(f"[ReceptionistFlow] 📅 Building context for BOOKING query")
                    
                    # Combine test + package + slot information
                    # Get tests
                    test_results = VectorDatabase.search_tests(customer_input, language, n_results=3)
                    # Get packages/services
                    package_results = VectorDatabase.search_services(customer_input, language, n_results=3)
                    
                    # Get available slots for next 7 days
                    today = datetime.now().date()
                    slots_context = "📅 AVAILABLE SLOTS:\n"
                    
                    for day_offset in range(7):
                        slot_date = today + timedelta(days=day_offset)
                        available_slots = Slot.query.filter(
                            Slot.tenant_id == tenant_id,
                            Slot.slot_date == slot_date,
                            Slot.active == True
                        ).all()
                        
                        if available_slots:
                            day_name = slot_date.strftime('%A')
                            slots_context += f"- {day_name} ({slot_date}): "
                            times = [s.slot_time.strftime('%H:%M') for s in available_slots if s.available_count > s.booked_count]
                            slots_context += f"{', '.join(times[:3])}\n"
                    
                    context_data["enhanced_context"] = slots_context
                    context_data["relevant_data"]["available_slots"] = slots_context
                    context_data["recommended_tools"] = ["search_similar_tests", "search_similar_packages", "check_availability", "book_test"]
                
                # 🔥 ROUTE 4: COMPREHENSIVE INQUIRY (All data sources)
                elif query_type == "comprehensive":
                    logger.info(f"[ReceptionistFlow] 🔍 Building context for COMPREHENSIVE query (all data)")
                    
                    # Search ALL data sources: tests, packages, and FAQ
                    # This ensures we provide complete healthcare information for any query
                    
                    # 1. Search tests
                    test_results = VectorDatabase.search_tests(customer_input, language, n_results=5)
                    logger.info(f"[ReceptionistFlow]    ├─ Vector DB found {len(test_results)} similar tests")
                    
                    # 2. Search packages/services
                    package_results = VectorDatabase.search_services(customer_input, language, n_results=5)
                    logger.info(f"[ReceptionistFlow]    ├─ Vector DB found {len(package_results)} similar packages")
                    
                    # 3. Search FAQ for general information
                    faq_results = VectorDatabase.search_faq(customer_input, language, n_results=3)
                    logger.info(f"[ReceptionistFlow]    └─ Vector DB found {len(faq_results)} relevant FAQs")
                    
                    # Build comprehensive context from ALL sources
                    comprehensive_context = ""
                    
                    # Add tests to context
                    if test_results:
                        comprehensive_context += "🧪 AVAILABLE TESTS:\n"
                        for test in test_results[:5]:
                            test_name = test.get('name', '')
                            test_desc = test.get('description', '')
                            test_price = test.get('price', '')
                            if test_name:
                                comprehensive_context += f"- {test_name}"
                                if test_price:
                                    comprehensive_context += f" (₹{test_price})"
                                if test_desc:
                                    comprehensive_context += f": {test_desc[:100]}"
                                comprehensive_context += "\n"
                    
                    # Add packages to context
                    if package_results:
                        comprehensive_context += "\n📦 AVAILABLE HEALTH PACKAGES:\n"
                        for pkg in package_results[:5]:
                            pkg_name = pkg.get('name', '')
                            pkg_desc = pkg.get('description', '')
                            pkg_price = pkg.get('price', '')
                            if pkg_name:
                                comprehensive_context += f"- {pkg_name}"
                                if pkg_price:
                                    comprehensive_context += f" (₹{pkg_price})"
                                if pkg_desc:
                                    comprehensive_context += f": {pkg_desc[:100]}"
                                comprehensive_context += "\n"
                    
                    # Add FAQ to context
                    if faq_results:
                        comprehensive_context += "\nℹ️ RELEVANT INFORMATION:\n"
                        for faq in faq_results[:3]:
                            faq_answer = faq.get('answer', '')
                            if faq_answer:
                                comprehensive_context += f"- {faq_answer[:150]}...\n"
                    
                    context_data["enhanced_context"] = comprehensive_context
                    context_data["relevant_data"]["tests"] = test_results
                    context_data["relevant_data"]["packages"] = package_results
                    context_data["relevant_data"]["faq"] = faq_results
                    context_data["recommended_tools"] = ["search_similar_tests", "search_similar_packages", "search_faq"]
                
                # 🔥 ROUTE 5: GENERAL INQUIRY (Fallback to FAQ only)
                else:
                    logger.info(f"[ReceptionistFlow] ℹ️ Building context for GENERAL query")
                    
                    # Search FAQ for general information
                    faq_results = VectorDatabase.search_faq(customer_input, language, n_results=3)
                    
                    if faq_results:
                        faq_text = "ℹ️ INFORMATION:\n"
                        for faq in faq_results:
                            faq_text += f"- {faq.get('answer', '')}\n\n"
                        context_data["enhanced_context"] = faq_text
                    
                    context_data["recommended_tools"] = ["search_faq", "search_similar_tests", "search_similar_packages"]
                
                logger.info(f"[ReceptionistFlow]    └─ Context built successfully: {len(context_data['relevant_data'])} data items")
                
            except Exception as e:
                logger.error(f"[ReceptionistFlow] Error building context: {e}", exc_info=True)
        
        return context_data
    
    async def _generate_contextual_response(self, customer_input: str, enhanced_prompt: Optional[str] = None, routing_ctx: Optional[Dict] = None) -> Optional[str]:
        """
        🔥 ENHANCED: Generate natural response with database context
        
        🔥 FIXED: Use enhanced_prompt if provided (from query-specific data)
        Otherwise fall back to vector DB search for context
        
        Args:
            customer_input: Customer's question
            enhanced_prompt: Optional pre-built prompt with database context
            routing_ctx: Optional routing context with flags like skip_acknowledgment
        
        Returns natural LLM response based on real healthcare data.
        """
        try:
            import json
            import redis
            
            # 🔥 IMPORT LLM MANAGER
            from ..llm.orchestrator import ConversationManager
            from ..models import CallLog
            from ..app import app
            from ..config import REDIS_HOST, REDIS_PORT
            
            # 🔥 FIX: Create Flask app context for database access
            # This is needed because we're in an async context outside of normal request handling
            with app.app_context():
                # Get tenant_id from call log
                call_log = CallLog.query.filter_by(call_id=self.call_id).first()
                if not call_log:
                    logger.error(f"[ReceptionistFlow] ❌ Call log not found for {self.call_id}")
                    return "I'm having trouble processing that. Can you repeat?"
                
                tenant_id = call_log.tenant_id
            
                # 🔥 CRITICAL FIX: Retrieve conversation history from Redis for multi-turn awareness
                # This enables the bot to remember previous turns and respond contextually
                try:
                    from urllib.parse import quote_plus
                    
                    # Build Redis connection with proper password encoding
                    redis_password = os.getenv('REDIS_PASSWORD', None)
                    if redis_password:
                        encoded_password = quote_plus(str(redis_password))
                        redis_url = f"redis://:{encoded_password}@{REDIS_HOST}:{REDIS_PORT}/{os.getenv('REDIS_DB', 0)}"
                        redis_client = redis.Redis.from_url(redis_url, decode_responses=True)
                    else:
                        redis_client = redis.Redis(
                            host=REDIS_HOST, 
                            port=REDIS_PORT, 
                            decode_responses=True
                        )
                    
                    call_state = redis_client.hgetall(f"call:{self.call_id}")
                    
                    # Get conversation history from Redis
                    conversation_history_json = call_state.get('conversation_history', '[]')
                    conversation_history = json.loads(conversation_history_json)
                    
                    logger.info(f"[ReceptionistFlow] 📋 Retrieved conversation history from Redis: {len(conversation_history)} previous messages")
                    
                except Exception as redis_error:
                    logger.warning(f"[ReceptionistFlow] ⚠️ Could not retrieve conversation history from Redis: {redis_error}")
                    conversation_history = []
                
                # 🔥 FIXED: Use enhanced_prompt if provided (priority), otherwise search vector DB
                system_prompt = enhanced_prompt if enhanced_prompt else None
                
                if not system_prompt:
                    logger.info(f"[ReceptionistFlow] 🔍 No enhanced prompt provided, searching Vector DB for context...")
                    
                    try:
                        from src.vector_db import VectorDatabase
                        
                        # Perform semantic search for context
                        search_results = {
                            'tests': [],
                            'packages': [],
                            'faq': [],
                        }
                        
                        # Search for relevant tests
                        try:
                            similar_tests = VectorDatabase.search_tests(customer_input, language=self.language, n_results=3)
                            if similar_tests:
                                search_results['tests'] = similar_tests
                                logger.info(f"[ReceptionistFlow]    ✅ Found {len(similar_tests)} relevant tests")
                        except Exception as test_search_error:
                            logger.debug(f"[ReceptionistFlow]    ⚠️ Test search failed: {test_search_error}")
                        
                        # Search for relevant packages
                        try:
                            similar_packages = VectorDatabase.search_services(customer_input, language=self.language, n_results=3)
                            if similar_packages:
                                search_results['packages'] = similar_packages
                                logger.info(f"[ReceptionistFlow]    ✅ Found {len(similar_packages)} relevant packages")
                        except Exception as pkg_search_error:
                            logger.debug(f"[ReceptionistFlow]    ⚠️ Package search failed: {pkg_search_error}")
                        
                        # Search for FAQ answers
                        try:
                            faq_results = VectorDatabase.search_faq(customer_input, language=self.language, n_results=2)
                            if faq_results:
                                search_results['faq'] = faq_results
                                logger.info(f"[ReceptionistFlow]    ✅ Found {len(faq_results)} FAQ matches")
                        except Exception as faq_search_error:
                            logger.debug(f"[ReceptionistFlow]    ⚠️ FAQ search failed: {faq_search_error}")
                    
                    except Exception as vector_db_error:
                        logger.warning(f"[ReceptionistFlow]    ⚠️ Vector DB search failed: {vector_db_error}")
                        search_results = {'tests': [], 'packages': [], 'faq': []}
                    
                    # 🔥 BUILD SYSTEM PROMPT WITH VECTOR DB CONTEXT
                    vector_db_context = ""
                    if search_results['tests']:
                        vector_db_context += "\n📋 AVAILABLE TESTS:\n"
                        for test in search_results['tests'][:3]:
                            test_name = test.get('name', '')
                            test_desc = test.get('description', '')
                            vector_db_context += f"- {test_name}: {test_desc}\n"
                    
                    if search_results['packages']:
                        vector_db_context += "\n📦 AVAILABLE SERVICES:\n"
                        for pkg in search_results['packages'][:3]:
                            pkg_name = pkg.get('name', '')
                            pkg_desc = pkg.get('description', '')
                            vector_db_context += f"- {pkg_name}: {pkg_desc}\n"
                    
                    if search_results['faq']:
                        vector_db_context += "\n❓ RELEVANT INFORMATION:\n"
                        for faq in search_results['faq'][:2]:
                            faq_text = faq.get('answer', '')
                            vector_db_context += f"- {faq_text[:150]}...\n"
                    
                    system_prompt = f"""[HEALTHCARE CONTEXT]
{vector_db_context}

Respond naturally to: {customer_input}
Keep responses SHORT (2-3 sentences max).
Use real data provided above. Never make up information."""
                
                logger.info(f"[ReceptionistFlow] 🤖 Calling LLM with:")
                logger.info(f"[ReceptionistFlow]    ├─ Tenant ID: {tenant_id}")
                logger.info(f"[ReceptionistFlow]    ├─ Language: {self.language}")
                logger.info(f"[ReceptionistFlow]    ├─ Customer input: '{customer_input[:60]}'...")
                logger.info(f"[ReceptionistFlow]    ├─ System prompt length: {len(system_prompt) if system_prompt else 0} chars")
                logger.info(f"[ReceptionistFlow]    └─ Conversation history: {len(conversation_history)} messages")
                
                # 🔥 Build LLM conversation history
                enhanced_history = []
                if system_prompt and not enhanced_prompt:
                    # Add system context as a user message if using Vector DB fallback
                    enhanced_history.append({
                        "role": "system",
                        "content": system_prompt
                    })
                    enhanced_history.extend(conversation_history)
                else:
                    # If enhanced_prompt provided, use it; otherwise use system_prompt
                    # Both are valid system prompts with different data sources
                    if system_prompt:
                        enhanced_history.append({
                            "role": "system",
                            "content": system_prompt
                        })
                    enhanced_history.extend(conversation_history)
                
                # 🔥 CALL LLM WITH SYSTEM PROMPT INTEGRATION
                # Pass routing context to skip acknowledgments for natural queries
                # Use enhanced_prompt if provided (priority), otherwise use system_prompt
                final_system_prompt = enhanced_prompt if enhanced_prompt else system_prompt
                
                ai_response = ConversationManager.process_message(
                    call_id=self.call_id,
                    tenant_id=tenant_id,
                    language=self.language,
                    caller_text=customer_input,
                    conversation_history=enhanced_history,
                    system_prompt=final_system_prompt if final_system_prompt else None,
                    routing_context=routing_ctx if routing_ctx else None,
                )
                
                # 🔥 Handle structured response with original + processed text
                if isinstance(ai_response, dict):
                    tts_text = ai_response.get('tts_text', ai_response.get('display_text', ''))
                    updated_history = ai_response.get('conversation_history', enhanced_history)
                    
                    logger.info(f"[ReceptionistFlow] ✅ LLM Response Generated")
                    logger.info(f"[ReceptionistFlow]    Language: {self.language}")
                    logger.info(f"[ReceptionistFlow]    TTS text: '{tts_text[:60]}...'")
                else:
                    # Fallback for old-style string responses
                    tts_text = ai_response
                    updated_history = enhanced_history
                
                logger.info(f"[ReceptionistFlow]    Updated history: {len(updated_history)} messages")
                
                # 🔥 Save updated conversation history back to Redis
                try:
                    redis_client = redis.Redis(
                        host=REDIS_HOST, 
                        port=REDIS_PORT, 
                        password=os.getenv('REDIS_PASSWORD', None),
                        decode_responses=True
                    )
                    redis_client.hset(
                        f"call:{self.call_id}",
                        mapping={
                            'conversation_history': json.dumps(updated_history),
                            'last_update': str(datetime.now()),
                        }
                    )
                    logger.info(f"[ReceptionistFlow] ✅ Saved conversation history to Redis")
                except Exception as redis_save_error:
                    logger.error(f"[ReceptionistFlow] ❌ Could not save to Redis: {redis_save_error}")
                
                # 🔥 Return TTS text for synthesis
                return tts_text
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ LLM processing error: {e}", exc_info=True)
            
            # 🔥 HEALTHCARE-AWARE FALLBACK: If error occurs on healthcare query, try to help anyway
            # Detect if the original query was healthcare-related
            healthcare_keywords = [
                'blood', 'test', 'package', 'health', 'checkup', 'diagnostic', 'lab', 'pathology',
                'appointment', 'booking', 'collection', 'fasting', 'report', 'usg', 'scan', 'xray',
                'consultation', 'doctor', 'clinic', 'hospital', 'medical', 'disease', 'symptom',
                'treatment', 'medicine', 'prescription', 'vaccine', 'injection', 'procedure',
                'surgery', 'therapy', 'wellness', 'fitness', 'diet', 'nutrition', 'covid'
            ]
            
            is_healthcare_query = any(keyword.lower() in customer_input.lower() for keyword in healthcare_keywords)
            
            if is_healthcare_query:
                # Try semantic search as healthcare-aware fallback
                try:
                    from ..llm.orchestrator import SemanticSearchEngine
                    
                    logger.info(f"[ReceptionistFlow] 🔍 Healthcare query error - trying semantic search...")
                    
                    # Search for similar tests/packages
                    similar_tests = SemanticSearchEngine.search_similar_tests(customer_input, self.language, n_results=1)
                    similar_packages = SemanticSearchEngine.search_similar_packages(customer_input, self.language, n_results=1)
                    
                    if similar_tests or similar_packages:
                        # Build healthcare-aware response from semantic search results
                        response = ""
                        if self.language == 'hi':
                            response = "समझा। आप "
                            if similar_tests:
                                test_name = similar_tests[0].get('name', 'एक स्वास्थ्य परीक्षण')
                                response += f"{test_name} के बारे में पूछ रहे हैं। "
                            if similar_packages:
                                package_name = similar_packages[0].get('name', 'एक स्वास्थ्य पैकेज')
                                response += f"हमारे पास {package_name} उपलब्ध है। "
                            response += "क्या आप और विवरण जानना चाहेंगे या बुकिंग आगे बढ़ाना चाहेंगे?"
                        elif self.language == 'bn':
                            response = "বুঝেছি। আপনি "
                            if similar_tests:
                                test_name = similar_tests[0].get('name', 'একটি স্বাস্থ্য পরীক্ষা')
                                response += f"{test_name} সম্পর্কে জিজ্ঞাসা করছেন। "
                            if similar_packages:
                                package_name = similar_packages[0].get('name', 'একটি স্বাস্থ্য প্যাকেজ')
                                response += f"আমাদের কাছে {package_name} পাওয়া যায়। "
                            response += "আপনি আরও বিবরণ জানতে চান বা বুকিং এগিয়ে নিতে চান?"
                        else:
                            response = "I understood you're interested in "
                            if similar_tests:
                                test_name = similar_tests[0].get('name', 'a health test')
                                response += f"{test_name}. "
                            if similar_packages:
                                package_name = similar_packages[0].get('name', 'a health package')
                                response += f"We have {package_name} available. "
                            response += "Would you like to know more details or proceed with booking?"
                        
                        logger.info(f"[ReceptionistFlow] ✅ Healthcare fallback response: '{response[:60]}...'")
                        return response
                except Exception as search_error:
                    logger.warning(f"[ReceptionistFlow] ⚠️ Semantic search also failed: {search_error}")
                
                # Last resort: Generic healthcare response
                if self.language == 'hi':
                    fallback = "माफ कीजिए, मुझे समझने में कठिनाई हो रही है। क्या आप अपनी क्वेरी फिर से बता सकते हैं?"
                elif self.language == 'bn':
                    fallback = "দুঃখিত, আমি বুঝতে পারছি না। আপনি আপনার প্রশ্ন আবার বলতে পারেন কি?"
                else:
                    fallback = "I didn't quite understand that healthcare query. Could you please rephrase?"
            else:
                # Non-healthcare query fallback
                if self.language == 'hi':
                    fallback = "माफ कीजिए, मुझे समझने में कठिनाई हो रही है। कृपया दोबारा कोशिश करें।"
                elif self.language == 'bn':
                    fallback = "দুঃখিত, আমি বুঝতে পারছি না। দয়া করে আবার চেষ্টা করুন।"
                else:
                    fallback = "I didn't quite understand that. Could you please rephrase?"
            
            logger.info(f"[ReceptionistFlow] Using fallback: '{fallback}'")
            return fallback

    def _get_opening_prompt(self) -> str:
        """Get natural opening prompt"""
        prompts = self.flow_config['opening_prompts']
        return random.choice(prompts)
    
    def _generate_booking_summary(self) -> str:
        """Generate booking confirmation summary"""
        summary = f"Name: {self.context.customer_name}, "
        if self.context.selected_package:
            summary += f"Package: {self.context.selected_package}, "
        if self.context.appointment_date:
            summary += f"Date: {self.context.appointment_date}, "
        if self.context.preferred_location:
            summary += f"Location: {self.context.preferred_location}, "
        return summary
    
    async def _generate_contextual_response(self, customer_input: str) -> Optional[str]:
        """Generate natural response based on conversation state
        
        Returns the most appropriate response without delays.
        """
        try:
            from ..llm.orchestrator import ConversationManager
            from ..models import CallLog
            from ..app import app
            
            with app.app_context():
                # Get tenant_id from call log
                call_log = CallLog.query.filter_by(call_id=self.call_id).first()
                if not call_log:
                    logger.error(f"[ReceptionistFlow] ❌ Call log not found for {self.call_id}")
                    return "I'm having trouble processing that. Can you repeat?"
                
                tenant_id = call_log.tenant_id
                
                # Build conversation history from context
                conversation_history = []
                
            # 🔥 LATENCY/SMOOTHNESS: process_message is synchronous (blocking OpenAI HTTP calls).
            # Running it on the event loop froze RTP/STT for every call during the LLM time.
            # Run it in a worker thread with its own Flask app context.
            def _run_llm():
                with app.app_context():
                    return ConversationManager.process_message(
                        call_id=self.call_id,
                        tenant_id=tenant_id,
                        language=self.language,
                        caller_text=customer_input,
                        conversation_history=conversation_history
                    )
            
            llm_start = time.perf_counter()
            result = await asyncio.to_thread(_run_llm)
            llm_wall_ms = int((time.perf_counter() - llm_start) * 1000)
            
            # 🔥 FIX: Handle new dictionary return format
            if isinstance(result, dict):
                ai_response = result.get('tts_text') or result.get('display_text', '')
                timings = result.get('timings') or {}
            else:
                # Fallback for old tuple format
                ai_response, _ = result
                timings = {}
            timings.setdefault('llm_wall_ms', llm_wall_ms)
            self._last_llm_timings = timings
            
            logger.info(f"[ReceptionistFlow] 🤖 LLM Response: '{(ai_response or '')[:60]}...'")
            logger.info(f"[ReceptionistFlow] ⏱️  LATENCY BREAKDOWN: RAG={timings.get('rag_ms', 0)}ms | "
                        f"LLM1={timings.get('llm1_ms', 0)}ms | tool={timings.get('tool_ms', 0)}ms | "
                        f"LLM2={timings.get('llm2_ms', 0)}ms | wall={llm_wall_ms}ms")
            
            return ai_response
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ LLM processing error: {e}", exc_info=True)
            fallback = "I didn't quite understand that. Could you please rephrase?"
            logger.info(f"[ReceptionistFlow] Using fallback: '{fallback}'")
            return fallback
    
    async def _synthesize_and_send(self, text: str, purpose: str = "response"):
        """Synthesize text to speech and send to caller with proper audio gating
        
        🔥 PHASE 8: Complete integration of audio gating and response lifecycle tracking
        - Each response gets unique response_id (UUID) and ResponseMetadata instance
        - Tracks status: NOT_STARTED → SYNTHESIZING → SYNTHESIS_COMPLETE → SENT → PLAYED
        - Prevents duplicate transmission (RuntimeError if attempted)
        - Proper audio gating: disabled BEFORE synthesis, re-enabled AFTER playback verified
        - Uses AudioGatingContext manager to ensure audio always re-enabled on error
        
        🔥 FIX #5: Add TTS latency tracking for TTFB (time to first RTP byte)
        🔥 CRITICAL: Strip SSML tags before TTS (Sarvam API does not support SSML markup)
        """
        # Counts spoken replies so callers can detect a prompt that was returned but never spoken
        self._tts_send_count = getattr(self, '_tts_send_count', 0) + 1
        import re
        import uuid
        import time
        from ..core.audio_input_gater import get_or_create_audio_gater, AudioGatingContext
        from ..core.response_metadata import ResponseMetadata, ResponseSynthesisState
        from ..services.response_pipeline_logger import get_response_pipeline_logger, ResponsePipelineStage
        
        # 🔥 FIX #5: TTS timing markers
        tts_start_ms = int(time.time() * 1000)
        
        # 🔥 NEW: Strip SSML tags before sending to TTS
        # Sarvam API does not support SSML; it should receive clean text only
        # Remove all XML tags: <speak>, <amazon:domain>, <prosody>, </speak>, etc.
        clean_text = re.sub(r'<[^>]+>', '', text).strip()
        
        if clean_text != text:
            logger.info(f"[ReceptionistFlow] 🧹 Stripped SSML tags from response")
            logger.info(f"[ReceptionistFlow]    Original: {text[:80]}...")
            logger.info(f"[ReceptionistFlow]    Clean: {clean_text[:80]}...")
            text = clean_text
        
        # Speak clock times naturally: "16:00" / "16:00 pm" / "sixteen hundred hours" → "4 PM"
        try:
            from ..services.booking_context_manager import BookingContextManager
            spoken_text = BookingContextManager.format_times_for_speech(text, self.language)
            if spoken_text != text:
                logger.info(f"[ReceptionistFlow] 🕓 Times formatted for speech: '{text[:80]}' → '{spoken_text[:80]}'")
                text = spoken_text
        except Exception as time_fmt_error:
            logger.warning(f"[ReceptionistFlow] ⚠️  Time formatting skipped: {time_fmt_error}")
        
        # 🔥 NEW: Generate response metadata with lifecycle tracking
        response_id = str(uuid.uuid4())[:12]
        response_metadata = ResponseMetadata(
            response_id=response_id,
            response_text=text,
            language=self.language
        )
        
        # Get audio gater for lifecycle tracking
        audio_gater = get_or_create_audio_gater(self.call_id)
        
        # 🔥 NEW: Use response guard to prevent duplicate TTS calls
        from ..core.response_guard import ResponseGuard
        response_guard = ResponseGuard.get_or_create(self.call_id)
        
        # Check if synthesis already attempted for this response
        try:
            response_guard.start_synthesis(response_id, text)
        except RuntimeError as guard_error:
            logger.error(f"[ReceptionistFlow] 🚫 Response guard blocked duplicate TTS: {guard_error}")
            response_metadata.mark_failed(str(guard_error))
            return
        
        try:
            # 🔥 NEW: Use AudioGatingContext to ensure audio always re-enabled on error
            async with AudioGatingContext(self.call_id, audio_gater, response_id):
                # Mark synthesis starting
                response_metadata.mark_synthesizing()
                
                logger.info(f"[ReceptionistFlow] 🎙️ Starting response synthesis: {response_id}")
                logger.info(f"[ReceptionistFlow]    ├─ Purpose: {purpose}")
                logger.info(f"[ReceptionistFlow]    ├─ Language: {self.language}")
                logger.info(f"[ReceptionistFlow]    └─ Text: {text[:60]}...")
                
                # ========== TTS SYNTHESIS (sentence-chunked, pipelined with RTP) ==========
                # 🔥 LATENCY: instead of waiting for one big WAV (e.g. 514KB / 11.6s) before frame 0,
                # the reply is prepared once, split into sentences, all chunks are requested from
                # Sarvam in parallel, and chunk 1 starts playing as soon as it arrives while the
                # rest finish in the background. Chunks play back-to-back on the same 20ms clock.
                from ..services.media_service import get_media_service
                
                media_service = get_media_service()
                media_session = await media_service.get_session(self.call_id) if media_service else None
                if not media_session:
                    logger.error(f"[ReceptionistFlow] ❌ Media session not found for {self.call_id}")
                    response_metadata.mark_failed("Media session not found")
                    return
                
                # Length cap only for free-form LLM / info replies; booking prompts, confirmations
                # (reference number, date, time) and registration prompts are spoken in full.
                max_chars = 260 if purpose in ("contextual", "healthcare_data", "contextual_service_info") else None
                prepared_text, _ = self.tts_service.prepare_tts_text(
                    text, self.language,
                    skip_aggressive_processing=max_chars is None,  # scripted prompts: no compression
                    max_chars=max_chars)
                chunks = self._split_tts_chunks(prepared_text)
                voice = self.voice_config['voice']
                logger.info(f"[ReceptionistFlow] 📝 TTS: {len(chunks)} chunk(s) for {len(prepared_text)} chars")
                
                synth_tasks = [
                    asyncio.create_task(self.tts_service.convert_response_to_speech(
                        call_id=self.call_id, text=chunk, language=self.language, voice=voice,
                        timeout_seconds=15, preprocessed=True))
                    for chunk in chunks
                ]
                
                result = await synth_tasks[0]
                tts_end_ms = int(time.time() * 1000)
                tts_latency_ms = tts_end_ms - tts_start_ms  # time to FIRST chunk audio
                
                logger.info(f"[ReceptionistFlow] 📊 TTS first chunk: success={result.get('success', False)}, "
                            f"{len(result.get('audio_data', b'') or b'')} bytes, "
                            f"{result.get('duration_ms', 0):.0f}ms audio, latency {tts_latency_ms}ms, "
                            f"error={result.get('error', 'none')}")
                
                if not result.get('success'):
                    for t in synth_tasks[1:]:
                        t.cancel()
                    error_msg = result.get('error', 'unknown error')
                    logger.error(f"[ReceptionistFlow] ❌ TTS failed: {error_msg}")
                    response_metadata.mark_failed(error_msg)
                    return
                
                audio_data = result.get('audio_data')
                response_metadata.mark_synthesis_complete(audio_data)
                
                # ========== RTP TRANSMISSION ==========
                response_metadata.mark_sending()
                audio_gater.mark_synthesis_started(response_id)
                audio_gater.mark_synthesis_complete(response_id)
                audio_gater.mark_playback_started(response_id)
                
                first_rtp_ms = None
                audio_duration_ms = 0
                total_bytes = 0
                try:
                    for idx, task in enumerate(synth_tasks):
                        chunk_result = result if idx == 0 else await task
                        if not chunk_result.get('success'):
                            logger.warning(f"[ReceptionistFlow] ⚠️ TTS chunk {idx + 1}/{len(chunks)} failed: "
                                           f"{chunk_result.get('error')} - stopping playback here")
                            for t in synth_tasks[idx + 1:]:
                                t.cancel()
                            break
                        chunk_audio = chunk_result.get('audio_data')
                        is_last = idx == len(synth_tasks) - 1
                        # No post-wait between chunks → continuous audio
                        await media_session.send_audio_response(chunk_audio, post_wait_ms=50 if is_last else 0)
                        if idx == 0:
                            ts = getattr(media_session, 'last_first_frame_ts', None)
                            first_rtp_ms = int(ts * 1000) if ts else int(time.time() * 1000)
                        audio_duration_ms += chunk_result.get('duration_ms', 0) or 0
                        total_bytes += len(chunk_audio or b'')
                    response_metadata.mark_sent()
                    logger.info(f"[ReceptionistFlow] ✅ Audio transmitted: {response_id}, {total_bytes} bytes, "
                                f"{audio_duration_ms:.0f}ms, {len(chunks)} chunk(s)")
                except Exception as rtp_error:
                    for t in synth_tasks:
                        t.cancel()
                    logger.error(f"[ReceptionistFlow] ❌ RTP transmission failed: {rtp_error}")
                    response_metadata.mark_failed(f"RTP transmission failed: {str(rtp_error)}")
                    raise
                
                # ⏱️ Per-turn stage report (RAG / LLM / tool / TTS / first RTP frame)
                self._log_turn_stage_report(tts_latency_ms, first_rtp_ms, len(chunks), audio_duration_ms)
                
                # ========== LISTENING STRATEGY ==========
                # 🔥 REAL-TIME LISTENING WITH INTELLIGENT BUFFERING
                #
                # For GREETINGS: Use full playback wait (caller needs to hear full greeting before responding)
                # For RESPONSES: Use instant listening buffer (100ms, concurrent listening while audio plays)
                #
                # This balances:
                # - User perception (greeting should finish completely)
                # - Real-time responsiveness (responses should enable listening immediately)
                
                # 🔥 FIX: send_audio_response() paces frames in REAL TIME (20ms each), so when it
                # returns the caller has already heard the whole message. The old "full message
                # mode" then waited audio_duration + 200ms AGAIN (greeting / booking confirmation
                # were gated for ~2x their length, swallowing the caller's "yes"/"ok").
                # Only allow for Asterisk's jitter buffer to drain.
                listening_buffer_ms = 120
                logger.info(f"[ReceptionistFlow] 🎤 Playback paced in real time ({audio_duration_ms/1000:.2f}s, "
                            f"purpose={purpose}) - re-enabling input after {listening_buffer_ms}ms jitter drain")
                await asyncio.sleep(listening_buffer_ms / 1000.0)
                
                # Mark playback verified complete
                audio_gater.mark_playback_verified_complete(response_id, playback_duration_ms=audio_duration_ms)
                response_metadata.mark_played()
                
                logger.info(f"[ReceptionistFlow] ✅ Playback verified complete")
                logger.info(f"[ReceptionistFlow]    ├─ Response ID: {response_id}")
                logger.info(f"[ReceptionistFlow]    ├─ Listening buffer: {listening_buffer_ms}ms")
                logger.info(f"[ReceptionistFlow]    ├─ Audio duration: {audio_duration_ms/1000:.2f}s")
                logger.info(f"[ReceptionistFlow]    └─ System ready for caller input NOW")
                
                # 🔥 FIX #5: Final latency summary (old TTFB formula was wrong)
                total_ms = int(time.time() * 1000) - tts_start_ms
                ttfb_ms = (first_rtp_ms - tts_start_ms) if first_rtp_ms else -1
                logger.info(f"[ReceptionistFlow] ⏱️  RESPONSE LATENCY SUMMARY: TTS first chunk={tts_latency_ms}ms | "
                            f"text→first RTP frame={ttfb_ms}ms | total incl. playback={total_ms}ms | "
                            f"audio={audio_duration_ms:.0f}ms")
                
                # Mark synthesis complete in guard (success path)
                response_guard.finish_synthesis(response_id)
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ Error in _synthesize_and_send: {e}", exc_info=True)
            response_metadata.mark_failed(str(e))
            # Cancel synthesis in guard on error
            response_guard.cancel_synthesis(response_id)
            # AudioGatingContext will automatically re-enable audio on exception exit
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in TTS: {e}", exc_info=True)
            if audio_session:
                try:
                    await audio_session.unlock_audio_input_atomic()
                except Exception as unlock_error:
                    logger.warning(f"[ReceptionistFlow] ⚠️ Failed to unlock audio in exception handler: {unlock_error}")
    
    @staticmethod
    def _split_tts_chunks(text: str, max_chunks: int = 4) -> list:
        """
        Split a reply into sentence chunks for pipelined TTS → RTP.
        
        - Short replies (< 90 chars) stay one chunk (one Sarvam request is fastest)
        - Tiny sentences (< 40 chars, e.g. "Sure!") are merged with the next one
        - The first chunk is kept short so frame 0 goes out as early as possible
        """
        import re
        text = (text or '').strip()
        if len(text) < 90:
            return [text] if text else []
        sentences = [s.strip() for s in re.split(r'(?<=[.!?।])\s+', text) if s.strip()]
        chunks = []
        buf = ''
        for s in sentences:
            buf = f"{buf} {s}".strip()
            if len(buf) >= 40:
                chunks.append(buf)
                buf = ''
        if buf:
            if chunks:
                chunks[-1] = f"{chunks[-1]} {buf}"
            else:
                chunks.append(buf)
        if len(chunks) > max_chunks:
            chunks = chunks[:max_chunks - 1] + [' '.join(chunks[max_chunks - 1:])]
        return chunks or [text]
    
    def _log_turn_stage_report(self, tts_first_chunk_ms: int, first_rtp_ms: Optional[int],
                               n_chunks: int, audio_ms: float) -> None:
        """One-line per-turn latency report: RAG, LLM 1, tool, LLM 2, TTS, first RTP frame."""
        try:
            turn_start = getattr(self, '_turn_start_ms', None)
            llm = getattr(self, '_last_llm_timings', None) or {}
            first_rtp_from_turn = (first_rtp_ms - turn_start) if (first_rtp_ms and turn_start) else -1
            logger.info(
                f"[ReceptionistFlow] ⏱️ TURN STAGES (turn {self.context.turn_count}): "
                f"RAG={llm.get('rag_ms', 0)}ms | LLM call 1={llm.get('llm1_ms', 0)}ms | "
                f"tool={llm.get('tool_ms', 0)}ms ({llm.get('tool_calls', 0)} calls) | "
                f"LLM call 2={llm.get('llm2_ms', 0)}ms | TTS(first chunk)={tts_first_chunk_ms}ms | "
                f"first RTP frame=+{first_rtp_from_turn}ms after caller text | "
                f"chunks={n_chunks} audio={audio_ms:.0f}ms"
            )
            # Timings belong to this turn only
            self._last_llm_timings = None
            self._turn_start_ms = None
        except Exception as report_error:
            logger.debug(f"[ReceptionistFlow] stage report failed: {report_error}")
    
    def get_context_snapshot(self) -> Dict[str, Any]:
        """Get current conversation context for logging/debugging"""
        return self.context.to_dict()


# ============================================================
# GLOBAL CONVERSATION MANAGER
# ============================================================
_active_conversations: Dict[str, ReceptionistFlow] = {}


def get_receptionist_flow(call_id: str, language: str = "en", tenant_id: int = 1) -> ReceptionistFlow:
    """Get or create receptionist flow for a call
    
    Args:
        call_id: Unique call identifier
        language: Conversation language
        tenant_id: Tenant ID
    
    Returns:
        ReceptionistFlow instance
    """
    if call_id not in _active_conversations:
        _active_conversations[call_id] = ReceptionistFlow(call_id, language, tenant_id)
        logger.info(f"[ReceptionistFlow] 🆕 Created new flow for {call_id}")
    
    return _active_conversations[call_id]


def remove_receptionist_flow(call_id: str):
    """Clean up receptionist flow after call ends"""
    if call_id in _active_conversations:
        del _active_conversations[call_id]
        logger.info(f"[ReceptionistFlow] 🗑️ Cleaned up flow for {call_id}")
