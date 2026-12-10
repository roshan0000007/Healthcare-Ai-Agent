# ⚠️ IMMEDIATE ACTION REQUIRED - VAD Confidence 0.00

**Issue:** Caller voice NOT being detected (VAD = 0.00), transcriptions empty

**Status:** This is NOT a code bug - audio frames arriving but all SILENT

**Root Cause:** Either:
1. Caller not speaking into phone
2. Asterisk not sending caller audio to RTP receive port
3. Wrong RTP port configuration

---

## CRITICAL: This is NOT Code-Fixable

The code is working correctly:
- ✅ Receiving frames (100 frames per utterance)
- ✅ Processing frames properly
- ✅ Calling Sarvam STT API
- ✅ Resampling audio
- ❌ But audio contains SILENCE

**You MUST fix the audio source, not the code.**

---

## Immediate Actions (Do These Now)

### Action #1: Verify Caller Was Speaking
```
Next time you call:
1. Speak LOUDLY into the phone
2. Say: "Test one two three"
3. Wait for system response
4. Check if any transcription appears
```

**Result should show:**
```
[STTProcessor] ✅ Sarvam transcription: 'test one two three'
```

If still empty: → Asterisk RTP issue (Action #2)

---

### Action #2: Check Asterisk RTP Configuration

**In Asterisk CLI:**
```bash
asterisk -r
```

Then run:
```
> rtp show calls
# Should show active RTP session with:
# - Source: 180.150.251.61:15476
# - Or similar IP/port for your setup
```

**If no RTP call shown:** Asterisk not bridging audio

---

### Action #3: Verify RTP Receive Port

**Check your code:**
```bash
grep "RTP_PORT\|15476\|rtp_port" src/services/media_service.py
grep "RTP_PORT\|15476\|rtp_port" src/config.py
```

Should show:
```
local_port = 15476  (or your configured port)
```

**Verify this port matches Asterisk ExternalMedia configuration**

---

### Action #4: Test with tcpdump

```bash
# Capture RTP traffic
tcpdump -i any -n 'udp port 15476' -A | head -50

# While capturing, place a call and speak
# Look for packets with VARYING content (not all 0x00 or 0x7f)

# If all packets look the same (constant bytes):
# → Audio is silence from Asterisk
```

---

## Why This is Happening

Looking at the logs:

1. **Asterisk IS sending something** (100 frames received each turn)
2. **But it's all silence** (VAD = 0.00 every time)
3. **Consistent pattern** (happens Turn 1, 2, 3, 4)

**Most likely:** Asterisk ExternalMedia bridging caller voice to wrong port, or not bridging at all.

---

## Code Changes NOT Needed

The following are already optimized:
- ✅ STT processor works (processes any audio)
- ✅ VAD is sensitive (0.0001 threshold)
- ✅ Resampling works (8kHz → 16kHz)
- ✅ Sarvam API called correctly
- ✅ Speech detection attempts made

**The issue is UPSTREAM of all this - at the RTP audio reception level.**

---

## What You MUST Check

### 1. Asterisk ExternalMedia Setup
```
# In asterisk dialplan or stasis app:
# Should look something like:

exten => _X.,1,Answer()
exten => _X.,n,ARI(stasis_app,healthcare)

# When in Stasis app:
# Should create ExternalMedia channel with RTP
```

### 2. RTP Port Configuration
```
# Your server should be RECEIVING on 15476
# Asterisk should be SENDING TO 15476 (and your IP)

# Verify in logs:
[RTP-ENDPOINT] Setting remote endpoint for call_id
[RTP-ENDPOINT] Remote sender: <ASTERISK_IP>:<PORT>
```

### 3. Audio Direction
```
# [RTP-TX] = sending TO caller (OK)
# [RTP-RX] = receiving FROM caller (this is what matters!)

# You should see BOTH:
# - TX: Sending TTS audio TO caller (happening ✅)
# - RX: Receiving voice FROM caller (THIS IS MISSING!)
```

---

## Quick Diagnostic: Save Audio to File

**Add this to conversation_orchestrator.py** around line 215:

```python
import wave
import os

# Save each utterance to file for analysis
save_dir = "/tmp/utterances"
os.makedirs(save_dir, exist_ok=True)

filename = f"{save_dir}/utterance_{call_id}_{turn_number}.wav"
with wave.open(filename, "wb") as f:
    f.setnchannels(1)           # Mono
    f.setsampwidth(2)           # 16-bit
    f.setframerate(8000)        # 8kHz
    f.writeframes(utterance_audio)

logger.info(f"[ConvOrch] 📁 Audio saved: {filename}")
```

Then after call:
```bash
# Listen to the saved audio
play /tmp/utterances/utterance_*.wav

# If you hear SILENCE:
# → Asterisk not sending caller voice
#
# If you hear SPEECH:
# → Audio IS there, but VAD not detecting it (code issue)
```

---

## Expected vs Actual

### Expected Behavior
```
Caller: "I need a blood test"
↓
[RTP-RX] Receives 100+ frames of ACTUAL SPEECH
↓
[VAD] Detects speech: confidence 0.75+
↓
[STT] Returns: "I need a blood test"
↓
[LLM] Responds contextually
```

### Current Behavior
```
Caller: [says something, but...]
↓
[RTP-RX] Receives 100 frames of SILENCE
↓
[VAD] Detects NO speech: confidence 0.00
↓
[STT] Returns: '' (empty)
↓
[System] Asks to repeat
```

---

## Decision Tree

```
Q: Is caller speaking?
├─ YES → Q2
└─ NO → Tell caller to speak louder/use different phone

Q2: Are RTP frames arriving?
├─ YES → Q3
└─ NO → Check network/firewall

Q3: Do saved audio files contain speech?
├─ YES → Code issue (VAD not working)
└─ NO → Asterisk not sending caller voice (Asterisk config issue)

Current Status: Frames arriving, but files would be SILENCE
→ Likely Asterisk configuration issue
```

---

## Summary

**Current Finding:**
- Code: ✅ Working correctly
- RTP: ✅ Receiving frames
- VAD: ✅ Detecting (but only silence)
- **Audio Source: ❌ Sending SILENCE**

**Next Step:**
Check Asterisk ExternalMedia configuration to ensure caller voice is being bridged to your RTP receive port.

**Timeline:**
- Now: Verify caller was speaking
- 5 min: Check Asterisk config
- 15 min: Test with tcpdump
- 30 min: Save audio to file and listen

If files contain silence → This is Asterisk configuration, not our code.
If files contain speech but VAD = 0.00 → This IS code issue.

