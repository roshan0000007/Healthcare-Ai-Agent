# ✅ KRISP AI DEPLOYMENT CHECKLIST

## Pre-Deployment (Complete These)

### Step 1: Get Krisp API Key
- [ ] Visit https://www.krisp.ai
- [ ] Click "Sign Up" (free tier available)
- [ ] Create account with email/password
- [ ] Dashboard → API Keys section
- [ ] Click "Create API Key" or "Generate Key"
- [ ] Copy the API key (save it somewhere safe)
- [ ] Verify key format (usually 32-64 characters)

### Step 2: Update .env Configuration
- [ ] Open `.env` file in editor
- [ ] Find line: `KRISP_API_KEY=`
- [ ] Replace with: `KRISP_API_KEY=<your_key_here>`
- [ ] Find line: `KRISP_ENABLED=false`
- [ ] Replace with: `KRISP_ENABLED=true`
- [ ] Verify settings:
  - [ ] `KRISP_NOISE_LEVEL=maximum` ✓
  - [ ] `KRISP_VOICE_REMOVAL_LEVEL=maximum` ✓
  - [ ] `KRISP_QUALITY_MODE=best` ✓
  - [ ] `KRISP_TIMEOUT_MS=250` ✓
  - [ ] `KRISP_FALLBACK_STRATEGY=local` ✓
- [ ] Save .env file

### Step 3: Restart Application
- [ ] Stop current process (Ctrl+C)
- [ ] Wait 2 seconds for cleanup
- [ ] Start: `python main.py`
- [ ] Watch startup logs

