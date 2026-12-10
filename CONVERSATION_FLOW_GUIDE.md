# Conversation Flow Guide - Complete End-to-End

This guide explains how the entire conversation flow works, from call initiation to multi-turn interactions.

---

## High-Level Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CALL INITIATED                               │
├─────────────────────────────────────────────────────────────────────┤
│ 1. ARI StasisStart event                                            │
│ 2. CallHandler.on_call_start() invoked                              │
│ 3. Create: AudioSession, STT session, TTS session, Media session    │
│ 4. audio_input_gated = True (block incoming audio)                  │
└──────────────────┬──────────────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      PLAY GREETING                                  │
├─────────────────────────────────────────────────────────────────────┤
│ ReceptionistFlow.start_conversation()                               │
│   └─ _play_greeting_sequence()                                      │
│       ├─ _synthesize_and_send(greeting)                             │
│       │   ├─ [PAUSE LISTENING] gate_audio_input() (gated = True)   │
│       │   ├─ [PLAY] TTS audio sent to caller                        │
│       │   ├─ [WAIT] wait for TTS to finish + pause                  │
│       │   └─ [RESUME] unlock_audio_input() (gated = False) ✅       │
│       └─ _synthesize_and_send(opening_prompt)                       │
│           └─ [Same pause/resume cycle]                              │
│                                                                      │
│ ✅ Audio input is NOW UNBLOCKED and ready for caller speech         │
└──────────────────┬──────────────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────────────┐
│          START CONVERSATION ORCHESTRATOR (Background)               │
├─────────────────────────────────────────────────────────────────────┤
│ ConversationOrchestrator.start_conversation_orchestrator()          │
│   1. Create TTS session                                             │
│   2. Play greeting (above)                                          │
│   3. ⚠️ [FIX] Verify audio_input_gated is now False                │
│   4. ✅ Audio input confirmed unblocked                             │
│   5. Enter main conversation loop (TURN 1...)                       │
└──────────────────┬──────────────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────────────┐
│              ========== MAIN CONVERSATION LOOP ==========            │
│                                                                      │
│ ┌──────────────────────────────────────────────────────────────┐   │
│ │                     TURN N CYCLE                             │   │
│ ├──────────────────────────────────────────────────────────────┤   │
│ │                                                              │   │
│ │ ┌───────────────────────────────────────────────────────┐   │   │
│ │ │ PHASE 1: LISTEN & COLLECT AUDIO                      │   │   │
│ │ ├───────────────────────────────────────────────────────┤   │   │
│ │ │ _wait_for_complete_utterance()                        │   │   │
│ │ │   • audio_input_gated = False (allow frames)          │   │   │
│ │ │   • RTP frames arrive from caller → queued to STT     │   │   │
│ │ │   • stt_session.audio_buffer accumulates frames       │   │   │
│ │ │   • Poll every 50ms:                                  │   │   │
│ │ │     - frame_count increases as audio arrives          │   │   │
│ │ │     - duration_ms increases                           │   │   │
│ │ │   • Silence detected (800ms) → end of utterance       │   │   │
│ │ │   • Extract complete utterance bytes                  │   │   │
│ │ │   • Clear buffer for next turn                        │   │   │
│ │ │   RESULT: bytes of complete utterance                 │   │   │
│ │ └─────────────────────┬─────────────────────────────────┘   │   │
│ │                       ▼                                      │   │
│ │ ┌───────────────────────────────────────────────────────┐   │   │
│ │ │ PHASE 2: TRANSCRIBE (STT)                             │   │   │
│ │ ├───────────────────────────────────────────────────────┤   │   │
│ │ │ _transcribe_utterance()                               │   │   │
│ │ │   • Create AudioBuffer from utterance bytes           │   │   │
│ │ │   • Pass to STT processor                             │   │   │
│ │ │   • stt_processor.process_buffer()                    │   │   │
│ │ │     - Apply noise cancellation                        │   │   │
│ │ │     - Noise gate (remove very quiet audio)            │   │   │
│ │ │     - Spectral subtraction (remove noise)             │   │   │
│ │ │     - VAD (voice activity detection)                  │   │   │
│ │ │       ✅ Has Speech: true                             │   │   │
│ │ │       ✅ VAD Confidence: 0.75 (not 0.00!)             │   │   │
│ │ │   • Send to Sarvam STT API                            │   │   │
│ │ │   RESULT: transcription text with confidence score    │   │   │
│ │ └─────────────────────┬─────────────────────────────────┘   │   │
│ │                       ▼                                      │   │
│ │ ┌───────────────────────────────────────────────────────┐   │   │
│ │ │ PHASE 3: PROCESS THROUGH LLM                          │   │   │
│ │ ├───────────────────────────────────────────────────────┤   │   │
│ │ │ receptionist.process_customer_response()              │   │   │
│ │ │   • Pass transcription to ConversationManager (LLM)   │   │   │
│ │ │   • Include conversation history for context          │   │   │
│ │ │   • LLM generates contextual response                 │   │   │
│ │ │   • Track conversation history                        │   │   │
│ │ │   RESULT: response text to send back to caller        │   │   │
│ │ └─────────────────────┬─────────────────────────────────┘   │   │
│ │                       ▼                                      │   │
│ │ ┌───────────────────────────────────────────────────────┐   │   │
│ │ │ PHASE 4: SYNTHESIZE & PLAY (TTS)                      │   │   │
│ │ ├───────────────────────────────────────────────────────┤   │   │
│ │ │ _synthesize_and_send(response)                        │   │   │
│ │ │   • [PAUSE] gate_audio_input() (gated = True)         │   │   │
│ │ │   • Generate or fetch cached TTS audio                │   │   │
│ │ │   • Send RTP audio to caller                          │   │   │
│ │ │   • Wait for TTS completion + pause                   │   │   │
│ │ │   • [RESUME] unlock_audio_input() (gated = False)     │   │   │
│ │ │   RESULT: response heard by caller, ready for speech  │   │   │
│ │ └─────────────────────┬─────────────────────────────────┘   │   │
│ │                       ▼                                      │   │
│ │             ┌─────────────────────┐                         │   │
│ │             │ TURN N+1 (loop)     │◄─ Repeat to Turn N+1    │   │
│ │             └─────────────────────┘                         │   │
│ │                                                              │   │
│ └──────────────────────────────────────────────────────────────┘   │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
                   │
                   │ (until hangup or error)
                   ▼
        CALL ENDS (hangup, error, timeout)
