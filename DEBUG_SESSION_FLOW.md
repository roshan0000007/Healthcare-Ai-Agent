# 🔍 Debugging Session Flow Issues

## Quick Reference: What Each Log Line Means

### Audio Detection Phase
```
[ConvOrch] 🎤 Audio detected: 100 frames (~32000 bytes)
```
✅ Caller is speaking. Frames are coming in. Next: Transcription.

### Transcription Phase
```
[ConvOrch] 📝 Starting transcription...
[STTProcessor] 📤 Calling Sarvam API: model=saaras:v3, language=en, format=WAV
[STTProcessor] ✅ Sarvam transcription: 'Tomorrow' (Confidence: 0.00)
[ConvOrch] ✅ Transcription: 'Tomorrow'
[ConvOrch]    Confidence: 0.0
[ConvOrch]    Accumulated so far: 'Hi I want to Tomorrow'
```
✅ Speech was converted to text. Accumulating for silence timeout.

### Critical New Line (After Fix)
```
[ConvOrch] 🧹 Audio buffer cleared after transcription
```
✅ **MUST SEE THIS** - Prevents duplicate transcriptions. If missing = bug not applied.

### Silence Timeout Phase (Critical!)
```
[ConvOrch] 🔇 Silence detected for 2.52s - responding to accumulated query
[ConvOrch]    Accumulated text: 'I want tomorrow booking'
```
✅ **THIS MUST HAPPEN** - If you don't see this, silence timeout isn't triggering.
❌ If you see: `⏳ Waiting for caller audio (5.2s)` - Silence timeout failed!

### LLM Processing Phase
```
[ConvOrch] 🔇 GATING AUDIO INPUT (pausing listening)...
[ConvOrch] 🤖 Sending to LLM for response generation...
[ConvOrch]    Turn: 1
[ConvOrch]    Customer input: 'I want tomorrow booking'
```
✅ Audio is gated (paused), LLM is processing.

### LLM Response
```
[ReceptionistFlow] ============ TURN 1 ============
[ReceptionistFlow] Session: 1796897425.171128 (persistent)
[ReceptionistFlow] 👤 Customer input: I want tomorrow booking
[ReceptionistFlow] 🤖 AI response: Perfect! Would you like to book...
[ConvOrch] ✅ LLM Response: 'Perfect! Would you like...'
```
✅ LLM generated response. Session is persistent (same call_id).

### TTS Synthesis
```
[ConvOrch] 🎵 TTS synthesis and playback completed
[ConvOrch]    Audio input will be UNGATED after TTS completes
```
✅ Response sent to caller, listening will resume.

### Back to Listening
```
[ConvOrch] 🎤 Ready for next caller response
[ConvOrch]    Turn count: 2
[ConvOrch]    Session ID: 1796897425.171128 (persistent across all turns)
```
✅ Back to listening. Turn count incremented. Session persists.

---

## 🐛 Common Issues & Fixes

### Issue 1: "Tomorrow Tomorrow Tomorrow..." in logs

**Symptom:**
```
Accumulated so far: 'Hi I want to Tomorrow Tomorrow Tomorrow Tomorrow Tomorrow'
Accumulated so far: 'Hi I want to Tomorrow Tomorrow Tomorrow Tomorrow Tomorrow Tomorrow'
```

**Root Cause:** Buffer not being cleared after transcription.

**Check:**
- Look for: `🧹 Audio buffer cleared after transcription`
- If NOT present: **Fix not applied**

**Solution:**
```python
# In conversation_orchestrator.py around line 155
if stt_session.audio_buffer:
    stt_session.audio_buffer.clear()  # This line MUST be present
    logger.debug(f"[ConvOrch] 🧹 Audio buffer cleared after transcription")
```

---

### Issue 2: LLM Never Called After Silence

**Symptom:**
```
⏳ Waiting for caller audio (1.2s)
⏳ Waiting for caller audio (2.3s)
⏳ Waiting for caller audio (3.4s)
⏳ Waiting for caller audio (5.6s)
... timeout or manual hangup
```

**Root Cause:** Silence timeout detected but `goto_llm_phase` logic not reaching Phase 4.

**Check:**
- Look for: `🔇 Silence detected for X.XXs`
- If present but no LLM call follows: **Logic broken**

**Solution:**
```python
# After silence timeout, these MUST be reset:
consecutive_empty_buffers = 0  # Reset counter to allow phase 4
accumulated_text = ""          # Clear for next turn
# goto_llm_phase = True        # This jumps to phase 4
```

---

### Issue 3: Empty Transcriptions in Logs

**Symptom:**
```
✅ Transcription: ''
Confidence: 0.00
⚠️ Empty transcription text
```

**Root Cause:** Silence window detected, VAD confidence 0.0.

**Expected Behavior:**
- If only empty frames: Continue waiting
- If empty frames + accumulated text: Trigger LLM after 2.5s silence
- If only empty frames for 10+ seconds: Timeout/hangup

**Check:**
```python
if not transcribed_text or not transcribed_text.strip():
    logger.debug(f"[ConvOrch] ⚠️  Empty transcription text")
    accumulated_text += " " + transcribed_text  # Still accumulate
    continue  # Wait for more audio or silence timeout
```

