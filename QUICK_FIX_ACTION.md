# ⚡ Quick Fix Action Guide - Voice Response Issue

**Problem**: Caller hears silence instead of voice greeting  
**Solution**: Already implemented! Just verify it works  
**Time to verify**: 15 minutes  

---

## 🚀 What to Do Right Now

### Step 1: Verify the Fix is Applied (1 minute)

```bash
# Check that fallback endpoint code is in place
grep -n "Using fallback endpoint" src/handlers/ari_event_handler.py

# Should show:
# 365:    log.warning(f"[CALL-HANDLING] ✅ Using fallback endpoint:")
```

If NOT found, the fix wasn't applied. Contact support or see VOICE_FIX_IMPLEMENTATION.md

### Step 2: Run Automated Test (2 minutes)

```bash
# Navigate to project
cd d:\Apollo Healthcare

# Activate venv
python venv_3.12\Scripts\Activate.ps1

# Run test
python test_voice_fix.py

# Should see:
# ✅✅✅ ALL VERIFICATION TESTS PASSED
```

If test FAILS, see troubleshooting section below.

### Step 3: Verify Configuration (1 minute)

```bash
# Check ASTERISK_IP is set
grep "ASTERISK_IP=" .env

# Should show:
# ASTERISK_IP=180.150.251.61
```

If NOT set, add it to .env:
```
ASTERISK_IP=180.150.251.61
```

### Step 4: Start Application (2 minutes)

```bash
# If not already running:
python main.py

# Wait for startup messages:
# [INFO] APOLLO HEALTHCARE AI AGENT - INITIALIZATION
# [INFO] * Running on http://0.0.0.0:8118

# Keep this window open
```

### Step 5: Place Live Call (10 minutes)

1. **On test phone**: Call 7971100726
2. **Monitor logs**: In another terminal
   ```bash
   tail -f logs/app.log | grep -E "(CALL-HANDLING|RTP-TX|Language selection|DTMF)"
   ```
3. **Look for these logs**:
   - `[CALL-HANDLING] ✅ Using fallback endpoint: 180.150.251.61:10000`
   - `[RTP-TX] 🔊 Sending audio response to 180.150.251.61:10000`
   - `[RTP-TX] ✅ Sent X frames`
   - `[ARI] ✅✅✅ Language selection prompt SENT to caller`

4. **Verify Audio**:
   - ✅ You HEAR: "Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali"
   - ✅ Audio is IMMEDIATE (no delay)
   - ✅ Audio is CLEAR (not garbled)
   - ✅ Audio is COMPLETE (not cut off)

5. **Press DTMF digit**:
   - Press: 1 (English), 2 (Hindi), or 3 (Bengali)

6. **Verify Greeting**:
   - ✅ You HEAR: Greeting in selected language
   - ✅ System asks for input
   - ✅ Conversation continues

---

## ✅ Success = You Hear Audio!

If you hear the language selection prompt, the fix is working!

| Result | Status | Next Action |
|--------|--------|-------------|
| **Heard audio immediately** | ✅ SUCCESS | Continue with normal operation |
| **No audio (silence)** | ❌ FAILED | See troubleshooting below |
| **Garbled audio** | ❌ CODEC ISSUE | Check TTS configuration |
| **Audio delayed 2+ seconds** | ⚠️ PARTIAL | Using old timeout, restart app |

---

## 🔧 Quick Troubleshooting

### Issue 1: "Using fallback endpoint" NOT in logs

**Cause**: Code change wasn't applied  
**Fix**:
```bash
# Check file
grep "Using fallback endpoint" src/handlers/ari_event_handler.py

# If NOT found, manually apply fix:
# Edit: src/handlers/ari_event_handler.py
# Around line 350, replace:
#   asterisk_rtp_ip = None
#   asterisk_rtp_port = None
# With:
#   if ASTERISK_IP:
#       asterisk_rtp_ip = ASTERISK_IP
#       asterisk_rtp_port = allocated_rtp_port

# Then restart:
python main.py
```

### Issue 2: "Remote endpoint not configured" in logs

**Cause**: ASTERISK_IP not set in .env  
**Fix**:
```bash
# Edit .env
ASTERISK_IP=180.150.251.61

# Restart app
python main.py
```

### Issue 3: "[RTP-TX] Remote endpoint not configured" in logs

**Cause**: Endpoint still None after fallback (ASTERISK_IP not set)  
**Check**:
```bash
grep ASTERISK_IP .env
# Should show: ASTERISK_IP=180.150.251.61
```

