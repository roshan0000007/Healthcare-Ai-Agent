"""
DTMF Language Selection Handler
Manages incoming DTMF digits and language selection with proper state transitions.
Implements strict audio state machine transitions and greeting playback.
"""

import logging
import asyncio
from typing import Optional, Dict, Tuple
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class DTMFLanguageMapping(Enum):
    """DTMF digit to language mapping"""
    DIGIT_1 = ("en", "English")
    DIGIT_2 = ("hi", "Hindi")
    DIGIT_3 = ("bn", "Bengali")


class DTMFLanguageHandler:
    """
    Handles DTMF language selection with proper state machine transitions.
    
    Flow:
    1. Call arrives → AudioState.DTMF_SELECTION
    2. Play language selection prompt (English)
    3. Wait for DTMF digit
    4. Validate digit (1=en, 2=hi, 3=bn)
    5. Lock language in AudioSession
    6. Transition to AudioState.GREETING
    7. Play greeting in selected language
    8. Transition to AudioState.LISTENING
    9. Begin conversation orchestrator
    """
    
    def __init__(self, call_id: str):
        """
        Initialize DTMF handler for a call.
        
        Args:
            call_id: Unique call identifier
        """
        self.call_id = call_id
        self.language_selected = False
        self.language: Optional[str] = None
        self.digit_pressed: Optional[str] = None
        self.selection_time: Optional[datetime] = None
        self.retry_count = 0
        self.max_retries = 3
        
        logger.info(f"[DTMF-HANDLER] Initialized for {call_id}")
    
    async def handle_dtmf_digit(self, digit: str) -> Tuple[bool, Optional[str], str]:
        """
        Handle incoming DTMF digit for language selection.
        
        Args:
            digit: Pressed digit (string)
        
        Returns:
            Tuple of (success, selected_language, message)
        """
        logger.info(f"[DTMF-DIGIT] Received: {self.call_id} → {digit}")
        
        # Validate digit
        if not digit.isdigit():
            msg = f"Invalid DTMF digit: {digit} (not a digit)"
            logger.warning(f"[DTMF-DIGIT] {msg}")
            return False, None, msg
        
        # Map digit to language
        digit_to_lang = {
            "1": "en",    # English
            "2": "hi",    # Hindi
            "3": "bn"     # Bengali
        }
        
        language = digit_to_lang.get(digit)
        if not language:
            self.retry_count += 1
            msg = f"Invalid DTMF digit: {digit} (expected 1-3)"
            logger.warning(
                f"[DTMF-DIGIT] {msg} (retry {self.retry_count}/{self.max_retries})"
            )
            return False, None, msg
        
        # Valid digit - lock language
        self.language = language
        self.digit_pressed = digit
        self.language_selected = True
        self.selection_time = datetime.utcnow()
        
        lang_name = {
            "en": "English",
            "hi": "Hindi",
            "bn": "Bengali"
        }.get(language, language.upper())
        
        logger.info(
            f"[DTMF-DIGIT] ✅ Language selected: {self.call_id} → "
            f"digit {digit} = {lang_name}"
        )
        
        return True, language, f"Language selected: {lang_name}"
    
    async def apply_language_to_session(self, language: str) -> bool:
        """
        Apply selected language to audio session and STT.
        
        Args:
            language: Language code to apply
        
        Returns:
            True if applied successfully
        """
        try:
            from .audio_session import get_audio_session, AudioState, AudioGateReason
            
            audio_session = await get_audio_session(self.call_id)
            if not audio_session:
                logger.warning(f"[DTMF-LANG] Audio session not found: {self.call_id}")
                return False
            
            # Lock language on audio session
            success = audio_session.lock_call_language(language)
            if not success:
                logger.error(
                    f"[DTMF-LANG] Failed to lock language: {self.call_id} "
                    f"(already locked: {audio_session.language})"
                )
                return False
            
            logger.info(f"[DTMF-LANG] ✅ Language locked on audio session: {language}")
            
            # Update STT manager language
            try:
                from ..stt import get_stt_manager
                
                stt_manager = get_stt_manager()
                if stt_manager:
                    stt_session = stt_manager.get_session(self.call_id)
                    if stt_session:
                        stt_session.language = language
                        logger.info(f"[DTMF-LANG] ✅ STT language updated: {language}")
                    else:
                        logger.warning(f"[DTMF-LANG] STT session not found: {self.call_id}")
                else:
                    logger.warning(f"[DTMF-LANG] STT manager not available")
            except Exception as e:
                logger.warning(f"[DTMF-LANG] Error updating STT language: {e}")
            
            return True
            
        except Exception as e:
            logger.error(f"[DTMF-LANG] Error applying language: {e}", exc_info=True)
            return False
    
    async def play_greeting(self, language: str) -> bool:
        """
        Play language-specific greeting to caller.
        
        Args:
            language: Language code
        
        Returns:
            True if played successfully
        """
        try:
            from .audio_session import get_audio_session, AudioState
            from .dtmf_prompts import get_greeting_audio
            from ..services.media_service import get_media_service
            
            # Transition to GREETING state
            audio_session = await get_audio_session(self.call_id)
            if audio_session:
                await audio_session.transition_state(
                    AudioState.GREETING,
                    reason="Playing language-specific greeting"
                )
            
            # Get greeting audio
            greeting_audio = get_greeting_audio(language)
            if not greeting_audio:
                logger.error(
                    f"[DTMF-GREETING] Greeting not available for {language}"
                )
                return False
            
            logger.info(
                f"[DTMF-GREETING] 🎙️ Playing greeting: {self.call_id} → "
                f"{language} ({len(greeting_audio)} bytes)"
            )
            
            # Send greeting via RTP
            media_service = get_media_service()
            if not media_service:
                logger.error(f"[DTMF-GREETING] Media service not available: {self.call_id}")
                return False
            
            media_session = await media_service.get_session(self.call_id)
            if not media_session:
                logger.error(f"[DTMF-GREETING] Media session not found: {self.call_id}")
                return False
            
            # Calculate greeting duration in ms (µ-law at 8kHz = 1 byte per 125µs)
            # Duration = bytes * 125µs = bytes * 0.125ms
            duration_ms = int((len(greeting_audio) * 1000) / 8000)
            
            success = await media_session.send_audio_response(greeting_audio)
            if success:
                logger.info(
                    f"[DTMF-GREETING] ✅ Greeting sent successfully "
                    f"({len(greeting_audio)} bytes, ~{duration_ms}ms)"
                )
                
                # Wait for greeting to finish playing
                await asyncio.sleep(duration_ms / 1000.0 + 0.5)  # Add 500ms buffer
                
                return True
            else:
                logger.error(
                    f"[DTMF-GREETING] Failed to send greeting to {self.call_id}"
                )
                return False
            
        except Exception as e:
            logger.error(f"[DTMF-GREETING] Error playing greeting: {e}", exc_info=True)
            return False
    
    async def transition_to_listening(self) -> bool:
        """
        Transition audio session from GREETING to LISTENING state.
        
        Returns:
            True if transition successful
        """
        try:
            from .audio_session import get_audio_session, AudioState
            
            audio_session = await get_audio_session(self.call_id)
            if not audio_session:
                logger.error(f"[DTMF-LISTENING] Audio session not found: {self.call_id}")
                return False
            
            # Discard any stale audio frames from RTP buffer before listening
            discarded = await audio_session.discard_rx_buffer()
            logger.info(
                f"[DTMF-LISTENING] Discarded {discarded} stale frames before opening microphone"
            )
            
            # Transition to LISTENING state
            success = await audio_session.transition_state(
                AudioState.LISTENING,
                reason="Language selection complete, opening microphone"
            )
            
            if success:
                # Ungate audio input explicitly (should already be ungated by state machine)
                await audio_session.unlock_audio_input_atomic()
                
                logger.info(
                    f"[DTMF-LISTENING] ✅ Transitioned to LISTENING: {self.call_id}"
                )
                
                # Increment turn counter for conversation
                audio_session.turn_id = 1
                
                return True
            else:
                logger.error(
                    f"[DTMF-LISTENING] Failed to transition to LISTENING: {self.call_id}"
                )
                return False
            
        except Exception as e:
            logger.error(f"[DTMF-LISTENING] Error: {e}", exc_info=True)
            return False
    
    async def play_language_selection_prompt(self) -> bool:
        """
        Play language selection prompt to caller.
        
        Flow:
        1. Transition to DTMF_SELECTION state
        2. Play "Press 1 for English, 2 for Hindi, 3 for Bengali" prompt
        3. Wait for DTMF input
        
        Returns:
            True if prompt played successfully
        """
        try:
            from .audio_session import get_audio_session, AudioState
            from .dtmf_prompts import get_language_selection_audio
            from ..services.media_service import get_media_service
            
            # Transition to DTMF_SELECTION state
            audio_session = await get_audio_session(self.call_id)
            if audio_session:
                await audio_session.transition_state(
                    AudioState.DTMF_SELECTION,
                    reason="Waiting for DTMF language selection"
                )
            
            # Get language selection prompt
            selection_prompt = get_language_selection_audio()
            if not selection_prompt:
                logger.error(
                    f"[DTMF-PROMPT] Language selection prompt not available"
                )
                return False
            
            logger.info(
                f"[DTMF-PROMPT] 📢 Playing language selection prompt: "
                f"{self.call_id} ({len(selection_prompt)} bytes)"
            )
            
            # Send prompt via RTP
            media_service = get_media_service()
            if not media_service:
                logger.error(f"[DTMF-PROMPT] Media service not available: {self.call_id}")
                return False
            
            media_session = await media_service.get_session(self.call_id)
            if not media_session:
                logger.error(f"[DTMF-PROMPT] Media session not found: {self.call_id}")
                return False
            
            success = await media_session.send_audio_response(selection_prompt)
            if success:
                duration_ms = int((len(selection_prompt) * 1000) / 8000)
                logger.info(
                    f"[DTMF-PROMPT] ✅ Language selection prompt sent "
                    f"({len(selection_prompt)} bytes, ~{duration_ms}ms)"
                )
                return True
            else:
                logger.error(
                    f"[DTMF-PROMPT] Failed to send language selection prompt"
                )
                return False
            
        except Exception as e:
            logger.error(f"[DTMF-PROMPT] Error: {e}", exc_info=True)
            return False
    
    async def handle_complete_flow(self, digit: str) -> bool:
        """
        Handle complete DTMF language selection flow.
        
        Steps:
        1. Validate and process DTMF digit
        2. Apply language to session
        3. Play greeting
        4. Transition to listening
        
        Args:
            digit: Pressed DTMF digit
        
        Returns:
            True if complete flow successful
        """
        # Step 1: Handle digit
        success, language, message = await self.handle_dtmf_digit(digit)
        if not success:
            logger.warning(f"[DTMF-FLOW] Invalid digit: {message}")
            return False
        
        logger.info(f"[DTMF-FLOW] Step 1/4: DTMF digit validated → {language}")
        
        # Step 2: Apply language
        success = await self.apply_language_to_session(language)
        if not success:
            logger.error(f"[DTMF-FLOW] Failed to apply language: {language}")
            return False
        
        logger.info(f"[DTMF-FLOW] Step 2/4: Language applied → {language}")
        
        # Step 3: Play greeting
        success = await self.play_greeting(language)
        if not success:
            logger.warning(f"[DTMF-FLOW] Failed to play greeting (continuing anyway)")
            # Don't fail - continue even if greeting fails
        
        logger.info(f"[DTMF-FLOW] Step 3/4: Greeting played in {language}")
        
        # Step 4: Transition to listening
        success = await self.transition_to_listening()
        if not success:
            logger.error(f"[DTMF-FLOW] Failed to transition to listening")
            return False
        
        logger.info(f"[DTMF-FLOW] Step 4/4: Transitioned to LISTENING state")
        logger.info(
            f"[DTMF-FLOW] ✅ COMPLETE: Language selection flow finished for {self.call_id}"
        )
        
        return True
    
    def get_state(self) -> dict:
        """
        Get current handler state.
        
        Returns:
            State dictionary
        """
        return {
            'call_id': self.call_id,
            'language': self.language,
            'language_selected': self.language_selected,
            'digit_pressed': self.digit_pressed,
            'selection_time': self.selection_time.isoformat() if self.selection_time else None,
            'retry_count': self.retry_count,
            'max_retries': self.max_retries
        }
    
    def __repr__(self) -> str:
        """String representation"""
        status = "✅ SELECTED" if self.language_selected else "⏳ PENDING"
        return (
            f"<DTMFLanguageHandler {self.call_id} "
            f"language={self.language} {status}>"
        )


