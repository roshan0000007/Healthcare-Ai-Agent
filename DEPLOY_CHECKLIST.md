# ✅ DEPLOYMENT CHECKLIST - Healthcare Voice Agent

**Status:** Ready for Deployment  
**Date:** 2026-12-10  
**Risk Level:** Low (bug fixes + tuning only)

---

## 📋 Pre-Deployment

- [ ] **Backup current code** (just in case)
  ```bash
  cp -r src/ src.backup/
  ```

- [ ] **Review all fixes applied**
  - [x] Duplicate greeting removed
  - [x] AudioBuffer constructor fixed
  - [x] Attribute error fixed (_processor → processor)
  - [x] Response time optimized (500ms timeout)
  - [x] Frame logging enhanced

- [ ] **Verify syntax** (Already done ✅)
  ```bash
  python -m py_compile src/handlers/conversation_orchestrator.py
  # ✅ Output: "✅ Syntax valid"
  ```

---

## 🚀 Deployment Steps

### Step 1: Deploy Modified Files
```bash
# Navigate to your deployment directory
cd /path/to/deployment

# Copy modified files
cp d:\Apollo Healthcare\src\handlers\conversation_orchestrator.py ./src/handlers/
cp d:\Apollo Healthcare\src\services\media_service.py ./src/services/

# Verify files copied
ls -la src/handlers/conversation_orchestrator.py
ls -la src/services/media_service.py
```

### Step 2: Verify Deployment
```bash
# Check syntax on deployed files
python -m py_compile src/handlers/conversation_orchestrator.py
python -m py_compile src/services/media_service.py

# Should see no errors
# ✅ Ready to restart
```

### Step 3: Restart Application
```bash
# Stop the running application
systemctl stop healthcare-voice-agent
# OR
docker restart healthcare-voice-agent
# OR
kill $(lsof -t -i :5000)  # For Flask on port 5000

# Start the application
systemctl start healthcare-voice-agent
# OR
docker start healthcare-voice-agent
# OR
python main.py

# Verify it started
sleep 5
grep "Starting" logs.txt | tail -5
```

### Step 4: Monitor Startup Logs
```bash
# Watch logs as app starts
tail -f logs.txt | head -50

# Look for:
# - No errors during import
# - ConversationOrchestrator available
# - Database connected
# - All services ready
```

---

## 🧪 Testing After Deployment

### Test 1: Place a Live Call
```bash
# Place test call to your phone number
# Use actual phone, not test framework

Expected:
  t=0:   Greeting plays ("Welcome to Healthcare Assistant...")
  t=5:   Caller presses 1 for English
  t=5:   System ready for input
  t=5+:  Caller speaks
```

### Test 2: Monitor Logs During Call
```bash
# In another terminal, watch logs
tail -f logs.txt | grep -E "\[ConvOrch\]|\[STTProcessor\]|\[RTP"

# Looking for successful flow:
✅ [ConvOrch] ✅ Audio input confirmed UNBLOCKED
✅ [ConvOrch] ✅ Audio detected! (45+ frames...
✅ [ConvOrch] ✅ Utterance complete: XX0ms speech, 500ms silence
✅ [STTProcessor] ✅ Sarvam transcription: '...'
✅ [ReceptionistFlow] 🤖 LLM Response Generated
✅ [ReceptionistFlow] ✅ Audio sent: XXXXX bytes
✅ [ConvOrch] ✅ Playback complete
```

### Test 3: Verify Response Time
```bash
# From logs, calculate response time:
# Find: "Utterance complete" timestamp
# Find: "Audio sent" timestamp
# Subtract: Audio sent time - Utterance complete time

Expected: 1-3 seconds (transcription + LLM + TTS)
Good: 3-5 seconds
Acceptable: <8 seconds
Slow: >10 seconds
```

### Test 4: Test Multi-Turn Conversation
```bash
# After first response plays, speak again
# Watch logs for:
✅ [ConvOrch] ============ TURN 2 ============
✅ [ConvOrch] ✅ Audio detected! (new utterance)
✅ [ConvOrch] ✅ Utterance complete
✅ [STTProcessor] ✅ Sarvam transcription: '...'

# Repeat for TURN 3, TURN 4, etc.
# Should work for unlimited turns without degradation
```

### Test 5: Verify LLM Response Quality
```bash
# Check if LLM responses are contextual
Caller: "I need a blood test"
LLM Response: "Sure! I can help you book a blood test..."
✅ Related to caller query

Caller: "What tests do you offer?"
LLM Response: "We offer standard health panels, specific tests..."
✅ Answers the question

Caller: "Can I cancel?"
LLM Response: "Yes, I can help you cancel your appointment..."
✅ Context-aware response
```

---

## ✅ Success Criteria

After deployment, verify ALL of these:

```
[ ] 1. App starts without errors
[ ] 2. Greeting plays to caller
[ ] 3. Audio input unblocked (logs show "Audio input confirmed UNBLOCKED")
[ ] 4. Caller speaks and is heard (logs show "Audio detected")
[ ] 5. Silence detected within 1 second (500ms timeout)
[ ] 6. Transcription works (logs show "Sarvam transcription: '...'")
[ ] 7. No AttributeError (was: _processor issue)
[ ] 8. LLM response generated (logs show "LLM Response Generated")
[ ] 9. Response plays within 3-5 seconds
[ ] 10. Response is contextually related to caller query
[ ] 11. Multi-turn works (at least 3 turns)
[ ] 12. Each turn gets faster response than previous
[ ] 13. No crashes or hangs
[ ] 14. Call can end gracefully
```

