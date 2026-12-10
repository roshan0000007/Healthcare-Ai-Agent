# ⚡ Quick Start: Testing the Fixes

## 🎯 5-Minute Test

### Step 1: Start Your Service (30 seconds)
```bash
# Terminal 1: Start the main service
python main.py
# Wait for: "[STTManager] Initialized" and "[ReceptionistFlow] Initialized"
```

### Step 2: Make a Test Call (60 seconds)
```bash
# In your phone or test client:
1. Dial the number
2. Wait for greeting
3. Say: "I want" (don't pause)
4. Say: "tomorrow" (don't pause)
5. Say: "booking" (don't pause)
6. WAIT 3-4 seconds (go silent - this is critical!)
7. Listen for response
```

### Step 3: Check the Logs (120 seconds)

**Look for these patterns in order:**

```
✅ PATTERN 1: Audio buffer cleared (should see 3 times)
   [ConvOrch] 🧹 Audio buffer cleared after transcription

✅ PATTERN 2: Silence timeout triggered
   [ConvOrch] 🔇 Silence detected for 2.XXs - responding to accumulated query

✅ PATTERN 3: LLM processing starts
   [ConvOrch] 🔇 GATING AUDIO INPUT
   [ConvOrch] 🤖 Sending to LLM for response generation...
   [ReceptionistFlow] ============ TURN 1 ============
   [ReceptionistFlow] Session: XXXXX (persistent)

✅ PATTERN 4: Response generated
   [ConvOrch] ✅ LLM Response: 'Perfect! Would you like...'

✅ PATTERN 5: Back to listening
   [ConvOrch] 🎤 Ready for next caller response
   [ConvOrch]    Turn count: 2
   [ConvOrch]    Session ID: XXXXX (persistent across all turns)
```

**If you see ALL of these → ✅ FIXES ARE WORKING!**

---

## 🚨 Quick Diagnostic

| Issue | What You'd See | Fix Status |
|-------|---|---|
| **Buffer not cleared** | "Tomorrow Tomorrow Tomorrow..." in accumulated text | ❌ Broken |
| **Silence not triggering LLM** | "⏳ Waiting for caller audio (5.0s)" then timeout | ❌ Broken |
| **Turn count stuck at 1** | "Turn count: 1" on second turn too | ❌ Broken |
| **Mixed calls** | Multiple call_ids showing in same turn | ❌ Broken |
| **All working** | All patterns above present in correct order | ✅ Working |

---

## 📊 Key Metrics to Verify

### Metric 1: Duplicates in Transcription
```
BEFORE: Accumulated so far: 'Tomorrow Tomorrow Tomorrow Tomorrow'
AFTER:  Accumulated so far: 'I want tomorrow booking'
        (each word transcribed once only)
✅ PASS if: No duplicate words in accumulated text
```

### Metric 2: LLM Called After Silence
```
BEFORE: ⏳ Waiting for caller audio (5.2s) ... timeout
AFTER:  🔇 Silence detected for 2.52s
        🤖 Sending to LLM for response generation...
✅ PASS if: LLM called within 100ms of silence timeout
```

### Metric 3: Turn Count Increments
```
BEFORE: Turn: 1
        Turn: 1  (stuck)
AFTER:  Turn: 1
        Turn: 2  (incremented!)
        Turn: 3  (incremented again!)
✅ PASS if: Turn count is +1 each time
```

### Metric 4: Session Persistence
```
BEFORE: (no session indication)
AFTER:  Session ID: 1796897425.171128 (persistent across all turns)
        Session ID: 1796897425.171128 (same call_id)
✅ PASS if: Same Session ID throughout entire call
```

---

## 🔧 If Tests Fail

### Scenario A: See "Tomorrow Tomorrow Tomorrow"
**Problem:** Buffer not cleared
**Solution:**
1. Check line 160 in `conversation_orchestrator.py`
2. Must have: `stt_session.audio_buffer.clear()`
3. Must have: `logger.debug(f"[ConvOrch] 🧹 Audio buffer cleared...")`

### Scenario B: See "⏳ Waiting for caller audio (5+s)"
**Problem:** Silence timeout not working
**Solution:**
1. Check line 115-120 in `conversation_orchestrator.py`
2. Must have: `consecutive_empty_buffers = 0` after timeout
3. Must have: `goto_llm_phase = True`
4. Verify: `silence_timeout_seconds = 2.5` on line 77

