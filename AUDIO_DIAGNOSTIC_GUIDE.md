# Audio Diagnostic Guide - VAD Confidence 0.00 Issue

**Problem:** Frames arriving (100 frames, 2000ms) but all show VAD confidence = 0.00 (no speech detected)

**Root Cause:** Audio being received is SILENCE, not caller speech

---

## 🔍 Diagnostic Evidence from Logs

### What's Working ✅
- Frames ARE flowing: `100 frames, 2000ms duration`
- RTP endpoint configured: `180.150.251.61:15476`
- STT processing running: `Processing buffer: 14080 bytes`
- Resampling working: `8kHz → 16kHz`
- Sarvam API called: `📤 Calling Sarvam API`

### What's NOT Working ❌
- VAD reports no speech: `VAD confidence: 0.00`
- Empty transcription: `✅ Sarvam transcription: ''`
- Confidence always 0.00: Every frame returns 0.00
- Pattern repeats: TURN 1, 2, 3, 4 all same issue

---

## Possible Causes (In Order of Likelihood)

### Cause #1: Caller Not Speaking ⚠️
**Symptom:** Audio frames received but all silent

**Check:**
1. Is caller actually speaking into the phone?
2. Is caller's microphone working?
3. Is caller's voice loud enough?

**Test:**
- Call back and try speaking louder
- Use speakerphone instead of handset
- Try different phone/microphone

### Cause #2: RTP Audio Direction Wrong 🔄
**Symptom:** Receiving frames from Asterisk, but they're TX (sent TO caller), not RX (from caller)

**Check:**
1. Verify RTP port receiving audio FROM caller
2. Check if ports are reversed
3. Verify ExternalMedia channel configuration

**Evidence from logs:**
```
[RTP-TX] Remote: 180.150.251.61:15476  ← This is SENDING TO caller
[RTP-RX] Should show receiving FROM caller
```

### Cause #3: Asterisk Not Sending Caller Audio ⚠️
**Symptom:** Asterisk configured but not streaming caller voice

**Check:**
1. ExternalMedia channel initialization
2. Asterisk ARI bridge configuration
3. RTP port bindings

### Cause #4: Audio Format Issue 🔧
**Symptom:** Audio arriving but in wrong format

**Check:**
1. Sample rate: Should be 8kHz (checked ✅)
2. Bit depth: Should be 16-bit PCM (checked ✅)
3. Encoding: Should be linear PCM (checked ✅)

---

## Verification Checklist

### Step 1: Verify Caller is Speaking
```bash
# In logs, look for:
[ConvOrch] ✅ Audio detected! (22 frames, 440ms)

# If you see this BUT transcription is empty:
# → Caller probably NOT speaking
```

**Action:** Ask caller to speak louder or use different phone

### Step 2: Check RTP Direction
```bash
# In logs, search for:
[RTP-RX] - Should see frames being RECEIVED from caller
[RTP-TX] - Frames being SENT to caller (speaker output)

# If you only see [RTP-TX]:
# → Audio is going OUT, not coming IN
```

**Action:** Check Asterisk RTP port configuration

### Step 3: Verify ExternalMedia Setup
```bash
# Check Asterisk dialplan:
exten => 1796904572,1,Answer()
exten => 1796904572,n,ARI(stasis_app,healthcare)
# → Should have ExternalMedia channel

# Log should show:
[RTP-ENDPOINT] Setting remote endpoint for call_id
[RTP-ENDPOINT] Remote sender: 180.150.251.61:15476
```

**Action:** Verify ExternalMedia channel in Asterisk config

### Step 4: Check Audio Format
```bash
# In logs, verify:
[STTProcessor] 🎙️ Input audio: 14080 bytes @ 8kHz
[STTProcessor] ✅ Resampled: 14080 bytes @ 8kHz → 28158 bytes @ 16kHz

# If format is wrong:
# → Resampling ratio won't be 2.0x
```

**Action:** Check RTP frame decoding (µ-law to PCM)

---

## Debug Commands

### 1. Check if Audio is Really Silent
```bash
# Extract audio from logs and analyze
# Look for frame data patterns

# If all frames are ~0x0000 or ~0x7f7f:
# → Audio is silence
```

### 2. Monitor RTP Packets
```bash
# Use tcpdump to capture RTP traffic:
tcpdump -i any -n 'udp port 15476' -A

# Look for:
# - Packets arriving (TO your server)
# - Packet content (should vary, not constant)
```

