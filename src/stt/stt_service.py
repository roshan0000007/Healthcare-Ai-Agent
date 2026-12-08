"""
STT Service
Provides high-level STT functionality for call handlers and other services
"""

import asyncio
import logging
from typing import Optional
from .stt_manager import STTManager, get_stt_manager, init_stt_manager
from .stt_config import STTConfig, get_default_stt_config
from .stt_processor import STTResult

logger = logging.getLogger(__name__)


class STTService:
    """Service layer for STT operations"""
    
    def __init__(self, manager: Optional[STTManager] = None):
        """Initialize STT service
        
        Args:
            manager: Optional STTManager instance
        """
        self.manager = manager or get_stt_manager()
        logger.info("[STTService] Initialized")
    
    async def initialize(self):
        """Initialize async resources"""
        await self.manager.initialize()
        logger.info("[STTService] Async resources initialized")
    
    async def close(self):
        """Close async resources"""
        await self.manager.close()
        logger.info("[STTService] Async resources closed")
    
    def start_call_transcription(self, call_id: str, language: str = None) -> dict:
        """Start transcription for a call
        
        Args:
            call_id: Unique call identifier
            language: Optional language code
        
        Returns:
            Session information dictionary
        """
        try:
            session = self.manager.create_session(call_id, language)
            
            return {
                'success': True,
                'call_id': call_id,
                'language': session.language,
                'message': f'✅ STT session started for {call_id}'
            }
        
        except Exception as e:
            logger.error(f"[STTService] Error starting transcription for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def add_customer_audio(self, call_id: str, audio_data: bytes, sequence_id: str = None) -> dict:
        """Add customer audio to transcription buffer
        
        Args:
            call_id: Unique call identifier
            audio_data: Audio bytes
            sequence_id: Optional sequence identifier
        
        Returns:
            Status dictionary
        """
        try:
            success = self.manager.add_audio_frame(call_id, audio_data, sequence_id)
            
            if success:
                session = self.manager.get_session(call_id)
                return {
                    'success': True,
                    'call_id': call_id,
                    'frames_added': session.total_frames if session else 0,
                    'message': f'✅ Audio added to buffer'
                }
            else:
                return {
                    'success': False,
                    'error': 'Failed to add audio frame'
                }
        
        except Exception as e:
            logger.error(f"[STTService] Error adding audio for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def transcribe_customer_speech(self, call_id: str, timeout_seconds: int = 5) -> dict:
        """Transcribe buffered customer speech with timeout and connection pooling
        
        Args:
            call_id: Unique call identifier
            timeout_seconds: Max wait time for transcription (default: 5s)
        
        Returns:
            Transcription result dictionary
        """
        try:
            # 🔥 ADD TIMEOUT: Prevent hanging on API calls
            result = await asyncio.wait_for(
                self.manager.process_audio(call_id),
                timeout=timeout_seconds
            )
            
            if result:
                return {
                    'success': True,
                    'call_id': call_id,
                    'text': result.text,
                    'confidence': result.confidence,
                    'language': result.language,
                    'is_final': result.is_final,
                    'processing_time_ms': result.processing_time_ms,
                }
            else:
                return {
                    'success': False,
                    'error': 'Failed to transcribe audio'
                }
        
        except asyncio.TimeoutError:
            logger.error(f"[STTService] ⏱️ Transcription timeout after {timeout_seconds}s for {call_id}")
            # Fallback: Return empty transcription instead of blocking
            return {
                'success': False,
                'error': f'Transcription timeout after {timeout_seconds}s',
                'timed_out': True,
                'fallback': True  # Use fallback handling in call handler
            }
        
        except Exception as e:
            logger.error(f"[STTService] Error transcribing audio for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def get_full_transcript(self, call_id: str) -> dict:
        """Get complete transcript for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Transcript dictionary
        """
        try:
            transcript = self.manager.get_session_transcript(call_id)
            
            if transcript:
                return {
                    'success': True,
                    'call_id': call_id,
                    'transcript': transcript,
                    'length': len(transcript),
                }
            else:
                return {
                    'success': True,
                    'call_id': call_id,
                    'transcript': '',
                    'message': 'No transcription available'
                }
        
        except Exception as e:
            logger.error(f"[STTService] Error getting transcript for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def end_call_transcription(self, call_id: str) -> dict:
        """End transcription for a call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Status and transcript dictionary
        """
        try:
            # Get final stats
            stats = self.manager.get_session_stats(call_id)
            
            # Close session
            self.manager.close_session(call_id)
            
            # Clean up
            self.manager.cleanup_session(call_id)
            
            return {
                'success': True,
                'call_id': call_id,
                'stats': stats,
                'message': f'✅ STT session closed for {call_id}'
            }
        
        except Exception as e:
            logger.error(f"[STTService] Error ending transcription for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_call_stats(self, call_id: str) -> dict:
        """Get statistics for a call session
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            Statistics dictionary
        """
        try:
            stats = self.manager.get_session_stats(call_id)
            return {
                'success': True,
                'call_id': call_id,
                'stats': stats
            }
        
        except Exception as e:
            logger.error(f"[STTService] Error getting stats for {call_id}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_system_stats(self) -> dict:
        """Get system-wide STT statistics
        
        Returns:
            System statistics dictionary
        """
        try:
            all_stats = self.manager.get_all_sessions_stats()
            return {
                'success': True,
                'stats': all_stats,
                'active_calls': self.manager.get_active_session_count()
            }
        
        except Exception as e:
            logger.error(f"[STTService] Error getting system stats: {e}")
            return {
                'success': False,
                'error': str(e)
            }


# Global instance
_stt_service: Optional[STTService] = None


def get_stt_service(config: Optional[STTConfig] = None) -> STTService:
    """Get global STT service instance
    
    Args:
        config: Optional STT configuration
    
    Returns:
        STTService instance
    """
    global _stt_service
    
    if _stt_service is None:
        manager = get_stt_manager(config)
        _stt_service = STTService(manager)
    
    return _stt_service


def init_stt_service(config: Optional[STTConfig] = None) -> STTService:
    """Initialize global STT service
    
    Args:
        config: Optional STT configuration
    
    Returns:
        STTService instance
    """
    global _stt_service
    
    if config is None:
        config = get_default_stt_config()
    
    manager = init_stt_manager(config)
    _stt_service = STTService(manager)
    
    return _stt_service
