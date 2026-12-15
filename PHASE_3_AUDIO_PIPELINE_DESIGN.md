# PHASE 3: Clean Audio Processing Pipeline with VAD & STT Gating

## ROOT CAUSE ANALYSIS: Why Background Voices Are Accepted

After analyzing the complete pipeline, I found **4 conflicting VAD systems with NO caller-only filtering**:

### Current Broken Flow:

```
RTP Audio Reception
  ↓
_receive_rtp_loop() (src/services/media_service.py)
  ├─ Decodes µ-law to PCM
  ├─ Adds to AudioBuffer (frames_received++)
  └─ No filtering - ALL audio accepted
  
Utterance Collection
  ↓
_wait_for_complete_utterance() (src/handlers/conversation_orchestrator.py)
  ├─ Accumulates frames by TIME (not speaker)
  ├─ Waits for 1200ms silence
  ├─ No VAD check on accumulated frames
  └─ No caller verification
  
4 Conflicting VAD Systems (NONE COORDINATED):
  ├─ System A: audio_frame_manager.py::is_speech_frame()
  │  └─ Only checks amplitude, never called in main flow
  │
  ├─ System B: stt_detection_engine.py::detect_vad_confidence()
  │  └─ Checks if transcript LOOKS like speech (not audio)
  │  └─ Only called after STT already received background text
  │
  ├─ System C: noise_cancellation.py::NoiseGate
  │  └─ Gates audio (muting, not detection)
  │  └─ Passive filtering, not speaker separation
  │
  └─ System D: stt_audio_filter.py::remove_silence_frames()
     └─ Removes silence (but not background speech)
     └─ Background speech still passes as "speech"

STT Submission
  ↓
_transcribe_utterance() (src/handlers/conversation_orchestrator.py)
  ├─ Submits accumulated audio to Sarvam STT
  ├─ NO PRE-FLIGHT CHECKS
  ├─ No validation of audio quality
  ├─ No caller-only filtering
  └─ Background voices transcribed as valid caller input
```

### Why This Is Broken:

1. **No Speaker Identification**: System doesn't know who's speaking
2. **No Caller Verification**: Any speech is accepted
3. **No Audio Quality Checks**: Background TV, music, ambient sound all pass
4. **VAD Systems Not Integrated**: Each system operates independently
5. **No Pre-STT Gating**: Background audio sent to STT before validation

**Result**: "What time do you close?" (from TV) → Transcribed as caller intent → System responds to TV

---

## SOLUTION: Unified Audio Processing Pipeline

### New Architecture (CLEAN):

