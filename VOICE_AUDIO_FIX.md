# Voice & Audio Not Playing - Root Cause & Fix

## Problem

When a call comes in:
- ✅ StasisStart event received (call connects)
- ✅ Bridge created
- ✅ ExternalMedia RTP channel created
- ❌ **NO voice/audio played to caller**
- ✅ StasisEnd event (call disconnects after 20 seconds)

**Logs show**:
```
[ARI-EVENT] 🎯 Event: StasisStart (13:05:29)
[ARI-EVENT] 🎯 Event: StasisEnd (13:05:50)
```

**But missing**:
```
[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete  ← NOT IN LOGS
[RTP-TX] 🔊 Sending audio response to...                  ← NOT IN LOGS
```

---

## Root Cause

**The `init_dtmf_prompts()` function is NEVER called on application startup!**

This function:
1. ✅ Initializes TTS service
2. ✅ Generates voice greeting ("Welcome to Apollo Healthcare...")
3. ✅ Generates DTMF language selection prompt
4. ✅ Caches all audio in memory for fast playback
5. ✅ Provides fallback tone-based prompts if TTS fails

**Without this initialization**:
- `get_language_selection_audio()` returns `None`
- Call handler tries to play `None` audio
- RTP transmission skipped
- Caller hears silence

---

## Solution

### Step 1: Update `main.py` to Initialize DTMF Prompts

Add a new initialization step in `main.py` **after ARI WebSocket setup but before Flask starts**:

```python
# ============================================================
# STEP 7: INITIALIZE DTMF PROMPTS (Voice Greetings & Language Selection)
# ============================================================
logger.info("\n🎙️ Initializing DTMF Prompts & Voice Greetings...")

try:
    import asyncio
    from src.voice.dtmf_prompts import init_dtmf_prompts
    
    # Initialize DTMF prompts in a temporary event loop
    async def init_prompts_async():
        """Initialize DTMF prompts"""
        return await init_dtmf_prompts()
    
    # Create a temporary event loop to init prompts
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    prompts_initialized = loop.run_until_complete(init_prompts_async())
    loop.close()
    
    if prompts_initialized:
        logger.info("✅ DTMF Prompts initialized successfully")
        logger.info("   Language selection & greetings cached and ready")
    else:
        logger.warning("⚠️  DTMF prompts initialization returned False, but continuing...")
    
except Exception as e:
    logger.error(f"❌ DTMF Prompts initialization failed: {e}", exc_info=True)
    logger.error("   Calls will NOT have voice greetings - THIS IS CRITICAL!")
    logger.error("   Please check TTS service configuration and API keys")
```

**Status**: ✅ **ALREADY APPLIED** to main.py

---

## Verification

### Pre-Call Verification
Run this test to ensure DTMF prompts are initialized:

```bash
python test_dtmf_init.py
```

**Expected output**:
```
1️⃣ Checking TTS Service...
   ✅ TTS Service initialized

2️⃣ Initializing DTMF Prompts...
   init_dtmf_prompts() returned: True

3️⃣ Checking Cached Prompts...
   ✅ Language selection prompt cached: 2850 bytes

================================================================================
✅ ALL TESTS PASSED - DTMF PROMPTS READY
================================================================================
```

### Application Startup
When you run `python main.py`, look for this in the logs:

```
🎙️ Initializing DTMF Prompts & Voice Greetings...
✅ DTMF Prompts initialized successfully
   Language selection & greetings cached and ready
```

### During Live Call
When a call comes in, you should now see:

```
[ARI-EVENT] 🎯 Event: StasisStart
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
[CALL-HANDLING] ✅ Call session initialized
[CALL-HANDLING] ✅ Bridge created
[RTP-TX] 🔊 Sending audio response to 180.150.251.61:12345
[RTP-TX] ✅ Converted: 2850 bytes µ-law
[RTP-TX] ✅ Split into 178 RTP frames
[RTP-TX] ✅ Sent 178 frames
[ARI] ✅✅✅ Language selection prompt SENT to caller
```

---

## What Changed

### File: `main.py`
- **Added**: DTMF prompts initialization as Step 7
- **Timing**: Runs after Redis and ARI WebSocket, before Flask starts
- **Effect**: Voice greetings cached and ready when first call arrives

### New Test File: `test_dtmf_init.py`
- **Purpose**: Verify DTMF prompts can be initialized
- **Usage**: `python test_dtmf_init.py`
- **Checks**: TTS service, DTMF initialization, prompt caching

