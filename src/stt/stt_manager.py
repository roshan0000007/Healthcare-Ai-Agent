"""
STT Manager
Orchestrates speech-to-text for entire call lifecycle
"""

import logging
import asyncio
from typing import Optional, Dict, List
from datetime import datetime
from dataclasses import dataclass, field

from .stt_config import STTConfig, STTProvider, get_default_stt_config
from .stt_processor import STTProcessor, STTResult, STTBatchProcessor
from .audio_buffer import AudioBuffer, AudioStreamBuffer, get_audio_stream_buffer

logger = logging.getLogger(__name__)


@dataclass
class CallSTTSession:
    """STT session for a single call"""
    
    call_id: str
    language: str = 'en'
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    # Audio buffers
    audio_buffer: Optional[AudioBuffer] = None
    
    # Transcription results
    transcriptions: List[STTResult] = field(default_factory=list)
    full_transcript: str = ""
    
    # Session state
    is_active: bool = True
    voice_detected: bool = False
    last_activity: datetime = field(default_factory=datetime.utcnow)
    
    # Language management
    preferred_language: Optional[str] = None
    language_locked: bool = False
    language_detected: Optional[str] = None  # Auto-detected language
    language_detection_confidence: float = 0.0  # Confidence of detection (0-1)
    language_detection_turns: int = 0  # Number of consistent detections
    
    # Statistics
    total_frames: int = 0
    total_audio_duration_ms: float = 0.0
    total_processing_time_ms: float = 0.0
    
    def add_transcription(self, result: STTResult):
        """Add transcription result"""
        self.transcriptions.append(result)
        
        if result.text:
            self.full_transcript += result.text + " "
        
        self.total_processing_time_ms += result.processing_time_ms
    
    def get_stats(self) -> dict:
        """Get session statistics"""
        return {
            'call_id': self.call_id,
            'language': self.language,
            'created_at': self.created_at.isoformat(),
            'is_active': self.is_active,
            'voice_detected': self.voice_detected,
            'total_transcriptions': len(self.transcriptions),
            'full_transcript': self.full_transcript.strip(),
            'total_frames': self.total_frames,
            'total_audio_duration_ms': self.total_audio_duration_ms,
            'total_processing_time_ms': self.total_processing_time_ms,
            'avg_processing_time_ms': (self.total_processing_time_ms / len(self.transcriptions)) if self.transcriptions else 0,
        }


