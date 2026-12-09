# Live Call Test Checklist

## Prerequisites

Before testing, verify:

```bash
# 1. Check ARI is working
python scripts/check_ari.py

# Output should include:
✅ ARI authenticated successfully
✅ Stasis app 'Health_STS' is registered and listening
```

If check_ari.py fails, fix those issues first.

---

## Pre-Call Checklist

### 1. Start Python Application

```bash
cd /opt/Healthcare/Healthcare-Ai-Agent
conda activate apollo
python main.py
```

**Wait for this in logs:**
```
[ARI-WS] ✅ Connected to Asterisk ARI as app 'Health_STS'
[ARI-WS] Listening for Stasis events...
[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete
[CALL-HANDLING] Ready to receive calls
```

**If you don't see this:**
- ❌ Check .env variables (ARI_URL, ARI_USER, ARI_PASS, ASTERISK_IP)
- ❌ Check Asterisk is running (`asterisk -r`)
- ❌ Check firewall allows ARI port (default 8088)
- ❌ Check /etc/asterisk/extensions.conf has 7971100726 routed to Health_STS

### 2. Verify Asterisk Health

```bash
asterisk -rx "core show verbose 3"
# Should show Asterisk running, channels ready

asterisk -rx "ari show apps"
# Should show:
# Application: Health_STS
#   Status: RUNNING
```

### 3. Have SIP Phone Ready

- Configure a SIP phone on your network
- Point to Asterisk server
- Use extension (e.g., 100 or 101)

---

## Live Call Test

### Call Timing and Expectations

| Phase | Timing | What Happens | Logs |
|-------|--------|--------------|------|
| **Dial** | 0s | Caller dials 7971100726 | `[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====` |
| **Ring** | 0-1s | Ringing tone | `[CALL-HANDLING] Call started: channel-...` |
| **Answer** | 1s | Python answers call | `[CALL-HANDLING] ✅ Call session initialized` |
| **Bridge Setup** | 1-2s | Bridge and RTP created | `[CALL-HANDLING] ✅ Bridge created: bridge-...` |
| **Greeting** | 2-3s | Language selection prompt plays | `[ARI] 🎵 TTS synthesis started` |
| **DTMF Wait** | 3-5s | Waiting for digit 1/2/3 | `[ARI] Audio input GATED (waiting for digit)` |
| **DTMF Received** | 5s | Caller presses 1 (English) | `[DTMF] Digit received: 1` |
| **Language Greeting** | 5-6s | Greeting in selected language | `[CONV] Language-specific greeting sent` |
| **Conversation** | 6s+ | Caller can speak | `[STT] Transcription received` |

### Expected Logs During Call

#### 0-1 Second: Call Arrival
```
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
[CALL-ARRIVAL] Channel ID: channel-00000001.1
[CALL-ARRIVAL] Caller Number (ANI): +919876543210
[CALL-ARRIVAL] Called Number (DNID): 7971100726
[CALL-ARRIVAL] ===== CALL ACCEPTED =====
```

#### 1-2 Seconds: Call Initialization
```
[CALL-HANDLING] Initializing call session for channel-00000001.1
[CallHandler] ✅ Session initialized for channel-00000001.1
[CALL-HANDLING] ✅ Call session initialized successfully
[CALL-HANDLING] Creating audio bridge for mixing
[CALL-HANDLING] ✅ Bridge created: bridge-123
[CALL-HANDLING] ✅ Caller channel added to bridge
[CALL-HANDLING] ✅ RTP Port allocated: 12345
[CALL-HANDLING] ✅ ExternalMedia channel created: external-channel-456
[CALL-HANDLING] ✅ ExternalMedia connected to bridge
```

#### 2-3 Seconds: Greeting Synthesis
```
[CallHandler] 🎙️ Starting async greeting synthesis (non-blocking)
[CallHandler] 📝 Greeting: Welcome to Apollo Healthcare...
[CallHandler] 🎵 TTS synthesis started: 85 chars
[CallHandler] ✅ Greeting synthesized: 2850 bytes, 1800ms
[CallHandler] 📡 Streaming greeting to caller...
[CallHandler] ✅ Greeting sent (1800ms audio)
```

