# Quick Troubleshooting Guide

## Issue: LLM Response Not Playing to Caller

### Check in Order:

1. **Verify TTS Task Created**
   ```
   Look for: [ReceptionistFlow] 📢 Scheduling TTS task...
   ```
   If missing → TTS task not being scheduled

2. **Check TTS Conversion Success**
   ```
   Look for: [ReceptionistFlow] ✅ Audio created: X bytes
   ```
   If error → Look for: `[ReceptionistFlow] ❌ TTS failed: {error}`
   - Timeout after 15s? → Sarvam API slow/offline
   - "No audio data"? → TTS conversion failed

3. **Verify Media Service Available**
   ```
   Look for: [ReceptionistFlow] ✅ Media service obtained
   ```
   If error → Media service not initialized in app

4. **Check Media Session Exists**
   ```
   Look for: [ReceptionistFlow] 📡 Media session found
   ```
   If error → Call not properly initialized in media layer
   - Verify call_id is correct
   - Check media session was created during call init

5. **Verify RTP Transmission**
   ```
   Look for: [ReceptionistFlow] ✅ Audio successfully transmitted
   Also check: [RTP-TX] ✅ Successfully sent X frames
   ```
   If error → UDP transmission failed
   - Check Asterisk endpoint is ready
   - Verify firewall not blocking RTP port

---

## Issue: STT Confidence Warning 0.00

### Expected Behavior (FIXED):
```
[STTProcessor] ✅ Sarvam transcription: 'I want to learn'
[STTProcessor] 📊 Normalized confidence from percentage: 0% → 0.80
[STTProcessor] ✅ STT result: 'I want to learn' (conf: 0.80)
```

### Old Behavior (BEFORE FIX):
```
[STTProcessor] ✅ Sarvam transcription: 'I want to learn'
[ConvOrch] ⚠️ Low confidence: 'I want to learn' (conf: 0.00)
```

If still seeing `conf: 0.00`:
1. Clear Python cache: `rm -r src/__pycache__ src/*/__pycache__`
2. Restart application
3. Check src/stt/stt_processor.py line 282 has: `if confidence == 0 and text:`

---

## Issue: Conversation Not Context-Aware

### Check Multi-Turn Context:

**Turn 1 (First message):**
```
[ReceptionistFlow] 📋 Retrieved conversation history: 0 previous messages
[ReceptionistFlow] This is the first message (no previous history)
```

**Turn 2 (Should have context):**
```
[ReceptionistFlow] 📋 Retrieved conversation history: 2 previous messages
[ReceptionistFlow] Conversation context (last 4 messages):
[ReceptionistFlow]    [0] user: I want blood test
[ReceptionistFlow]    [1] assistant: I can help you...
```

**If not seeing context:**
1. Check Redis connection: `redis-cli ping` → should return `PONG`
2. Verify Redis host/port in config: `REDIS_HOST=localhost, REDIS_PORT=6379`
3. Check conversation saved: `redis-cli HGET call:{call_id} conversation_history`
4. If empty → Check logs for `❌ Could not save conversation history to Redis`

---

## Issue: Vector DB Empty on Startup

### Expected Behavior:
```
[ChromaDB] ✅ All collections initialized
[ChromaDB] ✅ Services populated: 18 documents
[ChromaDB] ✅ Tests populated: 21 documents
...
[ChromaDB] ✅ All collections populated with data
```

### Duration:
- First run: 20-30 seconds (embedding generation)
- Subsequent app restarts: Regenerated (in-memory, not persisted)

### If collections empty after startup:
1. Check for `[ChromaDB] ❌ Error initializing collections: {error}`
2. Verify healthcare data defined in src/vector_db.py (HEALTHCARE_SERVICES, BLOOD_TESTS, etc.)
3. Test manually: `python test_vector_db.py`

---

## Log Search Tips

### Find Complete Response Flow:
```bash
grep -E "\[ReceptionistFlow\].*📢|🎤|✅ Audio created|📡|✅ transmitted" logs.txt
```

### Find LLM Context:
```bash
grep -E "\[ConversationManager\].*Processing|context|history" logs.txt
```

### Find STT Issues:
```bash
grep -E "\[STTProcessor\].*confidence|Raw confidence" logs.txt
```

### Find Media/RTP Issues:
```bash
grep -E "\[MediaService\]|RTP-TX" logs.txt
```

---

## Common Issues & Solutions

| Issue | Log Search | Solution |
|-------|-----------|----------|
| Audio not playing | `❌ TTS failed` | Check TTS service initialization |
| Confidence warning | `conf: 0.00` | Update src/stt/stt_processor.py line 282 |
| No conversation context | `Retrieved conversation history: 0` | Check Redis connection |
| Empty vector DB | `0 documents` | Wait 30s on startup for embedding generation |
| Media session not found | `❌ No media session found` | Check call_id matches in media_service |
| RTP transmission failed | `❌ Failed to transmit` | Verify Asterisk endpoint ready |

---

## Debug Mode Logging

To enable debug logs (shows raw confidence, detailed context):
1. Set logging level to DEBUG in config
2. Search for `logger.debug` output
3. Check raw Sarvam confidence values: `[STTProcessor] 📊 Raw confidence from Sarvam: X`

---

## Redis Commands for Debugging

```bash
# Check if Redis running
redis-cli ping

# View conversation history
redis-cli HGET call:{call_id} conversation_history

# Check all call data
redis-cli HGETALL call:{call_id}

# Clear a call's history
redis-cli HDEL call:{call_id} conversation_history

# View all call keys
redis-cli KEYS "call:*"
```

---

## Files for Each Issue

| Issue | File | Lines |
|-------|------|-------|
| STT Confidence | `src/stt/stt_processor.py` | 265-285 |
| Response Transmission | `src/voice/receptionist_flow.py` | 212, 384-434 |
| Conversation Context | `src/voice/receptionist_flow.py` | 272-310 |
| LLM Processing | `src/llm/orchestrator.py` | 644-710 |
| Vector DB Init | `src/app.py` | 36 |

---

## Contact & Escalation

If issue persists after checking above:

1. **For TTS/Audio Issues:**
   - Check TTS service provider (Groq/Sarvam)
   - Verify API credentials and quotas
   - Review TTS logs in full detail

2. **For STT Issues:**
   - Check Sarvam API status
   - Verify audio input stream quality
   - Review noise cancellation settings

3. **For RTP/Media Issues:**
   - Verify Asterisk ExternalMedia bridge active
   - Check UDP firewall rules
   - Review media session initialization

4. **For LLM Issues:**
   - Check Groq API availability
   - Verify tenant configuration
   - Review LLM tool definitions

---

**Last Updated:** 2026-12-11
**Status:** All Issues Fixed ✅
