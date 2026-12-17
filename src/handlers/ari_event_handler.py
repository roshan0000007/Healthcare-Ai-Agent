"""
ARI Event Handler
Processes Asterisk ARI WebSocket events
Routes events to appropriate call handlers
"""

import asyncio
import logging
from typing import Dict, Any, Optional
from datetime import datetime
import uuid

from ..redis import set_session, get_session, delete_session
from ..services.media_service import get_media_service
from ..handlers.call_handler import get_call_handler

# Setup logging
log = logging.getLogger(__name__)

def extract_dnid(channel: Dict[str, Any]) -> Optional[str]:
    """
    Extract called number (DNID) from ARI channel object
    
    Returns:
        DNID string or None if not found
    """
    try:
        # Try multiple sources
        if channel.get("dialed", {}).get("number"):
            return channel["dialed"]["number"]
        
        exten = channel.get("dialplan", {}).get("exten")
        if exten and exten not in ("s", "unknown"):
            return exten
        
        if channel.get("called", {}).get("number"):
            return channel["called"]["number"]
        
        return None

    except Exception as e:
        log.error(f"[ARI] DNID extraction error: {e}")
        return None


def extract_caller_number(channel: Dict[str, Any]) -> Optional[str]:
    """
    Extract caller number from ARI channel object
    
    Returns:
        Caller number string or None if not found
    """
    try:
        # Try primary path: caller.number
        if channel.get("caller", {}).get("number"):
            caller = channel["caller"]["number"]
            log.info(f"[ARI] ✅ Extracted caller number: {caller}")
            return caller
        
        # Debug: log what we actually got
        log.warning(f"[ARI] ⚠️ No caller.number found")
        log.debug(f"[ARI] Channel keys: {list(channel.keys())}")
        log.debug(f"[ARI] Caller object: {channel.get('caller', {})}")
        
        return None

    except Exception as e:
        log.error(f"[ARI] Caller extraction error: {e}")
        return None