#### 3-5 Seconds: Audio Input Gated (Waiting for DTMF)
```
[ARI] 🎤 Starting audio listening (GATED - waiting for DTMF language selection)
[ARI] ├─ Language: PENDING (waiting for digit)
[ARI] ├─ Audio input is GATED (not flowing to LLM)
[ARI] ├─ Caller must press DTMF (1, 2, or 3)
[ARI] └─ Once digit received, language is locked and greeting begins
```

#### 5 Seconds: DTMF Digit Received
```
[DTMF] 🎯 Digit received: 1 (English)
[DTMF] ✅ Language set to English
[DTMF] 🔓 Audio input UNGATED - LLM is now listening
```

#### 5-6 Seconds: Language-Specific Greeting
```
[CONV] 🎙️ Sending greeting in English
[CONV] 📢 Greeting: "Hello! Welcome to Apollo Healthcare. How can I help you today?"
[CONV] ✅ Greeting sent (1200ms audio)
```

#### 6+ Seconds: Conversation
```
[STT] 🎤 Listening for caller audio on RTP...
[STT] ✅ Audio chunk received: 320ms of speech
[STT] 📝 Transcribed: "I would like to schedule an appointment"
[LLM] 🤖 Processing: "I would like to schedule an appointment"
[LLM] 💭 Response: "I can help you schedule an appointment. What specialty do you need?"
[TTS] 🎵 Synthesizing response...
[TTS] ✅ Response synthesized: 2100 bytes, 1400ms
[TTS] 📡 Sending response to caller...
[TTS] ✅ Response sent (1400ms audio)
```

### Test Call Steps

#### Step 1: Place Call
1. Dial 7971100726 from SIP phone
2. **Expected**: Phone rings
3. **In logs**: See `[CALL-ARRIVAL]` messages

#### Step 2: Call Answers
1. Wait for answer (should be ~1 second)
2. **Expected**: Connected to call
3. **In logs**: See `[CALL-HANDLING] ✅ Call session initialized`

#### Step 3: Hear Greeting
1. Wait 2-3 seconds
2. **Expected**: Hear "Please select your language. Press 1 for English, 2 for Hindi, 3 for Bengali"
3. **In logs**: See `[CallHandler] ✅ Greeting sent`

#### Step 4: Press DTMF
1. Press "1" on phone
2. **Expected**: Greeting stops, language-specific greeting plays
3. **In logs**: See `[DTMF] 🎯 Digit received: 1`

#### Step 5: Hear Language Greeting
1. Wait for greeting in selected language
2. **Expected**: "Hello! Welcome to Apollo Healthcare. How can I help you today?" (in English if you pressed 1)
3. **In logs**: See `[CONV] ✅ Greeting sent`

#### Step 6: Speak
1. Speak naturally: "I want to book an appointment"
2. **Expected**: AI responds after a moment
3. **In logs**: See `[STT] ✅ Audio chunk received`, `[LLM]`, `[TTS]`

#### Step 7: Multiple Turns
1. Continue conversation
2. **Expected**: Natural back-and-forth dialogue
3. **In logs**: Repeated STT → LLM → TTS cycles

#### Step 8: Hang Up
1. End call normally
2. **Expected**: Clean disconnect
3. **In logs**: See `[CallHandler] 📞 Call ending` and cleanup messages

---

## Audio Quality Checklist

During the live call:

- [ ] Greeting is clear and audible (not distorted)
- [ ] Greeting completes without cutting off
- [ ] DTMF digit is recognized immediately after pressing
- [ ] Language-specific greeting plays
- [ ] AI responses are clear and not robotic-sounding
- [ ] No echo or feedback
- [ ] No silence gaps between AI and caller
- [ ] Speech recognition works (AI understands what you say)
- [ ] No audio dropouts or pops

---

## Timing Validation

Measure these timings:

