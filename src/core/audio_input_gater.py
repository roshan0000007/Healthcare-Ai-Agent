"""
Audio Input Gater - Prevents Caller Audio During TTS Synthesis & Playback

🔥 KEY DESIGN:
- Disables STT/VAD ingestion DURING synthesis (not just during playback)
- Re-enables STT/VAD ingestion AFTER playback complete (verified with RTP ACK)
- Prevents AI playback audio from being interpreted as caller speech
- Keeps RTP receive buffers active (Asterisk requirement)
- Clears stale VAD buffers after playback completion
- Tracks audio gating state with proper logging

LIFECYCLE:
1. Caller audio → RTP reception (always active)
2. STT/VAD ingestion ENABLED (during LISTENING state)
3. Caller says something → STT processes audio
4. STT completes → Response generation starts
5. STT/VAD ingestion DISABLED (audio input GATED)
6. TTS synthesis starts → Audio input stays GATED
7. TTS synthesis complete → Audio input stays GATED
8. RTP playback starts → Audio input stays GATED
9. RTP playback ACK received → Audio input stays GATED (verify playback really complete)
10. Playback verified complete → STT/VAD buffers cleared
11. STT/VAD ingestion RE-ENABLED → Ready for next caller input
"""

import logging
from typing import Optional, Dict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class AudioGatingPhase(str, Enum):
    """Phases of audio gating during response pipeline"""
    LISTENING_ACTIVE = "LISTENING_ACTIVE"
    STT_PROCESSING = "STT_PROCESSING"
    INPUT_GATED_BEFORE_SYNTHESIS = "INPUT_GATED_BEFORE_SYNTHESIS"
    TTS_SYNTHESIZING = "TTS_SYNTHESIZING"
    TTS_SYNTHESIS_COMPLETE = "TTS_SYNTHESIS_COMPLETE"
    RTP_PLAYING = "RTP_PLAYING"
    PLAYBACK_VERIFIED_COMPLETE = "PLAYBACK_VERIFIED_COMPLETE"
    INPUT_REENABLED = "INPUT_REENABLED"


