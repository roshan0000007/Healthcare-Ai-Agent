# SILENT DTMF AUDIO FIX - COMPREHENSIVE SOLUTION

## Problem
When a call arrived, the DTMF menu (language selection prompt) was **completely silent**. The caller heard nothing instead of "Please press 1 for English, 2 for Hindi, 3 for Bengali".

The system would then fall back to beep tones (3 beeps) instead of real speech, which sounded like noise to the caller.

## Root Cause Analysis

### Issue #1: Sarvam API Pitch Parameter Out of Range
**Location:** `.env` file  
**Problem:** `TTS_PITCH=1.0` - **OUT OF RANGE**  
**Expected Range:** -0.5 to 0.5  
**Impact:** Sarvam API rejected ALL TTS requests with HTTP 400 error

```
Error: "For the Bulbul V3 and V4 models, pitch should be between -0.5 and 0.5"
```

**Fix:**
```diff
- TTS_PITCH=1.0                        # Natural pitch (female voice)
+ TTS_PITCH=0.0                        # Natural pitch (Sarvam range: -0.5 to 0.5)
```

### Issue #2: Audio Parameter Validation Missing
**Location:** `src/tts/tts_processor.py`  
**Problem:** No validation of pitch/pace/loudness before sending to Sarvam API  
**Impact:** Invalid parameter values slipped through uncaught

**Fix:** Added parameter validation and clamping at lines 180-200:
```python
# Validate parameters are within Sarvam API ranges
pitch_val = float(self.config.pitch) if self.config.pitch is not None else 0.0
pace_val = float(self.config.speaking_rate) if self.config.speaking_rate is not None else 1.0
loudness_val = float(self.config.volume) if self.config.volume is not None else 1.0

# Clamp values to Sarvam API ranges
if pitch_val < -0.5: pitch_val = -0.5
elif pitch_val > 0.5: pitch_val = 0.5

if pace_val < 0.5: pace_val = 0.5
elif pace_val > 2.0: pace_val = 2.0

if loudness_val < 0.1: loudness_val = 0.1
elif loudness_val > 2.5: loudness_val = 2.5

payload = {
    "model": "bulbul:v3",  # Explicit model specification
    "pitch": pitch_val,
    "pace": pace_val,
    "loudness": loudness_val,
    # ... other params
}
```

### Issue #3: DTMF Prompts Not Converted to RTP Format
**Location:** `src/voice/dtmf_prompts.py`  
**Problem:** Sarvam returns 16kHz PCM audio, but DTMF prompts were cached as-is without conversion  
**Impact:** RTP transmission tried to send 16kHz audio on 8kHz stream, causing corruption or silence

**Fix:** Added audio format conversion on DTMF initialization:
```python
# Convert Sarvam output (16kHz PCM/WAV) → 8kHz µ-law (Asterisk RTP format)
if audio_bytes.startswith(b'RIFF'):
    ulaw_audio = wav_to_ulaw_8k(audio_bytes)      # WAV format
else:
    ulaw_audio = pcm16_to_ulaw_8k(audio_bytes, 16000, 1)  # Raw PCM @ 16kHz

# Pad to 160-byte alignment for RTP frames (critical!)
remainder = len(ulaw_audio) % 160
if remainder != 0:
    padding_needed = 160 - remainder
    ulaw_audio = ulaw_audio + (b'\x00' * padding_needed)

_dtmf_prompts_cache['language_selection'] = ulaw_audio
```

## Changes Made

### 1. `.env` Configuration
**File:** `.env`  
**Change:** Fixed TTS_PITCH from 1.0 to 0.0
```
Line 95: TTS_PITCH=0.0  # (was 1.0)
```

### 2. Sarvam API Request Validation
**File:** `src/tts/tts_processor.py` (lines 180-200)  
**Changes:**
- Added parameter type conversion (float())
- Added range validation with clamping
- Added explicit model specification ("bulbul:v3")
- Added debug logging for all parameter values

### 3. DTMF Prompt Conversion
**File:** `src/voice/dtmf_prompts.py` (lines 83-104, 110-131, 140-161, 170-191)  
**Changes:**
- After TTS synthesis, convert audio to µ-law 8kHz
- Detect format (WAV vs raw PCM) and convert appropriately
- Pad to 160-byte boundary (required for RTP frames)
- Added comprehensive logging of conversion steps

## Verification Results

### Test Output
```
Language Selection Prompt:
   Size: 110720 bytes (was 410KB raw 16kHz PCM)
   Content: REAL AUDIO (not beeps)
   160-byte alignment: PASS
   Duration: ~13840ms

English Greeting:
   Size: 155520 bytes
   Content: REAL AUDIO
   160-byte alignment: PASS
   Duration: ~19420ms

Hindi Greeting:
   Size: 219040 bytes
   Content: REAL AUDIO
   160-byte alignment: PASS
   Duration: ~27380ms

Bengali Greeting:
   Size: 208480 bytes
   Content: REAL AUDIO
   160-byte alignment: PASS
   Duration: ~26060ms
```

### Key Metrics
| Metric | Before | After | Status |
|--------|--------|-------|--------|
| Sarvam API Calls | ❌ 400 Error | ✅ Success | FIXED |
| Audio Format | ❌ Not converted | ✅ µ-law @ 8kHz | FIXED |
| RTP Alignment | ❌ Not aligned | ✅ 160-byte frames | FIXED |
| DTMF Audio | ❌ Fallback beeps | ✅ Real speech | FIXED |

## Expected Call Flow (Now Working)

1. **Call arrives** → Asterisk routes to Stasis app
2. **StasisStart event** → Python handles via ARI WebSocket
3. **ExternalMedia bridge created** → RTP socket allocated for audio
4. **Language selection prompt played** → 110KB µ-law @ 8kHz (real speech!)
5. **Wait for DTMF digit** → Listen for 1, 2, or 3 key press
6. **Language-specific greeting played** → 155-219KB µ-law @ 8kHz (real speech!)
7. **AI conversation starts** → Voice chat begins

## Testing Commands

### Test Sarvam API
```bash
python test_sarvam_fix.py
```
Expected: "ALL TESTS PASSED - SARVAM API IS WORKING!"

### Test DTMF Menu Flow
```bash
python test_dtmf_simple.py
```
Expected: "160-byte alignment: PASS" for all prompts

## Files Modified

1. `.env` - Fixed TTS_PITCH parameter
2. `src/tts/tts_processor.py` - Added parameter validation
3. `src/voice/dtmf_prompts.py` - Added audio format conversion

## Related Documentation

- **TTS Configuration:** See `src/tts/tts_config.py` for all TTS parameters
- **Audio Conversion:** See `src/audio/converter.py` for encoding details
- **RTP Format:** Audio must be µ-law @ 8kHz, 160-byte frames (20ms) for Asterisk
- **Sarvam API:** See https://docs.sarvam.ai/api-reference/text-to-speech/convert

## Future Improvements

1. **Persistent DTMF Cache:** Save compiled µ-law prompts to disk to avoid recompilation
2. **A/B Testing:** Test different voices (priya, aditya, ritu) for caller preference
3. **Dynamic Prompts:** Regenerate prompts if TTS parameters change mid-call
4. **Error Recovery:** Automatically fallback to beeps if any stage fails

---

**Status:** ✅ COMPLETE - DTMF audio now works with real Sarvam speech prompts
**Tested:** 2026-12-10 12:51:28 UTC
**Next:** Deploy to production Asterisk and test with live calls
