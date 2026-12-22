"""
TTS Processor
Handles text-to-speech processing with different provider backends
"""

import logging
import aiohttp
from typing import Optional, List
from dataclasses import dataclass
from datetime import datetime
import base64

from .tts_config import TTSConfig, TTSProvider

logger = logging.getLogger(__name__)


@dataclass
class TTSAudio:
    """TTS audio result"""
    
    audio_data: bytes
    text: str
    voice: str
    language: str
    provider: str
    sample_rate: int = 16000
    channels: int = 1
    bit_depth: int = 16
    duration_ms: float = 0.0
    processing_time_ms: float = 0.0
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'text': self.text,
            'voice': self.voice,
            'language': self.language,
            'provider': self.provider,
            'sample_rate': self.sample_rate,
            'channels': self.channels,
            'bit_depth': self.bit_depth,
            'duration_ms': self.duration_ms,
            'processing_time_ms': self.processing_time_ms,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'audio_size_bytes': len(self.audio_data),
        }


class TTSProcessor:
    """TTS processor for different providers"""
    
    def __init__(self, config: TTSConfig):
        """Initialize TTS processor
        
        Args:
            config: TTS configuration
        """
        self.config = config
        self.session: Optional[aiohttp.ClientSession] = None
        self._session_loop = None  # Track which event loop the session was created in
        
        logger.info(f"[TTSProcessor] Initialized: provider={config.provider.value}, voice={config.voice}, language={config.language}")
    
    async def _ensure_session(self):
        """Ensure session is created in the current event loop
        
        CRITICAL: This handles event loop changes by detecting when the loop has changed
        and recreating the session in the new loop context. This prevents "Event loop is closed" errors.
        """
        import asyncio
        
        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None
        
        # If session exists and loop hasn't changed, reuse it
        if self.session is not None and self._session_loop is current_loop:
            return
        
        # Loop has changed or session doesn't exist - recreate
        if self.session is not None:
            try:
                await self.session.close()
                logger.debug("[TTSProcessor] ✅ Closed stale session from previous event loop")
            except Exception as e:
                logger.debug(f"[TTSProcessor] Error closing stale session: {e}")
            self.session = None
        
        # Create new session in current loop
        try:
            connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)
            self.session = aiohttp.ClientSession(connector=connector)
            self._session_loop = current_loop
            logger.info(f"[TTSProcessor] ✅ Created new session in event loop {id(current_loop)}")
        except Exception as e:
            logger.error(f"[TTSProcessor] Failed to create session: {e}")
            raise
    
    async def initialize(self):
        """Initialize async session - will be called on first synthesis in the ARI thread"""
        await self._ensure_session()
    
    async def close(self):
        """Close async session"""
        if self.session:
            try:
                await self.session.close()
                logger.info("[TTSProcessor] Async session closed")
            except Exception as e:
                logger.debug(f"[TTSProcessor] Error closing session: {e}")
            self.session = None
            self._session_loop = None
    
    async def synthesize(self, text: str, language: str = None, voice: str = None) -> Optional[TTSAudio]:
        """Synthesize text to speech
        
        Args:
            text: Text to synthesize
            language: Language code (uses config default if None)
            voice: Voice name (uses config default if None)
        
        Returns:
            TTSAudio or None if error
        """
        try:
            # CRITICAL: Ensure session exists in current event loop (not stale from main thread)
            await self._ensure_session()
            
            # Use provided or config defaults
            if language is None:
                language = self.config.language
            if voice is None:
                voice = self.config.voice
            
            if self.config.provider == TTSProvider.SARVAM:
                return await self._synthesize_sarvam(text, language, voice)
            elif self.config.provider == TTSProvider.GOOGLE:
                return await self._synthesize_google(text, language, voice)
            elif self.config.provider == TTSProvider.AWS:
                return await self._synthesize_aws(text, language, voice)
            elif self.config.provider == TTSProvider.AZURE:
                return await self._synthesize_azure(text, language, voice)
            else:
                logger.error(f"[TTSProcessor] Unknown provider: {self.config.provider}")
                return None
        
        except Exception as e:
            logger.error(f"[TTSProcessor] Error synthesizing: {e}", exc_info=True)
            return None
    
    async def _synthesize_sarvam(self, text: str, language: str, voice: str) -> Optional[TTSAudio]:
        """Synthesize using Sarvam API
        
        Args:
            text: Text to synthesize
            language: Language code
            voice: Voice name
        
        Returns:
            TTSAudio or None
        """
        import time
        
        try:
            start_time = time.time()
            
            # Prepare request
            url = "https://api.sarvam.ai/text-to-speech"
            headers = {
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            }
            
            # Validate parameters are within Sarvam API ranges
            pitch_val = float(self.config.pitch) if self.config.pitch is not None else 0.0
            pace_val = float(self.config.speaking_rate) if self.config.speaking_rate is not None else 1.0
            loudness_val = float(self.config.volume) if self.config.volume is not None else 1.0
            
            # Clamp values to Sarvam API ranges
            if pitch_val < -0.5:
                logger.warning(f"[TTSProcessor] ⚠️ Pitch {pitch_val} < -0.5, clamping to -0.5")
                pitch_val = -0.5
            elif pitch_val > 0.5:
                logger.warning(f"[TTSProcessor] ⚠️ Pitch {pitch_val} > 0.5, clamping to 0.5")
                pitch_val = 0.5
                
            if pace_val < 0.5:
                logger.warning(f"[TTSProcessor] ⚠️ Pace {pace_val} < 0.5, clamping to 0.5")
                pace_val = 0.5
            elif pace_val > 2.0:
                logger.warning(f"[TTSProcessor] ⚠️ Pace {pace_val} > 2.0, clamping to 2.0")
                pace_val = 2.0
                
            if loudness_val < 0.1:
                logger.warning(f"[TTSProcessor] ⚠️ Loudness {loudness_val} < 0.1, clamping to 0.1")
                loudness_val = 0.1
            elif loudness_val > 2.5:
                logger.warning(f"[TTSProcessor] ⚠️ Loudness {loudness_val} > 2.5, clamping to 2.5")
                loudness_val = 2.5
            
            payload = {
                "text": text,
                "language_code": self._map_language_code(language),
                "speaker": voice,
                "pitch": pitch_val,  # Ensure it's a float in valid range
                "pace": pace_val,
                "loudness": loudness_val,
                "model": "bulbul:v3",  # Explicitly specify model
                "output_audio_codec": "wav",
                # 🔥 LATENCY: ask Sarvam for telephony-rate audio (8 kHz). Default is 24 kHz →
                # ~3x larger base64 payload + resample on the event loop before RTP.
                # Supported: 8000/16000/22050/24000 (docs.sarvam.ai "Set the sample rate").
                "speech_sample_rate": self._telephony_sample_rate(),
            }
            
            logger.debug(f"[TTSProcessor] Calling Sarvam API: text_len={len(text)}, language={language}, voice={voice}, pitch={pitch_val}, pace={pace_val}, loudness={loudness_val}")
            logger.debug(f"[TTSProcessor] Payload JSON: {payload}")
            
            # Make request
            async with self.session.post(url, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(self.config.timeout_seconds)) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[TTSProcessor] Sarvam error: {response.status} - {error_text}")
                    return None
                
                # Get raw response
                raw_response = await response.read()
                processing_time = (time.time() - start_time) * 1000
                
                # 🔥 CRITICAL: Sarvam API returns JSON-wrapped base64-encoded audio!
                # Response format: {"request_id": "...", "audios": ["BASE64_ENCODED_WAV"]}
                logger.info(f"[TTSProcessor] 🔍 Sarvam raw response: {len(raw_response)} bytes")
                logger.info(f"[TTSProcessor]    Starts with RIFF: {raw_response.startswith(b'RIFF')}")
                logger.info(f"[TTSProcessor]    Starts with {{: {raw_response.startswith(b'{')}")
                logger.info(f"[TTSProcessor]    Response content-type: {response.content_type}")
                
                # Parse JSON response
                if raw_response.startswith(b'{'):
                    logger.info(f"[TTSProcessor] 🔄 Parsing JSON-wrapped response...")
                    import json
                    import base64
                    try:
                        response_json = json.loads(raw_response)
                        
                        # Extract base64-encoded audio from JSON
                        if 'audios' in response_json and len(response_json['audios']) > 0:
                            audio_b64 = response_json['audios'][0]
                            logger.debug(f"[TTSProcessor]    Base64 audio length: {len(audio_b64)} chars")
                            
                            # Decode base64 to get WAV bytes
                            audio_data = base64.b64decode(audio_b64)
                            logger.info(f"[TTSProcessor] ✅ Decoded base64 audio: {len(audio_data)} bytes WAV")
                            logger.info(f"[TTSProcessor]    Starts with RIFF: {audio_data.startswith(b'RIFF')}")
                        else:
                            logger.error(f"[TTSProcessor] ❌ No audios in Sarvam response: {response_json.keys()}")
                            return None
                    except Exception as e:
                        logger.error(f"[TTSProcessor] ❌ Failed to parse Sarvam JSON response: {e}")
                        logger.error(f"[TTSProcessor]    Response (first 500 bytes): {raw_response[:500]}")
                        return None
                else:
                    # Raw WAV bytes (unlikely but handle it)
                    logger.info(f"[TTSProcessor] ✅ Raw WAV response detected")
                    audio_data = raw_response
                
                # 🔥 Parse duration from WAV header
                duration_ms = 0
                if audio_data.startswith(b'RIFF'):
                    # WAV format - parse header to get duration
                    try:
                        import io
                        import wave
                        wav_file = io.BytesIO(audio_data)
                        with wave.open(wav_file, 'rb') as wav:
                            num_frames = wav.getnframes()
                            frame_rate = wav.getframerate()
                            duration_ms = (num_frames / frame_rate) * 1000
                            actual_channels = wav.getnchannels()
                            actual_sample_width = wav.getsampwidth()
                            
                            logger.info(f"[TTSProcessor] ✅ WAV parsed: {actual_channels}ch, {actual_sample_width}B, {frame_rate}Hz, {num_frames} frames = {duration_ms:.0f}ms")
                    except Exception as e:
                        logger.warning(f"[TTSProcessor] ⚠️ Could not parse WAV header: {e}, estimating duration")
                        duration_ms = (len(audio_data) / (self.config.sample_rate * self.config.channels * 2)) * 1000
                else:
                    logger.error(f"[TTSProcessor] ❌ Audio is not WAV format! First bytes: {audio_data[:20].hex()}")
                    return None
                
                result = TTSAudio(
                    audio_data=audio_data,
                    text=text,
                    voice=voice,
                    language=language,
                    provider=TTSProvider.SARVAM.value,
                    sample_rate=self.config.sample_rate,
                    channels=self.config.channels,
                    bit_depth=self.config.bit_depth,
                    duration_ms=duration_ms,
                    processing_time_ms=processing_time,
                )
                
                logger.info(f"[TTSProcessor] ✅ Sarvam result: {len(audio_data)} bytes WAV, duration: {duration_ms:.0f}ms, processing: {processing_time:.0f}ms")
                
                return result
        
        except Exception as e:
            logger.error(f"[TTSProcessor] Sarvam error: {e}", exc_info=True)
            return None
    
    async def _synthesize_google(self, text: str, language: str, voice: str) -> Optional[TTSAudio]:
        """Synthesize using Google Cloud TTS
        
        Args:
            text: Text to synthesize
            language: Language code
            voice: Voice name
        
        Returns:
            TTSAudio or None
        """
        logger.info("[TTSProcessor] Google TTS not yet implemented")
        return None
    
    async def _synthesize_aws(self, text: str, language: str, voice: str) -> Optional[TTSAudio]:
        """Synthesize using AWS Polly
        
        Args:
            text: Text to synthesize
            language: Language code
            voice: Voice name
        
        Returns:
            TTSAudio or None
        """
        logger.info("[TTSProcessor] AWS TTS not yet implemented")
        return None
    
    async def _synthesize_azure(self, text: str, language: str, voice: str) -> Optional[TTSAudio]:
        """Synthesize using Azure Speech Services
        
        Args:
            text: Text to synthesize
            language: Language code
            voice: Voice name
        
        Returns:
            TTSAudio or None
        """
        logger.info("[TTSProcessor] Azure TTS not yet implemented")
        return None
    
    @staticmethod
    def _telephony_sample_rate() -> int:
        """Sarvam output rate (SARVAM_TTS_SAMPLE_RATE, default 8000 for µ-law 8 kHz RTP)."""
        import os
        try:
            rate = int(os.getenv('SARVAM_TTS_SAMPLE_RATE', 8000))
        except ValueError:
            rate = 8000
        return rate if rate in (8000, 16000, 22050, 24000) else 8000
    
    @staticmethod
    def _map_language_code(language: str) -> str:
        """Map language code to provider-specific format
        
        Args:
            language: Language code
        
        Returns:
            Mapped language code
        """
        # Sarvam language codes
        language_map = {
            'en': 'en-IN',       # English (India)
            'hi': 'hi-IN',       # Hindi
            'bn': 'bn-IN',       # Bengali
            'ta': 'ta-IN',       # Tamil
            'te': 'te-IN',       # Telugu
            'ml': 'ml-IN',       # Malayalam
            'kn': 'kn-IN',       # Kannada
            'mr': 'mr-IN',       # Marathi
            'gu': 'gu-IN',       # Gujarati
        }
        
        return language_map.get(language.lower(), 'en-IN')