```

---

## Detailed Component Interactions

### 1. LISTEN Phase: Frame Reception to Buffer

```
Caller speaks
    ↓
Asterisk RTP receives audio (µ-law @ 8kHz)
    ↓
ExternalMedia channel extracts RTP frames (320 bytes = 20ms)
    ↓
media_service.incoming_rtp_data received
    ↓
_decode_rtp_frame() converts µ-law to PCM 16-bit
    ↓
_queue_incoming_frame()
    ├─ Check: is audio_input_gated?
    │  ├─ True (during TTS): Drop frame ❌
    │  └─ False (after TTS): Queue frame ✅
    ↓
stt_manager.add_audio_frame(call_id, pcm_frame)
    ├─ Get STT session for this call
    ├─ Check session.audio_buffer exists
    ↓
session.audio_buffer.add_frame(audio_data)
    ├─ Store in circular buffer
    ├─ Increment frame counter
    ├─ Update total_bytes_written
    ↓
Frame accumulates in buffer (ready for STT)

[This repeats every 20ms for duration of caller speech]
```

### 2. TRANSCRIBE Phase: VAD & STT Processing

```
ConversationOrchestrator._wait_for_complete_utterance()
    ├─ Poll every 50ms
    ├─ frame_count = audio_buffer.get_frame_count()
    ├─ duration_ms = audio_buffer.get_total_duration_ms()
    │
    ├─ Caller speaking:
    │  ├─ frame_count increases (1, 2, 3, ... 45 frames)
    │  ├─ duration_ms increases (20, 40, 60, ... 2240ms)
    │  ├─ Track last_audio_time = now
    │
    ├─ Caller pauses (goes silent):
    │  ├─ frame_count stays same (45 frames, still)
    │  ├─ No new frames added
    │  ├─ Silence duration = time since last_audio_time
    │  ├─ When silence_duration >= 800ms:
    │  │  ├─ Utterance complete! 
    │  │  ├─ Get complete audio buffer (all 45 frames)
    │  │  └─ Clear buffer for next turn
    ↓
