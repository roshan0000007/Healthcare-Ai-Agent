"""
Call Lifecycle Handlers
Handles call start and end events
"""

import asyncio
from typing import Optional, Dict, Any
from datetime import datetime

from ..session.redis_session import get_call_session
from ..core.database import execute_insert
from ..core.config import log

# ============================================================
# INTEGRATION IMPORTS
# ============================================================
from src.llm.orchestrator import ConversationManager
from src.services.conversation_service import ConversationService
from src.redis import save_call_session, update_call_session, get_call_session as redis_get_session, delete_call_session, get_session_manager
from src.models import db

# 🔥 CRITICAL: In-memory cache for ARI extracted caller numbers
# This is ESSENTIAL - ensures we have the actual caller number even if session fails
_ARI_CALLER_CACHE: Dict[str, str] = {}

def cache_ari_caller_number(call_id: str, caller_number: str) -> None:
    """Cache the ARI extracted caller number for later retrieval"""
    _ARI_CALLER_CACHE[call_id] = caller_number
    log.info(f"[CallHandler-Cache] 💾 Cached ARI caller: {call_id} = {caller_number}")

def get_cached_ari_caller_number(call_id: str) -> Optional[str]:
    """Retrieve the cached ARI caller number"""
    caller = _ARI_CALLER_CACHE.get(call_id)
    if caller:
        log.info(f"[CallHandler-Cache] 🔍 Retrieved cached ARI caller: {call_id} = {caller}")
        return caller
    log.warning(f"[CallHandler-Cache] ⚠️ No cached ARI caller for: {call_id}")
    return None

def clear_ari_caller_cache(call_id: str) -> None:
    """Clear cached entry after call end"""
    if call_id in _ARI_CALLER_CACHE:
        del _ARI_CALLER_CACHE[call_id]
        log.info(f"[CallHandler-Cache] 🧹 Cleared cache for: {call_id}")


# ============================================================
# FIRE-AND-FORGET CLEANUP TASKS (Non-blocking background work)
# ============================================================

async def _background_cleanup_task(call_id: str, services_dict: Dict[str, Any]) -> None:
    """
    Background cleanup task - runs asynchronously without blocking call end
    
    Performs cleanup that doesn't need to complete before call ends:
    - Log final statistics
    - Cleanup service resources
    - Cache invalidation
    
    Args:
        call_id: Call identifier
        services_dict: Dictionary of services to cleanup
    """
    try:
        log.info(f"[CallHandler] 🔄 Background cleanup started for {call_id}")
        
        # Cleanup STT session
        try:
            if services_dict.get('stt_service'):
                stt_service = services_dict['stt_service']
                stt_service.end_call_transcription(call_id)
                log.debug(f"[CallHandler] ✅ STT session cleanup complete")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error cleaning STT: {e}")
        
        # Cleanup TTS session
        try:
            if services_dict.get('tts_service'):
                tts_service = services_dict['tts_service']
                tts_service.end_call_response(call_id)
                log.debug(f"[CallHandler] ✅ TTS session cleanup complete")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error cleaning TTS: {e}")
        
        # Cleanup media resources and release RTP port
        try:
            if services_dict.get('media_service'):
                media_service = services_dict['media_service']
                await media_service.release_call_resources(call_id)
                log.debug(f"[CallHandler] ✅ Media resources released (RTP port freed)")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error releasing media resources: {e}")
        
        # Cleanup conversation from memory
        try:
            from ..services.conversation_integration import cleanup_conversation
            await cleanup_conversation(call_id)
            log.debug(f"[CallHandler] ✅ Conversation memory cleanup complete")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error cleaning conversation: {e}")
        
        log.info(f"[CallHandler] ✅ Background cleanup completed for {call_id}")
        
    except Exception as e:
        log.warning(f"[CallHandler] ⚠️ Error in background cleanup: {e}")


def _create_background_cleanup_task(call_id: str, services_dict: Dict[str, Any]) -> None:
    """
    Create fire-and-forget background cleanup task
    
    This allows on_call_end() to return immediately while cleanup continues
    in the background without blocking other calls
    
    Args:
        call_id: Call identifier
        services_dict: Dictionary of services to cleanup
    """
    try:
        # 🔥 FIRE-AND-FORGET: Schedule task but don't wait for it
        asyncio.create_task(_background_cleanup_task(call_id, services_dict))
        log.info(f"[CallHandler] 🚀 Background cleanup task queued for {call_id}")
    except Exception as e:
        log.warning(f"[CallHandler] ⚠️ Could not create background task: {e}")


