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
import os
from typing import Optional
from io import BytesIO
from src.tts import get_tts_service
from src.config import SARVAM_DEFAULT_VOICE, CLIENT_GREETING

logger = logging.getLogger(__name__)

# Global cache for generated audio prompts
_dtmf_prompts_cache = {
    'welcome': None,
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
        session = tts_manager.create_session("dtmf_init", language="en", voice="shubh")
        
        try:
            # 🔥 PHASE 1: Generate welcome message ONLY (separate from DTMF menu)
            logger.info("[DTMFPrompts] 🎙️ Generating welcome message...")
            welcome_text = "Welcome to Apollo Clinic. Please select your language."
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=welcome_text,
                    language="en",
                    voice="shubh",
                    timeout_seconds=30
                )
                
                if result.get('success') and result.get('audio_data'):
                    audio_bytes = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Welcome message generated: {len(audio_bytes)} bytes")
                    
                    # 🔥 CRITICAL: Convert audio to µ-law 8kHz for RTP transmission
                    from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
                    
                    try:
                        # Try WAV format first
                        if audio_bytes.startswith(b'RIFF'):
                            logger.info(f"[DTMFPrompts]    Format: WAV, converting to µ-law @ 8kHz...")
                            ulaw_audio = wav_to_ulaw_8k(audio_bytes)
                        else:
                            # Assume raw PCM @ 16kHz
                            logger.info(f"[DTMFPrompts]    Format: Raw PCM @ 16kHz, converting to µ-law @ 8kHz...")
                            ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                        
                        # 🔥 CRITICAL: Pad to 160-byte alignment for RTP frames
                        remainder = len(ulaw_audio) % 160
                        if remainder != 0:
                            padding_needed = 160 - remainder
                            ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)
                            logger.info(f"[DTMFPrompts]    Padded: {len(ulaw_audio) - padding_needed} bytes → {len(ulaw_audio)} bytes (added {padding_needed} bytes)")
                        
                        logger.info(f"[DTMFPrompts] ✅ Converted to µ-law: {len(audio_bytes)} bytes → {len(ulaw_audio)} bytes @ 8kHz")
                        logger.info(f"[DTMFPrompts]    160-byte alignment: PASS (frames: {len(ulaw_audio)//160})")
                        
                        _dtmf_prompts_cache['welcome'] = ulaw_audio
                    except Exception as e:
                        logger.error(f"[DTMFPrompts] ❌ Failed to convert audio to µ-law: {e}")
                        logger.error(f"[DTMFPrompts]    Using original audio (may not be compatible with RTP)")
                        _dtmf_prompts_cache['welcome'] = audio_bytes
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate welcome message - using fallback")
                    logger.warning(f"[DTMFPrompts]    Result: {result}")
                    _dtmf_prompts_cache['welcome'] = await _generate_tone_prompt("welcome")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating welcome message: {e} - using fallback")
                _dtmf_prompts_cache['welcome'] = await _generate_tone_prompt("welcome")
            
            # 🔥 PHASE 2: Generate DTMF MENU INSTRUCTIONS ONLY (separate from welcome)
            logger.info("[DTMFPrompts] 🎙️ Generating DTMF menu instructions...")
            dtmf_menu_text = "Press 1 for English, Press 2 for Hindi, Press 3 for Bengali."
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=dtmf_menu_text,
                    language="en",
                    voice="shubh",
                    timeout_seconds=30
                )
                
                if result.get('success') and result.get('audio_data'):
                    audio_bytes = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ DTMF menu instructions generated: {len(audio_bytes)} bytes")
                    
                    # 🔥 CRITICAL: Convert audio to µ-law 8kHz for RTP transmission
                    from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
                    
                    try:
                        # Try WAV format first
                        if audio_bytes.startswith(b'RIFF'):
                            logger.info(f"[DTMFPrompts]    Format: WAV, converting to µ-law @ 8kHz...")
                            ulaw_audio = wav_to_ulaw_8k(audio_bytes)
                        else:
                            # Assume raw PCM @ 16kHz
                            logger.info(f"[DTMFPrompts]    Format: Raw PCM @ 16kHz, converting to µ-law @ 8kHz...")
                            ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                        
                        # 🔥 CRITICAL: Pad to 160-byte alignment for RTP frames
                        remainder = len(ulaw_audio) % 160
                        if remainder != 0:
                            padding_needed = 160 - remainder
                            ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)
                            logger.info(f"[DTMFPrompts]    Padded: {len(ulaw_audio) - padding_needed} bytes → {len(ulaw_audio)} bytes (added {padding_needed} bytes)")
                        
                        logger.info(f"[DTMFPrompts] ✅ Converted to µ-law: {len(audio_bytes)} bytes → {len(ulaw_audio)} bytes @ 8kHz")
                        logger.info(f"[DTMFPrompts]    160-byte alignment: PASS (frames: {len(ulaw_audio)//160})")
                        
                        _dtmf_prompts_cache['language_selection'] = ulaw_audio
                    except Exception as e:
                        logger.error(f"[DTMFPrompts] ❌ Failed to convert audio to µ-law: {e}")
                        logger.error(f"[DTMFPrompts]    Using original audio (may not be compatible with RTP)")
                        _dtmf_prompts_cache['language_selection'] = audio_bytes
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate DTMF menu - using fallback")
                    logger.warning(f"[DTMFPrompts]    Result: {result}")
                    _dtmf_prompts_cache['language_selection'] = await _generate_tone_prompt("lang_select")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating DTMF menu: {e} - using fallback")
                _dtmf_prompts_cache['language_selection'] = await _generate_tone_prompt("lang_select")
            
            # 2. Generate greetings (using CLIENT_GREETING from .env)
            logger.info("[DTMFPrompts] 🎙️ Generating English greeting...")
            greeting_en_text = CLIENT_GREETING
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_en_text,
                    language="en",
                    voice="shubh",
                    timeout_seconds=30,
                    skip_aggressive_processing=True  # 🔥 Skip aggressive processing for DTMF greetings
                )
                
                if result.get('success') and result.get('audio_data'):
                    audio_bytes = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ English greeting generated: {len(audio_bytes)} bytes")
                    
                    # 🔥 CRITICAL: Convert audio to µ-law 8kHz for RTP transmission
                    from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
                    
                    try:
                        # Try WAV format first
                        if audio_bytes.startswith(b'RIFF'):
                            logger.info(f"[DTMFPrompts]    Format: WAV, converting to µ-law @ 8kHz...")
                            ulaw_audio = wav_to_ulaw_8k(audio_bytes)
                        else:
                            # Assume raw PCM @ 16kHz
                            logger.info(f"[DTMFPrompts]    Format: Raw PCM @ 16kHz, converting to µ-law @ 8kHz...")
                            ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                        
                        # 🔥 CRITICAL: Pad to 160-byte alignment for RTP frames
                        remainder = len(ulaw_audio) % 160
                        if remainder != 0:
                            padding_needed = 160 - remainder
                            ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)
                            logger.info(f"[DTMFPrompts]    Padded: {len(ulaw_audio) - padding_needed} bytes → {len(ulaw_audio)} bytes (added {padding_needed} bytes)")
                        
                        logger.info(f"[DTMFPrompts] ✅ Converted to µ-law: {len(audio_bytes)} bytes → {len(ulaw_audio)} bytes @ 8kHz")
                        logger.info(f"[DTMFPrompts]    160-byte alignment: PASS (frames: {len(ulaw_audio)//160})")
                        
                        _dtmf_prompts_cache['greeting_en'] = ulaw_audio
                    except Exception as e:
                        logger.error(f"[DTMFPrompts] ❌ Failed to convert audio to µ-law: {e}")
                        logger.error(f"[DTMFPrompts]    Using original audio (may not be compatible with RTP)")
                        _dtmf_prompts_cache['greeting_en'] = audio_bytes
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate English greeting - using fallback")
                    _dtmf_prompts_cache['greeting_en'] = await _generate_tone_prompt("greeting_en")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating English greeting: {e} - using fallback")
                _dtmf_prompts_cache['greeting_en'] = await _generate_tone_prompt("greeting_en")
            
            # 3. Generate Hindi greeting
            logger.info("[DTMFPrompts] 🎙️ Generating Hindi greeting...")
            greeting_hi_text = "अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_hi_text,
                    language="hi",
                    voice="shubh",
                    timeout_seconds=30,
                    skip_aggressive_processing=True  # 🔥 Skip aggressive processing for DTMF greetings
                )
                
                if result.get('success') and result.get('audio_data'):
                    audio_bytes = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Hindi greeting generated: {len(audio_bytes)} bytes")
                    
                    # 🔥 CRITICAL: Convert audio to µ-law 8kHz for RTP transmission
                    from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
                    
                    try:
                        # Try WAV format first
                        if audio_bytes.startswith(b'RIFF'):
                            logger.info(f"[DTMFPrompts]    Format: WAV, converting to µ-law @ 8kHz...")
                            ulaw_audio = wav_to_ulaw_8k(audio_bytes)
                        else:
                            # Assume raw PCM @ 16kHz
                            logger.info(f"[DTMFPrompts]    Format: Raw PCM @ 16kHz, converting to µ-law @ 8kHz...")
                            ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                        
                        # 🔥 CRITICAL: Pad to 160-byte alignment for RTP frames
                        remainder = len(ulaw_audio) % 160
                        if remainder != 0:
                            padding_needed = 160 - remainder
                            ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)
                            logger.info(f"[DTMFPrompts]    Padded: {len(ulaw_audio) - padding_needed} bytes → {len(ulaw_audio)} bytes (added {padding_needed} bytes)")
                        
                        logger.info(f"[DTMFPrompts] ✅ Converted to µ-law: {len(audio_bytes)} bytes → {len(ulaw_audio)} bytes @ 8kHz")
                        logger.info(f"[DTMFPrompts]    160-byte alignment: PASS (frames: {len(ulaw_audio)//160})")
                        
                        _dtmf_prompts_cache['greeting_hi'] = ulaw_audio
                    except Exception as e:
                        logger.error(f"[DTMFPrompts] ❌ Failed to convert audio to µ-law: {e}")
                        logger.error(f"[DTMFPrompts]    Using original audio (may not be compatible with RTP)")
                        _dtmf_prompts_cache['greeting_hi'] = audio_bytes
                else:
                    logger.warning("[DTMFPrompts] ⚠️ Failed to generate Hindi greeting - using fallback")
                    _dtmf_prompts_cache['greeting_hi'] = await _generate_tone_prompt("greeting_hi")
                    
            except Exception as e:
                logger.warning(f"[DTMFPrompts] ⚠️ Error generating Hindi greeting: {e} - using fallback")
                _dtmf_prompts_cache['greeting_hi'] = await _generate_tone_prompt("greeting_hi")
            
            # 4. Generate Bengali greeting
            logger.info("[DTMFPrompts] 🎙️ Generating Bengali greeting...")
            greeting_bn_text = "নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?"
            
            try:
                result = await tts_service.convert_response_to_speech(
                    call_id="dtmf_init",
                    text=greeting_bn_text,
                    language="bn",
                    voice="shubh",
                    timeout_seconds=30,
                    skip_aggressive_processing=True  # 🔥 Skip aggressive processing for DTMF greetings
                )
                
                if result.get('success') and result.get('audio_data'):
                    audio_bytes = result['audio_data']
                    logger.info(f"[DTMFPrompts] ✅ Bengali greeting generated: {len(audio_bytes)} bytes")
                    
                    # 🔥 CRITICAL: Convert audio to µ-law 8kHz for RTP transmission
                    from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
                    
                    try:
                        # Try WAV format first
                        if audio_bytes.startswith(b'RIFF'):
                            logger.info(f"[DTMFPrompts]    Format: WAV, converting to µ-law @ 8kHz...")
                            ulaw_audio = wav_to_ulaw_8k(audio_bytes)
                        else:
                            # Assume raw PCM @ 16kHz
                            logger.info(f"[DTMFPrompts]    Format: Raw PCM @ 16kHz, converting to µ-law @ 8kHz...")
                            ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                        
                        # 🔥 CRITICAL: Pad to 160-byte alignment for RTP frames
                        remainder = len(ulaw_audio) % 160
                        if remainder != 0:
                            padding_needed = 160 - remainder
                            ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)
                            logger.info(f"[DTMFPrompts]    Padded: {len(ulaw_audio) - padding_needed} bytes → {len(ulaw_audio)} bytes (added {padding_needed} bytes)")
                        
                        logger.info(f"[DTMFPrompts] ✅ Converted to µ-law: {len(audio_bytes)} bytes → {len(ulaw_audio)} bytes @ 8kHz")
                        logger.info(f"[DTMFPrompts]    160-byte alignment: PASS (frames: {len(ulaw_audio)//160})")
                        
                        _dtmf_prompts_cache['greeting_bn'] = ulaw_audio
                    except Exception as e:
                        logger.error(f"[DTMFPrompts] ❌ Failed to convert audio to µ-law: {e}")
                        logger.error(f"[DTMFPrompts]    Using original audio (may not be compatible with RTP)")
                        _dtmf_prompts_cache['greeting_bn'] = audio_bytes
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
    
    if not _dtmf_prompts_cache['welcome']:
        _dtmf_prompts_cache['welcome'] = await _generate_tone_prompt("welcome")
    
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
    Generate clear tone-based prompt using proper ITU-T G.711 µ-law codec
    
    This uses audioop.lin2ulaw() for proper µ-law encoding instead of broken implementation
    Crystal-clear DTMF menu audio on call arrival
    
    - Generates 3 beeps @ 350Hz (DTMF tone frequency)
    - Each beep: 200ms on, 300ms silence
    - Total: ~1500ms of audio
    - All properly encoded as µ-law @ 8kHz (Asterisk RTP standard)
    
    Args:
        prompt_type: Type of prompt to generate (for logging)
        
    Returns:
        Audio bytes (µ-law encoded @ 8kHz) - Crystal clear audio
    """
    try:
        # Use proper codec from converter module
        from ..audio.converter import generate_ulaw_dtmf_prompt
        
        # Generate DTMF prompt: 3 beeps @ 350Hz, 200ms on, 300ms off
        audio_bytes = generate_ulaw_dtmf_prompt(
            prompt_type=prompt_type,
            num_beeps=3,
            beep_frequency=350,  # DTMF tone frequency
            beep_duration_ms=200,  # 200ms beep
            silence_duration_ms=300  # 300ms silence between beeps
        )
        
        logger.info(f"[DTMFPrompts] ✅ Generated DTMF prompt '{prompt_type}': {len(audio_bytes)} bytes µ-law @ 8kHz (PROPER CODEC)")
        logger.info(f"[DTMFPrompts]    └─ Using ITU-T G.711 µ-law codec via audioop for crystal-clear audio")
        
        return audio_bytes
        
    except Exception as e:
        logger.error(f"[DTMFPrompts] ❌ Error generating tone prompt with proper codec: {e}")
        # Fallback: generate silence if codec fails
        logger.warning(f"[DTMFPrompts] ⚠️  Fallback: Generating silence bytes instead")
        return bytes([0x7F] * (8000 * 2))  # 2 seconds of silence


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


def get_welcome_message_audio() -> Optional[bytes]:
    """
    🔥 NEW: Get pre-generated welcome message audio
    
    Prompt: "Welcome to Apollo Healthcare"
    Plays immediately when call arrives, before DTMF menu
    Falls back to beep-based prompt if TTS unavailable
    
    Returns:
        Audio bytes or None if not available
    """
    global _dtmf_prompts_cache
    
    audio_data = _dtmf_prompts_cache.get('welcome')
    
    if audio_data:
        logger.debug(f"[DTMFPrompts] 👋 Returning cached welcome message ({len(audio_data)} bytes)")
        return audio_data
    
    logger.warning("[DTMFPrompts] ⚠️ Welcome message not cached - THIS SHOULD NOT HAPPEN")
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
        'welcome': None,  # 🔥 NEW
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
        'welcome_cached': _dtmf_prompts_cache['welcome'] is not None,  # 🔥 NEW
        'language_selection_cached': _dtmf_prompts_cache['language_selection'] is not None,
        'greeting_en_cached': _dtmf_prompts_cache['greeting_en'] is not None,
        'greeting_hi_cached': _dtmf_prompts_cache['greeting_hi'] is not None,
        'greeting_bn_cached': _dtmf_prompts_cache['greeting_bn'] is not None,
        'total_cache_size_bytes': total_size,
        'total_cache_size_mb': round(total_size / (1024 * 1024), 2)
    }


async def generate_personalized_greeting_audio(
    call_id: str,
    language: str = "en",
    patient_name: Optional[str] = None,
    is_existing_patient: bool = False
) -> Optional[bytes]:
    """
    Generate personalized greeting audio on-the-fly using TTS.
    If patient name is provided, generates greeting with patient's name.
    Otherwise falls back to generic greeting.
    
    Args:
        call_id: Call ID for session tracking
        language: Language code ('en', 'hi', 'bn')
        patient_name: Patient name for personalized greeting (optional)
        is_existing_patient: Whether patient is existing (found in database)
    
    Returns:
        Audio bytes (µ-law @ 8kHz) or None if generation failed
    """
    try:
        from .personalized_greeting import generate_personalized_greeting
        from ..tts.tts_service import get_tts_service
        from ..tts.tts_manager import get_tts_manager
        
        # Generate greeting text using personalized greeting generator
        greeting_text = generate_personalized_greeting(
            language=language,
            patient_name=patient_name,
            is_existing_patient=is_existing_patient
        )
        
        if not greeting_text:
            logger.warning(f"[DTMFPrompts] ⚠️ Failed to generate greeting text")
            return None
        
        logger.info(f"[DTMFPrompts] 📝 Generated greeting text ({language}): {greeting_text[:100]}...")
        
        # Get TTS service
        tts_service = get_tts_service()
        if not tts_service:
            logger.warning(f"[DTMFPrompts] ⚠️ TTS service not available for personalized greeting")
            # Fall back to generic cached greeting
            return get_greeting_audio(language)
        
        # Ensure TTS session exists for this call
        tts_manager = get_tts_manager()
        if tts_manager:
            session = tts_manager.get_session(call_id)
            if not session:
                logger.info(f"[DTMFPrompts] 📝 Creating TTS session for {call_id} (language: {language})")
                tts_manager.create_session(call_id, language=language)
        
        # Convert greeting text to speech
        try:
            result = await tts_service.convert_response_to_speech(
                call_id=call_id,
                text=greeting_text,
                language=language
            )
            
            if result.get('success') and result.get('audio_data'):
                audio_bytes = result['audio_data']
                logger.info(f"[DTMFPrompts] ✅ Personalized greeting TTS generated: {len(audio_bytes)} bytes")
                
                # 🔥 CRITICAL: Convert audio to µ-law 8kHz for RTP transmission
                try:
                    from ..audio.converter import wav_to_ulaw_8k, pcm16_to_ulaw_8k
                    
                    # Try WAV format first
                    if audio_bytes.startswith(b'RIFF'):
                        logger.info(f"[DTMFPrompts]    Format: WAV, converting to µ-law @ 8kHz...")
                        ulaw_audio = wav_to_ulaw_8k(audio_bytes)
                    else:
                        # Assume raw PCM @ 16kHz
                        logger.info(f"[DTMFPrompts]    Format: Raw PCM @ 16kHz, converting to µ-law @ 8kHz...")
                        ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, input_sample_rate=16000, input_channels=1)
                    
                    # Pad to 160-byte alignment for RTP
                    remainder = len(ulaw_audio) % 160
                    if remainder != 0:
                        padding_needed = 160 - remainder
                        ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)
                        logger.info(f"[DTMFPrompts]    Padded: {len(ulaw_audio) - padding_needed} bytes → {len(ulaw_audio)} bytes (added {padding_needed} bytes)")
                    
                    logger.info(f"[DTMFPrompts] ✅ Converted to µ-law: {len(audio_bytes)} bytes → {len(ulaw_audio)} bytes @ 8kHz")
                    logger.info(f"[DTMFPrompts]    160-byte alignment: PASS (frames: {len(ulaw_audio)//160})")
                    
                    return ulaw_audio
                    
                except Exception as e:
                    logger.error(f"[DTMFPrompts] ❌ Failed to convert personalized greeting to µ-law: {e}")
                    logger.error(f"[DTMFPrompts]    Using original audio (may not be compatible with RTP)")
                    return audio_bytes
            else:
                logger.warning(f"[DTMFPrompts] ⚠️ Failed to generate personalized greeting TTS")
                logger.warning(f"[DTMFPrompts]    Result: {result}")
                # Fall back to generic cached greeting
                return get_greeting_audio(language)
                
        except Exception as e:
            logger.error(f"[DTMFPrompts] ❌ Error generating personalized greeting: {e}", exc_info=True)
            # Fall back to generic cached greeting
            return get_greeting_audio(language)
            
    except Exception as e:
        logger.error(f"[DTMFPrompts] ❌ Unexpected error in personalized greeting generation: {e}", exc_info=True)
        return None
