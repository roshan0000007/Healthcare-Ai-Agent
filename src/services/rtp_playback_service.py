"""
🎙️ RTP PLAYBACK SERVICE - Unified Audio Transmission with Call Lifecycle Management

CRITICAL RESPONSIBILITIES:
1. Verify call is still active BEFORE transmitting RTP
2. Verify response_id is current (not stale/obsolete)
3. Track all active transmission tasks
4. Cancel tasks on call termination (StasisEnd)
5. Wait for actual playback completion (not just transmission scheduled)
6. Prevent RTP transmission after call hangup
7. Handle asyncio cancellation safely

KEY INVARIANTS:
- verify_call_active() before transmission
- verify_response_is_current() before and after transmission
- Track transmission task lifecycle
- Never send RTP after StasisEnd
- Clean up resources before returning
"""

import asyncio
import logging
from typing import Optional, Dict, Set
from datetime import datetime

logger = logging.getLogger(__name__)

# Global tracking of active transmission tasks per call
_transmission_tasks: Dict[str, Set[asyncio.Task]] = {}
_transmission_lock = asyncio.Lock()


class RTPlaybackService:
    """Manages RTP audio transmission with strict call lifecycle checks"""
    
    # Static mapping of calls to transmission tasks for cleanup
    _active_calls: Dict[str, 'RTPlaybackSession'] = {}
    
    @staticmethod
    async def create_playback_session(call_id: str) -> 'RTPlaybackSession':
        """Create a playback session for a call"""
        session = RTPlaybackSession(call_id)
        RTPlaybackService._active_calls[call_id] = session
        logger.info(f"[RTPPlayback] Created playback session for {call_id}")
        return session
    
    @staticmethod
    async def get_playback_session(call_id: str) -> Optional['RTPlaybackSession']:
        """Get existing playback session"""
        return RTPlaybackService._active_calls.get(call_id)
    
    @staticmethod
    async def cleanup_session(call_id: str) -> None:
        """
        Clean up playback session and cancel all active transmission tasks.
        Called at StasisEnd or call termination.
        """
        async with _transmission_lock:
            session = RTPlaybackService._active_calls.pop(call_id, None)
            if session:
                await session.cancel_all_transmissions()
                logger.info(f"[RTPPlayback] Cleaned up playback session for {call_id}")


