# SILENT AUDIO FIX - Critical Issue Found

## Current Status: ❌ SILENT AUDIO ON CALLER END

The logs show successful RTP transmission (60 frames sent), but the caller hears **complete silence (0xff bytes)** instead of the DTMF menu prompt.

## Root Cause Found

### The 9600 Byte Mystery Solved
The DTMF menu audio is exactly **9600 bytes of pure silence** (0xff in µ-law):
- 9600 bytes ÷ 160 bytes/frame = 60 RTP frames ✓ (correct)
- 9600 bytes ÷ 8 samples/byte = 1200 samples
- 1200 samples ÷ 8000 Hz = 1.2 seconds ← **THIS IS SILENCE, NOT SPEECH!**

The first byte being `0xff` (µ-law silence marker) confirms the audio is SILENT.

## Why This Is Happening

The DTMF prompts are either:
1. **Sarvam TTS returning garbage/empty audio** - audio being sent is whatever Sarvam returned
2. **Fallback beeps not working** - `_generate_tone_prompt()` failing and returning silence
3. **Audio corruption** - data getting corrupted during WAV→µ-law conversion

## What We Know from Logs

✅ **Working correctly:**
- RTP socket initialized: `✅ UDP socket bound on 0.0.0.0:10000`
- Asterisk endpoint discovered: `✅ Learned Asterisk RTP address: 180.150.251.61:17648`
- RTP transmission: `✅ Transmission complete: 60/60 frames sent`
- Channels in bridge: Both caller and external channels added

❌ **Not working:**
- Audio content: 9600 bytes of pure silence (0xff)
- Caller hearing: Nothing
- Codec detection: Correctly detects as "pre-encoded µ-law" (because it's 160-byte aligned)

## The Real Problem

**The DTMF menu audio is SILENT, not BLURRY**

This is a **different issue** than the codec misdetection we fixed earlier. The codec handling is working correctly - the problem is the **audio being cached/sent is EMPTY or GARBAGE**.

## Solution

Need to determine:
1. **Is Sarvam TTS being called successfully?**
2. **Is Sarvam returning valid WAV audio?**
3. **Is the fallback tone generation working?**

### Action: Check App Startup Logs

When the application starts, look for DTMF prompt initialization. With the new detailed logging added, you should see:

**If TTS works (good case):**
```
[TTSProcessor] 🔍 Sarvam raw response: XXXXX bytes
[TTSProcessor]    First 100 bytes (hex): 52494646... ← Should start with "RIFF"
[TTSProcessor]    Starts with RIFF: True ← Should be True
[DTMFPrompts] ✅ Language selection prompt generated: XXXXX bytes
[DTMFPrompts]    Format: WAV (needs conversion) ← Should say "WAV"
```

**If TTS fails (bad case - fallback):**
```
[TTSProcessor] ❌ Sarvam error: ... ← Some error message
[DTMFPrompts] ⚠️ Failed to generate language selection prompt - using fallback
[DTMFPrompts] Generated DTMF prompt 'lang_select': XXXXX bytes ← Should be ~12000 for 1.5s beeps
```

### Next Steps

1. **Restart the application**
2. **Watch for DTMF initialization logs at startup**
3. **Look for the "🔍 Sarvam raw response" line**
4. **Report what you see:**
   - Does Sarvam return RIFF header or something else?
   - Does it succeed or fail?
   - How many bytes?

## Why The Codec Fix Didn't Solve This

The codec fix was for **DISTORTED/BLURRY audio** (wrong sample rate being decoded).  
This issue is **SILENT audio** (empty/garbage audio being sent).

These are two different problems:
- **Codec misdetection** → Blurry audio (symptom: "speech sounds like robots/aliens")
- **Empty TTS output** → Silent audio (symptom: "complete silence")

## Files Modified for Diagnostics

- `src/tts/tts_processor.py` - Added detailed logging of Sarvam response
- `src/voice/dtmf_prompts.py` - Added detailed logging of DTMF audio format
- `src/services/media_service.py` - Already has debug logging

## The Fix Process

1. **Identify the problem** (TTS failure? Audio corruption? etc.)
2. **Fix the root cause** (Sarvam API issue? Fallback failure? etc.)
3. **Test with real call**
4. **Verify caller hears clear audio**

## Critical Note

The 9600 bytes of 0xff is **deliberate silence**, not random garbage. This suggests:
- Either `_generate_fallback_prompts()` is returning silence
- Or a 9600-byte buffer was pre-allocated but never filled with real audio
- Or Sarvam is returning an empty response

**We need the app startup logs to see what's happening during DTMF prompt initialization.**

---

## How to Get the Logs

1. Stop the application
2. Clear any existing logs
3. Start the application fresh
4. Wait for startup to complete
5. Look for lines starting with `[TTSProcessor]` and `[DTMFPrompts]`
6. Share those lines to diagnose the problem

The new logging should clearly show what Sarvam is returning and what format the audio is in.
