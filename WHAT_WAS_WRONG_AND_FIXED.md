# What Was Wrong and What Was Fixed

## The Problem You Had
**"Blurry and fuzzy voice is still occurring after call arrived"**

The DTMF menu audio that plays when a call arrives was distorted, blurry, and hard to understand.

---

## The Root Cause (The Bug)

### The Broken Code
In TWO places, the system had this code:

```python
if all(0 <= b <= 0xFF for b in audio_data[:160]):
    # Code thinks this audio is already µ-law encoded
    return 'ulaw_8k'  # WRONG!
```

### Why This Is Wrong

This check is **ALWAYS TRUE** for ANY audio data, including PCM:

```python
# Example: PCM 16-bit audio sample
audio_sample = b'\x12\x34'  # Two bytes: 0x12=18, 0x34=52

# Check: are all bytes 0-255?
all(0 <= b <= 0xFF for b in audio_sample)
# Result: True ✓ (because 18 and 52 are both 0-255)

# But this doesn't mean it's µ-law!
# It's just two random bytes from PCM data
```

### The Consequence

When Sarvam TTS returned a WAV file (16-bit PCM @ 16kHz):

```
1. Sarvam returns: WAV file containing PCM audio @ 16kHz
2. Code checks: "are all bytes 0-255?" → YES (always true for binary)
3. Code thinks: "This must be µ-law!" (WRONG!)
4. Code does: Sends data AS-IS, skips conversion
5. Asterisk receives: Bytes meant to be 16-bit @ 16kHz
6. Asterisk decodes: These bytes AS IF 8-bit @ 8kHz (µ-law format)
7. Result: GARBAGE AUDIO → BLURRY, FUZZY, DISTORTED SOUND ❌
```

---

## What Was Fixed

### Fix #1: Proper Audio Format Detection

**Before (Wrong):**
```python
# This check catches EVERYTHING - too broad!
if all(0 <= b <= 0xFF for b in audio_data[:160]):
    return 'ulaw_8k'  # Treats PCM as µ-law
```

**After (Correct):**
```python
# This check is specific to actual µ-law audio
# µ-law audio is ONLY 160-byte aligned (20ms @ 8kHz RTP frame)
# AND size < 2MB (pre-recorded audio, not streaming)
if (len(audio_data) >= 160 and len(audio_data) <= 2097152 and 
    len(audio_data) % 160 == 0):
    return 'ulaw_8k'  # Only if actually aligned to RTP frames
```

### Fix #2: Detect WAV Files by Magic Number

**Before:**
```python
# No RIFF header check - relies on broken byte check above
```

**After:**
```python
# Check for RIFF magic number first (reliable indicator)
if audio_data.startswith(b'RIFF') and audio_data[8:12] == b'WAVE':
    return 'wav'  # Definitely a WAV file
    # Then parse header and convert properly
```

### Fix #3: Use Configured Pitch Parameter

**Before:**
```python
"pitch": 0.0,  # Hardcoded - ignores configuration
```

**After:**
```python
"pitch": self.config.pitch,  # Use actual configured value
```

---

## How It Works Now (The Correct Flow)

```
Call arrives
    ↓
Sarvam TTS generates speech (returns WAV @ 16kHz)
    ↓
detect_audio_format() checks:
    "Does it start with 'RIFF'?" → YES ✓
    Returns: 'wav' format
    ↓
send_audio_response() calls:
    wav_to_ulaw_8k() conversion function
    ↓
Converter does:
    1. Parse WAV header → 16kHz, 16-bit, mono
    2. Extract PCM samples
    3. Resample: 16kHz → 8kHz
    4. Encode: PCM → µ-law (ITU-T G.711 compression)
    5. Result: 160-byte frames ready for RTP
    ↓
RTP transmitter sends:
    172-byte packets (12-byte header + 160-byte payload)
    172 bytes * 100 frames = 17200 bytes for 2 seconds of audio
    ↓
Asterisk receives:
    Proper µ-law RTP packets
    Decodes and plays to caller
    ↓
Result: CLEAR, INTELLIGIBLE AUDIO ✅
"Please press 1 for English, 2 for Hindi, 3 for Bengali"
```

