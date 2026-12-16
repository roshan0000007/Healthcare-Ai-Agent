"""
Response Lifecycle Tracker
Tracks response_id lifecycle and prevents duplicate responses

Prevents the caller from hearing the same response twice:
- Each LLM response gets a unique response_id
- Tracks which responses have been successfully sent
- Prevents retransmission if already sent
- Cleans up after call ends

This fixes issues where:
1. Network delays cause timeout → retries
2. Retries send same response again
3. Caller hears response twice (echo effect)
"""

import logging
import uuid
from typing import Dict, Optional, Set
from datetime import datetime, timedelta
import redis

logger = logging.getLogger(__name__)


class ResponseLifecycleTracker:
    """
    Tracks response lifecycle per call
    
    States:
    - PENDING: Generated, waiting to send
    - SENDING: RTP transmission in progress
    - SENT: Successfully transmitted
    - PLAYED: Caller heard it (optional confirmation)
    - FAILED: Transmission failed
    - EXPIRED: Too old to retry
    """
    
    def __init__(self, call_id: str, redis_client: Optional[redis.Redis] = None):
        self.call_id = call_id
        self.redis_client = redis_client
        self.local_responses: Dict[str, Dict] = {}  # Fallback if Redis unavailable
        self.logger = logger
    
    def generate_response_id(self) -> str:
        """Generate unique response_id"""
        response_id = str(uuid.uuid4())
        self.logger.info(f"[ResponseLifecycle] Generated response_id: {response_id} for {self.call_id}")
        return response_id
    
    def start_sending(self, response_id: str, response_text: str, metadata: Optional[Dict] = None) -> bool:
        """
        Mark response as SENDING
        
        Returns:
            True if OK to send, False if already sent
        """
        try:
            status_key = f"response:{self.call_id}:{response_id}:status"
            metadata_key = f"response:{self.call_id}:{response_id}:metadata"
            
            # Check if already sent
            if self.redis_client:
                current_status = self.redis_client.get(status_key)
                if current_status:
                    current_status = current_status.decode('utf-8')
                    if current_status in ["SENT", "PLAYING"]:
                        self.logger.warning(f"[ResponseLifecycle] ⚠️ Duplicate send attempt: {response_id} already {current_status}")
                        return False
                
                # Mark as SENDING
                self.redis_client.setex(status_key, 3600, "SENDING")  # 1-hour TTL
                
                # Store metadata
                if metadata:
                    import json
                    self.redis_client.setex(metadata_key, 3600, json.dumps({
                        **metadata,
                        "created_at": datetime.utcnow().isoformat(),
                        "response_text": response_text[:200],  # First 200 chars only
                    }))
            else:
                # Fallback: use local dict
                if response_id in self.local_responses:
                    if self.local_responses[response_id].get("status") in ["SENT", "PLAYING"]:
                        self.logger.warning(f"[ResponseLifecycle] ⚠️ Duplicate send attempt: {response_id} already sent")
                        return False
                
                self.local_responses[response_id] = {
                    "status": "SENDING",
                    "text": response_text[:200],
                    "metadata": metadata or {},
                    "created_at": datetime.utcnow().isoformat(),
                }
            
            self.logger.info(f"[ResponseLifecycle] ✅ Response marked SENDING: {response_id}")
            return True
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error marking response SENDING: {e}")
            return True  # Assume OK if storage fails
    
    def mark_sent(self, response_id: str) -> bool:
        """
        Mark response as SENT (transmitted to RTP successfully)
        
        Returns:
            True if marked successfully
        """
        try:
            status_key = f"response:{self.call_id}:{response_id}:status"
            
            if self.redis_client:
                self.redis_client.setex(status_key, 3600, "SENT")
            else:
                if response_id in self.local_responses:
                    self.local_responses[response_id]["status"] = "SENT"
            
            self.logger.info(f"[ResponseLifecycle] ✅ Response marked SENT: {response_id}")
            return True
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error marking response SENT: {e}")
            return False
    
    def mark_played(self, response_id: str) -> bool:
        """
        Mark response as PLAYED (caller heard it - optional)
        
        Returns:
            True if marked successfully
        """
        try:
            status_key = f"response:{self.call_id}:{response_id}:status"
            
            if self.redis_client:
                self.redis_client.setex(status_key, 3600, "PLAYED")
            else:
                if response_id in self.local_responses:
                    self.local_responses[response_id]["status"] = "PLAYED"
            
            self.logger.info(f"[ResponseLifecycle] ✅ Response marked PLAYED: {response_id}")
            return True
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error marking response PLAYED: {e}")
            return False
    
    def mark_failed(self, response_id: str, error: str) -> bool:
        """
        Mark response as FAILED
        
        Returns:
            True if marked successfully
        """
        try:
            status_key = f"response:{self.call_id}:{response_id}:status"
            error_key = f"response:{self.call_id}:{response_id}:error"
            
            if self.redis_client:
                self.redis_client.setex(status_key, 3600, "FAILED")
                self.redis_client.setex(error_key, 3600, error)
            else:
                if response_id in self.local_responses:
                    self.local_responses[response_id]["status"] = "FAILED"
                    self.local_responses[response_id]["error"] = error
            
            self.logger.warning(f"[ResponseLifecycle] ⚠️ Response marked FAILED: {response_id} - {error}")
            return True
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error marking response FAILED: {e}")
            return False
    
    def get_status(self, response_id: str) -> Optional[str]:
        """Get current status of response"""
        try:
            status_key = f"response:{self.call_id}:{response_id}:status"
            
            if self.redis_client:
                status = self.redis_client.get(status_key)
                return status.decode('utf-8') if status else None
            else:
                if response_id in self.local_responses:
                    return self.local_responses[response_id].get("status")
            
            return None
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error getting response status: {e}")
            return None
    
    def cleanup(self) -> bool:
        """Clean up all responses for this call after call ends"""
        try:
            if self.redis_client:
                # Get all response keys for this call
                pattern = f"response:{self.call_id}:*"
                keys = self.redis_client.keys(pattern)
                
                if keys:
                    deleted = self.redis_client.delete(*keys)
                    self.logger.info(f"[ResponseLifecycle] ✅ Cleaned up {deleted} response records for {self.call_id}")
            else:
                # Clear local dict
                self.local_responses.clear()
                self.logger.info(f"[ResponseLifecycle] ✅ Cleaned up local responses for {self.call_id}")
            
            return True
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error cleaning up responses: {e}")
            return False
    
    def get_summary(self) -> Dict:
        """Get summary of all responses"""
        try:
            summary = {
                "call_id": self.call_id,
                "total_responses": 0,
                "sent": 0,
                "played": 0,
                "failed": 0,
                "pending": 0,
            }
            
            if self.redis_client:
                pattern = f"response:{self.call_id}:*:status"
                keys = self.redis_client.keys(pattern)
                
                for key in keys:
                    status = self.redis_client.get(key).decode('utf-8')
                    summary["total_responses"] += 1
                    
                    if status == "SENT":
                        summary["sent"] += 1
                    elif status == "PLAYED":
                        summary["played"] += 1
                    elif status == "FAILED":
                        summary["failed"] += 1
                    elif status == "PENDING":
                        summary["pending"] += 1
            else:
                summary["total_responses"] = len(self.local_responses)
                for resp in self.local_responses.values():
                    status = resp.get("status", "UNKNOWN")
                    if status == "SENT":
                        summary["sent"] += 1
                    elif status == "PLAYED":
                        summary["played"] += 1
                    elif status == "FAILED":
                        summary["failed"] += 1
            
            return summary
        
        except Exception as e:
            self.logger.error(f"[ResponseLifecycle] Error getting summary: {e}")
            return {}


# Global trackers (one per call)
_lifecycle_trackers: Dict[str, ResponseLifecycleTracker] = {}


def get_response_lifecycle_tracker(call_id: str, redis_client: Optional[redis.Redis] = None) -> ResponseLifecycleTracker:
    """Get or create lifecycle tracker for call"""
    if call_id not in _lifecycle_trackers:
        _lifecycle_trackers[call_id] = ResponseLifecycleTracker(call_id, redis_client)
    return _lifecycle_trackers[call_id]


def cleanup_response_lifecycle_tracker(call_id: str) -> None:
    """Clean up tracker after call ends"""
    if call_id in _lifecycle_trackers:
        logger.info(f"[ResponseLifecycle] Logging summary for {call_id}")
        summary = _lifecycle_trackers[call_id].get_summary()
        logger.info(f"[ResponseLifecycle] Summary: {summary}")
        _lifecycle_trackers[call_id].cleanup()
        del _lifecycle_trackers[call_id]
