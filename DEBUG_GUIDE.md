# Healthcare Voice Agent - DEBUG GUIDE

## Root Cause Analysis: VAD Confidence 0.00 & No Conversation Flow

### The Problem
Previous logs showed:
```
[STTProcessor] ⚠️ No speech detected @ 8000Hz (confidence: 0.00)
[STTProcessor] ✅ Sarvam transcription: '' (Confidence: 0.00)
```

This repeated every 100-150ms, suggesting:
- Small 1600-byte audio chunks being processed independently
- VAD consistently returning 0.00 confidence 
- Caller speech not being detected

### Root Cause: Audio Input Gating
The actual issue was **audio frames were being dropped** before reaching STT:

```
// In media_service.py:280-283
if audio_session.audio_input_gated:
    logger.debug(f"[RTP-RX] ⏳ Frame gated - waiting for language selection")
    return  # ❌ FRAME DROPPED
```

**Timeline of the problem:**
1. Call starts → audio_input_gated = True (audio input BLOCKED)
2. Greeting is played via ReceptionistFlow._synthesize_and_send()
3. After TTS complete, ReceptionistFlow calls unlock_audio_input()
4. BUT: ConversationOrchestrator started before this unblock happened
5. ConversationOrchestrator._wait_for_complete_utterance() found NO frames in buffer
6. Audio buffer remained empty, so VAD never got real audio = 0.00 confidence

### The Fix

**Location:** `src/handlers/conversation_orchestrator.py` (lines 51-62)

```python
# 🔥 CRITICAL FIX: Ensure audio input is unblocked after greeting
await asyncio.sleep(0.5)  # Small delay to ensure greeting TTS completed
audio_session = await get_audio_session(call_id)
if audio_session and audio_session.audio_input_gated:
    logger.warning(f"[ConvOrch] ⚠️ Audio input still GATED after greeting!")
    audio_session.unlock_audio_input()  # Force unblock
    logger.info(f"[ConvOrch] ✅ Audio input now UNBLOCKED")
```

This ensures:
1. After greeting finishes playing
2. Audio input is explicitly unblocked
3. RTP frames are no longer dropped
4. STT receives complete audio instead of silence

### Enhanced Logging Added

#### In ConversationOrchestrator._wait_for_complete_utterance():
```
Poll counts: logs every 500ms with frame counts and durations
✅ Audio detected! message when first frames arrive
✅ Utterance complete: logs speech duration, silence duration, byte count
⚠️ No audio received during entire listening window: indicates deeper issue
```

#### In media_service.py:
```
Updated log message to clarify: "waiting for greeting to complete" 
instead of "waiting for language selection via DTMF"
```

---

## Flow Verification Checklist

### Before Caller Speaks
- [ ] Greeting plays (ReceptionistFlow._play_greeting_sequence)
- [ ] _synthesize_and_send gates audio during TTS (line 324-326)
- [ ] _synthesize_and_send unlocks audio after TTS (line 377-378)
- [ ] ConversationOrchestrator detects audio_input_gated is now False (line 56-62)

### When Caller Speaks
- [ ] RTP frames arrive at media_service._queue_incoming_frame()
- [ ] audio_input_gated check passes (now False)
- [ ] Frames queued to stt_manager.add_audio_frame()
- [ ] stt_session.audio_buffer accumulates frames
- [ ] _wait_for_complete_utterance() detects frames (frame_count > 0)

### Audio to Transcription
- [ ] Silence timeout triggers (800ms)
- [ ] Complete utterance retrieved from buffer
- [ ] STT processes buffer with VAD enabled
- [ ] VAD confidence > 0.1 (now detects speech)
- [ ] Transcription returns non-empty text

### LLM & TTS Response
- [ ] ConversationOrchestrator processes transcription through ReceptionistFlow
- [ ] LLM generates contextual response
- [ ] Response sent through TTS (audio gated again)
- [ ] TTS complete, audio unblocked
- [ ] Loop continues to next turn

---

## Diagnostic Commands

### Check Audio Session State
```python
from src.voice.audio_session import get_audio_session
import asyncio

async def check_state(call_id):
    session = await get_audio_session(call_id)
    if session:
        print(f"audio_input_gated: {session.audio_input_gated}")
        print(f"language_locked: {session.language_locked}")
        print(f"language: {session.language}")
```

### Check STT Session Audio Buffer
```python
from src.stt import get_stt_manager

stt_mgr = get_stt_manager()
session = stt_mgr.get_session(call_id)
if session:
    print(f"frames: {session.audio_buffer.get_frame_count()}")
    print(f"duration_ms: {session.audio_buffer.get_total_duration_ms(8000)}")
    print(f"total_bytes: {session.audio_buffer.total_bytes_written}")
```

### Monitor Logs During Call
```bash
# Watch conversation orchestrator flow
grep "\[ConvOrch\]" logs.txt

# Watch audio input gating
grep "audio_input_gated" logs.txt

# Watch STT processing
grep "\[STTProcessor\]" logs.txt | grep -v "DEBUG"

# Watch VAD confidence
grep "VAD" logs.txt
```

---

## Expected Log Sequence (Working Flow)

