# 🎙️ CONVERSATION FLOW & SESSION MANAGEMENT FIXES

## 📋 Issues Fixed

### **Issue 1: Silent Moments Not Triggering LLM Processing**
**Problem:** When the caller says "Tomorrow" and then goes silent (VAD confidence drops to 0.0), the system was detecting the silence but not properly transitioning to the LLM phase.

**Root Cause:** 
- The `goto_llm_phase` flag was set to `True` when silence timeout occurred
- BUT the code had `continue` statements that would skip phase 4 (LLM processing)
- Empty transcriptions would also cause `continue`, preventing accumulated text from being processed

**Fix Applied:**
```python
# Before: Silence timeout set flag but code continued to loop without processing
if time_since_audio >= silence_timeout_seconds and accumulated_text.strip():
    transcribed_text = accumulated_text.strip()
    goto_llm_phase = True  # Flag set but not properly used

# After: Now properly resets counters and proceeds to LLM phase
consecutive_empty_buffers = 0  # CRITICAL: Reset this to allow phase 4
accumulated_text = ""
goto_llm_phase = True  # Will now proceed to phase 4
```

---

### **Issue 2: Transcriptions Being Duplicated Across Frames**
**Problem:** The logs show "Tomorrow Tomorrow Tomorrow Tomorrow..." - same word repeated multiple times in accumulated text. This suggests:
- Audio buffer not being cleared after transcription
- Same audio frames being processed multiple times
- Transcription appending to itself continuously

**Root Cause:**
- After `stt_manager.process_audio()` completes, the audio buffer was NOT cleared
- Next iteration would see the same frames again and re-process them
- This caused the same transcription to accumulate multiple times

**Fix Applied:**
```python
# After processing audio, explicitly clear the buffer
transcription_result = await asyncio.wait_for(
    stt_manager.process_audio(call_id),
    timeout=10.0
)

# 🔥 CRITICAL: Clear the audio buffer after processing to prevent re-processing
if stt_session.audio_buffer:
    stt_session.audio_buffer.clear()  # NEW: This was missing!
    logger.debug(f"[ConvOrch] 🧹 Audio buffer cleared after transcription")
```

---

### **Issue 3: Improper Silence Timeout Logic**
**Problem:** When no audio is detected for 2.5 seconds with accumulated text, the code should immediately trigger LLM processing. Instead, it was hitting continue statements that prevented the LLM phase.

**Root Cause:**
- Empty frame checks with `continue` were preventing the code from reaching the LLM phase
- The `goto_llm_phase` check in phase 4 wasn't being reached due to continues

**Fix Applied:**
```python
# Phase 4 now explicitly checks if we should proceed to LLM
if not transcribed_text or not transcribed_text.strip():
    logger.warning(f"[ConvOrch] ⚠️  Skipping LLM - no valid transcribed text")
    accumulated_text = ""
    last_audio_time = None
    continue  # Only skip if truly no text

# Otherwise, proceed to LLM phase with gating and processing
logger.info(f"[ConvOrch] 🔇 GATING AUDIO INPUT (pausing listening)...")
# ... LLM processing begins here ...
```

---

### **Issue 4: Per-Call Session Not Being Maintained**
**Problem:** Each call needs its own separate session context (conversation history, customer info, turn count), but the system wasn't consistently tracking this.

**Root Cause:**
- ReceptionistFlow was created per call but logging wasn't showing session persistence
- Call ID wasn't being consistently logged at key decision points
- No clear indication that each turn was associated with the same call session

**Fix Applied:**
```python
# Enhanced logging in conversation_orchestrator.py
logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")
logger.info(f"[ConvOrch]    Session ID: {call_id} (persistent across all turns)")

# Enhanced logging in receptionist_flow.py
logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")
logger.info(f"[ReceptionistFlow] Session: {self.call_id} (persistent)")
logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")
logger.info(f"[ReceptionistFlow] 📋 Context state: {self.context.state}")
logger.info(f"[ReceptionistFlow] 👤 Customer: {self.context.customer_name}")
logger.info(f"[ReceptionistFlow] 📦 Package: {self.context.selected_package}")
```

---

## 🔄 Proper Call Flow (Turn-by-Turn)

### **Example: Caller says "I want tomorrow booking"**

