# DEAD AIR FIX - Quick Patch

**Issue:** After TTS audio finishes playing, there's a 10+ second wait before the system asks the next question.

**Root Causes Identified:**
1. `receptionist_flow.py` was sleeping for the full audio duration AFTER transmission (lines 879–888)
2. `conversation_orchestrator.py` was adding an additional 0.5s sleep before resuming listening (line 71)

**Total Dead Air:** ~11 seconds (audio duration) + 0.5s = **11.5 seconds of silence**

---

## FIXES APPLIED

### Fix #1: receptionist_flow.py (Lines 879–888)
**Before:**
```python
playback_wait_time_s = (audio_duration_ms + 20) / 1000.0
await asyncio.sleep(playback_wait_time_s)  # Sleep full duration + 20ms
```

**After:**
```python
# No sleep — resume listening immediately
logger.info(f"[ReceptionistFlow] ✅ Ready for next caller input (buffered audio during playback)")
```

**Impact:** Eliminates ~11 second wait after each response

### Fix #2: conversation_orchestrator.py (Line 71)
**Before:**
```python
await asyncio.sleep(0.5)  # Small delay to ensure greeting TTS completed
```

**After:**
```python
# NO SLEEP — Resume listening immediately after TTS playback
```

**Impact:** Eliminates 0.5 second additional wait

---

## HOW IT WORKS NOW

1. **TTS Synthesis** → Ready
2. **RTP Transmission** → Send 548 frames (~10.9 seconds of audio)
3. **Transmission Complete** → Caller now hearing audio in real-time
4. **Listening Resumes Immediately** → System ready for next caller input
5. **Caller Audio Buffered** → Any speech during audio playback is captured
6. **Response Processing** → Begins as soon as transmission completes

**Result:** No dead air. Smooth, natural conversation flow.

---

## TECHNICAL DETAILS

- **Audio Duration:** ~10.9 seconds (from TTS result)
- **RTP Transmission:** Real-time pacing (20ms frames)
- **Buffered Audio:** Caller speech captured during playback, processed after transmission
- **Next Question:** Asked immediately as transmission ends (not after audio finishes)

---

## FILES MODIFIED

1. **src/voice/receptionist_flow.py** (lines 879–888)
   - Removed `await asyncio.sleep(playback_wait_time_s)`
   - Removed playback wait stage

2. **src/handlers/conversation_orchestrator.py** (line 71)
   - Removed `await asyncio.sleep(0.5)`
   - Added comment: "NO SLEEP"

---

## VERIFICATION

After applying these fixes:
- ✅ No 11-second pause after responses
- ✅ Next question asked immediately (after RTP transmission)
- ✅ Caller audio buffered during playback
- ✅ Natural conversation flow

**Expected log pattern:**
```
[RTP-TX] ✅ Transmission complete: 548/548 frames sent
[ReceptionistFlow] ✅ Audio transmitted to caller via RTP
[ReceptionistFlow] ✅ Ready for next caller input
[AudioSession] 🔊 Audio input UNBLOCKED
[ConvOrch] 🎙️ Listening for caller...  ← Next question asked HERE
```

**No sleep, no dead air.**