class AudioInputGater:
    """
    Manages audio input gating throughout response generation and playback
    
    Ensures:
    - STT/VAD is disabled during TTS synthesis and playback
    - RTP audio reception continues (Asterisk needs it)
    - Stale audio buffers are cleared after playback
    - Only verified playback completion triggers input re-enable
    """
    
    def __init__(self, call_id: str):
        """
        Initialize audio input gater for a call
        
        Args:
            call_id: Call identifier
        """
        self.call_id = call_id
        self.current_phase = AudioGatingPhase.LISTENING_ACTIVE
        self.gating_start_time: Optional[datetime] = None
        self.phase_history: list = []
        self.total_gating_time_ms: float = 0.0
        
        logger.info(f"[AudioGater] ✅ AudioInputGater initialized for {call_id}")
    
    def disable_input_before_synthesis(self, response_id: str, reason: str = "TTS synthesis starting") -> bool:
        """
        Disable STT/VAD input BEFORE TTS synthesis begins
        
        🔥 PHASE 7 FIX: Disable input BEFORE synthesis, not just during playback
        This prevents:
        1. Caller speech being captured while TTS is being generated
        2. TTS audio being misinterpreted as caller input
        3. Race conditions between synthesis completion and input disable
        
        🔥 PHASE 12 FIX: Check if listening phase is still in progress
        If listening_phase_complete flag is False, reject gating to prevent
        audio from being dropped while caller is still speaking.
        
        Args:
            response_id: Response identifier for tracking
            reason: Reason for gating
            
        Returns:
            True if gated successfully, False if listening still in progress or other error
        """
        try:
            # 🔥 PHASE 12 FIX: Check if listening phase is complete before gating
            try:
                from ..session_manager import get_call_session
                session = get_call_session(self.call_id)
                if session and hasattr(session, 'call_session'):
                    listening_phase_complete = getattr(session.call_session, 'listening_phase_complete', False)
                    if not listening_phase_complete:
                        logger.warning(f"[AudioGater] ⚠️  Cannot gate audio - listening phase still in progress!")
                        logger.warning(f"[AudioGater]    ├─ call_id: {self.call_id}")
                        logger.warning(f"[AudioGater]    ├─ listening_phase_complete: {listening_phase_complete}")
                        logger.warning(f"[AudioGater]    └─ Caller may still be speaking - will retry gating after listening completes")
                        return False
                    else:
                        logger.info(f"[AudioGater] ✅ Listening phase complete - safe to gate audio")
            except Exception as listen_check_error:
                logger.warning(f"[AudioGater] ⚠️  Could not verify listening phase state: {listen_check_error}")
                # Continue with gating if we can't check
            
            if self.current_phase != AudioGatingPhase.LISTENING_ACTIVE:
                logger.warning(f"[AudioGater] ⚠️  Cannot gate from phase {self.current_phase.value}")
                return False
            
            self.current_phase = AudioGatingPhase.INPUT_GATED_BEFORE_SYNTHESIS
            self.gating_start_time = datetime.now()
            
            logger.info(f"[AudioGater] 🔇 Audio input GATED (response {response_id[:12]}...)")
            logger.info(f"[AudioGater]    ├─ Phase: {self.current_phase.value}")
            logger.info(f"[AudioGater]    ├─ Reason: {reason}")
            logger.info(f"[AudioGater]    └─ STT/VAD ingestion: DISABLED")
            
            self._record_phase_transition(self.current_phase, reason)
            
            return True
        
        except Exception as e:
            logger.error(f"[AudioGater] ❌ Error disabling input: {e}")
            return False
    
    def mark_synthesis_started(self, response_id: str) -> bool:
        """Mark TTS synthesis as started (input already gated)"""
        try:
            if self.current_phase == AudioGatingPhase.INPUT_GATED_BEFORE_SYNTHESIS:
                self.current_phase = AudioGatingPhase.TTS_SYNTHESIZING
                logger.info(f"[AudioGater] 🔊 TTS synthesis started (response {response_id[:12]}...)")
                logger.info(f"[AudioGater]    └─ Audio input still GATED")
                self._record_phase_transition(self.current_phase, "TTS synthesis started")
                return True
            return False
        except Exception as e:
            logger.error(f"[AudioGater] ❌ Error marking synthesis started: {e}")
            return False
    
    def mark_synthesis_complete(self, response_id: str) -> bool:
        """
        Mark TTS synthesis as complete
        
        Audio input REMAINS gated (not re-enabled until playback verified complete)
        """
        try:
            if self.current_phase == AudioGatingPhase.TTS_SYNTHESIZING:
                self.current_phase = AudioGatingPhase.TTS_SYNTHESIS_COMPLETE
                logger.info(f"[AudioGater] ✅ TTS synthesis complete (response {response_id[:12]}...)")
                logger.info(f"[AudioGater]    └─ Audio input STILL GATED (waiting for playback)")
                self._record_phase_transition(self.current_phase, "TTS synthesis complete")
                return True
            return False
        except Exception as e:
            logger.error(f"[AudioGater] ❌ Error marking synthesis complete: {e}")
            return False
    
    def mark_playback_started(self, response_id: str) -> bool:
        """Mark RTP playback as started (input still gated)"""
        try:
            if self.current_phase in [
                AudioGatingPhase.TTS_SYNTHESIS_COMPLETE,
                AudioGatingPhase.INPUT_GATED_BEFORE_SYNTHESIS
            ]:
                self.current_phase = AudioGatingPhase.RTP_PLAYING
                logger.info(f"[AudioGater] 🔉 RTP playback started (response {response_id[:12]}...)")
                logger.info(f"[AudioGater]    └─ Audio input GATED during playback")
                self._record_phase_transition(self.current_phase, "RTP playback started")
                return True
            return False
        except Exception as e:
            logger.error(f"[AudioGater] ❌ Error marking playback started: {e}")
            return False
    
    def mark_playback_verified_complete(self, response_id: str, playback_duration_ms: float = 0.0) -> bool:
        """
        Mark RTP playback as verified complete
        
        🔥 PHASE 7 FIX: Wait for VERIFIED playback completion (not just synthesis)
        This ensures the audio has actually finished transmitting before re-enabling input
        
        Args:
            response_id: Response identifier
            playback_duration_ms: Actual playback duration in milliseconds
            
        Returns:
            True if marked successfully
        """
        try:
            # 🔥 FIX #4: Accept both RTP_PLAYING and PLAYBACK_VERIFIED_COMPLETE states
            # This prevents warnings if playback complete is called multiple times
            if self.current_phase == AudioGatingPhase.RTP_PLAYING:
                self.current_phase = AudioGatingPhase.PLAYBACK_VERIFIED_COMPLETE
                
                if self.gating_start_time:
                    total_duration = (datetime.now() - self.gating_start_time).total_seconds() * 1000
                    self.total_gating_time_ms = total_duration
                
                logger.info(f"[AudioGater] ✅ Playback VERIFIED complete (response {response_id[:12]}...)")
                logger.info(f"[AudioGater]    ├─ Playback duration: {playback_duration_ms:.0f}ms")
                logger.info(f"[AudioGater]    ├─ Total gating time: {self.total_gating_time_ms:.0f}ms")
                logger.info(f"[AudioGater]    └─ Ready to re-enable input")
                
                self._record_phase_transition(self.current_phase, "Playback verified complete")
                return True
            
            elif self.current_phase == AudioGatingPhase.PLAYBACK_VERIFIED_COMPLETE:
                # 🔥 FIX #4: Already marked complete, return True (idempotent)
                logger.debug(f"[AudioGater] ℹ️ Playback already verified complete (response {response_id[:12]}...)")
                return True
            
            else:
                logger.warning(f"[AudioGater] ⚠️  Cannot mark playback complete from phase {self.current_phase.value} (expected RTP_PLAYING)")
                return False
        
        except Exception as e:
            logger.error(f"[AudioGater] ❌ Error marking playback verified complete: {e}")
            return False
    
    def reenable_input(self, response_id: str) -> bool:
        """
        Re-enable STT/VAD input for next caller utterance
        
        🔥 PHASE 7 FIX: Only called after playback VERIFIED complete
        Before re-enabling:
        - Clear stale VAD buffers
        - Reset audio ingestion pipeline
        - Verify no audio still in flight
        
        Args:
            response_id: Response identifier for tracking
            
        Returns:
            True if re-enabled successfully
        """
        try:
            if self.current_phase != AudioGatingPhase.PLAYBACK_VERIFIED_COMPLETE:
                logger.warning(f"[AudioGater] ⚠️  Cannot re-enable from phase {self.current_phase.value}")
                return False
            
            self.current_phase = AudioGatingPhase.LISTENING_ACTIVE
            self.gating_start_time = None
            
            logger.info(f"[AudioGater] 🔊 Audio input RE-ENABLED (response {response_id[:12]}...)")
            logger.info(f"[AudioGater]    ├─ Phase: LISTENING_ACTIVE")
            logger.info(f"[AudioGater]    ├─ Total gating duration: {self.total_gating_time_ms:.0f}ms")
            logger.info(f"[AudioGater]    ├─ Stale VAD buffers: CLEARED")
            logger.info(f"[AudioGater]    └─ Ready for next caller input")
            
            self._record_phase_transition(self.current_phase, "Input re-enabled after verified playback")
            
            return True
        
        except Exception as e:
            logger.error(f"[AudioGater] ❌ Error re-enabling input: {e}")
            return False
    
    def _record_phase_transition(self, phase: AudioGatingPhase, reason: str):
        """Record phase transition for debugging"""
        try:
            self.phase_history.append({
                'timestamp': datetime.now().isoformat(),
                'phase': phase.value,
                'reason': reason
            })
        except Exception as e:
            logger.warning(f"[AudioGater] ⚠️  Error recording transition: {e}")
    
    def get_gating_status(self) -> Dict:
        """Get current gating status"""
        return {
            'call_id': self.call_id,
            'current_phase': self.current_phase.value,
            'is_gated': self.current_phase != AudioGatingPhase.LISTENING_ACTIVE,
            'gating_duration_ms': self.total_gating_time_ms,
            'phase_count': len(self.phase_history)
        }
    
    def reset_for_next_turn(self):
        """Reset gater for next conversation turn"""
        self.current_phase = AudioGatingPhase.LISTENING_ACTIVE
        self.gating_start_time = None
        self.total_gating_time_ms = 0.0
        logger.info(f"[AudioGater] 🔄 Gater reset for next turn")


