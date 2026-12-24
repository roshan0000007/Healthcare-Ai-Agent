"""
Krisp AI Voice Isolation Integration - Professional Noise & Background Voice Removal

Integrates Krisp's commercial-grade voice isolation into the preprocessing pipeline.
Removes background noise, ambient sounds, and secondary speakers BEFORE VAD/STT.

Features:
- Real-time WebSocket API (250ms latency)
- Background noise removal (AC, traffic, machinery)
- Secondary speaker removal (conversations, background voices)
- Automatic fallback to local preprocessing if Krisp unavailable
- Thread-safe operations with timeout handling

USAGE:
    from src.stt.krisp_voice_isolation import get_krisp_isolator
    
    isolator = get_krisp_isolator()
    if isolator.available:
        cleaned_audio = await isolator.isolate_async(audio_data)
    else:
        # Use local preprocessing instead
        cleaned_audio = audio_data

INTEGRATION POINTS:
1. STT Processor: Call isolate() before noise_cancellation_pipeline
2. Audio Buffer: Stream audio chunks to isolate_async()
3. Fallback: If timeout/error, skip to local preprocessing
"""

import logging
import asyncio
import time
import io
import wave
import base64
import json
from typing import Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)

try:
    import aiohttp
    AIOHTTP_AVAILABLE = True
except ImportError:
    AIOHTTP_AVAILABLE = False
    logger.warning("[Krisp] aiohttp not installed, WebSocket mode unavailable")

try:
    import websockets
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False
    logger.warning("[Krisp] websockets not installed, WebSocket mode unavailable")


