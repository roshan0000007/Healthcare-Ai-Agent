# Production Monitoring Guide

This guide covers diagnostic logging and performance metrics collection for production deployment of all three major fixes.

## Overview

Three main areas are monitored with comprehensive diagnostics:

1. **Google Sheets Export** - Import errors, trigger functions, export success/failures
2. **Audio Preprocessing Pipeline** - Bandpass, noise suppression, VAD, resampling performance
3. **Intent Matching & Date Parsing** - Confidence gating, STT corruption handling

## Quick Start

### Enable Diagnostic Logging

```python
from src.diagnostics.performance_monitor import get_metrics_collector

# Get the global metrics collector
collector = get_metrics_collector()

# Record metrics as operations complete
collector.record_audio_preprocessing(
    input_bytes=len(audio_data),
    output_bytes=len(processed_audio),
    latency_ms=processing_time_ms,
    has_speech=True,
    vad_confidence=0.95
)

# Get dashboard metrics
metrics = collector.get_summary()
print(metrics)

# Log periodic summary (e.g., every hour)
collector.log_summary()
```

## Monitoring Metrics

### 1. Audio Preprocessing Pipeline

**Key Metrics:**
- **Latency**: Processing time per buffer (target: <20ms @ 8kHz)
- **Compression Ratio**: Output size / Input size (target: ~2.0x for 8kHz→16kHz)
- **Speech Detection Rate**: Percentage of buffers with detected speech
- **VAD Confidence**: Voice Activity Detection confidence scores

**Dashboard Example:**
```
🎙️ AUDIO PREPROCESSING:
   samples_recorded: 1250
   avg_latency_ms: 12.3
   max_compression_ratio: 2.05
   speech_detection_rate: 0.98
```

**Production Alert Thresholds:**
- `avg_latency_ms > 50`: Performance degradation, check system load
- `compression_ratio < 1.8 or > 2.2`: Audio processing issue, verify pipeline
- `speech_detection_rate < 0.7`: VAD misconfiguration or audio quality issue

### 2. Speech-to-Text (STT)

**Key Metrics:**
- **Latency**: Sarvam API response time (target: <2000ms)
- **Confidence**: STT confidence scores (0.0-1.0)
- **Quality**: good/fair/poor classification
- **Error Rate**: Transcription failures

**Dashboard Example:**
```
📢 SPEECH-TO-TEXT:
   samples_recorded: 1250
   avg_latency_ms: 1234.5
   avg_confidence: 0.87
   error_rate: 0.023
   total_errors: 29
```

**Production Alert Thresholds:**
- `avg_latency_ms > 3000`: Sarvam API slow, check network
- `avg_confidence < 0.70`: STT quality degradation
- `error_rate > 0.10`: More than 10% errors, investigate

### 3. Intent Matching with Confidence Gating

**Key Metrics:**
- **Gate Rate**: Percentage of matches rejected as too weak (<0.45 confidence)
- **Gates Applied**: Absolute count of gating decisions
- **Average Confidence**: Intent match confidence distribution
- **Active State**: Booking state when gating occurs

**Dashboard Example:**
```
🧠 INTENT MATCHING:
   samples_recorded: 1250
   gate_rate: 0.08
   gates_applied: 100
   avg_confidence: 0.68
```

**Production Alert Thresholds:**
- `gate_rate > 0.20`: Excessive gating, check if STT is too noisy
- `avg_confidence < 0.55`: Intent matching accuracy may be degraded
- `gates_applied > 500/hour`: High gating frequency, investigate caller audio

**Diagnostic Logging Example (when gating occurs):**
```
[IntentMatcher] ⚠️ Intent confidence too low: 0.20 < 0.45
[IntentMatcher]    During active state 'date_selection', rejecting weak match
   - Intent tag: home_collection
   - Matched keywords: ['आएगा']
   - Active state: date_selection
   - Recommendation: Ask caller to repeat date
```

### 4. Date Parsing with STT Corruption Handling

**Key Metrics:**
- **Parse Success Rate**: Percentage of dates successfully parsed
- **Parse Failures**: Absolute count of failures
- **Corrupted STT Handled**: Count of successfully parsed corrupted phrases
- **Language Distribution**: Parse attempts by language

**Dashboard Example:**
```
📅 DATE PARSING:
   samples_recorded: 1250
   parse_success_rate: 0.98
   parse_failures: 25
   corrupted_stt_handled: 12
```

**Production Alert Thresholds:**
- `parse_success_rate < 0.90`: Date parsing accuracy declining
- `parse_failures > 100/hour`: High parse failure rate
- `corrupted_stt_handled > 50/hour`: High STT corruption, check audio quality

**Diagnostic Logging Example (corruption handled):**
```
[PerformanceMonitor] ⚠️ STT CORRUPTION HANDLED:
   Input: 'अरे आएगा।'
   Parsed: '2025-01-29' (tomorrow)
   Language: 'hi'
   Pattern: Detected arrival keyword 'आएगा' despite corruption
   Recommendation: Transcription quality being affected by background noise
```

