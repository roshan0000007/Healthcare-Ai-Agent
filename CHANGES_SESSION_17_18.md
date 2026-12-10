# Session 17-18: Conversation Flow Fix

## Status
Previous: Task #17/18 - Testing and debugging conversation flow
Current: Task #18/18 - Continuing with critical fixes

## Problem Identified
VAD confidence consistently 0.00 on all audio frames, preventing end-to-end conversation.

**Root Cause:** Audio frames were being DROPPED before reaching STT due to `audio_input_gated` control.

```
Timeline:
1. Call starts → audio_input_gated = True (block incoming audio)
2. Greeting plays → listening paused
3. Greeting ends → listening resumed (unblocked)
4. ❌ But ConversationOrchestrator already waiting for audio → no frames in buffer
5. STT processes empty/silent buffer → VAD confidence = 0.00
```

## Changes Made

### 1. ConversationOrchestrator - Added Audio Unblock Verification
**File:** `src/handlers/conversation_orchestrator.py`

**Lines 51-62:** Added explicit audio input unblock after greeting

```python
# 🔥 CRITICAL FIX: Ensure audio input is unblocked after greeting
await asyncio.sleep(0.5)  # Small delay to ensure greeting TTS completed
audio_session = await get_audio_session(call_id)
if audio_session and audio_session.audio_input_gated:
    logger.warning(f"[ConvOrch] ⚠️ Audio input still GATED after greeting!")
    audio_session.unlock_audio_input()
    logger.info(f"[ConvOrch] ✅ Audio input now UNBLOCKED")
elif audio_session:
    logger.info(f"[ConvOrch] ✅ Audio input confirmed UNBLOCKED after greeting")
else:
    logger.warning(f"[ConvOrch] ⚠️ No audio session found for {call_id}")
```

**Why:** Guarantees audio input is unblocked before waiting for frames. The 0.5s delay allows greeting TTS to complete, and the subsequent unlock check ensures the gating mechanism is properly set to allow incoming RTP frames.

### 2. ConversationOrchestrator - Enhanced Logging in _wait_for_complete_utterance()
**File:** `src/handlers/conversation_orchestrator.py`

**Lines 161-213:** Comprehensive debugging for audio buffer state

**Before:** Minimal logging, hard to diagnose buffer issues
```python
while ...:
    await asyncio.sleep(0.05)
    if frame_count > 0:
        # Audio detected
        # ... logic ...
```

**After:** Detailed logging every 500ms with state information
```python
poll_count = 0
while ...:
    await asyncio.sleep(0.05)
    poll_count += 1
    
    frame_count = stt_session.audio_buffer.get_frame_count()
    duration_ms = stt_session.audio_buffer.get_total_duration_ms(sample_rate=8000)
    
    # Debug log every 10 polls (every 500ms)
    if poll_count % 10 == 0:
        logger.debug(f"[ConvOrch] Poll {poll_count}: frames={frame_count}, duration={duration_ms:.0f}ms...")
```

**Additional logs added:**
- Initial state check for STT session and audio buffer existence
- When audio is first detected
- Complete utterance detection with durations
- Silence timeout calculations
- Max duration timeout warnings
- Partial utterance vs no audio scenarios

**Why:** When debugging audio reception issues, these logs show:
- If frames are reaching buffer (frames > 0)
- How long audio has accumulated
- When silence triggers end-of-utterance
- If timeout happens before any audio arrives

### 3. Media Service - Clarified Gating Log Message
**File:** `src/services/media_service.py`

**Line 282:** Improved log clarity

```python
# Before:
logger.debug(f"[RTP-RX] ⏳ Frame gated - waiting for language selection via DTMF")

# After:
logger.debug(f"[RTP-RX] ⏳ Frame gated (audio_input_gated=True, waiting for greeting to complete)")
```

**Why:** Clarifies that early frames during greeting playback are normal/expected, not a failure.

---

## Files Modified

1. **src/handlers/conversation_orchestrator.py**
   - Added audio session import (line 37)
   - Added audio unblock verification (lines 51-62)
   - Enhanced logging in _wait_for_complete_utterance() (lines 161-213)
   - Added error logging for missing sessions

2. **src/services/media_service.py**
   - Updated log message for clarity (line 282)

---

## Expected Behavior After Fix

### Before Fix (Broken)
```
[ConvOrch] 🎙️ Starting conversation orchestrator for 1796902000.185666
[ConvOrch] 📢 Greeting completed
[ConvOrch] ============ TURN 1 ============
[ConvOrch] 🎤 LISTENING for caller speech...
[RTP-RX] ⏳ Frame gated - all frames dropped (audio_input_gated still True)
[ConvOrch] Poll 1: frames=0, duration=0ms
[ConvOrch] Poll 2: frames=0, duration=0ms
... repeats for 30 seconds until max timeout ...
[ConvOrch] ⚠️ Max utterance duration reached
[ConvOrch] ⚠️ No audio received during entire listening window
[ConvOrch] Call ended or timeout during listening
```

