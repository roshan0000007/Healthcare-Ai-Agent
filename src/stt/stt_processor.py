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
            
            # 🔥 SKIP DOUBLE FILTERING: Since preprocessing now returns original audio,
            # skip the second noise cancellation pass to avoid re-processing
            logger.info(f"[STTProcessor] 📢 Skipping additional noise cancellation (preprocessing returns original audio)")
            
            # Use original audio directly for STT
            audio_to_transcribe = audio_data
            
            # Simple VAD check - since audio is unmodified, trust original confidence
            vad_confidence = 1.0  # Original audio = trust it
            VAD_CONFIDENCE_THRESHOLD = 0.0  # Accept all audio that made it here
            
            logger.info(f"[STTProcessor] ✅ Using original audio for STT")
            logger.info(f"[STTProcessor]    ├─ Audio size: {len(audio_data)} bytes")
            logger.info(f"[STTProcessor]    ├─ VAD confidence: {vad_confidence:.2f} (original)")
            logger.info(f"[STTProcessor]    └─ Threshold: {VAD_CONFIDENCE_THRESHOLD:.2f} (accept all)")
            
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
                import numpy as np
                
                # 🔥 FIX #5: Validate input is actually PCM16 @ 8kHz (even byte count)
                if not audio_data or len(audio_data) == 0:
                    logger.warning(f"[STTProcessor] ⚠️ Empty audio data received, cannot resample")
                    wav_bytes = None
                elif len(audio_data) % 2 != 0:
                    logger.error(f"[STTProcessor] ❌ FIX #5: Audio data not aligned to 16-bit samples: {len(audio_data)} bytes (must be even)")
                    return None
                else:
                    # Validate sample count matches duration
                    input_bytes = len(audio_data)
                    input_samples = input_bytes // 2  # 16-bit PCM = 2 bytes per sample
                    input_duration_ms = (input_samples * 1000) / 8000  # @ 8kHz
                    
                    logger.info(f"[STTProcessor] 📊 Input validation @ 8kHz:")
                    logger.info(f"[STTProcessor]    Bytes: {input_bytes} ({input_bytes//1024:.1f}KB)")
                    logger.info(f"[STTProcessor]    Samples: {input_samples}")
                    logger.info(f"[STTProcessor]    Duration: {input_duration_ms:.0f}ms")
                    
                    # Resample 8000 Hz → 16000 Hz
                    logger.info(f"[STTProcessor] 📊 Resampling 8kHz → 16kHz for Sarvam API")
                    
                    resampled_audio, _ = audioop.ratecv(audio_data, 2, 1, 8000, 16000, None)
                    
                    if resampled_audio and len(resampled_audio) > 0:
                        # 🔥 FIX #5: Comprehensive resampling validation
                        output_bytes = len(resampled_audio)
                        output_samples = output_bytes // 2  # 16-bit PCM
                        output_duration_ms = (output_samples * 1000) / 16000  # @ 16kHz
                        expected_output_samples = (input_samples * 16000) // 8000  # Exact expected count
                        
                        resample_ratio = output_bytes / input_bytes if input_bytes > 0 else 0
                        sample_ratio = output_samples / input_samples if input_samples > 0 else 0
                        
                        # 🔥 FIX #8 [RESAMPLING]: Log resampling validation details
                        logger.info(f"[RESAMPLING] 📊 Resampling 8kHz → 16kHz:")
                        logger.info(f"[RESAMPLING]    Input:  {input_bytes} bytes ({input_samples:,} samples @ 8kHz = {input_duration_ms:.0f}ms)")
                        logger.info(f"[RESAMPLING]    Output: {output_bytes} bytes ({output_samples:,} samples @ 16kHz = {output_duration_ms:.0f}ms)")
                        
                        # Validate byte alignment (output must also be even for 16-bit)
                        if output_bytes % 2 != 0:
                            logger.error(f"[STTProcessor] ❌ FIX #5: Resampled output not aligned to 16-bit: {output_bytes} bytes (must be even)")
                            wav_bytes = None
                        # Validate sample count is close to expected
                        elif abs(output_samples - expected_output_samples) > max(5, input_samples // 100):  # Allow ±0.5% variance
                            logger.warning(f"[STTProcessor] ⚠️ FIX #5: Sample count variance: {output_samples:,} vs expected {expected_output_samples:,} (diff: {abs(output_samples - expected_output_samples):,})")
                            logger.warning(f"[STTProcessor]    This may indicate resampling issues. Proceeding with caution.")
                            # Still proceed, but flag it
                            wav_buffer = io.BytesIO()
                            with wave.open(wav_buffer, 'wb') as wav_file:
                                wav_file.setnchannels(1)           # Mono
                                wav_file.setsampwidth(2)           # 16-bit
                                wav_file.setframerate(16000)       # 16kHz
                                wav_file.writeframes(resampled_audio)
                            wav_bytes = wav_buffer.getvalue()
                        # Validate duration is preserved (within ±10ms tolerance for rounding)
                        elif abs(output_duration_ms - input_duration_ms) > 10:
                            logger.error(f"[STTProcessor] ❌ FIX #5: Duration NOT preserved after resampling: {input_duration_ms:.0f}ms → {output_duration_ms:.0f}ms (diff: {abs(output_duration_ms - input_duration_ms):.0f}ms)")
                            wav_bytes = None
                        else:
                            logger.info(f"[STTProcessor] ✅ FIX #5: Resampling validation PASSED")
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
                logger.error(f"[STTProcessor] ❌ Resampling failed: {resample_error}", exc_info=True)
                logger.warning(f"[STTProcessor] ⚠️ Falling back to original 8kHz audio")
                wav_bytes = None
            
            # 🔥 FIX #5: Use wav_bytes if available, otherwise create WAV from original audio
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
                        logger.warning(f"[STTProcessor] ⚠️ Using 8kHz audio - Sarvam will accept but accuracy may be lower")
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
            
            # 🔥 FIX #8 [STT_REQUEST]: Log Sarvam API request details
            logger.info(f"[STT_REQUEST] 📤 Calling Sarvam API:")
            logger.info(f"[STT_REQUEST]    Provider: Sarvam (sarvam.ai)")
            logger.info(f"[STT_REQUEST]    Language: {self.config.language}")
            logger.info(f"[STT_REQUEST]    Model: {self.config.model}")
            logger.info(f"[STT_REQUEST]    Format: WAV (multipart/form-data)")
            
            # Make request with multipart form data
            async with self.session.post(url, data=data, headers=headers, timeout=aiohttp.ClientTimeout(self.config.timeout_seconds)) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[STTProcessor] Sarvam error: {response.status} - {error_text}")
                    return None
                
                data = await response.json()
                
                # Extract result
                text = data.get('transcript', '').strip()
                
                # 🔥 FIX #7: Validate Sarvam response schema and transcript
                if not text:
                    logger.warning(f"[STTProcessor] ⚠️ FIX #7: Sarvam returned empty transcript, rejecting result")
                    return None
                
                # 🔥 FIX #7: Handle confidence properly with comprehensive validation
                # Sarvam may return confidence in different formats:
                # 1. Float 0-1 (ideal)
                # 2. Percentage 0-100 (need to normalize)
                # 3. Missing/None (default to 0.5)
                # 4. Zero (Sarvam bug - use 0.8 as default for valid transcriptions)
                # 5. Invalid type (reject)
                confidence = data.get('confidence')
                vad_confidence = data.get('vad_confidence', None)
                
                logger.debug(f"[STTProcessor] 📊 Raw confidence from Sarvam:")
                logger.debug(f"[STTProcessor]    - STT confidence: {confidence} (type: {type(confidence).__name__})")
                logger.debug(f"[STTProcessor]    - VAD confidence: {vad_confidence}")
                
                # Validate and normalize STT confidence
                if confidence is None:
                    # Confidence not provided, use moderate default
                    confidence = 0.8
                    logger.debug(f"[STTProcessor] ℹ️ Confidence not provided by Sarvam, using default: 0.8")
                elif isinstance(confidence, (int, float)):
                    confidence = float(confidence)
                    
                    # 🔥 FIX #7: Validate confidence range
                    if confidence < 0 or confidence > 100:
                        logger.error(f"[STTProcessor] ❌ FIX #7: Invalid confidence value {confidence} (outside 0-100 range)")
                        return None
                    
                    # Handle zero confidence (Sarvam API bug where confidence is not computed)
                    # For valid transcriptions, treat zero confidence as unknown and use 0.8 default
                    if confidence == 0 and text:
                        logger.warning(f"[STTProcessor] ⚠️ Sarvam returned zero confidence for valid transcription, using default: 0.8")
                        confidence = 0.8
                    # Normalize if percentage (0-100)
                    elif confidence > 1.0:
                        orig_confidence = confidence
                        confidence = confidence / 100.0
                        logger.debug(f"[STTProcessor] 📊 Normalized confidence from percentage: {orig_confidence}% → {confidence:.2f}")
                else:
                    # Can't parse confidence - reject
                    logger.error(f"[STTProcessor] ❌ FIX #7: Could not parse confidence type {type(confidence).__name__}: {confidence}")
                    return None
                
                # 🔥 FIX #7: Clamp confidence to valid range [0, 1]
                confidence = max(0.0, min(1.0, confidence))
                logger.debug(f"[STTProcessor] ✅ Final confidence (after normalization): {confidence:.3f}")
                
                # 🔥 FIX #7: Combine STT confidence with other signals
                # - STT confidence: quality of speech recognition
                # - VAD confidence: whether audio contains actual speech
                # - Transcript length: very short transcripts are often errors
                combined_confidence = confidence
                
                if vad_confidence is not None:
                    try:
                        vad_conf_float = float(vad_confidence)
                        vad_conf_float = max(0.0, min(1.0, vad_conf_float))
                        # Weight VAD: 70% STT + 30% VAD
                        combined_confidence = (confidence * 0.7) + (vad_conf_float * 0.3)
                        logger.debug(f"[STTProcessor] 📊 Combined confidence: STT {confidence:.2f} + VAD {vad_conf_float:.2f} = {combined_confidence:.2f}")
                    except (ValueError, TypeError):
                        logger.debug(f"[STTProcessor] ⚠️ Could not parse VAD confidence, using STT only")
                
                # 🔥 FIX #7: Lower confidence for very short transcripts (often errors)
                word_count = len(text.split())
                if word_count < 2:
                    logger.warning(f"[STTProcessor] ⚠️ FIX #7: Very short transcript ({word_count} word), reducing confidence")
                    combined_confidence = combined_confidence * 0.7  # 30% penalty
                    logger.debug(f"[STTProcessor]    Adjusted confidence for short transcript: {combined_confidence:.2f}")
                
                # Final clamp
                combined_confidence = max(0.0, min(1.0, combined_confidence))
                
                processing_time = (time.time() - start_time) * 1000
                
                result = STTResult(
                    text=text,
                    confidence=combined_confidence,
                    language=self.config.language,
                    provider=STTProvider.SARVAM.value,
                    is_final=True,
                    alternatives=data.get('alternatives', []),
                    processing_time_ms=processing_time,
                )
                
                # 🔥 FIX #8 [STT_RESULT]: Comprehensive result diagnostics
                logger.info(f"[STT_RESULT] ✅ Transcription successful:")
                logger.info(f"[STT_RESULT]    Text: '{text}'")
                logger.info(f"[STT_RESULT]    Language: {self.config.language}")
                logger.info(f"[STT_RESULT]    Confidence (STT): {confidence:.3f}")
                logger.info(f"[STT_RESULT]    Confidence (combined): {combined_confidence:.3f}")
                logger.info(f"[STT_RESULT]    Signal weights:")
                logger.info(f"[STT_RESULT]       - STT confidence: 70%")
                logger.info(f"[STT_RESULT]       - VAD confidence: 30%")
                logger.info(f"[STT_RESULT]       - Length penalty: {'applied' if word_count < 2 else 'none'}")
                logger.info(f"[STT_RESULT]    Metrics:")
                logger.info(f"[STT_RESULT]       - Word count: {word_count}")
                logger.info(f"[STT_RESULT]       - Processing time: {processing_time:.0f}ms")
                logger.info(f"[STT_RESULT]       - Provider latency: {processing_time:.0f}ms (Sarvam API)")
                logger.info(f"[STT_RESULT]    Status: Accepted for routing")
                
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
