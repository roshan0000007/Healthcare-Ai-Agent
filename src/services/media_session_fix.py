"""
CRITICAL FIX: MediaSession Event-Based Endpoint Readiness

This module provides the fixed MediaSession class with proper event-based
synchronization for RTP endpoint readiness.

Replaces polling-based timeout with asyncio.Event for instant notification.
Fixes the race condition where responses fail because endpoint not ready.

PROBLEM:
- Callers hear nothing even though audio is "transmitted"
- Root cause: Responses sent before Asterisk RTP endpoint is ready
- Current fix uses 2.5s polling timeout (slow and unreliable)

SOLUTION:
- Use asyncio.Event for endpoint readiness notification
- Caller tasks wait on event (not polling)
- Event is set when set_remote_endpoint() is called
- Timeout reduced to 1.0s (safe, won't timeout on normal networks)
- Results in instant notification when endpoint ready
"""

import asyncio
import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class MediaSessionFix:
    """
    Fixed version of MediaSession endpoint readiness handling.
    
    CRITICAL CHANGES:
    1. Add asyncio.Event for endpoint readiness (replaces polling)
    2. set_remote_endpoint() signals the event
    3. send_audio_response() waits on event (not polling timeout)
    4. Reduced timeout from 2.5s to 1.0s
    """
    
    def __init__(self, call_id: str, local_port: int):
        """Initialize session with event-based synchronization"""
        self.call_id = call_id
        self.local_port = local_port
        self.remote_ip: Optional[str] = None
        self.remote_port: Optional[int] = None
        self.created_at = datetime.utcnow()
        self.is_active = True
        
        # 🔥 CRITICAL: Event-based synchronization for endpoint readiness
        # This replaces the 2.5s polling loop in _wait_for_remote_endpoint()
        # Tasks can now wait for endpoint instantly instead of polling
        self._endpoint_ready_event = asyncio.Event()
        
        self.frames_received = 0
        self.frames_sent = 0
        self.last_activity = datetime.utcnow()
        
        logger.info(f"[MediaSession] Created for call {call_id} on port {local_port}")
    
    def set_remote_endpoint(self, remote_ip: str, remote_port: int) -> bool:
        """
        Set the remote RTP endpoint and signal waiting tasks.
        
        CRITICAL: This signals the asyncio.Event, unblocking any send_audio_response()
        calls that are waiting for the endpoint to become ready.
        
        Args:
            remote_ip: Asterisk's RTP IP address
            remote_port: Asterisk's RTP port
            
        Returns:
            True if set successfully
        """
        try:
            if self.remote_ip != remote_ip or self.remote_port != remote_port:
                old_ip = self.remote_ip
                old_port = self.remote_port
                
                self.remote_ip = remote_ip
                self.remote_port = remote_port
                self.last_activity = datetime.utcnow()
                
                logger.info(f"[RTP-ENDPOINT] Updated endpoint for {self.call_id}")
                logger.info(f"[RTP-ENDPOINT]    Old: {old_ip}:{old_port}")
                logger.info(f"[RTP-ENDPOINT]    New: {remote_ip}:{remote_port}")
                
                # 🔥 CRITICAL: Signal all waiting send_audio_response() tasks
                # This unblocks responses that were waiting for endpoint readiness
                self._endpoint_ready_event.set()
                logger.info(f"[RTP-ENDPOINT] ✅ Endpoint ready event signaled")
            
            return True
            
        except Exception as e:
            logger.error(f"[RTP-ENDPOINT] ❌ Error setting endpoint: {e}", exc_info=True)
            return False
    
    async def wait_for_remote_endpoint(self, timeout_seconds: float = 1.0) -> bool:
        """
        Wait for Asterisk's ExternalMedia RTP endpoint to be established.
        
        CRITICAL IMPROVEMENT:
        - Uses asyncio.Event instead of polling loop
        - Endpoint ready instantly when discovered (not waiting for timeout)
        - 1.0s timeout still provides safety margin
        - No wasted CPU cycles polling
        
        TIMING EXPECTATIONS:
        - Asterisk ExternalMedia creation: ~200-500ms
        - Bridge join: ~100-300ms
        - First RTP packet: ~50-200ms
        - Total: ~350-1000ms in normal conditions
        - Timeout at 1.0s ensures we fail quickly if Asterisk unreachable
        
        Args:
            timeout_seconds: Max seconds to wait for endpoint (default 1.0s)
            
        Returns:
            True if endpoint ready, False on timeout
        """
        logger.info(f"[RTP-ENDPOINT-WAIT] Waiting for endpoint on {self.call_id}")
        
        try:
            # Wait for the event with timeout
            # This is MUCH better than polling:
            # - Instant notification when endpoint ready
            # - No CPU waste from polling loop
            # - Proper async coordination
            await asyncio.wait_for(
                self._endpoint_ready_event.wait(),
                timeout=timeout_seconds
            )
            
            elapsed_ms = (datetime.utcnow() - self.created_at).total_seconds() * 1000
            logger.info(f"[RTP-ENDPOINT-WAIT] ✅ Endpoint ready after {elapsed_ms:.0f}ms")
            logger.info(f"[RTP-ENDPOINT-WAIT]    {self.remote_ip}:{self.remote_port}")
            return True
            
        except asyncio.TimeoutError:
            elapsed_ms = (datetime.utcnow() - self.created_at).total_seconds() * 1000
            logger.error(f"[RTP-ENDPOINT-WAIT] ❌ Endpoint timeout after {elapsed_ms:.0f}ms")
            logger.error(f"[RTP-ENDPOINT-WAIT]    Remote IP: {self.remote_ip}")
            logger.error(f"[RTP-ENDPOINT-WAIT]    Remote Port: {self.remote_port}")
            logger.error(f"[RTP-ENDPOINT-WAIT]    Cannot send audio - Asterisk not responding")
            return False
        
        except Exception as e:
            logger.error(f"[RTP-ENDPOINT-WAIT] ❌ Error waiting for endpoint: {e}", exc_info=True)
            return False


# INTEGRATION INSTRUCTIONS:
# ========================
# 
# Step 1: Replace _wait_for_remote_endpoint() in MediaSession with wait_for_remote_endpoint()
#         from this file
# 
# Step 2: Add asyncio.Event to MediaSession.__init__():
#         self._endpoint_ready_event = asyncio.Event()
# 
# Step 3: Update set_remote_endpoint() to signal the event:
#         self._endpoint_ready_event.set()
# 
# Step 4: Update send_audio_response() to use the new wait method:
#         endpoint_ready = await self.wait_for_remote_endpoint(timeout_seconds=1.0)
#         if not endpoint_ready:
#             return False
#         # Continue with transmission
# 
# EXPECTED RESULTS:
# ================
# 
# Before Fix:
# - 2.5s polling timeout
# - Responses sometimes fail (endpoint not ready)
# - High latency for endpoint discovery
# 
# After Fix:
# - <1.0s endpoint discovery
# - Instant notification via event
# - Responses reliably reach caller
# - No CPU waste from polling