```
┌─────────────────────────────────────────────────────────────────┐
│ STAGE 1: RTP RECEPTION & DECODING (Already Working)              │
└─────────────────────────────────────────────────────────────────┘
   ↓
_receive_rtp_loop() 
  ├─ RTP packet arrives
  ├─ Decode µ-law to PCM 16-bit
  └─ [NEW] Tag frame with metadata (source IP, sequence, timestamp)
   ↓

┌─────────────────────────────────────────────────────────────────┐
│ STAGE 2: AUDIO BUFFERING & FRAME ANALYSIS (NEW UNIFIED)          │
└─────────────────────────────────────────────────────────────────┘
   ↓
AudioFrameAnalyzer.analyze_frame(pcm_frame)
  ├─ Calculate amplitude histogram
  ├─ Detect speech/silence/noise characteristics
  ├─ Estimate signal-to-noise ratio (SNR)
  ├─ Track speaker consistency (is this the same speaker?)
  └─ Frame result: {is_speech, amplitude, snr, speaker_consistency}
   ↓

┌─────────────────────────────────────────────────────────────────┐
│ STAGE 3: UNIFIED VAD (SINGLE SYSTEM)                             │
└─────────────────────────────────────────────────────────────────┘
   ↓
UnifiedVAD.detect_speech(frame_analysis, context)
  ├─ Input: Frame analysis from Stage 2
  ├─ Check 1: Does amplitude exceed noise floor?
  ├─ Check 2: Is SNR adequate (not just noise)?
  ├─ Check 3: Is speaker consistent with established caller?
  ├─ Output: {is_caller_speech: bool, confidence: 0.0-1.0}
  └─ Decision: Pass to utterance buffer or discard
   ↓

┌─────────────────────────────────────────────────────────────────┐
│ STAGE 4: UTTERANCE COLLECTION (ENHANCED)                         │
└─────────────────────────────────────────────────────────────────┘
   ↓
_wait_for_complete_utterance()
  ├─ Accumulate only frames marked "is_caller_speech: True"
  ├─ Background frames: Discard immediately (don't accumulate)
  ├─ Detect utterance boundary (silence + min speech)
  └─ Quality metric: What % of accumulated audio was caller speech?
   ↓

┌─────────────────────────────────────────────────────────────────┐
│ STAGE 5: PRE-STT VALIDATION GATING (NEW)                         │
└─────────────────────────────────────────────────────────────────┘
   ↓
PreSTTValidator.validate_utterance(audio_data, quality_metrics)
  ├─ Check: Minimum caller speech % (e.g., >70% must be caller)
  ├─ Check: Minimum duration (e.g., >200ms actual caller speech)
  ├─ Check: Signal quality (SNR, amplitude not distorted)
  ├─ Check: Not just noise/music/background
  ├─ Decision: Pass to STT or ask caller to repeat
  └─ Validation result: {valid: bool, confidence: 0.0-1.0, reason: str}
   ↓

┌─────────────────────────────────────────────────────────────────┐
│ STAGE 6: STT SUBMISSION (ONLY IF VALIDATED)                      │
└─────────────────────────────────────────────────────────────────┘
   ↓
_transcribe_utterance()
  ├─ [CHECK] PreSTTValidator result
  ├─ If valid: Submit to Sarvam STT
  ├─ If invalid: 
  │  ├─ Log "Background audio detected"
  │  ├─ Ask caller "Could you please repeat?"
  │  └─ Return to utterance collection
  └─ [NEW] Log validation metrics with STT result
   ↓

┌─────────────────────────────────────────────────────────────────┐
│ STAGE 7: TRANSCRIPT VALIDATION (NEW)                             │
└─────────────────────────────────────────────────────────────────┘
   ↓
TranscriptValidator.validate(transcript, audio_quality)
  ├─ Check: Does transcript match audio duration?
  ├─ Check: Is confidence high enough?
  ├─ Check: Does it make sense in conversation context?
  ├─ Reject: Noise/music fragments (e.g., "♪ ♫ ♭")
  └─ Invalid → Ask to repeat, return to utterance collection
```

---

## IMPLEMENTATION DETAILS

### Component 1: AudioFrameAnalyzer (New)

**Location**: `src/audio/frame_analyzer.py` (NEW FILE)

```python
from dataclasses import dataclass
from typing import Optional
import statistics

@dataclass
class FrameAnalysis:
    """Analysis of a single audio frame"""
    amplitude: int  # RMS amplitude
    is_speech: bool  # Basic speech/silence
    snr_db: float  # Signal-to-noise ratio in dB
    is_noise_only: bool  # Is this just background noise?
    speaker_consistency: float  # 0.0-1.0, matches established caller speaker?
    confidence: float  # 0.0-1.0

class AudioFrameAnalyzer:
    """Analyze individual frames for VAD"""
    
    def analyze_frame(self, pcm_frame: bytes) -> FrameAnalysis:
        """
        Analyze a single 160-byte PCM frame (20ms @ 8kHz)
        
        Returns:
            FrameAnalysis with comprehensive frame metrics
        """
        amplitude = self._calculate_amplitude(pcm_frame)
        is_speech = amplitude > self.noise_floor * 1.5
        snr_db = self._calculate_snr(amplitude)
        is_noise_only = snr_db < 5.0  # Very low SNR = noise only
        speaker_consistency = self._match_speaker_model(pcm_frame)
        
        return FrameAnalysis(
            amplitude=amplitude,
            is_speech=is_speech,
            snr_db=snr_db,
            is_noise_only=is_noise_only,
            speaker_consistency=speaker_consistency,
            confidence=1.0 if is_speech and not is_noise_only else 0.0
        )
```

### Component 2: UnifiedVAD (Replaces 4 Systems)

**Location**: `src/audio/unified_vad.py` (NEW FILE)