class KrispVoiceIsolator:
    """
    Professional voice isolation using Krisp AI API.
    
    Removes background noise and secondary voices from audio before STT processing.
    """
    
    def __init__(
        self,
        api_key: str,
        mode: str = 'websocket',
        ws_url: str = 'wss://api.krisp.ai/v1/voice-isolation',
        timeout_ms: int = 1000,
        noise_level: str = 'high',
        voice_removal_level: str = 'high',
        quality_mode: str = 'balanced',
        debug_logging: bool = False,
    ):
        """
        Initialize Krisp voice isolator.
        
        Args:
            api_key: Krisp API key
            mode: 'websocket' (recommended) or 'sdk'
            ws_url: WebSocket endpoint for voice isolation
            timeout_ms: Maximum processing time before fallback
            noise_level: 'low', 'medium', 'high', 'maximum'
            voice_removal_level: 'low', 'medium', 'high', 'maximum'
            quality_mode: 'fast', 'balanced', 'best'
            debug_logging: Enable detailed logging
        """
        self.api_key = api_key
        self.mode = mode
        self.ws_url = ws_url
        self.timeout_ms = timeout_ms
        self.noise_level = noise_level
        self.voice_removal_level = voice_removal_level
        self.quality_mode = quality_mode
        self.debug_logging = debug_logging
        
        # Session management
        self.session = None
        self.ws_connection = None
        self.available = False
        self.error_count = 0
        self.success_count = 0
        
        # Validate configuration
        self._validate_config()
        
        logger.info(
            f"[Krisp] Initializing voice isolator (mode={mode}, timeout={timeout_ms}ms, "
            f"noise={noise_level}, voice_removal={voice_removal_level})"
        )
    
    def _validate_config(self):
        """Validate configuration"""
        if not self.api_key:
            logger.error("[Krisp] ❌ API key not configured - voice isolation disabled")
            self.available = False
            return
        
        if self.mode == 'websocket':
            if not WEBSOCKETS_AVAILABLE or not AIOHTTP_AVAILABLE:
                logger.error(
                    "[Krisp] ❌ WebSocket mode requires 'websockets' and 'aiohttp' packages"
                )
                self.available = False
                return
        
        self.available = True
        logger.info("[Krisp] ✅ Voice isolator configured and ready")
    
    async def initialize_session(self):
        """Initialize aiohttp session for WebSocket"""
        if self.mode == 'websocket' and self.session is None:
            try:
                self.session = aiohttp.ClientSession()
                logger.debug("[Krisp] ✅ aiohttp session initialized")
            except Exception as e:
                logger.error(f"[Krisp] ❌ Failed to initialize session: {e}")
                self.available = False
    
    async def close_session(self):
        """Close aiohttp session"""
        if self.session:
            await self.session.close()
            self.session = None
            logger.debug("[Krisp] ✅ aiohttp session closed")
    
    def isolate(self, audio_data: bytes, sample_rate: int = 8000, force_process: bool = True) -> Tuple[bytes, bool]:
        """
        Synchronous wrapper for voice isolation (blocks on async).
        
        🔥 CRITICAL: Always attempt voice isolation even if async unavailable
        This is essential for caller voice detection accuracy
        
        Args:
            audio_data: PCM16 mono audio bytes
            sample_rate: Audio sample rate (8000 or 16000 Hz)
            force_process: If True, run in thread pool even if event loop running
        
        Returns:
            Tuple of (cleaned_audio_bytes, success_bool)
        """
        if not self.available:
            logger.debug("[Krisp] ⚠️ Voice isolator not available, returning original audio")
            return audio_data, False
        if self._in_cooldown():
            return audio_data, False
        
        try:
            # 🔥 CRITICAL FIX: Never use aiohttp timeout context manager outside task context
            # Solution: Use asyncio.timeout() wrapper which is task-aware OR
            # pass timeout directly to session.post() (already done in _isolate_websocket)
            # Problem: Session was created in one loop, can't be used in another
            # Solution: Keep session in main loop, use run_coroutine_threadsafe OR simple asyncio.run
            
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                # No event loop in current thread
                logger.debug("[Krisp] 🔄 No event loop in thread, creating temporary one")
                return asyncio.run(self.isolate_async(audio_data, sample_rate))
            
            if loop.is_running():
                # 🔥 FIX: Run in thread pool WITHOUT creating new loop
                # The session was created in this thread, so just execute the async func directly
                # using thread's own context (simple blocking call)
                import concurrent.futures
                
                logger.debug("[Krisp] 🔄 Event loop running, delegating to thread pool")
                
                def run_isolation():
                    # This runs in a separate thread with no active event loop
                    # So asyncio.run() will create a fresh loop just for this call
                    try:
                        result = asyncio.run(self.isolate_async(audio_data, sample_rate))
                        return result
                    except Exception as e:
                        logger.error(f"[Krisp] ❌ Thread isolation failed: {type(e).__name__}: {e}")
                        logger.error(f"[Krisp]    └─ Traceback:", exc_info=True)
                        return audio_data, False
                
                # Run with timeout
                # 🔥 FIX: don't use `with` - its exit waits for the worker, so the timeout
                # never actually bounded latency. shutdown(wait=False) returns immediately.
                executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
                future = executor.submit(run_isolation)
                wait_s = max(0.3, self.timeout_ms / 1000.0 + 0.2)  # Krisp timeout + small margin
                try:
                    try:
                        cleaned_audio, success = future.result(timeout=wait_s)
                        if success:
                            logger.info(f"[Krisp] ✅ Isolation completed in thread pool")
                            logger.info(f"[Krisp]    ├─ Input: {len(audio_data)} bytes")
                            logger.info(f"[Krisp]    ├─ Output: {len(cleaned_audio)} bytes")
                            logger.info(f"[Krisp]    ├─ Reduction: {100 - (len(cleaned_audio)/len(audio_data)*100):.1f}%")
                            logger.info(f"[Krisp]    └─ Sample rate: {sample_rate}Hz")
                        else:
                            logger.warning("[Krisp] ⚠️ Isolation failed but returned original audio")
                        return cleaned_audio, success
                    except concurrent.futures.TimeoutError:
                        self._record_result(False)
                        logger.warning(f"[Krisp] ⏱️ Thread pool isolation timed out (>{wait_s * 1000:.0f}ms)")
                        logger.warning(f"[Krisp]    ├─ Input size: {len(audio_data)} bytes")
                        logger.warning(f"[Krisp]    ├─ Sample rate: {sample_rate}Hz")
                        logger.warning(f"[Krisp]    └─ Fallback: Using original audio")
                        return audio_data, False
                finally:
                    executor.shutdown(wait=False)
                        
            else:
                # Event loop exists but not running - use asyncio.run() safely
                logger.debug("[Krisp] 🔄 Event loop exists but not running, using asyncio.run()")
                return asyncio.run(self.isolate_async(audio_data, sample_rate))
        except Exception as e:
            logger.error(f"[Krisp] ❌ Isolation failed: {e}")
            self.error_count += 1
            return audio_data, False
    
    async def isolate_async(
        self,
        audio_data: bytes,
        sample_rate: int = 8000,
    ) -> Tuple[bytes, bool]:
        """
        Isolate voice from background noise asynchronously.
        
        Args:
            audio_data: PCM16 mono audio bytes
            sample_rate: Audio sample rate (8000 or 16000 Hz)
        
        Returns:
            Tuple of (cleaned_audio_bytes, success_bool)
        """
        if not self.available:
            return audio_data, False
        if self._in_cooldown():
            return audio_data, False
        
        if not audio_data or len(audio_data) == 0:
            logger.warning("[Krisp] ⚠️ Empty audio data")
            return audio_data, False
        
        start_time = time.time()
        result = await self._isolate_async_inner(audio_data, sample_rate, start_time)
        self._record_result(result[1])
        return result
    
    # ------------------------------------------------------------------
    # Cooldown: a failing/slow Krisp API otherwise adds KRISP_TIMEOUT_MS to EVERY turn
    # ------------------------------------------------------------------
    def _in_cooldown(self) -> bool:
        until = getattr(self, '_cooldown_until', 0.0)
        if until and time.time() < until:
            return True
        if until:
            # Cooldown over → try Krisp again
            self._cooldown_until = 0.0
            self._consecutive_failures = 0
            logger.info("[Krisp] 🔄 Cooldown over - trying Krisp again")
        return False
    
    def _record_result(self, success: bool) -> None:
        from .. import config
        if success:
            self._consecutive_failures = 0
            return
        self._consecutive_failures = getattr(self, '_consecutive_failures', 0) + 1
        limit = getattr(config, 'KRISP_MAX_CONSECUTIVE_FAILURES', 2)
        if self._consecutive_failures >= limit and not getattr(self, '_cooldown_until', 0.0):
            cooldown = getattr(config, 'KRISP_COOLDOWN_SECONDS', 300)
            self._cooldown_until = time.time() + cooldown
            logger.warning(f"[Krisp] ⏸️ {self._consecutive_failures} failures in a row - skipping Krisp "
                           f"for {cooldown}s (local noise cancellation is used, no per-turn timeout)")
    
    async def _isolate_async_inner(self, audio_data: bytes, sample_rate: int,
                                   start_time: float) -> Tuple[bytes, bool]:
        
        try:
            # Create WAV from PCM audio
            wav_bytes = self._create_wav(audio_data, sample_rate)
            
            if self.mode == 'websocket':
                # 🔥 FIX: aiohttp sessions are bound to the event loop they were created in.
                # isolate() runs each call in a fresh loop (asyncio.run in a worker thread),
                # so a cached self.session belongs to a dead/foreign loop and raises
                # "Timeout context manager should be used inside a task".
                # Create the session inside the current running loop and close it after.
                async with aiohttp.ClientSession() as call_session:
                    cleaned = await self._isolate_websocket(wav_bytes, sample_rate, session=call_session)
            else:
                # Fallback: return original
                cleaned = audio_data
            
            if cleaned is None:
                cleaned = audio_data
            
            latency_ms = (time.time() - start_time) * 1000
            
            if cleaned != audio_data:
                self.success_count += 1
                logger.debug(
                    f"[Krisp] ✅ Voice isolation complete (latency: {latency_ms:.1f}ms, "
                    f"input: {len(audio_data)}B → output: {len(cleaned)}B)"
                )
                return cleaned, True
            else:
                return audio_data, False
        
        except asyncio.TimeoutError:
            self.error_count += 1
            logger.warning(
                f"[Krisp] ⏱️ Voice isolation timeout (>{self.timeout_ms}ms), "
                f"falling back to original audio"
            )
            return audio_data, False
        
        except Exception as e:
            self.error_count += 1
            logger.error(f"[Krisp] ❌ Voice isolation failed: {e}", exc_info=True)
            return audio_data, False
    
    async def _isolate_websocket(self, wav_bytes: bytes, sample_rate: int,
                                 session: Optional[aiohttp.ClientSession] = None) -> Optional[bytes]:
        """
        Call Krisp API via WebSocket for voice isolation.
        
        Args:
            wav_bytes: WAV format audio bytes
            sample_rate: Audio sample rate
        
        Returns:
            Cleaned audio bytes or None on error
        """
        session = session or self.session
        if not session:
            logger.error("[Krisp] ❌ No aiohttp session available")
            return None
        
        try:
            # Prepare request payload
            audio_base64 = base64.b64encode(wav_bytes).decode('utf-8')
            
            payload = {
                "audio": audio_base64,
                "sample_rate": sample_rate,
                "noise_level": self.noise_level,
                "voice_removal": self.voice_removal_level,
                "quality": self.quality_mode,
            }
            
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
            
            if self.debug_logging:
                logger.debug(
                    f"[Krisp] 📤 Sending to Krisp API: "
                    f"audio_size={len(wav_bytes)}B, sample_rate={sample_rate}Hz, "
                    f"noise_level={self.noise_level}, voice_removal={self.voice_removal_level}"
                )
            
            # 🔥 FIX: Use timeout parameter directly (must be inside async context)
            # aiohttp.ClientTimeout context manager is ONLY for use inside async functions
            timeout = aiohttp.ClientTimeout(total=self.timeout_ms / 1000.0)
            async with session.post(
                self.ws_url,
                json=payload,
                headers=headers,
                timeout=timeout,
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    
                    if 'audio' in result:
                        cleaned_base64 = result['audio']
                        cleaned_bytes = base64.b64decode(cleaned_base64)
                        
                        # 🔥 ENHANCED: Detailed success logging
                        logger.info(
                            f"[Krisp] ✅ Isolation completed successfully"
                        )
                        logger.info(f"[Krisp]    ├─ Input size: {len(wav_bytes)} bytes @ {sample_rate}Hz")
                        logger.info(f"[Krisp]    ├─ Output size: {len(cleaned_bytes)} bytes")
                        logger.info(f"[Krisp]    ├─ Noise level: {self.noise_level}")
                        logger.info(f"[Krisp]    ├─ Voice removal: {self.voice_removal_level}")
                        logger.info(f"[Krisp]    └─ Quality mode: {self.quality_mode}")
                        
                        return cleaned_bytes
                    else:
                        logger.warning("[Krisp] ⚠️ No audio in Krisp response")
                        logger.warning(f"[Krisp]    ├─ Response keys: {result.keys()}")
                        logger.warning(f"[Krisp]    └─ Falling back to original audio")
                        return None
                else:
                    error_text = await response.text()
                    logger.error(
                        f"[Krisp] ❌ API error {response.status}"
                    )
                    logger.error(f"[Krisp]    ├─ Status: {response.status}")
                    logger.error(f"[Krisp]    ├─ Response: {error_text[:200]}")
                    logger.error(f"[Krisp]    └─ Falling back to original audio")
                    return None
        
        except asyncio.TimeoutError:
            logger.warning(
                f"[Krisp] ⏱️ API request timed out (>{self.timeout_ms}ms), falling back to original audio"
            )
            logger.warning(f"[Krisp]    ├─ Input size: {len(wav_bytes)} bytes")
            logger.warning(f"[Krisp]    ├─ Sample rate: {sample_rate}Hz")
            logger.warning(f"[Krisp]    ├─ Timeout threshold: {self.timeout_ms}ms")
            logger.warning(f"[Krisp]    └─ Fallback: Using noise cancellation pipeline instead")
            return None  # Return None instead of raising (will use original audio as fallback)
        
        except Exception as e:
            # 🔥 ENHANCED: Log detailed error context for debugging
            logger.error(f"[Krisp] ❌ WebSocket request failed: {e}")
            logger.error(f"[Krisp]    ├─ Error type: {type(e).__name__}")
            logger.error(f"[Krisp]    ├─ Input size: {len(wav_bytes)} bytes")
            logger.error(f"[Krisp]    ├─ Sample rate: {sample_rate}Hz")
            logger.error(f"[Krisp]    ├─ Session available: {self.session is not None}")
            logger.error(f"[Krisp]    ├─ API endpoint: {self.ws_url}")
            logger.error(f"[Krisp]    └─ Traceback:", exc_info=True)
            return None
    
    def _create_wav(self, audio_data: bytes, sample_rate: int) -> bytes:
        """
        Create WAV file from PCM audio bytes.
        
        Args:
            audio_data: PCM16 mono audio bytes
            sample_rate: Sample rate (8000 or 16000 Hz)
        
        Returns:
            WAV format bytes
        """
        try:
            wav_buffer = io.BytesIO()
            with wave.open(wav_buffer, 'wb') as wav_file:
                wav_file.setnchannels(1)           # Mono
                wav_file.setsampwidth(2)           # 16-bit
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data)
            
            return wav_buffer.getvalue()
        
        except Exception as e:
            logger.error(f"[Krisp] ❌ WAV creation failed: {e}")
            return audio_data  # Return original if WAV creation fails
    
    def get_stats(self) -> dict:
        """Get statistics about voice isolation performance"""
        total = self.success_count + self.error_count
        success_rate = (self.success_count / total * 100) if total > 0 else 0
        
        return {
            'available': self.available,
            'mode': self.mode,
            'success_count': self.success_count,
            'error_count': self.error_count,
            'success_rate': round(success_rate, 1),
            'timeout_ms': self.timeout_ms,
        }


