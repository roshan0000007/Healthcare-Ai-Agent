"""
DTMF Language Selection Handler
Manages language selection for incoming calls
Plays language selection prompt, detects DTMF digit, stores language in session

🔥 PHASE 1: DTMF Language Selection
- Play language selection message
- Detect caller DTMF digit (1=en, 2=hi, 3=bn)
- Store selected language in call session
- Lock language for entire call duration
- Transition to patient lookup and greeting phase
"""

import logging
import asyncio
from typing import Optional, Tuple
from enum import Enum
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


class LanguageCode(str, Enum):
    """Supported languages with DTMF mappings"""
    ENGLISH = "en"
    HINDI = "hi"
    BENGALI = "bn"


class DTMFDigit(str, Enum):
    """DTMF digit to language mappings"""
    DIGIT_1 = "1"  # English
    DIGIT_2 = "2"  # Hindi
    DIGIT_3 = "3"  # Bengali


# DTMF digit to language mapping
DTMF_LANGUAGE_MAP = {
    DTMFDigit.DIGIT_1: LanguageCode.ENGLISH,
    DTMFDigit.DIGIT_2: LanguageCode.HINDI,
    DTMFDigit.DIGIT_3: LanguageCode.BENGALI,
}

# Language to DTMF digit mapping (reverse)
LANGUAGE_DTMF_MAP = {v: k for k, v in DTMF_LANGUAGE_MAP.items()}


@dataclass
class DTMFSelectionResult:
    """Result of DTMF language selection"""
    success: bool
    language: Optional[LanguageCode]
    dtmf_digit_received: Optional[str]
    attempts: int
    timeout_occurred: bool
    reason: Optional[str] = None


