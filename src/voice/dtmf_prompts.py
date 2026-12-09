"""
DTMF Prompts & Voice Messages
Generates pre-recorded audio prompts for DTMF menu and language-specific greetings

🔔 FALLBACK FEATURE:
- Tries to use Sarvam TTS API first (if available and authenticated)
- Falls back to simple tone-based prompts if Sarvam fails or is unavailable
- Ensures audio ALWAYS plays, even if Sarvam API is down or misconfigured
- Tone-based prompts are 3 beeps (350Hz), confirming system is working
"""

import logging
import math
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
    
    FALLBACK: If TTS service fails, generates tone-based prompts
    
    Returns:
        True if initialization successful (always returns True with fallbacks)
    """
    global _dtmf_prompts_cache
    
    try:
        logger.info("[DTMFPrompts] Initializing DTMF prompts...")
        
        tts_service = get_tts_service()
        if not tts_service:
            logger.warning("[DTMFPrompts] ⚠️ TTS service not available")
            # Try fallback generation
            await _generate_fallback_prompts()
            return True
        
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
                    timeout_seconds=30
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['language_selection'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Language selection prompt generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate language selection prompt - using fallback")
                    _dtmf_prompts_cache['language_selection'] = await _generate_tone_prompt("lang_select")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating language selection: {e} - using fallback")
                _dtmf_prompts_cache['language_selection'] = await _generate_tone_prompt("lang_select")
            
            # 2. Generate English greeting
            logger.info("[DTMFPrompts] 🎙️ Generating English greeting...")
            greeting_en_text = "Hello! Welcome to Apollo Healthcare. I'm here to help you understand our health packages and book your wellness checkup. How can I assist you today?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_en_text,
                    language="en",
                    voice="priya",
                    timeout_seconds=30
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['greeting_en'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ English greeting generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate English greeting - using fallback")
                    _dtmf_prompts_cache['greeting_en'] = await _generate_tone_prompt("greeting_en")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating English greeting: {e} - using fallback")
                _dtmf_prompts_cache['greeting_en'] = await _generate_tone_prompt("greeting_en")
            
            # 3. Generate Hindi greeting
            logger.info("[DTMFPrompts] 🎙️ Generating Hindi greeting...")
            greeting_hi_text = "नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है। मैं आपको हमारे स्वास्थ्य पैकेजों को समझने और आपकी वेलनेस चेकअप बुक करने में मदद करने के लिए यहां हूं। मैं आपकी कैसे मदद कर सकता हूं?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_hi_text,
                    language="hi",
                    voice="priya",
                    timeout_seconds=30
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['greeting_hi'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Hindi greeting generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate Hindi greeting - using fallback")
                    _dtmf_prompts_cache['greeting_hi'] = await _generate_tone_prompt("greeting_hi")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating Hindi greeting: {e} - using fallback")
                _dtmf_prompts_cache['greeting_hi'] = await _generate_tone_prompt("greeting_hi")
            
            # 4. Generate Bengali greeting
            logger.info("[DTMFPrompts] 🎙️ Generating Bengali greeting...")
            greeting_bn_text = "আপনাকে স্বাগতম অ্যাপোলো হেলথকেয়ারে। আমি আপনাকে আমাদের স্বাস্থ্য প্যাকেজগুলি বুঝতে এবং আপনার সুস্থতা পরীক্ষা বুক করতে সাহায্য করতে এখানে আছি। আমি আপনাকে কীভাবে সাহায্য করতে পারি?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_bn_text,
                    language="bn",
                    voice="priya",
                    timeout_seconds=30
                )
                
                if result.get('success') and result.get('audio_data'):
                    _dtmf_prompts_cache['greeting_bn'] = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Bengali greeting generated: {len(result['audio_data'])} bytes")
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate Bengali greeting - using fallback")
                    _dtmf_prompts_cache['greeting_bn'] = await _generate_tone_prompt("greeting_bn")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating Bengali greeting: {e} - using fallback")
                _dtmf_prompts_cache['greeting_bn'] = await _generate_tone_prompt("greeting_bn")
            
            logger.info("[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete")
            return True
        
        finally:
            # Clean up the temporary session
            tts_manager.close_session("dtmf_init")
            tts_manager.cleanup_session("dtmf_init")
        
    except Exception as e:
        logger.error(f"[DTMFPrompts] ❌ Error initializing DTMF prompts: {e}", exc_info=True)
        # Try fallback generation as last resort
        await _generate_fallback_prompts()
        return True  # Return True - we have SOME prompts now


async def _generate_fallback_prompts():
    """
    Generate fallback tone-based prompts when TTS service is unavailable
    This ensures audio always plays, even if Sarvam API fails
    """
    logger.warning("[DTMFPrompts] 🔔 Generating fallback tone-based prompts (Sarvam API failed or unavailable)")
    
    if not _dtmf_prompts_cache['language_selection']:
        _dtmf_prompts_cache['language_selection'] = await _generate_tone_prompt("lang_select")
    
    if not _dtmf_prompts_cache['greeting_en']:
        _dtmf_prompts_cache['greeting_en'] = await _generate_tone_prompt("greeting_en")
    
    if not _dtmf_prompts_cache['greeting_hi']:
        _dtmf_prompts_cache['greeting_hi'] = await _generate_tone_prompt("greeting_hi")
    
    if not _dtmf_prompts_cache['greeting_bn']:
        _dtmf_prompts_cache['greeting_bn'] = await _generate_tone_prompt("greeting_bn")
    
    logger.warning("[DTMFPrompts] ✅ Fallback prompts generated - audio will play!")


async def _generate_tone_prompt(prompt_type: str) -> bytes:
    """
    Generate a simple tone-based prompt to indicate system is working
    
    This is µ-law encoded audio @ 8kHz (Asterisk RTP standard)
    - Uses a simple pattern of tones to indicate the system is active
    - Caller hears a series of beeps, confirming the system is ready
    
    Args:
        prompt_type: Type of prompt to generate
        
    Returns:
        Audio bytes (µ-law encoded @ 8kHz)
    """
    
    # Generate 2 seconds of audio @ 8kHz
    sample_rate = 8000
    duration = 2.0  # 2 seconds
    total_samples = int(sample_rate * duration)
    
    # Pattern: 3 beeps (350Hz) separated by silence
    # Each beep: 200ms on, 300ms off
    beep_freq = 350  # Hz
    beep_duration = 0.2  # 200ms
    silent_duration = 0.3  # 300ms
    
    samples = bytearray()
    
    for _ in range(3):  # 3 beeps
        # Beep (sine wave at 350Hz)
        for i in range(int(sample_rate * beep_duration)):
            t = i / sample_rate
            # Sine wave
            value = int(32767 * 0.5 * math.sin(2 * math.pi * beep_freq * t))
            # Encode as µ-law
            ulaw = _pcm16_to_ulaw(value)
            samples.append(ulaw)
        
        # Silence
        for _ in range(int(sample_rate * silent_duration)):
            samples.append(0x7F)  # µ-law silence
    
    # Pad to exactly 2 seconds
    while len(samples) < total_samples:
        samples.append(0x7F)  # µ-law silence
    
    logger.warning(f"[DTMFPrompts] 🔔 Generated fallback {prompt_type}: {len(samples)} bytes (3 beeps @ 350Hz)")
    
    return bytes(samples)


def _pcm16_to_ulaw(value: int) -> int:
    """
    Convert 16-bit PCM sample to µ-law (8-bit) format
    Used for Asterisk RTP audio
    
    µ-law is a logarithmic compression codec used in telephony
    It compresses 16-bit audio to 8-bit with better low-level resolution
    """
    # Clamp value to 16-bit range
    value = max(-32768, min(32767, value))
    
    # Convert to µ-law
    # This is a simplified µ-law encoding
    if value < 0:
        value = -value
    
    exponent = 0
    mantissa = value
    
    for _ in range(8):
        if mantissa >= 256:
            exponent += 1
            mantissa >>= 1
        else:
            break
    
    mantissa = (mantissa >> (1 + exponent)) & 0x0F
    return (exponent << 4) | mantissa


def get_language_selection_audio() -> Optional[bytes]:
    """
    Get pre-generated language selection prompt audio
    
    Prompt: "Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali."
    Falls back to beep-based prompt if TTS unavailable
    
    Returns:
        Audio bytes or None if not available
    """
    global _dtmf_prompts_cache
    
    audio_data = _dtmf_prompts_cache.get('language_selection')
    
    if audio_data:
        logger.debug(f"[DTMFPrompts] 📢 Returning cached language selection prompt ({len(audio_data)} bytes)")
        return audio_data
    
    logger.warning("[DTMFPrompts] ⚠️ Language selection prompt not cached - THIS SHOULD NOT HAPPEN")
    return None


def get_greeting_audio(language: str = 'en') -> Optional[bytes]:
    """
    Get pre-generated language-specific greeting audio
    Falls back to beep-based prompt if TTS unavailable
    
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
    
    logger.warning(f"[DTMFPrompts] ⚠️ {language.upper()} greeting not cached - THIS SHOULD NOT HAPPEN")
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
