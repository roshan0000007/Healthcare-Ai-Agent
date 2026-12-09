# Debug Guide: Audio Playback Issue

## Current Status

✅ **System Ready:**
- Python app connects to Asterisk ARI WebSocket
- DTMF prompts cached at startup
- RTP socket implementation in place
- Error handling added for audio transmission

❌ **Issue: No audio plays when caller dials**

## What Should Happen

1. **Caller dials DID**
2. **Asterisk routes to Stasis app 'Health_STS'**
3. **Python receives StasisStart event** ← THIS IS STEP 1 TO VERIFY
4. **Python plays language selection prompt** ← THIS IS STEP 2 TO VERIFY
5. **Caller hears audio on phone** ← THIS IS THE GOAL

## How to Test & Debug

### Step 1: Verify Call Reaches Stasis App

**What to look for in logs:**

```
[ARI-EVENT] 🎯🎯🎯 ===== CRITICAL EVENT RECEIVED =====
[ARI-EVENT] Event type: StasisStart
[ARI-EVENT] Channel ID: ...
[ARI-EVENT] Caller: ...
```

**If you see this:** Call is reaching the Python app ✅
**If you DON'T see this:** Call is not reaching Stasis app ❌ (Asterisk configuration issue)

### Step 2: Verify Language Prompt Is Sent

**What to look for in logs:**

```
[RTP-TX-START] 🔊🔊🔊 ===== AUDIO TRANSMISSION STARTING =====
[RTP-TX-START] Call ID: ...
[RTP-TX-START] Audio size: ... bytes
[RTP-TX-START] Socket initialized: True
[RTP-TX-START] Remote endpoint: 180.150.251.61:XXXXX
[RTP-TX] Starting frame transmission...
[RTP-TX-SUCCESS] ✅✅✅ Audio transmission SUCCESSFUL
[RTP-TX-SUCCESS] Frames sent: ...
```

**If you see this:** Audio IS being transmitted to Asterisk ✅
**If you DON'T see this:** Audio transmission failed ❌

### Step 3: Check Each Phase

**Phase 1: Call Arrival**
```
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
[CALL-ARRIVAL] Channel ID: ...
[CALL-ARRIVAL] Caller Number (ANI): ...
[CALL-ARRIVAL] Called Number (DNID): ...
```

**Phase 2: Media Session Created**
```
[CALL-HANDLING] ✅ Creating media session for RTP audio streaming
[CALL-HANDLING] ✅ RTP Port allocated: XXXXX
[CALL-HANDLING] ✅ UDP socket initialized and listening
[CALL-HANDLING] ✅ RTP receiver started (ready for caller audio)
```

**Phase 3: Bridge Created**
```
[CALL-HANDLING] ✅ Bridge created: ...
[CALL-HANDLING] ✅ Caller channel added to bridge
[CALL-HANDLING] ✅ ExternalMedia channel created: ...
[CALL-HANDLING] ✅ ExternalMedia connected to bridge - bidirectional audio active
```

**Phase 4: Audio Sent**
```
[RTP-TX-START] 🔊🔊🔊 ===== AUDIO TRANSMISSION STARTING =====
[RTP-TX-SUCCESS] ✅✅✅ Audio transmission SUCCESSFUL
```

**Phase 5: DTMF Received**
```
[ARI-EVENT] 🎯🎯🎯 ===== CRITICAL EVENT RECEIVED =====
[ARI-EVENT] Event type: ChannelDtmfReceived
[DTMF] 🔑 Digit received: ...
```

## Checklist for Debugging

### If call doesn't arrive:
- ☐ Check Asterisk is routing calls to Stasis app 'Health_STS'
- ☐ Verify DID is configured to route to this app
- ☐ Check Asterisk logs: `asterisk -r` then `core show channels`
- ☐ Make test call and check if channel appears

### If call arrives but no audio:

**Check #1: Remote endpoint set?**
```
[CALL-HANDLING] ✅ MediaSession remote endpoint configured:
[CALL-HANDLING]    Local receiver: 0.0.0.0:XXXXX
[CALL-HANDLING]    Remote sender: ...
```