# Global singleton instance
_krisp_isolator: Optional[KrispVoiceIsolator] = None


def get_krisp_isolator() -> Optional[KrispVoiceIsolator]:
    """
    Get or create global Krisp voice isolator instance.
    
    Returns:
        KrispVoiceIsolator instance, or None if not configured
    """
    global _krisp_isolator
    
    if _krisp_isolator is None:
        try:
            from src import config
            
            if not config.KRISP_ENABLED or not config.KRISP_API_KEY:
                logger.info("[Krisp] ℹ️ Voice isolation not configured (KRISP_ENABLED=false or KRISP_API_KEY empty)")
                return None
            
            _krisp_isolator = KrispVoiceIsolator(
                api_key=config.KRISP_API_KEY,
                mode=config.KRISP_MODE,
                ws_url=config.KRISP_WS_URL,
                timeout_ms=config.KRISP_TIMEOUT_MS,
                noise_level=config.KRISP_NOISE_LEVEL,
                voice_removal_level=config.KRISP_VOICE_REMOVAL_LEVEL,
                quality_mode=config.KRISP_QUALITY_MODE,
                debug_logging=config.KRISP_DEBUG_LOGGING,
            )
            
            if _krisp_isolator.available:
                logger.info("[Krisp] 🎙️ Voice isolator ready and available")
            else:
                logger.warning("[Krisp] ⚠️ Voice isolator not available")
                _krisp_isolator = None
        
        except Exception as e:
            logger.error(f"[Krisp] ❌ Failed to initialize Krisp: {e}", exc_info=True)
            _krisp_isolator = None
    
    return _krisp_isolator


def reset_krisp():
    """Reset Krisp isolator (for testing)"""
    global _krisp_isolator
    if _krisp_isolator:
        asyncio.run(_krisp_isolator.close_session())
    _krisp_isolator = None
    logger.info("[Krisp] 🔄 Isolator reset")