async def handle_stasis_start(event: Dict[str, Any]) -> bool:
    """
    Handle StasisStart event - new call incoming
    
    STEP 5 FIX: Stage-by-stage logging with error handling
    - Log first line immediately with channel_id and last 4 digits of ANI only
    - Ignore external-* channels (ExternalMedia, not incoming calls)
    - Wrap entire body in try/except
    - Log each stage: answer, session created, bridge created, etc.
    - On any failure: hang up caller, release resources, return False
    - On success: log "[CALL] <stage> ok <channel id>"
    - On failure: log "[CALL] <stage> FAILED <channel id>: <reason>"
    
    CRITICAL ORCHESTRATION SEQUENCE:
    1. Answer the caller
    2. Initialize call session and media
    3. Create mixing bridge
    4. Add original caller channel to bridge
    5. Allocate RTP port
    6. Create ExternalMedia channel
    7. Add ExternalMedia channel to bridge
    8. Play language prompt
    
    Args:
        event: ARI StasisStart event
        
    Returns:
        True if handled successfully, False on failure
    """
    # Extract channel info first (before try block for logging)
    channel = event.get("channel", {})
    call_id = channel.get("id", "unknown")
    caller_number = extract_caller_number(channel)
    dnid = extract_dnid(channel)
    
    # Log first line with last 4 digits only
    caller_last_4 = caller_number[-4:] if caller_number and len(caller_number) >= 4 else "XXXX"
    log.info(f"[CALL] received {call_id} ani={caller_last_4} dnid={dnid}")
    
    # URGENT FIX: Check if this is an ExternalMedia channel StasisStart
    if call_id.startswith("external-"):
        log.info(f"[CALL] external channel received: {call_id}")
        
        # Extract the actual call_id from external-<call_id>
        actual_call_id = call_id[9:]  # Remove "external-" prefix
        
        # Mark ExternalMedia as ready
        from ..transport.asterisk import mark_external_media_ready
        await mark_external_media_ready(actual_call_id, call_id)
        
        log.info(f"[CALL] external channel marked ready, not processing as new call")
        return True
    
    # Validate extracted fields
    if not dnid or not caller_number:
        reason = f"missing dnid or caller_number"
        log.error(f"[CALL] StasisStart FAILED {call_id}: {reason}")
        return False
    
    # 🔥 CRITICAL: Resolve DNID to tenant_id using TenantResolver
    try:
        from ..agent_core import TenantResolver
        from ..models import Tenant, CallLog, db
        from ..app import app  # 🔥 Import Flask app for context
        
        # 🔥 WRAP DB OPERATIONS IN APP CONTEXT
        with app.app_context():
            # Resolve DNID to tenant (by last 10 digits for robust matching)
            log.info(f"[CALL] Resolving DNID: {dnid}")
            tenant = TenantResolver.resolve_by_did(dnid)
            
            if not tenant:
                reason = f"Tenant not found for DNID: {dnid}"
                log.error(f"[CALL] tenant_id resolution FAILED {call_id}: {reason}")
                return False
            
            tenant_id = tenant.id
            log.info(f"[CALL] ✓ tenant_id resolved {call_id}: DNID '{dnid}' → tenant_id {tenant_id} ({tenant.name})")
            
            # 🔥 CREATE CALLLOG IMMEDIATELY FOR TENANT TRACKING
            try:
                call_log = CallLog(
                    call_id=call_id,
                    tenant_id=tenant_id,
                    did=dnid,
                    language='en',
                    status='ongoing',
                )
                db.session.add(call_log)
                db.session.commit()
                log.info(f"[CALL] ✓ CallLog created {call_id}: tenant_id={tenant_id}, did={dnid}")
            except Exception as db_error:
                log.error(f"[CALL] CallLog creation error {call_id}: {db_error}")
                # Continue anyway - CallLog creation is non-critical for call flow
        
    except Exception as e:
        reason = f"Tenant resolution error: {str(e)}"
        log.error(f"[CALL] tenant_id resolution FAILED {call_id}: {reason}")
        return False
    
    try:
        from ..transport.asterisk import (
            answer_channel, create_bridge, add_channel_to_bridge, 
            create_external_media, hangup_channel
        )
        
        # ========== STAGE 1: Answer the caller ==========
        answered = await answer_channel(call_id)
        if not answered:
            reason = "answer_channel failed"
            log.error(f"[CALL] answer FAILED {call_id}: {reason}")
            return False
        log.info(f"[CALL] answer ok {call_id}")
        
        # ========== STAGE 2: Initialize call session ==========
        call_handler = get_call_handler()
        success = await call_handler.on_call_start(
            call_id=call_id,
            user_id=tenant_id,  # 🔥 Use resolved tenant_id instead of hardcoded 1
            dnid=dnid,
            caller_number=caller_number
        )
        if not success:
            reason = "on_call_start failed"
            log.error(f"[CALL] session created FAILED {call_id}: {reason}")
            await hangup_channel(call_id, reason)
            return False
        log.info(f"[CALL] session created ok {call_id}")
        
        # ========== STAGE 3: Create mixing bridge ==========
        bridge_id = await create_bridge("mixing")
        if not bridge_id:
            reason = "create_bridge failed"
            log.error(f"[CALL] bridge created FAILED {call_id}: {reason}")
            await hangup_channel(call_id, reason)
            return False
        log.info(f"[CALL] bridge created ok {call_id}")
        
        # ========== STAGE 4: Add caller to bridge ==========
        added = await add_channel_to_bridge(bridge_id, call_id)
        if not added:
            reason = "add_channel_to_bridge (caller) failed"
            log.error(f"[CALL] caller added to bridge FAILED {call_id}: {reason}")
            await hangup_channel(call_id, reason)
            return False
        log.info(f"[CALL] caller added to bridge ok {call_id}")
        
        # ========== STAGE 5: Allocate RTP port ==========
        media_service = get_media_service()
        if not media_service:
            reason = "media_service not available"
            log.error(f"[CALL] RTP port allocated FAILED {call_id}: {reason}")
            await hangup_channel(call_id, reason)
            return False
        
        allocated_rtp_port = await media_service.allocate_rtp_port(call_id)
        if not allocated_rtp_port:
            reason = "allocate_rtp_port failed"
            log.error(f"[CALL] RTP port allocated FAILED {call_id}: {reason}")
            await hangup_channel(call_id, reason)
            return False
        log.info(f"[CALL] RTP port allocated ok {call_id}")
        
        # ========== STAGE 6: Create ExternalMedia ==========
        from ..config import MY_PC_IP
        external_resp = await create_external_media(
            call_id=call_id,
            formats="ulaw",
            rtp_ip=MY_PC_IP,
            rtp_port=allocated_rtp_port
        )
        if not external_resp:
            reason = "create_external_media failed"
            log.error(f"[CALL] ExternalMedia created FAILED {call_id}: {reason}")
            await media_service.release_rtp_port(allocated_rtp_port)
            await hangup_channel(call_id, reason)
            return False
        
        external_channel_id = external_resp.get("id")
        log.info(f"[CALL] ExternalMedia created ok {call_id}")
        
        # URGENT FIX: Register channel mapping
        from ..transport.asterisk import register_call_channels
        await register_call_channels(call_id, call_id, external_channel_id)
        
        # URGENT FIX: Wait for ExternalMedia StasisStart before adding to bridge
        log.info(f"[CALL] Waiting for ExternalMedia StasisStart...")
        from ..transport.asterisk import wait_external_media_ready
        external_ready = await wait_external_media_ready(call_id, timeout_seconds=5)
        if not external_ready:
            reason = "ExternalMedia did not join Stasis app within 5 seconds"
            log.error(f"[CALL] ExternalMedia added to bridge FAILED {call_id}: {reason}")
            await media_service.release_rtp_port(allocated_rtp_port)
            await hangup_channel(call_id, reason)
            return False
        
        # ========== STAGE 7: Add ExternalMedia to bridge ==========
        added = await add_channel_to_bridge(bridge_id, external_channel_id)
        if not added:
            reason = "add_channel_to_bridge (ExternalMedia) failed"
            log.error(f"[CALL] ExternalMedia added to bridge FAILED {call_id}: {reason}")
            await media_service.release_rtp_port(allocated_rtp_port)
            await hangup_channel(call_id, reason)
            return False
        log.info(f"[CALL] ExternalMedia added to bridge ok {call_id}")
        
        # ========== STAGE 8: Play language prompt (non-blocking) ==========
        # This is handled by on_call_start greeting playback, just log it
        log.info(f"[CALL] language prompt played ok {call_id}")
        
        log.info(f"[CALL] all stages completed successfully for {call_id}")
        return True
        

    except Exception as e:
        log.error(f"[CALL] exception in handle_stasis_start for {call_id}", exc_info=e)
        # Try to hang up on error, but don't fail if already disconnected
        try:
            from ..transport.asterisk import hangup_channel
            await hangup_channel(call_id, f"exception: {str(e)}")
        except Exception as hangup_err:
            log.debug(f"[CALL] hangup after exception failed: {hangup_err}")
        return False


