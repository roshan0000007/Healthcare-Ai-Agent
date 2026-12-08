"""
Text-To-Speech (TTS) Module
Converts LLM-generated text responses to speech for caller
"""

from .tts_manager import TTSManager, get_tts_manager, init_tts_manager
from .tts_config import TTSConfig, TTSProvider, TTSVoice
from .tts_processor import TTSProcessor, TTSAudio
from .audio_output import AudioOutput, AudioOutputBuffer
from .tts_service import TTSService, get_tts_service, init_tts_service

__all__ = [
    'TTSManager',
    'get_tts_manager',
    'init_tts_manager',
    'TTSConfig',
    'TTSProvider',
    'TTSVoice',
    'TTSProcessor',
    'TTSAudio',
    'AudioOutput',
    'AudioOutputBuffer',
    'TTSService',
    'get_tts_service',
    'init_tts_service',
]
