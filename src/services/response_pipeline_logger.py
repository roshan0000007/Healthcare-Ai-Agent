"""
Response Pipeline Logger
Comprehensive diagnostic logging for TTS/RTP pipeline

Tracks the complete response lifecycle:
1. LLM response generation
2. TTS synthesis (Sarvam API)
3. Audio conversion (WAV/PCM to µ-law)
4. RTP frame pacing and transmission
5. Playback duration tracking
6. Audio playback completion on caller device

This enables end-to-end debugging of audio delivery issues.
"""

import logging
import time
from datetime import datetime
from typing import Dict, Optional, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ResponsePipelineStage(Enum):
    """Pipeline stages for response delivery"""
    LLM_RESPONSE = "llm_response"
    TTS_REQUEST = "tts_request"
    TTS_RESPONSE = "tts_response"
    AUDIO_VALIDATION = "audio_validation"
    AUDIO_CONVERSION = "audio_conversion"
    RTP_PREPARATION = "rtp_preparation"
    ENDPOINT_CHECK = "endpoint_check"
    RTP_TRANSMISSION = "rtp_transmission"
    PLAYBACK_WAIT = "playback_wait"
    LISTENING_RESUME = "listening_resume"


class ResponsePipelineEvent:
    """Single event in response pipeline"""
    
    def __init__(self, 
                 call_id: str,
                 stage: ResponsePipelineStage,
                 status: str,  # "START", "IN_PROGRESS", "SUCCESS", "FAILED"
                 details: Optional[Dict[str, Any]] = None,
                 error: Optional[str] = None):
        self.call_id = call_id
        self.stage = stage
        self.status = status
        self.details = details or {}
        self.error = error
        self.timestamp = datetime.utcnow()
        self.elapsed_ms = 0
    
    def to_log_line(self) -> str:
        """Format event as single log line"""
        status_icon = {
            "START": "🚀",
            "IN_PROGRESS": "⏳",
            "SUCCESS": "✅",
            "FAILED": "❌",
        }.get(self.status, "❓")
        
        line = f"[ResponsePipeline] {status_icon} {self.stage.value.upper()}: {self.status}"
        
        if self.elapsed_ms > 0:
            line += f" ({self.elapsed_ms}ms)"
        
        if self.details:
            details_str = " | ".join(f"{k}={v}" for k, v in self.details.items())
            line += f" [{details_str}]"
        
        if self.error:
            line += f" ERROR: {self.error}"
        
        return line


class ResponsePipelineLogger:
    """
    Logs complete response pipeline for diagnostics
    
    Usage:
        logger = ResponsePipelineLogger(call_id)
        logger.start_stage(ResponsePipelineStage.TTS_REQUEST, {"text_length": 150})
        # ... do work ...
        logger.end_stage(ResponsePipelineStage.TTS_REQUEST, {"duration_ms": 2500})
    """
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.events: list[ResponsePipelineEvent] = []
        self.stage_start_times: Dict[ResponsePipelineStage, float] = {}
        self.logger = logger
    
    def start_stage(self, stage: ResponsePipelineStage, details: Optional[Dict[str, Any]] = None) -> None:
        """Mark start of pipeline stage"""
        self.stage_start_times[stage] = time.time()
        
        event = ResponsePipelineEvent(
            call_id=self.call_id,
            stage=stage,
            status="START",
            details=details
        )
        self.events.append(event)
        self.logger.info(event.to_log_line())
    
    def end_stage(self, stage: ResponsePipelineStage, 
                  details: Optional[Dict[str, Any]] = None,
                  error: Optional[str] = None) -> float:
        """
        Mark end of pipeline stage
        
        Returns:
            Elapsed time in milliseconds
        """
        end_time = time.time()
        start_time = self.stage_start_times.get(stage, end_time)
        elapsed_ms = int((end_time - start_time) * 1000)
        
        status = "FAILED" if error else "SUCCESS"
        
        # Merge details
        merged_details = details or {}
        merged_details["elapsed_ms"] = elapsed_ms
        
        event = ResponsePipelineEvent(
            call_id=self.call_id,
            stage=stage,
            status=status,
            details=merged_details,
            error=error
        )
        event.elapsed_ms = elapsed_ms
        self.events.append(event)
        
        self.logger.info(event.to_log_line())
        
        # Clean up start time
        if stage in self.stage_start_times:
            del self.stage_start_times[stage]
        
        return elapsed_ms
    
    def log_intermediate(self, stage: ResponsePipelineStage, 
                        message: str,
                        details: Optional[Dict[str, Any]] = None) -> None:
        """Log intermediate progress within a stage"""
        event = ResponsePipelineEvent(
            call_id=self.call_id,
            stage=stage,
            status="IN_PROGRESS",
            details=details
        )
        self.events.append(event)
        self.logger.info(f"[ResponsePipeline] ⏳ {stage.value.upper()}: {message}")
    
    def get_total_pipeline_time(self) -> float:
        """Get total time from first to last event (milliseconds)"""
        if not self.events:
            return 0
        
        first_event = self.events[0]
        last_event = self.events[-1]
        
        return (last_event.timestamp - first_event.timestamp).total_seconds() * 1000
    
    def get_stage_summary(self) -> Dict[str, Any]:
        """Get summary of all stages"""
        summary = {}
        for event in self.events:
            stage_name = event.stage.value
            if stage_name not in summary:
                summary[stage_name] = {
                    "count": 0,
                    "success": 0,
                    "failed": 0,
                    "total_ms": 0
                }
            
            summary[stage_name]["count"] += 1
            if event.status == "SUCCESS":
                summary[stage_name]["success"] += 1
                summary[stage_name]["total_ms"] += event.elapsed_ms
            elif event.status == "FAILED":
                summary[stage_name]["failed"] += 1
        
        return summary
    
    def log_summary(self) -> None:
        """Log complete pipeline summary"""
        total_ms = self.get_total_pipeline_time()
        summary = self.get_stage_summary()
        
        self.logger.info(f"\n[ResponsePipeline] 📊 COMPLETE PIPELINE SUMMARY for {self.call_id}")
        self.logger.info(f"[ResponsePipeline]    Total time: {total_ms:.0f}ms")
        self.logger.info(f"[ResponsePipeline]    Total events: {len(self.events)}")
        
        for stage_name, stats in summary.items():
            status = "✅" if stats["failed"] == 0 else "❌"
            self.logger.info(f"[ResponsePipeline]    {status} {stage_name}: {stats['success']}/{stats['count']} success, {stats['total_ms']}ms")


# Global pipeline loggers (one per call)
_pipeline_loggers: Dict[str, ResponsePipelineLogger] = {}


def get_response_pipeline_logger(call_id: str) -> ResponsePipelineLogger:
    """Get or create pipeline logger for call"""
    if call_id not in _pipeline_loggers:
        _pipeline_loggers[call_id] = ResponsePipelineLogger(call_id)
    return _pipeline_loggers[call_id]


def cleanup_response_pipeline_logger(call_id: str) -> None:
    """Clean up pipeline logger after call ends"""
    if call_id in _pipeline_loggers:
        logger.info(f"[ResponsePipeline] Logging summary for {call_id}")
        _pipeline_loggers[call_id].log_summary()
        del _pipeline_loggers[call_id]
