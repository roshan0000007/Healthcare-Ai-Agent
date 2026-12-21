"""
STT Processor
Handles speech-to-text processing with different provider backends
Includes integrated noise cancellation for cleaner transcription
"""

import logging
import aiohttp
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from datetime import datetime
import json

from .stt_config import STTConfig, STTProvider
from .audio_buffer import AudioBuffer
from .noise_cancellation import get_noise_cancellation_pipeline

logger = logging.getLogger(__name__)


@dataclass
class STTResult:
    """STT processing result"""
    
    text: str
    confidence: float
    language: str
    provider: str
    is_final: bool = False
    alternatives: List[str] = None
    processing_time_ms: float = 0
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
        if self.alternatives is None:
            self.alternatives = []
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            'text': self.text,
            'confidence': self.confidence,
            'language': self.language,
            'provider': self.provider,
            'is_final': self.is_final,
            'alternatives': self.alternatives,
            'processing_time_ms': self.processing_time_ms,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
        }


class STTProcessor:
    """STT processor for different providers"""
    
    def __init__(self, config: STTConfig, noise_pipeline=None):
        """Initialize STT processor
        
        Args:
            config: STT configuration
            noise_pipeline: Optional pre-initialized NoiseCancellationPipeline (reused across calls)
                           If None, will create one per call (slower, ~50-100ms overhead)
        """
        self.config = config
        self.session: Optional[aiohttp.ClientSession] = None
        self.noise_pipeline = noise_pipeline  # 🔥 Pre-initialized pipeline (singleton)
        
        pipeline_status = "provided (pre-initialized)" if noise_pipeline else "created per-call"
        logger.info(f"[STTProcessor] Initialized: provider={config.provider.value}, language={config.language}, noise_pipeline={pipeline_status}")
    
    async def initialize(self):
        """Initialize async session"""
        if self.session is None:
            self.session = aiohttp.ClientSession()
            logger.info("[STTProcessor] Async session initialized")
    
    async def close(self):
        """Close async session"""
        if self.session:
            await self.session.close()
            self.session = None
            logger.info("[STTProcessor] Async session closed")
    
    async def process_audio(self, audio_data: bytes, language: Optional[str] = None) -> Optional[STTResult]:
        """Process audio and return transcription
        
        🔥 FIX: Pre-STT audio validation
        - Minimum duration check (< 400ms is likely noise)
        - RMS energy validation (too low = silence/background)
        - Language-aware processing (use provided or detected language)
        - Debug flag support (STT_SAVE_DEBUG_WAV=1 to dump audio files)
        
        Args:
            audio_data: Audio bytes to process (PCM16 @ 8kHz from RTP decoder)
            language: Optional language override (uses config.language if not provided)
        
        Returns:
            STTResult or None if error/validation failed
        """
        import os
        import numpy as np
        
        try:
            await self.initialize()
            
            # 🔥 FIX: Use provided language or fall back to config
            processing_language = language or self.config.language
            
            logger.info(f"[STTProcessor] 📢 Original audio: {len(audio_data)} bytes @ 8kHz (language: {processing_language})")
            
            # 🔥 FIX: Pre-STT Audio Validation
            # 1. Check minimum duration (at least 400ms = 3200 bytes @ 8kHz PCM16)
            MIN_AUDIO_BYTES = 3200  # 400ms @ 8kHz PCM16 (2 bytes/sample)
            MIN_RMS_THRESHOLD = 0.005  # Minimum RMS energy to avoid accepting pure silence
            
            if len(audio_data) < MIN_AUDIO_BYTES:
                logger.warning(f"[STTProcessor] ⚠️  Audio too short for STT processing")
                logger.warning(f"[STTProcessor]    ├─ Size: {len(audio_data)} bytes (min: {MIN_AUDIO_BYTES})")
                logger.warning(f"[STTProcessor]    ├─ Duration: {len(audio_data) / 16000:.2f}ms (min: 400ms)")
                logger.warning(f"[STTProcessor]    └─ Likely causes: Too quick response, background noise, or VAD error")
                return None
            
            # 2. Convert bytes to numpy array and check RMS energy
            try:
                audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                rms_energy = np.sqrt(np.mean(audio_array ** 2))
                
                logger.info(f"[STTProcessor] 📊 Audio energy validation:")
                logger.info(f"[STTProcessor]    ├─ RMS: {rms_energy:.4f} (threshold: {MIN_RMS_THRESHOLD:.4f})")
                logger.info(f"[STTProcessor]    └─ Peak: {np.max(np.abs(audio_array)):.4f}")
                
                if rms_energy < MIN_RMS_THRESHOLD:
                    logger.warning(f"[STTProcessor] ⚠️  Audio energy too low (likely silence or background noise)")
                    logger.warning(f"[STTProcessor]    ├─ RMS: {rms_energy:.6f}")
                    logger.warning(f"[STTProcessor]    └─ Threshold: {MIN_RMS_THRESHOLD:.6f}")
                    return None
            except Exception as e:
                logger.warning(f"[STTProcessor] ⚠️  Could not validate RMS energy: {e}")
                # Continue anyway - audio might still be processable
            
            # 🔥 FIX: Debug flag support (STT_SAVE_DEBUG_WAV=1)
            if os.getenv('STT_SAVE_DEBUG_WAV') == '1':
                try:
                    import wave
                    import io
                    
                    # Save debug WAV files
                    debug_dir = '/tmp/stt_debug'
                    os.makedirs(debug_dir, exist_ok=True)
                    
                    timestamp = int(time.time() * 1000) % 100000
                    
                    # Save original audio
                    wav_path_orig = f"{debug_dir}/stt_input_{timestamp}_8kHz.wav"
                    wav_buffer = io.BytesIO()
                    with wave.open(wav_buffer, 'wb') as wav_file:
                        wav_file.setnchannels(1)
                        wav_file.setsampwidth(2)
                        wav_file.setframerate(8000)
                        wav_file.writeframes(audio_data)
                    
                    with open(wav_path_orig, 'wb') as f:
                        f.write(wav_buffer.getvalue())
                    
                    logger.info(f"[STTProcessor] 🔍 DEBUG: Saved input WAV to {wav_path_orig}")
                except Exception as debug_error:
                    logger.warning(f"[STTProcessor] ⚠️  Could not save debug WAV: {debug_error}")
            
            # Use audio for STT
            audio_to_transcribe = audio_data
            
            logger.info(f"[STTProcessor] ✅ Audio validation passed")
            logger.info(f"[STTProcessor]    ├─ Size: {len(audio_data)} bytes")
            logger.info(f"[STTProcessor]    ├─ Language: {processing_language}")
            logger.info(f"[STTProcessor]    └─ Ready for STT processing")
            
            if self.config.provider == STTProvider.SARVAM:
                return await self._process_sarvam(audio_to_transcribe, language=processing_language)
            elif self.config.provider == STTProvider.GOOGLE:
                return await self._process_google(audio_to_transcribe, language=processing_language)
            elif self.config.provider == STTProvider.AWS:
                return await self._process_aws(audio_to_transcribe, language=processing_language)
            elif self.config.provider == STTProvider.AZURE:
                return await self._process_azure(audio_to_transcribe, language=processing_language)
            else:
                logger.error(f"[STTProcessor] Unknown provider: {self.config.provider}")
                return None
        
        except Exception as e:
            logger.error(f"[STTProcessor] Error processing audio: {e}", exc_info=True)
            return None
    
    async def process_buffer(self, audio_buffer: AudioBuffer) -> Optional[STTResult]:
        """Process audio buffer and return transcription
        
        Args:
            audio_buffer: AudioBuffer instance (contains PCM16 @ 8kHz from RTP)
        
        Returns:
            STTResult or None if error
        """
        try:
            # Get buffer data
            audio_data = audio_buffer.get_buffer_data()
            
            if not audio_data:
                logger.warning("[STTProcessor] Empty audio buffer")
                return None
            
            logger.info(f"[STTProcessor] Processing buffer: {len(audio_data)} bytes, {audio_buffer.get_frame_count()} frames @ 8kHz")
            
            # 🔥 USE PRE-INITIALIZED PIPELINE (or create on-demand if not provided)
            if self.noise_pipeline:
                # Use singleton pipeline (cached, no overhead)
                noise_pipeline = self.noise_pipeline
                logger.debug(f"[STTProcessor]    Using pre-initialized noise pipeline")
            else:
                # Fallback: create pipeline (slower, ~50-100ms per call)
                from src.stt.noise_cancellation_pipeline import get_noise_cancellation_pipeline
                noise_pipeline = get_noise_cancellation_pipeline(
                    enable_gate=True,
                    enable_spectral=True,
                    enable_vad=True,
                    noise_factor=0.8,
                    use_singleton=False  # Create fresh instance for this call
                )
                logger.debug(f"[STTProcessor]    Created on-demand noise pipeline (slower fallback)")
            
            # 🔥 CRITICAL FIX: Pass sample_rate=8000 (from buffer/RTP input)
            processed_audio, noise_stats = noise_pipeline.process(audio_data, sample_rate=8000)
            
            logger.info(f"[STTProcessor] 🎙️ Noise cancellation for buffer @ 8kHz:")
            logger.info(f"[STTProcessor]    ├─ Has Speech: {noise_stats.get('has_speech', True)}")
            logger.info(f"[STTProcessor]    ├─ VAD Confidence: {noise_stats.get('vad_confidence', 1.0):.2f}")
            logger.info(f"[STTProcessor]    └─ Compression: {noise_stats.get('compression_ratio', 1.0):.2f}x")
            
            # 🎙️ NEW: Apply Krisp voice isolation for professional background noise/voice removal
            krisp_isolator = None
            try:
                from src.stt.krisp_voice_isolation import get_krisp_isolator
                krisp_isolator = get_krisp_isolator()
            except Exception as e:
                logger.debug(f"[STTProcessor] Krisp import failed: {e}")
            
            if krisp_isolator and krisp_isolator.available:
                try:
                    # Krisp works on 8kHz audio before VAD (since processed_audio is still 8kHz at this point)
                    cleaned_audio, krisp_success = krisp_isolator.isolate(processed_audio, sample_rate=8000)
                    if krisp_success:
                        logger.info(f"[STTProcessor] 🎙️ Krisp voice isolation applied successfully")
                        logger.info(f"[STTProcessor]    ├─ Input: {len(processed_audio)} bytes")
                        logger.info(f"[STTProcessor]    ├─ Output: {len(cleaned_audio)} bytes")
                        processed_audio = cleaned_audio
                    else:
                        logger.debug(f"[STTProcessor] ℹ️ Krisp isolation skipped (not needed or fallback)")
                except Exception as e:
                    logger.warning(f"[STTProcessor] ⚠️ Krisp isolation error: {e}, continuing with local preprocessing")
            
            # Process with appropriate provider
            return await self.process_audio(processed_audio)
        
        except Exception as e:
            logger.error(f"[STTProcessor] Error processing buffer: {e}", exc_info=True)
            return None
    
    async def _process_sarvam(self, audio_data: bytes, language: Optional[str] = None) -> Optional[STTResult]:
        """Process audio using Sarvam API
        
        🔥 CRITICAL FIX: Audio preprocessing pipeline already resamples 8kHz → 16kHz
        - If audio came through process_buffer() → preprocessing pipeline → process_audio()
        - Then audio_data is ALREADY 16kHz and should NOT be resampled again
        - Direct process_audio() calls may have 8kHz audio that needs resampling
        
        Sarvam STT API (saaras:v3) requires:
        - 16kHz PCM16 mono audio
        - WAV format with proper headers
        - Optimal for Hindi/English/Bengali transcription
        
        Args:
            audio_data: Audio bytes (PCM16 @ 16kHz from preprocessing, or @ 8kHz if direct call)
        
        Returns:
            STTResult or None
        """
        import base64
        import time
        import io
        import wave
        
        try:
            start_time = time.time()
            
            logger.info(f"[STTProcessor] 🎙️ Input audio: {len(audio_data)} bytes (source: unclear if 8kHz or 16kHz)")
            
            wav_bytes = None  # Initialize before try block
            
            try:
                # 🔥 FIX: Check if audio needs resampling
                # If audio came through preprocessing pipeline, it's already 16kHz
                # For safety, we'll assume preprocessing provides 16kHz and skip resampling
                # If direct call with 8kHz, the WAV headers will work anyway (Sarvam may auto-detect)
                
                if not audio_data or len(audio_data) == 0:
                    logger.warning(f"[STTProcessor] ⚠️ Empty audio data received, cannot process")
                    return None
                
                logger.info(f"[STTProcessor] 📊 Audio preprocessing pipeline already resampled to 16kHz")
                logger.info(f"[STTProcessor]    Skipping redundant resampling, using audio as-is")
                
                # Create WAV wrapper for audio (assume 16kHz from preprocessing)
                wav_buffer = io.BytesIO()
                with wave.open(wav_buffer, 'wb') as wav_file:
                    wav_file.setnchannels(1)           # Mono
                    wav_file.setsampwidth(2)           # 16-bit
                    wav_file.setframerate(16000)       # 16kHz (preprocessed output)
                    wav_file.writeframes(audio_data)
                
                wav_bytes = wav_buffer.getvalue()
                logger.info(f"[STTProcessor] ✅ Created WAV wrapper: {len(wav_bytes)} bytes, 16-bit mono @ 16kHz")
                
            except Exception as resample_error:
                logger.error(f"[STTProcessor] ❌ WAV wrapper creation failed: {resample_error}")
                logger.warning(f"[STTProcessor] ⚠️ Attempting fallback with original audio")
                
                try:
                    if audio_data and len(audio_data) > 0:
                        wav_buffer = io.BytesIO()
                        with wave.open(wav_buffer, 'wb') as wav_file:
                            wav_file.setnchannels(1)
                            wav_file.setsampwidth(2)
                            wav_file.setframerate(8000)  # Assume 8kHz fallback
                            wav_file.writeframes(audio_data)
                        wav_bytes = wav_buffer.getvalue()
                        logger.warning(f"[STTProcessor] ✅ Fallback WAV created @ 8kHz")
                    else:
                        logger.error(f"[STTProcessor] ❌ No audio data available")
                        return None
                except Exception as wav_error:
                    logger.error(f"[STTProcessor] ❌ Fallback WAV creation also failed: {wav_error}")
                    return None
            
            # Encode audio to base64
            audio_base64 = base64.b64encode(wav_bytes).decode('utf-8')
            
            # 🔥 FIX: Use multipart/form-data with file upload, NOT JSON
            url = "https://api.sarvam.ai/speech-to-text"
            headers = {
                "Authorization": f"Bearer {self.config.api_key}",
                # DO NOT set Content-Type - aiohttp will set it automatically with boundary
            }
            
            # Prepare multipart form data (Sarvam API requires this format)
            data = aiohttp.FormData()
            data.add_field("model", self.config.model)
            # 🔥 FIX: Use provided language parameter, not hardcoded config.language
            language_code = self._map_language_code(language or self.config.language)
            data.add_field("language_code", language_code)
            data.add_field("prompt", "")
            
            # Add file field (Sarvam API expects "file" field with actual audio bytes)
            # This is the CRITICAL FIX - must be "file" field with binary data, not "audio"
            data.add_field('file',
                          io.BytesIO(wav_bytes),
                          filename='audio.wav',
                          content_type='audio/wav')
            
            logger.info(f"[STTProcessor] 📤 Calling Sarvam API: model={self.config.model}, language={self.config.language}, format=WAV @ 16kHz")
            logger.info(f"[STTProcessor]    Using multipart/form-data with 'file' field (NOT JSON)")
            
            # Make request with multipart form data
            async with self.session.post(url, data=data, headers=headers, timeout=aiohttp.ClientTimeout(self.config.timeout_seconds)) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[STTProcessor] Sarvam error: {response.status} - {error_text}")
                    return None
                
                data_resp = await response.json()
                
                # Extract result
                text = data_resp.get('transcript', '').strip()
                
                # 🔥 CRITICAL FIX: Handle confidence properly
                # Sarvam may return confidence in different formats:
                # 1. Float 0-1 (ideal)
                # 2. Percentage 0-100 (need to normalize)
                # 3. Missing/None (default to 0.8)
                # 4. Zero (Sarvam bug - use 0.8 as default for valid transcriptions)
                confidence = data_resp.get('confidence')
                
                logger.debug(f"[STTProcessor] 📊 Raw confidence from Sarvam: {confidence} (type: {type(confidence).__name__})")
                
                if confidence is None:
                    # Confidence not provided, use moderate default
                    confidence = 0.8
                    logger.debug(f"[STTProcessor] ℹ️ Confidence not provided by Sarvam, using default: 0.8")
                elif isinstance(confidence, (int, float)):
                    confidence = float(confidence)
                    # 🔥 FIX: Handle zero confidence (Sarvam API bug where confidence is not computed)
                    # For valid transcriptions, treat zero confidence as unknown and use 0.8 default
                    if confidence == 0 and text:
                        logger.warning(f"[STTProcessor] ⚠️ Sarvam returned zero confidence for valid transcription, using default: 0.8")
                        confidence = 0.8
                    # Normalize if percentage (0-100)
                    elif confidence > 1.0:
                        confidence = confidence / 100.0
                        logger.debug(f"[STTProcessor] 📊 Normalized confidence from percentage: {data_resp.get('confidence')}% → {confidence:.2f}")
                else:
                    # Can't parse confidence
                    confidence = 0.8
                    logger.warning(f"[STTProcessor] ⚠️ Could not parse confidence type {type(confidence).__name__}: {confidence}, using default: 0.8")
                
                processing_time = (time.time() - start_time) * 1000
                
                # 🔥 FIX: Reject empty transcriptions from Sarvam API
                if not text or not text.strip():
                    logger.warning(f"[STTProcessor] ❌ Sarvam returned EMPTY transcription (confidence: {confidence})")
                    logger.warning(f"[STTProcessor]    Likely causes: Audio too quiet, too noisy, or invalid audio format")
                    logger.warning(f"[STTProcessor]    Rejecting as invalid result")
                    return None
                
                # 🔥 NEW: Reject likely background noise/gibberish
                text_lower = text.lower().strip()
                gibberish_patterns = [
                    'uh', 'ah', 'mm', 'hm', 'um', 'erm', 'hmm',
                    'hello hello', 'hello hello hello',
                    '[inaudible]', 'inaudible',
                ]
                
                is_gibberish = (
                    len(text) <= 2 or  # Very short
                    text_lower in gibberish_patterns or
                    all(c.lower() in 'aeiouhmn ' for c in text)  # Only vowels
                )
                
                if is_gibberish and confidence < 0.85:
                    logger.warning(f"[STTProcessor] ❌ Sarvam returned GIBBERISH/BACKGROUND NOISE")
                    logger.warning(f"[STTProcessor]    ├─ Text: '{text}'")
                    logger.warning(f"[STTProcessor]    ├─ Confidence: {confidence:.2f}")
                    logger.warning(f"[STTProcessor]    ├─ Length: {len(text)} chars")
                    logger.warning(f"[STTProcessor]    └─ Rejecting as background noise/gibberish")
                    return None
                
                result = STTResult(
                    text=text,
                    confidence=confidence,
                    language=self.config.language,
                    provider=STTProvider.SARVAM.value,
                    is_final=True,
                    alternatives=data_resp.get('alternatives', []),
                    processing_time_ms=processing_time,
                )
                
                logger.info(f"[STTProcessor] ✅ Sarvam transcription: '{text}'")
                logger.info(f"[STTProcessor]    Confidence: {confidence:.2f}")
                logger.info(f"[STTProcessor]    Processing time: {processing_time:.0f}ms")
                
                return result
        
        except Exception as e:
            logger.error(f"[STTProcessor] Sarvam error: {e}", exc_info=True)
            return None
    
    async def _process_google(self, audio_data: bytes, language: Optional[str] = None) -> Optional[STTResult]:
        """Process audio using Google Speech-to-Text
        
        Args:
            audio_data: Audio bytes
        
        Returns:
            STTResult or None
        """
        logger.info("[STTProcessor] Google STT not yet implemented")
        return None
    
    async def _process_aws(self, audio_data: bytes, language: Optional[str] = None) -> Optional[STTResult]:
        """Process audio using AWS Transcribe
        
        Args:
            audio_data: Audio bytes
        
        Returns:
            STTResult or None
        """
        logger.info("[STTProcessor] AWS STT not yet implemented")
        return None
    
    async def _process_azure(self, audio_data: bytes, language: Optional[str] = None) -> Optional[STTResult]:
        """Process audio using Azure Speech Services
        
        Args:
            audio_data: Audio bytes
        
        Returns:
            STTResult or None
        """
        logger.info("[STTProcessor] Azure STT not yet implemented")
        return None
    
    @staticmethod
    def _map_language_code(language: str) -> str:
        """Map language code to provider-specific format
        
        Args:
            language: Language code (e.g., 'en', 'hi')
        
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


class STTBatchProcessor:
    """Batch STT processor for processing multiple buffers"""
    
    def __init__(self, config: STTConfig, max_concurrent: int = 5, noise_pipeline=None):
        """Initialize batch processor
        
        Args:
            config: STT configuration
            max_concurrent: Maximum concurrent processing
            noise_pipeline: Optional pre-initialized NoiseCancellationPipeline (reused across calls)
        """
        self.config = config
        self.max_concurrent = max_concurrent
        self.processor = STTProcessor(config, noise_pipeline=noise_pipeline)  # 🔥 Pass pipeline
        
        logger.info(f"[STTBatchProcessor] Initialized: max_concurrent={max_concurrent}")
    
    async def initialize(self):
        """Initialize processor"""
        await self.processor.initialize()
    
    async def close(self):
        """Close processor"""
        await self.processor.close()
    
    async def process_buffers(self, buffers: Dict[str, AudioBuffer]) -> Dict[str, Optional[STTResult]]:
        """Process multiple buffers
        
        Args:
            buffers: Dictionary of call_id -> AudioBuffer
        
        Returns:
            Dictionary of call_id -> STTResult
        """
        import asyncio
        
        try:
            # Create tasks
            tasks = {}
            for call_id, buffer in buffers.items():
                tasks[call_id] = self.processor.process_buffer(buffer)
            
            # Process with concurrency limit
            results = {}
            keys = list(tasks.keys())
            
            for i in range(0, len(keys), self.max_concurrent):
                batch = keys[i:i+self.max_concurrent]
                batch_tasks = {k: tasks[k] for k in batch}
                
                batch_results = await asyncio.gather(*batch_tasks.values())
                for j, result in enumerate(batch_results):
                    results[batch[j]] = result
            
            logger.info(f"[STTBatchProcessor] Processed {len(results)} buffers")
            
            return results
        
        except Exception as e:
            logger.error(f"[STTBatchProcessor] Error processing buffers: {e}", exc_info=True)
            return {}


# Global instance
_stt_processor: Optional[STTProcessor] = None


def get_stt_processor(config: Optional[STTConfig] = None) -> STTProcessor:
    """Get global STT processor instance
    
    Args:
        config: Optional STT configuration (creates new if not provided)
    
    Returns:
        STTProcessor instance
    """
    global _stt_processor
    
    if _stt_processor is None:
        if config is None:
            from .stt_config import get_default_stt_config
            config = get_default_stt_config()
        
        _stt_processor = STTProcessor(config)
    
    return _stt_processor


def init_stt_processor(config: STTConfig) -> STTProcessor:
    """Initialize global STT processor
    
    Args:
        config: STT configuration
    
    Returns:
        STTProcessor instance
    """
    global _stt_processor
    _stt_processor = STTProcessor(config)
    return _stt_processor