#### **Turn 1:**
```
1. ✅ LISTEN: Collect audio frames (100 frames = ~32KB)
   └─ Frames accumulate in buffer

2. 📝 TRANSCRIBE: Process buffered audio @ 2.5 seconds silence
   ├─ STT converts audio → text: "I want"
   ├─ Confidence: 0.95
   └─ 🧹 Buffer CLEARED (new!)

3. 📦 ACCUMULATE: Store in accumulated_text
   └─ accumulated_text = "I want"

4. ⏳ WAIT: Continue listening (more audio coming)
   └─ More frames arrive, buffer starts growing again

5. 📝 TRANSCRIBE: 2.5 second silence not reached yet
   ├─ STT converts: "tomorrow"
   ├─ Confidence: 0.92
   └─ 🧹 Buffer CLEARED (new!)

6. 📦 ACCUMULATE: Append to accumulated_text
   └─ accumulated_text = "I want tomorrow"

7. ⏳ WAIT: Continue listening
   └─ More frames arrive

8. 📝 TRANSCRIBE: 2.5 second silence not reached yet
   ├─ STT converts: "booking"
   ├─ Confidence: 0.88
   └─ 🧹 Buffer CLEARED (new!)

9. 📦 ACCUMULATE: Append to accumulated_text
   └─ accumulated_text = "I want tomorrow booking"

10. ⏳ WAIT: Caller goes silent!
    └─ 2.5 seconds pass with no new audio frames

11. 🔇 SILENCE TIMEOUT: Process accumulated text!
    ├─ SET: transcribed_text = "I want tomorrow booking"
    ├─ SET: goto_llm_phase = True
    ├─ RESET: consecutive_empty_buffers = 0 (new!)
    ├─ CLEAR: accumulated_text = "" (new!)
    └─ FALL THROUGH to Phase 4

12. 🔇 GATE AUDIO: Pause listening for LLM
    └─ audio_session.gate_audio_input()

13. 🤖 LLM PROCESSING: Generate response
    ├─ Input: "I want tomorrow booking"
    ├─ Context: Turn 1, state=INQUIRY_TYPE
    ├─ LLM: Generate contextual response
    └─ Output: "Perfect! Would you like to book an appointment tomorrow? Let me check our availability for you."

14. 🎵 TTS SYNTHESIS: Convert response to speech
    ├─ Synthesize AI response
    ├─ Send audio to caller
    └─ 🔊 UNGATE AUDIO: Resume listening when done

15. 🎤 BACK TO LISTENING: Ready for Turn 2
    └─ Call_ID: persists, Turn count: now 2, Session context: maintained
```

---

## 📊 Key Changes Summary

| Component | Before | After |
|-----------|--------|-------|
| **Buffer Clearing** | ❌ Not cleared after transcription | ✅ Explicitly cleared after `process_audio()` |
| **Silence Timeout** | ❌ Flag set but continues skip phase 4 | ✅ Resets counters and proceeds to LLM |
| **Empty Buffer Counter** | ❌ Not reset when silence timeout occurs | ✅ Reset to 0 to prevent loop issues |
| **Accumulated Text** | ❌ Not cleared after going to LLM | ✅ Cleared before phase 4 starts |
| **Session Logging** | ❌ Minimal session ID tracking | ✅ Shows call_id and persistent context at each turn |
| **Turn Context** | ❌ Hidden in nested context | ✅ Logged at orchestrator and receptionist level |

---

## 🧪 Expected Behavior After Fixes

### ✅ Silent Moment Handling
- Caller speaks: "Tomorrow"
- System: Transcribes immediately
- Caller: Goes silent (2.5 seconds of VAD confidence 0.0)
- System: **Triggers LLM processing with accumulated text** ← This now works!
- System: Generates and plays response
- System: Listening resumes

### ✅ Per-Call Session Management
- Each call has unique `call_id`
- Conversation context persists across all turns
- Turn count increments: 1→2→3...
- Customer info accumulated: name, package, location, appointment
- Each call session is completely isolated from other concurrent calls

### ✅ No Duplicate Transcriptions
- One transcription = one `process_audio()` call
- Buffer cleared immediately after
- Next iteration starts fresh
- No "Tomorrow Tomorrow Tomorrow..." repetition

---

## 🔍 How to Verify in Logs

Look for these patterns:

**Good Session Flow:**
```
[ConvOrch] 🔇 Silence detected for 2.52s - responding to accumulated query
[ConvOrch]    Accumulated text: 'I want tomorrow booking'
[ConvOrch] 🧹 Audio buffer cleared after transcription
[ConvOrch] 🔇 GATING AUDIO INPUT (pausing listening)...
[ConvOrch] 🤖 Sending to LLM for response generation...
[ConvOrch]    Turn: 2
[ConvOrch]    Customer input: 'I want tomorrow booking'
[ReceptionistFlow] ============ TURN 2 ============
[ReceptionistFlow] Session: 1796897425.171128 (persistent)
[ReceptionistFlow] 👤 Customer input: I want tomorrow booking
```

**Bad Pattern (Before Fix):**
```
[ConvOrch]    Accumulated so far: 'Hi I want to Tomorrow Tomorrow Tomorrow Tomorrow Tomorrow'
[ConvOrch] ⚠️  Transcription failed or empty
[ConvOrch] ⏳ Waiting for caller audio (5.2s)
```
← Duplicates! Buffer not cleared.

---

## 📝 Files Modified

1. **`src/handlers/conversation_orchestrator.py`**
   - Added buffer clearing after transcription
   - Fixed silence timeout logic
   - Enhanced session logging
   - Added counter resets

2. **`src/voice/receptionist_flow.py`**
   - Enhanced turn logging
   - Added session persistence indication
   - Better context state visibility

---

## ✨ Next Steps (Optional Enhancements)

1. **Add TTL-based buffer cleanup** in case frames arrive out of order
2. **Implement turn-based context storage** in Redis for multi-instance deployments
3. **Add metrics tracking** for silence timeout frequency vs natural speech end
4. **Implement acoustic endpoint detection** as alternative to VAD + silence timeout
5. **Add conversation history export** per call_id for QA/debugging

