# ROOT CAUSE ANALYSIS: Background Voice Detection & Conversation Flow Issues

**Analysis Date:** December 14, 2026  
**Status:** IDENTIFYING & FIXING

---

## 🔴 IDENTIFIED ROOT CAUSES

### **ROOT CAUSE #1: Insufficient Audio Validation Before STT (P0 - CRITICAL)**

**Location:** `src/stt/stt_processor.py` → `process_audio()`, `process_buffer()`  
**Issue:**
- Audio buffer accepted with minimal validation
- No minimum speech duration enforcement
- VAD confidence not checked before STT call
- Empty audio (0 bytes) triggers STT anyway
- Background noise/brief sounds trigger full processing pipeline
- No signal-to-noise ratio (SNR) evaluation

**Evidence:**
```
Log: "Audio size: 0 bytes" → still calls Sarvam STT
Log: Background noise detected as "Hello"
Log: TV voice triggers full LLM and RAG
```

**Impact:** Background voices, TV, radio, environmental noise all bypass validation.

---

### **ROOT CAUSE #2: Inadequate VAD (Voice Activity Detection) Implementation (P0 - CRITICAL)**

**Location:** `src/stt/audio_buffer.py` → AudioBuffer class  
**Issue:**
- VAD only checks if `get_duration_ms() > MIN_SPEECH_MS`
- No frame-by-frame confidence tracking
- No continuous speech detection (accepts single spike)
- No RMS energy analysis
- No peak amplitude filtering
- No speech continuity validation

**Evidence:**
```
Single 200ms audio spike detected as valid utterance
Brief background conversation accepted
Random environmental noise triggers response
```

**Impact:** High false positive rate for background speakers.

---

### **ROOT CAUSE #3: No Audio Input Gating During AI Playback (P1 - CRITICAL)**

**Location:** `src/voice/audio_session.py`  
**Issue:**
- Audio input gate (`audio_input_gated` flag) not properly controlled
- RTP playback continues while application can still receive STT input
- Audio buffer NOT cleared during TTS synthesis
- Input re-enabled BEFORE playback completes
- Multiple concurrent turns can start during playback

**Evidence:**
```
Log: "Audio input OPEN - caller can respond during synthesis"
Caller speaks while AI TTS playing → captured and processed
```

**Impact:** Caller speech during playback creates stale transcripts and duplicate responses.

---

### **ROOT CAUSE #4: Echo & AI Voice Leakback Not Prevented (P0)**

**Location:** `src/services/media_service.py`, RTP receive handler  
**Issue:**
- No distinction between RX (caller) and TX (AI) audio streams
- AI's TTS audio can loop back through RTP receive
- No playback state check in RTP receive handler
- Audio not echoed to caller immediately (echo cancellation missing)

**Evidence:**
```
Log: AI says "Hello" → its own voice captured → "Hello" detected again
Duplicate greetings from AI echo
```

**Impact:** AI responds to its own output, creating loops.

---

### **ROOT CAUSE #5: Duplicate Response Generation (P2 - CRITICAL)**

**Location:** Multiple - `conversation_orchestrator.py`, `receptionist_flow.py`, `conversation_guardrails.py`  
**Issue:**
- Same transcript processed by multiple handlers simultaneously
- No transcript_id or unique response_id tracking
- No asyncio.Lock per call
- Background task race conditions
- Duplicate TTS scheduling

**Evidence:**
```
Log: Same "Hello" triggers ConversationOrchestrator AND ReceptionistFlow
Result: 2 TTS tasks for one greeting
```

**Impact:** Multiple responses per turn, TTS conflict, Redis session confusion.

---

### **ROOT CAUSE #6: Greeting & Acknowledgement Not Properly Detected (P3)**

**Location:** `src/routing/intent_router.py`, `src/handlers/conversation_guardrails.py`  
**Issue:**
- Greeting intent detection routed through full LLM pipeline
- "Hello" triggers `list_packages` intent
- Greeting → RAG search → long unnecessary response
- No deterministic greeting detection before semantic classification
- Acknowledgements (Yes, Okay, Thank you) trigger clarification

**Evidence:**
```
Caller: "Hello"
System: Searches all test packages, generates 30-second response
Expected: "Hello! How can I help?" (2 seconds)
```

**Impact:** Unnatural, slow conversation for simple greetings.

---

### **ROOT CAUSE #7: Incorrect Audio Gate Timing (P1 - CRITICAL)**

**Location:** `src/handlers/conversation_orchestrator.py` main loop  
**Issue:**
- Audio gate NOT engaged immediately after capturing utterance
- Input blocked only milliseconds before RTP transmission
- Input re-enabled too early (after TTS done, not after RTP complete)
- No tracking of RTP playback completion
- TTS synthesis completion != RTP transmission completion

