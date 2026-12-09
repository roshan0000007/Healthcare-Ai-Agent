"""
DTMF Prompts & Voice Messages
Generates pre-recorded audio prompts for DTMF menu and language-specific greetings
"""

import logging
from typing import Optional
from io import BytesIO
from src.tts import get_tts_service
from src.config import SARVAM_DEFAULT_VOICE

logger = logging.getLogger(__name__)

# Global cache for generated audio prompts
_dtmf_prompts_cache = {
    'language_selection': None,
    'greeting_en': None,
    'greeting_hi': None,
    'greeting_bn': None,
}


async def init_dtmf_prompts():
    """
    Initialize and generate all DTMF prompts on startup
    Caches audio for fast playback during calls
    
    Returns:
        True if initialization successful
    """
    global _dtmf_prompts_cache
    
    try:
        logger.info("[DTMFPrompts] Initializing DTMF prompts...")
        
        tts_service = get_tts_service()
        if not tts_service:
            logger.warning("[DTMFPrompts] ⚠️ TTS service not available, using fallback")
            return False
        
        # Create a temporary session for DTMF prompt generation
        tts_manager = tts_service.manager
        session = tts_manager.create_session("dtmf_init", language="en", voice="priya")
        
        try:
            # 1. Generate language selection prompt (English)
            logger.info("[DTMFPrompts] 🎙️ Generating language selection prompt...")
            lang_selection_text = "Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali."
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=lang_selection_text,
                    language="en",
                    voice="priya",
                    timeout_seconds=20
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['language_selection'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Language selection prompt generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate language selection prompt")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating language selection: {e}")
            
            # 2. Generate English greeting
            logger.info("[DTMFPrompts] 🎙️ Generating English greeting...")
            greeting_en_text = "Hello! Welcome to Apollo Healthcare. I'm here to help you understand our health packages and book your wellness checkup. How can I assist you today?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_en_text,
                    language="en",
                    voice="priya",
                    timeout_seconds=20
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['greeting_en'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ English greeting generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate English greeting")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating English greeting: {e}")
            
            # 3. Generate Hindi greeting
            logger.info("[DTMFPrompts] 🎙️ Generating Hindi greeting...")
            greeting_hi_text = "नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है। मैं आपको हमारे स्वास्थ्य पैकेजों को समझने और आपकी वेलनेस चेकअप बुक करने में मदद करने के लिए यहां हूं। मैं आपकी कैसे मदद कर सकता हूं?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_hi_text,
                    language="hi",
                    voice="priya",
                    timeout_seconds=20
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['greeting_hi'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Hindi greeting generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate Hindi greeting")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating Hindi greeting: {e}")
            
            # 4. Generate Bengali greeting
            logger.info("[DTMFPrompts] 🎙️ Generating Bengali greeting...")
            greeting_bn_text = "আপনাকে স্বাগতম অ্যাপোলো হেলথকেয়ারে। আমি আপনাকে আমাদের স্বাস্থ্য প্যাকেজগুলি বুঝতে এবং আপনার সুস্থতা পরীক্ষা বুক করতে সাহায্য করতে এখানে আছি। আমি আপনাকে কীভাবে সাহায্য করতে পারি?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_bn_text,
                    language="bn",
                    voice="priya",
                    timeout_seconds=20
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['greeting_bn'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Bengali greeting generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate Bengali greeting")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating Bengali greeting: {e}")
            
            logger.info("[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete")
            return True
        
        finally:
            # Clean up the temporary session
            tts_manager.close_session("dtmf_init")
            tts_manager.cleanup_session("dtmf_init")
        
    except Exception as e:
        logger.error(f"[DTMFPrompts] ❌ Error initializing DTMF prompts: {e}", exc_info=True)
        return False


def get_language_selection_audio() -> Optional[bytes]:
    """
    Get pre-generated language selection prompt audio
    
    Prompt: "Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali."
    
    Returns:
        Audio bytes or None if not available
    """
    global _dtmf_prompts_cache
    
    audio_data = _dtmf_prompts_cache.get('language_selection')
    
    if audio_data:
        logger.debug(f"[DTMFPrompts] 📢 Returning cached language selection prompt ({len(audio_data)} bytes)")
        return audio_data
    
    logger.warning("[DTMFPrompts] ⚠️ Language selection prompt not cached")
    return None


def get_greeting_audio(language: str = 'en') -> Optional[bytes]:
    """
    Get pre-generated language-specific greeting audio
    
    Args:
        language: Language code ('en', 'hi', 'bn')
    
    Returns:
        Audio bytes or None if not available
    """
    global _dtmf_prompts_cache
    
    # Map language to greeting key
    greeting_key_map = {
        'en': 'greeting_en',
        'hi': 'greeting_hi',
        'bn': 'greeting_bn',
    }
    
    greeting_key = greeting_key_map.get(language.lower())
    if not greeting_key:
        logger.warning(f"[DTMFPrompts] ⚠️ Unknown language: {language}")
        return None
    
    audio_data = _dtmf_prompts_cache.get(greeting_key)
    
    if audio_data:
        logger.debug(f"[DTMFPrompts] 🎙️ Returning cached {language.upper()} greeting ({len(audio_data)} bytes)")
        return audio_data
    
    logger.warning(f"[DTMFPrompts] ⚠️ {language.upper()} greeting not cached")
    return None


def clear_dtmf_prompts_cache():
    """
    Clear cached DTMF prompts (for memory management or reinitialization)
    """
    global _dtmf_prompts_cache
    
    _dtmf_prompts_cache = {
        'language_selection': None,
        'greeting_en': None,
        'greeting_hi': None,
        'greeting_bn': None,
    }
    
    logger.info("[DTMFPrompts] 🧹 DTMF prompts cache cleared")


def get_cache_stats() -> dict:
    """
    Get statistics about cached DTMF prompts
    
    Returns:
        Dictionary with cache stats
    """
    global _dtmf_prompts_cache
    
    total_size = sum(len(data) for data in _dtmf_prompts_cache.values() if data)
    
    return {
        'language_selection_cached': _dtmf_prompts_cache['language_selection'] is not None,
        'greeting_en_cached': _dtmf_prompts_cache['greeting_en'] is not None,
        'greeting_hi_cached': _dtmf_prompts_cache['greeting_hi'] is not None,
        'greeting_bn_cached': _dtmf_prompts_cache['greeting_bn'] is not None,
        'total_cache_size_bytes': total_size,
        'total_cache_size_mb': round(total_size / (1024 * 1024), 2)
    }
