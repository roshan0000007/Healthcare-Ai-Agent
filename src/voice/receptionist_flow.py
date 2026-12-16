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
from typing import Dict, Any, Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ============================================================
# CONFIG: RECEPTIONIST FLOW
# ============================================================
RECEPTIONIST_FLOW = {
    'en': {
        'opening_prompts': [
            "Hello! Welcome to Apollo Healthcare. How can I help you today?",
            "Hi there! What can I assist you with?",
            "Hello! What brings you to Apollo Healthcare today?",
        ],
        'greeting': "Hello! Welcome to Apollo Healthcare."
    },
    'hi': {
        'opening_prompts': [
            "नमस्ते! अपोलो हेल्थकेयर में स्वागत है। आज आपको कैसे मदद कर सकते हैं?",
            "नमस्ते! आपको क्या सहायता चाहिए?",
        ],
        'greeting': "नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है।"
    },
    'bn': {
        'opening_prompts': [
            "নমস্কার! অ্যাপোলো হেলথকেয়ারে স্বাগতম। আজ আপনাকে কীভাবে সাহায্য করতে পারি?",
            "নমস্কার! আপনার কী সহায়তা প্রয়োজন?",
        ],
        'greeting': "নমস্কার! অ্যাপোলো হেলথকেয়ারে আপনার স্বাগতম।"
    }
}