class TTSBatchProcessor:
    """Batch TTS processor for processing multiple texts"""
    
    def __init__(self, config: TTSConfig, max_concurrent: int = 3):
        """Initialize batch processor
        
        Args:
            config: TTS configuration
            max_concurrent: Maximum concurrent processing
        """
        self.config = config
        self.max_concurrent = max_concurrent
        self.processor = TTSProcessor(config)
        
        logger.info(f"[TTSBatchProcessor] Initialized: max_concurrent={max_concurrent}")
    
    async def initialize(self):
        """Initialize processor - will ensure session in correct event loop"""
        await self.processor._ensure_session()
    
    async def close(self):
        """Close processor"""
        await self.processor.close()
    
    async def synthesize_batch(self, texts: List[str], language: str = None, voice: str = None) -> List[Optional[TTSAudio]]:
        """Synthesize multiple texts
        
        Args:
            texts: List of texts to synthesize
            language: Language code (uses config default if None)
            voice: Voice name (uses config default if None)
        
        Returns:
            List of TTSAudio objects
        """
        import asyncio
        
        try:
            # Create tasks
            tasks = [self.processor.synthesize(text, language, voice) for text in texts]
            
            # Process with concurrency limit
            results = []
            for i in range(0, len(tasks), self.max_concurrent):
                batch = tasks[i:i+self.max_concurrent]
                batch_results = await asyncio.gather(*batch)
                results.extend(batch_results)
            
            logger.info(f"[TTSBatchProcessor] Processed {len(results)} texts")
            
            return results
        
        except Exception as e:
            logger.error(f"[TTSBatchProcessor] Error processing batch: {e}", exc_info=True)
            return []


# Global instance
_tts_processor: Optional[TTSProcessor] = None


def get_tts_processor(config: Optional[TTSConfig] = None) -> TTSProcessor:
    """Get global TTS processor instance
    
    Args:
        config: Optional TTS configuration
    
    Returns:
        TTSProcessor instance
    """
    global _tts_processor
    
    if _tts_processor is None:
        if config is None:
            from .tts_config import get_default_tts_config
            config = get_default_tts_config()
        
        _tts_processor = TTSProcessor(config)
    
    return _tts_processor


def init_tts_processor(config: TTSConfig) -> TTSProcessor:
    """Initialize global TTS processor
    
    Args:
        config: TTS configuration
    
    Returns:
        TTSProcessor instance
    """
    global _tts_processor
    _tts_processor = TTSProcessor(config)
    return _tts_processor