class STTManager:
    """Manages STT for multiple concurrent calls"""
    
    def __init__(self, config: Optional[STTConfig] = None):
        """Initialize STT manager
        
        Args:
            config: STT configuration (uses defaults if None)
        """
        self.config = config or get_default_stt_config()
        
        # 🔥 PRE-INITIALIZE NOISE CANCELLATION PIPELINE (singleton, reused across all calls)
        # Avoid per-utterance overhead (50-100ms) by creating once at startup
        from src.stt.noise_cancellation_pipeline import get_noise_cancellation_pipeline
        self.noise_pipeline = get_noise_cancellation_pipeline(
            enable_gate=True,          # Remove very quiet audio
            enable_spectral=True,      # Spectral subtraction for noise reduction
            enable_vad=True,           # Voice activity detection
            noise_factor=0.8,          # Aggressive noise reduction (matches config)
            use_singleton=True         # Reuse across all calls (pre-initialized once)
        )
        
        # Pass pre-initialized pipeline to processors
        self.processor = STTProcessor(self.config, noise_pipeline=self.noise_pipeline)
        self.batch_processor = STTBatchProcessor(self.config, max_concurrent=5, noise_pipeline=self.noise_pipeline)
        
        # Session management
        self.sessions: Dict[str, CallSTTSession] = {}
        self.stream_buffer = get_audio_stream_buffer()
        
        logger.info(f"[STTManager] Initialized: provider={self.config.provider.value}, language={self.config.language}")
        logger.info(f"[STTManager] 🔧 Noise cancellation pipeline pre-initialized (reused across calls)")
    
    async def initialize(self):
        """Initialize async resources"""
        await self.processor.initialize()
        await self.batch_processor.initialize()
        logger.info("[STTManager] Async resources initialized")
    
    async def close(self):
        """Close async resources"""
        await self.processor.close()
        await self.batch_processor.close()
        logger.info("[STTManager] Async resources closed")
    
    def create_session(self, call_id: str, language: str = None) -> CallSTTSession:
        """Create STT session for call
        
        Args:
            call_id: Unique call identifier
            language: Optional language code
        
        Returns:
            CallSTTSession
        """
        if call_id in self.sessions:
            logger.warning(f"[STTManager] Session already exists for {call_id}, returning existing")
            return self.sessions[call_id]
        
        # Determine language
        if language is None:
            language = self.config.language
        
        # Create audio buffer
        audio_buffer = self.stream_buffer.create_buffer(call_id)
        
        # Create session
        session = CallSTTSession(
            call_id=call_id,
            language=language,
            audio_buffer=audio_buffer,
        )
        
        self.sessions[call_id] = session
        
        logger.info(f"[STTManager] Created STT session: call_id={call_id}, language={language}")
        
        return session
    
    def get_session(self, call_id: str) -> Optional[CallSTTSession]:
        """Get STT session
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            CallSTTSession or None
        """
        return self.sessions.get(call_id)
    
    def add_audio_frame(self, call_id: str, audio_data: bytes, sequence_id: str = None) -> bool:
        """Add audio frame to call session
        
        🔥 PART 5 FIX: Collect RMS samples for noise floor measurement during greeting
        
        Args:
            call_id: Unique call identifier
            audio_data: Audio bytes
            sequence_id: Optional sequence ID
        
        Returns:
            True if added successfully
        """
        session = self.get_session(call_id)
        if not session:
            logger.warning(f"[STTManager] No session found for {call_id}")
            return False
        
        if not session.audio_buffer:
            logger.warning(f"[STTManager] No audio buffer for {call_id}")
            return False
        
        # 🔥 PART 5 FIX: Collect RMS samples for noise floor measurement
        try:
            from ..core.noise_floor_meter import get_or_create_noise_floor_meter
            import numpy as np
            
            noise_floor_meter = get_or_create_noise_floor_meter(call_id)
            
            if noise_floor_meter.state.is_measuring:
                # Calculate RMS energy of this frame
                pcm_data = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                rms_energy = np.sqrt(np.mean(pcm_data ** 2))
                
                # Add sample to measurement
                noise_floor_meter.add_rms_sample(rms_energy)
        
        except Exception as e:
            logger.warning(f"[STTManager] ⚠️ Error collecting noise floor sample: {e}")
        
        # Add to buffer
        success = session.audio_buffer.add_frame(audio_data, sequence_id)
        
        if success:
            session.total_frames += 1
            session.last_activity = datetime.utcnow()
            
            # Detect voice activity (simple check for non-silent audio)
            if not session.voice_detected and self._is_voice_active(audio_data):
                session.voice_detected = True
                logger.debug(f"[STTManager] Voice detected in {call_id}")
        
        return success
    
    async def process_audio(self, call_id: str) -> Optional[STTResult]:
        """Process buffered audio for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            STTResult or None
        """
        session = self.get_session(call_id)
        if not session:
            logger.warning(f"[STTManager] No session found for {call_id}")
            return None
        
        if not session.audio_buffer:
            logger.warning(f"[STTManager] No audio buffer for {call_id}")
            return None
        
        # Get buffer data
        audio_data = session.audio_buffer.get_buffer_data()
        
        if not audio_data:
            logger.warning(f"[STTManager] No audio data for {call_id}")
            return None
        
        # Process with appropriate language
        original_language = self.processor.config.language
        self.processor.config.language = session.language
        
        try:
            logger.info(f"[STTManager] Processing audio for {call_id}: {len(audio_data)} bytes, language={session.language}")
            
            # Process audio
            result = await self.processor.process_audio(audio_data)
            
            if result:
                session.add_transcription(result)
                session.total_audio_duration_ms += result.processing_time_ms
                
                logger.info(f"[STTManager] ✅ Transcription for {call_id}: '{result.text}' (confidence: {result.confidence:.2f})")
                
                return result
            else:
                logger.error(f"[STTManager] ❌ Failed to transcribe audio for {call_id}")
                return None
        
        finally:
            # Restore original language
            self.processor.config.language = original_language
    
    async def process_all_calls(self) -> Dict[str, Optional[STTResult]]:
        """Process audio for all active call sessions
        
        Returns:
            Dictionary of call_id -> STTResult
        """
        try:
            # Get active sessions with audio data
            active_buffers = {}
            for call_id, session in self.sessions.items():
                if session.is_active and session.audio_buffer:
                    if session.audio_buffer.get_buffer_data():
                        active_buffers[call_id] = session.audio_buffer
            
            if not active_buffers:
                logger.debug("[STTManager] No active calls to process")
                return {}
            
            logger.info(f"[STTManager] Processing {len(active_buffers)} active calls")
            
            # Process with batch processor
            results = await self.batch_processor.process_buffers(active_buffers)
            
            # Update sessions
            for call_id, result in results.items():
                session = self.get_session(call_id)
                if session and result:
                    session.add_transcription(result)
            
            return results
        
        except Exception as e:
            logger.error(f"[STTManager] Error processing all calls: {e}", exc_info=True)
            return {}
    
    def close_session(self, call_id: str) -> bool:
        """Close STT session for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            True if closed successfully
        """
        session = self.get_session(call_id)
        if not session:
            logger.warning(f"[STTManager] No session found for {call_id}")
            return False
        
        # Mark as inactive
        session.is_active = False
        
        # Get final transcript
        final_transcript = session.full_transcript.strip()
        
        logger.info(f"[STTManager] Closed STT session for {call_id}")
        logger.info(f"[STTManager] Final transcript: '{final_transcript[:100]}...'")
        
        # Clean up stream buffer
        self.stream_buffer.delete_buffer(call_id)
        
        return True
    
    def get_session_transcript(self, call_id: str) -> str:
        """Get complete transcript for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Complete transcript or empty string
        """
        session = self.get_session(call_id)
        if not session:
            return ""
        
        return session.full_transcript.strip()
    
    def get_session_stats(self, call_id: str) -> dict:
        """Get statistics for call session
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Session statistics dictionary
        """
        session = self.get_session(call_id)
        if not session:
            return {}
        
        return session.get_stats()
    
    def cleanup_session(self, call_id: str):
        """Clean up session from memory
        
        Args:
            call_id: Unique call identifier
        """
        if call_id in self.sessions:
            del self.sessions[call_id]
            logger.debug(f"[STTManager] Cleaned up session for {call_id}")
    
    def get_active_session_count(self) -> int:
        """Get number of active STT sessions"""
        return sum(1 for s in self.sessions.values() if s.is_active)
    
    def get_all_sessions_stats(self) -> dict:
        """Get statistics for all sessions"""
        return {
            'total_sessions': len(self.sessions),
            'active_sessions': self.get_active_session_count(),
            'sessions': {cid: s.get_stats() for cid, s in self.sessions.items()}
        }
    
    @staticmethod
    def _is_voice_active(audio_data: bytes, threshold: int = 100) -> bool:
        """Simple voice activity detection (checks RMS energy)
        
        Args:
            audio_data: Audio bytes
            threshold: RMS energy threshold
        
        Returns:
            True if voice is detected
        """
        if len(audio_data) < 2:
            return False
        
        # Convert bytes to 16-bit samples
        try:
            import numpy as np
            
            # Reshape to 16-bit signed integers
            samples = np.frombuffer(audio_data, dtype=np.int16)
            
            # Calculate RMS energy
            rms = np.sqrt(np.mean(np.square(samples.astype(float))))
            
            return rms > threshold
        except:
            # Fallback: check if data contains non-zero bytes
            return any(b != 0 for b in audio_data[:min(len(audio_data), 1000)])


# Global instance
_stt_manager: Optional[STTManager] = None


def get_stt_manager(config: Optional[STTConfig] = None) -> STTManager:
    """Get global STT manager instance
    
    Args:
        config: Optional STT configuration
    
    Returns:
        STTManager instance
    """
    global _stt_manager
    
    if _stt_manager is None:
        _stt_manager = STTManager(config)
    
    return _stt_manager


def init_stt_manager(config: Optional[STTConfig] = None) -> STTManager:
    """Initialize global STT manager
    
    Args:
        config: Optional STT configuration
    
    Returns:
        STTManager instance
    """
    global _stt_manager
    _stt_manager = STTManager(config or get_default_stt_config())
    return _stt_manager