---

### Issue 4: Turn Count Not Incrementing

**Symptom:**
```
Turn: 1
Turn: 1
Turn: 1  # Should be 2, 3, 4...
```

**Root Cause:** `receptionist.context.turn_count` not incrementing properly.

**Check:**
```python
# In receptionist_flow.py process_customer_response():
self.context.turn_count += 1  # This MUST increment before logging
logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")
```

---

### Issue 5: Multiple Calls Interfering

**Symptom:**
```
Call 1: "I want booking"
Call 2: "Hello"
[ConvOrch] Accumulated so far: 'I want booking Hello'  # Mixed!
```

**Root Cause:** Different `call_id` values not properly isolated.

**Check:**
```python
# Each call MUST have unique call_id
# Each call gets UNIQUE ReceptionistFlow(call_id, language)
# Each call gets UNIQUE STT session

# Verify in logs:
[ConvOrch] Session ID: 1796897425.171128 (persistent across all turns)  ✅ Call 1
[ConvOrch] Session ID: 1796897426.123456 (persistent across all turns)  ✅ Call 2
```

---

## 🧪 Test Scenarios

### Scenario 1: Normal Flow
**Input:** Caller says "I want tomorrow booking" then goes silent

**Expected Logs:**
```
✅ Transcription: 'I want'
✅ Transcription: 'tomorrow'
✅ Transcription: 'booking'
🔇 Silence detected for 2.XXs
✅ LLM Response: 'Perfect! Would you...'
🎤 Ready for next caller response
Turn count: 2
```

**If you see:**
- Duplicates → Fix #1 not applied
- No LLM call → Fix #2 not applied
- Turn count stays 1 → Context not updating

---

### Scenario 2: Multiple Concurrent Calls
**Input:** 2 calls simultaneously, each says different things

**Expected Logs:**
```
[ConvOrch] Session ID: call_1 (persistent across all turns)
[ConvOrch] ✅ Transcription: 'booking'

[ConvOrch] Session ID: call_2 (persistent across all turns)
[ConvOrch] ✅ Transcription: 'appointment'

[ConvOrch] Session ID: call_1
🔇 Silence detected - responding
✅ LLM Response: booking-related

[ConvOrch] Session ID: call_2
🔇 Silence detected - responding
✅ LLM Response: appointment-related
```

**If mixed:** Different call_ids not properly isolated

---

### Scenario 3: Empty Audio Followed by Speech
**Input:** 2 seconds silence, then caller speaks

**Expected Logs:**
```
⏳ Waiting for caller audio (0.1s)
⏳ Waiting for caller audio (0.2s)
⏳ Waiting for caller audio (1.5s)
🎤 Audio detected: 100 frames
✅ Transcription: 'Hello'
⏳ Waiting for caller audio (1.0s)
⏳ Waiting for caller audio (2.1s)
🔇 Silence detected for 2.52s
✅ LLM Response: ...
```

---

## 📊 Metrics to Track

Create a simple tracking sheet to verify fixes are working:

| Metric | Expected | Actual | Status |
|--------|----------|--------|--------|
| Duplicate transcriptions per call | 0 | ? | ❓ |
| LLM calls that happen after silence | 95%+ | ? | ❓ |
| Turn count increments correctly | YES | ? | ❓ |
| Multi-call isolation | YES | ? | ❓ |
| Response latency | 2.5-5s | ? | ❓ |
| Calls completed successfully | 90%+ | ? | ❓ |

---

## 🔧 Quick Debug Checklist

- [ ] Do you see `🧹 Audio buffer cleared` after each transcription?
  - **NO?** Buffer clearing not applied
  
- [ ] Do you see `🔇 Silence detected` followed by `🤖 Sending to LLM`?
  - **NO?** Silence timeout logic broken
  
- [ ] Is `Turn count` incrementing (1→2→3...)?
  - **NO?** Context not updating properly
  
- [ ] Do you see unique `Session ID` for each call?
  - **NO?** Call isolation broken
  
- [ ] Do you see `📦 Accumulated so far` with ONE transcription only?
  - **NO, seeing duplicates?** Buffer not cleared
  
- [ ] Does LLM respond within 15 seconds?
  - **NO?** LLM timeout or not being called

---

## 🚀 To Test the Fixes

### Step 1: Deploy the updated code
```bash
# Replace conversation_orchestrator.py and receptionist_flow.py
git diff src/handlers/conversation_orchestrator.py
git diff src/voice/receptionist_flow.py
```

### Step 2: Make a test call
- Caller says: "I want to book an appointment"
- Caller waits 3 seconds (silence)
- Observe logs

### Step 3: Check for success markers
- ✅ See `🧹 Audio buffer cleared`
- ✅ See `🔇 Silence detected for X.XXs`
- ✅ See `✅ LLM Response:`
- ✅ See `Turn count: 2` on next turn
- ✅ See same `Session ID` throughout

### Step 4: If issues persist
1. Check if fixes were actually saved
2. Verify silence_timeout_seconds = 2.5 (not longer)
3. Check if audio_buffer.clear() method exists
4. Look for any import errors or syntax issues