### Scenario C: Turn count stuck at 1
**Problem:** Turn not incrementing
**Solution:**
1. Check line 164 in `receptionist_flow.py`
2. Must have: `self.context.turn_count += 1`
3. Must have: `logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")`

### Scenario D: Mixed logs from different calls
**Problem:** Call isolation broken
**Solution:**
1. Each call must have unique `call_id`
2. Check that `get_receptionist_flow(call_id)` creates separate instances
3. Verify logs show different `Session ID:` for different calls

---

## 🎓 Understanding the Expected Flow

### Call Timeline (What Happens)
```
Time   Event                          What You Hear
─────  ──────────────────────────────  ─────────────────────
0s     Greeting plays                 "Welcome to..."
1s     Opening prompt plays           "How can I help?"
2s     Caller says "I want"           (listening)
3s     Caller says "tomorrow"         (listening)
4s     Caller says "booking"          (listening)
5s     Caller silent (1s)             (listening)
6s     Caller silent (2s)             (listening - last moment)
6.5s   SILENCE TIMEOUT TRIGGERS!      (listening stops)
       LLM processes: "I want..."
7s     AI response generated          
8s     Response plays                 "Perfect! When would..."
9s     Response complete              (listening resumes)
9.1s   Ready for next turn            (Turn 2 begins)
```

### Log Timeline (What You See)
```
✅ Transcription: 'I want'
✅ Transcription: 'tomorrow'
✅ Transcription: 'booking'
🔇 Silence detected for 2.52s
🔇 GATING AUDIO INPUT
🤖 Sending to LLM for response generation...
  ============ TURN 1 ============
  Customer input: I want tomorrow booking
✅ LLM Response: 'Perfect! When would...'
🎵 TTS synthesis and playback completed
🎤 Ready for next caller response
   Turn count: 2
   Session ID: XXXXX (persistent across all turns)
```

---

## 📋 Test Checklist

Before declaring success, verify:

- [ ] See 3x "🧹 Audio buffer cleared"
- [ ] See 1x "🔇 Silence detected"
- [ ] See 1x "🔇 GATING AUDIO INPUT"
- [ ] See 1x "🤖 Sending to LLM"
- [ ] See 1x "============ TURN 1 ============"
- [ ] See 1x "Session: XXXXX (persistent)"
- [ ] See 1x "✅ LLM Response:"
- [ ] See 1x "🎵 TTS synthesis"
- [ ] See 1x "🎤 Ready for next caller response"
- [ ] See "Turn count: 2" (or higher for multi-turn tests)
- [ ] See "Session ID: XXXXX (persistent across all turns)"
- [ ] NO "Tomorrow Tomorrow Tomorrow" duplicates
- [ ] NO infinite "⏳ Waiting for caller audio" loop

**All checked?** ✅ Fixes are working!

---

## 🎬 Multi-Turn Test (Optional)

If first test passes, try a 2-turn conversation:

### Turn 1
Caller: "I want to book" → Response: "What service?" → Turn 2

### Turn 2
Caller: "Doctor appointment" → Response: "What date?" → Turn 3

### Expected Logs
```
Turn count: 1
Turn count: 2
Turn count: 3
(all with same Session ID)
```

---

## 📞 Support

If tests still fail after checking above:

1. **Check file modifications:**
   ```bash
   git diff src/handlers/conversation_orchestrator.py
   git diff src/voice/receptionist_flow.py
   ```
   Should show the new buffer.clear() and logging lines

2. **Check imports:**
   Both files should have all necessary imports at top

3. **Review DEBUG_SESSION_FLOW.md:**
   Has detailed troubleshooting guide

4. **Run with verbose logging:**
   Add `logging.basicConfig(level=logging.DEBUG)` to see all messages

---

## ✨ Success Criteria

You'll know the fixes work when:

✅ One call → LLM called → Response given  
✅ No duplicate transcriptions  
✅ Turn count increments  
✅ Session ID persists  
✅ Multi-call isolation  
✅ All in proper sequence with expected logs  

**Once verified, you're good to deploy!**

