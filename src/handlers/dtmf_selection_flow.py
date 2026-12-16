"""
DTMF Language Selection Flow
Complete flow orchestration for DTMF-based language selection.
Integrates with ARI event handler and AudioSession state machine.
"""

import logging
import asyncio
from typing import Optional, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


async def handle_incoming_call_dtmf_flow(
    call_id: str,
    tenant_id: int,
    caller_number: str,
    dnid: str
) -> Tuple[bool, Optional[str], str]:
    """
    Handle complete incoming call flow with DTMF language selection.
    
    This is called from ARI StasisStart handler after:
    - Channel is answered
    - Bridge created
    - ExternalMedia created and added to bridge
    
    Flow:
    1. Create AudioSession with strict gating
    2. Create DTMF handler
    3. Transition audio state to DTMF_SELECTION
    4. Play language selection prompt (English, Hindi, Bengali)
    5. Wait for DTMF digit (with timeout and retry)
    6. Process language selection
    7. Play greeting in selected language
    8. Transition to LISTENING for conversation
    
    Args:
        call_id: Asterisk channel ID
        tenant_id: Tenant ID from DNID resolution
        caller_number: Caller's phone number (normalized)
        dnid: DNID (dialed number)
    
    Returns:
        Tuple of (success, language_selected, message)
    """
    try:
        logger.info(
            f"[DTMF-FLOW-START] Incoming call: {call_id} "
            f"caller={caller_number} dnid={dnid} tenant_id={tenant_id}"
        )
        
        # ===== STEP 1: Create AudioSession =====
        try:
            from ..voice.audio_session import create_audio_session, AudioState
            
            audio_session = await create_audio_session(call_id, language="en")
            logger.info(
                f"[DTMF-FLOW] Step 1/7: AudioSession created → "
                f"state={audio_session.current_state.value} gated=True"
            )
        except Exception as e:
            msg = f"Failed to create AudioSession: {e}"
            logger.error(f"[DTMF-FLOW] ❌ {msg}")
            return False, None, msg
        
        # ===== STEP 2: Create DTMF Handler =====
        try:
            from .dtmf_language_handler import create_dtmf_handler
            
            dtmf_handler = await create_dtmf_handler(call_id)
            logger.info(f"[DTMF-FLOW] Step 2/7: DTMF handler created")
        except Exception as e:
            msg = f"Failed to create DTMF handler: {e}"
            logger.error(f"[DTMF-FLOW] ❌ {msg}")
            return False, None, msg
        
        # ===== STEP 3: Play Language Selection Prompt (Updated for Hindi & Bengali) =====
        try:
            # Play prompt in multiple languages for caller to understand
            success = await dtmf_handler.play_language_selection_prompt()
            if not success:
                logger.warning(
                    f"[DTMF-FLOW] ⚠️ Failed to play language selection prompt "
                    f"(continuing with default)"
                )
                # Continue anyway - will default to English
            else:
                logger.info(
                    f"[DTMF-FLOW] Step 3/7: Language selection prompt played "
                    f"(Press 1 for English, 2 for Hindi, 3 for Bengali)"
                )
        except Exception as e:
            logger.warning(f"[DTMF-FLOW] ⚠️ Error playing prompt: {e}")
            # Continue - timeout will apply
        
        # ===== STEP 4: Wait for DTMF Input (with timeout and retry) =====
        dtmf_received = False
        selected_language = None
        max_retries = 3
        retry_count = 0
        timeout_per_digit = 10  # seconds
        
        logger.info(
            f"[DTMF-FLOW] Step 4/7: Waiting for DTMF input "
            f"(timeout={timeout_per_digit}s, retries={max_retries})"
        )
        
        while retry_count < max_retries:
            # ⏳ Wait for caller to press digit (via ARI event)
            # This is handled by DTMF event handler which calls handle_dtmf_digit()
            # We'll use a flag to detect when digit is received
            
            # Note: DTMF reception happens asynchronously via ARI events
            # The ARI handler will call dtmf_handler.handle_complete_flow(digit)
            # We need to wait for that to complete
            
            # Check if language already selected (by DTMF handler processing async event)
            if dtmf_handler.language_selected:
                dtmf_received = True
                selected_language = dtmf_handler.language
                logger.info(
                    f"[DTMF-FLOW] Step 4/7: DTMF received → "
                    f"digit={dtmf_handler.digit_pressed} language={selected_language}"
                )
                break
            
            # Wait briefly and check again
            await asyncio.sleep(0.5)
            retry_count += 1
            
            # Check timeout (simple polling approach)
            if retry_count * 0.5 > timeout_per_digit * max_retries:
                logger.warning(
                    f"[DTMF-FLOW] ⚠️ DTMF timeout after "
                    f"{timeout_per_digit * max_retries}s - defaulting to English"
                )
                dtmf_received = False
                selected_language = "en"
                break
        
        if not selected_language:
            selected_language = "en"  # Default to English
            logger.info(f"[DTMF-FLOW] Defaulting to English (no DTMF received)")
        
        # ===== STEP 5: Apply Language and Greeting =====
        try:
            # If DTMF was received, complete flow was already called
            if dtmf_received:
                logger.info(
                    f"[DTMF-FLOW] Step 5/7: DTMF flow already completed "
                    f"(language={selected_language})"
                )
            else:
                # DTMF timeout - apply language manually
                logger.info(
                    f"[DTMF-FLOW] Step 5/7: Applying default language "
                    f"and playing greeting ({selected_language})"
                )
                
                # Apply language
                success = await dtmf_handler.apply_language_to_session(selected_language)
                if not success:
                    logger.warning(f"[DTMF-FLOW] ⚠️ Failed to apply language")
                
                # Play greeting
                success = await dtmf_handler.play_greeting(selected_language)
                if not success:
                    logger.warning(f"[DTMF-FLOW] ⚠️ Failed to play greeting")
        except Exception as e:
            logger.warning(f"[DTMF-FLOW] ⚠️ Error in language/greeting step: {e}")
        
        # ===== STEP 6: Transition to LISTENING =====
        try:
            success = await dtmf_handler.transition_to_listening()
            if not success:
                msg = "Failed to transition to LISTENING state"
                logger.error(f"[DTMF-FLOW] ❌ {msg}")
                return False, selected_language, msg
            
            logger.info(f"[DTMF-FLOW] Step 6/7: Transitioned to LISTENING")
        except Exception as e:
            msg = f"Error transitioning to LISTENING: {e}"
            logger.error(f"[DTMF-FLOW] ❌ {msg}")
            return False, selected_language, msg
        
        # ===== STEP 7: Save Session State =====
        try:
            from ..redis import update_session as redis_update_session, build_call_session_key
            
            session_key = build_call_session_key(call_id)
            await redis_update_session(
                session_key,
                {
                    "language": selected_language,
                    "language_locked": True,
                    "dtmf_selection_complete": True,
                    "dtmf_digit": dtmf_handler.digit_pressed,
                    "audio_state": audio_session.current_state.value,
                    "language_selected_at": datetime.utcnow().isoformat()
                },
                ttl_seconds=3600
            )
            logger.info(f"[DTMF-FLOW] Step 7/7: Session state saved to Redis")
        except Exception as e:
            logger.warning(f"[DTMF-FLOW] ⚠️ Error saving session state: {e}")
        
        # ===== COMPLETE =====
        logger.info(
            f"[DTMF-FLOW] ✅ COMPLETE: Language selection flow finished "
            f"({call_id} → {selected_language})"
        )
        
        return True, selected_language, f"Language selected: {selected_language}"
        
    except Exception as e:
        msg = f"Unexpected error in DTMF flow: {e}"
        logger.error(f"[DTMF-FLOW] ❌ {msg}", exc_info=True)
        return False, None, msg


