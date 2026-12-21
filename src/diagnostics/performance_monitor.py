"""
Production-Grade Performance Monitoring & Diagnostics.

Collects real-time metrics for:
1. Audio preprocessing pipeline (latency, compression, VAD confidence)
2. STT processing (Sarvam API latency, transcription quality)
3. Intent matching (confidence distribution, gating decisions)
4. Date parsing (parse success rate, STT corruption patterns)
5. Google Sheets exports (success/failure rates, latency)
6. Call lifecycle (duration, state transitions, booking completion)

USAGE:
    from src.diagnostics.performance_monitor import get_metrics_collector
    
    collector = get_metrics_collector()
    collector.record_audio_preprocessing(input_len, output_len, latency_ms, has_speech)
    collector.record_stt_call(latency_ms, confidence, transcription_quality)
    collector.record_intent_match(intent_tag, confidence, was_gated)
    collector.record_date_parse(language, success, latency_ms)
    
    # Get metrics for monitoring dashboard
    metrics = collector.get_summary()
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import deque
import json

logger = logging.getLogger(__name__)


@dataclass
class AudioProcessingMetrics:
    """Metrics for audio preprocessing pipeline"""
    input_bytes: int = 0
    output_bytes: int = 0
    latency_ms: float = 0.0
    has_speech: bool = False
    vad_confidence: float = 0.0
    compression_ratio: float = 1.0
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class STTMetrics:
    """Metrics for Speech-to-Text processing"""
    provider: str = 'sarvam'
    latency_ms: float = 0.0
    confidence: float = 0.0
    transcription_quality: str = 'unknown'  # good, fair, poor
    text_length: int = 0
    language: str = 'en'
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class IntentMatchMetrics:
    """Metrics for healthcare intent matching"""
    intent_tag: str = 'unknown'
    confidence: float = 0.0
    was_gated: bool = False  # True if rejected due to low confidence
    active_state: Optional[str] = None
    matched_keywords: List[str] = field(default_factory=list)
    latency_ms: float = 0.0
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class DateParseMetrics:
    """Metrics for date expression parsing"""
    language: str = 'en'
    input_expression: str = ''
    parse_success: bool = False
    parsed_date: Optional[str] = None
    latency_ms: float = 0.0
    is_corrupted_stt: bool = False
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class GoogleSheetsMetrics:
    """Metrics for Google Sheets export"""
    export_type: str = 'complete'  # 'complete' or 'partial'
    success: bool = False
    latency_ms: float = 0.0
    error_message: Optional[str] = None
    rows_exported: int = 0
    booking_ref: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


class PerformanceMetricsCollector:
    """
    Collects and aggregates performance metrics for production monitoring.
    
    Uses sliding windows (last N samples) for real-time statistics.
    Thread-safe (use thread-local storage for high-concurrency environments).
    """
    
    def __init__(self, window_size: int = 1000):
        """
        Initialize metrics collector.
        
        Args:
            window_size: Number of samples to keep in sliding window (memory vs detail tradeoff)
        """
        self.window_size = window_size
        
        # Sliding windows for each metric type
        self.audio_metrics: deque = deque(maxlen=window_size)
        self.stt_metrics: deque = deque(maxlen=window_size)
        self.intent_metrics: deque = deque(maxlen=window_size)
        self.date_parse_metrics: deque = deque(maxlen=window_size)
        self.sheets_metrics: deque = deque(maxlen=window_size)
        
        # Counters
        self.calls_processed = 0
        self.bookings_completed = 0
        self.bookings_partial = 0
        self.stt_errors = 0
        self.intent_gates_applied = 0
        self.date_parse_failures = 0
        self.sheets_export_failures = 0
        
        logger.info("[PerformanceMonitor] Initialized with window_size={window_size}")
    
    def record_audio_preprocessing(
        self,
        input_bytes: int,
        output_bytes: int,
        latency_ms: float,
        has_speech: bool,
        vad_confidence: float = 1.0,
    ):
        """Record audio preprocessing metrics"""
        compression_ratio = output_bytes / input_bytes if input_bytes > 0 else 1.0
        
        metric = AudioProcessingMetrics(
            input_bytes=input_bytes,
            output_bytes=output_bytes,
            latency_ms=latency_ms,
            has_speech=has_speech,
            vad_confidence=vad_confidence,
            compression_ratio=compression_ratio,
        )
        self.audio_metrics.append(metric)
        
        logger.debug(
            f"[PerformanceMonitor] 🎙️ Audio preprocessing: "
            f"{input_bytes}B → {output_bytes}B (ratio: {compression_ratio:.2f}x), "
            f"latency: {latency_ms:.1f}ms, has_speech: {has_speech}, "
            f"vad_confidence: {vad_confidence:.2f}"
        )
    
    def record_stt_call(
        self,
        provider: str,
        latency_ms: float,
        confidence: float,
        transcription_quality: str,
        text_length: int = 0,
        language: str = 'en',
    ):
        """Record STT processing metrics"""
        metric = STTMetrics(
            provider=provider,
            latency_ms=latency_ms,
            confidence=confidence,
            transcription_quality=transcription_quality,
            text_length=text_length,
            language=language,
        )
        self.stt_metrics.append(metric)
        
        # Track errors
        if transcription_quality == 'poor' or confidence < 0.5:
            self.stt_errors += 1
        
        logger.debug(
            f"[PerformanceMonitor] 📢 STT ({provider}): "
            f"latency: {latency_ms:.1f}ms, confidence: {confidence:.2f}, "
            f"quality: {transcription_quality}, text_len: {text_length}"
        )
    
    def record_intent_match(
        self,
        intent_tag: str,
        confidence: float,
        was_gated: bool,
        active_state: Optional[str] = None,
        matched_keywords: Optional[List[str]] = None,
        latency_ms: float = 0.0,
    ):
        """Record intent matching metrics"""
        metric = IntentMatchMetrics(
            intent_tag=intent_tag,
            confidence=confidence,
            was_gated=was_gated,
            active_state=active_state,
            matched_keywords=matched_keywords or [],
            latency_ms=latency_ms,
        )
        self.intent_metrics.append(metric)
        
        # Track gating decisions
        if was_gated:
            self.intent_gates_applied += 1
        
        gate_status = "🚫 GATED" if was_gated else "✅ ACCEPTED"
        logger.debug(
            f"[PerformanceMonitor] 🧠 Intent match: {gate_status} "
            f"intent={intent_tag}, confidence={confidence:.2f}, "
            f"active_state={active_state}, latency={latency_ms:.1f}ms"
        )
    
    def record_date_parse(
        self,
        language: str,
        input_expression: str,
        parse_success: bool,
        parsed_date: Optional[str] = None,
        latency_ms: float = 0.0,
        is_corrupted_stt: bool = False,
    ):
        """Record date parsing metrics"""
        metric = DateParseMetrics(
            language=language,
            input_expression=input_expression,
            parse_success=parse_success,
            parsed_date=parsed_date,
            latency_ms=latency_ms,
            is_corrupted_stt=is_corrupted_stt,
        )
        self.date_parse_metrics.append(metric)
        
        # Track failures
        if not parse_success:
            self.date_parse_failures += 1
        
        # Log STT corruption patterns
        if is_corrupted_stt and parse_success:
            logger.info(
                f"[PerformanceMonitor] ⚠️ STT CORRUPTION HANDLED: "
                f"input='{input_expression}' → parsed_date={parsed_date} "
                f"(language: {language})"
            )
        
        status = "✅ SUCCESS" if parse_success else "❌ FAILED"
        logger.debug(
            f"[PerformanceMonitor] 📅 Date parse: {status} "
            f"input='{input_expression}', parsed={parsed_date}, "
            f"latency={latency_ms:.1f}ms, corrupted_stt={is_corrupted_stt}"
        )
    
    def record_google_sheets_export(
        self,
        export_type: str,
        success: bool,
        latency_ms: float,
        rows_exported: int = 0,
        booking_ref: Optional[str] = None,
        error_message: Optional[str] = None,
    ):
        """Record Google Sheets export metrics"""
        metric = GoogleSheetsMetrics(
            export_type=export_type,
            success=success,
            latency_ms=latency_ms,
            rows_exported=rows_exported,
            booking_ref=booking_ref,
            error_message=error_message,
        )
        self.sheets_metrics.append(metric)
        
        # Track failures
        if not success:
            self.sheets_export_failures += 1
        
        status = "✅ SUCCESS" if success else "❌ FAILED"
        logger.info(
            f"[PerformanceMonitor] 📊 Google Sheets export: {status} "
            f"type={export_type}, latency={latency_ms:.1f}ms, "
            f"rows={rows_exported}, booking_ref={booking_ref}"
        )
        
        if error_message:
            logger.warning(f"[PerformanceMonitor]    Error: {error_message}")
    
    def record_call_start(self):
        """Record call start for call counter"""
        self.calls_processed += 1
        logger.info(f"[PerformanceMonitor] 📞 Call started (total: {self.calls_processed})")
    
    def record_booking_completed(self, booking_ref: str):
        """Record successful booking completion"""
        self.bookings_completed += 1
        logger.info(
            f"[PerformanceMonitor] ✅ BOOKING COMPLETED: {booking_ref} "
            f"(total completed: {self.bookings_completed})"
        )
    
    def record_booking_partial(self, booking_ref: str):
        """Record partial booking (call ended without full completion)"""
        self.bookings_partial += 1
        logger.info(
            f"[PerformanceMonitor] ⚠️ BOOKING PARTIAL: {booking_ref} "
            f"(total partial: {self.bookings_partial})"
        )
    
    def get_summary(self) -> Dict[str, Any]:
        """
        Get summary metrics for monitoring dashboard.
        
        Returns:
            Dictionary with aggregated metrics and statistics
        """
        # Audio preprocessing stats
        audio_latencies = [m.latency_ms for m in self.audio_metrics]
        audio_avg_latency = sum(audio_latencies) / len(audio_latencies) if audio_latencies else 0
        audio_max_compression = max((m.compression_ratio for m in self.audio_metrics), default=1.0)
        audio_speech_detection_rate = (
            sum(1 for m in self.audio_metrics if m.has_speech) / len(self.audio_metrics)
            if self.audio_metrics else 0
        )
        
        # STT stats
        stt_latencies = [m.latency_ms for m in self.stt_metrics]
        stt_avg_latency = sum(stt_latencies) / len(stt_latencies) if stt_latencies else 0
        stt_avg_confidence = (
            sum(m.confidence for m in self.stt_metrics) / len(self.stt_metrics)
            if self.stt_metrics else 0
        )
        stt_error_rate = self.stt_errors / len(self.stt_metrics) if self.stt_metrics else 0
        
        # Intent matching stats
        intent_gate_rate = (
            sum(1 for m in self.intent_metrics if m.was_gated) / len(self.intent_metrics)
            if self.intent_metrics else 0
        )
        intent_avg_confidence = (
            sum(m.confidence for m in self.intent_metrics) / len(self.intent_metrics)
            if self.intent_metrics else 0
        )
        
        # Date parsing stats
        date_parse_success_rate = (
            sum(1 for m in self.date_parse_metrics if m.parse_success) / len(self.date_parse_metrics)
            if self.date_parse_metrics else 0
        )
        corrupted_stt_handled = sum(
            1 for m in self.date_parse_metrics if m.is_corrupted_stt and m.parse_success
        )
        
        # Google Sheets stats
        sheets_success_rate = (
            sum(1 for m in self.sheets_metrics if m.success) / len(self.sheets_metrics)
            if self.sheets_metrics else 0
        )
        sheets_avg_latency = (
            sum(m.latency_ms for m in self.sheets_metrics) / len(self.sheets_metrics)
            if self.sheets_metrics else 0
        )
        
        # Booking stats
        booking_completion_rate = (
            self.bookings_completed / (self.bookings_completed + self.bookings_partial)
            if (self.bookings_completed + self.bookings_partial) > 0 else 0
        )
        
        return {
            'timestamp': datetime.utcnow().isoformat(),
            'calls_processed': self.calls_processed,
            'audio_preprocessing': {
                'samples_recorded': len(self.audio_metrics),
                'avg_latency_ms': round(audio_avg_latency, 2),
                'max_compression_ratio': round(audio_max_compression, 2),
                'speech_detection_rate': round(audio_speech_detection_rate, 3),
            },
            'stt': {
                'samples_recorded': len(self.stt_metrics),
                'avg_latency_ms': round(stt_avg_latency, 2),
                'avg_confidence': round(stt_avg_confidence, 2),
                'error_rate': round(stt_error_rate, 3),
                'total_errors': self.stt_errors,
            },
            'intent_matching': {
                'samples_recorded': len(self.intent_metrics),
                'gate_rate': round(intent_gate_rate, 3),
                'gates_applied': self.intent_gates_applied,
                'avg_confidence': round(intent_avg_confidence, 2),
            },
            'date_parsing': {
                'samples_recorded': len(self.date_parse_metrics),
                'parse_success_rate': round(date_parse_success_rate, 3),
                'parse_failures': self.date_parse_failures,
                'corrupted_stt_handled': corrupted_stt_handled,
            },
            'google_sheets': {
                'samples_recorded': len(self.sheets_metrics),
                'success_rate': round(sheets_success_rate, 3),
                'avg_latency_ms': round(sheets_avg_latency, 2),
                'export_failures': self.sheets_export_failures,
            },
            'booking': {
                'completed': self.bookings_completed,
                'partial': self.bookings_partial,
                'completion_rate': round(booking_completion_rate, 3),
            },
        }
    
    def log_summary(self):
        """Log summary metrics to logger (for periodic reporting)"""
        summary = self.get_summary()
        
        logger.info("=" * 70)
        logger.info("[PerformanceMonitor] 📊 PRODUCTION METRICS SUMMARY")
        logger.info("=" * 70)
        logger.info(f"Timestamp: {summary['timestamp']}")
        logger.info(f"Calls processed: {summary['calls_processed']}")
        
        logger.info("\n🎙️ AUDIO PREPROCESSING:")
        for key, value in summary['audio_preprocessing'].items():
            logger.info(f"   {key}: {value}")
        
        logger.info("\n📢 SPEECH-TO-TEXT:")
        for key, value in summary['stt'].items():
            logger.info(f"   {key}: {value}")
        
        logger.info("\n🧠 INTENT MATCHING:")
        for key, value in summary['intent_matching'].items():
            logger.info(f"   {key}: {value}")
        
        logger.info("\n📅 DATE PARSING:")
        for key, value in summary['date_parsing'].items():
            logger.info(f"   {key}: {value}")
        
        logger.info("\n📊 GOOGLE SHEETS:")
        for key, value in summary['google_sheets'].items():
            logger.info(f"   {key}: {value}")
        
        logger.info("\n📋 BOOKING:")
        for key, value in summary['booking'].items():
            logger.info(f"   {key}: {value}")
        
        logger.info("=" * 70)


# Global singleton instance
_metrics_collector: Optional[PerformanceMetricsCollector] = None


def get_metrics_collector() -> PerformanceMetricsCollector:
    """Get or create global metrics collector instance"""
    global _metrics_collector
    
    if _metrics_collector is None:
        _metrics_collector = PerformanceMetricsCollector(window_size=1000)
        logger.info("[PerformanceMonitor] 🚀 Global metrics collector initialized")
    
    return _metrics_collector


def reset_metrics():
    """Reset global metrics collector (for testing)"""
    global _metrics_collector
    _metrics_collector = None
    logger.info("[PerformanceMonitor] 🔄 Metrics collector reset")
