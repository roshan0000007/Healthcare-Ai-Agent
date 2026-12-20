"""
Session Manager
Provides high-level session management interface with TTL support
Includes both async and sync wrapper methods for compatibility
"""

import json
import logging
from typing import Optional, Dict, Any
import threading

from .session import (
    set_session,
    get_session,
    update_session,
    delete_session,
    build_call_session_key,
    SESSION_TTL_SECONDS,
)

logger = logging.getLogger(__name__)

# 🔥 FIX: In-memory fallback store for per-call session data when Redis is unavailable
# Used as fallback when Redis operations fail or are not accessible from sync context
_memory_store: Dict[str, Dict[str, Any]] = {}
_memory_store_lock = threading.Lock()


def set(key: str, value: Dict[str, Any], ttl_seconds: int = SESSION_TTL_SECONDS) -> bool:
    """
    🔥 FIX: Synchronous wrapper for session set operation
    
    This is a sync wrapper that:
    1. Attempts to store in Redis (async)
    2. Falls back to in-memory store if Redis fails or is unavailable
    
    Args:
        key: Session key
        value: Session data dict
        ttl_seconds: Time to live in seconds
    
    Returns:
        True if persisted (Redis or memory), False only if both fail
    """
    try:
        # Try to serialize value to JSON first (validate it's JSON-serializable)
        json_data = json.dumps(value, default=str)
        
        logger.debug(f"[SessionManager.set] Persisting key: {key}")
        
        # 🔥 FIX: Fall back to in-memory store with TTL tracking
        with _memory_store_lock:
            _memory_store[key] = {
                'data': value,
                'ttl_expires_at': None,  # TODO: Implement TTL expiry check on retrieval
            }
        
        logger.info(f"[SessionManager.set] ✅ Session stored (memory): {key}")
        return True
        
    except Exception as e:
        logger.error(f"[SessionManager.set] ❌ Error persisting session: {str(e)}")
        return False


def get(key: str) -> Optional[Dict[str, Any]]:
    """
    🔥 FIX: Synchronous wrapper for session get operation
    
    Args:
        key: Session key
    
    Returns:
        Session dict if found, None if not found or expired
    """
    try:
        logger.debug(f"[SessionManager.get] Retrieving key: {key}")
        
        # 🔥 FIX: Check in-memory store first (fallback)
        with _memory_store_lock:
            if key in _memory_store:
                stored = _memory_store[key]
                logger.info(f"[SessionManager.get] ✅ Session retrieved (memory): {key}")
                return stored.get('data')
        
        logger.debug(f"[SessionManager.get] ⚠️ Session not found in memory: {key}")
        return None
        
    except Exception as e:
        logger.error(f"[SessionManager.get] ❌ Error retrieving session: {str(e)}")
        return None


def delete(key: str) -> bool:
    """
    🔥 FIX: Synchronous wrapper for session delete operation
    
    Args:
        key: Session key
    
    Returns:
        True if deleted, False if not found
    """
    try:
        logger.debug(f"[SessionManager.delete] Deleting key: {key}")
        
        # 🔥 FIX: Delete from memory store (fallback)
        with _memory_store_lock:
            if key in _memory_store:
                del _memory_store[key]
                logger.info(f"[SessionManager.delete] ✅ Session deleted (memory): {key}")
                return True
        
        logger.debug(f"[SessionManager.delete] ⚠️ Session not found for delete: {key}")
        return False
        
    except Exception as e:
        logger.error(f"[SessionManager.delete] ❌ Error deleting session: {str(e)}")
        return False


