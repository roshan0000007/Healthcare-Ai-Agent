"""
TTS Manager
Orchestrates text-to-speech for entire call lifecycle
"""

import logging
import asyncio
from typing import Optional, Dict, List
from datetime import datetime
from dataclasses import dataclass, field

from .tts_config import TTSConfig, TTSProvider, get_default_tts_config, get_voice_for_language
from .tts_processor import TTSProcessor, TTSAudio, TTSBatchProcessor
from .audio_output import AudioOutputBuffer, AudioOutputStreamBuffer, get_audio_output_stream_buffer

logger = logging.getLogger(__name__)


@dataclass
class CallTTSSession:
    """TTS session for a single call"""
    
    call_id: str
    language: str = 'en'
    voice: str = 'priya'
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    # Audio buffer
    output_buffer: Optional[AudioOutputBuffer] = None
    
    # Synthesis results
    synthesized_texts: List[TTSAudio] = field(default_factory=list)
    full_response_text: str = ""
    
    # Session state
    is_active: bool = True
    last_activity: datetime = field(default_factory=datetime.utcnow)
    
    # Statistics
    total_texts_synthesized: int = 0
    total_audio_duration_ms: float = 0.0
    total_processing_time_ms: float = 0.0
    total_audio_bytes: int = 0
    
    def add_synthesis(self, result: TTSAudio):
        """Add synthesis result"""
        self.synthesized_texts.append(result)
        self.full_response_text += result.text + " "
        self.total_processing_time_ms += result.processing_time_ms
        self.total_audio_duration_ms += result.duration_ms
        self.total_audio_bytes += len(result.audio_data)
    
    def get_stats(self) -> dict:
        """Get session statistics"""
        return {
            'call_id': self.call_id,
            'language': self.language,
            'voice': self.voice,
            'created_at': self.created_at.isoformat(),
            'is_active': self.is_active,
            'total_texts_synthesized': self.total_texts_synthesized,
            'full_response_text': self.full_response_text.strip(),
            'total_audio_duration_ms': self.total_audio_duration_ms,
            'total_processing_time_ms': self.total_processing_time_ms,
            'total_audio_bytes': self.total_audio_bytes,
            'avg_processing_time_ms': (self.total_processing_time_ms / len(self.synthesized_texts)) if self.synthesized_texts else 0,
        }


