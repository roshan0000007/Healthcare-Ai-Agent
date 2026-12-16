"""
Redis Connection & Session Abstraction
Async Redis client for session storage
"""

import json
import logging
from typing import Optional, Any, Dict
from datetime import datetime, timedelta

import redis.asyncio as redis
from redis.asyncio import Redis

from src.config import (
    REDIS_HOST,
    REDIS_PORT,
    REDIS_PASSWORD,
    REDIS_DB,
    REDIS_MAX_CONNECTIONS,
    REDIS_SOCKET_TIMEOUT,
)

logger = logging.getLogger(__name__)

# Redis client instance
redis_client: Optional[Redis] = None

# Session configuration
SESSION_TTL_SECONDS = 3600  # 1 hour default
SESSION_KEY_PREFIX = "session"
CALL_SESSION_PREFIX = "call_session"
AGENT_SESSION_PREFIX = "agent_session"
TENANT_SESSION_PREFIX = "tenant_session"


async def init_redis() -> bool:
    """Initialize Redis connection"""
    global redis_client
    
    try:
        logger.info(f"[Redis] Connecting to {REDIS_HOST}:{REDIS_PORT} (DB: {REDIS_DB})")
        
        # Build Redis URL
        if REDIS_PASSWORD:
            redis_url = f"redis://:{REDIS_PASSWORD}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
        else:
            redis_url = f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
        
        redis_client = await redis.from_url(
            redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_keepalive=True,
            socket_keepalive_options={},
            max_connections=REDIS_MAX_CONNECTIONS,
            socket_connect_timeout=REDIS_SOCKET_TIMEOUT,
            socket_timeout=REDIS_SOCKET_TIMEOUT,
        )
        
        # Test connection
        await redis_client.ping()
        logger.info("[Redis] ✅ Connection successful")
        
        return True
    
    except Exception as e:
        logger.error(f"[Redis] ❌ Connection failed: {e}", exc_info=True)
        return False


async def close_redis() -> bool:
    """Close Redis connection"""
    global redis_client
    
    try:
        if redis_client:
            await redis_client.close()
            logger.info("[Redis] ✅ Connection closed")
        return True
    
    except Exception as e:
        logger.error(f"[Redis] Error closing connection: {e}")
        return False


def get_client() -> Redis:
    """Get Redis client or raise error"""
    if not redis_client:
        raise RuntimeError("Redis not initialized. Call init_redis() first.")
    return redis_client


async def set_session(
    key: str,
    value: Dict[str, Any],
    ttl_seconds: int = None
) -> bool:
    """
    Store session data in Redis
    
    Args:
        key: Session key (e.g., "session:call_id:tenant_code")
        value: Session data as dict
        ttl_seconds: Time-to-live (uses SESSION_TTL_SECONDS if None)
    
    Returns:
        bool: Success status
    
    Example:
        await set_session(
            'call_session:abc123:apollo',
            {
                'call_id': 'abc123',
                'tenant_id': 1,
                'caller_number': '+919876543210',
                'detected_language': 'en',
                'conversation': []
            },
            ttl_seconds=1800
        )
    """
    
    try:
        client = get_client()
        ttl = ttl_seconds or SESSION_TTL_SECONDS
        
        # Serialize to JSON
        json_data = json.dumps(value, default=str)
        
        # Store with expiration
        await client.setex(
            key,
            ttl,
            json_data
        )
        
        logger.debug(f"[Redis] ✅ Stored session: {key} (TTL: {ttl}s)")
        return True
    
    except Exception as e:
        logger.error(f"[Redis] Error storing session: {e}")
        return False


async def get_session(key: str) -> Optional[Dict[str, Any]]:
    """
    Retrieve session data from Redis
    
    Args:
        key: Session key
        
    Returns:
        Session dict or None if not found/expired
    
    Example:
        session = await get_session('call_session:abc123:apollo')
        if session:
            print(session['caller_number'])
    """
    
    try:
        client = get_client()
        
        # Get from Redis
        json_data = await client.get(key)
        
        if not json_data:
            logger.debug(f"[Redis] Session not found: {key}")
            return None
        
        # Deserialize
        data = json.loads(json_data)
        logger.debug(f"[Redis] ✅ Retrieved session: {key}")
        
        return data
    
    except Exception as e:
        logger.error(f"[Redis] Error retrieving session: {e}")
        return None