If `Remote sender` is `127.0.0.1:XXXXX` - Asterisk RTP variables weren't populated. Check Asterisk ExternalMedia setup.

**Check #2: Audio converted to RTP?**
```
[RTP-TX] ✅ Converted to XXX RTP frames
```

If you DON'T see this - audio conversion failed.

**Check #3: Frames transmitted?**
```
[RTP-TX-SUCCESS] Frames sent: 100/100
```

If this shows `0/100` - socket isn't sending packets.

**Check #4: Socket initialized?**
```
[RTP-TX-START] Socket initialized: True
```

If `False` - MediaSession creation failed.

## Common Errors & Fixes

### Error: "UDP socket not initialized"
- **Cause:** MediaSession wasn't created during StasisStart
- **Fix:** Check that `media_service.create_session()` is being called (should log `✅ Creating media session`)

### Error: "No remote RTP endpoint configured"
- **Cause:** Asterisk RTP variables not populated
- **Fix:** Check that ExternalMedia was added to bridge successfully

### Error: "Failed to convert audio to RTP frames"
- **Cause:** Audio format issue (not WAV, wrong sample rate, etc.)
- **Fix:** Check Sarvam TTS output format in logs

### Error: "0 frames sent out of XXX"
- **Cause:** UDP socket.sendto() failed silently
- **Fix:** Check if Asterisk IP/port is reachable from Python server
        Run: `ping 180.150.251.61` and `telnet 180.150.251.61 8088`

## Full Test Flow

**To test end-to-end:**

1. Start Python app: `python main.py`
2. Wait for logs to show: `[ARI-WS] ✅ Connected to Asterisk ARI`
3. Make a test call to the DID
4. **Watch logs in real-time** for:
   - StasisStart event
   - Audio transmission lines
   - DTMF digit received

**Expected log sequence:**
```
[ARI-EVENT] 🎯🎯🎯 ===== CRITICAL EVENT RECEIVED =====
[ARI-EVENT] Event type: StasisStart
↓
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
↓
[CALL-HANDLING] ✅ Creating media session for RTP audio streaming
[CALL-HANDLING] ✅ RTP Port allocated: XXXXX
↓
[RTP-TX-START] 🔊🔊🔊 ===== AUDIO TRANSMISSION STARTING =====
[RTP-TX-SUCCESS] ✅✅✅ Audio transmission SUCCESSFUL
↓
(Caller should hear language selection prompt)
↓
[ARI-EVENT] Event type: ChannelDtmfReceived
[DTMF] 🔑 Digit received: 1
↓
(Audio with language-specific greeting sent)
↓
(Caller hears greeting in selected language)
```

## If Still Silent After All Logs Show Success

If all logs show successful audio transmission but caller still hears nothing:

1. **Check Asterisk side:**
   - Verify ExternalMedia channel is actually in bridge
   - Check Asterisk RTP isn't muted
   - Run: `asterisk -r` then `channel originate ...` to test

2. **Check Network:**
   - Run tcpdump to verify RTP packets leaving Python
   - Check if firewall is blocking RTP ports
   - Verify MY_PC_IP in .env is correct (not 127.0.0.1)

3. **Check Audio Format:**
   - Verify conversion to µ-law is working
   - Check sample rate is 8kHz
   - Verify frame size is 160 bytes

## Key Files Modified (Latest Session)

- `src/handlers/ari_event_handler.py` - Enhanced error logging, StasisStart handler
- `src/services/media_service.py` - RTP transmission with detailed logs
- `src/transport/asterisk.py` - Event dispatch with diagnostic logging
- `src/voice/dtmf_prompts.py` - DTMF prompt caching at startup

## Next Actions

1. **Make a test call** and provide the full log output
2. **Search logs for** `[ARI-EVENT] Event type: StasisStart`
   - If found → call reached the app ✅
   - If not found → Asterisk isn't routing calls properly ❌
3. **If StasisStart appears**, search for `[RTP-TX-SUCCESS]`
   - If found → audio was sent ✅
   - If not found → transmission failed, check the error message
4. **If audio was sent but caller hears nothing** → Check Asterisk side audio routing
