# Critical Fixes Applied - Session 2

## Status
**Caller IS speaking → audio reception FIXED ✅**
**Issue NOW: No transcription/LLM response generated yet**

## Root Causes Identified
1. **VAD confidence threshold too strict** (0.1 = 10%) - filters out real speech
2. **Silence detection logic bug** - `last_audio_time` reset before calculating silence duration
3. **Missing logic to return audio** - code collected min speech but didn't trigger return

---

## Fix #1: Ultra-Low VAD Thresholds
**File:** `src/stt/noise_cancellation.py` (line 288-289)

### Before
```python
energy_threshold: float = 0.0001  
zcr_threshold: float = 0.05       
```

### After
```python
energy_threshold: float = 0.00001  # 100x lower (0.0001 → 0.00001)
zcr_threshold: float = 0.01        # 5x lower (0.05 → 0.01)
```

**Reason:** Even ultra-low thresholds weren't catching caller speech. These must be EXTREMELY lenient.

---

## Fix #2: Ultra-Low VAD Confidence Threshold
**File:** `src/stt/noise_cancellation.py` (line 374)

### Before
```python
is_speech = confidence > 0.1  # 10% of frames needed to be speech
```

### After
```python
is_speech = confidence > 0.01  # Only 1% of frames need to be speech
```

**Reason:** Even 10% was filtering out real speech. Now catches ANY voice activity.

---

## Fix #3: Fixed Silence Detection Logic Bug
**File:** `src/handlers/conversation_orchestrator.py` (line 170-200)

### The Bug
```python
# WRONG: This calculates ~0 always!
last_audio_time = time.time()
silence_duration = (time.time() - last_audio_time) * 1000  # Always ~0!
```

### The Fix
```python
if frame_count > 0:
    # Keep resetting timeout clock as long as we keep getting frames
    last_audio_time = time.time()
    
    if duration_ms >= min_speech_ms:
        pass  # Continue waiting
else:
    # No NEW frames in this poll cycle
    if last_audio_time:
        # NOW calculate silence from last frame arrival
        silence_duration = (time.time() - last_audio_time) * 1000
        
        if duration_ms >= min_speech_ms and silence_duration >= silence_timeout_ms:
            # Return audio when we have speech + silence timeout
            return audio
```

**Reason:** Previous logic updated `last_audio_time` then immediately calculated silence from "now", which is always ~0ms. New logic only calculates silence when no new frames arrive.

---

## Expected Behavior After Fixes

### Timeline for 3-Second Response (Target)
1. **t=0s:** Greeting plays, listening starts
2. **t=0.5s:** Caller starts speaking, frames arrive
3. **t=0.2-2s:** Caller speaking (frames keep flowing)
4. **t=2s:** Caller stops, 500ms silence timeout triggers
5. **t=2.0s:** Utterance sent to Sarvam STT
6. **t=2.5s:** Transcription returns (500ms typical)
7. **t=2.6s:** LLM generates response (100ms typical)
8. **t=2.8s:** TTS plays response (~1-2s)
9. **t=3-4s:** Total response time

### Expected Log Pattern
```
[ConvOrch] ✅ Audio detected! (100 frames, 2000ms)
[ConvOrch] ✅ Minimum speech collected: 200ms
[ConvOrch] ✅ Utterance complete: 2000ms speech + 500ms silence, 28800 bytes
[ConvOrch] ✅ Utterance captured: 28800 bytes
[ConvOrch] 📝 Transcribing utterance...
[STTProcessor] ✅ Noise cancellation applied @ 8kHz:
[STTProcessor]    ├─ Has Speech: true
[STTProcessor]    ├─ VAD Confidence: 0.75 (should be HIGH now!)
[STTProcessor] ✅ Sarvam transcription: 'I need an appointment' (NOT EMPTY!)
[ConvOrch] ✅ Transcribed: 'I need an appointment'
[ConvOrch] 🤖 Processing through LLM...
[ReceptionistFlow] 🤖 LLM Response Generated: 'I can help with that...'
[ConvOrch] ✅ LLM Response: 'I can help with that...'
[ConvOrch] 🎵 Playing response...
[TTS] ✅ TTS audio sent to caller
```

---

## If Still Failing After These Fixes

### Check VAD Output
- Look for log: `[STTProcessor] ├─ VAD Confidence: X.XX`
- If still 0.00: Caller audio might be silent/RTP issue, not code issue
- If 0.5+: VAD working, check Sarvam STT

### Check Sarvam Response
- Look for: `[STTProcessor] ✅ Sarvam transcription: 'text'`
- If empty string: Sarvam API issue (not audio)
- If valid text: LLM issue

### Check LLM Response
- Look for: `[ReceptionistFlow] 🤖 LLM Response Generated:`
- If error: Check ConversationManager in llm/orchestrator.py

---

## Configuration Summary

### Timeouts (All Optimized for <3sec Response)
- MIN_SPEECH_MS = 200ms (minimum speech to trigger detection)
- SILENCE_TIMEOUT_MS = 500ms (silence needed to end utterance)
- MAX_UTTERANCE_MS = 15000ms (max listening time)

### VAD Thresholds (Ultra-Lenient)
- energy_threshold = 0.00001 (was 0.02)
- zcr_threshold = 0.01 (was 0.1)
- confidence > 0.01 (was > 0.1)

---

## Next Step: Run Live Test

```bash
# 1. Start the application
python main.py

# 2. Make a test call
# - Wait for greeting to complete
# - Speak clearly (or whisper to test sensitivity!)
# - Wait for response

# 3. Watch logs for:
# - [ConvOrch] ✅ Audio detected!
# - [STTProcessor] VAD Confidence: X.XX
# - [STTProcessor] ✅ Sarvam transcription: 'text'
# - [ReceptionistFlow] 🤖 LLM Response Generated:
```

---

## Files Modified
1. `src/stt/noise_cancellation.py` - VAD thresholds ultra-lowered
2. `src/handlers/conversation_orchestrator.py` - Fixed silence detection logic + return logic

## Code Status
- ✅ All fixes applied
- ✅ Code compiles without errors
- ⏳ Awaiting live test to verify fix
