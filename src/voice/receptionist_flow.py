"""
🎙️ RECEPTIONIST CONVERSATION FLOW ORCHESTRATOR
Manages smooth, zero-delay conversations in female voice (shubh)
No awkward pauses, natural transitions, progressive information gathering
"""

import logging
import asyncio
import os
import json
from typing import Dict, Optional, List, Any
from dataclasses import dataclass, field
from datetime import datetime

from ..config import (
    RECEPTIONIST_FLOW,
    RECEPTIONIST_VOICE,
    CONVERSATION_TIMINGS,
    QUICK_RESPONSES,
    REDIS_HOST,
    REDIS_PORT,
)
from ..tts import get_tts_service
from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from ..services.booking_state_manager import BookingPhase
import redis

logger = logging.getLogger(__name__)


@dataclass
class ConversationContext:
    """Maintains conversation state without delays"""
    
    call_id: str
    language: str = "en"
    state: str = "START"
    
    # Customer information (collected progressively)
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_age: Optional[str] = None
    customer_health_conditions: Optional[str] = None
    
    # Booking information
    selected_package: Optional[str] = None
    preferred_location: Optional[str] = None
    appointment_date: Optional[str] = None
    appointment_time: Optional[str] = None
    
    # Conversation tracking
    turn_count: int = 0
    is_first_response: bool = True
    skip_introduction: bool = False
    
    # 🔥 TENANT ISOLATION - Full conversation transcript for saving
    conversation_history: List[Dict[str, str]] = field(default_factory=list)
    full_conversation_text: str = ""  # Complete transcript for database
    
    # Metadata
    start_time: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for session storage"""
        return {
            'call_id': self.call_id,
            'language': self.language,
            'state': self.state,
            'customer_name': self.customer_name,
            'customer_phone': self.customer_phone,
            'customer_age': self.customer_age,
            'customer_health_conditions': self.customer_health_conditions,
            'selected_package': self.selected_package,
            'preferred_location': self.preferred_location,
            'appointment_date': self.appointment_date,
            'appointment_time': self.appointment_time,
            'turn_count': self.turn_count,
            'conversation_history': self.conversation_history,
            'full_conversation_text': self.full_conversation_text,
        }


class ReceptionistFlow:
    """Manages smooth receptionist conversation flow with zero delays"""
    
    def __init__(self, call_id: str, language: str = "en", tenant_id: int = 1):
        """Initialize receptionist for a call
        
        Args:
            call_id: Unique call identifier
            language: Conversation language ('en', 'hi', 'bn')
            tenant_id: Tenant ID for multi-tenancy (default: 1)
        """
        self.call_id = call_id
        self.language = language
        self.tenant_id = tenant_id  # 🔥 NEW: Store tenant_id
        self.context = ConversationContext(call_id=call_id, language=language)
        self.tts_service = get_tts_service()
        self.flow_config = RECEPTIONIST_FLOW.get(language, RECEPTIONIST_FLOW['en'])
        self.voice_config = RECEPTIONIST_VOICE.get(language, RECEPTIONIST_VOICE['en'])
        self.timings = CONVERSATION_TIMINGS
        
        # 🔥 NEW: Booking workflow
        self.booking_manager = None
        self.caller_number = None  # Set from call handler
        try:
            self.redis_client = redis.Redis(
                host=REDIS_HOST,
                port=REDIS_PORT,
                decode_responses=True,
                password=os.getenv('REDIS_PASSWORD', None)
            )
            # Test connection
            self.redis_client.ping()
            logger.info(f"[ReceptionistFlow] ✅ Redis connected")
        except Exception as redis_error:
            logger.warning(f"[ReceptionistFlow] ⚠️ Redis connection failed: {redis_error}")
            self.redis_client = None
        
        logger.info(f"[ReceptionistFlow] Initialized for call {call_id} in {language} (tenant: {tenant_id})")
    
    async def _detect_booking_intent(self, caller_text: str) -> bool:
        """
        Detect if caller wants to book (not just asking for info)
        
        🔥 PHASE 2 FIX: Use multilingual intent engine for deterministic detection
        
        Returns:
            True if booking intent detected
        """
        try:
            # 🔥 NEW: Check conversation context - if we just asked "which test", test name = booking intent
            if self.context and self.context.conversation_history:
                last_assistant_msg = None
                for msg in reversed(self.context.conversation_history[-5:]):  # Check last 5 messages
                    if msg.get('speaker') == 'assistant' or msg.get('sender') == 'AGENT':
                        last_assistant_msg = msg.get('text', '').lower()
                        break
                
                # If last message asked about booking/selecting test/package, and caller provided one
                booking_context_phrases = [
                    'which test',
                    'which service',
                    'which package',
                    'book',
                    'select',
                    'choose',
                    'want to book',
                    'schedule',
                    'appointment',
                ]
                
                if last_assistant_msg and any(phrase in last_assistant_msg for phrase in booking_context_phrases):
                    # We just asked "which test", so caller's response = booking intent
                    logger.info(f"[ReceptionistFlow] 📅 BOOKING INTENT (from context: test/service name provided after selection question)")
                    logger.info(f"[ReceptionistFlow]    Last message asked about booking, caller responded with: '{caller_text}'")
                    return True
            
            # 🔥 NEW: Use multilingual intent engine first
            from src.services.multilingual_intent_engine import MultilingualIntentEngine, PrimaryIntent
            
            result = MultilingualIntentEngine.detect_intent(
                caller_text,
                language=self.language
            )
            
            # If confidence is high enough, trust the engine
            if result.confidence >= 0.75:
                if result.primary_intent == PrimaryIntent.BOOKING_REQUEST:
                    logger.info(f"[ReceptionistFlow] 📅 BOOKING INTENT (from intent engine, confidence: {result.confidence:.2f})")
                    return True
                else:
                    logger.info(f"[ReceptionistFlow] 💬 NOT BOOKING: {result.primary_intent.value} (confidence: {result.confidence:.2f})")
                    return False
            
            # 🔥 FALLBACK: Use keyword-based detection for lower confidence
            logger.info(f"[ReceptionistFlow] ⚠️ Intent confidence low ({result.confidence:.2f}), using keyword detection")
            text_lower = caller_text.lower()
            
            # 🔥 ACTION VERBS = BOOKING INTENT
            booking_action_verbs = [
                'book', 'booking', 'schedule', 'appointment', 'want to',
                'book me', 'book a', 'schedule a', 'schedule me',
                'want packet', 'packet', 'want plan', 'plan',
                'बुक', 'अपॉइंटमेंट लगवान', 'शेड्यूल',  # Hindi
                'বুক', 'অ্যাপয়েন্টমেন্ট', 'সিডিউল',  # Bengali
            ]
            
            # 🔥 INFORMATION REQUEST VERBS = NOT BOOKING (even if mentions services)
            information_verbs = [
                'tell me', 'show me', 'what', 'which', 'how much', 'cost', 'price',
                'information', 'details', 'about', 'explain', 'describe', 'list',
                'available', 'do you offer', 'do you have', 'can you tell',
                'बताओ', 'दिखाओ', 'क्या है', 'कीमत', 'खर्च', 'विवरण', 'जानकारी',  # Hindi
                'বলো', 'দেখাও', 'কী', 'দাম', 'খরচ', 'বিস্তারিত', 'তথ্য',  # Bengali
            ]
            
            # Check for information request verbs FIRST (higher priority to avoid booking)
            for info_verb in information_verbs:
                if info_verb in text_lower:
                    logger.info(f"[ReceptionistFlow] 💬 Information query detected (not booking): '{info_verb}'")
                    return False  # This is information request, not booking
            
            # Check for booking action verbs
            for booking_verb in booking_action_verbs:
                if booking_verb in text_lower:
                    logger.info(f"[ReceptionistFlow] 📝 Booking intent detected: '{booking_verb}'")
                    return True
            
            # If no clear verb, check for "test" / "package" but NOT as a standalone inquiry
            service_keywords = [
                'test', 'blood', 'scan', 'xray', 'x-ray', 'ultrasound',
                'package', 'checkup', 'health checkup', 'wellness',
                'टेस्ट', 'खून', 'स्कैन',  # Hindi
                'পরীক্ষা', 'রক্ত', 'স্ক্যান',  # Bengali
            ]
            
            has_service_keyword = any(keyword in text_lower for keyword in service_keywords)
            
            # Booking intent indicators
            booking_context = [
                'need', 'want', 'require', 'get', 'do', 'take',
                'चाहता', 'चाहती', 'चाहिए', 'लेना', 'करना',  # Hindi
                'চাই', 'দরকার', 'নিতে', 'করতে',  # Bengali
            ]
            
            has_booking_context = any(context in text_lower for context in booking_context)
            
            # Only if BOTH service keyword AND booking context present
            if has_service_keyword and has_booking_context:
                logger.info(f"[ReceptionistFlow] 📝 Booking context + service: booking intent")
                return True
            
            # Service keyword alone without booking context = information inquiry
            if has_service_keyword:
                logger.info(f"[ReceptionistFlow] 💬 Service keyword alone = information inquiry")
                return False
            
            # 🔥 NEW: Check if "want" appears with any context - more likely booking
            if has_booking_context and not any(verb in text_lower for verb in information_verbs):
                logger.info(f"[ReceptionistFlow] 📝 Booking context without info verbs: booking intent")
                return True
            
            logger.info(f"[ReceptionistFlow] ❓ No clear booking or info intent detected")
            return False
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error detecting booking intent: {e}", exc_info=True)
            # Fallback to simple keyword matching
            return 'book' in caller_text.lower() or 'appointment' in caller_text.lower()
    
    async def start_conversation(self) -> Optional[str]:
        """Start conversation with opening greeting (non-blocking)
        
        Returns:
            Audio response text (actual audio sent to caller in background)
        """
        logger.info(f"[ReceptionistFlow] Starting conversation for {self.call_id}")
        
        # Get opening greeting
        greeting = self.flow_config['greeting']
        
        # Send greeting and schedule opening prompt (fire-and-forget)
        asyncio.create_task(self._play_greeting_sequence(greeting))
        
        return greeting
    
    async def _play_greeting_sequence(self, greeting: str):
        """Play greeting + opening prompt smoothly (fire-and-forget)
        
        🔇 LISTENING PAUSE DURING PLAYBACK:
        - Greeting plays with listening paused
        - Opening prompt plays with listening paused
        - After both complete, listening resumes
        
        This runs in background and doesn't block the call.
        Timing ensures natural conversation flow.
        """
        try:
            logger.info(f"[ReceptionistFlow] 🎙️ Starting greeting sequence...")
            
            # 🔥 TRACK CONVERSATION - Opening greeting
            self.context.conversation_history.append({
                "turn": 0,
                "speaker": "assistant",
                "text": greeting
            })
            self.context.full_conversation_text += f"Assistant: {greeting}\n"
            
            # ========== PHASE 1: GREETING ==========
            # 1. Synthesize greeting (cached if possible)
            logger.info(f"[ReceptionistFlow] 🎙️ Synthesizing greeting (listening will be paused)...")
            await self._synthesize_and_send(greeting, "greeting")
            
            # Note: _synthesize_and_send now handles:
            # - Pausing listening before TTS
            # - Waiting for TTS completion
            # - Natural pause for acknowledgment
            # - Resuming listening after pause
            
            # ========== PHASE 2: OPENING PROMPT ==========
            # 2. Send opening prompt (listening will be paused again)
            opening_prompt = self._get_opening_prompt()
            
            # 🔥 TRACK CONVERSATION - Opening prompt
            self.context.conversation_history.append({
                "turn": 0,
                "speaker": "assistant",
                "text": opening_prompt
            })
            self.context.full_conversation_text += f"Assistant: {opening_prompt}\n"
            
            logger.info(f"[ReceptionistFlow] 📢 Playing opening prompt (listening will be paused)...")
            await self._synthesize_and_send(opening_prompt, "opening_prompt")
            
            # Note: This also handles the pause/resume cycle
            
            self.context.state = "INQUIRY_TYPE"
            logger.info(f"[ReceptionistFlow] ✅ Greeting sequence complete")
            logger.info(f"[ReceptionistFlow] 🎤 Listening now ACTIVE - waiting for customer inquiry...")
            
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in greeting sequence: {e}", exc_info=True)
    
    async def process_customer_response(self, response_text: str) -> Optional[str]:
        """Process customer input and generate contextual response (non-blocking)
        
        🔥 FIXED: Properly routes queries:
        - Greeting queries → greeting response
        - Information queries (packages, tests, timing) → natural conversation with data
        - Booking queries → booking workflow
        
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
            logger.info(f"[ReceptionistFlow] Session: {self.call_id} (persistent)")
            logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")
            
            # 🔥 TRACK CONVERSATION - Customer input
            self.context.conversation_history.append({
                "turn": self.context.turn_count,
                "speaker": "customer",
                "text": response_text
            })
            self.context.full_conversation_text += f"Customer: {response_text}\n"
            
            # 🔥 NEW: Check if input is greeting-related and handle appropriately
            if self._is_greeting_query(response_text):
                logger.info(f"[ReceptionistFlow] 👋 Greeting-related query detected, responding with greeting response")
                greeting_response = await self._generate_greeting_response(response_text)
                
                if greeting_response:
                    logger.info(f"[ReceptionistFlow] 👋 Greeting response: {greeting_response[:60]}...")
                    
                    # Track in conversation history
                    self.context.conversation_history.append({
                        "turn": self.context.turn_count,
                        "speaker": "assistant",
                        "text": greeting_response
                    })
                    self.context.full_conversation_text += f"Assistant: {greeting_response}\n"
                    
                    # Play response via TTS
                    try:
                        await self._synthesize_and_send(greeting_response, "greeting")
                        logger.info(f"[ReceptionistFlow] ✅ Greeting response TTS complete, waiting for next query")
                    except Exception as tts_error:
                        logger.error(f"[ReceptionistFlow] ❌ Greeting TTS failed: {tts_error}")
                    
                    return greeting_response
            
            # 🔥 FIXED: Check if this is an INFORMATION query first (not booking)
            is_information_query = not await self._detect_booking_intent(response_text)
            
            # ========== 🔥 FIXED: INFORMATION QUERY HANDLING (NATURAL CONVERSATION) ==========
            if is_information_query:
                logger.info(f"[ReceptionistFlow] 💬 INFORMATION QUERY - treating as natural conversation (NOT booking)")
                logger.info(f"[ReceptionistFlow]    Query: '{response_text}'")
                
                # 🔥 ENHANCED: Improved query type detection with broader matching
                # Instead of restrictive keyword matching, now searches ALL data sources
                # and lets Vector DB determine relevance
                query_type_map = {
                    "package": any(word in response_text.lower() for word in ['package', 'checkup', 'wellness', 'health checkup']),
                    "test": any(word in response_text.lower() for word in ['test', 'blood', 'scan', 'lab', 'pathology', 'check', 'screening', 'एक्स रे', 'एक्सरे', 'x-ray', 'xray']),
                }
                
                # 🔥 FIX: Default to searching ALL data sources ("comprehensive")
                # This ensures we search tests, packages, AND FAQ for every query
                query_type = "package" if query_type_map["package"] else \
                             "test" if query_type_map["test"] else \
                             "comprehensive"  # Changed from "general" to "comprehensive"
                
                logger.info(f"[ReceptionistFlow] 🔍 Detected query type: {query_type}")
                
                # Build enhanced context from appropriate data sources
                context_data = await self._build_llm_context_for_query(
                    response_text,
                    self.language,
                    query_type
                )
                
                # 🔥 BUILD ENHANCED PROMPT WITH REAL DATA
                enhanced_prompt = None
                if context_data["enhanced_context"]:
                    # 🔥 NEW: Map "packet" terminology to "package" in customer query
                    normalized_query = response_text.replace("packet", "package").replace("Packet", "Package")
                    
                    enhanced_prompt = f"""[DATABASE CONTEXT - Real Data from Apollo Healthcare]
{context_data['enhanced_context']}

---
Customer Query ({self.language}): {normalized_query}
Query Type: {query_type}

Instructions:
- Use ONLY the real data provided above
- Provide specific test names, prices, and package details
- Never hallucinate or make up information
- Keep responses SHORT and CONCISE (2-3 sentences max)
- For female receptionist, use friendly professional tone
- Include pricing in local currency if mentioned in data
- When customer says "packet", they mean "package" - use proper terminology in response
"""
                    logger.info(f"[ReceptionistFlow] 📊 Enhanced prompt built with {len(context_data['relevant_data'])} data items")
                    logger.info(f"[ReceptionistFlow]    Original query: {response_text}")
                    logger.info(f"[ReceptionistFlow]    Normalized query: {normalized_query}")
                
                # Generate natural LLM response with enhanced context
                # 🔥 FIX: Pass skip_acknowledgment flag to skip prefix for natural queries
                routing_ctx = {"skip_acknowledgment": True}  # Don't add acknowledgement prefix for data-grounded responses
                response = await self._generate_contextual_response(response_text, enhanced_prompt, routing_ctx)
                
                if response:
                    logger.info(f"[ReceptionistFlow] 🤖 LLM Response (data-grounded): {response[:80]}...")
                    
                    # Track in conversation history
                    self.context.conversation_history.append({
                        "turn": self.context.turn_count,
                        "speaker": "assistant",
                        "text": response
                    })
                    self.context.full_conversation_text += f"Assistant: {response}\n"
                    
                    # Play response via TTS
                    try:
                        await self._synthesize_and_send(response, "natural_conversation")
                        logger.info(f"[ReceptionistFlow] ✅ Natural conversation TTS complete")
                    except Exception as tts_error:
                        logger.error(f"[ReceptionistFlow] ❌ Natural conversation TTS failed: {tts_error}")
                    
                    return response
            
            # ========== 🔥 BOOKING WORKFLOW INTEGRATION ==========
            
            # Check if booking workflow should be initiated
            if not self.booking_manager and not is_information_query:
                logger.info(f"[ReceptionistFlow] 🎯 BOOKING QUERY - Starting booking workflow")
                
                # Get caller number from call context (must be set by CallHandler)
                if not self.caller_number:
                    logger.warning(f"[ReceptionistFlow] ⚠️ No caller_number available, using placeholder")
                    self.caller_number = "+919999999999"
                
                # Initialize booking session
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
                        call_id=self.call_id,
                        tenant_id=actual_tenant_id,
                        caller_number=actual_caller_number,
                        language=self.language
                    )
                    
                    # 🔥 NEW: Log whether patient is existing or new for better diagnostics
                    if self.booking_manager.state.is_new_patient:
                        logger.info(f"[ReceptionistFlow] 🆕 NEW PATIENT detected")
                        logger.info(f"[ReceptionistFlow]    Will collect: name, age, gender, service, date, time")
                    else:
                        logger.info(f"[ReceptionistFlow] ✅ EXISTING PATIENT: {self.booking_manager.state.patient_name}")
                        logger.info(f"[ReceptionistFlow]    Age: {self.booking_manager.state.patient_age}, Gender: {self.booking_manager.state.patient_gender}")
                        logger.info(f"[ReceptionistFlow]    Skipping name/age/gender - proceed to service selection")
                        
                        # 🔥 NEW: Send personalized greeting for existing patient
                        patient_name = self.booking_manager.state.patient_name
                        welcome_msgs = {
                            'en': f"Welcome back! What would you like to book today?",
                            'hi': f"आपका स्वागत है! आज आप क्या बुक करना चाहते हैं?",
                            'bn': f"স্বাগতম! আজ আপনি কী বুক করতে চান?"
                        }
                        personalized_greeting = welcome_msgs.get(self.language, welcome_msgs['en'])
                        
                        # Save and send personalized greeting
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": personalized_greeting
                        })
                        self.context.full_conversation_text += f"Assistant: {personalized_greeting}\n"
                        
                        # Send TTS in background
                        try:
                            await self._synthesize_and_send(personalized_greeting, "personalized_greeting")
                        except Exception as tts_error:
                            logger.error(f"[ReceptionistFlow] ⚠️ Error sending personalized greeting: {tts_error}")
                    
                    logger.info(f"[ReceptionistFlow] ✅ Booking session initialized")
                except Exception as booking_init_error:
                    logger.error(f"[ReceptionistFlow] ❌ Could not initialize booking session: {booking_init_error}")
                    self.booking_manager = None
            
            # Process booking workflow if active
            if self.booking_manager:
                logger.info(f"[ReceptionistFlow] 📋 In booking workflow, phase: {self.booking_manager.state.phase.value}")
                
                # Process caller response
                try:
                    success, field_name, field_data = BookingWorkflowOrchestrator.process_caller_response(
                        manager=self.booking_manager,
                        caller_response=response_text
                    )
                    
                    if not success and field_name:
                        # 🔥 FIX: Check if farewell was detected
                        if field_name == "FAREWELL":
                            logger.warning(f"[ReceptionistFlow] 👋 Farewell detected - ending booking")
                            farewell_msg = {
                                'en': "Thank you for calling Apollo Healthcare. Have a great day!",
                                'hi': "Apollo Healthcare को कॉल करने के लिए धन्यवाद। आपका दिन शुभ हो!",
                                'bn': "Apollo Healthcare-তে কল করার জন্য ধন्যবাদ। আপনার দিন ভালো হোক!"
                            }
                            msg = farewell_msg.get(self.language, farewell_msg['en'])
                            await self._synthesize_and_send(msg, "farewell")
                            logger.info(f"[ReceptionistFlow] ✅ Call ended gracefully")
                            return msg
                        
                    # 🔥 PHASE 4 FIX: Check for slot availability retry (no slots on selected date)
                    if field_data and field_data.get('needs_retry'):
                        logger.warning(f"[ReceptionistFlow] ⚠️ Retry needed: {field_data.get('reason')}")
                        
                        if field_data.get('reason') == 'no_slots_available':
                            # No slots on that date - ask for alternative
                            message = field_data.get('message', 'Unfortunately no slots are available on that date.')
                            response = f"{message} Could you please choose a different date?"
                            logger.info(f"[ReceptionistFlow] 💡 Asking for alternative date: {response[:60]}...")
                        else:
                            # Generic retry
                            response = f"I'm sorry, could you please provide a different answer? {field_data.get('message', '')}"
                        
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": response
                        })
                        self.context.full_conversation_text += f"Assistant: {response}\n"
                        
                        # Save state to Redis
                        if self.redis_client:
                            BookingWorkflowOrchestrator.save_session_state(
                                self.booking_manager, self.redis_client
                            )
                        
                        # 🔥 CRITICAL FIX: Play retry message audio
                        logger.info(f"[ReceptionistFlow] 🎙️ BOOKING_RESPONSE: Starting TTS synthesis for retry")
                        logger.info(f"[ReceptionistFlow]    Response Text: '{response[:100]}'")
                        try:
                            await self._synthesize_and_send(response, "booking_retry")
                            logger.info(f"[ReceptionistFlow] ✅ BOOKING_RESPONSE: Retry message played successfully")
                        except Exception as retry_tts_error:
                            logger.error(f"[ReceptionistFlow] ❌ BOOKING_RESPONSE: Retry TTS FAILED: {retry_tts_error}")
                        
                        return response
                    
                    # 🔥 PHASE 4 FIX: Check if needs_suggestions flag is set
                        if field_data and field_data.get('needs_suggestions'):
                            logger.warning(f"[ReceptionistFlow] ⚠️ Booking intent detected but service not specific - providing suggestions")
                            from ..services.booking_context_manager import BookingContextManager
                            # Provide service suggestions to help caller specify service
                            response = BookingContextManager.get_service_suggestion_response(
                                self.booking_manager, 
                                self.language
                            )
                            logger.info(f"[ReceptionistFlow] 💡 Service suggestions (booking intent detected): {response[:60]}...")
                        # Field extraction failed - ask again with better response
                        elif field_name == 'selected_service':
                            logger.warning(f"[ReceptionistFlow] ⚠️ Could not extract {field_name}, providing suggestions")
                            from ..services.booking_context_manager import BookingContextManager
                            # Use service suggestion response instead of generic retry
                            response = BookingContextManager.get_service_suggestion_response(
                                self.booking_manager, 
                                self.language
                            )
                            logger.info(f"[ReceptionistFlow] 💡 Providing service suggestions: {response[:60]}...")
                        else:
                            logger.warning(f"[ReceptionistFlow] ⚠️ Could not extract {field_name}, asking again")
                            # Generic retry for other fields
                            next_q = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                            if next_q:
                                response = f"I'm sorry, could you repeat that? {next_q}"
                            else:
                                response = "I'm sorry, I didn't quite catch that. Could you repeat?"
                        
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": response
                        })
                        self.context.full_conversation_text += f"Assistant: {response}\n"
                        
                        # Save state to Redis
                        if self.redis_client:
                            BookingWorkflowOrchestrator.save_session_state(
                                self.booking_manager, self.redis_client
                            )
                        
                        # 🔥 CRITICAL FIX: Play extraction failure response audio
                        logger.info(f"[ReceptionistFlow] 🎙️ BOOKING_RESPONSE: Starting TTS for extraction failure")
                        logger.info(f"[ReceptionistFlow]    Response: '{response[:100]}'")
                        try:
                            await self._synthesize_and_send(response, "booking_extraction_failed")
                            logger.info(f"[ReceptionistFlow] ✅ BOOKING_RESPONSE: Extraction failure message played")
                        except Exception as extraction_tts_error:
                            logger.error(f"[ReceptionistFlow] ❌ BOOKING_RESPONSE: Extraction failure TTS FAILED: {extraction_tts_error}")
                        
                        return response
                    
                    # Check if ready for confirmation
                    if self.booking_manager.state.phase == BookingPhase.CONFIRMATION:
                        logger.info(f"[ReceptionistFlow] ✅ All details collected, confirming booking")
                        
                        # Persist booking to database
                        success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(
                            self.booking_manager
                        )
                        
                        if success:
                            # Generate confirmation message
                            confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(
                                self.booking_manager, details
                            )
                            
                            logger.info(f"[ReceptionistFlow] ✅ Booking confirmed: {booking_ref}")
                            
                            # 🔥 PHASE 6 FIX: Log booking confirmation to audit logger
                            from ..services.call_audit_logger import CallAuditLogger
                            CallAuditLogger.log_booking_confirmed(
                                call_id=self.booking_manager.state.call_id,
                                tenant_id=self.booking_manager.state.tenant_id,
                                booking_ref=booking_ref,
                                patient_name=self.booking_manager.state.patient_name,
                                service_name=self.booking_manager.state.selected_service_name,
                                booking_id=details.get('booking_id'),
                            )
                            
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count,
                                "speaker": "assistant",
                                "text": confirmation
                            })
                            self.context.full_conversation_text += f"Assistant: {confirmation}\n"
                            
                            # Clear booking manager (booking complete)
                            self.booking_manager = None
                            
                            # 🔥 CRITICAL FIX: Play confirmation audio
                            logger.info(f"[ReceptionistFlow] 🎙️ BOOKING_RESPONSE: Starting TTS for confirmation")
                            logger.info(f"[ReceptionistFlow]    Confirmation: '{confirmation[:100]}'")
                            try:
                                await self._synthesize_and_send(confirmation, "booking_confirmation")
                                logger.info(f"[ReceptionistFlow] ✅ BOOKING_RESPONSE: Confirmation played successfully")
                            except Exception as confirmation_tts_error:
                                logger.error(f"[ReceptionistFlow] ❌ BOOKING_RESPONSE: Confirmation TTS FAILED: {confirmation_tts_error}")
                            
                            return confirmation
                        else:
                            # Persistence failed
                            error_msg = "I'm sorry, I'm having trouble completing your booking. Please try again."
                            logger.error(f"[ReceptionistFlow] ❌ Booking persistence failed")
                            
                            self.context.conversation_history.append({
                                "turn": self.context.turn_count,
                                "speaker": "assistant",
                                "text": error_msg
                            })
                            self.context.full_conversation_text += f"Assistant: {error_msg}\n"
                            
                            logger.info(f"[ReceptionistFlow] 🎙️ BOOKING_RESPONSE: Starting TTS for error message")
                            logger.info(f"[ReceptionistFlow]    Error: '{error_msg[:100]}'")
                            # 🔥 CRITICAL FIX: Play error message audio
                            try:
                                await self._synthesize_and_send(error_msg, "booking_error")
                                logger.info(f"[ReceptionistFlow] ✅ BOOKING_RESPONSE: Error message played successfully")
                            except Exception as error_tts_error:
                                logger.error(f"[ReceptionistFlow] ❌ BOOKING_RESPONSE: Error message TTS FAILED: {error_tts_error}")
                            
                            return error_msg
                    
                    # Still collecting details - get next question
                    next_question = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                    
                    if next_question:
                        logger.info(f"[ReceptionistFlow] ❓ Next question: {next_question[:50]}...")
                        
                        self.context.conversation_history.append({
                            "turn": self.context.turn_count,
                            "speaker": "assistant",
                            "text": next_question
                        })
                        self.context.full_conversation_text += f"Assistant: {next_question}\n"
                        
                        # Save state to Redis for next turn
                        if self.redis_client:
                            BookingWorkflowOrchestrator.save_session_state(
                                self.booking_manager, self.redis_client
                            )
                        
                        # 🔥 CRITICAL FIX: PLAY AUDIO for booking workflow responses
                        # This was missing - booking responses were generated but not played!
                        logger.info(f"[ReceptionistFlow] 🎙️ BOOKING_RESPONSE: Starting TTS synthesis")
                        logger.info(f"[ReceptionistFlow]    Call ID: {self.call_id}")
                        logger.info(f"[ReceptionistFlow]    Language: {self.language}")
                        logger.info(f"[ReceptionistFlow]    Response Text: '{next_question[:100]}'")
                        
                        try:
                            logger.info(f"[ReceptionistFlow] ⏳ BOOKING: Calling _synthesize_and_send with await...")
                            await self._synthesize_and_send(next_question, "booking_question")
                            logger.info(f"[ReceptionistFlow] ✅ BOOKING_RESPONSE: TTS synthesis and playback COMPLETE")
                            logger.info(f"[ReceptionistFlow]    Status: Response played successfully")
                            logger.info(f"[ReceptionistFlow]    Next: Listening resumed for caller response")
                        except Exception as booking_tts_error:
                            logger.error(f"[ReceptionistFlow] ❌ BOOKING_RESPONSE: TTS synthesis FAILED")
                            logger.error(f"[ReceptionistFlow]    Error: {booking_tts_error}")
                            logger.error(f"[ReceptionistFlow]    Type: {type(booking_tts_error).__name__}")
                            import traceback
                            logger.error(f"[ReceptionistFlow]    Traceback: {traceback.format_exc()}")
                        
                        logger.info(f"[ReceptionistFlow] 📋 Returning from booking workflow")
                        return next_question
                        
                except Exception as booking_process_error:
                    logger.error(f"[ReceptionistFlow] ❌ Error in booking workflow: {booking_process_error}", exc_info=True)
                    # Clear booking manager on error
                    self.booking_manager = None
            
            # ========== END BOOKING WORKFLOW ==========
            
            # If not in booking workflow, use normal LLM response
            logger.info(f"[ReceptionistFlow] 🤖 Using normal LLM response")
            response = await self._generate_contextual_response(response_text)
            
            logger.info(f"[ReceptionistFlow] 🤖 AI response: {response[:60]}..." if response else "No response")
            logger.info(f"[ReceptionistFlow] 📋 Context state: {self.context.state}")
            if self.context.customer_name:
                logger.info(f"[ReceptionistFlow] 👤 Customer: {self.context.customer_name}")
            if self.context.selected_package:
                logger.info(f"[ReceptionistFlow] 📦 Package: {self.context.selected_package}")
            
            # 🔥 TRACK CONVERSATION - AI response
            if response:
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": response
                })
                self.context.full_conversation_text += f"Assistant: {response}\n"
            
            # 🔥 CRITICAL FIX #1: AWAIT TTS completion before returning control
            # The old code used asyncio.ensure_future() which was fire-and-forget
            # This caused the orchestrator to loop back to listening BEFORE TTS completed
            # Result: TTS audio was captured by the next STT window, corrupting transcription
            if response:
                logger.info(f"[ReceptionistFlow] 📢 Starting TTS synthesis and playback for response...")
                logger.info(f"[ReceptionistFlow]    Text: {response[:80]}...")
                
                # AWAIT completion - do NOT use asyncio.ensure_future()
                # This ensures TTS, audio conversion, and RTP transmission ALL complete
                # before returning control to orchestrator
                try:
                    await self._synthesize_and_send(response, "contextual")
                    logger.info(f"[ReceptionistFlow] ✅ TTS synthesis and playback COMPLETE")
                except Exception as tts_error:
                    logger.error(f"[ReceptionistFlow] ❌ TTS playback failed: {tts_error}", exc_info=True)
                    # Even if TTS fails, response was returned to orchestrator for display
            else:
                logger.info(f"[ReceptionistFlow] ⚠️ No response text to send")
            
            return response
            
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error processing response: {e}", exc_info=True)
            # Return fallback response
            fallback = "I didn't quite catch that. Could you please repeat?"
            self.context.conversation_history.append({
                "turn": self.context.turn_count,
                "speaker": "assistant",
                "text": fallback
            })
            self.context.full_conversation_text += f"Assistant: {fallback}\n"
            return fallback
    
    async def _build_llm_context_for_query(self, customer_input: str, language: str, query_type: str) -> Dict[str, Any]:
        """
        🔥 ENHANCED: Build complete LLM context based on query type
        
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
        import random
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
            
            # ========== STEP 1: SYNTHESIZE TTS (DON'T GATE YET) ==========
            # Keep audio ungated so caller can speak during synthesis
            logger.info(f"[ReceptionistFlow] 🎤 Calling TTS service to synthesize audio...")
            logger.info(f"[ReceptionistFlow]    ℹ️ Audio input OPEN - caller can respond during synthesis")
            logger.info(f"[ReceptionistFlow] [VOICE-DEBUG] TTS Request: purpose={purpose}, text_len={len(text)}, language={self.language}")
            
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
                # 🔥 CRITICAL FIX: Handle language violation by generating proper language response
                if result.get('language_violation'):
                    logger.error(f"[ReceptionistFlow] ❌ LANGUAGE VIOLATION: Response contains too much English ({result.get('english_ratio', 0):.1%})")
                    logger.error(f"[ReceptionistFlow]    Original text: '{result.get('text', '')[:100]}...'")
                    logger.warning(f"[ReceptionistFlow] 🔄 Regenerating response in proper language...")
                    
                    # Generate fallback response in correct language
                    if self.language == "hi":
                        fallback_text = "कृपया क्षमा करें। एक तकनीकी समस्या आई है। कृपया दोबारा कोशिश करें।"
                    elif self.language == "bn":
                        fallback_text = "দুঃখিত। একটি প্রযুক্তিগত সমস্যা হয়েছে। দয়া করে আবার চেষ্টা করুন।"
                    else:
                        fallback_text = "I apologize. We're having a technical issue. Please try again."
                    
                    logger.info(f"[ReceptionistFlow] 📝 Using fallback response: '{fallback_text}'")
                    
                    # Retry TTS with fallback text
                    result = await self.tts_service.convert_response_to_speech(
                        call_id=self.call_id,
                        text=fallback_text,
                        language=self.language,
                        voice=self.voice_config['voice'],
                        timeout_seconds=15
                    )
                    
                    if not result.get('success'):
                        pipeline_logger.end_stage(ResponsePipelineStage.TTS_REQUEST, 
                                                 error=f"TTS failed even with fallback: {result.get('error', 'unknown error')}")
                        logger.error(f"[ReceptionistFlow] ❌ TTS failed even with fallback: {result.get('error', 'unknown error')}")
                        return
                    else:
                        logger.info(f"[ReceptionistFlow] ✅ Fallback TTS succeeded")
                else:
                    pipeline_logger.end_stage(ResponsePipelineStage.TTS_REQUEST, 
                                             error=result.get('error', 'unknown error'))
                    logger.error(f"[ReceptionistFlow] ❌ TTS failed: {result.get('error', 'unknown error')}")
                    return
            
            audio_data = result.get('audio_data')
            audio_duration_ms = result.get('duration_ms', len(text) * 15)
            audio_size_bytes = result.get('audio_size_bytes', 0)
            
            # 🔥 CRITICAL CHECK: Verify audio_data exists and is not empty
            if not audio_data or len(audio_data) == 0:
                logger.error(f"[ReceptionistFlow] ❌ CRITICAL: TTS returned success but audio_data is empty!")
                logger.error(f"[ReceptionistFlow]    audio_data type: {type(audio_data)}")
                logger.error(f"[ReceptionistFlow]    audio_data length: {len(audio_data) if audio_data else 'None'}")
                return
            
            pipeline_logger.end_stage(ResponsePipelineStage.TTS_REQUEST, {
                "audio_size": audio_size_bytes,
                "duration_ms": audio_duration_ms
            })
            logger.info(f"[ReceptionistFlow] ✅ Audio created: {audio_size_bytes} bytes, duration: {audio_duration_ms}ms")
            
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
                logger.warning(f"[ReceptionistFlow] ⚠️ No audio data from TTS")
            
            # ========== STEP 4: WAIT FOR PLAYBACK TO COMPLETE (MINIMAL WAIT) ==========
            # 🔥 OPTIMIZED: Minimal wait for immediate listening resume
            # Audio input remains GATED during playback duration only
            # This prevents background noise while response plays
            # Then immediately resumes listening for next caller input
            
            pipeline_logger.start_stage(ResponsePipelineStage.PLAYBACK_WAIT, {
                "expected_duration_ms": audio_duration_ms + 50
            })
            
            logger.info(f"[ReceptionistFlow] ⏳ PHASE 2: Audio playback in progress...")
            logger.info(f"[ReceptionistFlow]    Expected audio duration: {audio_duration_ms}ms")
            logger.info(f"[ReceptionistFlow]    🔇 Audio input remains GATED during playback")
            
            # 🔥 OPTIMIZED: Minimal buffer (50ms) instead of 300ms
            # This ensures immediate listening resume after audio finishes
            # 50ms buffer only accounts for minimal codec/network variance
            playback_wait_ms = audio_duration_ms + 50  # Only 50ms buffer (10x faster than before)
            await asyncio.sleep(playback_wait_ms / 1000.0)
            
            logger.info(f"[ReceptionistFlow] ✅ Audio playback complete (waited {playback_wait_ms}ms)")
            logger.info(f"[ReceptionistFlow]    No wait — resuming listening immediately")
            pipeline_logger.end_stage(ResponsePipelineStage.PLAYBACK_WAIT)
            logger.info(f"[ReceptionistFlow] ✅ Ready for next caller input (buffered audio during playback)")
            
            # ========== STEP 5: RESUME LISTENING AFTER PLAYBACK ==========
            # Only resume listening AFTER audio has fully played
            # This prevents next STT window from capturing TTS audio
            pipeline_logger.start_stage(ResponsePipelineStage.LISTENING_RESUME)
            
            if audio_session:
                await audio_session.unlock_audio_input_atomic()
                
                # 🔥 CRITICAL FIX: FLUSH BUFFERED AUDIO CAPTURED DURING PLAYBACK
                # Audio that came in while gate was up must be discarded
                # This prevents "background voice during response playback" from being transcribed
                try:
                    from ..stt.audio_buffer import get_audio_stream_buffer
                    stream_buffer = get_audio_stream_buffer()
                    buffer = stream_buffer.get_buffer(self.call_id)
                    if buffer:
                        frame_count_before = buffer.get_frame_count()
                        buffer.clear()
                        frame_count_after = buffer.get_frame_count()
                        logger.info(f"[ReceptionistFlow] 🔄 STT BUFFER FLUSHED after TTS playback")
                        logger.info(f"[ReceptionistFlow]    ├─ Buffered frames discarded: {frame_count_before}")
                        logger.info(f"[ReceptionistFlow]    ├─ Buffer now clean: {frame_count_after == 0}")
                        logger.info(f"[ReceptionistFlow]    └─ Reason: Prevent background audio from TTS playback being transcribed")
                except Exception as buffer_flush_error:
                    logger.warning(f"[ReceptionistFlow] ⚠️ Could not flush STT buffer: {buffer_flush_error}")
                
                # 🔥 NEW: Brief settling period (200ms) for audio buffer to stabilize
                # This ensures fresh caller audio starts arriving cleanly after TTS ends
                # Prevents the STT silence timer from getting confused by TTS remnants
                await asyncio.sleep(0.2)
                logger.info(f"[ReceptionistFlow] ⏳ Buffer settling complete (200ms)")
                
                pipeline_logger.end_stage(ResponsePipelineStage.LISTENING_RESUME)
                logger.info(f"[ReceptionistFlow] 🔊 Audio input UNBLOCKED - listening RESUMED!")
                logger.info(f"[ReceptionistFlow]    ├─ ✅ Caller can now speak or interrupt")
                logger.info(f"[ReceptionistFlow]    ├─ ℹ️ STT window clean - no TTS audio captured")
                logger.info(f"[ReceptionistFlow]    └─ ✅ Buffered frames cleared - only fresh caller speech accepted")
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in TTS: {e}", exc_info=True)
            if audio_session:
                await audio_session.unlock_audio_input_atomic()
                logger.info(f"[ReceptionistFlow] 🔊 Audio input UNBLOCKED after error")

    def _is_greeting_query(self, customer_input: str) -> bool:
        """
        Detect if customer input is greeting-related (hello, hi, greetings, etc.)
        
        Args:
            customer_input: Customer's transcribed text
        
        Returns:
            True if greeting-related, False otherwise
        """
        greeting_keywords = [
            'hello', 'hi', 'hey', 'greetings', 'good morning', 'good afternoon',
            'good evening', 'howdy', 'namaste', 'namaskar', 'hello there',
            'hi there', 'hey there', 'how are you', 'how are you doing',
            'what\'s up', 'whats up', 'yo', 'hola', 'bonjour',
            'नमस्ते', 'नमस्कार', 'कैसे हो', 'आप कैसे हैं',
            'নমস্কার', 'হ্যালো', 'কেমন আছেন'
        ]
        
        lower_input = customer_input.lower().strip()
        
        # Check if input contains or starts with greeting keywords
        for keyword in greeting_keywords:
            if keyword in lower_input or lower_input.startswith(keyword):
                # Make sure it's not part of a longer sentence about booking
                booking_keywords = ['book', 'appointment', 'test', 'package', 'slot', 'schedule']
                has_booking_intent = any(book_kw in lower_input for book_kw in booking_keywords)
                
                if not has_booking_intent:
                    logger.info(f"[ReceptionistFlow] 👋 Greeting detected: '{customer_input}'")
                    return True
        
        return False
    
    async def _generate_greeting_response(self, customer_input: str) -> Optional[str]:
        """
        Generate appropriate greeting response
        
        Args:
            customer_input: Customer's greeting input
        
        Returns:
            Greeting response text
        """
        try:
            # Simple contextual greeting response
            greeting_responses = {
                "en": [
                    "Hello! Welcome to Apollo Healthcare. How can I help you today?",
                    "Hi there! Welcome to Apollo Healthcare. What brings you today?",
                    "Hello! Thanks for calling Apollo Healthcare. How can I assist you?",
                    "Welcome! I'm here to help. What can I do for you today?"
                ],
                "hi": [
                    "नमस्ते! Apollo Healthcare में आपका स्वागत है। आज आप कैसे मदद ले सकते हैं?",
                    "हाय! Apollo Healthcare में आपका स्वागत है। आप आज के लिए क्या लाना चाहते हैं?",
                    "नमस्कार! मैं यहाँ हूँ आपकी मदद करने के लिए। क्या मैं आपकी सहायता कर सकती हूँ?"
                ],
                "bn": [
                    "নমস্কার! Apollo Healthcare-এ আপনাকে স্বাগতম। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?",
                    "হ্যালো! Apollo Healthcare-এ আপনাকে স্বাগতম। আজ আপনি কীভাবে সেবা নিতে চান?",
                    "স্বাগতম! আমি এখানে আপনাকে সাহায্য করতে এসেছি। আপনি আজ কী চান?"
                ]
            }
            
            import random
            lang = self.language if self.language in greeting_responses else "en"
            responses = greeting_responses[lang]
            
            # If patient name is known, personalize the greeting
            if self.context.customer_name:
                if lang == "en":
                    return f"Hello, {self.context.customer_name}! Welcome back to Apollo Healthcare. How can I help you today?"
                elif lang == "hi":
                    return f"नमस्ते, {self.context.customer_name}! Apollo Healthcare में आपका स्वागत है। आज आप कैसे मदद ले सकते हैं?"
                elif lang == "bn":
                    return f"নমস্কার, {self.context.customer_name}! Apollo Healthcare-এ আপনাকে স্বাগতম। আজ আপনি কীভাবে সাহায্য চান?"
            
            return random.choice(responses)
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error generating greeting response: {e}")
            return "Hello! Welcome to Apollo Healthcare. How can I help you?"
    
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
        tenant_id: Tenant ID for multi-tenancy
    
    Returns:
        ReceptionistFlow instance
    """
    if call_id not in _active_conversations:
        _active_conversations[call_id] = ReceptionistFlow(call_id, language, tenant_id)
    
    return _active_conversations[call_id]


def cleanup_conversation(call_id: str):
    """Clean up conversation after call ends"""
    if call_id in _active_conversations:
        logger.info(f"[ReceptionistFlow] Cleaning up conversation for {call_id}")
        del _active_conversations[call_id]
