"""
Turn Timing Tracker

Logs precise timing metrics for each conversation turn to measure and optimize latency.
Target: total_turn_ms <2.5s for fixed-phrase responses.

Metrics per turn:
- t_utterance_end_ms: When caller stops speaking
- t_stt_done_ms: When STT returns transcript
- t_intent_done_ms: When intent router classifies
- t_tts_start_ms: When TTS synthesis begins
- t_tts_done_ms: When TTS audio ready
- t_playback_start_ms: When RTP transmission starts
- t_playback_end_ms: When RTP transmission ends
- total_turn_ms: Caller speech start to response playback end
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class TurnTiming:
    """Timing metrics for a single turn"""
    turn_index: int
    call_id: str
    
    # Timestamps (milliseconds since turn start)
    t_utterance_end_ms: Optional[float] = None
    t_stt_done_ms: Optional[float] = None
    t_intent_done_ms: Optional[float] = None
    t_tts_start_ms: Optional[float] = None
    t_tts_done_ms: Optional[float] = None
    t_playback_start_ms: Optional[float] = None
    t_playback_end_ms: Optional[float] = None
    
    # Computed metrics
    stt_latency_ms: Optional[float] = None
    intent_latency_ms: Optional[float] = None
    tts_latency_ms: Optional[float] = None
    playback_latency_ms: Optional[float] = None
    total_turn_ms: Optional[float] = None
    
    # Metadata
    caller_text: str = ""
    intent: str = ""
    agent_text: str = ""
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class TurnTimingTracker:
    """Track timing for each turn"""
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.turn_index = 0
        self.turn_start_time = None
        self.current_turn: Optional[TurnTiming] = None
    
    def start_turn(self, turn_index: int):
        """Start a new turn"""
        self.turn_index = turn_index
        self.turn_start_time = time.time()
        self.current_turn = TurnTiming(
            turn_index=turn_index,
            call_id=self.call_id
        )
        logger.info(f"[TurnTiming] ▶️  Turn {turn_index} started for {self.call_id}")
    
    def mark_utterance_end(self):
        """Mark when caller stops speaking (VAD detected silence)"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_utterance_end")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_utterance_end_ms = elapsed_ms
        logger.info(f"[TurnTiming] 🔇 Utterance ended at {elapsed_ms:.0f}ms")
    
    def mark_stt_done(self, transcript: str = ""):
        """Mark when STT returns transcription"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_stt_done")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_stt_done_ms = elapsed_ms
        self.current_turn.caller_text = transcript
        
        if self.current_turn.t_utterance_end_ms:
            self.current_turn.stt_latency_ms = elapsed_ms - self.current_turn.t_utterance_end_ms
            logger.info(f"[TurnTiming] 📝 STT done at {elapsed_ms:.0f}ms (latency: {self.current_turn.stt_latency_ms:.0f}ms)")
            logger.info(f"[TurnTiming]    Transcript: '{transcript[:60]}...'")
        else:
            logger.info(f"[TurnTiming] 📝 STT done at {elapsed_ms:.0f}ms")
    
    def mark_intent_done(self, intent: str = ""):
        """Mark when intent router classifies the utterance"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_intent_done")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_intent_done_ms = elapsed_ms
        self.current_turn.intent = intent
        
        if self.current_turn.t_stt_done_ms:
            self.current_turn.intent_latency_ms = elapsed_ms - self.current_turn.t_stt_done_ms
            logger.info(f"[TurnTiming] 🎯 Intent '{intent}' classified at {elapsed_ms:.0f}ms (latency: {self.current_turn.intent_latency_ms:.0f}ms)")
        else:
            logger.info(f"[TurnTiming] 🎯 Intent '{intent}' classified at {elapsed_ms:.0f}ms")
    
    def mark_tts_start(self):
        """Mark when TTS synthesis begins"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_tts_start")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_tts_start_ms = elapsed_ms
        logger.info(f"[TurnTiming] 🎤 TTS started at {elapsed_ms:.0f}ms")
    
    def mark_tts_done(self, response_text: str = ""):
        """Mark when TTS audio is ready"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_tts_done")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_tts_done_ms = elapsed_ms
        self.current_turn.agent_text = response_text
        
        if self.current_turn.t_tts_start_ms:
            self.current_turn.tts_latency_ms = elapsed_ms - self.current_turn.t_tts_start_ms
            logger.info(f"[TurnTiming] ✅ TTS done at {elapsed_ms:.0f}ms (latency: {self.current_turn.tts_latency_ms:.0f}ms)")
            logger.info(f"[TurnTiming]    Response: '{response_text[:60]}...'")
        else:
            logger.info(f"[TurnTiming] ✅ TTS done at {elapsed_ms:.0f}ms")
    
    def mark_playback_start(self):
        """Mark when RTP transmission begins"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_playback_start")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_playback_start_ms = elapsed_ms
        logger.info(f"[TurnTiming] 📡 RTP playback started at {elapsed_ms:.0f}ms")
    
    def mark_playback_end(self):
        """Mark when RTP transmission ends (audio fully played)"""
        if not self.current_turn or not self.turn_start_time:
            logger.warning(f"[TurnTiming] ⚠️ No turn active for mark_playback_end")
            return
        
        elapsed_ms = (time.time() - self.turn_start_time) * 1000
        self.current_turn.t_playback_end_ms = elapsed_ms
        
        if self.current_turn.t_playback_start_ms:
            self.current_turn.playback_latency_ms = elapsed_ms - self.current_turn.t_playback_start_ms
        
        self.current_turn.total_turn_ms = elapsed_ms
        
        # Log comprehensive timing summary
        self._log_turn_summary()
    
    def _log_turn_summary(self):
        """Log comprehensive turn timing summary"""
        if not self.current_turn:
            return
        
        t = self.current_turn
        logger.info(f"[TurnTiming] ════════════════ TURN {t.turn_index} TIMING SUMMARY ════════════════")
        logger.info(f"[TurnTiming] Caller:  '{t.caller_text[:60]}...'")
        logger.info(f"[TurnTiming] Agent:   '{t.agent_text[:60]}...'")
        logger.info(f"[TurnTiming] Intent:  {t.intent}")
        logger.info(f"[TurnTiming]")
        logger.info(f"[TurnTiming] ⏱️  TIMESTAMPS (ms since turn start):")
        logger.info(f"[TurnTiming]    t_utterance_end:   {t.t_utterance_end_ms:7.0f} ms")
        logger.info(f"[TurnTiming]    t_stt_done:        {t.t_stt_done_ms:7.0f} ms (latency: {t.stt_latency_ms:6.0f} ms)")
        logger.info(f"[TurnTiming]    t_intent_done:     {t.t_intent_done_ms:7.0f} ms (latency: {t.intent_latency_ms:6.0f} ms)")
        logger.info(f"[TurnTiming]    t_tts_start:       {t.t_tts_start_ms:7.0f} ms")
        logger.info(f"[TurnTiming]    t_tts_done:        {t.t_tts_done_ms:7.0f} ms (latency: {t.tts_latency_ms:6.0f} ms)")
        logger.info(f"[TurnTiming]    t_playback_start:  {t.t_playback_start_ms:7.0f} ms")
        logger.info(f"[TurnTiming]    t_playback_end:    {t.t_playback_end_ms:7.0f} ms (latency: {t.playback_latency_ms:6.0f} ms)")
        logger.info(f"[TurnTiming]")
        logger.info(f"[TurnTiming] 📊 TOTAL TURN LATENCY: {t.total_turn_ms:.0f} ms")
        logger.info(f"[TurnTiming]    Target:  <2500 ms")
        logger.info(f"[TurnTiming]    Status:  {'✅ PASS' if t.total_turn_ms < 2500 else '⚠️ SLOW'}")
        logger.info(f"[TurnTiming] ════════════════════════════════════════════════════════════")
    
    def get_turn_data(self) -> Optional[TurnTiming]:
        """Get current turn data"""
        return self.current_turn
    
    def to_dict(self) -> dict:
        """Convert to dictionary for database storage"""
        if not self.current_turn:
            return {}
        
        t = self.current_turn
        return {
            "turn_index": t.turn_index,
            "caller_text": t.caller_text,
            "intent": t.intent,
            "agent_text": t.agent_text,
            "t_utterance_end_ms": t.t_utterance_end_ms,
            "t_stt_done_ms": t.t_stt_done_ms,
            "t_intent_done_ms": t.t_intent_done_ms,
            "t_tts_start_ms": t.t_tts_start_ms,
            "t_tts_done_ms": t.t_tts_done_ms,
            "t_playback_start_ms": t.t_playback_start_ms,
            "t_playback_end_ms": t.t_playback_end_ms,
            "total_turn_ms": t.total_turn_ms,
            "stt_latency_ms": t.stt_latency_ms,
            "intent_latency_ms": t.intent_latency_ms,
            "tts_latency_ms": t.tts_latency_ms,
            "playback_latency_ms": t.playback_latency_ms,
        }


# Global tracker per call
_turn_trackers: dict = {}


def get_turn_timing_tracker(call_id: str) -> TurnTimingTracker:
    """Get or create turn timing tracker for call"""
    if call_id not in _turn_trackers:
        _turn_trackers[call_id] = TurnTimingTracker(call_id)
    return _turn_trackers[call_id]


def cleanup_turn_tracker(call_id: str):
    """Clean up tracker after call ends"""
    if call_id in _turn_trackers:
        del _turn_trackers[call_id]
        logger.info(f"[TurnTiming] Cleaned up tracker for {call_id}")