**If ALL 14 ✅, deployment is successful!**

---

## 🚨 If Issues Occur

### Issue: "Still seeing AttributeError"
```bash
# Error message: 'STTManager' object has no attribute '_processor'

Action:
1. Verify file copied correctly:
   grep "_processor" src/handlers/conversation_orchestrator.py
   # Should NOT find anything, only "processor"

2. Restart app:
   systemctl restart healthcare-voice-agent

3. Clear Python cache:
   find . -type d -name __pycache__ -exec rm -r {} + 2>/dev/null
   rm -rf .pyc files if any

4. If still failing: Rollback and investigate
```

### Issue: "Response time still slow (>10 seconds)"
```bash
# Not seeing <5 second response

Action:
1. Check timeout parameters:
   grep "TIMEOUT_MS\|MAX_UTTERANCE" src/handlers/conversation_orchestrator.py
   
   Should see:
   MIN_SPEECH_MS = 200
   SILENCE_TIMEOUT_MS = 500
   MAX_UTTERANCE_MS = 15000

2. If values are old, re-deploy file

3. If values are correct but still slow:
   - Check LLM response time (Groq API latency)
   - Check TTS response time (Sarvam API latency)
   - Check database queries (slow tenant lookup)
   - Check network bandwidth (audio streaming)
```

### Issue: "No audio detected (timeout at 15s)"
```bash
# Error: "No audio received during entire listening window"

Action:
1. Verify RTP is configured:
   - Check Asterisk ExternalMedia setup
   - Verify UDP port for RTP is open
   - Check firewall rules

2. Verify audio_input_gated is unblocked:
   grep "Audio input confirmed UNBLOCKED" logs.txt
   # Should see this

3. If not seen, audio_session might not exist
   - Check audio session creation in call_handler

4. This is likely not from these fixes (RTP issue)
```

### Issue: "Call hangs after first response"
```bash
# First turn works, but Turn 2 doesn't start

Action:
1. Check if loop continues:
   grep "TURN 2" logs.txt
   # Should exist if Turn 2 tried to start

2. Check for crashes:
   tail -100 logs.txt | grep ERROR
   # Look for unhandled exceptions

3. Check cleanup:
   grep "cleanup\|CLEANUP" logs.txt
   # Shouldn't see cleanup between turns

4. If issue persists, enable debug logging
```

---

## 🔄 Rollback Plan

If critical issue found:

```bash
# Stop application
systemctl stop healthcare-voice-agent

# Restore backup
rm -rf src/handlers/conversation_orchestrator.py
rm -rf src/services/media_service.py
cp src.backup/handlers/conversation_orchestrator.py src/handlers/
cp src.backup/services/media_service.py src/services/

# Restart
systemctl start healthcare-voice-agent

# Verify rollback
grep "ERROR" logs.txt | wc -l
# Count of errors should return to baseline
```

**However:** These are bug fixes, not features. Rollback should rarely be needed.

---

## 📊 Monitoring Metrics

After deployment, monitor these:

| Metric | Target | Warning | Critical |
|--------|--------|---------|----------|
| Response Time | <5s | 5-10s | >10s |
| Transcription Success | 100% | 95%+ | <95% |
| Call Completion | 100% | 95%+ | <95% |
| Errors/Hour | 0 | <5 | >10 |
| CPU Usage | <30% | 30-60% | >60% |
| Memory Usage | <500MB | 500-800MB | >800MB |

---

## 📞 Support Contacts

If issues occur during deployment:

1. **Check documentation**
   - QUICK_FIX_SUMMARY.md
   - DEBUG_GUIDE.md
   - RESPONSE_TIME_OPTIMIZATION.md

2. **Review logs**
   ```bash
   tail -100 logs.txt | grep -E "ERROR\|CRITICAL"
   ```

3. **Verify parameters**
   - Min speech: 200ms (not 300ms)
   - Silence timeout: 500ms (not 800ms)
   - Processor: processor (not _processor)

---

## 🎉 After Successful Deployment

Once all tests pass:

1. **Document deployment** - Note the date and time
2. **Baseline performance** - Record response times as baseline
3. **Set up monitoring** - Alert on slow responses (>10s)
4. **Archive logs** - Save pre-deployment logs for comparison
5. **Train support team** - Share this documentation
6. **Monitor for 24 hours** - Catch any late-appearing issues

---

## ✅ Deployment Complete Checklist

After deployment and all tests pass:

```
[ ] Code deployed successfully
[ ] No deployment errors
[ ] Application restarted
[ ] Live call placed and monitored
[ ] Response time verified (<5 seconds)
[ ] Multi-turn conversation tested (3+ turns)
[ ] LLM responses verified (contextually correct)
[ ] No errors in logs
[ ] Monitoring set up
[ ] Documentation archived
[ ] Team notified of deployment

DEPLOYMENT STATUS: ✅ COMPLETE
```

---

## 📝 Notes

- **Deployment time:** ~5 minutes (copy files + restart)
- **Testing time:** ~10 minutes (1-2 test calls)
- **Risk level:** Low (bug fixes only)
- **Rollback time:** <5 minutes
- **Downtime:** 30 seconds (restart only)

**Expected outcome:** Real-time conversation system fully functional with <5 second response times per turn.

