# End-to-End Testing Checklist

## Pre-Test Verification ✅
- [x] VAD energy_threshold = 0.00001 (ultra-low)
- [x] VAD zcr_threshold = 0.01 (ultra-low)
- [x] VAD confidence > 0.01 (ultra-low)
- [x] MIN_SPEECH_MS = 200ms
- [x] SILENCE_TIMEOUT_MS = 500ms
- [x] Code compiles without errors

---

## Live Test Procedure

### Step 1: Start Application
```bash
cd "d:\Apollo Healthcare"
python main.py
```

**Verify log:**
```
[VAD] Initialized: energy_thresh=1e-05, zcr_thresh=0.01
[ConvOrch] MAIN Waiting for utterance (min=200ms, silence=500ms, max=15000ms)
```

---

### Step 2: Make Test Call
- Dial the system
- Wait for greeting to complete
- **SPEAK CLEARLY** (3-5 seconds of speech)
  - Example: "I need an appointment tomorrow"
  - Or even whisper to test sensitivity!

---

### Step 3: Monitor Logs (Real-Time)

#### ✅ Expected Log Sequence

**A. Audio Detection** (should appear ~0.2s after you start speaking)
```
[ConvOrch] ✅ Audio detected! (12 frames, 240ms)
```

**B. Minimum Speech Collected** (should appear by ~0.3-0.5s)
```
[ConvOrch] ✅ Minimum speech collected: 200ms (threshold: 200ms)
```

**C. Silence Timeout Triggers** (should appear ~0.5s after you stop speaking)
```
[ConvOrch] ✅ Utterance complete: 2800ms speech + 520ms silence, 56000 bytes
[ConvOrch] ✅ Utterance captured: 56000 bytes
```

**D. STT Processing** (should appear ~2.0-2.5s after silence)
```
[ConvOrch] 📝 Transcribing utterance...
[STTProcessor] 🎙️ Noise cancellation for buffer @ 8kHz:
[STTProcessor]    ├─ Has Speech: true
[STTProcessor]    ├─ VAD Confidence: 0.75 (SHOULD BE HIGH!)
[STTProcessor]    ├─ Original Size: 56000 bytes
[STTProcessor]    └─ Processed Size: 48000 bytes
[STTProcessor] ✅ Sarvam transcription: 'I need an appointment tomorrow' (NOT EMPTY!)
[ConvOrch] ✅ Transcribed: 'I need an appointment tomorrow'
```

**E. LLM Processing** (should appear ~2.6-2.7s)
```
[ConvOrch] 🤖 Processing through LLM...
[ReceptionistFlow] 🤖 LLM Response Generated: 'I can schedule that for you...'
[ConvOrch] ✅ LLM Response: 'I can schedule that for you...'
```

**F. TTS & Response** (should appear ~2.8-3.5s)
```
[ConvOrch] 🎵 Playing response...
[TTS] ✅ TTS audio sent to caller
[ConvOrch] ✅ Playback complete
```

**Total Time: ~2.8-3.5 seconds ✅ (target met!)**

---

## Troubleshooting

### ❌ Problem: No "Audio detected" log
**Cause:** Frames not reaching buffer or frame detection broken
**Check:**
- Look for `[ConvOrch] Poll X (Yms): frames=0` - confirms NO frames
- Look for `[RTP-RX]` logs - verify RTP audio arriving
- **Solution:** Check RTP reception in media_service.py

### ❌ Problem: Audio detected but VAD Confidence = 0.00
**Cause:** Audio is silent or VAD calculation broken
**Check:**
```
[STTProcessor] ├─ VAD Confidence: 0.00
```
**Solutions:**
1. SPEAK LOUDER or closer to phone
2. Check if thresholds were actually saved (verify file)
3. Check energy/ZCR calculations in noise_cancellation.py

### ❌ Problem: Transcription is empty
**Cause:** Sarvam API issue or audio too quiet
**Check:**
```
[STTProcessor] ✅ Sarvam transcription: '' (empty)
```
**Solutions:**
1. Verify Sarvam API key is valid
2. SPEAK LOUDER (minimum volume threshold)
3. Check Sarvam API response status

### ❌ Problem: LLM Response not generated
**Cause:** ConversationManager error or no response
**Check:**
```
[ReceptionistFlow] ❌ LLM processing error:
```
**Solutions:**
1. Check LLM API connectivity
2. Check ConversationManager in llm/orchestrator.py
3. Verify tenant_id exists in database

### ❌ Problem: TTS not playing
**Cause:** Audio output not connected or TTS error
**Check:**
```
[TTS] ❌ Error synthesizing:
```
**Solutions:**
1. Verify RTP socket to caller is active
2. Check TTS API key
3. Verify audio output format

---

## Success Criteria

### Minimum Success
- ✅ Greeting plays
- ✅ You speak
- ✅ Logs show "Utterance complete" within 2.5s
- ✅ Logs show "STT result: 'your words'" (transcription correct)
- ✅ Logs show "LLM Response Generated"

### Full Success
- ✅ All above, PLUS
- ✅ AI response plays back to your phone
- ✅ Total response time < 4 seconds
- ✅ VAD Confidence > 0.5 (speech properly detected)

---

## If All Passes
Great! The system is working. Next steps:
1. Run multiple calls to verify consistency
2. Test with different voices/accents
3. Test with quiet/noisy backgrounds
4. Optimize timeouts if needed

## If Still Failing
Check the log patterns carefully against the expected sequence above. Most issues fall into categories:
1. **Audio not arriving** - RTP/frame issue
2. **Audio arriving but not transcribed** - VAD/STT issue
3. **Transcribed but no LLM response** - LLM/orchestrator issue
4. **LLM response but not playing** - TTS/RTP TX issue
