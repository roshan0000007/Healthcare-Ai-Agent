"""
🎙️ RECEPTIONIST CONVERSATION FLOW ORCHESTRATOR
Manages smooth, zero-delay conversations in female voice (Priya)
No awkward pauses, natural transitions, progressive information gathering
"""

import logging
import asyncio
from typing import Dict, Optional, List, Any
from dataclasses import dataclass, field
from datetime import datetime

from ..config import (
    RECEPTIONIST_FLOW,
    RECEPTIONIST_VOICE,
    CONVERSATION_TIMINGS,
    QUICK_RESPONSES,
)
from ..tts import get_tts_service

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
    
    def __init__(self, call_id: str, language: str = "en"):
        """Initialize receptionist for a call
        
        Args:
            call_id: Unique call identifier
            language: Conversation language ('en', 'hi', 'bn')
        """
        self.call_id = call_id
        self.language = language
        self.context = ConversationContext(call_id=call_id, language=language)
        self.tts_service = get_tts_service()
        self.flow_config = RECEPTIONIST_FLOW.get(language, RECEPTIONIST_FLOW['en'])
        self.voice_config = RECEPTIONIST_VOICE.get(language, RECEPTIONIST_VOICE['en'])
        self.timings = CONVERSATION_TIMINGS
        
        logger.info(f"[ReceptionistFlow] Initialized for call {call_id} in {language}")
    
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
            
            # Determine context and generate response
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
            
            # Send response (fire-and-forget, non-blocking)
            # _synthesize_and_send now handles:
            # - Pausing listening before TTS
            # - Playing TTS audio
            # - Waiting for completion
            # - Natural pause
            # - Resuming listening
            if response:
                # 🔥 FIX: Use asyncio.ensure_future to guarantee execution
                # and store reference to prevent premature garbage collection
                logger.info(f"[ReceptionistFlow] 📢 Scheduling TTS task for response: {response[:60]}...")
                task = asyncio.ensure_future(
                    self._synthesize_and_send(response, "contextual")
                )
                logger.info(f"[ReceptionistFlow] ✅ TTS task created: {task}")
                logger.info(f"[ReceptionistFlow] 📋 Task status will be tracked in background")
            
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
                    redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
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
                logger.info(f"[ReceptionistFlow] 🤖 Calling LLM with context:")
                logger.info(f"[ReceptionistFlow]    ├─ Tenant ID: {tenant_id}")
                logger.info(f"[ReceptionistFlow]    ├─ Language: {self.language}")
                logger.info(f"[ReceptionistFlow]    ├─ Customer input: '{customer_input}'")
                logger.info(f"[ReceptionistFlow]    ├─ Conversation history: {len(conversation_history)} messages")
                logger.info(f"[ReceptionistFlow]    └─ Call ID: {self.call_id}")
                
                ai_response, updated_history = ConversationManager.process_message(
                    call_id=self.call_id,
                    tenant_id=tenant_id,
                    language=self.language,
                    caller_text=customer_input,
                    conversation_history=conversation_history
                )
                
                logger.info(f"[ReceptionistFlow] ✅ LLM Response Generated: '{ai_response[:60]}...'")
                logger.info(f"[ReceptionistFlow]    Updated history: {len(updated_history)} messages (was {len(conversation_history)})")
                
                # 🔥 FIX: Save updated conversation history back to Redis
                try:
                    redis_client = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, decode_responses=True)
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
                
                return ai_response
        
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
        """Synthesize text to speech and send to caller (non-blocking)
        
        🔇 PAUSE LISTENING DURING TTS PLAYBACK:
        - Pause: Gate audio input before TTS starts
        - Play: TTS audio streams to caller
        - Wait: Wait for TTS to complete + natural pause
        - Resume: Unlock audio input for next customer response
        
        🔥 CRITICAL FIX: Now properly transmits audio to caller via RTP
        """
        audio_session = None
        try:
            if not text or not self.tts_service:
                logger.warning(f"[ReceptionistFlow] ⚠️  TTS skipped: text={bool(text)}, tts_service={bool(self.tts_service)}")
                return
            
            logger.info(f"[ReceptionistFlow] 🎵 TTS task starting: {purpose} ({len(text)} chars)")
            logger.info(f"[ReceptionistFlow]    Text preview: {text[:80]}...")
            
            # ========== STEP 1: PAUSE LISTENING (gate audio input) ==========
            # Import here to avoid circular imports
            from ..voice.audio_session import get_audio_session
            
            audio_session = await get_audio_session(self.call_id)
            if audio_session and not audio_session.audio_input_gated:
                audio_session.gate_audio_input()
                logger.info(f"[ReceptionistFlow] 🔇 Listening PAUSED - gating audio input during TTS")
            
            # ========== STEP 2: SYNTHESIZE TTS ==========
            # Use pre-cached DTMF prompts if available
            # Otherwise, synthesize on-demand
            logger.info(f"[ReceptionistFlow] 🎤 Calling TTS service to synthesize audio...")
            result = await self.tts_service.convert_response_to_speech(
                call_id=self.call_id,
                text=text,
                language=self.language,
                voice=self.voice_config['voice'],
                timeout_seconds=15  # 15-second max (pre-cached preferred but allow time for API)
            )
            
            logger.info(f"[ReceptionistFlow] 📊 TTS result: {result.get('success', False)}")
            if not result.get('success'):
                logger.error(f"[ReceptionistFlow] ❌ TTS failed: {result.get('error', 'unknown error')}")
                # Resume listening even if TTS failed
                if audio_session:
                    audio_session.unlock_audio_input()
                    logger.info(f"[ReceptionistFlow] 🔊 Listening RESUMED after TTS failure")
                return
            
            if result.get('success'):
                audio_data = result.get('audio_data')
                audio_duration_ms = result.get('duration_ms', len(text) * 15)
                logger.info(f"[ReceptionistFlow] ✅ Audio created: {result.get('audio_size_bytes', 0)} bytes, duration: {audio_duration_ms}ms")
                
                # 🔥 CRITICAL FIX: Send audio to caller via RTP BEFORE waiting
                # This ensures audio is queued for transmission immediately
                if audio_data:
                    try:
                        from ..services.media_service import get_media_service
                        
                        logger.info(f"[ReceptionistFlow] 📡 Preparing RTP transmission...")
                        media_service = get_media_service()
                        if media_service:
                            logger.info(f"[ReceptionistFlow] ✅ Media service obtained")
                            media_session = await media_service.get_session(self.call_id)
                            
                            if media_session:
                                logger.info(f"[ReceptionistFlow] 📡 Media session found, sending {len(audio_data)} bytes via RTP...")
                                transmitted = await media_session.send_audio_response(audio_data)
                                
                                if transmitted:
                                    logger.info(f"[ReceptionistFlow] ✅ Audio successfully transmitted to caller via RTP")
                                else:
                                    logger.error(f"[ReceptionistFlow] ❌ Failed to transmit audio to caller (send_audio_response returned False)")
                            else:
                                logger.error(f"[ReceptionistFlow] ❌ No media session found for {self.call_id}")
                                logger.warning(f"[ReceptionistFlow] ⚠️  Audio will NOT be played to caller without media session")
                        else:
                            logger.error(f"[ReceptionistFlow] ❌ Media service not available")
                            logger.warning(f"[ReceptionistFlow] ⚠️  Audio will NOT be played to caller without media service")
                    
                    except Exception as rtp_error:
                        logger.error(f"[ReceptionistFlow] ❌ Error sending audio via RTP: {rtp_error}", exc_info=True)
                else:
                    logger.warning(f"[ReceptionistFlow] ⚠️ No audio data returned from TTS (empty audio_data)")
                
                # ========== STEP 3: WAIT FOR TTS COMPLETION ==========
                # Wait for audio duration + 200ms buffer
                tts_wait_time = (audio_duration_ms / 1000.0) + 0.2
                logger.info(f"[ReceptionistFlow] ⏳ Waiting {tts_wait_time:.2f}s for TTS to complete...")
                await asyncio.sleep(tts_wait_time)
                
                # ========== STEP 4: ADD NATURAL PAUSE (listening window) ==========
                # Add timing delay based on response type (let caller acknowledge)
                pause_duration = 0.0
                
                if purpose == "greeting":
                    # After greeting, wait for customer acknowledgment
                    pause_duration = self.timings['greeting_to_opening']
                    logger.info(f"[ReceptionistFlow] ⏸️  Listening pause (greeting): {pause_duration}s for customer acknowledgment")
                
                elif purpose == "opening_prompt":
                    # After opening, wait for response
                    pause_duration = self.timings['between_prompts']
                    logger.info(f"[ReceptionistFlow] ⏸️  Listening pause (opening): {pause_duration}s")
                
                elif purpose == "contextual":
                    # After contextual response, quick pause before listening
                    pause_duration = self.timings['thinking_pause']
                    logger.info(f"[ReceptionistFlow] ⏸️  Listening pause (response): {pause_duration}s before resuming")
                
                else:
                    # Default pause
                    pause_duration = 0.3
                    logger.info(f"[ReceptionistFlow] ⏸️  Listening pause (default): {pause_duration}s")
                
                await asyncio.sleep(pause_duration)
                
                # ========== STEP 5: RESUME LISTENING (unlock audio input) ==========
                if audio_session:
                    audio_session.unlock_audio_input()
                    logger.info(f"[ReceptionistFlow] 🔊 Listening RESUMED - audio input unblocked")
                    logger.info(f"[ReceptionistFlow] ✅ Ready for customer response (listening window: {self.timings['listening_window_ms']}ms)")
            
            else:
                logger.warning(f"[ReceptionistFlow] ⚠️ TTS failed: {result.get('error')}")
                # Resume listening even if TTS failed
                if audio_session:
                    audio_session.unlock_audio_input()
                    logger.info(f"[ReceptionistFlow] 🔊 Listening RESUMED after TTS failure")
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in TTS: {e}", exc_info=True)
            # Resume listening on error
            if audio_session:
                audio_session.unlock_audio_input()
                logger.info(f"[ReceptionistFlow] 🔊 Listening RESUMED after error")
    
    def get_context_snapshot(self) -> Dict[str, Any]:
        """Get current conversation context for logging/debugging"""
        return self.context.to_dict()


# ============================================================
# GLOBAL CONVERSATION MANAGER
# ============================================================
_active_conversations: Dict[str, ReceptionistFlow] = {}


def get_receptionist_flow(call_id: str, language: str = "en") -> ReceptionistFlow:
    """Get or create receptionist flow for a call
    
    Args:
        call_id: Unique call identifier
        language: Conversation language
    
    Returns:
        ReceptionistFlow instance
    """
    if call_id not in _active_conversations:
        _active_conversations[call_id] = ReceptionistFlow(call_id, language)
    
    return _active_conversations[call_id]


def cleanup_conversation(call_id: str):
    """Clean up conversation after call ends"""
    if call_id in _active_conversations:
        logger.info(f"[ReceptionistFlow] Cleaning up conversation for {call_id}")
        del _active_conversations[call_id]