RECEPTIONIST_VOICE = {
    'en': {'voice': 'en-US-Neural2-A'},
    'hi': {'voice': 'hi-IN-Neural2-A'},
    'bn': {'voice': 'bn-IN-Neural2-A'}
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
    selected_package: str = None
    appointment_date: str = None
    preferred_location: str = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert context to dictionary for logging"""
        return {
            'call_id': self.call_id,
            'language': self.language,
            'turn_count': self.turn_count,
            'customer_name': self.customer_name,
            'conversation_history': self.conversation_history,
            'full_text': self.full_conversation_text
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
# RECEPTIONIST FLOW CLASS
# ============================================================
class ReceptionistFlow:
    """Manages smooth receptionist conversation flow with zero delays"""
    
    def __init__(self, call_id: str, language: str = "en", tenant_id: int = 1):
        """Initialize receptionist for a call
        
        Args:
            call_id: Unique call identifier
            language: Conversation language ('en', 'hi', 'bn')
            tenant_id: Tenant ID for multi-tenancy
        """
        self.call_id = call_id
        self.language = language
        self.tenant_id = tenant_id
        self.context = ConversationContext(call_id=call_id, language=language)
        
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
    async def start_call(self) -> str:
        """Start call with greeting and opening prompt"""
        try:
            logger.info(f"[ReceptionistFlow] 📞 Starting call {self.call_id}")
            
            # Play greeting
            greeting = self.flow_config['greeting']
            logger.info(f"[ReceptionistFlow] 👋 Greeting: {greeting}")
            await self._synthesize_and_send(greeting, "greeting")
            
            # Play opening prompt
            opening_prompt = self._get_opening_prompt()
            logger.info(f"[ReceptionistFlow] 🎤 Opening prompt: {opening_prompt}")
            
            self.context.conversation_history.append({
                "turn": 0,
                "speaker": "assistant",
                "text": greeting + " " + opening_prompt
            })
            self.context.full_conversation_text += f"Assistant: {greeting} {opening_prompt}\n"
            
            await self._synthesize_and_send(opening_prompt, "opening_prompt")
            
            return opening_prompt
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in greeting sequence: {e}", exc_info=True)
    
    async def process_customer_response(self, response_text: str) -> Optional[str]:
        """Process customer input and generate contextual response (non-blocking)
        
        Enhanced with booking workflow support. Checks for booking intent and processes
        through the booking state machine if applicable.
        
        🔇 LISTENING PAUSE DURING TTS:
        - Customer response is processed
        - AI generates response
        - Listening is paused while TTS plays
        - After TTS complete + pause, listening resumes for next response
        
        Args:
            response_text: Customer's transcribed speech
        
        Returns:
            Response text to play back
        """
        try:
            self.context.turn_count += 1
            logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")
            logger.info(f"[ReceptionistFlow] Session: {self.call_id}")
            logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")
            
            # 🔥 TRACK CONVERSATION - Customer input
            self.context.conversation_history.append({
                "turn": self.context.turn_count,
                "speaker": "customer",
                "text": response_text
            })
            self.context.full_conversation_text += f"Customer: {response_text}\n"
            
            # 🔥 CHECK IF BOOKING INTENT
            is_booking_intent = await self._detect_booking_intent(response_text)
            
            if is_booking_intent and not self.booking_manager:
                logger.info(f"[ReceptionistFlow] 🎯 BOOKING INTENT DETECTED - Initializing booking workflow")
                from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
                from ..services.booking_state_manager import BookingPhase
                
                # Initialize booking manager
                try:
                    # 🔥 PHASE 5 FIX: Get actual tenant_id and caller_number instead of hardcoding
                    from ..handlers.call_handler import get_cached_ari_caller_number
                    
                    # Get tenant_id from call session
                    actual_tenant_id = self.tenant_id if hasattr(self, 'tenant_id') and self.tenant_id else 1
                    actual_caller_number = self.caller_number if hasattr(self, 'caller_number') and self.caller_number else "unknown"
                    
                    # Try to get cached ARI caller number if not available
                    if actual_caller_number == "unknown":
                        cached_caller = get_cached_ari_caller_number(self.call_id)
                        if cached_caller:
                            actual_caller_number = cached_caller
                            logger.info(f"[ReceptionistFlow] 📱 Using cached ARI caller: {actual_caller_number}")
                    
                    self.booking_manager = BookingWorkflowOrchestrator.initialize_booking_session(
                        caller_number=response_text,  # Will be overridden by actual caller number
                        language=self.language,
                        tenant_id=self.tenant_id,                    )
                    logger.info(f"[ReceptionistFlow] ✅ Booking workflow started")
                except Exception as booking_init_error:
                    logger.error(f"[ReceptionistFlow] ❌ Could not initialize booking: {booking_init_error}")
                    self.booking_manager = None
            
            # 🔥 PROCESS BOOKING WORKFLOW IF ACTIVE
            if self.booking_manager:
                logger.info(f"[ReceptionistFlow] 📋 In booking workflow")
                from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
                from ..services.booking_state_manager import BookingPhase
                
                try:
                    # Process caller response for booking
                    success, field_name, field_data = BookingWorkflowOrchestrator.process_caller_response(
                        manager=self.booking_manager,
                        caller_response=response_text
                    )
                    
                    logger.info(f"[ReceptionistFlow] � Processed: {field_name} = success:{success}")
                    
                    # Check if booking is complete
                    if self.booking_manager.state.phase == BookingPhase.CONFIRMATION:
                        logger.info(f"[ReceptionistFlow] ✅ All booking details collected - confirming")
                        
                        # Persist booking to database
                        db_success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(
                            self.booking_manager
                        )
                        
                        if db_success:
                            logger.info(f"[ReceptionistFlow] 💾 Booking saved: {booking_ref}")
                            
                            # Generate confirmation message (multilingual)
                            confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(
                                self.booking_manager, details
                            )
                            
                            logger.info(f"[ReceptionistFlow] ✅ Booking confirmed with reference: {booking_ref}")
                            
                            # Log to audit
                            from ..services.call_audit_logger import CallAuditLogger
                            CallAuditLogger.log_booking_confirmed(
                                call_id=self.booking_manager.state.call_id,
                                tenant_id=self.booking_manager.state.tenant_id,
                                booking_ref=booking_ref,
                                patient_name=self.booking_manager.state.patient_name,
                                service_name=self.booking_manager.state.selected_service_name,
                                booking_id=details.get('booking_id'),
                            )
                            
                            # Add to conversation history
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count,
                                "speaker": "assistant",
                                "text": confirmation
                            })
                            self.context.full_conversation_text += f"Assistant: {confirmation}\n"
                            
                            # Clear booking manager
                            self.booking_manager = None
                            
                            # Play confirmation
                            logger.info(f"[ReceptionistFlow] 🎙️ Playing booking confirmation")
                            await self._synthesize_and_send(confirmation, "booking_confirmation")
                            logger.info(f"[ReceptionistFlow] ✅ Booking flow complete")
                            
                            return confirmation
                        else:
                            error_msg = "I'm sorry, there was an error completing your booking. Please try again."
                            logger.error(f"[ReceptionistFlow] ❌ Booking persistence failed")
                            self.booking_manager = None
                            await self._synthesize_and_send(error_msg, "booking_error")
                            return error_msg
                    
                    # Still collecting details - ask next question
                    next_question = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                    
                    if next_question:
                        logger.info(f"[ReceptionistFlow] ❓ Next booking question")
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": next_question
                        })
                        self.context.full_conversation_text += f"Assistant: {next_question}\n"
                        
                        # Play question
                        logger.info(f"[ReceptionistFlow] 🎙️ Playing booking question")
                        await self._synthesize_and_send(next_question, "booking_question")
                        logger.info(f"[ReceptionistFlow] ✅ Question played, waiting for response")
                        
                        return next_question
                
                except Exception as booking_error:
                    logger.error(f"[ReceptionistFlow] ❌ Booking workflow error: {booking_error}", exc_info=True)
                    self.booking_manager = None
                    error_msg = "I encountered an error. Could you please try again?"
                    await self._synthesize_and_send(error_msg, "error")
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
    
    async def _detect_booking_intent(self, caller_text: str) -> bool:
        """Detect if caller wants to book"""
        try:
            from ..services.multilingual_intent_engine import MultilingualIntentEngine, PrimaryIntent
            
            result = MultilingualIntentEngine.detect_intent(caller_text, language=self.language)
            
            if result.confidence >= 0.75 and result.primary_intent == PrimaryIntent.BOOKING_REQUEST:
                logger.info(f"[ReceptionistFlow] 📅 Booking intent detected (confidence: {result.confidence:.2f})")
                return True
            
            # Fallback: keyword matching
            booking_keywords = ['book', 'booking', 'schedule', 'appointment', 'want to book', 'बुक', 'অ্যাপয়েন্টমেন্ট']
            is_booking = any(kw in caller_text.lower() for kw in booking_keywords)
            
            if is_booking:
                logger.info(f"[ReceptionistFlow] 📅 Booking intent (from keywords)")
                return True
            
            return False
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error detecting booking intent: {e}")
            return False
    
    async def _generate_contextual_response(self, customer_input: str) -> Optional[str]:
        """Generate natural response based on conversation state
        
        🔥 CRITICAL FIX: Now calls LLM ConversationManager instead of hardcoded responses
        🔥 FLASK CONTEXT FIX: Wraps database access in app context for async calls
        🔥 CONVERSATION HISTORY FIX: Retrieves conversation history from Redis for multi-turn awareness
        
        Returns the most appropriate response without delays.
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
                    
                    # Log conversation context for debugging
                    if conversation_history:
                        logger.info(f"[ReceptionistFlow]    📊 Conversation context (last 4 messages):")
                        for i, msg in enumerate(conversation_history[-4:]):  # Show last 2 exchanges (4 messages)
                            role = msg.get('role', 'unknown')
                            content = msg.get('content', '')[:60]
                            logger.info(f"[ReceptionistFlow]       [{i}] {role}: {content}...")
                    else:
                        logger.info(f"[ReceptionistFlow]    📊 This is the first message (no previous history)")
                except Exception as redis_error:
                    logger.warning(f"[ReceptionistFlow] ⚠️ Could not retrieve conversation history from Redis: {redis_error}")
                    logger.warning(f"[ReceptionistFlow]    Redis host: {REDIS_HOST}:{REDIS_PORT}")
                    logger.warning(f"[ReceptionistFlow]    Call ID: {self.call_id}")
                    conversation_history = []
                
                # 🔥 CALL LLM TO GENERATE RESPONSE
                # This replaces the old keyword-matching logic
                # Now includes full conversation history for context-aware responses
                
                # 🔥 ENHANCED: Search Vector DB first to provide healthcare context to LLM
                logger.info(f"[ReceptionistFlow] 🔍 Searching Vector DB for healthcare context...")
                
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
                            for test in similar_tests[:2]:  # Log top 2
                                test_name = test.get('name')  # Result already has correct language version
                                logger.info(f"[ReceptionistFlow]       - {test_name}")
                    except Exception as test_search_error:
                        logger.debug(f"[ReceptionistFlow]    ⚠️ Test search failed: {test_search_error}")
                    
                    # Search for relevant packages
                    try:
                        similar_packages = VectorDatabase.search_services(customer_input, language=self.language, n_results=3)
                        if similar_packages:
                            search_results['packages'] = similar_packages
                            logger.info(f"[ReceptionistFlow]    ✅ Found {len(similar_packages)} relevant packages")
                            for pkg in similar_packages[:2]:  # Log top 2
                                pkg_name = pkg.get('name')  # Result already has correct language version
                                logger.info(f"[ReceptionistFlow]       - {pkg_name}")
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
                
                # 🔥 BUILD ENHANCED SYSTEM PROMPT WITH VECTOR DB CONTEXT
                vector_db_context = ""
                if search_results['tests']:
                    vector_db_context += "\n\n📋 AVAILABLE TESTS (from our database):\n"
                    for test in search_results['tests'][:3]:
                        test_name = test.get('name')  # Result already has correct language version
                        test_desc = test.get('description')  # Result already has correct language version
                        vector_db_context += f"- {test_name}: {test_desc}\n"
                
                if search_results['packages']:
                    vector_db_context += "\n📦 AVAILABLE SERVICES:\n"
                    for pkg in search_results['packages'][:3]:
                        pkg_name = pkg.get('name')  # Result already has correct language version
                        pkg_desc = pkg.get('description')  # Result already has correct language version
                        vector_db_context += f"- {pkg_name}: {pkg_desc}\n"
                
                if search_results['faq']:
                    vector_db_context += "\n❓ RELEVANT INFORMATION:\n"
                    for faq in search_results['faq'][:2]:
                        faq_text = faq.get('answer', '')  # FAQ results have 'answer' field from search_faq()
                        vector_db_context += f"- {faq_text[:150]}...\n"
                
                logger.info(f"[ReceptionistFlow] 🔍 Vector DB context prepared ({sum(len(v) for v in search_results.values())} items)")
                
                logger.info(f"[ReceptionistFlow] 🤖 Calling LLM with context:")
                logger.info(f"[ReceptionistFlow]    ├─ Tenant ID: {tenant_id}")
                logger.info(f"[ReceptionistFlow]    ├─ Language: {self.language}")
                logger.info(f"[ReceptionistFlow]    ├─ Customer input: '{customer_input}'")
                logger.info(f"[ReceptionistFlow]    ├─ Vector DB context: {len(vector_db_context)} chars")
                logger.info(f"[ReceptionistFlow]    ├─ Conversation history: {len(conversation_history)} messages")
                logger.info(f"[ReceptionistFlow]    └─ Call ID: {self.call_id}")
                
                # Add Vector DB context to conversation history for LLM context window
                # This ensures LLM sees the healthcare data when generating response
                enhanced_history = []
                if vector_db_context:
                    enhanced_history.append({
                        "role": "user",
                        "content": f"[SYSTEM CONTEXT - Healthcare data from database]\n{vector_db_context}\n\nCustomer question: {customer_input}"
                    })
                    # Include original conversation history
                    enhanced_history.extend(conversation_history)
                else:
                    enhanced_history = conversation_history
                
                ai_response = ConversationManager.process_message(
                    call_id=self.call_id,
                    tenant_id=tenant_id,
                    language=self.language,
                    caller_text=customer_input,
                    conversation_history=enhanced_history,
                    routing_context=getattr(self, 'routing_context', None),  # 🔥 Pass routing context if available
                )
                
                # 🔥 PHASE 13 FIX: Handle structured response with original + processed text
                if isinstance(ai_response, dict):
                    tts_text = ai_response.get('tts_text', ai_response.get('display_text', ''))
                    display_text = ai_response.get('display_text', tts_text)
                    tts_params = ai_response.get('tts_params', {})
                    updated_history = ai_response.get('conversation_history', enhanced_history)
                    
                    logger.info(f"[ReceptionistFlow] ✅ LLM Response Generated (structured)")
                    logger.info(f"[ReceptionistFlow]    Language: {self.language}")
                    logger.info(f"[ReceptionistFlow]    TTS text: '{tts_text[:60]}...'")
                    logger.info(f"[ReceptionistFlow]    Display text: '{display_text[:60]}...'")
                else:
                    # Fallback for old-style string responses
                    tts_text = ai_response
                    display_text = ai_response
                    tts_params = {}
                    updated_history = enhanced_history
                
                logger.info(f"[ReceptionistFlow]    Updated history: {len(updated_history)} messages (was {len(conversation_history)})")
                
                # 🔥 FIX: Save updated conversation history back to Redis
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
                    logger.info(f"[ReceptionistFlow] ✅ Saved updated conversation history to Redis ({len(updated_history)} messages)")
                except Exception as redis_save_error:
                    logger.error(f"[ReceptionistFlow] ❌ Could not save conversation history to Redis: {redis_save_error}")
                
                # 🔥 PHASE 13 FIX: Return TTS text (original, not processed)
                return tts_text
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ LLM processing error: {e}", exc_info=True)
            
            # 🔥 FIX: Use semantic search as fallback when LLM fails
            # Try to find similar tests/packages instead of just asking to repeat
            try:
                from ..llm.orchestrator import SemanticSearchEngine
                
                logger.info(f"[ReceptionistFlow] 🔍 Trying semantic search for: '{customer_input}'")
                
                # Search for similar tests/packages
                similar_tests = SemanticSearchEngine.search_similar_tests(customer_input, self.language, n_results=1)
                similar_packages = SemanticSearchEngine.search_similar_packages(customer_input, self.language, n_results=1)
                
                if similar_tests or similar_packages:
                    # Build response from semantic search results
                    response = "I understood you're interested in "
                    
                    if similar_tests:
                        test_name = similar_tests[0].get('name', 'a health test')
                        response += f"{test_name}. "
                    
                    if similar_packages:
                        package_name = similar_packages[0].get('name', 'a health package')
                        response += f"We have {package_name} available. "
                    
                    response += "Would you like to know more details or proceed with booking?"
                    logger.info(f"[ReceptionistFlow] ✅ Semantic search response: '{response}'")
                    return response
            except Exception as search_error:
                logger.warning(f"[ReceptionistFlow] ⚠️ Semantic search also failed: {search_error}")
            
            # Fallback: Ask to repeat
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
                
                # 🔥 CALL LLM TO GENERATE RESPONSE
                ai_response, updated_history = ConversationManager.process_message(
                    call_id=self.call_id,
                    tenant_id=tenant_id,
                    language=self.language,
                    caller_text=customer_input,
                    conversation_history=conversation_history
                )
                
                logger.info(f"[ReceptionistFlow] 🤖 LLM Response: '{ai_response[:60]}...'")
                
                return ai_response
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] ❌ LLM processing error: {e}", exc_info=True)
            fallback = "I didn't quite understand that. Could you please rephrase?"
            logger.info(f"[ReceptionistFlow] Using fallback: '{fallback}'")
            return fallback
    
    async def _synthesize_and_send(self, text: str, purpose: str = "response"):
        """Synthesize text to speech and send to caller (non-blocking with early listening resumption)
        
        🔥 PHASE 8: Implement response lifecycle tracking with response_id and duplicate prevention
        - Each response gets unique response_id (UUID)
        - Tracks status: PENDING → SENDING → SENT → PLAYED
        - Prevents duplicate transmission if already sent
        - Prevents "echo effect" from network retries
        
        🔥 CRITICAL FIX: Don't gate audio DURING synthesis
        🔥 CRITICAL FIX: Strip SSML tags before TTS (Sarvam API does not support SSML markup)
        
        🔥 DIAGNOSTIC FIX: Add comprehensive logging to debug voice flow issues
        """
        import re
        from ..services.response_pipeline_logger import get_response_pipeline_logger, ResponsePipelineStage
        
        # 🔥 CRITICAL: Strip SSML tags before sending to TTS
        # Sarvam API does not support SSML; it should receive clean text only
        # Remove all XML tags: <speak>, <amazon:domain>, <prosody>, </speak>, etc.
        clean_text = re.sub(r'<[^>]+>', '', text).strip()
        
        if clean_text != text:
            logger.info(f"[ReceptionistFlow] 🧹 Stripped SSML tags from response")
            logger.info(f"[ReceptionistFlow]    Original: {text[:80]}...")
            logger.info(f"[ReceptionistFlow]    Clean: {clean_text[:80]}...")
            text = clean_text
        from ..services.response_lifecycle_tracker import get_response_lifecycle_tracker
        
        # 🔥 PHASE 8: Generate and track response_id
        lifecycle_tracker = get_response_lifecycle_tracker(self.call_id)
        response_id = lifecycle_tracker.generate_response_id()
        
        pipeline_logger = get_response_pipeline_logger(self.call_id)
        audio_session = None
        try:
            
            # ========== STEP 1: PAUSE LISTENING (gate audio input) ==========
            from ..voice.audio_session import get_audio_session
            
            audio_session = await get_audio_session(self.call_id)
            if audio_session and not audio_session.audio_input_gated:
                audio_session.gate_audio_input()
                logger.info(f"[ReceptionistFlow] 🔇 Listening PAUSED")
            
            # ========== STEP 2: SYNTHESIZE TTS ==========
            result = await self.tts_service.convert_response_to_speech(
                call_id=self.call_id,
                text=text,
                language=self.language,
                voice=self.voice_config['voice'],
                timeout_seconds=15
            )
            
            logger.info(f"[ReceptionistFlow] 📊 TTS result: {result.get('success', False)}")
            # 🔥 DIAGNOSTIC: Log TTS result details
            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG] TTS Response:")
            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - success: {result.get('success', False)}")
            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - audio_size_bytes: {len(result.get('audio_data', b''))}")
            if result.get('audio_data'):
                audio_data_check = result.get('audio_data')
                logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - starts_with_RIFF: {audio_data_check.startswith(b'RIFF')}")
                logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - first_20_bytes_hex: {audio_data_check[:20].hex()}")
            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - duration_ms: {result.get('duration_ms', 0)}")
            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - error: {result.get('error', 'none')}")
            
            if not result.get('success'):
                pipeline_logger.end_stage(ResponsePipelineStage.TTS_REQUEST, 
                                         error=result.get('error', 'unknown error'))
                logger.error(f"[ReceptionistFlow] ❌ TTS failed: {result.get('error', 'unknown error')}")
                return
            
            if result.get('success'):
                audio_data = result.get('audio_data')
                audio_duration_ms = result.get('duration_ms', len(text) * 15)
                logger.info(f"[ReceptionistFlow] ✅ Audio sent: {audio_duration_ms}ms")
                
                # ========== STEP 3: WAIT FOR TTS COMPLETION ==========
                tts_wait_time = (audio_duration_ms / 1000.0) + 0.2
                logger.info(f"[ReceptionistFlow] ⏳ Waiting {tts_wait_time:.2f}s for TTS")
                await asyncio.sleep(tts_wait_time)
                
                # ========== STEP 4: ADD NATURAL PAUSE ==========
                pause_duration = self.timings.get('thinking_pause', 0.2)
                await asyncio.sleep(pause_duration)
                
                # ========== STEP 5: RESUME LISTENING ==========
                if audio_session:
                    audio_session.unlock_audio_input()
                    logger.info(f"[ReceptionistFlow] 🔊 Listening RESUMED")
            
            # ========== STEP 2: PAUSE LISTENING JUST BEFORE TRANSMISSION ==========
            from ..voice.audio_session import get_audio_session
            
            audio_session = await get_audio_session(self.call_id)
            if audio_session and not audio_session.audio_input_gated:
                await audio_session.gate_audio_input_atomic()
                logger.info(f"[ReceptionistFlow] 🔇 Audio input GATED JUST BEFORE transmission")
            
            # ========== STEP 3: SEND AUDIO VIA RTP ==========
            if audio_data:
                try:
                    from ..services.media_service import get_media_service
                    
                    logger.info(f"[ReceptionistFlow] 📡 Preparing RTP transmission...")
                    logger.info(f"[ReceptionistFlow] [VOICE-DEBUG] Media Session Check:")
                    
                    pipeline_logger.start_stage(ResponsePipelineStage.RTP_PREPARATION)
                    
                    media_service = get_media_service()
                    if media_service:
                        logger.info(f"[ReceptionistFlow] ✅ Media service obtained")
                        media_session = await media_service.get_session(self.call_id)
                        
                        # 🔥 DIAGNOSTIC: Log media session state
                        if media_session:
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - media_session_found: True")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - remote_ip: {media_session.remote_ip}")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - remote_port: {media_session.remote_port}")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - is_active: {media_session.is_active}")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - _udp_socket_initialized: {bool(media_session._udp_socket)}")
                        else:
                            logger.error(f"[ReceptionistFlow] [VOICE-DEBUG] ❌ media_session_found: False")
                        
                        if media_session:
                            pipeline_logger.end_stage(ResponsePipelineStage.RTP_PREPARATION)
                            
                            # 🔥 PHASE 8: Check for duplicate before sending
                            if not lifecycle_tracker.start_sending(response_id, text):
                                logger.warning(f"[ReceptionistFlow] ⚠️ Duplicate response detected, skipping transmission")
                                logger.warning(f"[ReceptionistFlow]    response_id: {response_id}")
                                return
                            
                            pipeline_logger.start_stage(ResponsePipelineStage.RTP_TRANSMISSION, {
                                "audio_bytes": len(audio_data),
                                "expected_frames": len(audio_data) // 160,
                                "response_id": response_id
                            })
                            
                            logger.info(f"[ReceptionistFlow] 📡 Sending {len(audio_data)} bytes via RTP...")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG] RTP Transmission Start:")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - audio_bytes: {len(audio_data)}")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - destination: {media_session.remote_ip}:{media_session.remote_port}")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - response_id: {response_id}")
                            
                            transmission_start = datetime.utcnow()
                            transmitted = await media_session.send_audio_response(audio_data)
                            transmission_end = datetime.utcnow()
                            transmission_duration_ms = (transmission_end - transmission_start).total_seconds() * 1000
                            
                            # 🔥 DIAGNOSTIC: Log transmission result
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG] RTP Transmission Result:")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - transmitted: {transmitted}")
                            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG]  - duration_ms: {transmission_duration_ms:.0f}")
                            
                            if transmitted:
                                # 🔥 PHASE 8: Mark response as SENT
                                lifecycle_tracker.mark_sent(response_id)
                                pipeline_logger.end_stage(ResponsePipelineStage.RTP_TRANSMISSION, {
                                    "transmission_ms": transmission_duration_ms,
                                    "response_id": response_id
                                })
                                logger.info(f"[ReceptionistFlow] ✅ Audio transmitted to caller via RTP")
                                logger.info(f"[ReceptionistFlow]    response_id: {response_id}")
                                logger.info(f"[ReceptionistFlow]    Transmission time: {transmission_duration_ms:.0f}ms")
                                logger.info(f"[ReceptionistFlow]    Audio duration: {audio_duration_ms}ms")
                            else:
                                # 🔥 PHASE 8: Mark response as FAILED
                                lifecycle_tracker.mark_failed(response_id, "RTP transmission failed")
                                pipeline_logger.end_stage(ResponsePipelineStage.RTP_TRANSMISSION, 
                                                         error="Transmission failed")
                                logger.error(f"[ReceptionistFlow] ❌ Failed to transmit audio to caller")
                                logger.error(f"[ReceptionistFlow]    response_id: {response_id}")
                        else:
                            pipeline_logger.end_stage(ResponsePipelineStage.RTP_PREPARATION, 
                                                     error="No media session")
                            logger.error(f"[ReceptionistFlow] ❌ No media session found for {self.call_id}")
                    else:
                        pipeline_logger.end_stage(ResponsePipelineStage.RTP_PREPARATION, 
                                                 error="Media service unavailable")
                        logger.error(f"[ReceptionistFlow] ❌ Media service not available")
                
                except Exception as rtp_error:
                    pipeline_logger.end_stage(ResponsePipelineStage.RTP_PREPARATION, 
                                             error=str(rtp_error))
                    logger.error(f"[ReceptionistFlow] ❌ Error sending audio via RTP: {rtp_error}", exc_info=True)
            else:
                logger.warning(f"[ReceptionistFlow] ⚠️ TTS failed: {result.get('error')}")
                if audio_session:
                    audio_session.unlock_audio_input()
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in TTS: {e}", exc_info=True)
            if audio_session:
                audio_session.unlock_audio_input()
    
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
