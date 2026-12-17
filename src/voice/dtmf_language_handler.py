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
    
    🔥 UPDATED: Full Hindi & Bengali support (Press 1=English, 2=Hindi, 3=Bengali)
    
    Workflow:
    1. Play language selection prompt (English, Hindi, Bengali)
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
    
    def __init__(self, call_id: str, session_manager=None):
        """
        Initialize DTMF language handler for a call
        
        Args:
            call_id: Unique call identifier
            session_manager: Redis session manager for storing language (optional)
        """
        self.call_id = call_id
        self.session_manager = session_manager
        self.attempts = 0
        self.selected_language: Optional[LanguageCode] = None
        self.language_selected = False
        self.digit_pressed: Optional[str] = None
        
        logger.info(f"[DTMF-Handler] ✅ DTMFLanguageHandler initialized for {call_id}")
    
    # Properties for dtmf_selection_flow compatibility
    @property
    def language(self) -> Optional[str]:
        """Get selected language code (en, hi, bn)"""
        return self.selected_language.value if self.selected_language else None
    
    async def play_language_selection_prompt(self) -> bool:
        """
        Play language selection prompt with all three languages
        
        💬 "Press 1 for English, 2 for Hindi, 3 for Bengali"
        
        Returns:
            True if playback successful
        """
        try:
            logger.info(f"[DTMF-Handler] 🔊 Playing language selection prompt (EN/HI/BN)")
            
            from ..voice.dtmf_prompts import get_language_selection_audio
            from ..services.media_service import MediaService
            
            # Get cached DTMF menu audio
            dtmf_audio = get_language_selection_audio()
            
            if not dtmf_audio:
                logger.warning(f"[DTMF-Handler] ⚠️ Language selection audio not available")
                return False
            
            logger.info(f"[DTMF-Handler] 📢 DTMF audio retrieved: {len(dtmf_audio)} bytes")
            
            # Send audio via media service
            media_service = MediaService.get_instance()
            if media_service:
                media_session = await media_service.get_session(self.call_id)
                if media_session:
                    logger.info(f"[DTMF-Handler] 📡 Streaming DTMF menu to caller...")
                    await media_session.send_audio_response(dtmf_audio)
                    logger.info(f"[DTMF-Handler] ✅ DTMF menu sent successfully")
                    return True
                else:
                    logger.warning(f"[DTMF-Handler] ⚠️ Media session not found")
                    return False
            else:
                logger.warning(f"[DTMF-Handler] ⚠️ Media service not available")
                return False
                
        except Exception as e:
            logger.error(f"[DTMF-Handler] Error playing prompt: {e}")
            return False
    
    async def play_greeting(self, language: str) -> bool:
        """
        Play greeting in selected language
        
        Args:
            language: Language code (en, hi, bn)
        
        Returns:
            True if playback successful
        """
        try:
            lang_code = LanguageCode(language) if isinstance(language, str) else language
            
            greetings = {
                LanguageCode.ENGLISH: "Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?",
                LanguageCode.HINDI: "अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?",
                LanguageCode.BENGALI: "নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায्য করতে পারি?",
            }
            
            greeting = greetings.get(lang_code, greetings[LanguageCode.ENGLISH])
            logger.info(f"[DTMF-Handler] 🔊 Playing greeting ({language}): {greeting[:50]}...")
            
            from ..voice.dtmf_prompts import get_greeting_audio
            from ..services.media_service import MediaService
            from ..tts import get_tts_service
            from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
            
            # Get cached greeting audio first
            greeting_audio = get_greeting_audio(language)
            
            # If not cached, synthesize it in real-time
            if not greeting_audio:
                logger.info(f"[DTMF-Handler] 📢 Greeting not in cache, synthesizing in real-time...")
                
                try:
                    tts_service = get_tts_service()
                    if tts_service:
                        result = await tts_service.convert_response_to_speech(
                            call_id=self.call_id,
                            text=greeting,
                            language=language,
                            voice="shubh",
                            timeout_seconds=10,
                            skip_aggressive_processing=True  # Skip aggressive processing
                        )
                        
                        if result.get('success') and result.get('audio_data'):
                            audio_bytes = result['audio_data']
                            logger.info(f"[DTMF-Handler] ✅ Greeting synthesized: {len(audio_bytes)} bytes")
                            
                            # Convert to µ-law if needed
                            try:
                                if audio_bytes.startswith(b'RIFF'):
                                    logger.info(f"[DTMF-Handler] Converting WAV to µ-law...")
                                    greeting_audio = wav_to_ulaw_8k(audio_bytes)
                                else:
                                    logger.info(f"[DTMF-Handler] Converting PCM to µ-law...")
                                    greeting_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                                
                                # Pad to 160-byte alignment
                                remainder = len(greeting_audio) % 160
                                if remainder != 0:
                                    padding_needed = 160 - remainder
                                    greeting_audio = greeting_audio + (b'\x00' * padding_needed)
                                
                                logger.info(f"[DTMF-Handler] ✅ Converted to µ-law: {len(greeting_audio)} bytes")
                            except Exception as e:
                                logger.warning(f"[DTMF-Handler] ⚠️ Conversion failed, using raw audio: {e}")
                                greeting_audio = audio_bytes
                        else:
                            logger.warning(f"[DTMF-Handler] ⚠️ TTS synthesis failed: {result}")
                            return False
                    else:
                        logger.warning(f"[DTMF-Handler] ⚠️ TTS service not available")
                        return False
                
                except Exception as e:
                    logger.error(f"[DTMF-Handler] ❌ Error synthesizing greeting: {e}")
                    return False
            
            if not greeting_audio:
                logger.warning(f"[DTMF-Handler] ⚠️ Greeting audio not available for {language}")
                return False
            
            logger.info(f"[DTMF-Handler] 🎙️ Greeting audio ready: {len(greeting_audio)} bytes")
            
            # Send audio via media service
            from ..services.media_service import get_media_service
            media_service = get_media_service()
            if media_service:
                media_session = await media_service.get_session(self.call_id)
                if media_session:
                    logger.info(f"[DTMF-Handler] 📡 Streaming greeting to caller ({language})...")
                    await media_session.send_audio_response(greeting_audio)
                    logger.info(f"[DTMF-Handler] ✅ Greeting sent successfully")
                    return True
                else:
                    logger.warning(f"[DTMF-Handler] ⚠️ Media session not found")
                    return False
            else:
                logger.warning(f"[DTMF-Handler] ⚠️ Media service not available")
                return False
                
        except Exception as e:
            logger.error(f"[DTMF-Handler] Error playing greeting: {e}")
            return False
    
    async def apply_language_to_session(self, language: str) -> bool:
        """
        Apply selected language to session
        
        Args:
            language: Language code (en, hi, bn)
        
        Returns:
            True if applied successfully
        """
        try:
            lang_code = LanguageCode(language) if isinstance(language, str) else language
            self.selected_language = lang_code
            
            if self.session_manager:
                await self._store_language_in_session(lang_code)
            
            logger.info(f"[DTMF-Handler] ✅ Language applied to session: {language}")
            return True
        except Exception as e:
            logger.error(f"[DTMF-Handler] Error applying language: {e}")
            return False
    
    async def transition_to_listening(self) -> bool:
        """
        Transition audio session from DTMF_SELECTION to LISTENING state
        
        Returns:
            True if transition successful
        """
        try:
            logger.info(f"[DTMF-Handler] 🎤 Transitioning to LISTENING state")
            # TODO: Integrate with AudioSession to set state
            return True
        except Exception as e:
            logger.error(f"[DTMF-Handler] Error transitioning to listening: {e}")
            return False
    
    async def handle_complete_flow(self, digit: str) -> bool:
        """
        Handle complete DTMF flow when digit is received
        
        Args:
            digit: DTMF digit pressed (1, 2, or 3)
        
        Returns:
            True if flow completed successfully
        """
        try:
            logger.info(f"[DTMF-Handler] 🔢 Processing DTMF digit: {digit}")
            
            # Validate and process digit
            result = await self.validate_and_process_dtmf(digit)
            
            if result.success and result.language:
                self.language_selected = True
                self.digit_pressed = digit
                self.selected_language = result.language
                
                # Apply language to session
                await self.apply_language_to_session(result.language.value)
                
                # Play greeting
                await self.play_greeting(result.language.value)
                
                logger.info(f"[DTMF-Handler] ✅ DTMF flow complete: {result.language.value}")
                return True
            else:
                logger.warning(f"[DTMF-Handler] ❌ Invalid DTMF digit: {digit}")
                return False
        
        except Exception as e:
            logger.error(f"[DTMF-Handler] Error in complete flow: {e}")
            return False
    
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