### 5. Google Sheets Export

**Key Metrics:**
- **Success Rate**: Percentage of exports that completed successfully
- **Average Latency**: Export operation time (target: <5000ms)
- **Export Failures**: Absolute count of failed exports
- **Rows Exported**: Data volume exported

**Dashboard Example:**
```
📊 GOOGLE SHEETS:
   samples_recorded: 125
   success_rate: 0.98
   avg_latency_ms: 2340.5
   export_failures: 2
```

**Production Alert Thresholds:**
- `success_rate < 0.95`: Export failures occurring, check API credentials
- `avg_latency_ms > 10000`: Network or API slowdown
- `export_failures > 10/hour`: Critical issue, investigate immediately

**Diagnostic Logging Example:**
```
[PerformanceMonitor] 📊 Google Sheets export: ✅ SUCCESS
   Type: complete
   Latency: 2340.5ms
   Rows: 1
   Booking Ref: BKG-2025-01-29-00001

[PerformanceMonitor] 📊 Google Sheets export: ❌ FAILED
   Type: partial
   Latency: 5000ms
   Error: Quota exceeded on GOOGLE_SHEET_ID
   Booking Ref: BKG-2025-01-29-00002
   Recommendation: Check Google API quota limits
```

### 6. Booking Completion

**Key Metrics:**
- **Calls Processed**: Total call count
- **Bookings Completed**: Successful end-to-end bookings
- **Bookings Partial**: Calls ending without full booking
- **Completion Rate**: Percentage of calls resulting in booking

**Dashboard Example:**
```
📋 BOOKING:
   completed: 450
   partial: 50
   completion_rate: 0.90
```

**Production Alert Thresholds:**
- `completion_rate < 0.80`: Booking completion declining
- `completion_rate > 0.95`: Unusually high, verify data integrity

## Integration Points

### In Audio Preprocessing Pipeline

```python
from src.diagnostics.performance_monitor import get_metrics_collector
import time

collector = get_metrics_collector()
start_time = time.time()

# Process audio
processed_audio, stats = pipeline.process(audio_data, sample_rate=8000)

latency_ms = (time.time() - start_time) * 1000

# Record metrics
collector.record_audio_preprocessing(
    input_bytes=len(audio_data),
    output_bytes=len(processed_audio),
    latency_ms=latency_ms,
    has_speech=stats.get('has_speech', False),
    vad_confidence=stats.get('vad_confidence', 1.0),
)
```

### In STT Processor

```python
# After Sarvam API call
collector.record_stt_call(
    provider='sarvam',
    latency_ms=(time.time() - start_time) * 1000,
    confidence=result.confidence,
    transcription_quality='good' if result.confidence > 0.8 else 'fair',
    text_length=len(result.text),
    language=result.language,
)
```

### In Intent Matcher

```python
# After intent matching with gating
collector.record_intent_match(
    intent_tag=intent_match.intent_tag.value,
    confidence=intent_match.confidence,
    was_gated=intent_match.intent_tag.value == 'missing_info',  # Weak match rejected
    active_state=active_booking_state,
    matched_keywords=intent_match.matched_keywords,
    latency_ms=(time.time() - start_time) * 1000,
)
```

### In Date Parsing

```python
# After parsing attempt
collector.record_date_parse(
    language=language,
    input_expression=user_input,
    parse_success=parsed_date is not None,
    parsed_date=parsed_date,
    latency_ms=(time.time() - start_time) * 1000,
    is_corrupted_stt=detected_corruption,
)
```

### In Google Sheets Export

```python
# After export attempt
collector.record_google_sheets_export(
    export_type='complete' if full_booking else 'partial',
    success=export_success,
    latency_ms=(time.time() - start_time) * 1000,
    rows_exported=1 if export_success else 0,
    booking_ref=booking_ref,
    error_message=error_msg if not export_success else None,
)
```

### In Booking Lifecycle

```python
# When call starts
collector.record_call_start()

# When booking completes
collector.record_booking_completed('BKG-2025-01-29-00001')

# When call ends without full booking
collector.record_booking_partial('BKG-2025-01-29-00002')
```

## Monitoring Dashboard Setup

### Prometheus Export (Optional)

For integration with Prometheus/Grafana, expose metrics via HTTP endpoint:

```python
from flask import Flask, jsonify
from src.diagnostics.performance_monitor import get_metrics_collector

app = Flask(__name__)

@app.route('/metrics/summary')
def metrics_summary():
    """Expose metrics as JSON for Prometheus scraping"""
    collector = get_metrics_collector()
    return jsonify(collector.get_summary())
```

### CloudWatch Integration (Optional)