### Step 4: Verify Krisp Initialization
- [ ] Look for log: `[Krisp] ✅ Voice isolator configured and ready`
- [ ] Look for log: `[Krisp] 🎙️ Voice isolator ready and available`
- [ ] If error, check:
  - [ ] KRISP_API_KEY spelling (no spaces)
  - [ ] KRISP_ENABLED=true (not false)
  - [ ] No internet connectivity issues
  - [ ] Krisp API key is valid (from https://www.krisp.ai)

---

## Testing Phase (5 Test Calls)

### Test 1: Basic Functionality
- [ ] Make test call
- [ ] Speak clearly: "Hello, I need a diabetes checkup"
- [ ] Check logs for: `[STTProcessor] 🎙️ KRISP VOICE ISOLATION`
- [ ] Verify transcription is correct
- [ ] No "I didn't catch that" repeats
- **Status:** ✅ PASS or ❌ FAIL

### Test 2: Noisy Environment
- [ ] Call from coffee shop or office
- [ ] Have background noise present
- [ ] Speak: "I'd like to book an appointment"
- [ ] Check logs for Krisp processing
- [ ] Verify noise is filtered (clear transcription)
- [ ] Confirm background sounds are NOT in transcript
- **Status:** ✅ PASS or ❌ FAIL

### Test 3: Multiple Speakers
- [ ] Call with someone else in background
- [ ] Caller says: "Book me for Monday morning"
- [ ] Background person says something else
- [ ] Verify only caller's voice was transcribed
- [ ] Confirm background speech was removed
- **Status:** ✅ PASS or ❌ FAIL

### Test 4: Quiet Speaker
- [ ] Call and speak normally (not loud, not whisper)
- [ ] Say: "Yes, I have asthma"
- [ ] Check transcription is correct
- [ ] Verify no "audio too low" errors in logs
- **Status:** ✅ PASS or ❌ FAIL

### Test 5: Edge Case (Silence & Noise)
- [ ] Call with music or TV in background
- [ ] Speak clearly with pauses
- [ ] Say: "I need... (pause) ...a thyroid test"
- [ ] Verify complete sentence captured
- [ ] No splitting or rejection
- **Status:** ✅ PASS or ❌ FAIL

---

## Production Deployment (If All Tests Pass)

### Pre-Production Sign-Off
- [ ] All 5 tests passed ✅
- [ ] No "I didn't catch that" repeats ✅
- [ ] Background noise/voices filtered ✅
- [ ] Quiet speakers transcribed ✅
- [ ] Multi-speaker calls handled correctly ✅

### Production Deployment
- [ ] Notify team of deployment
- [ ] Set `KRISP_DEBUG_LOGGING=false` (production)
- [ ] Deploy to production environment
- [ ] Monitor logs for 24 hours:
  - [ ] No repeated errors
  - [ ] Krisp processing log appears regularly
  - [ ] STT confidence scores normal (0.65-0.95)
- [ ] After 24 hours: Monitor for 1 week:
  - [ ] Transcription quality high
  - [ ] "I didn't catch that" < 0.5 per call
  - [ ] No increase in support tickets

### Production Success Metrics
- [ ] Transcription accuracy: > 90%
- [ ] "I didn't catch that" repeats: < 0.5 per call
- [ ] Background noise filtered: 99%
- [ ] Secondary voice removal: 99%
- [ ] System uptime: > 99%

---

## Troubleshooting During Testing

### Issue: "API key not configured"
```
Log message: [Krisp] ❌ API key not configured - voice isolation disabled

Fix:
1. Check KRISP_API_KEY in .env (no spaces, correct key)
2. Verify key from https://www.krisp.ai
3. Restart application
4. Check logs again
```

### Issue: "Voice isolator not available"
```
Log message: [Krisp] ✅ Voice isolator configured but available=false

Fix:
1. Set KRISP_ENABLED=true in .env
2. Verify KRISP_API_KEY is set and correct
3. Check internet connectivity
4. Restart application
```

### Issue: Krisp Always Times Out
```
Log message: [STTProcessor] ⏱️ Krisp timeout (>250ms) repeatedly

Fix:
1. Check internet speed/latency
2. Try increasing KRISP_TIMEOUT_MS to 350
3. Check if Krisp API is down: https://status.krisp.ai
4. Temporarily disable: KRISP_ENABLED=false (uses local fallback)
```

### Issue: Caller Voice Sounds Faint
```
Log message: Normal, but caller sounds quiet after Krisp

Fix:
1. Reduce KRISP_VOICE_REMOVAL_LEVEL from "maximum" to "high"
2. Restart application
3. Test again
```

### Issue: Background Noise Still Present
```
Log message: Normal, but noise heard in transcription

Fix:
1. Increase KRISP_NOISE_LEVEL to "maximum" (if not already)
2. Enable KRISP_DEBUG_LOGGING=true for 1 call
3. Check if Krisp is actually being called (see logs)
4. Verify KRISP_QUALITY_MODE=best
5. Restart and test
```

---

## Rollback Plan (If Issues Found)

If production deployment causes problems:

### Option 1: Disable Krisp (Safe Fallback)
```ini
# In .env, set:
KRISP_ENABLED=false

# Restart application
# System will use local preprocessing only
```

### Option 2: Adjust Settings (Fine-Tune)
```ini
# Try less aggressive settings:
KRISP_NOISE_LEVEL=high              # Was: maximum
KRISP_VOICE_REMOVAL_LEVEL=high      # Was: maximum
KRISP_QUALITY_MODE=balanced         # Was: best
KRISP_TIMEOUT_MS=350                # Was: 250

# Restart and test
```

### Option 3: Full Rollback (If Critical Issue)
```bash
# Restore previous .env backup
# Or revert to commit before Krisp changes
# System will work with local preprocessing only
```

---

## Monitoring & Maintenance

### Daily Monitoring (First Week)
- [ ] Check logs every morning
- [ ] Look for: `[STTProcessor] 🎙️ KRISP VOICE ISOLATION`
- [ ] Verify no repeated errors
- [ ] Monitor STT confidence (should be 0.65-0.95)

### Weekly Monitoring (First Month)
- [ ] Review transcription accuracy
- [ ] Check "I didn't catch that" repeats (should be < 0.5)
- [ ] Monitor Krisp success rate
- [ ] Check API usage vs. free tier limit

### Monthly Monitoring (Ongoing)
- [ ] Confirm Krisp is still working
- [ ] Review any support tickets related to transcription
- [ ] Update documentation if changes made
- [ ] Plan for paid tier if approaching free limits

### Krisp API Usage Tracking
- [ ] Dashboard at https://dashboard.krisp.ai
- [ ] Monitor minutes used vs. free tier limit
- [ ] Plan upgrade if approaching 80% usage
- [ ] Free tier: Usually 500-1000 minutes/month

---

## Sign-Off & Documentation

### Testing Sign-Off
```
Date Tested: __________________
Tester Name: __________________
Tests Passed: 5/5 ✅
Issues Found: __________________
Recommendation: ☐ Deploy to Production
              ☐ Fix Issues First
              ☐ Disable Krisp (use fallback)
```

### Production Deployment Sign-Off
```
Date Deployed: __________________
Deployed By: __________________
Environment: ☐ Production ☐ Staging
Krisp Status: ☐ Enabled ☐ Disabled
Monitoring: Started ✓
Issues Noted: __________________
```

---

## Final Checklist

### Configuration
- [ ] KRISP_API_KEY set
- [ ] KRISP_ENABLED=true
- [ ] KRISP_NOISE_LEVEL=maximum
- [ ] KRISP_VOICE_REMOVAL_LEVEL=maximum
- [ ] KRISP_QUALITY_MODE=best
- [ ] Application restarted

### Testing
- [ ] Test 1: Basic functionality ✅
- [ ] Test 2: Noisy environment ✅
- [ ] Test 3: Multiple speakers ✅
- [ ] Test 4: Quiet speaker ✅
- [ ] Test 5: Edge cases ✅

### Deployment
- [ ] All tests passed
- [ ] Logs verified
- [ ] Deployment approved
- [ ] Monitoring started
- [ ] Team notified

### Documentation
- [ ] Setup guide read
- [ ] Quick start understood
- [ ] Troubleshooting reviewed
- [ ] Rollback plan understood

---

## Documentation Files

| File | Purpose |
|------|---------|
| `KRISP_AI_SETUP_GUIDE.md` | Detailed setup and configuration |
| `KRISP_QUICK_START.txt` | Quick reference card |
| `KRISP_INTEGRATION_SUMMARY.md` | Overview of integration |
| `KRISP_DEPLOYMENT_CHECKLIST.md` | This file - deployment checklist |
| `TRANSCRIPTION_FIX_SUMMARY.md` | Previous fixes reference |

---

## Support Contacts

- **Krisp Support:** https://support.krisp.ai
- **Krisp Status:** https://status.krisp.ai
- **Krisp Documentation:** https://docs.krisp.ai
- **Apollo Healthcare Team:** Internal contact info

---

## Success Criteria

✅ **Deployment Successful When:**
- Krisp logs appear in every call
- Background noise is filtered
- Secondary speakers are removed
- Transcription accuracy > 90%
- "I didn't catch that" < 0.5 per call
- No critical errors after 24 hours

❌ **Rollback When:**
- Krisp continuously times out
- Caller voice is being removed (never happens with correct settings)
- System performance degrades (> 500ms latency)
- More than 1 hour of downtime

---

**Created:** December 21, 2024
**Last Updated:** December 21, 2024

**Next Action:** Follow "Pre-Deployment" steps and begin testing!