| Metric | Target | Your Result |
|--------|--------|-------------|
| Answer latency (dial to answered) | < 2s | __ |
| Greeting start latency | 1-2s | __ |
| Greeting duration | 2-3s | __ |
| DTMF to language greeting | < 500ms | __ |
| Speech recognition (say to response) | 2-5s | __ |
| Total call setup time | < 5s | __ |

---

## Common Issues and Fixes

### ❌ Call Hangs in Stasis
**Cause**: Health_STS app not registered  
**Fix**: Verify `check_ari.py` shows app as RUNNING  
**Fix**: Check main.py logs show ARI connection successful

### ❌ No Audio - Silent Call
**Cause 1**: RTP port allocation failed  
**Fix**: Check logs for "RTP port allocated" message  

**Cause 2**: Asterisk RTP endpoint not discovered  
**Fix**: Logs should show "Remote RTP endpoint:" - if not, may need manual config

**Cause 3**: Caller can't hear greeting but can speak  
**Fix**: Check TTS service is running and synthesized audio

### ❌ DTMF Not Working
**Cause**: DTMF prompts not initialized  
**Fix**: Check for `[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete`

### ❌ AI Not Responding
**Cause 1**: STT not working  
**Fix**: Check for `[STT] ✅ Audio chunk received` in logs

**Cause 2**: LLM service not configured  
**Fix**: Check GROQ_API_KEY in .env

**Cause 3**: TTS synthesis failing  
**Fix**: Check SARVAM_API_KEY and language settings

### ❌ Audio Quality Poor
**Cause 1**: Codec mismatch  
**Fix**: Verify codec is µ-law (PCMU), 8kHz, mono

**Cause 2**: Network issues  
**Fix**: Check RTP port is reachable from Asterisk

**Cause 3**: Input gain too high/low  
**Fix**: Adjust microphone level on SIP phone

---

## Debugging Commands

If call fails, run these on Asterisk server:

```bash
# Show current channels
asterisk -rx "core show channels verbose"

# Show call in Stasis
asterisk -rx "core show channel channel-00000001.1"

# Show active bridges
asterisk -rx "bridge show all"

# Show Stasis apps
asterisk -rx "ari show apps"

# Show full debug
asterisk -rx "core set verbose 10"

# Check RTP statistics
asterisk -rx "rtp show statistics"

# View detailed logs
tail -f /var/log/asterisk/full
```

---

## Performance Expectations

### Call Setup
- Dial to ring: < 500ms
- Answer to greeting: 1-2s
- Greeting playback: 2-3s

### Conversation
- Speech to AI response: 2-5s (depends on sentence length)
- Gaps between turns: < 500ms

### Resource Usage
- CPU per call: 15-25%
- Memory per call: 50-100MB
- RTP port per call: 1

---

## Success Criteria

✅ **Call connects** without hanging in Stasis  
✅ **Greeting plays** in correct language  
✅ **DTMF works** and language is recognized  
✅ **AI responds** to natural language  
✅ **Audio quality** is clear (8kHz µ-law supported)  
✅ **Multiple turns** work without issues  
✅ **Call ends** cleanly with proper cleanup  

---

## Test Report Template

```
DATE: [TODAY]
TESTER: [NAME]
BUILD: [COMMIT HASH OR TAG]

CALL 1:
- Dial: 7971100726 ✓
- Answer latency: 1.2s ✓
- Greeting heard: YES ✓
- Language: English (pressed 1) ✓
- AI responds: YES ✓
- Call duration: 2:34 ✓
- Hangup: Clean ✓
- Notes: [Any issues or observations]

CALL 2:
[Same format]

ISSUES FOUND:
1. [Issue] - [Fix applied]
2. [Issue] - [Fix applied]

CONCLUSION: PASS / FAIL
```

---

## References

- [Asterisk ARI Documentation](https://wiki.asterisk.org/wiki/display/AST/ARI)
- [Asterisk Dialplan Basics](https://wiki.asterisk.org/wiki/display/AST/Dialplan+Basics)
- [RTP and VoIP Concepts](https://en.wikipedia.org/wiki/Real-time_Transport_Protocol)
- [µ-law Codec](https://en.wikipedia.org/wiki/G.711)