```python
class UnifiedVAD:
    """SINGLE VAD system (replaces 4 conflicting systems)"""
    
    def __init__(self):
        self.caller_speaker_model = None  # Established from first caller speech
        self.background_speech_model = None  # Learned from background speakers
    
    def detect_caller_speech(self, frame_analysis: FrameAnalysis) -> tuple[bool, float]:
        """
        Determine if frame is caller speech
        
        Returns:
            (is_caller_speech: bool, confidence: 0.0-1.0)
        """
        
        # Check 1: Is this speech or noise?
        if not frame_analysis.is_speech or frame_analysis.is_noise_only:
            return False, 0.0
        
        # Check 2: SNR adequate?
        if frame_analysis.snr_db < 3.0:
            return False, 0.0  # Too much noise
        
        # Check 3: Speaker consistency
        if self.caller_speaker_model:
            # We've established a caller speaker
            if frame_analysis.speaker_consistency > 0.7:
                return True, 0.9  # High confidence - same speaker
            elif frame_analysis.speaker_consistency > 0.3:
                return True, 0.5  # Medium confidence
            else:
                return False, 0.1  # Low confidence - different speaker
        else:
            # First caller utterance - establish speaker
            self.caller_speaker_model = frame_analysis
            return True, 0.8
```

### Component 3: PreSTTValidator (New Gate)

**Location**: `src/audio/pre_stt_validator.py` (NEW FILE)

```python
@dataclass
class ValidationResult:
    valid: bool
    confidence: float
    reason: str
    caller_speech_percentage: float
    quality_score: float

class PreSTTValidator:
    """Validates utterance before submitting to STT"""
    
    async def validate_utterance(
        self,
        audio_data: bytes,
        frame_analyses: List[FrameAnalysis]
    ) -> ValidationResult:
        """
        Pre-flight check before STT
        
        Rejects:
        - Background-only speech
        - Poor signal quality
        - Noise/music/music
        - Too short (fragments)
        
        Returns:
            ValidationResult with reason if invalid
        """
        
        # Metric 1: What % was caller speech vs background?
        caller_frames = sum(1 for f in frame_analyses if f.speaker_consistency > 0.7)
        caller_speech_pct = (caller_frames / len(frame_analyses)) * 100 if frame_analyses else 0
        
        # Metric 2: Average SNR
        snr_values = [f.snr_db for f in frame_analyses if f.is_speech]
        avg_snr = statistics.mean(snr_values) if snr_values else 0
        
        # Metric 3: Speech duration
        duration_ms = len(audio_data) / 16  # 16 bytes per ms @ 8kHz PCM
        
        # Validation checks
        if caller_speech_pct < 60:
            return ValidationResult(
                valid=False,
                reason="Background speech detected (< 60% caller)",
                caller_speech_percentage=caller_speech_pct,
                confidence=0.3,
                quality_score=0.0
            )
        
        if avg_snr < 2.0:
            return ValidationResult(
                valid=False,
                reason="Poor signal quality (SNR too low)",
                caller_speech_percentage=caller_speech_pct,
                confidence=0.3,
                quality_score=0.0
            )
        
        if duration_ms < 200:
            return ValidationResult(
                valid=False,
                reason="Too short (< 200ms)",
                caller_speech_percentage=caller_speech_pct,
                confidence=0.4,
                quality_score=0.0
            )
        
        # Valid utterance
        quality_score = min(1.0, (caller_speech_pct / 100.0) * (avg_snr / 15.0))
        
        return ValidationResult(
            valid=True,
            reason="Valid caller utterance",
            caller_speech_percentage=caller_speech_pct,
            confidence=0.95,
            quality_score=quality_score
        )
```

---

## INTEGRATION POINTS

### 1. Update _receive_rtp_loop() in media_service.py

**Current**: Just decodes and buffers
**New**: Analyze frames during reception

```python
async def _receive_rtp_loop(self) -> None:
    """Receive and analyze RTP frames"""
    
    while self.is_active:
        try:
            # Receive RTP packet...
            pcm_frame = decode_ulaw(rtp_data)
            
            # [NEW] Analyze frame
            frame_analysis = self.frame_analyzer.analyze_frame(pcm_frame)
            
            # [NEW] Only buffer caller speech
            if frame_analysis.is_caller_speech:
                await self._queue_incoming_frame(pcm_frame, frame_analysis)
            else:
                # Background frame - log and discard
                logger.debug(f"[RTP-RX] Background audio: SNR={frame_analysis.snr_db:.1f}dB, skip")
                
        except Exception as e:
            logger.error(f"[RTP-RX] Error: {e}")
```

