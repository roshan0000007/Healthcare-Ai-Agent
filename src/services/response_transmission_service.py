"""
Response Transmission Service - PHASE 4 FIX

Bridges LLM response generation to TTS synthesis and RTP transmission.

Flow:
  LLM Response Text
      ↓
  TTS Synthesis (convert to audio)
      ↓
  Audio Format Conversion (WAV → µ-law 8kHz)
      ↓
  RTP Framing (160-byte frames @ 20ms)
      ↓
  UDP Transmission to Asterisk remote endpoint
      ↓
  Caller hears response
"""

import asyncio
import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class ResponseTransmissionService:
    """
    Coordinates LLM response → TTS → RTP transmission
    
    Ensures:
    1. TTS receives response text with correct language
    2. Audio is converted to µ-law 8kHz
    3. RTP frames are created and transmitted
    4. Caller hears response in correct language
    """
    
    def __init__(self):
        """Initialize transmission service"""
        self.active_transmissions = {}
        logger.info("[ResponseTransmission] Service initialized")
    
    async def send_llm_response(
        self,
        call_id: str,
        response_text: str,
        language: str = "en",
        voice: str = None,
        pause_before_ms: int = 0,
        pause_after_ms: int = 0,
        timeout_seconds: int = 30
    ) -> dict:
        """
        Send LLM response to caller via TTS and RTP
        
        PHASE 4 FIX: Complete end-to-end transmission
        1. Convert response text to speech (TTS)
        2. Transmit audio via RTP
        3. Return transmission status
        
        Args:
            call_id: Unique call identifier
            response_text: LLM-generated response text
            language: Language code (en, hi, bn)
            voice: Voice name (optional, uses default if None)
            pause_before_ms: Pause before speaking (default 0)
            pause_after_ms: Pause after speaking for caller response (default 0)
            timeout_seconds: Max wait for TTS (default 30)
        
        Returns:
            Status dict with transmission details
        """
        try:
            if not response_text:
                logger.error(f"[ResponseTransmission] ❌ No response text to send for {call_id}")
                return {
                    'success': False,
                    'error': 'Empty response text',
                    'call_id': call_id
                }
            
            logger.info(f"[ResponseTransmission] 🎯 Sending LLM response for {call_id}")
            logger.info(f"[ResponseTransmission]    Language: {language}")
            logger.info(f"[ResponseTransmission]    Text length: {len(response_text)} chars")
            
            # Step 1: Get services
            from ..tts import get_tts_service
            from ..services.media_service import get_media_service
            
            tts_service = get_tts_service()
            media_service = get_media_service()
            
            if not tts_service:
                logger.error(f"[ResponseTransmission] ❌ TTS service not available")
                return {'success': False, 'error': 'TTS service not available'}
            
            if not media_service:
                logger.error(f"[ResponseTransmission] ❌ Media service not available")
                return {'success': False, 'error': 'Media service not available'}
            
            # Step 2: Get media session to verify endpoint is configured
            media_session = await media_service.get_session(call_id)
            if not media_session:
                logger.error(f"[ResponseTransmission] ❌ Media session not found for {call_id}")
                return {'success': False, 'error': 'Media session not found'}
            
            if not media_session.remote_ip or not media_session.remote_port:
                logger.error(f"[ResponseTransmission] ❌ Remote endpoint not configured for {call_id}")
                logger.error(f"[ResponseTransmission]    remote_ip={media_session.remote_ip}")
                logger.error(f"[ResponseTransmission]    remote_port={media_session.remote_port}")
                return {'success': False, 'error': 'Remote endpoint not configured'}
            
            logger.info(f"[ResponseTransmission] ✅ Services ready, endpoint: {media_session.remote_ip}:{media_session.remote_port}")
            
            # Step 3: Apply pre-transmission pause if needed
            if pause_before_ms > 0:
                logger.info(f"[ResponseTransmission] ⏳ Pre-pause: {pause_before_ms}ms")
                await asyncio.sleep(pause_before_ms / 1000.0)
            
            # Step 4: Convert response to speech
            logger.info(f"[ResponseTransmission] 🎤 Converting to speech (TTS)...")
            tts_result = await tts_service.convert_response_to_speech(
                call_id=call_id,
                text=response_text,
                language=language,
                voice=voice,
                timeout_seconds=timeout_seconds
            )
            
            if not tts_result or not tts_result.get('success'):
                error_msg = tts_result.get('error', 'Unknown error') if tts_result else 'No result'
                logger.error(f"[ResponseTransmission] ❌ TTS failed: {error_msg}")
                return {
                    'success': False,
                    'error': f'TTS failed: {error_msg}',
                    'call_id': call_id
                }
            
            audio_data = tts_result.get('audio_data')
            if not audio_data:
                logger.error(f"[ResponseTransmission] ❌ TTS returned no audio data")
                return {'success': False, 'error': 'TTS returned no audio'}
            
            logger.info(f"[ResponseTransmission] ✅ TTS complete: {len(audio_data)} bytes, {tts_result.get('duration_ms', 0)}ms")
            
            # Step 5: Transmit audio via RTP
            logger.info(f"[ResponseTransmission] 📡 Transmitting audio via RTP...")
            transmission_success = await media_session.send_audio_response(audio_data)
            
            if not transmission_success:
                logger.error(f"[ResponseTransmission] ❌ RTP transmission failed")
                return {
                    'success': False,
                    'error': 'RTP transmission failed',
                    'call_id': call_id
                }
            
            logger.info(f"[ResponseTransmission] ✅ Audio transmitted successfully")
            
            # Step 6: Apply post-transmission pause (listening window)
            if pause_after_ms > 0:
                logger.info(f"[ResponseTransmission] ⏳ Post-pause (listening window): {pause_after_ms}ms")
                await asyncio.sleep(pause_after_ms / 1000.0)
            
            # Step 7: Return success
            logger.info(f"[ResponseTransmission] ✅✅✅ RESPONSE SENT SUCCESSFULLY")
            
            return {
                'success': True,
                'call_id': call_id,
                'response_text': response_text,
                'language': language,
                'audio_bytes': len(audio_data),
                'duration_ms': tts_result.get('duration_ms', 0),
                'remote_endpoint': f"{media_session.remote_ip}:{media_session.remote_port}",
                'timestamp': datetime.utcnow().isoformat()
            }
        
        except asyncio.TimeoutError:
            logger.error(f"[ResponseTransmission] ⏱️ Timeout during transmission")
            return {'success': False, 'error': 'Transmission timeout', 'call_id': call_id}
        
        except Exception as e:
            logger.error(f"[ResponseTransmission] ❌ Exception during transmission: {e}", exc_info=True)
            return {'success': False, 'error': str(e), 'call_id': call_id}
    
    async def send_fallback_response(
        self,
        call_id: str,
        language: str = "en"
    ) -> dict:
        """
        Send fallback response when LLM fails or times out
        
        Args:
            call_id: Unique call identifier
            language: Language code
        
        Returns:
            Status dict
        """
        fallback_texts = {
            'en': "I'm having trouble processing that. Can you please repeat?",
            'hi': "मुझे समस्या हो रही है। कृपया दोबारा बताइए।",
            'bn': "আমাকে সমস্যা হচ্ছে। অনুগ্রহ করে পুনরাবৃত্তি করুন।"
        }
        
        fallback_text = fallback_texts.get(language, fallback_texts['en'])
        
        logger.warning(f"[ResponseTransmission] 🔄 Sending fallback response in {language}")
        
        return await self.send_llm_response(
            call_id=call_id,
            response_text=fallback_text,
            language=language,
            pause_after_ms=1000  # Give caller time to respond
        )


# Global instance
_transmission_service: Optional[ResponseTransmissionService] = None


def get_transmission_service() -> ResponseTransmissionService:
    """Get global response transmission service instance"""
    global _transmission_service
    
    if _transmission_service is None:
        _transmission_service = ResponseTransmissionService()
    
    return _transmission_service


def init_transmission_service() -> ResponseTransmissionService:
    """Initialize global response transmission service"""
    global _transmission_service
    
    _transmission_service = ResponseTransmissionService()
    return _transmission_service