```python
import boto3
from src.diagnostics.performance_monitor import get_metrics_collector

cloudwatch = boto3.client('cloudwatch')
collector = get_metrics_collector()

metrics = collector.get_summary()

cloudwatch.put_metric_data(
    Namespace='ApolloHealthcare',
    MetricData=[
        {
            'MetricName': 'STTAverageLatency',
            'Value': metrics['stt']['avg_latency_ms'],
            'Unit': 'Milliseconds',
        },
        {
            'MetricName': 'BookingCompletionRate',
            'Value': metrics['booking']['completion_rate'] * 100,
            'Unit': 'Percent',
        },
    ]
)
```

## Troubleshooting Guide

### High Audio Preprocessing Latency (>50ms)

1. Check system CPU load
2. Verify scipy/numpy availability (critical for performance)
3. Check audio buffer sizes (may be too large)
4. Consider reducing FFT size in spectral subtraction

**Diagnostic Command:**
```python
collector = get_metrics_collector()
audio_metrics = list(collector.audio_metrics)
slow_runs = [m for m in audio_metrics if m.latency_ms > 50]
print(f"Slow runs: {len(slow_runs)}/{len(audio_metrics)}")
```

### Low STT Confidence (<0.70)

1. Check audio quality and noise levels
2. Verify bandwidth allocation to Sarvam API
3. Check if Sarvam service is experiencing issues
4. Increase pre-processing noise suppression aggressiveness

**Diagnostic Command:**
```python
collector = get_metrics_collector()
stt_metrics = list(collector.stt_metrics)
low_conf = [m for m in stt_metrics if m.confidence < 0.70]
print(f"Low confidence: {len(low_conf)}/{len(stt_metrics)}")
print(f"Average: {sum(m.confidence for m in stt_metrics)/len(stt_metrics):.3f}")
```

### High Intent Gating Rate (>20%)

1. Check audio noise levels (may be corrupting STT)
2. Review STT confidence distribution
3. Consider adjusting confidence threshold (0.45) if too aggressive
4. Verify booking state detection is working

**Diagnostic Command:**
```python
collector = get_metrics_collector()
intent_metrics = list(collector.intent_metrics)
gated = [m for m in intent_metrics if m.was_gated]
print(f"Gating rate: {len(gated)/len(intent_metrics):.1%}")
print(f"Gated intents: {set(m.intent_tag for m in gated)}")
```

### High Date Parse Failures (>10%)

1. Check if STT is producing corrupted output
2. Review language detection accuracy
3. Verify expanded keyword coverage for new patterns
4. Check if new languages need support

**Diagnostic Command:**
```python
collector = get_metrics_collector()
date_metrics = list(collector.date_parse_metrics)
failures = [m for m in date_metrics if not m.parse_success]
print(f"Failure rate: {len(failures)/len(date_metrics):.1%}")
print(f"Sample failures: {[(m.language, m.input_expression) for m in failures[:5]]}")
```

## Performance Tuning

### Recommended Settings for Production

```python
# In src/config.py or environment variables

# Audio Preprocessing
NOISE_GATE_THRESHOLD=0.03              # Increased for noisy environments
NOISE_SPECTRAL_ENABLED=true            # Enable spectral subtraction
NOISE_VAD_ENABLED=true                 # Enable VAD

# Intent Matching
INTENT_CONFIDENCE_THRESHOLD=0.45       # Min confidence for acceptance
DATE_SELECTION_THRESHOLD=0.50          # Stricter during active date_selection

# STT
SARVAM_STT_MODEL=saaras:v3            # Latest Sarvam model
STT_TIMEOUT_SECONDS=10                 # API timeout
```

## Alerting Rules

### PagerDuty Integration Example

```yaml
# Alert definition
alert: HighSTTErrorRate
expr: stt_error_rate > 0.1
for: 5m
labels:
  severity: critical
annotations:
  summary: "STT error rate {{ $value | humanizePercentage }}"
  description: "STT processing has >10% error rate for 5 minutes"
  action: "Check Sarvam API status and audio quality"

alert: BookingCompletionDecline
expr: booking_completion_rate < 0.80
for: 1h
labels:
  severity: warning
annotations:
  summary: "Booking completion rate {{ $value | humanizePercentage }}"
  description: "Booking completion below 80% threshold"
  action: "Investigate audio quality, intent matching, date parsing"
```

## Support & Debugging

For production issues, enable debug logging:

```python
import logging
logging.getLogger('src.diagnostics').setLevel(logging.DEBUG)
logging.getLogger('src.stt').setLevel(logging.DEBUG)
logging.getLogger('src.services').setLevel(logging.DEBUG)
```

Then examine logs for diagnostic patterns:
- `[PerformanceMonitor]`: Metric collection points
- `[NoiseCancellation]`: Audio preprocessing details
- `[STTProcessor]`: STT processing steps
- `[IntentMatcher]`: Intent matching decisions
- `[SlotQuery]`: Date parsing attempts