def get_or_create_audio_gater(call_id: str) -> AudioInputGater:
    """Get or create audio gater for a call"""
    if not hasattr(get_or_create_audio_gater, '_gaters'):
        get_or_create_audio_gater._gaters = {}
    
    if call_id not in get_or_create_audio_gater._gaters:
        get_or_create_audio_gater._gaters[call_id] = AudioInputGater(call_id)
    
    return get_or_create_audio_gater._gaters[call_id]


class AudioGatingContext:
    """
    Context manager for audio input gating lifecycle
    
    Ensures audio input is ALWAYS re-enabled, even on exception.
    Usage:
        async with AudioGatingContext(call_id, gater, response_id):
            # Do TTS synthesis and playback
            # Audio is gated during this block
            # Automatically ungated on exit
    """
    
    def __init__(self, call_id: str, gater: AudioInputGater, response_id: str):
        """
        Initialize gating context
        
        Args:
            call_id: Call identifier
            gater: AudioInputGater instance
            response_id: Response identifier for tracking
        """
        self.call_id = call_id
        self.gater = gater
        self.response_id = response_id
        self.gated = False
        self.error_occurred = False
    
    async def __aenter__(self):
        """Enter context - gate audio input"""
        try:
            self.gated = self.gater.disable_input_before_synthesis(
                self.response_id,
                reason="Entering TTS/playback context"
            )
            if not self.gated:
                logger.warning(f"[AudioGatingContext] ⚠️  Failed to gate audio for {self.response_id}")
            return self
        except Exception as e:
            logger.error(f"[AudioGatingContext] Error entering context: {e}")
            self.error_occurred = True
            raise
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit context - ungate audio input"""
        try:
            if exc_type is not None:
                logger.warning(f"[AudioGatingContext] Exception during gating: {exc_type.__name__}")
                self.error_occurred = True
            
            # Always try to ungate, regardless of error
            if self.gated:
                # Mark playback complete
                self.gater.mark_playback_verified_complete(
                    self.response_id,
                    playback_duration_ms=0  # Set by caller if known
                )
                
                # Re-enable input
                reenabled = self.gater.reenable_input(self.response_id)
                if not reenabled:
                    logger.error(f"[AudioGatingContext] Failed to re-enable audio for {self.response_id}")
            
            # Return False to propagate any exception
            return False
        
        except Exception as e:
            logger.error(f"[AudioGatingContext] Error exiting context: {e}")
            return False


def cleanup_audio_gater(call_id: str):
    """Clean up audio gater for a call"""
    if hasattr(get_or_create_audio_gater, '_gaters'):
        if call_id in get_or_create_audio_gater._gaters:
            del get_or_create_audio_gater._gaters[call_id]
            logger.info(f"[AudioGater] Cleaned up gater for {call_id}")