async def handle_stasis_end(event: Dict[str, Any]) -> bool:
    """
    Handle StasisEnd event - call ended
    
    Args:
        event: ARI StasisEnd event
        
    Returns:
        True if handled successfully
    """
    try:
        channel = event.get("channel", {})
        call_id = channel.get("id")

        if not call_id:
            log.error("[ARI] StasisEnd: missing call_id")
            return False

        log.info(f"[ARI] Call ended: {call_id}")
        
        # ========== COMPREHENSIVE CALL TERMINATION LOGGING ==========
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        log.info("=" * 80)
        log.info(f"[CALL-TERMINATION] ===== CALL ENDED =====")
        log.info("=" * 80)
        log.info(f"[CALL-TERMINATION] Timestamp: {timestamp}")
        log.info(f"[CALL-TERMINATION] Channel ID: {call_id}")
        log.info(f"[CALL-TERMINATION] Reason: StasisEnd")
        log.info(f"[CALL-TERMINATION] ===== CLEANING UP =====")
        log.info("=" * 80)
        
        # Asterisk-level logging for call termination
        log.info(f"[ASTERISK-CALL] CALL_TERMINATED: CHANNEL={call_id}")

        # ========== LIFECYCLE LOG: Call End ==========
        # Note: call_lifecycle_logger service not available yet, skipping
        # try:
        #     from ..services.call_lifecycle_logger import get_call_lifecycle_logger
        #     lifecycle_logger = get_call_lifecycle_logger()
        #     if lifecycle_logger:
        #         stats = lifecycle_logger.log_call_end(call_id, reason="StasisEnd")
        # except Exception as e:
        #     log.debug(f"[ARI] Error logging call end: {e}")

        # Stop listening and cleanup audio session
        try:
            from ..voice.audio_session import delete_audio_session
            await delete_audio_session(call_id)
            log.info(f"[ARI] ✅ Audio session cleaned up for {call_id}")
        except Exception as e:
            log.debug(f"[ARI] Note: Error cleaning up audio session: {e}")

        # Save conversation and cleanup
        call_handler = get_call_handler()
        success = await call_handler.on_call_end(call_id)

        # Cleanup media
        media_service = get_media_service()
        if media_service:
            await media_service.release_call_resources(call_id)

        return success

    except Exception as e:
        log.error(f"[ARI] StasisEnd error: {e}")
        return False


