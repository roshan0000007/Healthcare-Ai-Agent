"""
Voice Module
Handles DTMF prompts, language selection, and audio session management
"""

from .dtmf_prompts import (
    init_dtmf_prompts,
    get_welcome_message_audio,
    get_language_selection_audio,
    get_greeting_audio,
    clear_dtmf_prompts_cache,
    get_cache_stats
)

from .audio_session import (
    AudioSession,
    create_audio_session,
    get_audio_session,
    delete_audio_session,
    get_all_sessions,
    get_session_count,
    get_sessions_summary
)

__all__ = [
    'init_dtmf_prompts',
    'get_welcome_message_audio',
    'get_language_selection_audio',
    'get_greeting_audio',
    'clear_dtmf_prompts_cache',
    'get_cache_stats',
    'AudioSession',
    'create_audio_session',
    'get_audio_session',
    'delete_audio_session',
    'get_all_sessions',
    'get_session_count',
    'get_sessions_summary',
]