**Timeline (CURRENT - WRONG):**
```
T=0:    Utterance captured, input still open
T=100:  Intent processing starts, input still open
T=300:  LLM processing, input still open
T=500:  TTS synthesis starts, input still open
T=1000: TTS synthesis completes, input ENABLED
T=1500: RTP still transmitting, but input open!
```

**Timeline (CORRECT - REQUIRED):**
```
T=0:    Utterance captured, input GATED
T=100:  Intent processing, input gated
T=300:  LLM processing, input gated
T=500:  TTS synthesis, input gated
T=1000: TTS completes, input still gated
T=1500: RTP transmission completes, input ENABLED
```

**Impact:** Caller can interrupt during processing, creating stale transcripts.

---

### **ROOT CAUSE #8: Empty Audio Buffer Not Rejected (P4)**

**Location:** `src/stt/stt_processor.py` → `_process_sarvam()`  
**Issue:**
- Accepts audio_data with length 0
- No early return for empty buffers
- Calls Sarvam API with empty WAV
- Sarvam may return empty or malformed response
- LLM processes empty transcript

**Evidence:**
```
Log: "Audio size: 0 bytes"
Still proceeds to: get_stt_manager() → process_audio() → Sarvam call
```

**Impact:** Wasted API calls, unnecessary LLM invocations, false transcriptions.

---

### **ROOT CAUSE #9: RAG Executed for Every Caller Utterance (P5)**

**Location:** `src/routing/intent_router.py` → `_make_decision()`  
**Issue:**
- ChromaDB search triggered for greeting ("Hello")
- RAG executed for acknowledgement ("Yes", "Okay")
- No intent-based RAG filtering
- All utterances retrieve unnecessary test/FAQ vectors
- Vector results with low relevance still passed to LLM

**Evidence:**
```
Caller: "Hello"
System: 
  - Searches: "CBC, Blood Test, HbA1c, Lipid Panel, TSH, Thyroid, ..."
  - Returns: 10+ test descriptions
  - Sends to LLM as context
  
Result: 30-second LLM response instead of 2-second greeting
```

**Impact:** Slow responses, context pollution, unnecessary API costs.

---

### **ROOT CAUSE #10: RTP Playback Completion Not Awaited (P1)**

**Location:** `src/services/media_service.py`, RTP transmission  
**Issue:**
- RTP frames sent asynchronously without tracking
- No confirmation that all frames transmitted
- Input enabled after TTS synthesis, not after RTP completion
- Call duration not calculated from audio duration
- No RTP packet pacing (all packets sent immediately)

**Evidence:**
```
TTS synthesizes 3 seconds of audio (48,000 bytes at 16kHz)
Expected RTP time: 3000ms
Actual: Packets sent in <100ms, then waiting happens during playback
```

**Impact:** Next turn starts before audio finishes playing, creating overlapping responses.

---

### **ROOT CAUSE #11: Call Termination (StasisEnd) Not Handled (P6)**

**Location:** ARI event handler  
**Issue:**
- StasisEnd event not properly cleaning up tasks
- Background STT/LLM/TTS tasks continue after hangup
- RTP socket not closed
- No asyncio.CancelledError handling
- Session not finalized

**Evidence:**
```
Call hangs up → logs show RTP still transmitting
Redis session left orphaned
```

**Impact:** Resource leaks, zombie tasks, orphaned sessions.

---

### **ROOT CAUSE #12: Incorrect LLM Response Processing (P7)**

**Location:** `src/llm/orchestrator.py`  
**Issue:**
- Automatic acknowledgement insertion ("I understand. Let me help you.")
- Excessive response rewriting
- Pitch/speed amplification (1.3x speed, +15% pitch)
- Duplicate phrases in response
- Greeting response too long (38 seconds vs. 2 seconds expected)

**Evidence:**
```
LLM should say: "Hello! How can I help you?"
Actually says: "Hello! I understand. Let me help you with that. I can assist you with..."
  + 1.3x speed boost
  + pitch increase
  = unnatural, rapid, robotic
```

**Impact:** AI sounds robotic, conversation feels unnatural.

---

### **ROOT CAUSE #13: Redis Conversation History Corrupted (P12)**

**Location:** `src/redis/session_manager.py`  
**Issue:**
- Internal system context stored as "caller" messages
- RAG context mixed with actual caller turns
- Duplicate turns from multiple response generators
- Session created after first update attempt (error handling issue)
- No chronological order enforcement

**Expected:**
```json
[
  {"role": "caller", "text": "Hello", "timestamp": "T1"},
  {"role": "ai", "text": "Hello! How can I help?", "timestamp": "T2"},
  {"role": "caller", "text": "I want CBC", "timestamp": "T3"},
  {"role": "ai", "text": "Sure, let me help...", "timestamp": "T4"}
]
```

**Actual:**
```json
[
  {"role": "system", "text": "You are a healthcare receptionist..."},
  {"role": "user", "text": "<<RAG_CONTEXT>>"},
  {"role": "caller", "text": "Hello", "timestamp": null},
  {"role": "ai_response_1", "text": "..."},
  {"role": "ai_response_2", "text": "..."}, # DUPLICATE
  {"role": "caller", "text": "Hello"}, # STALE
]
```