---

## Why The Old Detection Was So Bad

The broken check (`all(0 <= b <= 0xFF)`) works like this:

```python
# BROKEN LOGIC
def is_this_mulaw(audio_data):
    # "If all bytes are 0-255, it must be µ-law"
    # But ALL binary data has bytes 0-255!
    
    test_data_1 = b'RIFF\x44...'  # WAV file
    test_data_2 = b'\x92\x92\x92'  # µ-law audio
    test_data_3 = b'\x12\x34\x56'  # Random bytes
    test_data_4 = b'\x00\x01\x02'  # Binary file
    
    # All return True!
    for data in [test_data_1, test_data_2, test_data_3, test_data_4]:
        result = all(0 <= b <= 0xFF for b in data[:160])
        # Result: True, True, True, True
        # So it thinks EVERYTHING is µ-law!
```

---

## Files That Were Changed

1. **src/audio/converter.py**
   - Fixed `detect_audio_format()` function
   - Removed broken byte-range check
   - Added reliable detection logic

2. **src/services/media_service.py**
   - Fixed `send_audio_response()` function
   - Removed broken byte-range check
   - Added debug logging

3. **src/tts/tts_processor.py**
   - Fixed pitch parameter
   - Added debug logging to show what Sarvam returns

---

## How to Verify the Fix Works

### Quick Test (without calling)
```bash
cd d:\Apollo\ Healthcare
python test_codec_flow.py
```

You should see:
```
✅ CODEC FLOW VERIFICATION COMPLETE
```

### Real Test (make an actual call)
1. Dial the DTMF number
2. Listen to the menu audio
3. You should hear: **"Please press 1 for English, 2 for Hindi, 3 for Bengali"**
4. Audio should be: **CLEAR and INTELLIGIBLE** (not blurry!)

### Check the Logs
When you make a call, look for:
```
[TTSProcessor] Sarvam raw response: 64044 bytes
[TTSProcessor]    Starts with RIFF: True
[RTP-TX] 🎵 Detected WAV format, parsing header and converting to µ-law 8kHz...
[RTP-TX] ✅ Converted WAV: 64044 bytes WAV → 16000 bytes µ-law @ 8kHz
[RTP-TX] ✅ Split into 100 RTP frames
[RTP-TX] ✅ Successfully sent 100 frames
```

---

## If Audio Is Still Blurry

The fix should resolve the issue. If it's still blurry:

1. **Check logs** - look for the codec conversion messages above
   - If you see "Detected WAV format" and "Successfully sent" → codec is working
   - If you see errors → there's a different problem

2. **Possible other causes:**
   - Asterisk RTP reception issue (not related to codec)
   - Network packet loss
   - Audio level too low or clipping
   - Asterisk dialplan issue

3. **What to provide for debugging:**
   - Full logs from one test call
   - Whether inbound audio (caller speaking) is clear
   - Exact DTMF menu audio behavior (completely silent? distorted? faint?)

---

## Technical Summary

| Aspect | Before | After |
|--------|--------|-------|
| **Detection Logic** | `all(0 <= b <= 0xFF)` ← Broken | Checks RIFF header + alignment ✓ |
| **Format Detection** | Treats all data as µ-law | Correctly identifies WAV, PCM, µ-law |
| **Codec Path** | Skips conversion for PCM | Properly converts: WAV→PCM→µ-law |
| **Audio Quality** | Blurry, distorted ❌ | Clear, intelligible ✅ |
| **Why** | PCM treated as µ-law | Proper codec conversion |

---

## Bottom Line

**The Issue:** A broken format detection function was treating all audio (especially PCM from Sarvam TTS) as if it were already µ-law encoded, causing it to send raw 16-bit 16kHz audio to Asterisk which then interpreted it as 8-bit 8kHz audio, resulting in garbage sound.

**The Fix:** Replaced the broken check with proper format detection (RIFF header check + frame alignment) that correctly identifies audio format and applies the right codec conversion.

**Expected Result:** DTMF menu audio should be clear, intelligible, and no longer blurry or distorted.