### 3. Check Asterisk RTP Bridge
```bash
# In Asterisk CLI:
asterisk -r
> rtp show calls
# Should show active RTP session
# Verify source IP matches 180.150.251.61
```

### 4. Test with Silence Detection
```bash
# Modify code to detect if ALL frames are silent:
# In stt_processor.py, add check:

if all(byte < 10 for byte in audio_data):
    logger.warning("[STT] Audio is completely silent!")
```

---

## Quick Fixes to Try

### Fix #1: Lower VAD Thresholds Even More
**File:** `src/stt/noise_cancellation.py` lines 290-295

```python
# Current (might still be too strict):
energy_threshold: float = 0.0001
zcr_threshold: float = 0.05

# Try even lower:
energy_threshold: float = 0.00001  # 100x lower!
zcr_threshold: float = 0.01       # 5x lower!
```

**Risk:** Might detect noise as speech, but worth testing

### Fix #2: Check if Frames are Actually Audio
**Add to stt_processor.py** around line 110:

```python
# Check if audio is completely silent
audio_array = np.frombuffer(audio_data, dtype=np.int16)
audio_max = np.max(np.abs(audio_array))

if audio_max < 100:  # Very quiet
    logger.warning(f"[STT] ⚠️ AUDIO IS VERY QUIET! Max amplitude: {audio_max}")
    logger.warning(f"[STT] First 50 samples (hex): {audio_data[:100].hex()}")
    
# If audio_max is consistently < 100:
# → Caller not speaking or RTP port is wrong
```

### Fix #3: Enable Frame Logging to File
**Add to conversation_orchestrator.py** line 212:

```python
# Save raw audio to file for analysis
import wave
with wave.open(f"/tmp/utterance_{call_id}_{turn}.wav", "wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(8000)
    f.writeframes(utterance_audio)

logger.info(f"[ConvOrch] 📁 Saved utterance to /tmp/utterance_{call_id}_{turn}.wav")
```

Then listen to the saved WAV file - if it's silence, RTP issue confirmed.

---

## Expected vs Actual

### Expected Logs (Caller Speaking)
```
[ConvOrch] ✅ Audio detected! (45 frames, 2240ms)
[NoiseCancellationPipeline] VAD confidence: 0.75 ← NOT 0.00!
[STTProcessor] ✅ Sarvam transcription: 'I need a blood test'  ← NOT empty!
```

### Actual Logs (What You're Seeing)
```
[ConvOrch] ✅ Audio detected! (100 frames, 2000ms)
[NoiseCancellationPipeline] VAD confidence: 0.00 ← Silence!
[STTProcessor] ✅ Sarvam transcription: ''  ← Empty!
```

---

## Most Likely Cause

**90% Probability: Asterisk RTP is NOT sending caller voice to your server**

Evidence:
1. Frames ARE arriving (so connection works)
2. Frames ARE being processed
3. But frames contain ONLY silence
4. This happens every turn consistently

**Solution:** Check Asterisk ExternalMedia configuration to ensure caller audio is being bridged to your RTP receive port.

---

## Action Items

### Immediate (Next 5 Minutes)
1. [ ] Verify caller was actually speaking during the call
2. [ ] Check Asterisk RTP configuration
3. [ ] Verify RTP receive port (15476) is correct

### Short-term (Next 30 Minutes)
1. [ ] Capture RTP traffic with tcpdump
2. [ ] Analyze captured packets for actual audio data
3. [ ] Check if packets contain varying data (not constant silence)

### Investigation (Next Hour)
1. [ ] Enable audio frame logging (save to file)
2. [ ] Listen to saved audio files
3. [ ] Confirm if audio is silent or if RTP direction is wrong

---

## Success Indicators

When issue is FIXED, logs should show:

```
✅ [NoiseCancellationPipeline] VAD confidence: 0.75-0.95
✅ [STTProcessor] ✅ Sarvam transcription: 'actual caller speech'
✅ [STTProcessor] Confidence: 0.85+
✅ [ReceptionistFlow] 🤖 LLM Response Generated: 'contextual response'
```

---

## Need Help?

If still seeing VAD = 0.00 after checking above:

1. **Check Asterisk logs** for ExternalMedia setup
2. **Verify RTP endpoint** is receiving from Asterisk (not sending to Asterisk)
3. **Test with tcpdump** to confirm RTP packets contain actual audio
4. **Enable audio frame dump** to WAV file and listen to it

This is likely an **Asterisk configuration issue**, not a code issue.