**Impact:** Corrupted conversation history, duplicate turns, session replay fails.

---

### **ROOT CAUSE #14: Patient Lookup Not Integrated with Greeting (Missing Feature)**

**Location:** `src/handlers/call_handler.py` → `on_call_start()`  
**Issue:**
- Patient lookup happens only after DTMF selection
- Not checked before first greeting
- Greeting doesn't mention patient name
- Welcome back message not played

**Expected:**
```
Greeting (after checking if patient):
  New patient: "Hello! Welcome to our healthcare centre. How can I help?"
  Existing: "Hello! Welcome back, [Name]. How can I help you today?"
```

**Actual:**
```
Always: "Hello! Welcome to our healthcare centre. How can I help?"
```

**Impact:** Lacks personalization, doesn't create rapport with existing patients.

---

### **ROOT CAUSE #15: No Speaker Verification / Background Speaker Filtering (P0)**

**Location:** Missing component  
**Issue:**
- No speaker embedding or speaker verification
- Cannot distinguish caller from nearby speaker
- No voice enrollment from initial greeting
- VAD confidence not correlated with known speaker identity

**Expected Behavior:**
```
1. Enroll caller voice from first "Hello" utterance
2. Compare subsequent speech against enrollment
3. Reject speech from different speaker (TV, background person)
4. Use SNR + VAD + speaker similarity for decision
```

**Actual:**
```
Any speech detected → process through full pipeline
```

**Impact:** Background voices, TV, radio all trigger responses.

---

## 📊 PROBLEM PRIORITY RANKING

| Priority | Root Cause | Impact | Complexity |
|----------|-----------|--------|-----------|
| **P0** | Insufficient audio validation + no VAD + no speaker filtering | **CRITICAL** - Background voices trigger responses | High |
| **P0** | No audio input gating during TTS | **CRITICAL** - Caller audio during playback | Medium |
| **P0** | AI echo/playback loopback | **CRITICAL** - Self-triggering responses | Medium |
| **P1** | Incorrect audio gate timing | **CRITICAL** - Stale transcripts, overlapping turns | High |
| **P1** | RTP playback not awaited | **HIGH** - Early turn start before audio ends | Medium |
| **P2** | Duplicate response generation | **HIGH** - Multiple TTS per utterance | Medium |
| **P3** | Greeting/ack not detected early | **HIGH** - Slow, unnatural responses | Low |
| **P4** | Empty audio not rejected | **MEDIUM** - Wasted API calls | Low |
| **P5** | RAG executed for every utterance | **MEDIUM** - Performance, unnecessary context | Low |
| **P6** | StasisEnd not handled | **HIGH** - Resource leaks | Medium |
| **P7** | Incorrect LLM response processing | **MEDIUM** - Unnatural voice | Low |
| **P12** | Redis history corrupted | **MEDIUM** - Data integrity | Low |
| **Missing** | Patient lookup not in greeting | **LOW** - Personalization | Low |
| **Missing** | Speaker verification | **HIGH** - Would improve background filtering | High |

---

## 🎯 IMPLEMENTATION PLAN

### **PHASE 1: Audio Validation & VAD (P0)**
- Enhance VAD with multi-frame validation
- Add SNR calculation
- Implement minimum speech duration enforcement
- Add empty audio rejection
- Integrate speaker verification skeleton

### **PHASE 2: Audio Gating (P1)**
- Fix audio gate timing in conversation loop
- Ensure input blocked immediately after utterance capture
- Wait for RTP transmission completion (not TTS completion)
- Clear stale buffers before re-enabling

### **PHASE 3: Greeting Detection & Response Fix (P3)**
- Deterministic greeting detection before LLM
- Short pre-defined responses for greetings
- Intent-based RAG filtering
- Patient lookup integration

### **PHASE 4: Duplicate Prevention (P2)**
- Add per-call asyncio.Lock
- Implement transcript_id and response_id tracking
- Merge duplicate handlers

### **PHASE 5: Call Cleanup (P6)**
- Implement proper StasisEnd handling
- Cancel background tasks
- Finalize Redis session

---

## ✅ SUCCESS CRITERIA

After fixes:
1. ✅ Background voices do NOT trigger responses (99%+ rejection)
2. ✅ Greeting response is 2-3 seconds (not 30 seconds)
3. ✅ One response per valid caller utterance (not 2-3 duplicates)
4. ✅ No audio processing during AI playback
5. ✅ Next turn starts only after current playback completes
6. ✅ Empty audio rejected before STT call
7. ✅ Patient name in greeting for existing patients
8. ✅ Call cleanup completes without orphaned tasks
9. ✅ Natural voice (no 1.3x speed, no pitch boost)
10. ✅ Logs show structured turn tracking with IDs

---

**Next: Implement fixes in priority order**