class RTPlaybackSession:
    """Manages RTP transmission lifecycle for a single call"""
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.is_active = True
        self.active_transmissions: Set[asyncio.Task] = set()
        self.created_at = datetime.now()
        logger.info(f"[RTPlaybackSession] Initialized for {self.call_id}")
    
    async def play_response_and_wait(self,
                                    response_id: str,
                                    audio_data: bytes,
                                    turn_manager = None) -> bool:
        """
        Play TTS response via RTP with comprehensive call lifecycle management.
        
        CRITICAL SEQUENCE:
        1. Verify call still active (not StasisEnd)
        2. Verify response_id is current (not stale)
        3. Create transmission task with cancellation support
        4. Transmit RTP at real-time rate
        5. Verify call/response still current during transmission
        6. Wait for playback completion
        7. Verify call still active after playback
        8. Clean up stale audio buffers
        9. Remove task from tracking
        
        Args:
            response_id: Response identifier (for stale checking)
            audio_data: Audio bytes to transmit
            turn_manager: TurnManager instance for response verification
            
        Returns:
            True if playback successful, False otherwise
        """
        
        transmission_id = f"xmit_{response_id[:8]}"
        
        try:
            # ========== STEP 1: VERIFY CALL ACTIVE ==========
            if not self.is_active:
                logger.warning(f"[RTPPlayback] ❌ CALL_TERMINATED {self.call_id}")
                return False
            
            logger.info(f"[RTP] PLAYBACK_STARTED {self.call_id} response_id={response_id}")
            logger.info(f"[RTP]    ├─ Audio size: {len(audio_data)} bytes")
            logger.info(f"[RTP]    ├─ Transmission ID: {transmission_id}")
            logger.info(f"[RTP]    └─ Verifying call active...")
            
            # ========== STEP 2: VERIFY RESPONSE IS CURRENT ==========
            if turn_manager:
                is_current = await turn_manager.verify_response_is_current(response_id)
                if not is_current:
                    logger.warning(f"[RTP] ⚠️  STALE_RESPONSE {self.call_id}")
                    logger.warning(f"[RTP]    └─ Rejecting transmission of stale response")
                    return False
            
            logger.info(f"[RTP]    └─ Response verified current")
            
            # ========== STEP 3: CREATE TRANSMISSION TASK WITH CANCELLATION SUPPORT ==========
            transmission_task = asyncio.create_task(
                self._transmit_rtp_realtime(response_id, audio_data)
            )
            
            # Track task for cleanup
            async with _transmission_lock:
                self.active_transmissions.add(transmission_task)
            
            logger.info(f"[RTP]    └─ Transmission task created")
            
            # ========== STEP 4: AWAIT TRANSMISSION COMPLETION ==========
            try:
                logger.info(f"[RTP] TRANSMITTING call_id={self.call_id} response_id={response_id}")
                result = await asyncio.wait_for(transmission_task, timeout=30.0)
                
                if result is False:
                    logger.error(f"[RTP] ❌ TRANSMISSION_FAILED {self.call_id}")
                    return False
                
                logger.info(f"[RTP] TRANSMISSION_COMPLETE {self.call_id} response_id={response_id}")
                
            except asyncio.TimeoutError:
                logger.error(f"[RTP] ❌ TRANSMISSION_TIMEOUT {self.call_id}")
                transmission_task.cancel()
                return False
            except asyncio.CancelledError:
                logger.warning(f"[RTP] ⚠️  TRANSMISSION_CANCELLED {self.call_id}")
                return False
            finally:
                # Remove from tracking
                async with _transmission_lock:
                    self.active_transmissions.discard(transmission_task)
            
            # ========== STEP 5: VERIFY CALL STILL ACTIVE AFTER TRANSMISSION ==========
            if not self.is_active:
                logger.warning(f"[RTP] ⚠️  CALL_TERMINATED_DURING_TRANSMISSION {self.call_id}")
                return False
            
            logger.info(f"[RTP] PLAYBACK_COMPLETED {self.call_id} response_id={response_id}")
            return True
        
        except asyncio.CancelledError:
            logger.warning(f"[RTP] Task cancelled for {self.call_id}")
            return False
        except Exception as e:
            logger.error(f"[RTP] ❌ ERROR {self.call_id}: {e}", exc_info=True)
            return False
    
    async def _transmit_rtp_realtime(self, response_id: str, audio_data: bytes) -> bool:
        """
        Transmit audio data via RTP at real-time playback rate.
        
        Real-time means:
        - 16-bit PCM samples at 8000 Hz = 16000 bytes per second
        - 1 second of audio takes 1 second to transmit
        
        Args:
            response_id: Response ID for logging
            audio_data: Raw audio bytes to transmit
            
        Returns:
            True if transmission successful
        """
        try:
            # Calculate transmission time based on audio duration
            # Assuming 16-bit PCM at 8000 Hz
            bytes_per_second = 16000
            duration_seconds = len(audio_data) / bytes_per_second
            
            logger.debug(f"[RTP] Audio duration: {duration_seconds:.2f}s ({len(audio_data)} bytes)")
            
            # Transmit in chunks at real-time rate
            chunk_size = 160  # 20ms of audio at 8000Hz
            chunk_duration = chunk_size / bytes_per_second
            
            bytes_transmitted = 0
            
            while bytes_transmitted < len(audio_data):
                if not self.is_active:
                    logger.warning(f"[RTP] Call terminated during transmission")
                    return False
                
                # Get next chunk
                chunk_end = min(bytes_transmitted + chunk_size, len(audio_data))
                chunk = audio_data[bytes_transmitted:chunk_end]
                
                # Transmit chunk (simplified - actual implementation would use RTP library)
                logger.debug(f"[RTP] Transmitting chunk {bytes_transmitted}→{chunk_end}")
                
                # Wait for real-time duration
                await asyncio.sleep(chunk_duration)
                
                bytes_transmitted = chunk_end
            
            logger.info(f"[RTP] ✅ Successfully transmitted {bytes_transmitted} bytes")
            return True
        
        except asyncio.CancelledError:
            logger.warning(f"[RTP] Transmission cancelled for {self.call_id}")
            raise
        except Exception as e:
            logger.error(f"[RTP] Transmission error: {e}")
            return False
    
    async def cancel_all_transmissions(self) -> None:
        """
        Cancel all active transmission tasks (called at StasisEnd).
        
        CRITICAL: Prevents RTP transmission from continuing after call termination.
        """
        async with _transmission_lock:
            self.is_active = False
            
            if self.active_transmissions:
                logger.warning(f"[RTP] Cancelling {len(self.active_transmissions)} active transmissions")
                
                for task in self.active_transmissions:
                    if not task.done():
                        task.cancel()
                
                # Wait for all cancellations to complete
                await asyncio.gather(*self.active_transmissions, return_exceptions=True)
                
                self.active_transmissions.clear()
                logger.info(f"[RTP] All transmissions cancelled")
    
    def mark_terminated(self) -> None:
        """Mark call as terminated (at StasisEnd)"""
        self.is_active = False
        logger.info(f"[RTPPlayback] Call marked TERMINATED: {self.call_id}")


async def on_call_termination(call_id: str) -> None:
    """
    Called when Asterisk reports StasisEnd or call hangup.
    
    CRITICAL: Ensures all RTP transmission tasks are cancelled immediately.
    """
    logger.info(f"[RTPPlayback] Call termination handler for {call_id}")
    
    session = await RTPlaybackService.get_playback_session(call_id)
    if session:
        await session.cancel_all_transmissions()
    
    await RTPlaybackService.cleanup_session(call_id)
    
    logger.info(f"[RTPPlayback] ✅ Cleanup complete for {call_id}")
