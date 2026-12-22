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
            
            # 🔥 FIX: Pre-STT Audio Validation - REDUCED THRESHOLDS
            # 1. Check minimum duration (at least 300ms = 2400 bytes @ 8kHz PCM16)
            #    Was 400ms (3200 bytes) → rejected "Yes", "No", names like "Deepak"
            #    Now 300ms (2400 bytes) → allows single-word responses
            #    Now 250ms (2000 bytes) → captures more natural caller speech
            MIN_AUDIO_BYTES = 2000  # 250ms @ 8kHz PCM16 (2 bytes/sample) - reduced for natural responses
            MIN_RMS_THRESHOLD = 0.001  # Allow quiet/distant speakers - reduced from 0.002
            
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
            
            # 🔥 PHASE 1: KRISP AI VOICE ISOLATION (PRIMARY FILTER - RUNS FIRST)
            # Krisp removes background noise and secondary voices BEFORE local preprocessing
            # This is CRITICAL for healthcare: removes doctors/nurses in background, office noise, traffic, etc.
            krisp_isolator = None
            krisp_applied = False
            try:
                from src.stt.krisp_voice_isolation import get_krisp_isolator
                krisp_isolator = get_krisp_isolator()
            except Exception as e:
                logger.debug(f"[STTProcessor] Krisp import failed: {e}")
            
            if krisp_isolator and krisp_isolator.available:
                try:
                    # 🔥 CRITICAL: Force Krisp processing even if event loop running
                    # Pass force_process=True to bypass async constraints
                    cleaned_audio, krisp_success = krisp_isolator.isolate(audio_data, sample_rate=8000, force_process=True)
                    if krisp_success and len(cleaned_audio) > 0:
                        logger.info(f"[STTProcessor] 🎙️ KRISP VOICE ISOLATION APPLIED (Primary Filter)")
                        logger.info(f"[STTProcessor]    ├─ Background noise removed: maximum aggression")
                        logger.info(f"[STTProcessor]    ├─ Secondary voices removed: maximum aggression")
                        logger.info(f"[STTProcessor]    ├─ Quality mode: best")
                        logger.info(f"[STTProcessor]    ├─ Input audio: {len(audio_data)} bytes")
                        logger.info(f"[STTProcessor]    ├─ Output audio: {len(cleaned_audio)} bytes")
                        logger.info(f"[STTProcessor]    └─ Compression ratio: {len(audio_data) / len(cleaned_audio) if len(cleaned_audio) > 0 else 1:.2f}x")
                        audio_data = cleaned_audio  # Use Krisp-cleaned audio as input to noise pipeline
                        krisp_applied = True
                    else:
                        logger.warning(f"[STTProcessor] ⚠️ Krisp returned empty or unsuccessful result")
                        logger.warning(f"[STTProcessor]    └─ Continuing with local preprocessing only")
                except Exception as e:
                    logger.warning(f"[STTProcessor] ⚠️ Krisp isolation error: {e}")
                    logger.warning(f"[STTProcessor]    └─ Continuing with local preprocessing only")
            else:
                logger.warning(f"[STTProcessor] ⚠️ Krisp not available/configured")
                logger.warning(f"[STTProcessor]    └─ Using local noise cancellation only (reduced accuracy)")
            
            if not krisp_applied:
                logger.warning(f"[STTProcessor] ❌ KRISP NOT APPLIED - Using fallback noise cancellation")
                logger.warning(f"[STTProcessor]    ├─ This may result in lower transcription accuracy")
                logger.warning(f"[STTProcessor]    └─ Ensure KRISP_ENABLED=true and valid API key in .env")
            
            # 🔥 PHASE 2: LOCAL NOISE CANCELLATION (SECONDARY FILTER - AFTER KRISP)
            # Apply local preprocessing after Krisp for additional refinement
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
            
            logger.info(f"[STTProcessor] 🎙️ Local noise cancellation for buffer @ 8kHz:")
            logger.info(f"[STTProcessor]    ├─ Has Speech: {noise_stats.get('has_speech', True)}")
            logger.info(f"[STTProcessor]    ├─ VAD Confidence: {noise_stats.get('vad_confidence', 1.0):.2f}")
            logger.info(f"[STTProcessor]    └─ Compression: {noise_stats.get('compression_ratio', 1.0):.2f}x")
            
            # NOTE: Krisp is called in PHASE 1 above (before this local pipeline)
            # No need to call Krisp again here
            
            # Process with appropriate provider
            return await self.process_audio(processed_audio)
        
        except Exception as e:
            logger.error(f"[STTProcessor] Error processing buffer: {e}", exc_info=True)
            return None
    
    async def _process_sarvam(self, audio_data: bytes, language: Optional[str] = None) -> Optional[STTResult]:
        """Process audio using Sarvam API
        
        🔥 CRITICAL FIX: Single resampling point
        - Input is 8kHz PCM16 from RTP (via noise pipeline or direct)
        - Resample exactly once to 16kHz for Sarvam
        - Log [AudioPath] with sample rates to verify
        
        Sarvam STT API (saaras:v3) requires:
        - 16kHz PCM16 mono audio
        - WAV format with proper headers
        - Optimal for Hindi/English/Bengali transcription
        
        Args:
            audio_data: Audio bytes (PCM16 @ 8kHz from RTP)
            language: Optional language code
        
        Returns:
            STTResult or None
        """
        import base64
        import time
        import io
        import wave
        import numpy as np
        from ..config import RTP_SAMPLE_RATE, STT_SAMPLE_RATE
        
        try:
            start_time = time.time()
            
            if not audio_data or len(audio_data) == 0:
                logger.warning(f"[STTProcessor] ⚠️ Empty audio data received, cannot process")
                return None
            
            # 🔥 PART 1: Convert bytes to samples for resampling
            samples_8khz = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            samples_in = len(samples_8khz)
            
            logger.info(f"[AudioPath] STT input stage:")
            logger.info(f"[AudioPath]    ├─ Input audio: {len(audio_data)} bytes @ {RTP_SAMPLE_RATE}kHz")
            logger.info(f"[AudioPath]    ├─ Samples: {samples_in} @ {RTP_SAMPLE_RATE}kHz")
            
            # 🔥 PART 2: Resample 8kHz → 16kHz (the ONLY resampling point)
            # Use linear interpolation for simplicity and speed
            try:
                from scipy import signal
                # 🔥 FIX: Call resample_poly on audio data, not constants
                samples_16khz = signal.resample_poly(samples_8khz, 2, 1)  # Upsample by factor of 2 (8→16kHz)
                samples_out = len(samples_16khz)
                expected_ratio = STT_SAMPLE_RATE / RTP_SAMPLE_RATE  # Should be 2.0
                actual_ratio = samples_out / samples_in
                
                logger.info(f"[AudioPath]    ├─ Resampling: {RTP_SAMPLE_RATE}kHz → {STT_SAMPLE_RATE}kHz")
                logger.info(f"[AudioPath]    ├─ Expected ratio: {expected_ratio:.2f}x")
                logger.info(f"[AudioPath]    ├─ Actual samples: {samples_out} @ {STT_SAMPLE_RATE}kHz")
                logger.info(f"[AudioPath]    ├─ Actual ratio: {actual_ratio:.2f}x")
                
                if abs(actual_ratio - expected_ratio) > 0.05:
                    logger.warning(f"[AudioPath] ⚠️ Resampling ratio mismatch: expected {expected_ratio:.2f}x, got {actual_ratio:.2f}x")
                
            except ImportError:
                # Fallback: simple linear interpolation if scipy not available
                logger.warning(f"[AudioPath] ⚠️ scipy not available, using simple linear interpolation")
                samples_16khz = np.interp(
                    np.arange(samples_in * 2) / 2,
                    np.arange(samples_in),
                    samples_8khz
                )
                samples_out = len(samples_16khz)
                actual_ratio = samples_out / samples_in
                logger.info(f"[AudioPath]    └─ Fallback resample: {samples_out} samples, ratio={actual_ratio:.2f}x")
            
            # 🔥 PART 3: Convert resampled audio back to int16 bytes
            samples_16khz_clipped = np.clip(samples_16khz, -1.0, 1.0)  # Clip to [-1, 1]
            audio_data_16khz = (samples_16khz_clipped * 32767).astype(np.int16).tobytes()
            
            logger.info(f"[AudioPath]    └─ Output: {len(audio_data_16khz)} bytes @ {STT_SAMPLE_RATE}kHz")
            
            # 🔥 PART 4: Create WAV wrapper with explicit 16kHz header
            wav_buffer = io.BytesIO()
            try:
                with wave.open(wav_buffer, 'wb') as wav_file:
                    wav_file.setnchannels(1)                 # Mono
                    wav_file.setsampwidth(2)                 # 16-bit PCM
                    wav_file.setframerate(STT_SAMPLE_RATE)   # 16kHz
                    wav_file.writeframes(audio_data_16khz)
                
                wav_bytes = wav_buffer.getvalue()
                logger.info(f"[STTProcessor] ✅ Created WAV wrapper: {len(wav_bytes)} bytes, 16-bit mono @ {STT_SAMPLE_RATE}kHz")
                
            except Exception as wav_error:
                logger.error(f"[STTProcessor] ❌ WAV wrapper creation failed: {wav_error}")
                return None
            
            # 🔥 PART 5: Call Sarvam API
            audio_base64 = base64.b64encode(wav_bytes).decode('utf-8')
            
            url = "https://api.sarvam.ai/speech-to-text"
            headers = {
                "Authorization": f"Bearer {self.config.api_key}",
            }
            
            # Prepare multipart form data
            data = aiohttp.FormData()
            data.add_field("model", self.config.model)
            language_code = self._map_language_code(language or self.config.language)
            data.add_field("language_code", language_code)
            data.add_field("prompt", "")
            data.add_field('file',
                          io.BytesIO(wav_bytes),
                          filename='audio.wav',
                          content_type='audio/wav')
            
            logger.info(f"[STTProcessor] 📤 Calling Sarvam API: model={self.config.model}, language={language_code}")
            logger.info(f"[STTProcessor]    ├─ Audio: {len(audio_data_16khz)} bytes @ 16kHz")
            logger.info(f"[STTProcessor]    ├─ WAV wrapper: {len(wav_bytes)} bytes")
            logger.info(f"[STTProcessor]    ├─ Audio RMS energy: {np.sqrt(np.mean((np.frombuffer(audio_data_16khz, dtype=np.int16).astype(np.float32) / 32768.0) ** 2)):.4f}")
            logger.info(f"[STTProcessor]    └─ Using multipart/form-data with 'file' field")
            
            # Make request
            async with self.session.post(url, data=data, headers=headers, timeout=aiohttp.ClientTimeout(self.config.timeout_seconds)) as response:
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"[STTProcessor] ❌ Sarvam HTTP error: {response.status}")
                    logger.error(f"[STTProcessor]    ├─ Response: {error_text[:300]}")
                    logger.error(f"[STTProcessor]    └─ Returning None to trigger fallback")
                    return None
                
                data_resp = await response.json()
                
                # Extract result
                text = data_resp.get('transcript', '').strip()
                confidence = data_resp.get('confidence')
                
                # Handle confidence
                if confidence is None:
                    confidence = 0.8
                elif isinstance(confidence, (int, float)):
                    confidence = float(confidence)
                    if confidence == 0 and text:
                        confidence = 0.8
                    elif confidence > 1.0:
                        confidence = confidence / 100.0
                else:
                    confidence = 0.8
                
                processing_time = (time.time() - start_time) * 1000
                
                # Reject empty transcriptions
                if not text or not text.strip():
                    logger.warning(f"[STTProcessor] ❌ Sarvam returned EMPTY transcription")
                    logger.warning(f"[STTProcessor]    Audio stats:")
                    # 🔥 FIX: Duration formula: bytes / (sample_rate * channels * bytes_per_sample) * 1000
                    # For 16-bit PCM: duration_ms = (bytes / (16000 * 1 * 2)) * 1000 = (bytes * 1000) / 32000
                    duration_ms = (len(audio_data_16khz) * 1000) / (STT_SAMPLE_RATE * 2)
                    logger.warning(f"[STTProcessor]    ├─ Duration: {duration_ms:.0f}ms (16kHz PCM)")
                    logger.warning(f"[STTProcessor]    ├─ Bytes: {len(audio_data_16khz)}")
                    
                    # Calculate RMS energy
                    try:
                        import numpy as np
                        samples = np.frombuffer(audio_data_16khz, dtype=np.int16).astype(np.float32) / 32768.0
                        rms_energy = np.sqrt(np.mean(samples ** 2))
                        peak_energy = np.max(np.abs(samples))
                        logger.warning(f"[STTProcessor]    ├─ RMS energy: {rms_energy:.4f}")
                        logger.warning(f"[STTProcessor]    ├─ Peak energy: {peak_energy:.4f}")
                    except:
                        pass
                    
                    logger.warning(f"[STTProcessor]    ├─ Likely causes: Audio too quiet, too noisy, or invalid audio format")
                    logger.warning(f"[STTProcessor]    └─ Rejecting as invalid result")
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
                
                # 🔥 DEBUG HOOK: Dump audio and transcript for verification
                import os
                if os.getenv('DEBUG_DUMP_STT_WAV') == '1':
                    logger.info(f"[STTProcessor] 🔍 DEBUG: Dumping audio for verification")
                    # Log the exact bytes and transcript
                    logger.info(f"[STTProcessor]    ├─ Audio bytes: {len(audio_data_16khz)}")
                    logger.info(f"[STTProcessor]    ├─ Audio duration: {len(audio_data_16khz) / STT_SAMPLE_RATE / 2 * 1000:.0f}ms")
                    logger.info(f"[STTProcessor]    ├─ Sample rate: {STT_SAMPLE_RATE}Hz")
                    logger.info(f"[STTProcessor]    ├─ Transcript: '{text}'")
                    logger.info(f"[STTProcessor]    ├─ Confidence: {confidence:.2f}")
                    # Save to file for inspection
                    import wave
                    debug_dir = '/tmp/stt_debug'
                    os.makedirs(debug_dir, exist_ok=True)
                    import time
                    timestamp = int(time.time() * 1000) % 1000000
                    wav_filename = f"{debug_dir}/stt_debug_{timestamp}_{STT_SAMPLE_RATE}hz.wav"
                    try:
                        with wave.open(wav_filename, 'wb') as wav_file:
                            wav_file.setnchannels(1)
                            wav_file.setsampwidth(2)
                            wav_file.setframerate(STT_SAMPLE_RATE)
                            wav_file.writeframes(audio_data_16khz)
                        logger.info(f"[STTProcessor]    └─ Saved to: {wav_filename}")
                    except Exception as dump_error:
                        logger.error(f"[STTProcessor] ❌ Failed to save debug WAV: {dump_error}")
                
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