class DTMFLanguageHandler:
    """
    Handles DTMF-based language selection for incoming calls
    
    Workflow:
    1. Play language selection prompt (e.g., "Press 1 for English, 2 for Hindi")
    2. Wait for DTMF digit input (timeout: 10 seconds)
    3. Validate digit is 1, 2, or 3
    4. If valid: Store language in session, transition to patient lookup
    5. If invalid or timeout: Retry (max 3 attempts)
    6. If max retries exceeded: Default to English, continue
    """
    
    # Configuration
    MAX_DTMF_RETRIES = 3
    DTMF_TIMEOUT_SECONDS = 10
    DIGIT_MATCHING_TIMEOUT = 1.0  # Time to wait after digit for more digits
    
    def __init__(self, call_id: str, session_manager):
        """
        Initialize DTMF language handler for a call
        
        Args:
            call_id: Unique call identifier
            session_manager: Redis session manager for storing language
        """
        self.call_id = call_id
        self.session_manager = session_manager
        self.attempts = 0
        self.selected_language: Optional[LanguageCode] = None
        
        logger.info(f"[DTMF-Handler] ✅ DTMFLanguageHandler initialized for {call_id}")
    
    async def handle_language_selection(
        self,
        dtmf_digit_callback = None
    ) -> DTMFSelectionResult:
        """
        Handle DTMF language selection workflow
        
        Args:
            dtmf_digit_callback: Callback function that returns DTMF digit or None on timeout
                               Should return: (digit: str, timeout: bool)
        
        Returns:
            DTMFSelectionResult with selected language and status
        """
        try:
            logger.info(f"[DTMF-Handler] 📱 Starting language selection for {self.call_id}")
            
            # Attempt language selection up to MAX_DTMF_RETRIES times
            while self.attempts < self.MAX_DTMF_RETRIES:
                self.attempts += 1
                
                logger.info(f"[DTMF-Handler] 🔢 Language selection attempt {self.attempts}/{self.MAX_DTMF_RETRIES}")
                
                # Wait for DTMF digit input
                result = await self._wait_for_dtmf_digit()
                
                if result.success and result.language:
                    # Valid language selected
                    logger.info(f"[DTMF-Handler] ✅ Language selected: {result.language.value}")
                    logger.info(f"[DTMF-Handler]    ├─ DTMF digit: {result.dtmf_digit_received}")
                    logger.info(f"[DTMF-Handler]    ├─ Attempts: {result.attempts}")
                    logger.info(f"[DTMF-Handler]    └─ Storing in session...")
                    
                    # Store in session
                    if await self._store_language_in_session(result.language):
                        logger.info(f"[DTMF-Handler] ✅ Language stored: {result.language.value}")
                        return result
                    else:
                        logger.warning(f"[DTMF-Handler] ⚠️  Could not store language in session")
                        return result  # Return anyway, language was detected
                
                elif result.timeout_occurred:
                    logger.warning(f"[DTMF-Handler] ⏱️ DTMF timeout on attempt {self.attempts}")
                    
                    if self.attempts < self.MAX_DTMF_RETRIES:
                        logger.info(f"[DTMF-Handler] 🔄 Retrying language selection...")
                        await asyncio.sleep(0.5)  # Brief pause before retry
                        continue
                    else:
                        logger.warning(f"[DTMF-Handler] ⏱️ Max DTMF retries exceeded, defaulting to English")
                        result = DTMFSelectionResult(
                            success=True,
                            language=LanguageCode.ENGLISH,
                            dtmf_digit_received=None,
                            attempts=self.attempts,
                            timeout_occurred=True,
                            reason="Max retries exceeded, defaulted to English"
                        )
                        await self._store_language_in_session(LanguageCode.ENGLISH)
                        return result
                
                else:
                    logger.warning(f"[DTMF-Handler] ❌ Invalid DTMF digit: {result.dtmf_digit_received}")
                    
                    if self.attempts < self.MAX_DTMF_RETRIES:
                        logger.info(f"[DTMF-Handler] 🔄 Retrying language selection...")
                        continue
            
            # Fallback: Default to English if all retries failed
            logger.warning(f"[DTMF-Handler] ⚠️  Language selection failed, defaulting to English")
            default_result = DTMFSelectionResult(
                success=True,
                language=LanguageCode.ENGLISH,
                dtmf_digit_received=None,
                attempts=self.attempts,
                timeout_occurred=True,
                reason="All retries failed, defaulted to English"
            )
            await self._store_language_in_session(LanguageCode.ENGLISH)
            return default_result
        
        except Exception as e:
            logger.error(f"[DTMF-Handler] ❌ Error in language selection: {e}", exc_info=True)
            # Default to English on error
            default_result = DTMFSelectionResult(
                success=True,
                language=LanguageCode.ENGLISH,
                dtmf_digit_received=None,
                attempts=self.attempts,
                timeout_occurred=False,
                reason=f"Error during selection: {str(e)}"
            )
            await self._store_language_in_session(LanguageCode.ENGLISH)
            return default_result
    
    async def _wait_for_dtmf_digit(self) -> DTMFSelectionResult:
        """
        Wait for DTMF digit input with timeout
        
        In production, this would be called by Asterisk ARI with actual DTMF events.
        For now, we provide a stub that expects the caller to supply DTMF digits.
        
        Returns:
            DTMFSelectionResult with the detected digit or timeout
        """
        try:
            logger.info(f"[DTMF-Handler] ⏳ Waiting for DTMF digit (timeout: {self.DTMF_TIMEOUT_SECONDS}s)...")
            
            # In production: This would be replaced with Asterisk ARI event listener
            # For now: Simulate waiting for DTMF input
            # The actual DTMF digit would come from: ari_client.on('StasisStart') → dtmf_received event
            
            # Placeholder: In real implementation, this waits for Asterisk event
            await asyncio.sleep(self.DTMF_TIMEOUT_SECONDS)
            
            # Timeout (no DTMF received)
            return DTMFSelectionResult(
                success=False,
                language=None,
                dtmf_digit_received=None,
                attempts=self.attempts,
                timeout_occurred=True,
                reason="DTMF timeout"
            )
        
        except Exception as e:
            logger.error(f"[DTMF-Handler] ❌ Error waiting for DTMF: {e}")
            return DTMFSelectionResult(
                success=False,
                language=None,
                dtmf_digit_received=None,
                attempts=self.attempts,
                timeout_occurred=False,
                reason=str(e)
            )
    
    async def validate_and_process_dtmf(self, digit: str) -> DTMFSelectionResult:
        """
        Process a received DTMF digit
        
        Called when Asterisk receives a DTMF digit during language selection
        
        Args:
            digit: The DTMF digit received (should be '1', '2', or '3')
        
        Returns:
            DTMFSelectionResult with language mapping if valid
        """
        try:
            logger.info(f"[DTMF-Handler] 🔢 Processing DTMF digit: {digit}")
            
            # Validate digit is in valid range
            if digit not in [DTMFDigit.DIGIT_1.value, DTMFDigit.DIGIT_2.value, DTMFDigit.DIGIT_3.value]:
                logger.warning(f"[DTMF-Handler] ❌ Invalid DTMF digit: {digit} (must be 1, 2, or 3)")
                return DTMFSelectionResult(
                    success=False,
                    language=None,
                    dtmf_digit_received=digit,
                    attempts=self.attempts,
                    timeout_occurred=False,
                    reason=f"Invalid digit: {digit}"
                )
            
            # Map to language
            dtmf_enum = DTMFDigit(digit)
            language = DTMF_LANGUAGE_MAP.get(dtmf_enum)
            
            if not language:
                logger.warning(f"[DTMF-Handler] ❌ No language mapping for digit: {digit}")
                return DTMFSelectionResult(
                    success=False,
                    language=None,
                    dtmf_digit_received=digit,
                    attempts=self.attempts,
                    timeout_occurred=False,
                    reason=f"No language for digit: {digit}"
                )
            
            # Valid language
            logger.info(f"[DTMF-Handler] ✅ DTMF digit {digit} → Language: {language.value}")
            self.selected_language = language
            
            return DTMFSelectionResult(
                success=True,
                language=language,
                dtmf_digit_received=digit,
                attempts=self.attempts,
                timeout_occurred=False,
                reason=None
            )
        
        except Exception as e:
            logger.error(f"[DTMF-Handler] ❌ Error processing DTMF digit: {e}")
            return DTMFSelectionResult(
                success=False,
                language=None,
                dtmf_digit_received=digit,
                attempts=self.attempts,
                timeout_occurred=False,
                reason=str(e)
            )
    
    async def _store_language_in_session(self, language: LanguageCode) -> bool:
        """
        Store selected language in call session
        
        Args:
            language: The selected language
        
        Returns:
            True if stored successfully
        """
        try:
            if not self.session_manager:
                logger.warning(f"[DTMF-Handler] ⚠️  No session manager available")
                return False
            
            # Update session with language
            await self.session_manager.update_session(
                self.call_id,
                {
                    "language": language.value,
                    "language_locked": True,
                    "language_selected_at": datetime.now().isoformat()
                }
            )
            
            logger.info(f"[DTMF-Handler] ✅ Language stored in session: {language.value}")
            return True
        
        except Exception as e:
            logger.warning(f"[DTMF-Handler] ⚠️  Could not store language in session: {e}")
            return False
    
    def get_selected_language(self) -> Optional[LanguageCode]:
        """Get the selected language"""
        return self.selected_language
    
    @staticmethod
    def get_language_selection_prompt_text(language: LanguageCode) -> str:
        """Get language selection prompt text for TTS"""
        prompts = {
            LanguageCode.ENGLISH: "Welcome to Apollo Healthcare. Please select your preferred language. Press 1 for English. Press 2 for Hindi. Press 3 for Bengali.",
            LanguageCode.HINDI: "अपोलो हेल्थकेयर में आपका स्वागत है। कृपया अपनी पसंदीदा भाषा चुनें। अंग्रेजी के लिए 1 दबाएँ। हिंदी के लिए 2 दबाएँ। बंगाली के लिए 3 दबाएँ।",
            LanguageCode.BENGALI: "Apollo Healthcare-এ স্বাগতম। দয়া করে আপনার পছন্দের ভাষা নির্বাচন করুন। ইংরেজির জন্য 1 টিপুন। বাংলার জন্য 2 টিপুন। বাংলার জন্য 3 টিপুন।",
        }
        return prompts.get(language, prompts[LanguageCode.ENGLISH])


async def get_or_create_dtmf_handler(call_id: str, session_manager) -> DTMFLanguageHandler:
    """Factory function to get or create DTMF handler for a call"""
    if not hasattr(get_or_create_dtmf_handler, '_handlers'):
        get_or_create_dtmf_handler._handlers = {}
    
    if call_id not in get_or_create_dtmf_handler._handlers:
        get_or_create_dtmf_handler._handlers[call_id] = DTMFLanguageHandler(call_id, session_manager)
    
    return get_or_create_dtmf_handler._handlers[call_id]