async def update_session(
    key: str,
    updates: Dict[str, Any],
    ttl_seconds: int = None
) -> bool:
    """
    Update existing session data (or create if doesn't exist).
    
    FIX: This function now gracefully handles non-existent sessions by creating them.
    This prevents "Cannot update non-existent session" errors when update_session
    is called before create_session in concurrent flows.
    
    Args:
        key: Session key
        updates: Fields to update (merged with existing)
        ttl_seconds: Extend TTL (uses SESSION_TTL_SECONDS if None)
    
    Returns:
        bool: Success status
    
    Example:
        await update_session(
            'call_session:abc123:apollo',
            {
                'detected_intent': 'booking',
                'sentiment': 'positive'
            }
        )
    """
    
    try:
        # Get existing
        existing = await get_session(key)
        if not existing:
            # Session doesn't exist - create with initial updates
            logger.debug(f"[Redis] Session doesn't exist yet, creating with updates: {key}")
            existing = {}
        
        # Merge updates
        existing.update(updates)
        
        # Store updated (or newly created)
        return await set_session(key, existing, ttl_seconds)
    
    except Exception as e:
        logger.error(f"[Redis] Error updating session: {e}")
        return False


async def delete_session(key: str) -> bool:
    """
    Delete session from Redis
    
    Args:
        key: Session key
    
    Returns:
        bool: Success status (True if deleted, False if not found)
    
    Example:
        await delete_session('call_session:abc123:apollo')
    """
    
    try:
        client = get_client()
        result = await client.delete(key)
        
        if result:
            logger.debug(f"[Redis] ✅ Deleted session: {key}")
        else:
            logger.warning(f"[Redis] Session not found for deletion: {key}")
        
        return bool(result)
    
    except Exception as e:
        logger.error(f"[Redis] Error deleting session: {e}")
        return False


async def get_session_ttl(key: str) -> Optional[int]:
    """
    Get remaining TTL for a session key
    
    Args:
        key: Session key
        
    Returns:
        Remaining seconds, None if key doesn't exist or no expiration
    
    Example:
        ttl = await get_session_ttl('call_session:abc123:apollo')
        if ttl:
            print(f"Session expires in {ttl} seconds")
    """
    
    try:
        client = get_client()
        ttl = await client.ttl(key)
        
        if ttl == -1:
            # Key exists but no expiration
            return None
        elif ttl == -2:
            # Key doesn't exist
            return None
        
        return ttl
    
    except Exception as e:
        logger.error(f"[Redis] Error getting TTL: {e}")
        return None


async def refresh_session(key: str, ttl_seconds: int = None) -> bool:
    """
    Refresh session TTL without modifying data
    
    Args:
        key: Session key
        ttl_seconds: New TTL (uses SESSION_TTL_SECONDS if None)
    
    Returns:
        bool: Success status
    
    Example:
        await refresh_session('call_session:abc123:apollo', ttl_seconds=3600)
    """
    
    try:
        client = get_client()
        ttl = ttl_seconds or SESSION_TTL_SECONDS
        
        # Extend expiration
        result = await client.expire(key, ttl)
        
        if result:
            logger.debug(f"[Redis] ✅ Refreshed session TTL: {key}")
        else:
            logger.warning(f"[Redis] Session not found for refresh: {key}")
        
        return bool(result)
    
    except Exception as e:
        logger.error(f"[Redis] Error refreshing session: {e}")
        return False


async def list_sessions(pattern: str = "session:*") -> list:
    """
    List all sessions matching pattern
    
    Args:
        pattern: Redis key pattern (e.g., "session:*", "call_session:*")
        
    Returns:
        List of matching keys
    
    Example:
        # Get all call sessions for a tenant
        calls = await list_sessions("call_session:*:apollo")
        
        # Get all sessions
        all_sessions = await list_sessions()
    """
    
    try:
        client = get_client()
        keys = await client.keys(pattern)
        return keys or []
    
    except Exception as e:
        logger.error(f"[Redis] Error listing sessions: {e}")
        return []


