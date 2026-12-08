"""
Speech-To-Text (STT) Module
Handles conversion of customer speech to text from call audio
"""

from .stt_manager import STTManager, get_stt_manager, init_stt_manager
from .stt_config import STTConfig, STTProvider
from .stt_processor import STTProcessor
from .audio_buffer import AudioBuffer, AudioFrame

__all__ = [
    'STTManager',
    'get_stt_manager',
    'init_stt_manager',
    'STTConfig',
    'STTProvider',
    'STTProcessor',
    'AudioBuffer',
    'AudioFrame',
]
