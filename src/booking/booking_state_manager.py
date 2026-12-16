"""
Booking State Manager - Redis session state tracking

Handles:
- Saving booking session to Redis for persistence
- Loading booking session from Redis
- Clearing completed sessions
- TTL management (30-minute sessions)
"""

import logging
import json
from typing import Optional
from datetime import datetime, timedelta

from .booking_models import BookingSession, BookingState

logger = logging.getLogger(__name__)


class BookingStateManager:
    """Manager for booking session state in Redis"""
    
    # Session TTL: 30 minutes
    DEFAULT_TTL = 1800
    
    # Redis key prefix
    KEY_PREFIX = "booking"
    
    @staticmethod
    def get_session_key(call_id: str) -> str:
        """Get Redis key for a booking session"""
        return f"{BookingStateManager.KEY_PREFIX}:{call_id}"
    
    @staticmethod
    def save_session(
        booking_session: BookingSession,
        redis_client,
        ttl: int = DEFAULT_TTL,
    ) -> bool:
        """
        Save booking session to Redis
        
        Args:
            booking_session: BookingSession to save
            redis_client: Redis client instance
            ttl: Time to live in seconds (default: 30 min)
        
        Returns:
            True if saved successfully
        """
        try:
            session_key = BookingStateManager.get_session_key(
                booking_session.booking_state.call_id
            )
            
            # Serialize session to JSON
            json_data = booking_session.to_json()
            
            # Store with TTL
            redis_client.setex(session_key, ttl, json_data)
            
            logger.info(f"[BookingStateManager] ✅ Session saved to Redis: {session_key} (TTL: {ttl}s)")
            return True
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error saving session: {e}", exc_info=True)
            return False
    
    @staticmethod
    def load_session(
        call_id: str,
        redis_client,
    ) -> Optional[BookingSession]:
        """
        Load booking session from Redis
        
        Args:
            call_id: Call ID to look up
            redis_client: Redis client instance
        
        Returns:
            BookingSession if found, None otherwise
        """
        try:
            session_key = BookingStateManager.get_session_key(call_id)
            
            # Get from Redis
            json_data = redis_client.get(session_key)
            
            if not json_data:
                logger.info(f"[BookingStateManager] ℹ️ No session found: {session_key}")
                return None
            
            # Decode if bytes
            if isinstance(json_data, bytes):
                json_data = json_data.decode('utf-8')
            
            # Deserialize
            booking_session = BookingSession.from_json(json_data, session_key)
            
            logger.info(f"[BookingStateManager] ✅ Session loaded from Redis: {session_key}")
            return booking_session
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error loading session: {e}", exc_info=True)
            return None
    
    @staticmethod
    def clear_session(
        call_id: str,
        redis_client,
    ) -> bool:
        """
        Clear booking session from Redis (after booking complete or expired)
        
        Args:
            call_id: Call ID
            redis_client: Redis client instance
        
        Returns:
            True if cleared successfully
        """
        try:
            session_key = BookingStateManager.get_session_key(call_id)
            
            redis_client.delete(session_key)
            
            logger.info(f"[BookingStateManager] ✅ Session cleared: {session_key}")
            return True
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error clearing session: {e}", exc_info=True)
            return False
    
    @staticmethod
    def extend_session_ttl(
        call_id: str,
        redis_client,
        ttl: int = DEFAULT_TTL,
    ) -> bool:
        """
        Extend session TTL (called on each user interaction)
        
        Args:
            call_id: Call ID
            redis_client: Redis client instance
            ttl: New TTL in seconds
        
        Returns:
            True if extended successfully
        """
        try:
            session_key = BookingStateManager.get_session_key(call_id)
            
            # Update TTL
            result = redis_client.expire(session_key, ttl)
            
            if result:
                logger.info(f"[BookingStateManager] ✅ Session TTL extended: {session_key}")
                return True
            else:
                logger.warning(f"[BookingStateManager] ⚠️ Session not found for TTL extension: {session_key}")
                return False
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error extending TTL: {e}", exc_info=True)
            return False
    
    @staticmethod
    def session_exists(
        call_id: str,
        redis_client,
    ) -> bool:
        """
        Check if session exists in Redis
        
        Args:
            call_id: Call ID
            redis_client: Redis client instance
        
        Returns:
            True if session exists
        """
        try:
            session_key = BookingStateManager.get_session_key(call_id)
            exists = redis_client.exists(session_key)
            return bool(exists)
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error checking session: {e}", exc_info=True)
            return False
    
    @staticmethod
    def get_session_ttl(
        call_id: str,
        redis_client,
    ) -> Optional[int]:
        """
        Get remaining TTL for a session in seconds
        
        Args:
            call_id: Call ID
            redis_client: Redis client instance
        
        Returns:
            Remaining TTL in seconds, or None if session not found
        """
        try:
            session_key = BookingStateManager.get_session_key(call_id)
            ttl = redis_client.ttl(session_key)
            
            if ttl == -1:
                # Key exists but has no TTL
                return None
            elif ttl == -2:
                # Key doesn't exist
                return None
            else:
                return ttl
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error getting TTL: {e}", exc_info=True)
            return None
    
    @staticmethod
    def get_all_active_sessions(redis_client) -> list:
        """
        Get all active booking sessions
        
        **Warning**: This can be slow with many sessions
        
        Args:
            redis_client: Redis client instance
        
        Returns:
            List of (call_id, session_data) tuples
        """
        try:
            pattern = f"{BookingStateManager.KEY_PREFIX}:*"
            keys = redis_client.keys(pattern)
            
            sessions = []
            for key in keys:
                if isinstance(key, bytes):
                    key = key.decode('utf-8')
                
                call_id = key.split(":", 1)[1]
                json_data = redis_client.get(key)
                
                if json_data:
                    if isinstance(json_data, bytes):
                        json_data = json_data.decode('utf-8')
                    
                    sessions.append((call_id, json_data))
            
            logger.info(f"[BookingStateManager] Found {len(sessions)} active sessions")
            return sessions
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error getting active sessions: {e}", exc_info=True)
            return []
    
    @staticmethod
    def cleanup_expired_sessions(redis_client) -> int:
        """
        Clean up expired sessions (optional - Redis handles TTL automatically)
        
        Args:
            redis_client: Redis client instance
        
        Returns:
            Number of sessions cleaned
        """
        try:
            # Redis automatically removes expired keys, so this is mostly for logging
            pattern = f"{BookingStateManager.KEY_PREFIX}:*"
            keys = redis_client.keys(pattern)
            
            count = 0
            for key in keys:
                ttl = redis_client.ttl(key)
                if ttl == -2:  # Key doesn't exist (already expired)
                    count += 1
            
            if count > 0:
                logger.info(f"[BookingStateManager] Cleaned {count} expired sessions")
            
            return count
        
        except Exception as e:
            logger.error(f"[BookingStateManager] ❌ Error cleaning sessions: {e}", exc_info=True)
            return 0


def get_booking_state_manager() -> type:
    """Get booking state manager class"""
    return BookingStateManager