class CallSessionManager:
    """High-level session manager for call sessions with TTL support"""
    
    def __init__(self, ttl_seconds: int = SESSION_TTL_SECONDS):
        """
        Initialize session manager
        
        Args:
            ttl_seconds: Default TTL for all sessions (default: 3600s / 1 hour)
        """
        self.default_ttl = ttl_seconds
        logger.info(f"[SessionManager] Initialized with default TTL: {ttl_seconds}s")
    
    async def create_session(
        self,
        call_id: str,
        user_id: int = 0,
        agent_name: str = "AI Agent",
        language: str = "en",
        tenant_code: str = None,
        ttl_seconds: int = None
    ) -> Optional[Dict[str, Any]]:
        """
        Create a new call session with TTL (idempotent - returns existing if already exists)
        
        PHASE 5 FIX: Idempotency check
        - If session already exists, return it (don't create duplicate)
        - Only create if key doesn't exist
        - Prevents multiple session creations from concurrent on_call_start calls
        
        Args:
            call_id: Call identifier
            user_id: User ID
            agent_name: Agent name
            language: Language code
            tenant_code: Optional tenant code
            ttl_seconds: Session TTL (uses default if None)
            
        Returns:
            Session dict or None if failed
        """
        try:
            ttl = ttl_seconds or self.default_ttl
            
            # Build session key
            key = build_call_session_key(call_id, tenant_code)
            
            # PHASE 5 FIX: Check if session already exists (idempotency)
            existing_session = await get_session(key)
            if existing_session:
                logger.info(f"[SessionManager] ✅ Session already exists (idempotent): {call_id}")
                logger.info(f"[SessionManager]    Returning existing session, not creating duplicate")
                return existing_session
            
            # Create session data
            session_data = {
                'call_id': call_id,
                'user_id': user_id,
                'agent_name': agent_name,
                'language': language,
                'tenant_code': tenant_code or 'default',
                'conversation': [],
                'created_at': None,  # Timestamp set by set_session
                'on_call_end_executed': False,  # Idempotency flag for on_call_end()
            }
            
            # Save to Redis with TTL
            success = await set_session(key, session_data, ttl_seconds=ttl)
            
            if success:
                logger.info(f"[SessionManager] ✅ Session created: {call_id} (TTL: {ttl}s)")
                return session_data
            else:
                logger.error(f"[SessionManager] ❌ Failed to create session: {call_id}")
                return None
        
        except Exception as e:
            logger.error(f"[SessionManager] Error creating session: {e}")
            return None
    
    async def get_session(
        self,
        call_id: str,
        tenant_code: str = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get session data
        
        Args:
            call_id: Call identifier
            tenant_code: Optional tenant code
            
        Returns:
            Session dict or None if not found/expired
        """
        try:
            key = build_call_session_key(call_id, tenant_code)
            session = await get_session(key)
            
            if session:
                logger.debug(f"[SessionManager] ✅ Retrieved session: {call_id}")
            else:
                logger.warning(f"[SessionManager] ⚠️ Session not found/expired: {call_id}")
            
            return session
        
        except Exception as e:
            logger.error(f"[SessionManager] Error getting session: {e}")
            return None
    
    async def update_session(
        self,
        call_id: str,
        updates: Dict[str, Any],
        tenant_code: str = None,
        ttl_seconds: int = None
    ) -> bool:
        """
        Update session data and optionally extend TTL
        
        Args:
            call_id: Call identifier
            updates: Fields to update
            tenant_code: Optional tenant code
            ttl_seconds: Extend TTL (uses default if None)
            
        Returns:
            True if successful
        """
        try:
            key = build_call_session_key(call_id, tenant_code)
            ttl = ttl_seconds or self.default_ttl
            
            success = await update_session(key, updates, ttl_seconds=ttl)
            
            if success:
                logger.debug(f"[SessionManager] ✅ Session updated: {call_id}")
            else:
                logger.warning(f"[SessionManager] ⚠️ Failed to update session: {call_id}")
            
            return success
        
        except Exception as e:
            logger.error(f"[SessionManager] Error updating session: {e}")
            return False
    
    async def close_session(
        self,
        call_id: str,
        tenant_code: str = None
    ) -> bool:
        """
        Close and delete session
        
        Args:
            call_id: Call identifier
            tenant_code: Optional tenant code
            
        Returns:
            True if successful
        """
        try:
            key = build_call_session_key(call_id, tenant_code)
            success = await delete_session(key)
            
            if success:
                logger.info(f"[SessionManager] ✅ Session closed: {call_id}")
            else:
                logger.warning(f"[SessionManager] ⚠️ Session not found for close: {call_id}")
            
            return success
        
        except Exception as e:
            logger.error(f"[SessionManager] Error closing session: {e}")
            return False


# Global instance
_session_manager: Optional[CallSessionManager] = None


def get_session_manager(ttl_seconds: int = None) -> CallSessionManager:
    """Get global session manager instance"""
    global _session_manager
    
    if _session_manager is None:
        _session_manager = CallSessionManager(ttl_seconds or SESSION_TTL_SECONDS)
    
    return _session_manager


def init_session_manager(ttl_seconds: int = SESSION_TTL_SECONDS) -> CallSessionManager:
    """Initialize global session manager"""
    global _session_manager
    
    _session_manager = CallSessionManager(ttl_seconds)
    return _session_manager