# Global cache of DTMF handlers per call
_dtmf_handlers: Dict[str, DTMFLanguageHandler] = {}
_dtmf_handlers_lock = asyncio.Lock()


async def create_dtmf_handler(call_id: str) -> DTMFLanguageHandler:
    """
    Create DTMF handler for a call.
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        DTMFLanguageHandler instance
    """
    global _dtmf_handlers
    
    async with _dtmf_handlers_lock:
        if call_id in _dtmf_handlers:
            logger.debug(f"[DTMF-HANDLER] Returning existing handler: {call_id}")
            return _dtmf_handlers[call_id]
        
        handler = DTMFLanguageHandler(call_id)
        _dtmf_handlers[call_id] = handler
        
        logger.info(f"[DTMF-HANDLER] ✅ Created: {call_id}")
        return handler


async def get_dtmf_handler(call_id: str) -> Optional[DTMFLanguageHandler]:
    """
    Get DTMF handler for a call.
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        DTMFLanguageHandler or None if not found
    """
    global _dtmf_handlers
    
    async with _dtmf_handlers_lock:
        return _dtmf_handlers.get(call_id)


async def delete_dtmf_handler(call_id: str) -> bool:
    """
    Delete DTMF handler for a call.
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        True if deleted, False if not found
    """
    global _dtmf_handlers
    
    async with _dtmf_handlers_lock:
        if call_id in _dtmf_handlers:
            del _dtmf_handlers[call_id]
            logger.info(f"[DTMF-HANDLER] 🧹 Deleted: {call_id}")
            return True
        
        logger.warning(f"[DTMF-HANDLER] ⚠️ Not found for deletion: {call_id}")
        return False


def get_all_handlers() -> Dict[str, DTMFLanguageHandler]:
    """
    Get all active DTMF handlers.
    
    Returns:
        Dictionary of all handlers
    """
    global _dtmf_handlers
    return _dtmf_handlers.copy()