async def get_health_status() -> dict:
    """
    Check Redis connection health
    
    PHASE 5 FIX: Use correct Redis client for health check
    - Use get_client() to ensure we have an initialized client
    - Verify client is not None before proceeding
    - Return detailed health info on success
    
    Returns:
        dict: Health status with connection info
    
    Example:
        status = await get_health_status()
        print(f"Redis status: {status['status']}")
    """
    
    try:
        # PHASE 5 FIX: Get client and verify it's initialized
        if not redis_client:
            return {
                "status": "disconnected",
                "message": "Client not initialized. Call init_redis() first.",
                "host": REDIS_HOST,
                "port": REDIS_PORT,
                "db": REDIS_DB,
            }
        
        client = redis_client  # Use the global client directly
        
        # Ping Redis to check health
        result = await client.ping()
        
        if result:
            # Get detailed info about Redis instance
            info = await client.info()
            
            return {
                "status": "healthy",
                "message": "Redis connection is healthy",
                "host": REDIS_HOST,
                "port": REDIS_PORT,
                "db": REDIS_DB,
                "connected_clients": info.get("connected_clients"),
                "used_memory_human": info.get("used_memory_human"),
                "redis_version": info.get("redis_version"),
                "uptime_seconds": info.get("uptime_in_seconds"),
                "total_commands_processed": info.get("total_commands_processed"),
            }
        else:
            return {
                "status": "unhealthy",
                "message": "Redis PING failed - connection may be down",
                "host": REDIS_HOST,
                "port": REDIS_PORT,
                "db": REDIS_DB,
            }
    
    except ConnectionError as e:
        logger.error(f"[Redis] Connection error in health check: {e}")
        return {
            "status": "unhealthy",
            "error": f"Connection failed: {str(e)}",
            "host": REDIS_HOST,
            "port": REDIS_PORT,
            "db": REDIS_DB,
        }
    except Exception as e:
        logger.error(f"[Redis] Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "host": REDIS_HOST,
            "port": REDIS_PORT,
            "db": REDIS_DB,
        }


# Session key builders (helpers)
def build_call_session_key(call_id: str, tenant_code: str = None) -> str:
    """Build call session key"""
    if tenant_code:
        return f"{CALL_SESSION_PREFIX}:{call_id}:{tenant_code}"
    return f"{CALL_SESSION_PREFIX}:{call_id}"


def build_agent_session_key(agent_id: int, tenant_code: str = None) -> str:
    """Build agent session key"""
    if tenant_code:
        return f"{AGENT_SESSION_PREFIX}:{agent_id}:{tenant_code}"
    return f"{AGENT_SESSION_PREFIX}:{agent_id}"


def build_tenant_session_key(tenant_id: int) -> str:
    """Build tenant session key"""
    return f"{TENANT_SESSION_PREFIX}:{tenant_id}"


# Convenience functions for common patterns
async def save_call_session(
    call_id: str,
    tenant_code: str,
    session_data: Dict[str, Any],
    ttl_seconds: int = None
) -> bool:
    """Save call session with standard key format"""
    key = build_call_session_key(call_id, tenant_code)
    return await set_session(key, session_data, ttl_seconds)


async def get_call_session(
    call_id: str,
    tenant_code: str = None
) -> Optional[Dict[str, Any]]:
    """Retrieve call session with standard key format"""
    key = build_call_session_key(call_id, tenant_code)
    return await get_session(key)


async def update_call_session(
    call_id: str,
    tenant_code: str,
    updates: Dict[str, Any],
    ttl_seconds: int = None
) -> bool:
    """Update call session with standard key format"""
    key = build_call_session_key(call_id, tenant_code)
    return await update_session(key, updates, ttl_seconds)


async def delete_call_session(
    call_id: str,
    tenant_code: str = None
) -> bool:
    """Delete call session with standard key format"""
    key = build_call_session_key(call_id, tenant_code)
    return await delete_session(key)