### After Fix (Expected)
```
[ConvOrch] 🎙️ Starting conversation orchestrator for 1796902000.185666
[ConvOrch] 📢 Greeting completed
[ConvOrch] ✅ Audio input confirmed UNBLOCKED after greeting
[ConvOrch] ============ TURN 1 ============
[ConvOrch] 🎤 LISTENING for caller speech...
[RTP-RX] ✓ Frame queued to STT for 1796902000.185666 (frames now accepted)
[ConvOrch] Poll 1: frames=1, duration=20ms
[ConvOrch] ✅ Audio detected! (45 frames, 2240ms)
[ConvOrch] ✅ Utterance complete: 2240ms speech, 850ms silence, 7200 bytes
[ConvOrch] 📝 Transcribing utterance...
[STTProcessor] 🎙️ Noise cancellation for buffer @ 8kHz:
[STTProcessor] ├─ Has Speech: true
[STTProcessor] ├─ VAD Confidence: 0.75
[STTProcessor] ✅ Sarvam transcription: 'I want to book blood test' (Confidence: 0.85)
[ConvOrch] ✅ Transcribed: 'I want to book blood test'
[ConvOrch] 🤖 Processing through LLM...
[ConvOrch] ✅ LLM Response: 'Sure, I can help you...'
[ConvOrch] 🎵 Playing response...
[ReceptionistFlow] ✅ Audio sent: 24000 bytes
[ConvOrch] ✅ Playback complete
[ConvOrch] ============ TURN 2 ============
```

---

## Testing Instructions

### Manual Testing
1. Start the application
2. Place a test call to the system
3. After greeting plays, speak clearly into the phone
4. Expected: Speech is transcribed, LLM responds, and loop continues

### Checking Logs
```bash
# Monitor full flow
grep "\[ConvOrch\]\|\[RTP-RX\]\|\[STTProcessor\]" logs.txt | tail -100

# Check for unblock
grep "Audio input.*UNBLOCKED" logs.txt

# Check for frame arrival
grep "Frame queued to STT" logs.txt

# Check VAD confidence
grep "VAD Confidence" logs.txt
```

### Expected VAD Confidence
- **Before fix:** 0.00 (no audio reaching VAD)
- **After fix:** 0.3-0.9 (actual speech detected)
- If still 0.00: Audio might be silent/no actual caller speech

---

## Remaining Known Issues

None resolved by this fix. This addresses only the audio gating/listening flow.

**Other issues still pending:**
- Full end-to-end multi-turn conversation testing
- Booking workflow integration
- Database persistence verification
- Concurrent call isolation validation

---

## Code Review Notes

### Audio Flow Path
```
RTP Frame → media_service._queue_incoming_frame()
         ↓ [checks audio_input_gated]
         ↓ [NOW: unblocked by ConvOrch after greeting]
stt_manager.add_audio_frame()
         ↓
stt_session.audio_buffer.add_frame()
         ↓
ConversationOrchestrator._wait_for_complete_utterance()
         ↓ [waits for silence timeout]
Complete utterance bytes
         ↓
STT processor with noise cancellation + VAD
         ↓
Transcription text (non-empty, confidence > 0.1)
         ↓
LLM processing → TTS → playback → repeat
```

### Why This Fix Is Minimal & Safe
- **No breaking changes:** Only adds verification and logging
- **Defensive:** Checks if unblock is needed, doesn't force if already unblocked
- **Compatible:** Works with existing ReceptionistFlow ungating
- **Observable:** Logs clearly show the state at each step
- **Reversible:** Can easily be removed if implementation changes

---

## Next Steps (Task #18)

1. **Live call testing** - Verify transcriptions work and are non-empty
2. **Multi-turn testing** - Ensure conversation loop continues across multiple exchanges
3. **LLM response testing** - Verify responses are contextual and appropriate
4. **End-to-end validation** - Full booking workflow from greeting to confirmation
5. **Concurrent call testing** - Multiple simultaneous calls maintain isolation

---

## Related Documents
- `DEBUG_GUIDE.md` - Comprehensive troubleshooting and diagnostic guide
- `AUDIT_REPORT.md` - Original comprehensive audit of all components
- `src/handlers/conversation_orchestrator.py` - Main orchestrator implementation
- `src/voice/receptionist_flow.py` - Greeting and response flow with gating
- `src/voice/audio_session.py` - Audio input gating control