async def handle_dtmf_digit_event(call_id: str, digit: str) -> bool:
    """
    Handle DTMF digit event from ARI.
    
    This is called by ARI handler when ChannelDtmfReceived event arrives.
    
    Args:
        call_id: Call identifier
        digit: Pressed digit
    
    Returns:
        True if processed successfully
    """
    try:
        logger.info(f"[DTMF-EVENT] Received digit: {call_id} → {digit}")
        
        # Get DTMF handler
        from .dtmf_language_handler import get_dtmf_handler
        
        dtmf_handler = await get_dtmf_handler(call_id)
        if not dtmf_handler:
            logger.warning(f"[DTMF-EVENT] ⚠️ DTMF handler not found: {call_id}")
            return False
        
        # Check if language already selected
        if dtmf_handler.language_selected:
            logger.info(
                f"[DTMF-EVENT] Language already selected: {dtmf_handler.language} "
                f"(ignoring digit {digit})"
            )
            return True
        
        # Execute complete flow
        success = await dtmf_handler.handle_complete_flow(digit)
        
        if success:
            logger.info(
                f"[DTMF-EVENT] ✅ DTMF flow completed: {call_id} → {dtmf_handler.language}"
            )
            return True
        else:
            logger.warning(f"[DTMF-EVENT] ⚠️ DTMF flow failed")
            return False
            
    except Exception as e:
        logger.error(f"[DTMF-EVENT] ❌ Error handling DTMF digit: {e}", exc_info=True)
        return False


async def cleanup_dtmf_handler(call_id: str) -> bool:
    """
    Clean up DTMF handler on call end.
    
    Args:
        call_id: Call identifier
    
    Returns:
        True if cleaned up successfully
    """
    try:
        from .dtmf_language_handler import delete_dtmf_handler
        
        success = await delete_dtmf_handler(call_id)
        if success:
            logger.info(f"[DTMF-CLEANUP] ✅ DTMF handler cleaned up: {call_id}")
        else:
            logger.debug(f"[DTMF-CLEANUP] ⚠️ DTMF handler not found for cleanup: {call_id}")
        
        return True
    except Exception as e:
        logger.warning(f"[DTMF-CLEANUP] ⚠️ Error cleaning up DTMF handler: {e}")
        return False