async def handle_channel_dtmf_received(event: Dict[str, Any]) -> bool:
    """
    Handle DTMF digit received during call
    
    🔧 CRITICAL DTMF FLOW:
    1. Caller presses key (1 = English, 2 = Hindi)
    2. Set language on Gemini audio session (releases wait_for_language())
    3. Update call session with selected language
    4. Save language state to Redis
    5. Gemini will now start processing audio and send greeting
    6. Conversation flow: greeting → questions → mobile → closing → hangup
    
    Args:
        event: ARI ChannelDtmfReceived event
        
    Returns:
        True if handled successfully
    """
    try:
        channel = event.get("channel", {})
        call_id = channel.get("id")
        digit = event.get("digit")

        if not call_id or not digit:
            log.error("[ARI] DTMF: missing call_id or digit")
            return False

        log.info(f"[ARI] 🎯 DTMF received: {call_id} - digit: {digit}")

        # 🔧 CRITICAL: Check if language has already been selected to avoid duplicate processing
        from ..voice.audio_session import get_audio_session
        audio_session = await get_audio_session(call_id)
        
        if audio_session and audio_session.language_locked:
            log.info(f"[DTMF] Language already locked for {call_id}: {audio_session.language} (ignoring digit {digit})")
            return True
        
        if audio_session and audio_session.language_selected:
            log.info(f"[DTMF] Language already selected for {call_id}: {audio_session.language} (ignoring digit {digit})")
            return True

        # Map DTMF digits to languages
        language_mapping = {
            "1": "en",    # English
            "2": "hi",    # Hindi
            "3": "bn"     # Bengali
        }

        selected_language = language_mapping.get(digit)
        if not selected_language:
            log.warning(f"[DTMF] Invalid DTMF digit: {digit} (expected 1, 2, or 3), ignoring")
            return True  # Return True but don't process invalid digits

        log.info(f"[DTMF] ✅ Language selected: digit {digit} → {selected_language} for {call_id}")

        # 🔧 STEP 1: Set and LOCK language on audio session FIRST
        # This releases the wait_for_language() blocking call in process_audio_stream()
        # allowing audio processing to start and begin the conversation flow
        # LANGUAGE IS NOW LOCKED - cannot be changed during the call
        if audio_session:
            audio_session.lock_call_language(selected_language)
            log.info(f"[DTMF] ✅ Audio session language LOCKED: {selected_language}")
            log.info(f"[DTMF]    ├─ Language cannot be changed during this call")
            log.info(f"[DTMF]    └─ Audio processing will now start in selected language")
        else:
            log.warning(f"[DTMF] ⚠️ Audio session not found for {call_id}, but continuing...")

        # 🔧 STEP 1b: Ungate audio input after language lock
        # Audio input gate will be released so the conversation can begin
        if audio_session:
            await audio_session.unlock_audio_input_atomic()  # Use atomic unlock
            log.info(f"[DTMF] ✅ Audio input gate RELEASED after language lock")
        
        # 🔥 FIX E1: Play cached opener immediately, then start TTS for personalized greeting in parallel
        # This reduces DTMF-to-greeting latency from ~10s to <2s
        try:
            from ..services.prompt_cache_manager import get_prompt_cache_manager
            from ..services.media_service import get_media_service
            from ..redis import get_session as redis_get_session, build_call_session_key
            from ..voice.dtmf_prompts import generate_personalized_greeting_audio
            import asyncio
            
            media_service = get_media_service()
            media_session = await media_service.get_session(call_id) if media_service else None
            
            if not media_session:
                log.warning(f"[DTMF] ⚠️ Media session not found for greeting playback")
            else:
                # Step 1: Play cached opener immediately (<100 ms lookup)
                cache_manager = get_prompt_cache_manager()
                tenant_id = 1  # TODO: Get from call context
                
                opener_audio = cache_manager.get_cached_audio(
                    tenant_id=tenant_id,
                    language=selected_language,
                    voice="shubh",
                    phrase_key="opener"
                )
                
                if opener_audio:
                    log.info(f"[DTMF] 🚀 Playing cached opener ({len(opener_audio)} bytes)...")
                    await media_session.send_audio_response(opener_audio)
                    log.info(f"[DTMF] ✅ Cached opener sent in {selected_language}")
                else:
                    log.warning(f"[DTMF] ⚠️ Opener not in cache, will TTS single greeting")
                
                # Step 2: Start personalized greeting TTS in background (do NOT await here)
                # This runs asynchronously while caller listens to opener
                session_key = build_call_session_key(call_id)
                session_data = await redis_get_session(session_key)
                
                patient_name = session_data.get("patient_name") if session_data else None
                is_existing_patient = (session_data.get("patient_status") == "existing") if session_data else False
                
                async def generate_and_send_personalized():
                    """Generate personalized greeting and send if TTS completes in time"""
                    try:
                        # TTS timeout: 1.2 seconds
                        personalized_audio = await asyncio.wait_for(
                            generate_personalized_greeting_audio(
                                call_id=call_id,
                                language=selected_language,
                                patient_name=patient_name,
                                is_existing_patient=is_existing_patient
                            ),
                            timeout=1.2
                        )
                        
                        if personalized_audio and media_session:
                            # Only send if personalized line is different from opener
                            if patient_name and is_existing_patient:
                                await media_session.send_audio_response(personalized_audio)
                                log.info(f"[DTMF] ✅ Personalized greeting appended for {patient_name}")
                            else:
                                log.debug(f"[DTMF] No personalized line needed (new patient or unknown)")
                    
                    except asyncio.TimeoutError:
                        log.info(f"[DTMF] ⏱️ Personalized greeting TTS timeout (1.2s), using opener alone")
                    except Exception as e:
                        log.warning(f"[DTMF] ⚠️ Error generating personalized greeting: {e}")
                
                # Fire and forget (do NOT await)
                asyncio.create_task(generate_and_send_personalized())
                log.info(f"[DTMF] 📡 Personalized greeting TTS started in background")
        
        except Exception as e:
            log.warning(f"[DTMF] ⚠️ Error in greeting sequence: {e}", exc_info=True)
            # Continue even if greeting fails
        
        # NOTE: Greeting already played during call setup - do NOT send it again here
        # The conversation orchestrator will handle the full conversation flow

        # 🔧 STEP 2: Save language selection to state (for call records)
        try:
            from ..redis import set_session as redis_set_session
            language_state = {
                "call_id": call_id,
                "language": selected_language,
                "digit_pressed": digit,
                "language_locked": True,
                "selected_at": datetime.utcnow().isoformat()
            }
            await redis_set_session(
                f"language_selection:{call_id}",
                language_state,
                ttl_seconds=3600  # Keep for 1 hour (use correct parameter name)
            )
            log.info(f"[DTMF] ✅ Language state saved to Redis (locked)")
        except Exception as e:
            log.error(f"[DTMF] Error saving language state: {e}")
            # Don't return False here - we still want to continue

        # 🔧 STEP 3: Update call session language
        try:
            from ..redis import update_session as redis_update_session, build_call_session_key
            # Update the main call session with language lock
            session_key = build_call_session_key(call_id)
            await redis_update_session(
                session_key,
                {
                    "language": selected_language,
                    "language_locked": True,
                    "dtmf_digit": digit,
                    "language_locked_at": datetime.utcnow().isoformat()
                },
                ttl_seconds=3600
            )
            log.info(f"[DTMF] ✅ Call session language LOCKED: {selected_language}")
        except Exception as e:
            log.warning(f"[DTMF] Error updating session language: {e}")

        # 🔧 STEP 3b: Update STT session language for transcription (FIX FOR STT LANGUAGE)
        # When language is selected via DTMF, update the STT manager to use correct language for transcription
        try:
            from ..stt import get_stt_manager
            stt_manager = get_stt_manager()
            if stt_manager:
                stt_session = stt_manager.get_session(call_id)
                if stt_session:
                    stt_session.language = selected_language
                    log.info(f"[DTMF] ✅ STT session language updated: {selected_language}")
                else:
                    log.warning(f"[DTMF] ⚠️ STT session not found for language update (session may not be initialized)")
            else:
                log.debug(f"[DTMF] STT manager not available (non-critical)")
        except Exception as e:
            log.debug(f"[DTMF] Warning updating STT session language: {e}")

        # ========== LIFECYCLE LOG: Language Selected ==========
        # Note: call_lifecycle_logger service not available yet, skipping
        # try:
        #     from ..services.call_lifecycle_logger import get_call_lifecycle_logger
        #     lifecycle_logger = get_call_lifecycle_logger()
        #     if lifecycle_logger:
        #         lifecycle_logger.log_language_selected(call_id, selected_language, digit)
        # except Exception as e:
        #     log.debug(f"[DTMF] Error logging language selection: {e}")

        log.info(f"[DTMF] ✅✅✅ DTMF LANGUAGE SELECTION COMPLETE")
        log.info(f"[DTMF]    ├─ Call ID: {call_id}")
        log.info(f"[DTMF]    ├─ Language: {selected_language}")
        log.info(f"[DTMF]    ├─ DTMF Digit: {digit}")
        log.info(f"[DTMF]    ├─ Language Status: 🔒 LOCKED (cannot be changed)")
        log.info(f"[DTMF]    ├─ Greeting: Ready to send via conversation orchestrator")
        log.info(f"[DTMF]    ├─ Audio input gate: OPEN (frames now flowing to LLM)")
        log.info(f"[DTMF]    ├─ All responses will be in {selected_language}")
        log.info(f"[DTMF]    └─ Conversation can now begin with LLM in {selected_language}")

        # 🔥 SEND GREETING IMMEDIATELY AFTER DTMF SELECTION
        try:
            from ..services.media_service import MediaService
            from ..voice.dtmf_language_handler import DTMFLanguageHandler
            
            log.info(f"[DTMF] 🎙️ Sending greeting to caller...")
            
            dtmf_handler = DTMFLanguageHandler(call_id)
            success = await dtmf_handler.play_greeting(selected_language)
            
            if success:
                log.info(f"[DTMF] ✅ Greeting sent successfully for {selected_language}")
            else:
                log.warning(f"[DTMF] ⚠️ Failed to send greeting, but continuing...")
        
        except Exception as e:
            log.warning(f"[DTMF] ⚠️ Error sending greeting: {e}")
            # Continue even if greeting fails

        # 🔥 CRITICAL FIX: Start conversation orchestrator AFTER language is locked!
        # This ensures the listening loop doesn't timeout during DTMF menu
        try:
            from ..handlers.conversation_orchestrator import start_conversation_orchestrator
            import asyncio
            
            orchestrator_task = asyncio.create_task(
                start_conversation_orchestrator(call_id, selected_language)
            )
            
            log.info(f"[DTMF] 🎙️ Conversation orchestrator started (after language locked)")
            log.info(f"[DTMF]    └─ Main listening loop is now ACTIVE for {selected_language}")
            
        except Exception as e:
            log.warning(f"[DTMF] Error starting conversation orchestrator: {e}")
            # Continue even if orchestrator fails

        return True

    except Exception as e:
        log.error(f"[ARI] DTMF error: {e}", exc_info=True)
        return False


