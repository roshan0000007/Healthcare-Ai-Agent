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
    
    ✅ FIX #1: Ignore external-* channels (ExternalMedia channels we created)
    When we create an ExternalMedia channel via ARI, Asterisk enters it into Stasis.
    This triggers StasisStart again, but it's NOT a new incoming call - it's OUR channel.
    We detect and ignore these to prevent duplicate call initialization.
    
    CRITICAL ORCHESTRATION SEQUENCE:
    1. Initialize call session and media (creates RTP socket, binds to MY_PC_IP:port)
    2. Create mixing bridge
    3. Add original caller channel to bridge
    4. Create ExternalMedia channel with the allocated RTP port
    5. Add ExternalMedia channel to bridge
    6. Now Asterisk knows where to send RTP (to the allocated port)
    7. Start RTP receive loop
    
    Args:
        event: ARI StasisStart event
        
    Returns:
        True if handled successfully
    """
    try:
        channel = event.get("channel", {})
        call_id = channel.get("id")
        
        if not call_id:
            log.error("[ARI] StasisStart: missing call_id")
            return False

        # ✅ FIX #1: Ignore external-* channels (ExternalMedia channels we created)
        if call_id.startswith("external-"):
            log.info(f"[ARI] ✅ Ignoring ExternalMedia channel StasisStart: {call_id}")
            log.info(f"[ARI]    └─ This is our RTP bridge channel (not an incoming call)")
            return True  # Return True (success), just don't process it

        dnid = extract_dnid(channel)
        caller_number = extract_caller_number(channel)

        if not dnid or not caller_number:
            log.error(f"[ARI] StasisStart: missing dnid ({dnid}) or caller_number ({caller_number})")
            log.error(f"[ARI] Channel payload: {channel}")
            return False

        log.info(f"[ARI] ✅ Call started: {call_id} from {caller_number} to {dnid}")
        log.info(f"[ARI] 📱 Caller Number for Storage: {caller_number}")
        
        # ========== COMPREHENSIVE ASTERISK CALL LOGGING ==========
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        log.info("=" * 80)
        log.info(f"[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====")
        log.info("=" * 80)
        log.info(f"[CALL-ARRIVAL] Timestamp: {timestamp}")
        log.info(f"[CALL-ARRIVAL] Channel ID: {call_id}")
        log.info(f"[CALL-ARRIVAL] Caller Number (ANI): {caller_number}")
        log.info(f"[CALL-ARRIVAL] Called Number (DNID): {dnid}")
        
        # Extract caller name and language
        caller_name = channel.get("caller", {}).get("name", "N/A")
        language = channel.get("language", "unknown")
        state = channel.get("state", "unknown")
        
        log.info(f"[CALL-ARRIVAL] Caller Name: {caller_name}")
        log.info(f"[CALL-ARRIVAL] Language: {language}")
        log.info(f"[CALL-ARRIVAL] Channel State: {state}")
        log.info(f"[CALL-ARRIVAL] ===== CALL ACCEPTED =====")
        log.info("=" * 80)

        # ========== LIFECYCLE LOG: Call Start ==========
        # Note: call_lifecycle_logger service not available yet, skipping
        # try:
        #     from ..services.call_lifecycle_logger import get_call_lifecycle_logger
        #     lifecycle_logger = get_call_lifecycle_logger()
        #     if lifecycle_logger:
        #         lifecycle_logger.log_call_start(call_id, caller_number, dnid)
        # except Exception as e:
        #     log.warning(f"[ARI] Error logging call start: {e}")

        # ========== STEP 1: Initialize call session and media ==========
        log.info(f"[CALL-HANDLING] Initializing call session for {call_id}")
        call_handler = get_call_handler()
        success = await call_handler.on_call_start(
            call_id=call_id,
            user_id=1,  # Default user
            dnid=dnid,
            caller_number=caller_number
        )

        if not success:
            log.error(f"[CALL-HANDLING] ❌ Call initialization failed for {call_id}")
            return False
        
        log.info(f"[CALL-HANDLING] ✅ Call session initialized successfully")

        # ========== STEP 2: Create mixing bridge ==========
        from ..transport.asterisk import create_bridge, add_channel_to_bridge, create_external_media
        
        log.info(f"[CALL-HANDLING] Creating audio bridge for mixing")
        bridge_id = await create_bridge("mixing")
        if not bridge_id:
            log.error(f"[CALL-HANDLING] ❌ Failed to create bridge for {call_id}")
            return False
        
        log.info(f"[CALL-HANDLING] ✅ Bridge created: {bridge_id}")
        log.info(f"[CALL-HANDLING] Bridge configuration: mixing (bidirectional audio)")

        # ========== STEP 3: Add original caller channel to bridge ==========
        added_caller = await add_channel_to_bridge(bridge_id, call_id)
        if not added_caller:
            log.error(f"[ARI-ORCHESTRATION] ❌ Failed to add caller channel {call_id} to bridge {bridge_id}")
            return False
        
        log.info(f"[CALL-HANDLING] ✅ Caller channel added to bridge")

        # ========== STEP 4: Create ExternalMedia channel and allocate RTP port ==========
        log.info(f"[CALL-HANDLING] Creating ExternalMedia channel for RTP streaming")
        
        # Allocate RTP port first
        media_service = get_media_service()
        allocated_rtp_port = None
        
        if media_service:
            allocated_rtp_port = await media_service.allocate_rtp_port(call_id)
            if not allocated_rtp_port:
                log.error(f"[CALL-HANDLING] ❌ Failed to allocate RTP port")
                return False
            log.info(f"[CALL-HANDLING] ✅ RTP Port allocated: {allocated_rtp_port}")
        else:
            log.error(f"[CALL-HANDLING] ❌ Media service not available")
            return False
        
        # Create ExternalMedia with the allocated port
        from ..config import MY_PC_IP
        external_media_response = await create_external_media(
            call_id=call_id,
            formats="ulaw",
            rtp_ip=MY_PC_IP,
            rtp_port=allocated_rtp_port
        )
        
        if not external_media_response:
            log.error(f"[CALL-HANDLING] ❌ Failed to create ExternalMedia channel for {call_id}")
            if media_service:
                await media_service.release_rtp_port(allocated_rtp_port)
            return False
        
        external_channel_id = external_media_response.get("id")
        log.info(f"[CALL-HANDLING] ✅ ExternalMedia channel created: {external_channel_id}")
        log.info(f"[CALL-HANDLING] Python listens on: {MY_PC_IP}:{allocated_rtp_port}")

        # ========== STEP 5: Add ExternalMedia channel to bridge ==========
        log.info(f"[CALL-HANDLING] Connecting ExternalMedia to bridge")
        added_external = await add_channel_to_bridge(bridge_id, external_channel_id)
        if not added_external:
            log.error(f"[CALL-HANDLING] ❌ Failed to add ExternalMedia to bridge")
            if media_service:
                await media_service.release_rtp_port(allocated_rtp_port)
            return False
        
        log.info(f"[CALL-HANDLING] ✅ ExternalMedia connected to bridge - bidirectional audio active")
        
        # ========== STEP 6: Create MediaSession with all required fields ==========
        log.info(f"[CALL-HANDLING] ✅ Creating media session for RTP audio streaming")
        
        from ..services.media_service import MediaConfig
        media_config = MediaConfig(
            call_id=call_id,
            channel_id=call_id,
            external_media_id=external_channel_id,
            bridge_id=bridge_id,
            user_id=1,  # Default user
            campaign_id=1,  # Default campaign
            dnid=dnid,
            language="en"  # Default; will be updated when DTMF digit received
        )
        
        media_session = await media_service.create_session(media_config)
        
        if not media_session:
            log.error(f"[CALL-HANDLING] ❌ Failed to create media session")
            await media_service.release_rtp_port(allocated_rtp_port)
            return False
        
        log.info(f"[CALL-HANDLING] ✅ UDP socket initialized and listening on port {allocated_rtp_port}")
        log.info(f"[CALL-HANDLING] ✅ RTP receiver started (ready for caller audio)")
        
        # ========== STEP 5B: Query Asterisk for ExternalMedia's RTP endpoint ==========
        # After bridge join, Asterisk populates UNICASTRTP_LOCAL_ADDRESS and UNICASTRTP_LOCAL_PORT
        # These are where Asterisk will send us RTP packets from the caller
        log.info(f"[CALL-HANDLING] 🔍 Querying Asterisk for ExternalMedia RTP endpoint...")
        
        asterisk_rtp_ip = None
        asterisk_rtp_port = None
        max_retries = 10
        retry_delay = 0.2  # 200ms between retries
        
        for attempt in range(max_retries):
            try:
                from ..transport.asterisk import ari_request
                
                # Query UNICASTRTP_LOCAL_ADDRESS variable
                try:
                    addr_response = await ari_request(
                        "GET",
                        f"/ari/channels/{external_channel_id}/variable",
                        params={"variable": "UNICASTRTP_LOCAL_ADDRESS"}
                    )
                    if addr_response and "value" in addr_response:
                        asterisk_rtp_ip = addr_response["value"]
                        log.debug(f"[CALL-HANDLING] Got UNICASTRTP_LOCAL_ADDRESS: {asterisk_rtp_ip}")
                except Exception as e:
                    log.debug(f"[CALL-HANDLING] Could not query UNICASTRTP_LOCAL_ADDRESS: {e}")
                
                # Query UNICASTRTP_LOCAL_PORT variable
                try:
                    port_response = await ari_request(
                        "GET",
                        f"/ari/channels/{external_channel_id}/variable",
                        params={"variable": "UNICASTRTP_LOCAL_PORT"}
                    )
                    if port_response and "value" in port_response:
                        try:
                            asterisk_rtp_port = int(port_response["value"])
                            log.debug(f"[CALL-HANDLING] Got UNICASTRTP_LOCAL_PORT: {asterisk_rtp_port}")
                        except ValueError:
                            log.warning(f"[CALL-HANDLING] Invalid port value: {port_response['value']}")
                except Exception as e:
                    log.debug(f"[CALL-HANDLING] Could not query UNICASTRTP_LOCAL_PORT: {e}")
                
                # If we got both values, we're done
                if asterisk_rtp_ip and asterisk_rtp_port:
                    log.info(f"[CALL-HANDLING] ✅ Asterisk RTP endpoint resolved on attempt {attempt + 1}")
                    log.info(f"[CALL-HANDLING]    Asterisk will send RTP from: {asterisk_rtp_ip}:{asterisk_rtp_port}")
                    break
                
                # If not found yet and not last attempt, retry
                if attempt < max_retries - 1:
                    log.debug(f"[CALL-HANDLING] RTP variables not yet populated, retrying ({attempt + 1}/{max_retries})...")
                    import asyncio
                    await asyncio.sleep(retry_delay)
            
            except Exception as e:
                log.warning(f"[CALL-HANDLING] Error querying RTP endpoint (attempt {attempt + 1}): {e}")
                if attempt < max_retries - 1:
                    import asyncio
                    await asyncio.sleep(retry_delay)
        
        # Fallback: If we couldn't get Asterisk's RTP info, use this strategy
        if not asterisk_rtp_ip or not asterisk_rtp_port:
            log.warning(f"[CALL-HANDLING] ⚠️  Could not query Asterisk RTP endpoint from channel variables")
            log.warning(f"[CALL-HANDLING]    Attempting to use fallback endpoint configuration...")
            
            # FALLBACK STRATEGY: Use Asterisk IP with allocated port
            # This is reliable because:
            # 1. ExternalMedia sends RTP FROM Asterisk's IP
            # 2. We know the port we allocated
            # 3. First RTP packet will confirm/update this if needed
            from ..config import ASTERISK_IP
            
            if ASTERISK_IP:
                asterisk_rtp_ip = ASTERISK_IP
                asterisk_rtp_port = allocated_rtp_port
                log.warning(f"[CALL-HANDLING] ✅ Using fallback endpoint:")
                log.warning(f"[CALL-HANDLING]    Asterisk IP: {asterisk_rtp_ip}")
                log.warning(f"[CALL-HANDLING]    Allocated Port: {asterisk_rtp_port}")
                log.warning(f"[CALL-HANDLING]    Will auto-learn from first RTP packet if address changes")
            else:
                log.error(f"[CALL-HANDLING] ❌ No fallback available: ASTERISK_IP not configured")
                asterisk_rtp_ip = None
                asterisk_rtp_port = None
        
        # Store remote RTP endpoint in MediaSession so we can transmit audio
        media_session = await media_service.get_session(call_id)
        if media_session:
            log.warning(f"[CALL-HANDLING] 🔧 Retrieved MediaSession to set endpoint for {call_id}")
            log.warning(f"[CALL-HANDLING]    Before set_remote_endpoint: remote_ip={media_session.remote_ip}, remote_port={media_session.remote_port}")
            
            # Only set if we have valid endpoint from query
            if asterisk_rtp_ip and asterisk_rtp_port:
                media_session.set_remote_endpoint(asterisk_rtp_ip, asterisk_rtp_port)
                log.warning(f"[CALL-HANDLING]    After set_remote_endpoint: remote_ip={media_session.remote_ip}, remote_port={media_session.remote_port}")
                log.warning(f"[CALL-HANDLING] ✅ MediaSession remote endpoint configured:")
                log.warning(f"[CALL-HANDLING]    Local receiver: 0.0.0.0:{allocated_rtp_port}")
                log.warning(f"[CALL-HANDLING]    Remote sender: {asterisk_rtp_ip}:{asterisk_rtp_port}")
            else:
                # If endpoint query failed, receiver will learn from first RTP packet
                log.warning(f"[CALL-HANDLING] ℹ️  Remote endpoint NOT yet configured")
                log.warning(f"[CALL-HANDLING]    Will be learned from first RTP packet from Asterisk")
                log.warning(f"[CALL-HANDLING]    Local receiver: 0.0.0.0:{allocated_rtp_port}")
                log.warning(f"[CALL-HANDLING]    Remote sender: (will be discovered)")
        else:
            log.error(f"[CALL-HANDLING] ❌ Could not find MediaSession to configure RTP endpoint")
            log.error(f"[CALL-HANDLING] Session retrieval returned None for call_id={call_id}")

        # ========== CALL READY ==========
        log.info("=" * 80)
        log.info(f"[CALL-HANDLING] ✅✅✅ CALL READY FOR INTERACTION")
        log.info("=" * 80)
        log.info(f"[CALL-HANDLING] Call ID: {call_id}")
        log.info(f"[CALL-HANDLING] Caller: {caller_number} → {dnid}")
        log.info(f"[CALL-HANDLING] Bridge: {bridge_id}")
        log.info(f"[CALL-HANDLING] Media Channel: {external_channel_id}")
        log.info(f"[CALL-HANDLING] RTP Configuration:")
        log.info(f"[CALL-HANDLING]   ├─ Local Listen: 0.0.0.0:{allocated_rtp_port} (Python)")
        log.info(f"[CALL-HANDLING]   ├─ Remote Send:  {asterisk_rtp_ip}:{asterisk_rtp_port} (Asterisk)")
        log.info(f"[CALL-HANDLING]   └─ Codec: PCMU (µ-law), 8kHz mono, 160 bytes/20ms")
        log.info("=" * 80)
        log.info(f"[ARI-ORCHESTRATION] Bridge ID: {bridge_id}")
        log.info(f"[ARI-ORCHESTRATION] Caller Channel: {call_id} → {bridge_id}")
        log.info(f"[ARI-ORCHESTRATION] ExternalMedia Channel: {external_channel_id} → {bridge_id}")
        log.info(f"[ARI-ORCHESTRATION] RTP Reception: 0.0.0.0:{allocated_rtp_port} ← {asterisk_rtp_ip}:{asterisk_rtp_port}")
        log.info(f"[ARI-ORCHESTRATION] Asterisk will now mix caller ↔ ExternalMedia bidirectionally")

        # Initialize customer requirement collection (service not available yet, skipping)
        # try:
        #     from ..services.customer_requirement_service import get_customer_requirement_service
        #     req_service = get_customer_requirement_service()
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