### 2. Update _wait_for_complete_utterance() in conversation_orchestrator.py

**Current**: Accumulates ALL audio
**New**: Tracks quality metrics

```python
async def _wait_for_complete_utterance(stt_manager, ...):
    """Wait for complete utterance, track quality"""
    
    utterance_frames = []  # Track frame analyses
    
    while True:
        # Get next frame with analysis
        frame_data, frame_analysis = await audio_session.get_frame_with_analysis()
        
        if frame_analysis.is_caller_speech:
            utterance_frames.append(frame_analysis)
            audio += frame_data
        else:
            logger.info(f"Background frame detected, skipping")
        
        # Check for utterance end (silence + min speech)
        if should_end_utterance(utterance_frames):
            # [NEW] Calculate quality metrics
            quality_metrics = calculate_quality(utterance_frames, audio)
            
            # [NEW] Pre-validate before STT
            validation = await pre_stt_validator.validate_utterance(
                audio, 
                utterance_frames
            )
            
            if validation.valid:
                return audio, quality_metrics
            else:
                logger.warning(f"Utterance invalid: {validation.reason}")
                # Ask caller to repeat
                return None  # Trigger re-recording
```

---

## FILES TO CREATE

| File | Purpose |
|------|---------|
| `src/audio/frame_analyzer.py` | Audio frame analysis (amplitude, SNR, speaker consistency) |
| `src/audio/unified_vad.py` | SINGLE VAD system (replaces 4 conflicting ones) |
| `src/audio/pre_stt_validator.py` | Pre-STT validation gate |
| `src/audio/speaker_model.py` | Speaker identification and matching |

## FILES TO DELETE (Conflicting VAD Systems)

| File | Reason |
|------|--------|
| `src/stt/stt_detection_engine.py` (VAD part only) | Conflicts with unified system |
| `src/stt/noise_cancellation.py` | Passive filtering, not detection |
| `src/stt/stt_audio_filter.py` | Silence removal only, no caller filtering |
| `src/voice/audio_frame_manager.py` (VAD part only) | Not integrated into main flow |

## TESTING EXPECTATIONS

### Test 1: Caller Speaking Alone
```
Audio: Caller says "CBC test"
Expected: 
  - 100% caller speech detected
  - Passed to STT
  - Transcript: "CBC test"
  - Booking workflow activated ✓
```

### Test 2: TV in Background
```
Audio: Caller silent, TV says "What time do you close?"
Expected:
  - 0% caller speech detected
  - Frame rejected during reception
  - Not accumulated in utterance buffer
  - Not sent to STT ✓
```

### Test 3: Caller + TV Overlap
```
Audio: Caller says "Tomorrow" while TV plays
Expected:
  - Caller speech separated from TV
  - >70% caller speech percentage
  - Passed to STT
  - Transcript focuses on caller
  - Date extracted from caller only ✓
```

### Test 4: Background Person Talking
```
Audio: Caller silent, family member nearby
Expected:
  - Different speaker detected
  - <60% speaker consistency
  - Rejected pre-STT validation
  - Ask caller to repeat ✓
```

---

## SUCCESS METRICS

**Before (Broken)**:
- Background TV voice → Transcribed → AI responds to TV → Caller confused
- Multi-speaker → Both transcribed → Confused intent → Wrong booking
- Background music → "noise" → Sent to STT → Garbage output

**After (Fixed)**:
- Background TV voice → Rejected at frame level → Never reaches STT ✓
- Multi-speaker → Caller identified → Only caller transcribed ✓
- Background music → SNR check fails → Rejected → Ask to repeat ✓

---

## NEXT: Implementation & Integration

After this design is approved:
1. Create the 4 new files
2. Integrate into media_service.py reception
3. Integrate into conversation_orchestrator.py collection
4. Test with real calls
5. Remove old conflicting VAD systems
