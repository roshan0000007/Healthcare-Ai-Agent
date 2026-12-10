# DIAGNOSIS: Silent Audio on DTMF Menu

## Symptom
- RTP transmission shows success: "✅ Transmission complete: 60/60 frames sent"
- Caller hears NOTHING (complete silence)
- Audio size: 9600 bytes exactly
- First byte: 0xff (silence in µ-law)

## Analysis

### Audio Size Calculation
- 9600 bytes µ-law @ 8kHz
- 1 byte = 1 sample @ 8kHz
- 9600 bytes = 9600 samples
- 9600 samples ÷ 8000 samples/sec = 1.2 seconds

**This is 1.2 seconds of PURE SILENCE**, not actual speech!

### Hex Pattern
```
ffb3a49c989696979b9fabc53e2a1f1a171616191d2637dbafa39c989696989ba1adcd3a281e19171617191e283acdada19b
```

The first byte `ff` is µ-law silence. The subsequent bytes look random, suggesting:
1. Either corrupted audio data
2. Or uninitialized/empty memory

### Comparison to Normal Audio
Normal µ-law audio encoding "Please press 1..." should have:
- Variety of byte values (not all 0xff)
- Recognizable patterns of consonants/vowels
- Lower values mixed with higher values

What we're seeing:
- Mostly 0x9x range (mid values)
- Some 0xff (silence)
- Random-looking distribution

**Conclusion: The audio being cached is NOT valid Sarvam TTS output. It's corrupted or empty.**

## Root Causes

### Possibility 1: Sarvam TTS Failing Silently
If `convert_response_to_speech` is failing:
- The `success` check might be false
- Fallback `_generate_tone_prompt()` is called
- But maybe it's returning silence instead of beeps

**Check**: DTMF initialization logs should show if TTS failed

### Possibility 2: Sarvam Returning Wrong Format
If Sarvam API changed:
- Might return JSON: `{"audio": "base64..."}`
- Might return base64-encoded data instead of raw bytes
- Might return error response

**Check**: First 100 bytes should show RIFF, {, or base64 characters

### Possibility 3: Audio Data Getting Corrupted During Conversion
If wav_to_ulaw_8k is being called:
- Corrupted WAV header could cause issues
- Resampling could fail silently
- Result could be garbage or silence

**Check**: Logs should show codec conversion attempt

### Possibility 4: Fallback Beeps Failing
If TTS fails and fallback beeps are generated:
- `generate_ulaw_tone()` might be failing
- Fallback generates silence bytes
- 1.2 seconds of silence would be: 1.2 * 8000 = 9600 bytes!

**This is the most likely cause!**

## Critical Questions

1. **Is Sarvam TTS being called successfully?**
   - Logs should show: "[TTSProcessor] Calling Sarvam API"
   - Response should show: "RIFF" header

2. **Is the fallback being triggered?**
   - Logs should show: "⚠️ Failed to generate language selection prompt"
   - Or: "⚠️ Error generating language selection"

3. **Are fallback beeps working?**
   - If fallback: logs should show "Generated DTMF prompt"
   - Should generate ~1500ms of audio (3 * (200ms + 300ms) = 1500ms)
   - That's 1500 * 8 = 12000 bytes, NOT 9600 bytes!

## The 9600 Byte Mystery

9600 bytes is very specific:
- 1.2 seconds of audio (9600 samples @ 8kHz)
- 60 RTP frames (9600 ÷ 160 = 60)
- Exactly divisible by 160 (perfect RTP alignment)

**This suggests the audio WAS intentionally generated to be exactly 60 frames of silence!**

Could be:
1. Explicit silence generation code returning 9600 bytes
2. TTS returning 9600 bytes of junk data
3. Buffer pre-allocation of 9600 bytes that wasn't filled with real audio

## Solutions to Test

### Test 1: Check DTMF Initialization Logs
Look for during app startup:
```
[DTMFPrompts] Initializing DTMF prompts...
[TTSProcessor] Sarvam raw response: ... bytes
[DTMFPrompts] ✅ Language selection prompt generated: ... bytes
```

If you see:
```
[DTMFPrompts] ⚠️ Failed to generate language selection prompt - using fallback
[DTMFPrompts] Generated DTMF prompt 'lang_select': ... bytes
```

Then fallback beeps are being used instead of real Sarvam audio.

### Test 2: Check What Fallback Is Returning
The fallback code should return beep tones, but if `generate_ulaw_tone()` fails, it returns:
```python
bytes([0x7F] * (8000 * 2))  # 16000 bytes of silence
```

But we're seeing 9600 bytes... where does that come from?

### Test 3: Verify Sarvam API Call
Add logging to see Sarvam response:
- Status code (should be 200)
- Content-Type (should be application/octet-stream or audio/wav)
- First 100 bytes (should start with RIFF for WAV)

### Test 4: Check Audio Conversion
If Sarvam is working, logs should show:
```
[RTP-TX] 🎵 Detected WAV format, parsing header and converting to µ-law 8kHz...
[RTP-TX] ✅ Converted WAV: ... bytes WAV → ... bytes µ-law
```

If this doesn't appear, the audio is being detected as pre-encoded µ-law (already silence).

## Immediate Action Items

1. **Enable detailed logging** in dtmf_prompts.py during initialization
2. **Check app startup logs** for DTMF prompt generation
3. **Verify Sarvam API** is returning WAV format with actual audio
4. **Test fallback beep generation** to ensure it works
5. **Verify audio data** is being cached correctly

## Expected Log Output (Good Case)

```
[DTMFPrompts] Initializing DTMF prompts...
[TTSProcessor] 🔍 Sarvam raw response: 64044 bytes
[TTSProcessor]    First 100 bytes (hex): 52494646... (RIFF header)
[TTSProcessor]    Starts with RIFF: True
[DTMFPrompts] ✅ Language selection prompt generated: 64044 bytes
[DTMFPrompts]    First 50 bytes (hex): 52494646... (RIFF)
[DTMFPrompts]    Format: WAV (needs conversion)
```

## Expected Log Output (Bad Case - Fallback)

```
[DTMFPrompts] Initializing DTMF prompts...
[TTSProcessor] ❌ Sarvam error: ... (timeout, 503, etc.)
[DTMFPrompts] ⚠️ Failed to generate language selection prompt - using fallback
[DTMFPrompts] Generated DTMF prompt 'lang_select': 12000 bytes µ-law @ 8kHz
```

**If you see the bad case, the issue is Sarvam API failure, not codec detection!**
