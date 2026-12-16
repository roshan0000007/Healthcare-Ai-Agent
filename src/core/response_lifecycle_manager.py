"""
Response Lifecycle Manager - Complete audit trail for every response

Tracks responses from generation through playback with full metrics:
- Response ID generation and state transitions
- Timing for each phase (LLM → TTS → RTP → Playback)
- Error tracking and recovery attempts
- Performance metrics and anomalies
- Call-level aggregation for quality monitoring
"""

import logging
import uuid
from enum import Enum
from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class ResponsePhase(str, Enum):
    """Phases of response lifecycle"""
    GENERATED = "generated"  # LLM generated response
    SYNTHESIZING = "synthesizing"  # TTS synthesis in progress
    SYNTHESIS_COMPLETE = "synthesis_complete"  # TTS finished
    SENDING = "sending"  # RTP transmission in progress
    SENT = "sent"  # RTP transmission complete
    PLAYING = "playing"  # Audio playback in progress
    PLAYED = "played"  # Playback complete
    FAILED = "failed"  # Response failed


@dataclass
class ResponsePhaseMetrics:
    """Metrics for a single response phase"""
    phase: ResponsePhase
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_ms: float = 0.0
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def mark_complete(self):
        """Mark phase as complete and calculate duration"""
        self.completed_at = datetime.now()
        self.duration_ms = (self.completed_at - self.started_at).total_seconds() * 1000


@dataclass
class ResponseLifecycleSnapshot:
    """Complete snapshot of response lifecycle"""
    response_id: str
    created_at: datetime
    
    # Caller info
    caller_text: str
    caller_text_length: int
    language: str
    
    # Response content
    response_text: str
    response_text_length: int
    
    # Lifecycle phases
    phases: List[ResponsePhaseMetrics] = field(default_factory=list)
    current_phase: ResponsePhase = ResponsePhase.GENERATED
    state: str = "active"
    
    # Timing metrics
    total_duration_ms: float = 0.0
    llm_to_playback_ms: float = 0.0
    
    # Quality indicators
    interruption_detected: bool = False
    interruption_level: Optional[str] = None
    retry_count: int = 0
    errors: List[str] = field(default_factory=list)
    
    # Performance
    audio_size_bytes: int = 0
    playback_duration_ms: float = 0.0
    
    def to_dict(self) -> dict:
        """Convert to dictionary for logging"""
        return {
            'response_id': self.response_id,
            'created_at': self.created_at.isoformat(),
            'caller_text': self.caller_text[:100],
            'response_text': self.response_text[:100],
            'language': self.language,
            'current_phase': self.current_phase.value,
            'total_duration_ms': self.total_duration_ms,
            'phases': [
                {
                    'phase': p.phase.value,
                    'duration_ms': p.duration_ms,
                    'error': p.error
                }
                for p in self.phases
            ],
            'interruption_detected': self.interruption_detected,
            'retry_count': self.retry_count,
            'errors': self.errors
        }


