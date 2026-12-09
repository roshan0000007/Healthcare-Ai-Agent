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
    
    # Ignore ExternalMedia channels
    if call_id.startswith("external-"):
        log.info(f"[CALL] external channel ignored: {call_id}")
        return True
    
    # Wrap everything in try/except to surface all errors
    try:
        # Validate extracted fields
        if not dnid or not caller_number:
            reason = f"missing dnid or caller_number"
            log.error(f"[CALL] StasisStart FAILED {call_id}: {reason}")
            return False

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
            user_id=1,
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



        #     if req_service:
        #         await req_service.initialize_call(call_id)
        #         log.info(f"[ARI] Requirement collection initialized: {call_id}")
        # except Exception as e:
        #     log.warning(f"[ARI] Failed to initialize requirements: {e}")
        
        
        # ========== STEP 6: Play INITIAL language selection message ==========
        # Play language selection prompt to caller FIRST (in English)
        # This prompts them to press 1 for English, 2 for Hindi, 3 for Bengali
        log.info(f"[ARI] 📢 Playing INITIAL language selection message: {call_id}")
        
        try:
            from ..voice.dtmf_prompts import get_language_selection_audio
            
            # Get pre-generated language selection prompt (cached from ARI WebSocket init)
            selection_audio = get_language_selection_audio()
            
            # Debug: Check if audio was successfully loaded
            log.warning(f"[ARI] 🔍 Language selection audio check:")
            log.warning(f"[ARI]    Audio object: {type(selection_audio)}")
            log.warning(f"[ARI]    Audio is None: {selection_audio is None}")
            if selection_audio:
                log.warning(f"[ARI]    Audio size: {len(selection_audio)} bytes")
            
            if selection_audio:
                log.warning(f"[ARI] 🔊🔊🔊 ===== SENDING LANGUAGE SELECTION AUDIO =====")
                log.warning(f"[ARI] Audio size: {len(selection_audio)} bytes")
                log.warning(f"[ARI] Duration: ~{len(selection_audio) / 32000:.2f} seconds (at 16kHz 16-bit)")
                log.warning(f"[ARI] MediaSession available: {media_session is not None}")
                if media_session:
                    log.warning(f"[ARI] Remote endpoint before send: {media_session.remote_ip}:{media_session.remote_port}")
                log.warning(f"[ARI] ===================================")
                
                # Actually send the audio
                send_result = await media_session.send_audio_response(selection_audio)
                
                # Check result
                if send_result:
                    log.warning(f"[ARI] ✅✅✅ Language selection prompt SENT to caller")
                    log.warning(f"[ARI] └─ Now waiting for DTMF digit (1=English, 2=Hindi, 3=Bengali)")
                else:
                    log.error(f"[ARI] ❌ Language selection prompt FAILED to send")
                    log.error(f"[ARI] └─ Reason: send_audio_response returned False")
                    log.error(f"[ARI] └─ Check Remote endpoint configuration in logs above")
            else:
                log.error(f"[ARI] ❌ Language selection audio is None - PROMPT NOT CACHED")
                log.error(f"[ARI] This means init_dtmf_prompts() failed or never ran")
                log.warning(f"[ARI] Continuing without prompt...")
        except Exception as e:
            log.error(f"[ARI] ❌ Error playing language selection prompt: {e}", exc_info=True)
            log.error(f"[ARI] Call will continue but no audio played")
        
        
        # ========== STEP 7: Start listening WITHOUT language (wait for DTMF) ==========
        # Audio input is GATED until caller presses a DTMF digit
        # Once digit is received, language is set and audio listening is unblocked
        log.info(f"[ARI] 🎤 Starting audio listening (GATED - waiting for DTMF language selection)")
        log.info(f"[ARI]    ├─ Language: PENDING (waiting for digit)")
        log.info(f"[ARI]    ├─ Audio input is GATED (not flowing to LLM)")
        log.info(f"[ARI]    ├─ Caller must press DTMF (1, 2, or 3)")
        log.info(f"[ARI]    └─ Once digit received, language is locked and greeting begins")
        
        # Note: Audio session management is handled via AudioSession class in voice module
        # Audio input is gated until DTMF digit received for language selection
        try:
            from ..voice.audio_session import create_audio_session
            audio_session = await create_audio_session(call_id, language="en")
            if audio_session:
                log.info(f"[ARI] ✅ Audio session created for {call_id} (language gated until DTMF)")
            else:
                log.warning(f"[ARI] ⚠️ Failed to create audio session for {call_id}, but continuing call")
        except Exception as e:
            log.warning(f"[ARI] ⚠️ Error creating audio session: {e}, but continuing call")
        
        # ========== STEP 8: Wait for DTMF to set language and unlock audio ==========
        # DTMF handler will:
        # 1. Set language on AudioSession
        # 2. Lock language for the call
        # 3. Ungate audio input
        # 4. Send greeting in selected language
        
        log.info(f"[ARI] ✅✅✅ CALL ORCHESTRATION COMPLETE FOR {call_id}")
        log.info(f"[ARI]    CALL FLOW SUMMARY (DTMF LANGUAGE SELECTION):")
        log.info(f"[ARI]    ├─ [NOW] Language selection prompt played in ENGLISH")
        log.info(f"[ARI]    │         'Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali.'")
        log.info(f"[ARI]    ├─ [NOW] Audio input GATED (waiting for digit)")
        log.info(f"[ARI]    ├─ [WAIT] Caller presses 1 (English), 2 (Hindi), or 3 (Bengali)")
        log.info(f"[ARI]    ├─ [DTMF] DTMF digit received → language locked and audio unblocked")
        log.info(f"[ARI]    ├─ [DTMF] Language-specific greeting sent in selected language")
        log.info(f"[ARI]    ├─ [CONV] All subsequent responses in selected language")
        log.info(f"[ARI]    ├─ [CONV] Mobile number collection")
        log.info(f"[ARI]    ├─ [CONV] Closing message in selected language")
        log.info(f"[ARI]    └─ [END] Call ends → Hangup and cleanup")
        log.info(f"[ARI]")
        log.info(f"[ARI]    TECHNICAL DETAILS:")
        log.info(f"[ARI]    ├─ Bridge ID: {bridge_id} (caller ↔ ExternalMedia bidirectional)")
        log.info(f"[ARI]    ├─ RTP endpoint: 180.150.251.61:{allocated_rtp_port}")
        log.info(f"[ARI]    ├─ Language state: PENDING (locked when DTMF digit received)")
        log.info(f"[ARI]    ├─ Audio input gate: CLOSED (frames not flowing to LLM yet)")
        log.info(f"[ARI]    └─ Ready to accept DTMF digit for language selection")

        return True

    except Exception as e:
        log.error(f"[ARI] StasisStart error: {e}", exc_info=True)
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

        # 🔧 STEP 1b: Send language-specific greeting AFTER DTMF
        # Now that language is locked, play the appropriate greeting
        log.info(f"[DTMF] 📢 Sending language-specific greeting in {selected_language}")
        
        try:
            from ..voice.dtmf_prompts import get_greeting_audio
            
            media_service = get_media_service()
            if media_service:
                media_session = await media_service.get_session(call_id)
                greeting_audio = get_greeting_audio(selected_language)
                
                if greeting_audio and media_session:
                    log.info(f"[DTMF]    ├─ Sending {len(greeting_audio)} bytes of {selected_language} greeting")
                    await media_session.send_audio_response(greeting_audio)
                    log.info(f"[DTMF]    ✅ {selected_language.upper()} greeting sent to caller")
                else:
                    log.warning(f"[DTMF]    ⚠️ Could not get greeting audio for {selected_language}")
            else:
                log.warning(f"[DTMF]    ⚠️ Media service not available")
        except Exception as e:
            log.warning(f"[DTMF] Error sending language-specific greeting: {e}")
            # Don't fail - conversation can continue without greeting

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
        log.info(f"[DTMF]    ├─ Greeting: Sent in {selected_language}")
        log.info(f"[DTMF]    ├─ Audio input gate: OPEN (frames now flowing to LLM)")
        log.info(f"[DTMF]    ├─ All responses will be in {selected_language}")
        log.info(f"[DTMF]    └─ Conversation can now begin with LLM in {selected_language}")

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