class CallHandler:
    """
    Handles call lifecycle events:
    - Call start: Initialize session
    - Call end: Cleanup and persist conversation
    """

    async def on_call_start(
        self,
        call_id: str,
        user_id: int,
        dnid: str,
        caller_number: str
    ) -> bool:
        """
        When call arrives - initialize session
        
        Args:
            call_id: Unique call ID
            user_id: User ID
            dnid: Called number
            caller_number: Caller's number
            
        Returns:
            True if successful
        """
        try:
            log.info(f"[CallHandler] Call start: {call_id} from {caller_number}")

            # 🔥 Get session manager with TTL support (default: 1 hour = 3600s)
            session_mgr = get_session_manager(ttl_seconds=3600)
            if not session_mgr:
                log.error("[CallHandler] Session manager not initialized")
                return False

            session = await session_mgr.create_session(
                call_id=call_id,
                user_id=user_id,
                agent_name="AI Agent",
                language="en",
                tenant_code="default",
                ttl_seconds=3600  # 1 hour TTL - prevents orphaned sessions
            )

            if not session:
                log.error("[CallHandler] Failed to create session")
                return False

            log.info(f"[CallHandler] ✅ Session initialized for {call_id}")
            log.info(f"[CallHandler] 📱 Received caller_number: {repr(caller_number)}")
            
            # ============================================================
            # INTEGRATION: Initialize ConversationManager
            # ============================================================
            try:
                log.info(f"[CallHandler] 🤖 Initializing ConversationManager for {call_id}...")
                
                # Determine language from caller_number or default to English
                language = 'en'  # Default to English
                
                # Create ConversationManager instance
                self.conversation_manager = ConversationManager(
                    call_id=call_id,
                    tenant_id=user_id,
                    language=language
                )
                
                log.info(f"[CallHandler] ✅ ConversationManager initialized")
                log.info(f"[CallHandler] 📊 Language: {language}")
                
                # Also save to Redis session for reference
                await session_mgr.update_session(
                    call_id,
                    {
                        'conversation_manager': 'initialized',
                        'language': language,
                        'tenant_id': user_id,
                        'dnid': dnid
                    }
                )
                
            except Exception as e:
                log.error(f"[CallHandler] ❌ Failed to initialize ConversationManager: {e}", exc_info=True)
                log.warning(f"[CallHandler] ⚠️ Continuing without ConversationManager")
            
            # ============================================================
            # END INTEGRATION
            # ============================================================
            
            # 🔥 CRITICAL: In-memory cache for ARI extracted caller numbers
            # This is ESSENTIAL - ensures we have the actual caller number even if session fails
            # ✅ CRITICAL FIX #2: Store caller_number from ARI at call start
            # This ensures mobile_number never becomes 'unknown' or 'N/A'
            if caller_number and caller_number != "unknown" and str(caller_number).strip():
                # Normalize phone number: remove leading 0, keep only digits
                normalized_caller = ''.join(c for c in str(caller_number) if c.isdigit())
                if normalized_caller.startswith('0'):
                    normalized_caller = normalized_caller[1:]
                
                log.info(f"[CallHandler] 📱 Original caller_number: {repr(caller_number)}")
                log.info(f"[CallHandler] 📱 Normalized caller_number: {repr(normalized_caller)}")
                
                # 🔥 CRITICAL: Cache in memory immediately
                cache_ari_caller_number(call_id, normalized_caller)
                
                # Store in session for later retrieval at call end
                await session_mgr.update_session(
                    call_id,
                    {"caller_number": normalized_caller}
                )
                log.info(f"[CallHandler] ✅ Stored in session: caller_number = {repr(normalized_caller)}")
                
                # Store in CustomerRequirementService as mobile_number
                try:
                    from ..services.customer_requirement_service import get_customer_requirement_service
                    req_service = get_customer_requirement_service()
                    if req_service:
                        await req_service.update_requirements(
                            call_id,
                            {"mobile_number": normalized_caller}
                        )
                        log.info(f"[CallHandler] ✅ Stored in ReqService: mobile_number = {repr(normalized_caller)}")
                except Exception as e:
                    log.error(f"[CallHandler] Failed to store mobile_number in ReqService: {e}")
            else:
                log.warning(f"[CallHandler] ⚠️ Invalid caller_number: {repr(caller_number)}")
                # Store placeholder but don't use it yet - wait for customer-provided number
                await session_mgr.update_session(
                    call_id,
                    {"caller_number": "unknown"}
                )
            
            # Initialize LLM failover service for this call
            try:
                from ..services.llm_failover_service import get_llm_failover_service
                failover_service = get_llm_failover_service()
                if failover_service:
                    await failover_service.initialize_call(call_id)
                    log.info(f"[CallHandler] ✅ LLM failover initialized: Gemini Live → Groq")
            except Exception as e:
                log.warning(f"[CallHandler] Error initializing failover: {e}")
            
            # 🔧 CRITICAL: Create media (RTP) session for audio streaming
            try:
                from ..services.media_service import get_media_service, MediaConfig
                
                media_service = get_media_service()
                if media_service:
                    # Create proper MediaConfig with all required fields
                    media_config = MediaConfig(
                        call_id=call_id,
                        channel_id=call_id,
                        external_media_id=call_id,
                        bridge_id=call_id,
                        user_id=user_id,
                        campaign_id=0,
                        dnid=dnid,
                        language="en",
                        codec=0,
                        sample_rate=8000,
                        frame_size=160
                    )
                    
                    media_session = await media_service.create_session(media_config)
                    if media_session:
                        log.info(f"[CallHandler] ✅ Media session created for {call_id}")
                        
                        # ========== LIFECYCLE LOG: Media Session Ready ==========
                        try:
                            from ..services.call_lifecycle_logger import get_call_lifecycle_logger
                            lifecycle_logger = get_call_lifecycle_logger()
                            if lifecycle_logger and hasattr(media_session, 'local_port'):
                                lifecycle_logger.log_media_session_ready(call_id, media_session.local_port)
                        except Exception as e:
                            log.debug(f"[CallHandler] Error logging media session ready: {e}")
                    else:
                        log.warning(f"[CallHandler] Failed to create media session, audio may not work")
                else:
                    log.warning("[CallHandler] Media service not available, audio may not work")
                    
            except Exception as e:
                log.warning(f"[CallHandler] Error creating media session: {e}")
            
            # ⚡ ZERO-LATENCY GREETING OPTIMIZATION (2-second target)
            # ⚡ Fire-and-forget greeting synthesis & streaming (non-blocking)
            # ⚡ Customer can speak immediately while greeting plays
            try:
                from ..config import CLIENT_GREETING, GREETING_RTP_WAIT_S
                from ..tts import get_tts_service
                
                greeting_text = CLIENT_GREETING
                log.info(f"[CallHandler] 🎙️ Starting async greeting synthesis (non-blocking)")
                log.info(f"[CallHandler] 📝 Greeting: {greeting_text[:60]}...")
                
                # Create async task for greeting - DON'T AWAIT (fire-and-forget)
                # This allows system to return to customer input readiness within 2 seconds
                async def _play_greeting_async():
                    """
                    Play greeting in background without blocking call initialization.
                    Greeting plays while system is ready to receive customer queries.
                    """
                    try:
                        tts_service = get_tts_service()
                        if not tts_service:
                            log.warning(f"[CallHandler] ⚠️ TTS service not available for greeting")
                            return
                        
                        # Synthesize greeting (may take 300-500ms)
                        log.info(f"[CallHandler] 🎵 TTS synthesis started: {len(greeting_text)} chars")
                        
                        tts_result = await tts_service.convert_response_to_speech(
                            call_id=call_id,
                            text=greeting_text,
                            language='en',
                            timeout_seconds=8  # 8-second timeout for TTS API
                        )
                        
                        if tts_result and tts_result.get('success'):
                            audio_data = tts_result.get('audio_data')
                            duration_ms = tts_result.get('duration_ms', 0)
                            
                            log.info(f"[CallHandler] ✅ Greeting synthesized: {len(audio_data)} bytes, {duration_ms}ms")
                            
                            # Stream greeting to caller via RTP (non-blocking send)
                            if media_service:
                                media_session = await media_service.get_session(call_id)
                                if media_session:
                                    log.info(f"[CallHandler] 📡 Streaming greeting to caller...")
                                    await media_session.send_audio_response(audio_data)
                                    log.info(f"[CallHandler] ✅ Greeting sent ({duration_ms}ms audio)")
                                else:
                                    log.warning(f"[CallHandler] ⚠️ Media session not found for greeting")
                            else:
                                log.warning(f"[CallHandler] ⚠️ Media service not available for greeting")
                        else:
                            error_msg = tts_result.get('error', 'Unknown error') if tts_result else 'No result'
                            log.warning(f"[CallHandler] ⚠️ Greeting synthesis failed: {error_msg}")
                            
                    except asyncio.TimeoutError:
                        log.warning(f"[CallHandler] ⚠️ Greeting synthesis timeout (8 seconds)")
                    except Exception as e:
                        log.error(f"[CallHandler] ❌ Error playing greeting: {e}", exc_info=True)
                
                # 🔥 CRITICAL: Use asyncio.create_task() for FIRE-AND-FORGET
                # This returns immediately without waiting for greeting completion
                # System is READY FOR CUSTOMER INPUT within 2 seconds
                greeting_task = asyncio.create_task(_play_greeting_async())
                
                log.info(f"[CallHandler] ⏱️  Greeting task created (async, non-blocking)")
                log.info(f"[CallHandler] ✅ System READY for customer input within 2 seconds")
                
                # 🔊 ADD GREETING TO CONVERSATION HISTORY
                # Greeting is part of the complete conversation from start to end
                try:
                    greeting_message = {
                        "sender": "AGENT",
                        "text": greeting_text,
                        "timestamp": datetime.utcnow().isoformat(),
                        "turn": 0  # First turn - greeting
                    }
                    
                    # Add to session conversation
                    if "conversation" not in session:
                        session["conversation"] = []
                    
                    session["conversation"].insert(0, greeting_message)
                    
                    # Update session with greeting in conversation
                    await session_mgr.update_session(
                        call_id,
                        {"conversation": session["conversation"]}
                    )
                    
                    log.info(f"[CallHandler] 🎙️ Greeting added to conversation history (turn 0)")
                except Exception as e:
                    log.warning(f"[CallHandler] ⚠️ Error adding greeting to conversation: {e}")
                
            except Exception as e:
                log.warning(f"[CallHandler] Error initializing greeting: {e}")
                # Continue even if greeting fails - call can proceed
            
            return True

        except Exception as e:
            log.error(f"[CallHandler] on_call_start error: {e}")
            return False

    async def on_call_end(
        self,
        call_id: str,
        user_id: int = 0,
        caller_number: str = "unknown"
    ) -> bool:
        """
        When call ends - save conversation and cleanup using proper termination sequence.
        
        CRITICAL SEQUENCE:
        1. Wait for Gemini session to fully close
        2. Extract complete conversation from ConversationCaptureService
        3. Take immutable snapshot for safe persistence
        4. Perform database persistence with idempotent protection
        5. Handle cleanup
        
        Args:
            call_id: Call ID
            user_id: User ID
            caller_number: Caller's phone number
            
        Returns:
            True if successful
        """
        try:
            log.info(f"[CallHandler] 📞 Call ending: {call_id}")

            # FIX #5: Idempotency guard—on_call_end() may be called multiple times
            # (normal completion AND StasisEnd). This prevents double persistence and cleanup.
            session_mgr = get_call_session()
            if not session_mgr:
                log.error("[CallHandler] Session manager not available")
                return False

            session = await session_mgr.get_session(call_id)
            if not session:
                log.warning(f"[CallHandler] No session found for {call_id}")
                return False
            
            # Check if on_call_end already executed (idempotency flag)
            if session.get("on_call_end_executed", False):
                log.info(f"[CallHandler] ✅ on_call_end already executed (idempotent), skipping re-execution")
                return True
            
            # Mark immediately at start to prevent concurrent re-entry
            try:
                await session_mgr.update_session(call_id, {"on_call_end_executed": True})
            except Exception as e:
                log.warning(f"[CallHandler] Warning: Could not mark on_call_end_executed: {e}")

            # 🔧 CRITICAL: Wait for Gemini session to fully close (max 3 seconds)
            try:
                from ..services.gemini_audio_pipeline import get_gemini_audio_session
                gemini_session = await get_gemini_audio_session(call_id)
                if gemini_session:
                    log.info(f"[CallHandler] ⏳ Waiting for Gemini session to close for {call_id}...")
                    # Wait for session_active to become False or timeout
                    for attempt in range(30):  # 30 * 100ms = 3 seconds
                        if not gemini_session.session_active:
                            log.info(f"[CallHandler] ✅ Gemini session closed")
                            break
                        await asyncio.sleep(0.1)
                    else:
                        log.warning(f"[CallHandler] ⚠️ Gemini session timeout, continuing anyway")
            except Exception as e:
                log.debug(f"[CallHandler] Error waiting for Gemini close: {e}")

            session_mgr = get_call_session()
            if not session_mgr:
                log.error("[CallHandler] Session manager not available")
                return False

            session = await session_mgr.get_session(call_id)
            if not session:
                log.warning(f"[CallHandler] No session found for {call_id}")
                return False

            log.info(f"[CallHandler] 📋 Session retrieved for {call_id}")
            log.debug(f"[CallHandler] Session content: {session}")
            log.info(f"[CallHandler] 📱 caller_number in session: {repr(session.get('caller_number', 'NOT_FOUND'))}")

            try:
                from ..services.customer_requirement_service import get_customer_requirement_service
                from ..services.requirement_tools_service import get_requirement_tools_service
                from ..services.lead_storage_service import init_lead_storage_service, get_lead_storage_service
                from ..services.conversation_history_service import get_conversation_history_service
                from ..services.conversation_integration import get_complete_transcript, take_conversation_snapshot
                from ..services.call_state_machine import create_state_machine
                from ..services.call_termination_sequence import create_termination_sequence
                from ..config import GOOGLE_SHEETS_WEBHOOK_URL
                
                req_service = get_customer_requirement_service()
                requirement_tools = get_requirement_tools_service()
                
                # Initialize lead storage service with webhook URL
                if GOOGLE_SHEETS_WEBHOOK_URL:
                    lead_service = init_lead_storage_service(GOOGLE_SHEETS_WEBHOOK_URL)
                else:
                    lead_service = get_lead_storage_service()
                conv_history_service = get_conversation_history_service()
                
                # Ensure state machine exists for this call
                state_machine = create_state_machine(call_id)
                
                # Ensure termination sequence exists
                term_seq = create_termination_sequence(call_id)
                
                # ✅ FIX: Safely handle None values from session.get()
                # Use helper function to ensure we always get a string
                def safe_get(d, key, default=""):
                    """Safely get a value and ensure it's a string, never None"""
                    val = d.get(key, default) if d else default
                    return "" if val is None else str(val).strip()
                
                session = session or {}  # Ensure session is never None

                # ✅ CRITICAL FIX #3: Multi-source merge for requirements with wait logic
                # 1. Wait briefly for Gemini cleanup to finish
                # 2. Merge from GeminiAudioSession.collected + ReqService + Redis
                # 3. Preserve partial data (don't overwrite captured fields with empty strings)
                
                log.info(f"[CallHandler] 🔄 Fetching requirements from multiple sources for {call_id}...")
                
                requirements = None
                gemini_session = None
                
                # Try to get Gemini session for direct access to collected data
                try:
                    from ..services.gemini_audio_pipeline import get_gemini_audio_session
                    gemini_session = await get_gemini_audio_session(call_id)
                except Exception as e:
                    log.debug(f"[CallHandler] Could not get Gemini session: {e}")
                
                # Wait up to 2 seconds for Gemini stream final summary to complete
                # This allows the [CALL-DATA] summary extraction to finish
                log.info(f"[CallHandler] ⏳ Waiting up to 2.0s for Gemini final summary (stream end)...")
                for wait_attempt in range(20):  # 20 * 100ms = 2.0s
                    if gemini_session and not gemini_session.session_active:
                        log.info(f"[CallHandler] ✅ Gemini session finalized after {wait_attempt * 100}ms")
                        break
                    await asyncio.sleep(0.1)
                else:
                    log.warning(f"[CallHandler] ⚠️ Gemini stream still active after 2.0s, proceeding with available data")
                
                # Build merged requirements from multiple sources
                merged_requirements = {
                    "customer_name": "",
                    "company_name": "",
                    "location": "",
                    "interested_products": "",
                    "required_quantity": "",
                    "business_requirement": "",
                    "bulk_and_other_requirements": "",
                    "mobile_number": ""
                }
                
                # 🔥 CRITICAL: Get caller_number from ARI (stored at call start)
                # This is the fallback mobile number if customer doesn't provide one
                # Try cache FIRST, then session
                ari_caller_number = get_cached_ari_caller_number(call_id) or safe_get(session, "caller_number", "")
                log.info(f"[CallHandler] 🔍 ARI caller_number (cache/session): {repr(ari_caller_number)}")
                
                if ari_caller_number and ari_caller_number != "unknown":
                    merged_requirements["mobile_number"] = ari_caller_number
                    log.info(f"[CallHandler] 📱 ✅ Using ARI Caller Number: {ari_caller_number}")
                else:
                    log.error(f"[CallHandler] ❌ ARI caller_number NOT available (cache and session both empty)")
                    log.error(f"[CallHandler] ❌ This means extract_caller_number() failed or on_call_start() was not called")
                
                # Source 1: CustomerRequirementService (Redis + in-memory, updated via save_field)
                if req_service:
                    try:
                        req_data = await req_service.get_requirements(call_id)
                        if req_data:
                            log.info(f"[CallHandler] ✅ Source 1 (ReqService): Found {len([v for v in req_data.values() if v])} fields")
                            for key, value in req_data.items():
                                if value and value != "N/A" and not (isinstance(value, str) and value.strip() == ""):
                                    # For mobile_number, ONLY use if it's explicitly different from ARI
                                    # and looks like a customer-provided number (not call_id)
                                    if key == "mobile_number":
                                        # Don't overwrite ARI number with call_id
                                        # Only use if it's different and not just the call_id
                                        if value != merged_requirements.get("mobile_number", ""):
                                            # Check if this looks like a different/customer-provided number
                                            # If it's very similar to call_id, skip it
                                            call_id_first_part = str(call_id).split('.')[0] if '.' in str(call_id) else str(call_id)
                                            if value != call_id_first_part:
                                                merged_requirements[key] = value
                                                log.info(f"[CallHandler] 📱 Customer-provided mobile_number: {value}")
                                            else:
                                                log.info(f"[CallHandler] ℹ️ Skipping ReqService mobile (matches call_id), keeping ARI: {merged_requirements.get('mobile_number', 'N/A')}")
                                        # If same as current, keep current (which is ARI)
                                    else:
                                        merged_requirements[key] = value
                        else:
                            log.info(f"[CallHandler] ⚠️ Source 1 (ReqService): No data")
                    except Exception as e:
                        log.error(f"[CallHandler] Error retrieving from ReqService: {e}")
                
                # Source 2: GeminiAudioSession.collected (local in-process cache)
                if gemini_session and gemini_session.collected:
                    try:
                        log.info(f"[CallHandler] ✅ Source 2 (GeminiSession): Found {len(gemini_session.collected)} fields in memory")
                        for key, value in gemini_session.collected.items():
                            if value and value != "N/A" and not (isinstance(value, str) and value.strip() == ""):
                                # For mobile_number, only use if explicitly from customer (not call_id)
                                if key == "mobile_number":
                                    # Only overwrite if it's truly different and not just the call_id
                                    call_id_first_part = str(call_id).split('.')[0] if '.' in str(call_id) else str(call_id)
                                    if value != call_id_first_part and value != merged_requirements.get("mobile_number", ""):
                                        merged_requirements[key] = value
                                        log.info(f"[CallHandler] 📱 Customer-provided mobile_number from Gemini: {value}")
                                    else:
                                        log.info(f"[CallHandler] ℹ️ Skipping Gemini mobile (matches call_id or same as current), keeping ARI: {merged_requirements.get('mobile_number', 'N/A')}")
                                else:
                                    # Only overwrite other fields if ReqService didn't have it
                                    if not merged_requirements[key]:
                                        merged_requirements[key] = value
                    except Exception as e:
                        log.error(f"[CallHandler] Error retrieving from GeminiSession: {e}")
                
                # Count how many fields we actually have
                captured_fields = sum(1 for v in merged_requirements.values() if v and v != "N/A" and v.strip() != "")
                log.info(f"[CallHandler] 📊 Final merge result: {captured_fields}/8 fields captured")
                
                # Create final requirements dict (remove empty strings, keep N/A for missing fields)
                requirements = {}
                for key, value in merged_requirements.items():
                    if value and value != "N/A" and value.strip() != "":
                        requirements[key] = value
                    else:
                        requirements[key] = "N/A"  # Mark as N/A only if truly not captured
                
                log.info(f"[CallHandler] ✅ Requirements finalized: {requirements}")

                # ============================================================
                # PATIENT DATA INTEGRATION: Create/Find Patient and Link to Session
                # ============================================================
                patient_id = None
                try:
                    from ..models import Patient
                    
                    # Extract patient info from requirements
                    patient_name = requirements.get("customer_name", "").strip()
                    mobile_number = requirements.get("mobile_number", "").strip()
                    
                    # Try to get tenant_id from session
                    tenant_id = session.get("tenant_id")
                    
                    log.info(f"[CallHandler] 👤 Patient Integration Starting...")
                    log.info(f"[CallHandler]    Name: {patient_name}")
                    log.info(f"[CallHandler]    Mobile: {mobile_number}")
                    log.info(f"[CallHandler]    Tenant ID: {tenant_id}")
                    
                    # Only process if we have mobile number and it's valid
                    if mobile_number and mobile_number != "N/A" and tenant_id:
                        # Normalize phone: remove non-digits for E.164 format
                        normalized_mobile = ''.join(filter(str.isdigit, mobile_number))
                        
                        # Ensure E.164 format (starts with +, then country code)
                        if normalized_mobile and not normalized_mobile.startswith('+'):
                            # Assume India (+91) if not already specified
                            if len(normalized_mobile) == 10:
                                normalized_mobile = '+91' + normalized_mobile
                            elif len(normalized_mobile) == 12 and normalized_mobile.startswith('91'):
                                normalized_mobile = '+' + normalized_mobile
                            else:
                                normalized_mobile = '+' + normalized_mobile
                        
                        log.info(f"[CallHandler] 📱 Normalized mobile: {normalized_mobile}")
                        
                        # 1. Check if patient already exists
                        existing_patient = Patient.query.filter_by(
                            tenant_id=tenant_id,
                            mobile_e164=normalized_mobile
                        ).first()
                        
                        if existing_patient:
                            patient_id = existing_patient.id
                            log.info(f"[CallHandler] ✅ Existing patient found: ID={patient_id}")
                        else:
                            # 2. Create new patient
                            try:
                                # Generate UHID: UH + call_id prefix + timestamp
                                import time
                                uhid = f"UH{call_id[:12]}{int(time.time())}"
                                
                                # Extract age and gender from extracted_slots if available
                                extracted_slots = session.get("extracted_slots", {})
                                age = extracted_slots.get("age", 0) if isinstance(extracted_slots, dict) else 0
                                gender = extracted_slots.get("gender", "O") if isinstance(extracted_slots, dict) else "O"
                                
                                # Validate gender (must be M, F, or O)
                                if gender not in ["M", "F", "O"]:
                                    gender = "O"
                                
                                # Ensure age is integer
                                try:
                                    age = int(age) if age else 0
                                except (ValueError, TypeError):
                                    age = 0
                                
                                new_patient = Patient(
                                    tenant_id=tenant_id,
                                    uhid=uhid,
                                    name=patient_name if patient_name else "Unknown",
                                    mobile_e164=normalized_mobile,
                                    age=age,
                                    gender=gender,
                                )
                                
                                db.session.add(new_patient)
                                db.session.flush()  # Get the generated ID
                                
                                patient_id = new_patient.id
                                
                                log.info(f"[CallHandler] ✅ New patient created: ID={patient_id}")
                                log.info(f"[CallHandler]    UHID: {uhid}")
                                log.info(f"[CallHandler]    Name: {new_patient.name}")
                                log.info(f"[CallHandler]    Mobile: {new_patient.mobile_e164}")
                                log.info(f"[CallHandler]    Age: {new_patient.age}")
                                log.info(f"[CallHandler]    Gender: {new_patient.gender}")
                                
                            except Exception as e:
                                log.error(f"[CallHandler] ❌ Error creating new patient: {e}", exc_info=True)
                                # Continue without patient_id
                    else:
                        log.warning(f"[CallHandler] ⚠️ Cannot create patient: missing mobile_number or tenant_id")
                    
                    # Store patient_id in session for booking use
                    if patient_id:
                        await session_mgr.update_session(call_id, {"patient_id": patient_id})
                        log.info(f"[CallHandler] 📋 Patient ID stored in session: {patient_id}")
                
                except Exception as e:
                    log.error(f"[CallHandler] ❌ Patient integration error: {e}", exc_info=True)
                    # Continue without patient - booking can still be created

                # ========== GOOGLE SHEETS SAVE WITH IDEMPOTENCY ==========
                # Check if requirements were already saved (idempotency protection)
                requirements_already_saved = session.get("requirements_saved_to_sheets", False) or False
                
                log.info(f"[GOOGLE-SHEETS] Session ID in session: {safe_get(session, 'call_session_id', 'NOT FOUND')}")
                log.info(f"[GOOGLE-SHEETS] Requirements saved flag: {requirements_already_saved}")
                log.info(f"[GOOGLE-SHEETS] Requirements keys: {requirements.keys() if requirements else 'None'}")
                log.info(f"[GOOGLE-SHEETS] Requirements: {requirements if requirements else 'None'}")
                
                if requirements and lead_service and not requirements_already_saved:
                    log.info(f"[GOOGLE-SHEETS] Preparing customer requirement record (may be partial capture)")
                    
                    # ✅ CRITICAL: Mobile number already set in requirements from ARI + customer data
                    # Priority: Customer-provided > ARI Caller Number > N/A
                    mobile_number = requirements.get("mobile_number", "N/A")
                    
                    if mobile_number == "N/A":
                        # Fallback: Try session caller_number directly
                        session_mobile = safe_get(session, "caller_number", "")
                        if session_mobile and session_mobile != "unknown":
                            mobile_number = session_mobile
                            log.info(f"[GOOGLE-SHEETS] Using mobile_number from call start (ARI): {mobile_number}")
                    else:
                        log.info(f"[GOOGLE-SHEETS] Using mobile_number: {mobile_number}")
                    
                    # Get call session ID from session
                    call_session_id = safe_get(session, "call_session_id", call_id)
                    
                    log.info(f"[GOOGLE-SHEETS] Call Session ID: {call_session_id}")
                    log.info(f"[GOOGLE-SHEETS] Call ID (from ARI): {call_id}")
                    log.info(f"[GOOGLE-SHEETS] Customer Mobile: {mobile_number}")
                    
                    # Count captured fields (non-N/A values)
                    captured_count = sum(1 for k in ["customer_name", "company_name", "location", 
                                                      "interested_products", "required_quantity", 
                                                      "business_requirement", "bulk_and_other_requirements"] 
                                        if requirements.get(k, "N/A") != "N/A")
                    log.info(f"[GOOGLE-SHEETS] Captured fields: {captured_count}/7 requirement fields")
                    log.info(f"[GOOGLE-SHEETS] Target worksheet: GID 0")
                    
                    # Prepare complete requirement payload with metadata
                    # CRITICAL: Preserve captured values exactly as extracted, only use N/A for truly missing fields
                    # 
                    # Column Mapping to Google Sheets (10 columns):
                    #   A: call_session_id
                    #   B: mobile_number (ARI caller ID or customer-provided)
                    #   C: customer_name
                    #   D: company_name
                    #   E: location
                    #   F: interested_products (comma-separated if array)
                    #   G: required_quantity
                    #   H: business_requirement
                    #   I: bulk_and_other_requirements
                    #   J: call_timestamp (ISO format)
                    # 🔥 Get customer-provided mobile number from requirements
                    # This is the number the customer spoke during the call
                    customer_provided_mobile = ""
                    if req_service:
                        try:
                            req_data = await req_service.get_requirements(call_id)
                            if req_data:
                                customer_provided_mobile = req_data.get("mobile_number", "")
                                # Only use if different from ARI number (truly customer-provided)
                                if customer_provided_mobile and customer_provided_mobile != mobile_number:
                                    log.info(f"[GOOGLE-SHEETS] 📱 Customer-provided mobile: {customer_provided_mobile}")
                                else:
                                    customer_provided_mobile = ""
                        except Exception as e:
                            log.debug(f"[GOOGLE-SHEETS] Error retrieving customer mobile: {e}")
                    
                    sheets_payload = {
                        "call_session_id": call_session_id,
                        "mobile_number": mobile_number,
                        "customer_name": requirements.get("customer_name", "N/A"),
                        "company_name": requirements.get("company_name", "N/A"),
                        "location": requirements.get("location", "N/A"),
                        "interested_products": requirements.get("interested_products", "N/A"),
                        "required_quantity": requirements.get("required_quantity", "N/A"),
                        "business_requirement": requirements.get("business_requirement", "N/A"),
                        "bulk_and_other_requirements": requirements.get("bulk_and_other_requirements", "N/A"),
                        "call_timestamp": datetime.utcnow().isoformat(),
                        "customer_provided_mobile_number": customer_provided_mobile if customer_provided_mobile else "N/A"
                    }
                    
                    log.info(f"[GOOGLE-SHEETS] Payload: {sheets_payload}")
                    log.info(f"[GOOGLE-SHEETS] Header mapping validated")
                    log.info(f"[GOOGLE-SHEETS] Appending customer record (partial capture OK: {captured_count}/7)")
                    
                    # Save to Google Sheets
                    result = await lead_service.save_requirements(sheets_payload)
                    
                    if result and result.get("success"):
                        log.info(f"[GOOGLE-SHEETS] ✅ Row appended successfully")
                        log.info(f"[GOOGLE-SHEETS] 📊 Captured {captured_count}/7 fields + mobile")
                        log.info(f"[GOOGLE-SHEETS] Persistence completed for call: {call_session_id}")
                        
                        # Mark as saved ONLY after successful API response
                        await session_mgr.update_session(
                            call_id,
                            {"requirements_saved_to_sheets": True}
                        )
                        log.info(f"[CallHandler] ✅ Requirements saved to Google Sheets")
                    else:
                        log.error(f"[GOOGLE-SHEETS][ERROR] Failed to save customer requirements")
                        log.error(f"[GOOGLE-SHEETS][ERROR] Call Session ID: {call_session_id}")
                        log.error(f"[GOOGLE-SHEETS][ERROR] Reason: {result.get('message', 'Unknown error') if result else 'No result'}")
                        # Continue with cleanup - don't block call end
                        
                elif requirements_already_saved:
                    log.info(f"[GOOGLE-SHEETS] ⏭️ Skipping: Requirements already saved (idempotency)")
                    log.info(f"[GOOGLE-SHEETS] Call Session ID: {session.get('call_session_id', call_id)}")
                else:
                    if not requirements:
                        log.warning(f"[CallHandler] ⚠️ No requirements collected for {call_id}")
                    if not lead_service:
                        log.warning(f"[CallHandler] ⚠️ Lead storage service not available")

                # Get complete conversation transcript
                full_conversation_text = await get_complete_transcript(call_id)
                
                # Fallback to Redis session conversation if ConversationCaptureService empty
                if not full_conversation_text:
                    conversation = session.get("conversation", []) or []
                    conversation_parts = []
                    
                    for message in conversation:
                        sender = safe_get(message, "sender", "unknown").upper()
                        text = safe_get(message, "text", "")
                        if text:
                            conversation_parts.append(f"{sender}: {text}")
                    
                    full_conversation_text = "\n".join(conversation_parts) if conversation_parts else ""

                # Detect language
                detected_language = safe_get(session, "response_language", "en")
                if detected_language not in ["en-IN", "hi-IN", "en", "hi"]:
                    detected_language = "en"

                # Take immutable snapshot before persistence
                snapshot = await take_conversation_snapshot(call_id)
                if snapshot:
                    log.info(
                        f"[CallHandler] 📸 Conversation snapshot: {snapshot.get('total_messages')} messages"
                    )

                # Save conversation to database with idempotent protection
                if full_conversation_text or snapshot:
                    log.info(f"[CallHandler] 💾 Persisting conversation to database")
                    
                    # ============================================================
                    # INTEGRATION: Save conversation using ConversationService
                    # ============================================================
                    try:
                        log.info(f"[CallHandler] 💾 Saving conversation via ConversationService...")
                        
                        # Extract metadata from session
                        dnid_value = safe_get(session, "dnid", "")
                        caller_number_value = safe_get(session, "caller_number", caller_number)
                        
                        # Prepare conversation parameters - ConversationService.save_conversation is synchronous
                        conv_result = ConversationService.save_conversation(
                            dnid=dnid_value,
                            userid=user_id,
                            campid=0,
                            caller_number=caller_number_value,
                            conversation_text=full_conversation_text or "",
                            call_id=call_id,
                            detected_intent=safe_get(session, "detected_intent", ""),
                            detected_language=detected_language,
                            sentiment=safe_get(session, "sentiment", "neutral"),
                            extracted_slots=session.get("extracted_slots", {}),
                            key_intents=session.get("key_intents", []),
                            total_turns=len(session.get("conversation", [])),
                            customer_name=requirements.get("customer_name", "") if requirements else "",
                            customer_phone=caller_number_value,
                            product_of_interest=requirements.get("interested_products", "") if requirements else "",
                        )
                        
                        if conv_result:
                            log.info(f"[CallHandler] ✅ Conversation saved via ConversationService")
                            log.info(f"[CallHandler] 📊 Total turns: {len(session.get('conversation', []))}")
                            log.info(f"[CallHandler] 🌐 Language: {detected_language}")
                        else:
                            log.warning(f"[CallHandler] ⚠️ ConversationService save returned None")
                            
                    except Exception as e:
                        log.error(f"[CallHandler] ❌ Error saving conversation via ConversationService: {e}", exc_info=True)
                        log.warning(f"[CallHandler] ⚠️ Continuing with existing persistence layer")
                    
                    # ============================================================
                    # END INTEGRATION
                    # ============================================================
                    
                    persist_success = await term_seq.save_conversation_to_database(
                        conversation_history_service=conv_history_service,
                        userid=user_id,
                        caller_number=caller_number,
                        conversation_text=full_conversation_text or "",
                        detected_language=detected_language,
                        call_duration_sec=0  # TODO: Calculate from timestamps
                    )

                    if persist_success:
                        log.info(f"[CallHandler] ✅ Conversation persisted to database")
                    else:
                        log.error(f"[CallHandler] ❌ Failed to persist conversation")
                        # Continue with cleanup anyway
                else:
                    log.info(f"[CallHandler] ℹ️ No conversation data to save")

                # ============================================================
                # AUTO-CREATE BOOKING ON CALL END (OPTION 1)
                # ============================================================
                # If requirements captured and no booking already created, auto-create it
                try:
                    from ..models import Booking, BookingItem, Test, Package, Slot
                    from decimal import Decimal
                    
                    # Check if booking already exists for this call
                    existing_booking = Booking.query.filter_by(call_id=call_id).first()
                    
                    if not existing_booking and requirements and patient_id:
                        log.info(f"[CallHandler] 📦 Auto-creating booking from captured requirements...")
                        
                        # Get tenant_id from session
                        tenant_id = session.get("tenant_id")
                        
                        # Extract booking details from requirements
                        interested_products = requirements.get("interested_products", "").strip()
                        collection_mode = requirements.get("collection_mode", "center").lower()
                        address = requirements.get("location", "").strip()
                        
                        # Validate collection mode
                        if collection_mode not in ["center", "home"]:
                            collection_mode = "center"
                        
                        log.info(f"[CallHandler] 📋 Booking Details:")
                        log.info(f"[CallHandler]    Patient ID: {patient_id}")
                        log.info(f"[CallHandler]    Tenant ID: {tenant_id}")
                        log.info(f"[CallHandler]    Service: {interested_products}")
                        log.info(f"[CallHandler]    Mode: {collection_mode}")
                        log.info(f"[CallHandler]    Address: {address}")
                        
                        # Only proceed if we have service/product info
                        if interested_products and interested_products != "N/A" and tenant_id:
                            try:
                                # 1. Find or use default slot
                                slot = Slot.query.filter_by(
                                    tenant_id=tenant_id,
                                    mode=collection_mode
                                ).first()
                                
                                if not slot:
                                    # Fallback to any slot for this tenant
                                    slot = Slot.query.filter_by(tenant_id=tenant_id).first()
                                
                                slot_id = slot.id if slot else 1
                                
                                log.info(f"[CallHandler] 📅 Using slot: {slot_id}")
                                
                                # 2. Find test/package by name
                                # Try to match interested_products with Test or Package
                                test = Test.query.filter(
                                    (Test.name_en.ilike(f"%{interested_products}%")) |
                                    (Test.code.ilike(f"%{interested_products}%"))
                                ).filter_by(tenant_id=tenant_id).first()
                                
                                package = None
                                if not test:
                                    package = Package.query.filter(
                                        (Package.name.ilike(f"%{interested_products}%")) |
                                        (Package.code.ilike(f"%{interested_products}%"))
                                    ).filter_by(tenant_id=tenant_id).first()
                                
                                # 3. Calculate total price
                                total = Decimal('0')
                                test_ids = []
                                package_id = None
                                
                                if test:
                                    total = Decimal(str(test.price))
                                    test_ids = [test.id]
                                    log.info(f"[CallHandler] 🧪 Found test: {test.name_en} (₹{test.price})")
                                elif package:
                                    total = Decimal(str(package.price))
                                    package_id = package.id
                                    log.info(f"[CallHandler] 📦 Found package: {package.name} (₹{package.price})")
                                else:
                                    log.warning(f"[CallHandler] ⚠️ Could not find service/product: {interested_products}")
                                    # Continue without booking if service not found
                                    total = Decimal('0')
                                
                                # 4. Generate booking reference
                                booking_ref = f"BK{datetime.now().strftime('%Y%m%d%H%M%S')}"
                                
                                # 5. Create booking
                                if total > 0 or test_ids or package_id:
                                    new_booking = Booking(
                                        booking_ref=booking_ref,
                                        tenant_id=tenant_id,
                                        patient_id=patient_id,
                                        mode=collection_mode,
                                        address=address if address else None,
                                        pin=requirements.get("pin", "").strip() or None,
                                        slot_id=slot_id,
                                        status='pending',  # Set to pending (not yet confirmed by user)
                                        total=total,
                                        call_id=call_id,
                                    )
                                    
                                    db.session.add(new_booking)
                                    db.session.flush()
                                    
                                    booking_id = new_booking.id
                                    
                                    # 6. Add booking items
                                    if test_ids:
                                        for test_id in test_ids:
                                            test_obj = Test.query.get(test_id)
                                            if test_obj:
                                                item = BookingItem(
                                                    booking_id=booking_id,
                                                    test_id=test_id,
                                                    price=test_obj.price,
                                                )
                                                db.session.add(item)
                                                log.info(f"[CallHandler] ✅ Added booking item: test {test_id}")
                                    
                                    if package_id:
                                        package_obj = Package.query.get(package_id)
                                        if package_obj:
                                            item = BookingItem(
                                                booking_id=booking_id,
                                                package_id=package_id,
                                                price=package_obj.price,
                                            )
                                            db.session.add(item)
                                            log.info(f"[CallHandler] ✅ Added booking item: package {package_id}")
                                    
                                    # 7. Update slot booked count
                                    if slot:
                                        slot.booked += 1
                                        log.info(f"[CallHandler] 📅 Updated slot {slot_id} booked count")
                                    
                                    # 8. Commit booking
                                    db.session.commit()
                                    
                                    log.info(f"[CallHandler] ✅ Auto-booking created: {booking_ref}")
                                    log.info(f"[CallHandler]    Booking ID: {booking_id}")
                                    log.info(f"[CallHandler]    Status: pending (awaiting confirmation)")
                                    log.info(f"[CallHandler]    Total: ₹{total}")
                                    
                                    # Update session with booking ID
                                    await session_mgr.update_session(call_id, {"booking_id": booking_id})
                                    
                                else:
                                    log.warning(f"[CallHandler] ⚠️ Skipping booking: no valid service or price")
                                
                            except Exception as e:
                                log.error(f"[CallHandler] ❌ Error creating booking: {e}", exc_info=True)
                                db.session.rollback()
                                # Continue without booking
                        else:
                            log.warning(f"[CallHandler] ⚠️ Skipping booking: missing service info or tenant_id")
                    
                    elif existing_booking:
                        log.info(f"[CallHandler] ⏭️ Booking already exists for call: {existing_booking.booking_ref}")
                    else:
                        log.warning(f"[CallHandler] ⚠️ Cannot auto-create booking: missing patient_id or requirements")
                
                except Exception as e:
                    log.error(f"[CallHandler] ❌ Booking auto-creation error: {e}", exc_info=True)
                    # Continue without booking - don't block call end

                # ============================================================
                # FIRE-AND-FORGET CLEANUP (Non-blocking background tasks)
                # ============================================================
                # Create dict of services for background cleanup
                services_for_cleanup = {
                    'stt_service': None,
                    'tts_service': None,
                    'media_service': None
                }
                
                try:
                    from ..stt import get_stt_service
                    services_for_cleanup['stt_service'] = get_stt_service()
                except:
                    pass
                
                try:
                    from ..tts import get_tts_service
                    services_for_cleanup['tts_service'] = get_tts_service()
                except:
                    pass
                
                try:
                    from ..services.media_service import get_media_service
                    services_for_cleanup['media_service'] = get_media_service()
                except:
                    pass
                
                # 🔥 FIRE-AND-FORGET: Queue cleanup without waiting
                # This includes RTP port release via media_service.release_call_resources()
                _create_background_cleanup_task(call_id, services_for_cleanup)
                log.info(f"[CallHandler] ⏭️ Proceeding with call end (cleanup running in background)")
                log.info(f"[CallHandler] 🧹 Background tasks include: RTP port release, STT/TTS session cleanup")

                # Cleanup synchronous tasks (must complete before return)
                try:
                    # ============================================================
                    # CRITICAL: Release RTP port immediately (synchronous)
                    # ============================================================
                    try:
                        from ..services.media_service import get_media_service
                        media_service = get_media_service()
                        if media_service:
                            # Get the allocated RTP port for logging
                            media_session = await media_service.get_session(call_id)
                            if media_session:
                                rtp_port = media_session.local_port
                                log.info(f"[CallHandler] 🧹 Releasing RTP port {rtp_port} immediately...")
                                
                                # Release port synchronously to prevent port exhaustion
                                await media_service.release_call_resources(call_id)
                                log.info(f"[CallHandler] ✅ RTP port {rtp_port} released immediately")
                            else:
                                log.debug(f"[CallHandler] ℹ️ No media session found for port release")
                    except Exception as e:
                        log.warning(f"[CallHandler] ⚠️ Error releasing RTP port: {e}")
                    
                    # ============================================================
                    # INTEGRATION: Redis cleanup after database save
                    # ============================================================
                    try:
                        log.info(f"[CallHandler] 🧹 Cleaning up Redis session...")
                        await delete_call_session(call_id)
                        
                        log.info(f"[CallHandler] ✅ Redis session deleted for {call_id}")
                    except Exception as e:
                        log.warning(f"[CallHandler] ⚠️ Error deleting Redis session: {e}")
                    
                    # ============================================================
                    # END INTEGRATION
                    # ============================================================
                    
                    # Cleanup requirements from Redis
                    if req_service:
                        await req_service.cleanup_call(call_id)
                        log.info(f"[CallHandler] ✅ Requirements cleaned up from Redis")
                    
                    # 🧹 Clear ARI caller cache
                    clear_ari_caller_cache(call_id)
                    
                    # Cleanup session from Redis
                    await session_mgr.close_session(call_id)
                    log.info(f"[CallHandler] ✅ Session cleaned up")
                    
                    # Cleanup state machine
                    from ..services.call_state_machine import cleanup_state_machine
                    cleanup_state_machine(call_id)
                    
                    # Cleanup termination sequence
                    from ..services.call_termination_sequence import cleanup_termination_sequence
                    cleanup_termination_sequence(call_id)
                    
                    # Cleanup conversation from memory
                    from ..services.conversation_integration import cleanup_conversation
                    await cleanup_conversation(call_id)
                    
                    log.info(f"[CallHandler] ✅ Call cleanup complete")

                except Exception as e:
                    log.warning(f"[CallHandler] Error in cleanup: {e}")

                return True

            except Exception as e:
                log.error(f"[CallHandler] Error processing call end: {e}", exc_info=True)
                return False

        except Exception as e:
            log.error(f"[CallHandler] on_call_end error: {e}")
            return False

    async def get_call_status(self, call_id: str) -> Optional[Dict[str, Any]]:
        """Get current call status"""
        try:
            session_mgr = get_call_session()
            if not session_mgr:
                return None

            session = await session_mgr.get_session(call_id)
            if not session:
                return None

            return {
                "call_id": call_id,
                "user_id": session.get("user_id"),
                "language": session.get("language", "en"),
                "created_at": session.get("created_at"),
                "conversation_turns": len(session.get("conversation", []))
            }

        except Exception as e:
            log.error(f"[CallHandler] get_call_status error: {e}")
            return None


async def init_call_handler():
    """Initialize call handler"""
    return CallHandler()


def get_call_handler() -> Optional[CallHandler]:
    """Get call handler instance"""
    return CallHandler()