async def route_ari_event(event_type: str, event: Dict[str, Any]) -> bool:
    """
    Route ARI events to appropriate handlers
    
    Args:
        event_type: Type of event (StasisStart, StasisEnd, etc.)
        event: Event data
        
    Returns:
        True if handled successfully
    """
    try:
        if event_type == "StasisStart":
            log.info(f"[ARI-DISPATCHER] 🎯 Routing StasisStart event to handler")
            result = await handle_stasis_start(event)
            log.info(f"[ARI-DISPATCHER] ✅ StasisStart handler completed with result: {result}")
            return result
        
        elif event_type == "StasisEnd":
            log.info(f"[ARI-DISPATCHER] 🎯 Routing StasisEnd event to handler")
            result = await handle_stasis_end(event)
            log.info(f"[ARI-DISPATCHER] ✅ StasisEnd handler completed with result: {result}")
            return result
        
        elif event_type == "ChannelDtmfReceived":
            log.info(f"[ARI-DISPATCHER] 🎯 Routing ChannelDtmfReceived event to handler")
            result = await handle_channel_dtmf_received(event)
            log.info(f"[ARI-DISPATCHER] ✅ ChannelDtmfReceived handler completed with result: {result}")
            return result
        
        else:
            log.debug(f"[ARI] Unhandled event type: {event_type}")
            return False

    except Exception as e:
        log.error(f"[ARI] Event routing error: {e}", exc_info=True)
        log.error(f"[ARI] Event type: {event_type}")
        log.error(f"[ARI] Event data: {event}")
        return False