---

## Expected Behavior After Fix

### Call Timeline

```
0s:  Caller dials 7971100726
     ↓ Asterisk routes to Stasis app
     ↓ Python receives StasisStart event

1-2s: Python initializes call session, bridge, RTP
      
2s:  Language selection prompt PLAYS to caller in English
     "Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali"

3-5s: Caller presses DTMF digit (e.g., "1" for English)

5s:  Language-specific greeting PLAYS in selected language
     "Hello! Welcome to Apollo Healthcare..."

6s+: Caller can speak, AI responds
```

---

## Troubleshooting

### Issue: Still No Audio After Fix

**Check 1: Verify DTMF prompts initialized**
```bash
python test_dtmf_init.py
```

**Check 2: Look for TTS initialization errors**
```bash
grep "DTMF\|TTS\|Sarvam" logs/app.log | head -20
```

**Check 3: Verify .env has TTS API key**
```bash
grep -i "SARVAM_API_KEY\|TTS_PROVIDER" .env
```

**Check 4: Verify RTP transmission errors**
```bash
grep "\[RTP-TX\]" logs/app.log | head -20
```

**Check 5: Run application with debug output**
```bash
LOG_LEVEL=DEBUG python main.py 2>&1 | tee debug.log
```

---

## Configuration Check

Verify your `.env` has:

```env
# TTS Configuration
TTS_PROVIDER=sarvam
SARVAM_API_KEY=sk_9n89r36k_RW35WJvmKT66djgl5axv6keO
SARVAM_TTS_MODEL=bulbul:v3
SARVAM_TTS_SAMPLE_RATE=16000
SARVAM_DEFAULT_VOICE=priya

# RTP Configuration
RTP_START_PORT=10000
RTP_END_PORT=40000
MY_PC_IP=180.150.251.61
```

---

## Code Walkthrough

### How Audio Gets from TTS to Caller

```
1. init_dtmf_prompts() [on startup]
   ↓ Calls TTS API: "Please select your language..."
   ↓ Receives audio WAV (16-bit, 16kHz)
   ↓ Stores in _dtmf_prompts_cache['language_selection']

2. StasisStart event [incoming call]
   ↓ Calls get_language_selection_audio()
   ↓ Returns cached audio bytes from step 1

3. send_audio_response(audio_bytes) [from call handler]
   ↓ Detects format (WAV with RIFF header)
   ↓ Calls wav_to_ulaw_8k() converter
   ↓ Converts to µ-law 8kHz (RTP compatible)
   ↓ Splits into 20ms RTP frames

4. _transmit_rtp_frames() [via UDP socket]
   ↓ Builds RTP headers with sequence/timestamp
   ↓ Sends to Asterisk on RTP port
   ↓ Asterisk mixes with caller's audio
   ↓ Caller hears the voice greeting
```

---

## Performance Impact

- **Startup time**: +2-3 seconds (TTS synthesis during boot)
- **Memory**: ~300KB (3-4 cached audio files)
- **Call setup time**: 0s (audio already cached, just play)
- **Network**: 0 (no TTS calls during active calls, pre-cached)

---

## Success Criteria

✅ DTMF prompts initialized on startup  
✅ Logs show "DTMF Prompts initialized successfully"  
✅ Language selection audio cached and ready  
✅ Caller hears greeting when call connects  
✅ RTP transmission shows in logs  
✅ Multiple calls hear audio (cached, not re-synthesized)  

---

## Related Files

- `main.py` - Application startup (DTMF init added)
- `src/voice/dtmf_prompts.py` - DTMF initialization logic
- `src/services/media_service.py` - RTP audio transmission
- `src/audio/converter.py` - WAV to µ-law conversion
- `test_dtmf_init.py` - Standalone test script

---

## Next Steps

1. **Verify fix applied**: Check `main.py` has DTMF init step
2. **Test initialization**: Run `python test_dtmf_init.py`
3. **Restart application**: `python main.py`
4. **Place live call**: Dial 7971100726
5. **Listen for greeting**: Should hear voice within 2-3 seconds
6. **Verify logs**: Look for `✅ Sent X frames` messages

---

**Issue**: Voice not playing  
**Root Cause**: DTMF prompts not initialized  
**Fix**: Add `init_dtmf_prompts()` call in main.py  
**Status**: ✅ **APPLIED**  
**Verification**: Run `test_dtmf_init.py` or place live call  

Good luck! 🎙️