class ResponseLifecycleTracker:
    """
    Tracks complete lifecycle of responses in a call
    
    Provides:
    - Per-response audit trail
    - Phase-level timing
    - Performance metrics aggregation
    - Error tracking and recovery info
    - Quality monitoring indicators
    """
    
    def __init__(self, call_id: str):
        """
        Initialize response lifecycle tracker
        
        Args:
            call_id: Call identifier
        """
        self.call_id = call_id
        self.responses: Dict[str, ResponseLifecycleSnapshot] = {}
        self.created_at = datetime.now()
        
        logger.debug(f"[ResponseLifecycleTracker] Created for call {call_id}")
    
    def start_response(self, caller_text: str, response_text: str, 
                      language: str = 'en') -> str:
        """
        Start tracking a new response
        
        Args:
            caller_text: What caller asked
            response_text: What LLM generated
            language: Response language
            
        Returns:
            Response ID for tracking
        """
        response_id = str(uuid.uuid4())[:12]
        
        snapshot = ResponseLifecycleSnapshot(
            response_id=response_id,
            created_at=datetime.now(),
            caller_text=caller_text,
            caller_text_length=len(caller_text),
            language=language,
            response_text=response_text,
            response_text_length=len(response_text),
        )
        
        self.responses[response_id] = snapshot
        
        logger.info(f"[ResponseLifecycle] 🆕 Response started: {response_id}")
        logger.info(f"[ResponseLifecycle]    ├─ Caller: {caller_text[:60]}...")
        logger.info(f"[ResponseLifecycle]    ├─ Response: {response_text[:60]}...")
        logger.info(f"[ResponseLifecycle]    └─ Language: {language}")
        
        return response_id
    
    def mark_phase_start(self, response_id: str, phase: ResponsePhase):
        """Mark a response phase as started"""
        if response_id not in self.responses:
            logger.warning(f"[ResponseLifecycle] Unknown response ID: {response_id}")
            return
        
        snapshot = self.responses[response_id]
        metrics = ResponsePhaseMetrics(
            phase=phase,
            started_at=datetime.now()
        )
        snapshot.phases.append(metrics)
        snapshot.current_phase = phase
        
        logger.debug(f"[ResponseLifecycle] Phase started: {response_id} → {phase.value}")
    
    def mark_phase_complete(self, response_id: str, phase: ResponsePhase, 
                           metadata: Optional[Dict[str, Any]] = None):
        """Mark a response phase as complete"""
        if response_id not in self.responses:
            logger.warning(f"[ResponseLifecycle] Unknown response ID: {response_id}")
            return
        
        snapshot = self.responses[response_id]
        
        # Find and mark the phase as complete
        for phase_metrics in snapshot.phases:
            if phase_metrics.phase == phase and phase_metrics.completed_at is None:
                phase_metrics.mark_complete()
                if metadata:
                    phase_metrics.metadata.update(metadata)
                
                logger.debug(f"[ResponseLifecycle] Phase complete: {response_id} → {phase.value} ({phase_metrics.duration_ms:.0f}ms)")
                break
    
    def record_error(self, response_id: str, error: str):
        """Record an error in response lifecycle"""
        if response_id not in self.responses:
            logger.warning(f"[ResponseLifecycle] Unknown response ID: {response_id}")
            return
        
        snapshot = self.responses[response_id]
        snapshot.errors.append(error)
        snapshot.current_phase = ResponsePhase.FAILED
        
        logger.error(f"[ResponseLifecycle] Error recorded: {response_id}")
        logger.error(f"[ResponseLifecycle]    └─ {error}")
    
    def mark_response_complete(self, response_id: str, 
                              playback_duration_ms: float = 0.0,
                              audio_size_bytes: int = 0):
        """Mark response as completely processed and played"""
        if response_id not in self.responses:
            logger.warning(f"[ResponseLifecycle] Unknown response ID: {response_id}")
            return
        
        snapshot = self.responses[response_id]
        snapshot.state = "complete"
        snapshot.current_phase = ResponsePhase.PLAYED
        snapshot.playback_duration_ms = playback_duration_ms
        snapshot.audio_size_bytes = audio_size_bytes
        
        # Calculate total duration
        if snapshot.phases:
            first_phase = snapshot.phases[0]
            last_phase = snapshot.phases[-1]
            if last_phase.completed_at:
                snapshot.total_duration_ms = (last_phase.completed_at - first_phase.started_at).total_seconds() * 1000
        
        logger.info(f"[ResponseLifecycle] ✅ Response complete: {response_id}")
        logger.info(f"[ResponseLifecycle]    ├─ Total duration: {snapshot.total_duration_ms:.0f}ms")
        logger.info(f"[ResponseLifecycle]    ├─ Audio size: {audio_size_bytes} bytes")
        logger.info(f"[ResponseLifecycle]    ├─ Phases: {len(snapshot.phases)}")
        logger.info(f"[ResponseLifecycle]    └─ Errors: {len(snapshot.errors)}")
    
    def record_interruption(self, response_id: str, interruption_level: str, 
                           frames_dropped: int = 0):
        """Record caller interruption during response playback"""
        if response_id not in self.responses:
            logger.warning(f"[ResponseLifecycle] Unknown response ID: {response_id}")
            return
        
        snapshot = self.responses[response_id]
        snapshot.interruption_detected = True
        snapshot.interruption_level = interruption_level
        
        logger.info(f"[ResponseLifecycle] 🔔 Interruption recorded: {response_id}")
        logger.info(f"[ResponseLifecycle]    ├─ Level: {interruption_level}")
        logger.info(f"[ResponseLifecycle]    └─ Frames: {frames_dropped}")
    
    def get_response_metrics(self, response_id: str) -> Optional[Dict[str, Any]]:
        """Get metrics for a single response"""
        if response_id not in self.responses:
            return None
        
        snapshot = self.responses[response_id]
        return snapshot.to_dict()
    
    def get_call_summary(self) -> Dict[str, Any]:
        """Get summary metrics for entire call"""
        total_responses = len(self.responses)
        successful_responses = sum(1 for r in self.responses.values() if r.state == "complete")
        failed_responses = sum(1 for r in self.responses.values() if r.state == "failed")
        interrupted_responses = sum(1 for r in self.responses.values() if r.interruption_detected)
        
        # Calculate average durations
        total_duration_ms = sum(r.total_duration_ms for r in self.responses.values())
        avg_duration_ms = (total_duration_ms / total_responses) if total_responses > 0 else 0
        
        # Collect all phases used
        all_phases = {}
        for response in self.responses.values():
            for phase_metrics in response.phases:
                phase_name = phase_metrics.phase.value
                if phase_name not in all_phases:
                    all_phases[phase_name] = {'count': 0, 'total_ms': 0.0}
                all_phases[phase_name]['count'] += 1
                all_phases[phase_name]['total_ms'] += phase_metrics.duration_ms
        
        # Calculate average per phase
        phase_averages = {
            phase: {
                'avg_ms': stats['total_ms'] / stats['count'],
                'count': stats['count']
            }
            for phase, stats in all_phases.items()
        }
        
        summary = {
            'call_id': self.call_id,
            'created_at': self.created_at.isoformat(),
            'tracking_duration_ms': (datetime.now() - self.created_at).total_seconds() * 1000,
            'total_responses': total_responses,
            'successful_responses': successful_responses,
            'failed_responses': failed_responses,
            'interrupted_responses': interrupted_responses,
            'success_rate': (successful_responses / total_responses * 100) if total_responses > 0 else 0,
            'avg_response_duration_ms': avg_duration_ms,
            'phase_averages': phase_averages,
            'total_errors': sum(len(r.errors) for r in self.responses.values()),
        }
        
        logger.info(f"[ResponseLifecycle] 📊 Call Summary")
        logger.info(f"[ResponseLifecycle]    ├─ Total responses: {total_responses}")
        logger.info(f"[ResponseLifecycle]    ├─ Successful: {successful_responses}")
        logger.info(f"[ResponseLifecycle]    ├─ Failed: {failed_responses}")
        logger.info(f"[ResponseLifecycle]    ├─ Interrupted: {interrupted_responses}")
        logger.info(f"[ResponseLifecycle]    └─ Avg duration: {avg_duration_ms:.0f}ms")
        
        return summary
    
    def get_all_responses(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get all responses (most recent first)"""
        responses = list(self.responses.values())
        responses.sort(key=lambda r: r.created_at, reverse=True)
        
        return [r.to_dict() for r in responses[:limit]]


def get_or_create_response_lifecycle_tracker(call_id: str) -> ResponseLifecycleTracker:
    """Get or create response lifecycle tracker for a call"""
    if not hasattr(get_or_create_response_lifecycle_tracker, '_trackers'):
        get_or_create_response_lifecycle_tracker._trackers = {}
    
    if call_id not in get_or_create_response_lifecycle_tracker._trackers:
        get_or_create_response_lifecycle_tracker._trackers[call_id] = ResponseLifecycleTracker(call_id)
    
    return get_or_create_response_lifecycle_tracker._trackers[call_id]


def cleanup_response_lifecycle_tracker(call_id: str):
    """Clean up response lifecycle tracker for a call"""
    if hasattr(get_or_create_response_lifecycle_tracker, '_trackers'):
        if call_id in get_or_create_response_lifecycle_tracker._trackers:
            # Log final summary
            tracker = get_or_create_response_lifecycle_tracker._trackers[call_id]
            summary = tracker.get_call_summary()
            logger.info(f"[ResponseLifecycle] Final call summary: {summary}")
            
            del get_or_create_response_lifecycle_tracker._trackers[call_id]
            logger.info(f"[ResponseLifecycle] Cleaned up tracker for {call_id}")