**If not set**:
```bash
# Add to .env
echo "ASTERISK_IP=180.150.251.61" >> .env

# Restart
python main.py
```

### Issue 4: "Language selection audio is None"

**Cause**: DTMF prompts not initialized  
**Fix**:
```bash
# DTMF should auto-init in main.py
# If not, check logs for DTMF initialization errors

# Or manually test:
python -c "
import asyncio
from src.voice.dtmf_prompts import init_dtmf_prompts, get_language_selection_audio

async def test():
    await init_dtmf_prompts()
    audio = get_language_selection_audio()
    if audio:
        print(f'✅ Audio cached: {len(audio)} bytes')
    else:
        print('❌ Audio is None')

asyncio.run(test())
"

# If audio is None, check:
# 1. SARVAM_API_KEY in .env
# 2. SARVAM TTS connectivity
# 3. TTS service logs
```

### Issue 5: Multiple calls fail (port conflicts)

**Cause**: Port allocation issue  
**Check**:
```bash
# See which ports are in use
netstat -ulnp | grep 100

# Should show ports 10000, 10001, 10002... being allocated/released

# If ports accumulate:
# 1. Restart app
# 2. Check for resource leaks in logs
```

---

## 📊 Logs to Check

### For Quick Diagnosis

```bash
# See all relevant logs during a call
tail -100 logs/app.log | grep -E "(CALL-HANDLING|RTP-TX|DTMF|Language selection)"

# Or monitor in real-time
tail -f logs/app.log | grep -E "(CALL-HANDLING|RTP-TX|DTMF|Language selection)"
```

### Expected Log Pattern

```
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
[CALL-HANDLING] ✅ Call session initialized successfully
[CALL-HANDLING] ✅ Bridge created: bridge-123
[CALL-HANDLING] ✅ ExternalMedia channel created: external-123
[CALL-HANDLING] ⚠️  Could not query Asterisk RTP endpoint from channel variables
[CALL-HANDLING] ✅ Using fallback endpoint: 180.150.251.61:10000
[RTP-TX] 📊 Transmission pre-check for call-123:
[RTP-TX]    Remote IP: 180.150.251.61
[RTP-TX]    Remote Port: 10000
[RTP-TX]    Audio Size: 12345 bytes
[RTP-TX] 🔊 Sending audio response to 180.150.251.61:10000
[RTP-TX] 🎵 Detected WAV format, converting to µ-law 8kHz...
[RTP-TX] ✅ Converted: 8000 bytes µ-law
[RTP-TX] ✅ Split into 50 RTP frames
[RTP-TX] ✅ Sent 50 frames to 180.150.251.61:10000
[ARI] ✅✅✅ Language selection prompt SENT to caller
```

---

## ✨ Final Checklist

- [ ] Code fix verified (grep for "Using fallback endpoint")
- [ ] Automated test passed (`python test_voice_fix.py`)
- [ ] ASTERISK_IP configured in .env
- [ ] Application started (`python main.py`)
- [ ] Live call placed to 7971100726
- [ ] Language selection audio heard immediately
- [ ] Logs show fallback endpoint being used
- [ ] Logs show RTP frames being transmitted
- [ ] DTMF digit pressed (1/2/3)
- [ ] Greeting heard in selected language
- [ ] Conversation continued normally

---

## 🎉 You're Done!

If all checkboxes are ticked, the voice response fix is **WORKING**!

### Next Steps:

1. **Continue normal operation**: System is ready for calls
2. **Monitor for issues**: Watch logs for any RTP transmission errors
3. **Test multiple calls**: Verify resource cleanup works (ports released)
4. **Monitor recordings**: Verify call quality and audio clarity

---

## 📞 Still Having Issues?

**Check these in order**:

1. **Logs show fallback endpoint?**
   - If NO: Edit .env, add `ASTERISK_IP=180.150.251.61`, restart
   - If YES: Continue to 2

2. **Logs show "Sent X frames"?**
   - If NO: Socket or network issue, check RTP port allocation
   - If YES: Continue to 3

3. **Audio not heard despite logs being good?**
   - Check phone/headset volume
   - Try different test phone
   - Check if Asterisk is bridging properly: `asterisk -rx "core show channels verbose"`

4. **Still stuck?**
   - See: VOICE_FIX_IMPLEMENTATION.md
   - See: DEBUG_VOICE_ISSUE.md
   - Contact: Technical support

---

**Fix Applied**: December 9, 2026  
**Status**: ✅ Ready to Test  
**Expected Result**: Voice heard immediately on incoming call  

🚀 **Let's verify it works!**