class TTSManager:
    """Manages TTS for multiple concurrent calls"""
    
    def __init__(self, config: Optional[TTSConfig] = None):
        """Initialize TTS manager
        
        Args:
            config: TTS configuration (uses defaults if None)
        """
        self.config = config or get_default_tts_config()
        self.processor = TTSProcessor(self.config)
        self.batch_processor = TTSBatchProcessor(self.config)
        
        # Session management
        self.sessions: Dict[str, CallTTSSession] = {}
        self.output_buffer = get_audio_output_stream_buffer()
        
        logger.info(f"[TTSManager] Initialized: provider={self.config.provider.value}, voice={self.config.voice}, language={self.config.language}")
    
    async def initialize(self):
        """Initialize async resources"""
        await self.processor.initialize()
        await self.batch_processor.initialize()
        logger.info("[TTSManager] Async resources initialized")
    
    async def close(self):
        """Close async resources"""
        await self.processor.close()
        await self.batch_processor.close()
        logger.info("[TTSManager] Async resources closed")
    
    def create_session(self, call_id: str, language: str = None, voice: str = None) -> CallTTSSession:
        """Create TTS session for call
        
        Args:
            call_id: Unique call identifier
            language: Optional language code
            voice: Optional voice name
        
        Returns:
            CallTTSSession
        """
        if call_id in self.sessions:
            logger.warning(f"[TTSManager] Session already exists for {call_id}, returning existing")
            return self.sessions[call_id]
        
        # Determine language and voice
        if language is None:
            language = self.config.language
        if voice is None:
            voice = get_voice_for_language(language)
        
        # Create output buffer
        output_buffer = self.output_buffer.create_buffer(call_id)
        
        # Create session
        session = CallTTSSession(
            call_id=call_id,
            language=language,
            voice=voice,
            output_buffer=output_buffer,
        )
        
        self.sessions[call_id] = session
        
        logger.info(f"[TTSManager] Created TTS session: call_id={call_id}, language={language}, voice={voice}")
        
        return session
    
    def get_session(self, call_id: str) -> Optional[CallTTSSession]:
        """Get TTS session
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            CallTTSSession or None
        """
        return self.sessions.get(call_id)
    
    async def synthesize_response(self, call_id: str, text: str, language: str = None, voice: str = None) -> Optional[TTSAudio]:
        """Synthesize LLM response for call
        
        Args:
            call_id: Unique call identifier
            text: LLM response text to synthesize
            language: Optional language code
            voice: Optional voice name
        
        Returns:
            TTSAudio or None
        """
        # 🔥 FIX: Ensure session exists (create if not found)
        session = self.get_session(call_id)
        if not session:
            logger.warning(f"[TTSManager] No session found for {call_id}, creating new session")
            # Auto-create session if missing (can happen with async operations)
            language = language or "en"
            voice = voice or "priya"
            session = self.create_session(call_id, language=language, voice=voice)
            
            if not session:
                logger.error(f"[TTSManager] ❌ Failed to create session for {call_id}")
                return None
        
        # Use session language/voice if not provided
        if language is None:
            language = session.language
        if voice is None:
            voice = session.voice
        
        # Update processor config
        original_language = self.processor.config.language
        original_voice = self.processor.config.voice
        
        self.processor.config.language = language
        self.processor.config.voice = voice
        
        try:
            logger.info(f"[TTSManager] Synthesizing for {call_id}: {len(text)} chars, language={language}, voice={voice}")
            
            # Synthesize
            result = await self.processor.synthesize(text, language, voice)
            
            if result:
                session.add_synthesis(result)
                session.total_texts_synthesized += 1
                session.last_activity = datetime.utcnow()
                
                # Add to output buffer
                if session.output_buffer:
                    session.output_buffer.add_chunk(result.audio_data)
                
                logger.info(f"[TTSManager] ✅ Synthesis for {call_id}: {len(result.audio_data)} bytes, duration: {result.duration_ms:.0f}ms")
                
                return result
            else:
                logger.error(f"[TTSManager] ❌ Failed to synthesize for {call_id}")
                return None
        
        finally:
            # Restore original config
            self.processor.config.language = original_language
            self.processor.config.voice = original_voice
    
    async def synthesize_batch(self, call_id: str, texts: List[str], language: str = None, voice: str = None) -> List[Optional[TTSAudio]]:
        """Synthesize multiple texts for call
        
        Args:
            call_id: Unique call identifier
            texts: List of texts to synthesize
            language: Optional language code
            voice: Optional voice name
        
        Returns:
            List of TTSAudio objects
        """
        session = self.get_session(call_id)
        if not session:
            logger.warning(f"[TTSManager] No session found for {call_id}")
            return []
        
        # Use session language/voice if not provided
        if language is None:
            language = session.language
        if voice is None:
            voice = session.voice
        
        try:
            logger.info(f"[TTSManager] Batch synthesizing for {call_id}: {len(texts)} texts, language={language}")
            
            # Synthesize batch
            results = await self.batch_processor.synthesize_batch(texts, language, voice)
            
            # Add to session
            for result in results:
                if result:
                    session.add_synthesis(result)
                    session.total_texts_synthesized += 1
                    
                    # Add to output buffer
                    if session.output_buffer:
                        session.output_buffer.add_chunk(result.audio_data)
            
            logger.info(f"[TTSManager] ✅ Batch synthesis for {call_id}: {len([r for r in results if r])} successful")
            
            return results
        
        except Exception as e:
            logger.error(f"[TTSManager] Error batch synthesizing for {call_id}: {e}", exc_info=True)
            return []
    
    def get_output_audio(self, call_id: str) -> Optional[bytes]:
        """Get complete synthesized audio for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Audio bytes or None
        """
        session = self.get_session(call_id)
        if not session or not session.output_buffer:
            logger.warning(f"[TTSManager] No output buffer for {call_id}")
            return None
        
        return session.output_buffer.get_buffer_data()
    
    def close_session(self, call_id: str) -> bool:
        """Close TTS session for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            True if closed successfully
        """
        session = self.get_session(call_id)
        if not session:
            logger.warning(f"[TTSManager] No session found for {call_id}")
            return False
        
        # Mark as inactive
        session.is_active = False
        
        # Get stats
        stats = session.get_stats()
        
        logger.info(f"[TTSManager] Closed TTS session for {call_id}")
        logger.info(f"[TTSManager] Final audio: {stats['total_audio_bytes']} bytes, {stats['total_audio_duration_ms']:.0f}ms")
        
        # Clean up output buffer
        self.output_buffer.delete_buffer(call_id)
        
        return True
    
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
            logger.debug(f"[TTSManager] Cleaned up session for {call_id}")
    
    def get_active_session_count(self) -> int:
        """Get number of active TTS sessions"""
        return sum(1 for s in self.sessions.values() if s.is_active)
    
    def get_all_sessions_stats(self) -> dict:
        """Get statistics for all sessions"""
        return {
            'total_sessions': len(self.sessions),
            'active_sessions': self.get_active_session_count(),
            'sessions': {cid: s.get_stats() for cid, s in self.sessions.items()}
        }


# Global instance
_tts_manager: Optional[TTSManager] = None


def get_tts_manager(config: Optional[TTSConfig] = None) -> TTSManager:
    """Get global TTS manager instance
    
    Args:
        config: Optional TTS configuration
    
    Returns:
        TTSManager instance
    """
    global _tts_manager
    
    if _tts_manager is None:
        _tts_manager = TTSManager(config)
    
    return _tts_manager


def init_tts_manager(config: Optional[TTSConfig] = None) -> TTSManager:
    """Initialize global TTS manager
    
    Args:
        config: Optional TTS configuration
    
    Returns:
        TTSManager instance
    """
    global _tts_manager
    _tts_manager = TTSManager(config or get_default_tts_config())
    return _tts_manager
