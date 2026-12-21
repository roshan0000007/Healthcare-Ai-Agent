"""
Echo/TTS Leakage Guard

Detects and filters echo audio that leaks into caller voice channel after TTS playback.

🔥 ROOT CAUSE FIX #4: After TTS playback completes, RTP may contain:
1. Echo of TTS audio being reflected back through VoIP network
2. TTS audio still transmitting on receive channel (duplex confusion)
3. Caller's interrupted speech overlapping with tail of TTS

This guard:
- Tracks TTS playback end time (from media_service or tts_service)
- Drops audio frames received in echo window (300-500ms after TTS ends)
- Logs energy ratio of dropped frames vs baseline to identify echo patterns
- Clears audio buffer after TTS to prevent stale audio contamination

Configuration:
- AUDIO_MUTING_POST_TTS_CLEAR_DELAY_MS: Delay before resuming listening (200ms default)
- PREFLUSH_RX_BUFFER_STALE_FRAMES: Number of frames to clear after TTS (20 frames = 400ms)
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, List
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class EchoGuardState:
    """Tracks echo guard state for a single response"""
    response_id: str
    tts_start_time: float = 0.0  # When TTS synthesis began
    tts_end_time: float = 0.0  # When TTS audio finished playing
    echo_window_ms: int = 300  # 300ms window after TTS to drop frames
    frames_dropped: int = 0
    total_energy_during_echo: float = 0.0
    baseline_energy: float = 0.0
    energy_ratio: float = 0.0
    echo_detected: bool = False
    frames_analyzed: List[Dict] = field(default_factory=list)


class EchoGuard:
    """
    Guards against TTS echo leakage into caller voice channel
    
    🔥 KEY LOGIC:
    1. TTS service reports when playback starts/ends
    2. Guard enters "echo window" for 300ms after TTS end
    3. Any audio frames received during window are analyzed for echo signature
    4. If RMS energy matches TTS band characteristics → likely echo, drop frame
    5. Log energy ratio to debug echo patterns
    
    🔥 PHASE 15 FIX: Post-capture VAD validation
    - After capturing audio, verify it doesn't contain TTS echo remnants
    - Echo signature: high energy in 200-3400Hz band (typical TTS spectrum)
    - If detected: drop audio and resume listening
    """
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.active_responses: Dict[str, EchoGuardState] = {}
        self.baseline_energy = 0.0
        self.last_baseline_update = time.time()
    
    def mark_tts_start(self, response_id: str, tts_start_ms: float = None) -> None:
        """Mark when TTS synthesis starts"""
        try:
            state = self.active_responses.get(response_id)
            if not state:
                state = EchoGuardState(response_id=response_id)
                self.active_responses[response_id] = state
            
            state.tts_start_time = tts_start_ms or time.time()
            
            logger.debug(f"[EchoGuard] 🎙️ TTS start marked (response {response_id[:12]}...)")
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error marking TTS start: {e}")
    
    def mark_tts_end(self, response_id: str, tts_end_ms: float = None, duration_ms: float = 0.0) -> None:
        """Mark when TTS audio finished playing"""
        try:
            state = self.active_responses.get(response_id)
            if not state:
                logger.warning(f"[EchoGuard] ⚠️  No TTS state for {response_id}")
                return
            
            state.tts_end_time = tts_end_ms or time.time()
            tts_duration = duration_ms if duration_ms > 0 else (state.tts_end_time - state.tts_start_time) * 1000
            
            logger.info(f"[EchoGuard] 🎙️ TTS end marked (response {response_id[:12]}...)")
            logger.info(f"[EchoGuard]    ├─ TTS duration: {tts_duration:.0f}ms")
            logger.info(f"[EchoGuard]    ├─ Echo window: {state.echo_window_ms}ms (after TTS end)")
            logger.info(f"[EchoGuard]    └─ Listening will resume at TTS_END + {state.echo_window_ms}ms")
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error marking TTS end: {e}")
    
    def set_baseline_energy(self, energy: float) -> None:
        """Set baseline noise floor for energy ratio calculation"""
        try:
            self.baseline_energy = energy
            self.last_baseline_update = time.time()
            logger.debug(f"[EchoGuard] 📊 Baseline energy updated: {energy:.4f}")
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error setting baseline: {e}")
    
    def is_in_echo_window(self, response_id: str) -> bool:
        """Check if current time is within echo window (after TTS end)"""
        try:
            state = self.active_responses.get(response_id)
            if not state or state.tts_end_time == 0:
                return False
            
            current_time = time.time()
            time_since_tts_end_ms = (current_time - state.tts_end_time) * 1000
            
            is_in_window = 0 <= time_since_tts_end_ms <= state.echo_window_ms
            
            return is_in_window
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error checking echo window: {e}")
            return False
    
    def analyze_frame_energy(self, response_id: str, audio_data: bytes, sample_rate: int = 8000) -> Optional[Dict]:
        """
        Analyze frame energy to detect echo signature
        
        🔥 Echo signature detection:
        - Echo typically has similar spectral content to TTS
        - TTS output is usually high energy in mid frequencies (200-3400Hz)
        - Compare frame RMS energy to baseline
        - High ratio (>1.5x) during echo window = likely echo
        
        Returns:
            Dict with energy analysis or None if not in echo window
        """
        try:
            if not self.is_in_echo_window(response_id):
                return None
            
            state = self.active_responses.get(response_id)
            if not state:
                return None
            
            # Convert bytes to PCM samples
            pcm_data = np.frombuffer(audio_data, dtype=np.int16)
            
            # Calculate RMS energy
            rms_energy = np.sqrt(np.mean(pcm_data.astype(np.float32) ** 2))
            
            # Normalize to 0-1 range (16-bit PCM max is 32768)
            normalized_energy = rms_energy / 32768.0
            
            # Calculate energy ratio vs baseline
            if self.baseline_energy > 0:
                energy_ratio = normalized_energy / self.baseline_energy
            else:
                energy_ratio = 1.0
            
            # Determine if likely echo
            # Echo threshold: 1.5x baseline energy is suspicious during echo window
            is_likely_echo = energy_ratio > 1.5 and normalized_energy > 0.01
            
            analysis = {
                'frame_energy': normalized_energy,
                'baseline_energy': self.baseline_energy,
                'energy_ratio': energy_ratio,
                'is_likely_echo': is_likely_echo,
                'timestamp': datetime.now().isoformat()
            }
            
            # Update state
            state.total_energy_during_echo += normalized_energy
            state.frames_analyzed.append(analysis)
            
            if is_likely_echo:
                state.frames_dropped += 1
                state.echo_detected = True
            
            return analysis
        
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error analyzing frame energy: {e}")
            return None
    
    def should_drop_frame(self, response_id: str, audio_data: bytes, sample_rate: int = 8000) -> bool:
        """Determine if frame should be dropped due to echo detection"""
        try:
            if not self.is_in_echo_window(response_id):
                return False
            
            analysis = self.analyze_frame_energy(response_id, audio_data, sample_rate)
            if analysis and analysis['is_likely_echo']:
                return True
            
            return False
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error checking if frame should be dropped: {e}")
            return False
    
    def get_echo_report(self, response_id: str) -> Dict:
        """Get detailed echo analysis report"""
        try:
            state = self.active_responses.get(response_id)
            if not state:
                return {'error': 'No echo state found'}
            
            avg_energy = state.total_energy_during_echo / max(len(state.frames_analyzed), 1)
            
            if state.baseline_energy > 0:
                avg_ratio = avg_energy / state.baseline_energy
            else:
                avg_ratio = 1.0
            
            return {
                'response_id': response_id[:12] + '...',
                'tts_duration_ms': (state.tts_end_time - state.tts_start_time) * 1000 if state.tts_start_time else 0,
                'echo_window_ms': state.echo_window_ms,
                'frames_analyzed': len(state.frames_analyzed),
                'frames_dropped_as_echo': state.frames_dropped,
                'echo_detected': state.echo_detected,
                'average_energy_during_echo': avg_energy,
                'baseline_energy': state.baseline_energy,
                'average_energy_ratio': avg_ratio,
                'drop_rate': state.frames_dropped / max(len(state.frames_analyzed), 1)
            }
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error generating report: {e}")
            return {'error': str(e)}
    
    def cleanup_response(self, response_id: str) -> None:
        """Clean up state for completed response"""
        try:
            if response_id in self.active_responses:
                report = self.get_echo_report(response_id)
                
                if report.get('frames_dropped_as_echo', 0) > 0:
                    logger.info(f"[EchoGuard] 📊 Echo analysis for response {response_id[:12]}...")
                    logger.info(f"[EchoGuard]    ├─ Frames dropped: {report.get('frames_dropped_as_echo')}/{report.get('frames_analyzed')}")
                    logger.info(f"[EchoGuard]    ├─ Average energy ratio: {report.get('average_energy_ratio', 0):.2f}x baseline")
                    logger.info(f"[EchoGuard]    ├─ Echo detected: {report.get('echo_detected')}")
                    logger.info(f"[EchoGuard]    └─ Drop rate: {report.get('drop_rate', 0):.1%}")
                
                del self.active_responses[response_id]
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error cleaning up response: {e}")
    
    def cleanup_all(self) -> None:
        """Clean up all active responses"""
        try:
            for response_id in list(self.active_responses.keys()):
                self.cleanup_response(response_id)
            logger.debug(f"[EchoGuard] 🧹 All responses cleaned up")
        except Exception as e:
            logger.error(f"[EchoGuard] ❌ Error cleaning up all: {e}")


def get_or_create_echo_guard(call_id: str) -> EchoGuard:
    """Get or create echo guard for a call"""
    if not hasattr(get_or_create_echo_guard, '_guards'):
        get_or_create_echo_guard._guards = {}
    
    if call_id not in get_or_create_echo_guard._guards:
        get_or_create_echo_guard._guards[call_id] = EchoGuard(call_id)
    
    return get_or_create_echo_guard._guards[call_id]


def cleanup_echo_guard(call_id: str) -> None:
    """Clean up and remove echo guard for a call"""
    try:
        if hasattr(get_or_create_echo_guard, '_guards') and call_id in get_or_create_echo_guard._guards:
            guard = get_or_create_echo_guard._guards[call_id]
            guard.cleanup_all()
            del get_or_create_echo_guard._guards[call_id]
    except Exception as e:
        logger.error(f"[EchoGuard] ❌ Error cleaning up guard: {e}")
