# DEBUG: Blurry Audio Codec Issues - Comprehensive Diagnostic

## Problem Statement
User reports: "blurry and fuzzy voice is still occur after call arrived"
- Specifically refers to DTMF menu audio played when call arrives
- After applying codec detection fixes, issue persists
- Need to diagnose root cause

## Root Cause Analysis

### What We Know:
1. ✅ Asterisk ExternalMedia is configured for `ulaw` codec (G.711 µ-law)
2. ✅ RTP payload type is 0 (PT=0 = PCMU/µ-law) - CORRECT
3. ✅ RTP frame structure is correct (12-byte header + 160-byte payload)
4. ✅ Audio converter WAV→µ-law conversion logic is correct
5. ✅ Resampling 16kHz→8kHz works correctly
6. ✅ Codec detection (WAV vs PCM vs µ-law) has been fixed

### Remaining Unknowns:
1. **What does Sarvam actually return?**
   - Requested format: `"output_audio_codec": "wav"`
   - Assumption: WAV file with RIFF header
   - **Possibility**: Sarvam might not support this parameter or returns something else
   - **Possibility**: Sarvam returns base64-encoded data, not raw bytes
   - **Possibility**: Sarvam returns raw PCM despite "wav" request

2. **Is the audio being sent at all?**
   - DTMF prompts are cached from TTS during initialization
   - Might be empty or corrupted

3. **Is the detection working for ACTUAL Sarvam output?**
   - Tested with simulated WAV ✓
   - Never tested with real Sarvam output ✗

4. **Audio level/clipping?**
   - Applying peak limiting to prevent clipping
   - But what if Sarvam output is already clipped?
   - Or what if our limiting is TOO aggressive?

5. **Sample rate mismatch?**
   - Config says 16000 Hz for input
   - But what if Sarvam returns 8000 Hz?
   - Resampling 8→8 would be a no-op, then could send wrong-rate data

## Critical Missing Information

### Need to Capture:
1. **Actual Sarvam API response**
   - What are the first 100 bytes? (look for RIFF header or base64 marker)
   - Response headers (Content-Type, Content-Length, etc.)
   - Full audio length

2. **What format is DTMF menu actually in?**
   - When cached: is it WAV or corrupted?
   - When sent to media_service: what does detect_audio_format() return?

3. **What codec path is actually taken?**
   - Does send_audio_response() detect WAV correctly?
   - Does it call wav_to_ulaw_8k()?
   - What error messages appear in logs?

### Investigation Steps:

#### Step 1: Capture Sarvam Response
Add logging to tts_processor.py:
```python
audio_data = await response.read()
print(f"DEBUG: Sarvam response first 100 bytes: {audio_data[:100]}")
print(f"DEBUG: Response Content-Type: {response.content_type}")
print(f"DEBUG: Response headers: {dict(response.headers)}")
print(f"DEBUG: Total bytes: {len(audio_data)}")
```

#### Step 2: Verify DTMF Prompt Codec
Add logging to dtmf_prompts.py:
```python
audio_data = get_language_selection_audio()
fmt, rate, ch, depth = detect_audio_format(audio_data)
print(f"DEBUG: DTMF menu format: {fmt}, size: {len(audio_data)}")
print(f"DEBUG: First 50 bytes: {audio_data[:50].hex()}")
```

#### Step 3: Check Conversion Path
Add logging to media_service.py send_audio_response():
```python
print(f"DEBUG: Audio to send: {len(audio_data)} bytes")
print(f"DEBUG: Starts with RIFF: {audio_data.startswith(b'RIFF')}")
print(f"DEBUG: Divisible by 160: {len(audio_data) % 160 == 0}")
print(f"DEBUG: Detected format: {detect_audio_format(audio_data)[0]}")
```

## Hypotheses to Test

### Hypothesis 1: Sarvam returns base64-encoded audio
If `output_audio_codec: "wav"` doesn't work, Sarvam might:
- Return JSON with base64 field
- Example: `{"audio": "UklGRi4AAAB..."}`
- Our code would treat this as audio bytes and fail

**Test**: Check if audio_data contains `{` or base64 characters

### Hypothesis 2: Sarvam returns raw PCM, not WAV
If parameter is wrong or unsupported:
- Sarvam might return raw 16-bit PCM
- Our code would detect as "raw_pcm" - CORRECT behavior
- Then converts correctly - should work

**Test**: Check if audio_data starts with RIFF or other header

### Hypothesis 3: Sample rate mismatch
If Sarvam defaults to 8kHz despite our request:
- Input: 8000 Hz (no resampling needed)
- Our code converts 8→8 (no-op)
- Then encodes to µ-law correctly
- Should work

**Test**: Check actual WAV header framerate

### Hypothesis 4: DTMF menu not being regenerated
If initialization fails silently:
- Fallback beeps might be used instead
- Or menu might be empty/corrupted

**Test**: Check DTMF cache during initialization

### Hypothesis 5: Audio level issues
- Sarvam output might be very quiet
- Peak limiting might over-compress
- Resulting in inaudible or distorted audio

**Test**: Log RMS level before/after limiting

## Action Plan

1. **Enable detailed logging in:**
   - src/tts/tts_processor.py (Sarvam response format)
   - src/voice/dtmf_prompts.py (DTMF menu format detection)
   - src/services/media_service.py (send_audio_response codec path)

2. **Run test call and capture:**
   - Log output showing actual format detected
   - Verify codec conversion path
   - Check for errors

3. **Analyze results:**
   - If RIFF header present: codec detection working
   - If base64/JSON present: need different parsing
   - If raw PCM: verify resampling works

4. **Fix based on findings:**
   - If Sarvam format different: add format-specific handling
   - If codec path wrong: trace and correct
   - If audio level wrong: adjust limiting

## Expected Outcome

After implementing fixes:
- DTMF menu audio should be clear and intelligible
- No distortion, clipping, or blur
- Proper µ-law encoding for Asterisk
- Correct frame pacing at 20ms intervals

## Notes

The fundamental codec detection fix (removing broken all(0<=b<=0xFF) check) should have resolved most blurry audio issues. If still occurring:
- Either Sarvam format is different than expected
- Or there's a downstream issue in RTP transmission/reception
- Or audio level adjustment is needed

The fact that inbound audio works fine (470 frames in 9.4s) suggests:
- Asterisk ExternalMedia is working correctly
- UDP socket and RTP receiving are working
- Issue is specific to OUTBOUND (TTS) audio
- Likely in TTS output format or codec conversion