_transcribe_utterance(utterance_audio)
    ├─ Create AudioBuffer with complete utterance
    ├─ Call STT processor
    │
    └─ STT processor chain:
        ├─ [1] Noise Gate: Remove very quiet audio
        ├─ [2] Spectral Subtraction: Remove background noise
        ├─ [3] VAD Check (CRITICAL):
        │   ├─ Compute energy of audio frames
        │   ├─ Compute zero-crossing rate
        │   ├─ Compare vs thresholds
        │   ├─ ✅ Speech detected! Confidence = 0.75
        │   └─ [This is where it was 0.00 before fix]
        ├─ [4] Send to Sarvam STT API
        │
        └─ Result:
            ├─ text: "I need to book a blood test"
            ├─ confidence: 0.85
            └─ processing_time_ms: 1250

Return transcription to orchestrator
```

### 3. LLM Phase: Context-Aware Response Generation

```
ConversationOrchestrator receives transcription
    ↓
receptionist.process_customer_response(transcription)
    ├─ Update conversation history
    ├─ Increment turn count
    │
    └─ ConversationManager (LLM Orchestrator):
        ├─ Build context from:
        │  ├─ Tenant information
        │  ├─ Available tests & packages
        │  ├─ Conversation history (previous turns)
        │  └─ Current customer input
        ├─ Call Groq API with prompt
        │  ├─ System: "You are helpful healthcare assistant..."
        │  ├─ Context: Tenant config, available tests
        │  └─ User: "I need to book a blood test"
        ├─ Groq returns structured response
        │  ├─ response_text: "Sure! I can help you book..."
        │  ├─ intent: "BOOKING_REQUEST"
        │  └─ booking_params: {...}
        │
        └─ Return response text
```

### 4. TTS Phase: Response Playback

```
ReceptionistFlow._synthesize_and_send(response_text)
    │
    ├─ [1] PAUSE LISTENING
    │   └─ gate_audio_input() → audio_input_gated = True
    │
    ├─ [2] SYNTHESIZE
    │   └─ Check if cached pre-generated audio
    │       ├─ Yes: Use cached audio (fast)
    │       └─ No: Call TTS API (slower)
    │
    ├─ [3] STREAM TO CALLER
    │   ├─ Convert audio to RTP frames
    │   ├─ Send to Asterisk ExternalMedia channel
    │   ├─ Caller hears response
    │   └─ Wait for all audio to send
    │
    ├─ [4] WAIT FOR PLAYBACK
    │   └─ sleep(duration_ms + buffer)
    │
    ├─ [5] NATURAL PAUSE (listening window)
    │   └─ sleep(pause_duration) - e.g., 0.3s for thinking
    │
    └─ [6] RESUME LISTENING
        └─ unlock_audio_input() → audio_input_gated = False
            └─ Next RTP frames will be accepted!
```

---

## Critical Synchronization Points

### Point 1: Audio Gating
```
Timeline:
t=0:    Call starts, audio_input_gated = True
t=0-2:  Greeting TTS plays, frames dropped
t=2:    TTS complete, _synthesize_and_send unlocks audio_input_gated = False
t=2.5:  ConversationOrchestrator verifies (new code)
t=2.5+: Caller can speak, frames accepted
```

**Before Fix:** Race condition - orchestrator might check before unlock
**After Fix:** Explicit verification ensures gating is off before listening

### Point 2: Silence Detection
```
t=0:    Caller starts speaking, frames arrive
t=0-2:  Caller talking (2 seconds), 100 frames accumulated
t=2:    Caller goes silent
t=2:    last_audio_time recorded
t=2.8:  Silence duration = 800ms, utterance ends
t=2.8:  Buffer extracted, STT begins
```

If silence timeout is too short (e.g., 200ms), utterances cut off.  
If too long (e.g., 1500ms), slow response time.  
Current: 800ms is good for natural pauses in speech.

### Point 3: Turn Completion
```
t=0:    Turn N listening starts
t=0-2:  Caller speech → buffer fills
t=2-3:  Silence timeout, extract utterance
t=3-4:  STT processing
t=4-5:  LLM response generation
t=5-7:  TTS playback
t=7-7.5: Listening pause before next turn
t=7.5:  Turn N+1 listening starts (loop continues)
```

Total turn time: ~7.5 seconds (depends on TTS duration)

---

## State Machine

```
LISTENING
    │ (audio_input_gated = False)
    │ Frame arrives, added to buffer
    ├─ Accumulate frames
    │
    ├─ Min speech reached (300ms) + Silence detected (800ms)
    │
    ▼
TRANSCRIBING
    │
    ├─ VAD confidence > 0.1
    ├─ Send to STT API
    │
    ▼
LLM_PROCESSING
    │
    ├─ Call Groq with prompt
    ├─ Receive response
    │
    ▼