```
[CallHandler] 🎙️ Starting stasis application handling
[ReceptionistFlow] 🎙️ Starting greeting sequence...
[ReceptionistFlow] 🎙️ Synthesizing greeting (listening will be paused)...
[ReceptionistFlow] 🔇 Listening PAUSED - gating audio input during TTS
[ReceptionistFlow] ⏸️ Listening pause (greeting): 0.5s for customer acknowledgment
[ReceptionistFlow] 🔊 Listening RESUMED - audio input unblocked
[ConvOrch] 🎙️ Starting conversation orchestrator
[ConvOrch] 📢 Greeting completed
[ConvOrch] ✅ Audio input confirmed UNBLOCKED after greeting
[ConvOrch] ============ TURN 1 ============
[ConvOrch] 🎤 LISTENING for caller speech...
[ConvOrch] ✅ Audio detected! (45 frames, 2240ms)
[ConvOrch] ✅ Utterance complete: 2240ms speech, 850ms silence, 7200 bytes
[ConvOrch] 📝 Transcribing utterance...
[STTProcessor] 🎙️ Noise cancellation for buffer @ 8kHz:
[STTProcessor] ├─ Has Speech: true
[STTProcessor] ├─ VAD Confidence: 0.75
[STTProcessor] ✅ Sarvam transcription: 'I need to book a blood test' (Confidence: 0.85)
[ConvOrch] ✅ Transcribed: 'I need to book a blood test'
[ConvOrch] 🤖 Processing through LLM...
[ConvOrch] ✅ LLM Response: 'Sure! I can help you with that...'
[ConvOrch] 🎵 Playing response...
[ReceptionistFlow] 🔇 Listening PAUSED - gating audio input during TTS
[ReceptionistFlow] ✅ Audio sent: 24000 bytes
[ReceptionistFlow] 🔊 Listening RESUMED - audio input unblocked
[ConvOrch] ✅ Playback complete
[ConvOrch] ============ TURN 2 ============
```

---

## If Still Not Working

### Scenario 1: "Audio Detected but Confidence Still 0.00"
- Check: Is audio actually reaching VAD or just silence/noise?
- Solution: Lower VAD thresholds in noise_cancellation.py:364
  ```python
  # Current (more lenient):
  is_speech = (energy > 0.0001) or (zcr > 0.025)
  confidence_threshold = 0.1  # 10% of frames with speech
  
  # Can lower further:
  is_speech = (energy > 0.00001) or (zcr > 0.01)
  confidence_threshold = 0.05  # 5% of frames
  ```

### Scenario 2: "No Audio Reaching Buffer"
- Check: Are frames actually being queued?
  - Add log to media_service._queue_incoming_frame() line 288-293
  - Verify stt_manager is not None
  - Verify add_audio_frame returns True
- Check: Is audio_input_gated properly unblocked?
  - Add log in receptionist_flow.py line 377
  - Confirm unlock_audio_input() is called

### Scenario 3: "Orchestrator Never Starts"
- Check: Is conversation_orchestrator imported successfully?
- Check: Does start_conversation_orchestrator get called?
  - Look for "[ConvOrch] 🎙️ Starting conversation orchestrator" in logs
- Check: Does receptionist.start_conversation() complete?

### Scenario 4: "Audio Detected but _wait_for_complete_utterance Returns None"
- Symptoms: "Call ended or timeout during listening" log
- Check: Are frames accumulating (frame_count > 0)?
- Check: Is silence timeout being calculated correctly?
  - Expected: 300ms of speech + 800ms silence = end utterance
  - If not: add more debug logs to _wait_for_complete_utterance

---

## Configuration Tweaks

### Listening Thresholds
File: `src/handlers/conversation_orchestrator.py` lines 65-67

```python
MIN_SPEECH_MS = 300           # Minimum speech duration before silence detected
SILENCE_TIMEOUT_MS = 800      # Silence duration = end of utterance
MAX_UTTERANCE_MS = 30000      # 30 second max utterance
```

For shorter/longer listening windows, adjust these values.

### VAD Thresholds
File: `src/stt/noise_cancellation.py` lines 290-295

```python
def __init__(self, 
    frame_size: int = 512,           # FFT frame size
    energy_threshold: float = 0.0001, # Energy threshold (lower = more sensitive)
    zcr_threshold: float = 0.05):     # Zero crossing rate threshold
```

Lower values = more sensitive to quiet speech, but higher false positives.

### TTS Playback Pause
File: `src/voice/receptionist_flow.py` lines 126-128

```python
self.timings = {
    'greeting_to_opening': 0.5,  # Pause after greeting
    'between_prompts': 0.3,       # Pause between prompts
    'thinking_pause': 0.2,        # Pause before listening resumes
    'listening_window_ms': 15000,  # Max listening duration
}
```

---

## Success Indicators

When flow is working correctly, you should see:

1. ✅ Greeting plays to caller
2. ✅ Audio input gated during TTS, unblocked after
3. ✅ Caller speaks → frames accumulate in buffer
4. ✅ Silence detected → utterance extracted
5. ✅ STT processes → VAD confidence > 0.1
6. ✅ Transcription non-empty
7. ✅ LLM generates response
8. ✅ TTS plays response  
9. ✅ Loop continues to Turn 2

If you see logs for steps 1-9, the entire conversation flow is working end-to-end.

