# Deployment Checklist - Real-Time Transcription Fix

## ✅ Code Changes Completed

- [x] **receptionist_flow.py** - Streaming TTS + immediate listening resumption
- [x] **conversation_orchestrator.py** - Caller interruption detection
- [x] **config.py** - Redis password already configured
- [x] **Added imports** - `os`, `REDIS_HOST`, `REDIS_PORT`

---

## 🔧 Configuration Steps

### Step 1: Check .env File
```bash
# File: .env or .env.example
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=your_password  # ← Add if Redis requires auth
```

If Redis doesn't require authentication, leave `REDIS_PASSWORD` empty or comment it out.

### Step 2: Verify .env Values
```bash
# Common setups:

# Option A: Redis with no password
REDIS_HOST=localhost
REDIS_PORT=6379
# (no REDIS_PASSWORD line)

# Option B: Redis with password
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=myredispassword

# Option C: Remote Redis
REDIS_HOST=192.168.1.100
REDIS_PORT=6379
REDIS_PASSWORD=myredispassword
```

### Step 3: Restart Application
```bash
# Stop current process (Ctrl+C or kill)
# Then start again:
python main.py
# or
python -m src.app
```

---

## ✅ Verification Tests

### Test 1: Check Logs at Startup
**Expected:**
```
[ChromaDB] ✅ All collections initialized
[ChromaDB] ✅ All collections populated with data
[MediaService] Initialized
[TTSService] Initialized
```

**If missing:** Services not loading - check for errors above these lines

---

### Test 2: Make Test Call
**Dial in and speak:**
```
Caller: "Hello"
System: Transcribe → LLM → TTS → Play response
Expected: Bot responds within 6-8 seconds
```

**Check logs for:**
```
✅ [ConvOrch] ✅ Transcribed: 'Hello'
✅ [ConversationManager] ✅ Generated response: 'नमस्ते!...'
✅ [ReceptionistFlow] 📡 Sending X bytes via RTP (non-blocking)
✅ [ReceptionistFlow] 🔊 Listening RESUMED IMMEDIATELY
```

---

### Test 3: Interrupt Bot
**While bot is speaking:**
```
System: Playing 20-second response
Caller: (speaks after 2 seconds)
Expected: System detects interruption and processes caller speech
```

**Check logs for:**
```
✅ [ConvOrch] 🛑 Caller INTERRUPTING bot response!
✅ [ConvOrch] ✅ Processing caller interruption
✅ [STTProcessor] ✅ Sarvam transcription: 'Your interruption'
```

---

### Test 4: Check Redis Connection
**After first call:**
```bash
# If using redis-cli
redis-cli ping
# Should return: PONG

# Check conversation history stored
redis-cli HGET call:{call_id} conversation_history
# Should return JSON with messages
```

**Check logs for:**
```
✅ [ReceptionistFlow] 📋 Retrieved conversation history: X messages
✅ [ReceptionistFlow] ✅ Saved updated conversation history to Redis
```

---

### Test 5: Multiple Turns
**Make 3-turn conversation:**
1. Caller: "I want blood test"
2. Bot: responds with options
3. Caller: "Tell me about fasting"
4. Bot: should remember previous context

**Check logs show:**
```
Turn 1:
✅ Conversation history: 0 messages

Turn 2:
✅ Conversation history: 2 messages (Turn 1 Q&A)

Turn 3:
✅ Conversation history: 4 messages (Turn 1-2 Q&A)
```

---

## ⚠️ Common Issues & Fixes

### Issue: "Authentication required" error from Redis
**Logs:**
```
❌ Could not retrieve conversation history from Redis: Authentication required.
```

**Fix:**
1. Check if Redis needs password
2. Add to .env: `REDIS_PASSWORD=your_password`
3. Restart app

---

### Issue: Logs still show 20+ second wait
**Logs:**
```
❌ ⏳ Waiting 18.95s for TTS to complete...
```

**Fix:**
1. Changes not loaded - restart app
2. Clear Python cache: `rm -rf src/__pycache__ **/__pycache__`
3. Restart

---

### Issue: Caller interruption not detected
**Logs:**
```
❌ No "INTERRUPTING" logs when speaking over bot
```

**Possible causes:**
- Audio not being captured during bot response
- Frame count threshold too high
- Silence detection too aggressive

**Check:**
```
1. Look for: [ConvOrch] ✅ Audio detected! (X frames, Yms)
   - If Y < 500ms during bot response, audio is being captured
   
2. Check if frames > 100: [ConvOrch] 📈 Frame update: X → Y frames
   - If frame jumps > 100, interruption detection should trigger
```

---

### Issue: "Still waiting 6+ seconds"
This is **normal and expected** because:
1. Transcription: <1s ✅
2. LLM API call: ~500-600ms ✅
3. TTS synthesis: 4-5s (Sarvam API) ⚠️ **Cannot optimize**
4. Transmission: <100ms ✅

**Total: 5-6 seconds is correct**

If > 10 seconds:
- Check TTS API response time
- Verify Sarvam API connectivity
- Monitor network latency

---

## 📊 Performance Baselines

### Expected Numbers:
```
Transcription time:         < 100ms ✅
LLM processing:             500-700ms ✅
TTS synthesis:              4-5 seconds ✅ (API latency)
Audio transmission:         < 100ms ✅
Listening resumption delay: < 1 second ✅

Total bot response time:    5-6 seconds ✅ (Acceptable)
Caller interruption delay:  < 1 second ✅ (New feature)
```

---

## 🚀 Final Verification

Before considering deployment complete:

- [ ] App starts without errors
- [ ] No "Authentication required" logs (if Redis auth enabled)
- [ ] Test call completes with logs showing "RESUMED IMMEDIATELY"
- [ ] Caller can interrupt bot response
- [ ] Multi-turn conversation works with context
- [ ] Response time is 5-8 seconds (not 24+ seconds)
- [ ] No TTS, STT, or LLM errors in logs

---

## Rollback Plan (if needed)

If something breaks, revert changes:

```bash
# Option 1: Restore from git
git checkout src/voice/receptionist_flow.py
git checkout src/handlers/conversation_orchestrator.py

# Option 2: Manual revert
# Change receptionist_flow.py line 456 back to:
# await asyncio.sleep(tts_wait_time)  # Instead of 0.5

# Then restart
```

---

## Support Contacts

If still seeing issues after deployment:

1. **24+ second delay:**
   - Issue: Likely code not loaded
   - Solution: Restart, clear cache, check logs

2. **Redis authentication error:**
   - Issue: Password not set
   - Solution: Check .env file, add REDIS_PASSWORD

3. **No caller interruption:**
   - Issue: Audio buffer or frame detection issue
   - Solution: Check conversation_orchestrator logs for frame counts

---

**Last Updated:** 2026-12-11  
**Status:** ✅ Ready for Deployment