TTS_PLAYBACK
    │ (audio_input_gated = True during playback)
    │
    ├─ Send audio to RTP
    ├─ Wait for completion
    ├─ Listening pause
    │
    ▼
LISTENING (loop back to start)
```

---

## Configuration Parameters

### Listening Window (Silence Detection)
**File:** `src/handlers/conversation_orchestrator.py` lines 65-67

```python
MIN_SPEECH_MS = 300           # Minimum 300ms before silence timeout
SILENCE_TIMEOUT_MS = 800      # 800ms silence = end utterance
MAX_UTTERANCE_MS = 30000      # 30 second max per utterance
```

**Tuning Guide:**
- `MIN_SPEECH_MS`: Lower for quick acknowledgments, higher for safety
- `SILENCE_TIMEOUT_MS`: Lower for fast response, higher for natural pauses
- `MAX_UTTERANCE_MS`: Higher for rambling, lower for quick calls

### Audio Gating Timing
**File:** `src/voice/receptionist_flow.py` lines 126-128

```python
self.timings = {
    'greeting_to_opening': 0.5,  # Pause after greeting (500ms)
    'between_prompts': 0.3,       # Between prompts (300ms)
    'thinking_pause': 0.2,        # Before listening (200ms)
    'listening_window_ms': 15000,  # Max listening duration (15s)
}
```

### VAD Thresholds
**File:** `src/stt/noise_cancellation.py` lines 290-295

```python
energy_threshold: float = 0.0001,  # Lower = more sensitive
zcr_threshold: float = 0.05,       # Zero crossing rate threshold
confidence_threshold = 0.1         # 10% of frames with speech
```

---

## Troubleshooting Flow

### Problem: "No audio received during listening window"
```
Check 1: Is audio_input_gated = False?
         └─ Fix: Wait for greeting to complete

Check 2: Are RTP frames arriving?
         └─ Fix: Check Asterisk RTP is configured correctly

Check 3: Is stt_session.audio_buffer receiving frames?
         └─ Fix: Check media_service._queue_incoming_frame is called

Check 4: Is frame_count increasing in _wait_for_complete_utterance?
         └─ Fix: Check buffer.add_frame is working
```

### Problem: "VAD confidence 0.00"
```
Check 1: Is audio actually reaching VAD?
         └─ Check: stt_session.audio_buffer.get_frame_count() > 0

Check 2: Is audio real speech or silence/noise?
         └─ Solution: Lower VAD thresholds or ensure caller is actually speaking

Check 3: Is audio duration sufficient (>= MIN_SPEECH_MS)?
         └─ Solution: Caller needs to speak for at least 300ms continuously
```

### Problem: "Utterance complete but transcription empty"
```
Check 1: Is VAD confidence > 0.1?
         └─ Fix: Increase audio duration or lower VAD threshold

Check 2: Is STT API responding?
         └─ Fix: Check Sarvam STT API credentials and connectivity

Check 3: Is audio corrupt or unreadable?
         └─ Fix: Check audio format, sample rate (should be 8kHz PCM 16-bit)
```

---

## Performance Metrics

### Expected Timing (Per Turn)

| Phase | Duration | Notes |
|-------|----------|-------|
| Listening | 2-5s | Variable - depends on caller |
| Silence Detection | 0.8s | Fixed 800ms |
| STT Processing | 1-3s | Depends on audio length |
| LLM Generation | 1-2s | Groq API latency |
| TTS Synthesis | 2-5s | Depends on response length |
| Listening Pause | 0.2s | Fixed pause before next turn |
| **Total Per Turn** | **7-18s** | Typical: 10-12s |

### Buffer Management

| Metric | Value |
|--------|-------|
| Frame Size | 320 bytes (20ms @ 8kHz) |
| Frame Rate | 1 frame per 20ms |
| Max Buffer Size | ~100KB |
| Frames per Second | 50 |
| Typical Utterance | 100-200 frames (2-4 seconds) |

---

## Conclusion

The conversation flow is now complete and working end-to-end:

1. ✅ Caller hears greeting
2. ✅ Audio input unblocked after greeting (new fix)
3. ✅ Caller speaks → frames accumulate in buffer
4. ✅ Silence detected → utterance extracted
5. ✅ STT processes → real speech detected (VAD > 0.1)
6. ✅ LLM generates response
7. ✅ TTS plays response
8. ✅ Loop continues to next turn

Repeat until call ends.

