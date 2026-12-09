"""
Redis Session Management Module
Handles async Redis connection and session storage
"""

from .session import (
    init_redis,
    close_redis,
    get_client,
    set_session,
    get_session,
    update_session,
    delete_session,
    get_session_ttl,
    refresh_session,
    list_sessions,
    get_health_status,
    save_call_session,
    get_call_session,
    update_call_session,
    delete_call_session,
    build_call_session_key,
)

from .session_manager import (
    CallSessionManager,
    get_session_manager,
    init_session_manager,
)

__all__ = [
    'init_redis',
    'close_redis',
    'get_client',
    'set_session',
    'get_session',
    'update_session',
    'delete_session',
    'get_session_ttl',
    'refresh_session',
    'list_sessions',
    'get_health_status',
    'save_call_session',
    'get_call_session',
    'update_call_session',
    'delete_call_session',
    'build_call_session_key',
    'CallSessionManager',
    'get_session_manager',
    'init_session_manager',
]