async def get_or_create_dtmf_handler(call_id: str, session_manager=None) -> DTMFLanguageHandler:
    """Factory function to get or create DTMF handler for a call"""
    if not hasattr(get_or_create_dtmf_handler, '_handlers'):
        get_or_create_dtmf_handler._handlers = {}
    
    if call_id not in get_or_create_dtmf_handler._handlers:
        get_or_create_dtmf_handler._handlers[call_id] = DTMFLanguageHandler(call_id, session_manager)
    
    return get_or_create_dtmf_handler._handlers[call_id]


# Aliases for dtmf_selection_flow compatibility
async def create_dtmf_handler(call_id: str, session_manager=None) -> DTMFLanguageHandler:
    """Create new DTMF handler for a call"""
    return DTMFLanguageHandler(call_id, session_manager)


async def get_dtmf_handler(call_id: str) -> Optional[DTMFLanguageHandler]:
    """Get existing DTMF handler for a call"""
    if hasattr(get_or_create_dtmf_handler, '_handlers'):
        return get_or_create_dtmf_handler._handlers.get(call_id)
    return None


async def delete_dtmf_handler(call_id: str) -> bool:
    """Delete DTMF handler for a call"""
    if hasattr(get_or_create_dtmf_handler, '_handlers'):
        if call_id in get_or_create_dtmf_handler._handlers:
            del get_or_create_dtmf_handler._handlers[call_id]
            logger.info(f"[DTMF-Handler] ✅ Handler deleted: {call_id}")
            return True
    return False
