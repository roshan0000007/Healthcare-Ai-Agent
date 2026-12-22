"""
TTS Service
Provides high-level TTS functionality for call handlers and other services
"""

import asyncio
import logging
from typing import Optional, List
from .tts_manager import TTSManager, get_tts_manager, init_tts_manager
from .tts_config import TTSConfig, get_default_tts_config

logger = logging.getLogger(__name__)


class TTSService:
    """Service layer for TTS operations"""
    
    def __init__(self, manager: Optional[TTSManager] = None):
        """Initialize TTS service
        
        Args:
            manager: Optional TTSManager instance
        """
        self.manager = manager or get_tts_manager()
        logger.info("[TTSService] Initialized")
    
    async def initialize(self):
        """Initialize async resources"""
        await self.manager.initialize()
        logger.info("[TTSService] Async resources initialized")
    
    async def close(self):
        """Close async resources"""
        await self.manager.close()
        logger.info("[TTSService] Async resources closed")
    
    def start_call_response(self, call_id: str, language: str = None, voice: str = None) -> dict:
        """Start TTS response session for call
        
        Args:
            call_id: Unique call identifier
            language: Optional language code
            voice: Optional voice name
        
        Returns:
            Session information dictionary
        """
        try:
            session = self.manager.create_session(call_id, language, voice)
            
            return {
                'success': True,
                'call_id': call_id,
                'language': session.language,
                'voice': session.voice,
                'message': f'✅ TTS session started for {call_id}'
            }
        
        except Exception as e:
            logger.error(f"[TTSService] Error starting response for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def convert_response_to_speech(self, call_id: str, text: str, language: str = None, voice: str = None, timeout_seconds: int = 30, skip_aggressive_processing: bool = False, preprocessed: bool = False) -> dict:
        """Convert LLM response to speech with timeout and connection pooling
        
        🔥 PHASE 5 FIX: Apply aggressive response processing for natural speech
        - Removes filler words (make response punchier)
        - Compresses redundancy (shorten pauses)
        - Adds confidence tone (agent sounds confident)
        - Creates SSML markup (faster speech, natural emphasis)
        
        Args:
            call_id: Unique call identifier
            text: LLM response text
            language: Optional language code
            voice: Optional voice name
            timeout_seconds: Max wait time for synthesis (default: 30s)
            skip_aggressive_processing: Skip aggressive response processing for greetings (default: False)
        
        Returns:
            Status dictionary with audio
        """
        try:
            if preprocessed:
                # Text already went through prepare_tts_text() (chunked playback path)
                processed_text, tts_params = text, {'speaking_rate': 1.0}
            else:
                processed_text, tts_params = self.prepare_tts_text(
                    text, language, skip_aggressive_processing=skip_aggressive_processing)
            
            # 🔥 ADD TIMEOUT: Prevent hanging on Sarvam API calls
            result = await asyncio.wait_for(
                self.manager.synthesize_response(call_id, processed_text, language, voice),
                timeout=timeout_seconds
            )
            
            if result:
                return {
                    'success': True,
                    'call_id': call_id,
                    'original_text': text,
                    'processed_text': processed_text,
                    'text': result.text,
                    'audio_data': result.audio_data,
                    'audio_size_bytes': len(result.audio_data),
                    'duration_ms': result.duration_ms,
                    'processing_time_ms': result.processing_time_ms,
                    'language': result.language,
                    'voice': result.voice,
                    'speaking_rate': tts_params.get('speaking_rate', 1.0),
                    'compression_applied': not preprocessed,
                }
            return {'success': False, 'error': 'Failed to synthesize speech'}
        
        except asyncio.TimeoutError:
            logger.error(f"[TTSService] ⏱️ Synthesis timeout after {timeout_seconds}s for {call_id}")
            return {
                'success': False,
                'error': f'Synthesis timeout after {timeout_seconds}s',
                'timed_out': True,
                'fallback': True  # Use fallback handling in call handler
            }
        except Exception as e:
            logger.error(f"[TTSService] Error converting response for {call_id}: {e}")
            return {'success': False, 'error': str(e)}
    
    @staticmethod
    def _trim_to_sentences(text: str, max_chars: int = 260) -> str:
        """Keep whole sentences up to max_chars (never cut mid-word/mid-sentence)."""
        import re
        if len(text) <= max_chars:
            return text
        sentences = re.split(r'(?<=[.!?।])\s+', text.strip())
        out = ''
        for s in sentences:
            if out and len(out) + 1 + len(s) > max_chars:
                break
            out = f"{out} {s}".strip()
        if not out:  # single very long sentence → cut at a word boundary
            out = text[:max_chars].rsplit(' ', 1)[0]
        return out
    
    def prepare_tts_text(self, text: str, language: str = None,
                         skip_aggressive_processing: bool = False,
                         max_chars: Optional[int] = 260):
        """
        Language check + response cleanup, done ONCE per reply (before sentence chunking).
        Returns (processed_text, tts_params).
        """
        if True:  # (keeps original block indentation)
            # 🔥 PHASE 15 FIX: Language violation recovery with automatic translation
            logger.info(f"[TTSService] 🌍 LANGUAGE RESTRICTION CHECK")
            logger.info(f"[TTSService]    ├─ Target language: {language}")
            logger.info(f"[TTSService]    ├─ Text: '{text[:80]}...'")
            
            if language == "hi":
                # For Hindi, detect English characters
                english_chars = sum(1 for c in text if ord(c) < 256 and c.isalpha())
                total_chars = len(text)
                english_ratio = english_chars / max(total_chars, 1)
                
                logger.info(f"[TTSService]    ├─ English character ratio: {english_ratio:.1%}")
                
                if english_ratio > 0.1:  # More than 10% English (lowered from 20%)
                    logger.warning(f"[TTSService] ❌ LANGUAGE VIOLATION: Detected {english_ratio:.1%} English text in Hindi mode")
                    logger.warning(f"[TTSService]    Original text: '{text[:100]}...'")
                    
                    # 🔥 FALLBACK: Translate common English phrases to Hindi
                    fallback_text = _translate_to_language(text, "hi")
                    logger.info(f"[TTSService]    ✅ Translated to Hindi: '{fallback_text[:80]}...'")
                    
                    # Use translated text instead
                    text = fallback_text
                else:
                    logger.info(f"[TTSService]    └─ ✅ Language check passed (Hindi only)")
            
            elif language == "bn":
                # For Bengali, detect English characters
                english_chars = sum(1 for c in text if ord(c) < 256 and c.isalpha())
                total_chars = len(text)
                english_ratio = english_chars / max(total_chars, 1)
                
                logger.info(f"[TTSService]    ├─ English character ratio: {english_ratio:.1%}")
                
                if english_ratio > 0.1:  # More than 10% English (lowered from 20%)
                    logger.warning(f"[TTSService] ❌ LANGUAGE VIOLATION: Detected {english_ratio:.1%} English text in Bengali mode")
                    logger.warning(f"[TTSService]    Original text: '{text[:100]}...'")
                    
                    # 🔥 FALLBACK: Translate common English phrases to Bengali
                    fallback_text = _translate_to_language(text, "bn")
                    logger.info(f"[TTSService]    ✅ Translated to Bengali: '{fallback_text[:80]}...'")
                    
                    # Use translated text instead
                    text = fallback_text
                else:
                    logger.info(f"[TTSService]    └─ ✅ Language check passed (Bengali only)")
            
            else:
                logger.info(f"[TTSService]    └─ ✅ Language: English (no restriction)")
            
            # 🔥 PHASE 5: APPLY AGGRESSIVE RESPONSE PROCESSING (SINGLE POINT)
            # This makes responses sound faster, more natural, and confident
            # 🔥 FIX #3: This is now the ONLY place aggressive processing happens
            # (removed duplicate from orchestrator.py to save ~500ms latency)
            from .aggressive_response_processor import AggressiveResponseProcessor
            
            logger.info(f"[TTSService] 🔥 PHASE 5: Processing response for natural delivery (single-pass)...")
            
            # Determine response type based on content
            response_type = "general"
            if "book" in text.lower() or "appointment" in text.lower():
                response_type = "booking_response"
            elif "cost" in text.lower() or "price" in text.lower():
                response_type = "pricing_response"
            elif "fast" in text.lower() or "preparation" in text.lower():
                response_type = "prep_info"
            elif "test" in text.lower() or "blood" in text.lower():
                response_type = "test_info"
            
            # Apply aggressive processing for faster, natural speech
            # Keep voice responses concise (120-160 chars) for optimal TTS timing
            processed_text, tts_params = AggressiveResponseProcessor.make_response_aggressive(
                response=text,
                language=language or "en",
                response_type=response_type,
                enable_ssml=True,  # Use SSML for TTS optimization
                speaking_rate=1.4,  # 40% faster than normal (more energetic)
                skip_aggressive_processing=skip_aggressive_processing  # Skip for DTMF greetings
            )
            
            # 🔥 FIX: old code cut at 157 chars + "..." (mid-sentence, Sarvam read "dot dot dot").
            # Keep whole sentences instead; the LLM prompt already limits length.
            trimmed = self._trim_to_sentences(processed_text, max_chars=max_chars) if max_chars else processed_text
            if trimmed != processed_text:
                logger.info(f"[TTSService]    ├─ ✂️ Trimmed to {len(trimmed)} chars at sentence boundary")
                processed_text = trimmed
            
            logger.info(f"[TTSService]    └─ Reduction: {100 * (len(text) - len(processed_text)) / max(1, len(text)):.0f}%")
            return processed_text, tts_params
    
    async def convert_responses_batch(self, call_id: str, texts: List[str], language: str = None, voice: str = None) -> dict:
        """Convert multiple responses to speech (batch)
        
        Args:
            call_id: Unique call identifier
            texts: List of response texts
            language: Optional language code
            voice: Optional voice name
        
        Returns:
            Status dictionary
        """
        try:
            results = await self.manager.synthesize_batch(call_id, texts, language, voice)
            
            successful = [r for r in results if r is not None]
            
            return {
                'success': len(successful) > 0,
                'call_id': call_id,
                'total_texts': len(texts),
                'successful': len(successful),
                'failed': len(texts) - len(successful),
                'total_audio_bytes': sum(len(r.audio_data) for r in successful),
                'total_duration_ms': sum(r.duration_ms for r in successful),
            }
        
        except Exception as e:
            logger.error(f"[TTSService] Error batch converting for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_response_audio(self, call_id: str) -> dict:
        """Get complete audio response for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Audio dictionary
        """
        try:
            audio_data = self.manager.get_output_audio(call_id)
            
            if audio_data:
                return {
                    'success': True,
                    'call_id': call_id,
                    'audio_data': audio_data,
                    'audio_size_bytes': len(audio_data),
                    'message': f'✅ Audio ready for {call_id}'
                }
            else:
                return {
                    'success': False,
                    'error': 'No audio available'
                }
        
        except Exception as e:
            logger.error(f"[TTSService] Error getting audio for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def end_call_response(self, call_id: str) -> dict:
        """End TTS response session for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Status and statistics dictionary
        """
        try:
            # Get final stats
            stats = self.manager.get_session_stats(call_id)
            
            # Close session
            self.manager.close_session(call_id)
            
            # Clean up
            self.manager.cleanup_session(call_id)
            
            return {
                'success': True,
                'call_id': call_id,
                'stats': stats,
                'message': f'✅ TTS session ended for {call_id}'
            }
        
        except Exception as e:
            logger.error(f"[TTSService] Error ending response for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_call_stats(self, call_id: str) -> dict:
        """Get statistics for a call session
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Statistics dictionary
        """
        try:
            stats = self.manager.get_session_stats(call_id)
            return {
                'success': True,
                'call_id': call_id,
                'stats': stats
            }
        
        except Exception as e:
            logger.error(f"[TTSService] Error getting stats for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_system_stats(self) -> dict:
        """Get system-wide TTS statistics
        
        Returns:
            System statistics dictionary
        """
        try:
            all_stats = self.manager.get_all_sessions_stats()
            return {
                'success': True,
                'stats': all_stats,
                'active_calls': self.manager.get_active_session_count()
            }
        
        except Exception as e:
            logger.error(f"[TTSService] Error getting system stats: {e}")
            return {
                'success': False,
                'error': str(e)
            }


# 🔥 PHASE 15: Translation helper for language mismatch fallback
def _translate_to_language(text: str, target_language: str) -> str:
    """
    Translate common English phrases to target language
    Uses predefined mappings for quick translation without external API
    """
    
    # Hindi translation mappings
    HINDI_TRANSLATIONS = {
        "I didn't catch that": "मुझे समझ नहीं आया",
        "Could you please": "कृपया क्या आप",
        "speak a bit louder": "थोड़ा जोर से बोलें",
        "or repeat": "या दोहराएं",
        "Could you repeat": "क्या आप दोहरा सकते हैं",
        "repeat": "दोहराएं",
        "Thank you": "धन्यवाद",
        "Yes": "हाँ",
        "No": "नहीं",
        "okay": "ठीक है",
        "I want to": "मैं चाहता हूँ",
        "book an appointment": "अपॉइंटमेंट बुक करना",
        "book a test": "टेस्ट बुक करना",
        "blood test": "रक्त परीक्षण",
        "what is": "क्या है",
        "how much": "कितना",
        "when": "कब",
        "where": "कहाँ",
        "help": "मदद",
        "I can help": "मैं मदद कर सकता हूँ",
        "Let me": "मुझे",
        "search": "खोज",
        "looking for": "खोज रहे हैं",
    }
    
    # Bengali translation mappings
    BENGALI_TRANSLATIONS = {
        "I didn't catch that": "আমি বুঝতে পারিনি",
        "Could you please": "দয়া করে",
        "speak a bit louder": "একটু জোরে কথা বলুন",
        "or repeat": "অথবা পুনরাবৃত্তি করুন",
        "Could you repeat": "আপনি পুনরাবৃত্তি করতে পারেন",
        "repeat": "পুনরাবৃত্তি করুন",
        "Thank you": "ধন্যবাদ",
        "Yes": "হ্যাঁ",
        "No": "না",
        "okay": "ঠিক আছে",
        "I want to": "আমি চাই",
        "book an appointment": "নিয়োগ বুক করতে",
        "blood test": "রক্ত পরীক্ষা",
    }
    
    translations = HINDI_TRANSLATIONS if target_language == "hi" else BENGALI_TRANSLATIONS
    
    result = text
    for english_phrase, translated_phrase in translations.items():
        # Case-insensitive replacement
        import re
        pattern = re.compile(re.escape(english_phrase), re.IGNORECASE)
        result = pattern.sub(translated_phrase, result)
    
    return result


# Global instance
_tts_service: Optional[TTSService] = None


def get_tts_service(config: Optional[TTSConfig] = None) -> TTSService:
    """Get global TTS service instance
    
    Args:
        config: Optional TTS configuration
    
    Returns:
        TTSService instance
    """
    global _tts_service
    
    if _tts_service is None:
        manager = get_tts_manager(config)
        _tts_service = TTSService(manager)
    
    return _tts_service


def init_tts_service(config: Optional[TTSConfig] = None) -> TTSService:
    """Initialize global TTS service
    
    Args:
        config: Optional TTS configuration
    
    Returns:
        TTSService instance
    """
    global _tts_service
    
    if config is None:
        config = get_default_tts_config()
    
    manager = init_tts_manager(config)
    _tts_service = TTSService(manager)
    
    return _tts_service
