# Root Cause Analysis - Caller Speech Not Transcribed

## The Problem
Logs show:
```
[ConvOrch] ✅ Audio detected! (16 frames, 320ms)
[ConvOrch] ⚠️  Max utterance duration reached (30s)
[ConvOrch] 📊 Final state: 100 frames, 2000ms duration
[STTProcessor] ⚠️ No speech detected in audio (VAD confidence: 0.00)
[STTProcessor] ✅ Sarvam transcription: '' (EMPTY!)
```

**Timeline:**
- t=0s: Greeting completes, listening starts
- t=1.4s: First 16 frames detected (320ms of audio)
- t=16.4s: Max timeout triggers with 100 frames (2000ms of audio)
- Result: Audio collected but VAD confidence = 0.00 (no speech detected)

---

## Root Cause: Silence Frames Being Buffered

### The Issue
1. **RTP keeps sending frames** even when caller is silent (normal for SIP)
2. **ALL RTP frames are queued** to the buffer, including silence/comfort noise
3. **Buffer accumulates** 100 frames over 15 seconds
4. **VAD analyzes the silence** and returns confidence=0.00
5. **No transcription** is generated from silence

### Why VAD Returns 0.00
The VAD processes 100 frames of RTP "comfort noise" that have:
- Energy < 500 (virtually silent)
- Near-zero zero-crossing rate
- No distinguishable speech patterns
- Result: confidence = 0.00

### Why Silence Timeout Never Triggers
The old logic was:
```python
if frame_count > 0:
    last_audio_time = time.time()  # Update to NOW every 100ms
else:
    # Only check silence when frame_count == 0
    silence_duration = (time.time() - last_audio_time)  # Always < 100ms!
```

**Problem:** Since RTP frames keep arriving (even if silent), `frame_count > 0` is ALWAYS true, so silence timeout NEVER triggers!

---

## The Fix: Multi-Layer Approach

### Fix #1: Skip Silence Frames at RTP Reception
**File:** `src/services/media_service.py` (line 289-301)

**Concept:** Detect and discard near-silent RTP frames BEFORE they reach the buffer.

```python
# Calculate frame energy (RMS of samples)
frame_array = np.frombuffer(pcm_frame, dtype=np.int16).astype(np.float32)
energy = np.sqrt(np.mean(frame_array ** 2))

# Skip frames with energy < 500 (essentially silence)
if energy < 500:
    logger.debug(f"[RTP-RX] 🔇 Skipping silence frame (energy={energy:.0f})")
    return  # Don't queue to STT buffer
```

**Benefits:**
- Prevents buffer bloat from RTP comfort noise
- Real speech frames have energy > 2000, so won't be filtered
- Whisper/quiet speech has energy > 500, so will pass through

### Fix #2: Proper Silence Timeout Logic
**File:** `src/handlers/conversation_orchestrator.py` (line 170-200)

**Concept:** Only update `last_frame_time` when NEW frames actually arrive.

```python
if frame_count > last_frame_count:
    last_frame_time = time.time()  # Mark when NEW frames arrived
    logger.info(f"[ConvOrch] 📈 Frame update: {last_frame_count} → {frame_count}")

# Calculate silence from LAST new frame, not from "now"
silence_duration = (time.time() - last_frame_time) * 1000

if silence_duration >= 500ms:  # Return after 500ms of no new frames
    return audio  # Trigger utterance return
```

**Benefits:**
- Correctly detects when frame arrival STOPS
- Properly calculates silence duration from actual frame arrival time
- Triggers utterance return within 500ms of silence (instead of 15 seconds!)

### Fix #3: Ultra-Low VAD Thresholds (Already Applied)
**File:** `src/stt/noise_cancellation.py`

- energy_threshold = 0.00001 (was 0.02)
- zcr_threshold = 0.01 (was 0.1)
- confidence > 0.01 (was > 0.1)

**Benefit:** Even if some quiet frames get through, VAD will still detect real speech

---

## Expected Behavior After Fixes

### New Timeline for Caller Speaking
1. **t=0s:** Greeting completes
2. **t=0.5s:** Caller speaks, real speech frames arrive (energy > 2000)
3. **t=0.5-2s:** Silence frames skipped, real frames buffered
4. **t=2s:** Caller stops, silence frames skipped, no new frames for 500ms
5. **t=2.5s:** Silence timeout triggers → audio returned to transcriber
6. **t=2.6s:** Sarvam transcription returns with actual text
7. **t=2.7s:** LLM generates response
8. **t=3-4s:** TTS plays to caller
**Total: ~3-4 seconds response time ✅**

### Expected Logs After Fix
```
[RTP-RX] ✅ Audio detected! (12 real frames, 240ms)
[RTP-RX] 🔇 Skipping silence frame (energy=10)
[RTP-RX] 🔇 Skipping silence frame (energy=25)
[ConvOrch] 📈 Frame update: 0 → 12 frames
[ConvOrch] ✅ Utterance complete: 2000ms speech + 520ms silence, 25600 bytes
[STTProcessor] ✅ Noise cancellation applied @ 8kHz:
[STTProcessor]    ├─ Has Speech: true
[STTProcessor]    ├─ VAD Confidence: 0.85
[STTProcessor] ✅ Sarvam transcription: 'I need an appointment' (NOT EMPTY!)
[ConvOrch] ✅ Transcribed: 'I need an appointment'
[ReceptionistFlow] 🤖 LLM Response Generated: 'I can help with that'
[TTS] ✅ Audio sent to caller
```

---

## Energy Threshold Explanation

### Why 500 for silence threshold?
- **Silence/near-silence:** energy 0-500 (RTP comfort noise)
- **Whisper (quiet speech):** energy 500-1500 (will pass, good!)
- **Normal speech:** energy 2000-20000 (will definitely pass)
- **Loud speech:** energy 20000+ (will pass)

This threshold allows even whispered speech through while filtering RTP silence frames.

---

## Summary of Changes

| File | Change | Impact |
|------|--------|--------|
| `src/services/media_service.py` | Added silence frame detection (energy < 500) | Prevents buffer bloat from RTP silence |
| `src/handlers/conversation_orchestrator.py` | Fixed silence timeout to track frame arrival time | Triggers utterance return in 500ms instead of 15s |
| `src/stt/noise_cancellation.py` | Ultra-low VAD thresholds (already applied) | Catches even quiet real speech |

---

## Testing

### Quick Test
1. Start app: `python main.py`
2. Make call, wait for greeting
3. SPEAK for 2-3 seconds (even quietly!)
4. Stop speaking
5. Wait for response within 3-4 seconds

### Expected Success
- Caller hears AI response within 3-4 seconds
- Logs show "Utterance complete" message
- Logs show "Sarvam transcription: 'your words'" (not empty)

### If Still Failing
- Check logs for `[RTP-RX] 🔇 Skipping silence frame` - if many frames are skipped, good!
- Check VAD confidence - should be > 0.5 on real speech
- If Sarvam still returns empty, it's an API or speech quality issue (not code)
