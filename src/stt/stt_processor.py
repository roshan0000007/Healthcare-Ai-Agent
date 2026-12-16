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
    
    async def process_audio(self, audio_data: bytes) -> Optional[STTResult]:
        """Process audio and return transcription
        
        Args:
            audio_data: Audio bytes to process (PCM16 @ 8kHz from RTP decoder)
        
        Returns:
            STTResult or None if error
        """
        try:
            await self.initialize()
            
            # 🔥 AUDIO PREPROCESSING: Filter silence, noise, boost medical terms
            logger.info(f"[STTProcessor] 📢 Original audio: {len(audio_data)} bytes @ 8kHz (from RTP)")
            
            try:
                from .stt_audio_filter import AudioFilter
                import numpy as np
                
                # Convert bytes to numpy array (PCM16)
                audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                
                # Preprocess audio (remove silence, noise, normalize)
                logger.info("[STTProcessor] 🔧 Running audio preprocessing pipeline...")
                preprocessed_audio = AudioFilter.preprocess_for_stt(audio_array, sr=8000)
                
                # Convert back to bytes
                audio_data = (preprocessed_audio * 32768).astype(np.int16).tobytes()
                logger.info(f"[STTProcessor] ✅ Audio preprocessed: {len(audio_data)} bytes (cleaned audio)")
                
            except Exception as e:
                logger.warning(f"[STTProcessor] ⚠️ Audio preprocessing failed: {e}, continuing with original audio")
            
            # 🔥 NOISE CANCELLATION: Additional filtering via noise pipeline
            logger.info(f"[STTProcessor] 📢 Processing audio for STT...")
            if self.noise_pipeline:
                # Use singleton pipeline (cached, no overhead)
                noise_pipeline = self.noise_pipeline
                logger.debug(f"[STTProcessor]    Using pre-initialized noise pipeline")
            else:
                # Fallback: create pipeline (slower, ~50-100ms per call)
                from src.stt.noise_cancellation import get_noise_cancellation_pipeline
                noise_pipeline = get_noise_cancellation_pipeline(
                    enable_gate=True,
                    enable_spectral=True,
                    enable_vad=True,
                    noise_factor=0.8
                )
                logger.debug(f"[STTProcessor]    Created on-demand noise pipeline (slower fallback)")
            
            # 🔥 CRITICAL FIX: Pass sample_rate=8000 (from RTP input)
            processed_audio, noise_stats = noise_pipeline.process(audio_data, sample_rate=8000)
            
            logger.info(f"[STTProcessor] ✅ Noise cancellation applied @ 8kHz:")
            logger.info(f"[STTProcessor]    ├─ Has Speech: {noise_stats.get('has_speech', True)}")
            logger.info(f"[STTProcessor]    ├─ VAD Confidence: {noise_stats.get('vad_confidence', 1.0):.2f}")
            logger.info(f"[STTProcessor]    ├─ Original Size: {noise_stats.get('original_size', 0)} bytes")
            logger.info(f"[STTProcessor]    └─ Processed Size: {noise_stats.get('processed_size', 0)} bytes")
            
            # Check if speech was detected
            if not noise_stats.get('has_speech', True):
                logger.warning(f"[STTProcessor] ⚠️ No speech detected in audio (VAD confidence: {noise_stats.get('vad_confidence', 0):.2f})")
                # Still try to process - VAD may be conservative
            
            # 🔥 FIX #7: Lower VAD threshold - preprocessing destroys audio structure, reducing apparent confidence
            # After aggressive filtering (87% removal), legitimate speech may show low confidence
            vad_confidence = noise_stats.get('vad_confidence', 1.0)
            audio_size_before = noise_stats.get('original_size', 0)
            audio_size_after = noise_stats.get('processed_size', 0)
            
            # Calculate compression ratio to detect over-aggressive preprocessing
            if audio_size_before > 0:
                compression_ratio = audio_size_after / audio_size_before
            else:
                compression_ratio = 1.0
            
            # 🔥 ADAPTIVE THRESHOLD: Lower if aggressive preprocessing detected
            if compression_ratio < 0.2:  # Over 80% removed = too aggressive
                VAD_CONFIDENCE_THRESHOLD = 0.05  # Very lenient - preprocessing already removed noise
                logger.warning(f"[STTProcessor] ⚠️ Aggressive preprocessing detected ({compression_ratio:.1%} remaining)")
                logger.warning(f"[STTProcessor]    Lowering VAD threshold to {VAD_CONFIDENCE_THRESHOLD:.2f} to recover caller speech")
            elif compression_ratio < 0.5:  # 50-80% removed
                VAD_CONFIDENCE_THRESHOLD = 0.1
                logger.info(f"[STTProcessor] 📊 Moderate preprocessing ({compression_ratio:.1%} remaining)")
            else:
                VAD_CONFIDENCE_THRESHOLD = 0.2  # Normal case
            
            logger.info(f"[STTProcessor]    ├─ VAD confidence: {vad_confidence:.2f}")
            logger.info(f"[STTProcessor]    ├─ Compression ratio: {compression_ratio:.1%}")
            logger.info(f"[STTProcessor]    └─ Threshold: {VAD_CONFIDENCE_THRESHOLD:.2f}")
            
            if vad_confidence < VAD_CONFIDENCE_THRESHOLD:
                logger.warning(f"[STTProcessor] ⚠️ VAD confidence too low: {vad_confidence:.2f} < {VAD_CONFIDENCE_THRESHOLD:.2f}")
                # 🔥 FIX: If audio size is non-zero, still try STT (audio may have speech despite low confidence)
                if audio_size_after > 0:
                    logger.info(f"[STTProcessor]    ℹ️ Audio still present ({audio_size_after} bytes), attempting STT anyway")
                else:
                    logger.warning(f"[STTProcessor]    Skipping STT - no audio data remaining")
                    return None
            else:
                logger.info(f"[STTProcessor]    ✅ VAD confidence acceptable: {vad_confidence:.2f} ≥ {VAD_CONFIDENCE_THRESHOLD:.2f}")
            
            # Use processed audio for transcription
            audio_to_transcribe = processed_audio
            
            if self.config.provider == STTProvider.SARVAM:
                return await self._process_sarvam(audio_to_transcribe)
            elif self.config.provider == STTProvider.GOOGLE:
                return await self._process_google(audio_to_transcribe)
            elif self.config.provider == STTProvider.AWS:
                return await self._process_aws(audio_to_transcribe)
            elif self.config.provider == STTProvider.AZURE:
                return await self._process_azure(audio_to_transcribe)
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
                from src.stt.noise_cancellation import get_noise_cancellation_pipeline
                noise_pipeline = get_noise_cancellation_pipeline(
                    enable_gate=True,
                    enable_spectral=True,
                    enable_vad=True,
                    noise_factor=0.8
                )
                logger.debug(f"[STTProcessor]    Created on-demand noise pipeline (slower fallback)")
            
            # 🔥 CRITICAL FIX: Pass sample_rate=8000 (from buffer/RTP input)
            processed_audio, noise_stats = noise_pipeline.process(audio_data, sample_rate=8000)
            
            logger.info(f"[STTProcessor] 🎙️ Noise cancellation for buffer @ 8kHz:")
            logger.info(f"[STTProcessor]    ├─ Has Speech: {noise_stats.get('has_speech', True)}")
            logger.info(f"[STTProcessor]    ├─ VAD Confidence: {noise_stats.get('vad_confidence', 1.0):.2f}")
            logger.info(f"[STTProcessor]    └─ Compression: {noise_stats.get('compression_ratio', 1.0):.2f}x")
            
            # Process with appropriate provider
            return await self.process_audio(processed_audio)
        
        except Exception as e:
            logger.error(f"[STTProcessor] Error processing buffer: {e}", exc_info=True)
            return None
    
    async def _process_sarvam(self, audio_data: bytes) -> Optional[STTResult]:
        """Process audio using Sarvam API
        
        🔥 CRITICAL FIX: Resample PCM16 @ 8kHz → PCM16 @ 16kHz before Sarvam API
        - Sarvam STT API requires 16kHz input for optimal accuracy
        - Input comes from RTP as 8kHz (from µ-law decoded + noise filtered)
        - Resampling to 16kHz improves transcription accuracy significantly
        
        Args:
            audio_data: Audio bytes (PCM16 @ 8kHz from noise pipeline)
        
        Returns:
            STTResult or None
        """
        import base64
        import time
        import io
        import wave
        
        try:
            start_time = time.time()
            
            # 🔥 CRITICAL: Resample 8kHz → 16kHz for Sarvam API
            logger.info(f"[STTProcessor] 🎙️ Input audio: {len(audio_data)} bytes @ 8kHz")
            
            wav_bytes = None  # 🔥 FIX: Initialize wav_bytes before try block
            
            try:
                import audioop
                
                # 🔥 FIX: Check if audio_data is empty before resampling
                if not audio_data or len(audio_data) == 0:
                    logger.warning(f"[STTProcessor] ⚠️ Empty audio data received, cannot resample")
                    # Use empty audio data as fallback
                    wav_bytes = None
                else:
                    # Resample 8000 Hz → 16000 Hz
                    logger.info(f"[STTProcessor] 📊 Resampling 8kHz → 16kHz for Sarvam API (input: {len(audio_data)} bytes)")
                    
                    # 🔥 FIX: Handle division by zero in resampling ratio calculation
                    resampled_audio, _ = audioop.ratecv(audio_data, 2, 1, 8000, 16000, None)
                    
                    if resampled_audio and len(resampled_audio) > 0:
                        logger.info(f"[STTProcessor] ✅ Resampled: {len(audio_data)} bytes @ 8kHz → {len(resampled_audio)} bytes @ 16kHz")
                        
                        resample_ratio = len(resampled_audio) / len(audio_data) if len(audio_data) > 0 else 0
                        logger.info(f"[STTProcessor]    Resampling ratio: {resample_ratio:.2f}x (expected ~2.0x)")
                        
                        # 🔥 FIX #7: Validate resampling ratio is sane
                        # 16kHz has 2x the samples of 8kHz, so ratio should be ~2.0
                        # Allow ±10% tolerance (1.8x to 2.2x)
                        if resample_ratio < 1.8 or resample_ratio > 2.2:
                            logger.warning(f"[STTProcessor] ⚠️  Unexpected resampling ratio: {resample_ratio:.2f}x (expected ~2.0x)")
                            if resample_ratio < 0.5:
                                logger.error(f"[STTProcessor] ❌ Resampling failed catastrophically: {resample_ratio:.2f}x ratio suggests audio loss")
                                wav_bytes = None
                            else:
                                logger.info(f"[STTProcessor]    Proceeding despite ratio anomaly (may indicate slight sample loss/gain)")
                                # Create WAV wrapper for Sarvam API
                                wav_buffer = io.BytesIO()
                                with wave.open(wav_buffer, 'wb') as wav_file:
                                    wav_file.setnchannels(1)           # Mono
                                    wav_file.setsampwidth(2)           # 16-bit
                                    wav_file.setframerate(16000)       # 16kHz
                                    wav_file.writeframes(resampled_audio)
                                
                                wav_bytes = wav_buffer.getvalue()
                                logger.info(f"[STTProcessor] ✅ Created WAV wrapper: {len(wav_bytes)} bytes")
                        else:
                            logger.info(f"[STTProcessor]    ✅ Resampling ratio within acceptable range")
                            # Create WAV wrapper for Sarvam API
                            wav_buffer = io.BytesIO()
                            with wave.open(wav_buffer, 'wb') as wav_file:
                                wav_file.setnchannels(1)           # Mono
                                wav_file.setsampwidth(2)           # 16-bit
                                wav_file.setframerate(16000)       # 16kHz
                                wav_file.writeframes(resampled_audio)
                            
                            wav_bytes = wav_buffer.getvalue()
                            logger.info(f"[STTProcessor] ✅ Created WAV wrapper: {len(wav_bytes)} bytes")
                            logger.info(f"[STTProcessor]    Format: WAV, 16-bit mono @ 16kHz")
                    else:
                        logger.error(f"[STTProcessor] ❌ Resampling returned empty audio")
                        wav_bytes = None
                
            except Exception as resample_error:
                logger.error(f"[STTProcessor] ❌ Resampling failed: {resample_error}")
                logger.warning(f"[STTProcessor] ⚠️ Falling back to original 8kHz audio")
                wav_bytes = None
            
            # 🔥 FIX: Use wav_bytes if available, otherwise create WAV from original audio
            if wav_bytes is None:
                logger.warning(f"[STTProcessor] ⚠️ Creating WAV from original 8kHz audio as fallback")
                try:
                    if audio_data and len(audio_data) > 0:
                        wav_buffer = io.BytesIO()
                        with wave.open(wav_buffer, 'wb') as wav_file:
                            wav_file.setnchannels(1)           # Mono
                            wav_file.setsampwidth(2)           # 16-bit
                            wav_file.setframerate(8000)        # 8kHz (original)
                            wav_file.writeframes(audio_data)
                        
                        wav_bytes = wav_buffer.getvalue()
                        logger.info(f"[STTProcessor] ✅ Created WAV wrapper from original audio: {len(wav_bytes)} bytes @ 8kHz")
                    else:
                        logger.error(f"[STTProcessor] ❌ No audio data available, cannot create WAV")
                        return None
                except Exception as wav_error:
                    logger.error(f"[STTProcessor] ❌ Failed to create WAV wrapper: {wav_error}")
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
            data.add_field("language_code", self._map_language_code(self.config.language))
            data.add_field("prompt", "")
            
            # Add file field (Sarvam API expects "file" field with actual audio bytes)
            # This is the CRITICAL FIX - must be "file" field with binary data, not "audio"
            data.add_field('file',
                          io.BytesIO(wav_bytes),
                          filename='audio.wav',
                          content_type='audio/wav')
            
            logger.info(f"[STTProcessor] 📤 Calling Sarvam API: model={self.config.model}, language={self.config.language}, format=WAV")
            logger.info(f"[STTProcessor]    Using multipart/form-data with 'file' field (NOT JSON)")
            
            # Make request with multipart form data
            async with self.session.post(url, data=data, headers=headers, timeout=aiohttp.ClientTimeout(self.config.timeout_seconds)) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[STTProcessor] Sarvam error: {response.status} - {error_text}")
                    return None
                
                data = await response.json()
                
                # Extract result
                text = data.get('transcript', '').strip()
                
                # 🔥 CRITICAL FIX: Handle confidence properly
                # Sarvam may return confidence in different formats:
                # 1. Float 0-1 (ideal)
                # 2. Percentage 0-100 (need to normalize)
                # 3. Missing/None (default to 0.5)
                # 4. Zero (Sarvam bug - use 0.8 as default for valid transcriptions)
                confidence = data.get('confidence')
                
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
                        logger.debug(f"[STTProcessor] 📊 Normalized confidence from percentage: {data.get('confidence')}% → {confidence:.2f}")
                else:
                    # Can't parse confidence
                    confidence = 0.8
                    logger.warning(f"[STTProcessor] ⚠️ Could not parse confidence type {type(confidence).__name__}: {confidence}, using default: 0.8")
                
                processing_time = (time.time() - start_time) * 1000
                
                result = STTResult(
                    text=text,
                    confidence=confidence,
                    language=self.config.language,
                    provider=STTProvider.SARVAM.value,
                    is_final=True,
                    alternatives=data.get('alternatives', []),
                    processing_time_ms=processing_time,
                )
                
                logger.info(f"[STTProcessor] ✅ Sarvam transcription: '{text}'")
                logger.info(f"[STTProcessor]    Confidence: {confidence:.2f}")
                logger.info(f"[STTProcessor]    Processing time: {processing_time:.0f}ms")
                
                return result
        
        except Exception as e:
            logger.error(f"[STTProcessor] Sarvam error: {e}", exc_info=True)
            return None
    
    async def _process_google(self, audio_data: bytes) -> Optional[STTResult]:
        """Process audio using Google Speech-to-Text
        
        Args:
            audio_data: Audio bytes
        
        Returns:
            STTResult or None
        """
        logger.info("[STTProcessor] Google STT not yet implemented")
        return None
    
    async def _process_aws(self, audio_data: bytes) -> Optional[STTResult]:
        """Process audio using AWS Transcribe
        
        Args:
            audio_data: Audio bytes
        
        Returns:
            STTResult or None
        """
        logger.info("[STTProcessor] AWS STT not yet implemented")
        return None
    
    async def _process_azure(self, audio_data: bytes) -> Optional[STTResult]:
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
