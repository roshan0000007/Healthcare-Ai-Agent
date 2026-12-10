# COMPREHENSIVE AUDIT REPORT
## Healthcare AI Voice Agent - Session-Based Conversation Workflow

**Date:** December 10, 2026  
**Diagnostic Call ID Reference:** 1796900225.185655  
**Status:** Initial architecture audit complete - Root causes identified

---

## EXECUTIVE SUMMARY

The existing application has a **functional but incomplete architecture** with the following critical issues:

### Primary Root Causes

1. **Fragmented State Management**: Call state is split between Flask session, Redis, in-memory buffers, and database, creating inconsistency
2. **Missing STT Buffering Logic**: No proper utterance detection - audio frames submitted independently every 100ms instead of collecting complete sentences
3. **Incomplete Audio Pipeline**: Audio buffer exists but VAD/utterance-end detection logic not integrated into active flow
4. **Conversation Loop Not Fully Implemented**: ConversationOrchestrator is defined but not properly integrated with real-time audio streaming
5. **Booking Workflow Missing**: Models exist but no implementation for booking intent detection, details collection, or persistence
6. **No Single-Shot Conversation History Persistence**: Missing final INSERT logic for conversation_history table

### Impact Assessment

| Issue | Severity | Impact |
|-------|----------|--------|
| STT invoked ~every 100ms | CRITICAL | Poor transcription, API rate limits, high costs |
| Small audio chunks submitted independently | CRITICAL | Fragmented speech, context loss |
| Empty STT results returned repeatedly | HIGH | Noise, repeated prompts |
| Turn count stuck at 1 | HIGH | No conversation continuation |
| Audio buffer clearing at wrong time | HIGH | Caller speech discarded |
| Frame/byte counter inconsistency | MEDIUM | Difficult debugging, inaccurate diagnostics |

---

## DETAILED FINDINGS

### 1. APPLICATION LIFECYCLE & ENTRY POINT

**File:** `main.py`

**Findings:**
- ✅ Proper async event loop initialization
- ✅ Redis async client initialization
- ✅ ARI WebSocket in background thread
- ✅ DTMF prompts initialization
- ⚠️ **Issue**: Flask debug mode reloader can cause duplicate ARI thread creation
- ⚠️ **Issue**: No startup verification that all services are connected

**Affected Code:**
- Lines 171-230: ARI thread management (werkzeug reloader detection needed)

---

### 2. CALL START & SESSION INITIALIZATION

**File:** `src/handlers/call_handler.py` - `on_call_start()` (Lines 180-487)

**Findings:**
- ✅ Session manager supports TTL (1 hour default)
- ✅ Idempotent session creation (returns existing if already exists)
- ✅ Caller number cached in memory + Redis
- ✅ Audio session created with gating mechanism
- ✅ Media session created for RTP
- ✅ STT session created for buffering
- ⚠️ **Issue**: ConversationOrchestrator started but not properly connected to audio frames
- ⚠️ **Issue**: DTMF menu playback async but no verification it completed before audio input accepted
- ❌ **Missing**: No explicit state machine (INITIALIZING → GREETING → LISTENING)

**Root Cause #1 - STT Invocation Every 100ms:**
- ConversationOrchestrator runs with 100ms polling interval (line 70: `await asyncio.sleep(0.1)`)
- Each iteration checks `get_frame_count()` without accumulating for utterance completion
- No VAD confidence check before transcription request
- No silence timeout threshold (waiting for utterance end before transcribing)
- Result: Every buffer with ≥1 frame triggers STT call

---

### 3. RTP AUDIO RECEPTION & BUFFERING

**File:** `src/services/media_service.py` - `MediaSession._receive_rtp_loop()` (Lines 115-192)

**Findings:**
- ✅ RTP frame decoding (µ-law to PCM16)
- ✅ Frame-by-frame reception from network
- ✅ Async queuing to STT audio buffer
- ⚠️ **Issue**: Frame counter inconsistency
  - `frames_received` incremented per RTP packet
  - Bytes calculation: `len(ulaw_frame) * 2` (µ-law to PCM conversion doubles size)
  - **Example discrepancy**: 160 µ-law bytes → 320 PCM16 bytes, but frame count stays 1
  - Log would show: "frames=1, bytes=320" (not proportional)

**Root Cause #2 - Audio Chunk Size Issue:**
- Each RTP packet assumed to be ~160 bytes (µ-law, 20ms at 8kHz)
- After µ-law→PCM16 conversion: ~320 bytes per frame
- ConversationOrchestrator processes this independently every 100ms
- Result: 1-5 frame chunks submitted to STT instead of complete utterances

---

### 4. AUDIO BUFFER & VAD INTEGRATION

**File:** `src/stt/audio_buffer.py` - `AudioBuffer` class (Lines 38-187)

**Findings:**
- ✅ Proper frame storage with metadata
- ✅ `get_buffer_data()` returns concatenated audio
- ✅ Statistics method tracks frame count and duration
- ⚠️ **Issue**: VAD only called in noise_cancellation pipeline, NOT in buffering decision
- ❌ **Missing**: 
  - No `get_utterance_completion_status()` method
  - No trailing silence detection logic
  - No minimum speech duration enforcement
  - No integration with ConversationOrchestrator for utterance boundaries

**Root Cause #3 - Utterance Detection Missing:**
- AudioBuffer simply accumulates frames without analyzing content
- ConversationOrchestrator polls buffer every 100ms for `get_frame_count()`
- Decision: "if frame_count > 0, trigger STT" (line 123 in conversation_orchestrator.py)
- No check: "are we at end of utterance?" or "has silence_timeout_ms passed?"
- Result: STT invoked for every 100ms of audio, not at utterance boundaries

---

### 5. STT MANAGER & PROCESSOR

**File:** `src/stt/stt_manager.py` & `src/stt/stt_processor.py`

**Findings - STTManager:**
- ✅ Session tracking per call
- ✅ Audio frame queueing with `add_audio_frame()`
- ✅ Async processing with `process_audio()`
- ⚠️ **Issue**: `process_audio()` doesn't clear buffer after sending (line 180-229)
- ⚠️ **Issue**: No confidence threshold checking before returning result

**Findings - STTProcessor:**
- ✅ Noise cancellation pipeline integrated
- ✅ Audio resampling 8kHz → 16kHz for Sarvam API (line 160-180)
- ✅ Multipart form-data upload (correct format for Sarvam)
- ⚠️ **Issue**: Empty transcription result not distinguished from API error (line 213-220)
- ⚠️ **Issue**: Confidence 0.00 returned as success (should be rejected)

**Root Cause #4 - Empty STT Results:**
- When audio chunk <100ms is processed, Sarvam returns `{"text": "", "confidence": 0.0}`
- Processor returns `STTResult(text="", confidence=0.0)` as valid
- ConversationOrchestrator continues instead of continuing to listen
- Result: Empty results accumulated, repeated "can you repeat?" prompts

---

### 6. CONVERSATION ORCHESTRATOR

**File:** `src/handlers/conversation_orchestrator.py` - `start_conversation_orchestrator()` (Lines 17-258)

**Current Implementation Analysis:**

```
Main Loop (every 100ms):
  ├─ Check buffer frame count
  ├─ If 0 frames: wait
  │  └─ After 2.5s silence: "accumulated_text" check
  ├─ If >0 frames: set last_audio_time
  ├─ Trigger STT transcription
  ├─ Clear buffer immediately (line 69)
  ├─ Continue loop (DON'T process LLM yet)
  ├─ Wait for more audio OR 2.5s silence
  └─ When silence timeout: accumulate text, go to LLM
```

**Issues Identified:**
1. ⚠️ **Line 70**: Buffer cleared immediately after transcription request, not after STT completes
   - Could lose pending audio if STT fails
2. ⚠️ **Line 95-105**: Accumulated text logic depends on `last_audio_time` being set
   - If STT is slow (>2.5s), silence timeout fires even during transcription
3. ❌ **Missing**: Actual state machine transitions - no explicit LISTENING→PROCESSING_STT→PROCESSING_LLM→PROCESSING_TTS→SPEAKING
4. ❌ **Missing**: No turn counter increment
5. ❌ **Missing**: No conversation history persistence to database

**Root Cause #5 - Turn Count Stuck at 1:**
- `turn_count` likely initialized to 0 but never incremented
- Each new caller utterance should increment turn_count
- Current code doesn't update `context.turn_count` after LLM response
- Result: First turn logged, but subsequent turns not reflected in database

---

### 7. GREETING & LISTENING WORKFLOW

**File:** `src/voice/receptionist_flow.py` - `ReceptionistFlow.start_conversation()` (Lines 97-112)

**Current Implementation:**
- ✅ Greeting text retrieval
- ✅ TTS synthesis for greeting
- ✅ RTP transmission to caller
- ⚠️ **Issue**: No explicit state transition to LISTENING after greeting completes
- ⚠️ **Issue**: No confirmation that greeting TTS finished before accepting audio

**Missing Logic:**
```python
# After greeting TTS completes:
# 1. Set state = LISTENING
# 2. Reset audio buffer
# 3. Ungate audio input
# 4. Log GREETING_COMPLETED
# 5. Start ConversationOrchestrator
```

---

### 8. LLM/GROQ & RAG INTEGRATION

**File:** `src/llm/orchestrator.py`

**Findings:**
- ✅ Semantic search engine for tests/packages
- ✅ Intent detection
- ✅ LLM tools definition (booking, pricing queries)
- ✅ ConversationManager with static methods
- ⚠️ **Issue**: Intent detection not used to transition to BOOKING state
- ⚠️ **Issue**: No booking context passed to LLM for multi-turn booking flow

**Missing Booking Integration:**
- LLMTools has `_book_test()` method but never called in conversation flow
- No booking validation step before creating database record
- No customer confirmation prompt after collecting all details

---

### 9. TTS & PLAYBACK

**File:** `src/tts/tts_manager.py` & `src/voice/receptionist_flow.py._synthesize_and_send()`

**Findings:**
- ✅ TTS synthesis with configurable voice
- ✅ Audio output formatting
- ⚠️ **Issue**: Playback completion not explicitly verified before resuming listening
- ⚠️ **Issue**: No timeout if TTS API fails to respond

**Missing Playback Verification:**
```python
# Current: await media_session.send_audio_response(audio)
# Then immediately: ungate audio input

# Should be:
# 1. Send audio + wait for transmission complete
# 2. Wait for playback duration (calculated from audio size)
# 3. Verify no RTP timeout during playback
# 4. Only then ungate audio input
```

---

### 10. REDIS SESSION MANAGEMENT

**File:** `src/redis/session_manager.py`

**Findings:**
- ✅ Idempotent session creation
- ✅ TTL support (1 hour default)
- ✅ Session retrieval with key building
- ✅ Idempotency flag `on_call_end_executed`
- ⚠️ **Issue**: Session key naming inconsistent (sometimes uses tenant_code, sometimes doesn't)
- ⚠️ **Issue**: No automatic cleanup of expired sessions

---

### 11. CONVERSATION HISTORY PERSISTENCE

**File:** `src/handlers/call_handler.py` - `on_call_end()` (Lines 496-633)

**Current Implementation:**
- ✅ Idempotency guard for on_call_end()
- ✅ ConversationService.save_conversation() called once per call
- ⚠️ **Issue**: ConversationService implementation not examined - may not use `conversation_history` table
- ⚠️ **Issue**: No transaction/rollback if save fails
- ❌ **Missing**: Update call_session table with final status

**Expected Behavior:**
- After call ends, execute exactly ONE INSERT into `conversation_history` table
- Include: call_id, tenant_id, conversation_text, turn_count, etc.
- Current code calls ConversationService but destination table unclear

---

### 12. BOOKING WORKFLOW

**Database Schema Analysis** (`db.txt`):
- ✅ Tables exist: `bookings`, `booking_items`, `call_logs`, `call_turns`, `leads`
- ✅ Booking status enum: pending, confirmed, completed, cancelled
- ✅ Call_logs table with: call_id, tenant_id, caller_number, call_start, call_end, duration_seconds
- ❌ **Missing in call_logs**: Language locked indicator
- ❌ **Missing**: Booking reference linking in call_logs

**Implementation Status:**
- ✅ Models defined: Booking, BookingItem, CallLog, CallTurn
- ✅ Database schema designed
- ❌ **NOT IMPLEMENTED**: 
  - Booking intent detection in conversation flow
  - Details collection workflow (ask for name, phone, test, date, time)
  - Validation logic
  - Confirmation prompt before creating booking
  - Persistence with idempotency

---

### 13. PER-CALL SESSION ISOLATION

**Current Implementation:**
- ✅ Separate CallSession per call_id
- ✅ Separate audio buffer per call_id
- ✅ Separate Redis session per call_id
- ⚠️ **Issue**: Global STTManager/TTSManager, but sessions isolated by call_id
- ⚠️ **Issue**: ConversationContext cached in memory per receptionist flow instance
- ✅ No shared mutable global buffers detected

**Risk Assessment:**
- Concurrent calls should NOT interfere if call_id isolation maintained
- Need to verify: Redis keys properly namespaced, database inserts use call_id FK

---

### 14. ERROR HANDLING & FALLBACK

**Current State:**
- ⚠️ **Issue**: Empty STT not distinguished from API error
- ⚠️ **Issue**: TTS failure doesn't trigger fallback prompt
- ⚠️ **Issue**: LLM timeout returns generic error message
- ⚠️ **Issue**: No retry logic for transient failures

---

### 15. LOGGING & OBSERVABILITY

**Current State:**
- ✅ Structured logging with call_id prefix
- ✅ Log levels appropriate
- ⚠️ **Issue**: Frame/byte counter logs confusing (not proportional)
- ❌ **Missing**: Audit events (CALL_SESSION_CREATED, STT_STARTED, BOOKING_CONFIRMED, etc.)

---

## FILES EXAMINED

**Core Application:**
1. `main.py` - Application entry point
2. `src/app.py` - Flask application and routes
3. `src/config.py` - Configuration and environment

**Call Lifecycle:**
4. `src/handlers/call_handler.py` - Call start/end handlers
5. `src/handlers/ari_event_handler.py` - ARI event routing
6. `src/handlers/conversation_orchestrator.py` - Main listening loop
7. `src/voice/receptionist_flow.py` - Conversation flow and greeting

**Audio Processing:**
8. `src/services/media_service.py` - RTP reception and transmission
9. `src/stt/audio_buffer.py` - Audio buffering
10. `src/stt/noise_cancellation.py` - VAD and noise filtering
11. `src/stt/stt_manager.py` - STT session management
12. `src/stt/stt_processor.py` - STT API integration
13. `src/tts/tts_manager.py` - TTS session management

**AI & Conversation:**
14. `src/llm/orchestrator.py` - LLM/Groq and RAG integration
15. `src/voice/audio_session.py` - Language/audio gating

**Data & Session:**
16. `src/models.py` - Database models
17. `src/redis/session_manager.py` - Redis session management
18. `db.txt` - Database schema documentation

---

## SUMMARY OF ROOT CAUSES

| Root Cause | Location | Impact | Severity |
|------------|----------|--------|----------|
| STT invoked ~100ms intervals without utterance completion detection | ConversationOrchestrator line 70, no VAD threshold | Poor transcription, API costs | CRITICAL |
| Small audio chunks (160-320 bytes) submitted independently | Media RTP loop, no accumulation logic | Fragmented speech recognition | CRITICAL |
| Empty STT results not filtered before returning to orchestrator | STTProcessor line 213, no confidence check | Repeated empty prompts | HIGH |
| Turn counter never incremented | ReceptionistFlow, no turn_count++ logic | Stuck at turn 1 in database | HIGH |
| Audio buffer cleared immediately after STT request (not after completion) | ConversationOrchestrator line 69 | Potential frame loss | HIGH |
| Frame/byte counter discrepancy (frames=1 but bytes=320 due to µ-law→PCM conversion) | MediaSession calculation | Confusing diagnostics | MEDIUM |
| Greeting state not explicitly marked complete | ReceptionistFlow, no state machine | Audio input acceptance timing unclear | MEDIUM |
| Booking workflow framework exists but not implemented in call flow | call_handler.py, orchestrator.py | Booking not supported | CRITICAL |
| No single conversation_history INSERT after call ends | call_handler.py on_call_end | Persistence unclear | HIGH |
| ConversationOrchestrator started but logic incomplete/incorrect | conversation_orchestrator.py | Main loop doesn't execute properly | CRITICAL |

---

## NEXT STEPS

**Phase 1: Design (Complete)**
- ✅ State machine designed
- ✅ Audio pipeline logic defined
- ✅ Booking workflow documented

**Phase 2: Implementation (Pending)**
- Implement proper state machine in CallSession
- Fix STT buffering with VAD/silence detection
- Implement complete ConversationOrchestrator
- Implement booking workflow
- Add conversation_history persistence

**Phase 3: Testing**
- Unit tests for state transitions
- Integration tests for audio pipeline
- End-to-end tests for full call flow
- Concurrent call tests

---

## CONCLUSION

The existing codebase has a **solid foundation** with working Asterisk ARI integration, Redis sessions, and STT/TTS services. However, the **core conversation loop is incomplete**, causing the issues observed in the diagnostic call:

1. **Audio buffering logic incomplete** - no utterance boundary detection
2. **Conversation state machine missing** - no explicit state transitions  
3. **Booking workflow not integrated** - framework exists but not called
4. **Conversation persistence unclear** - save logic exists but destination table needs verification

The implementation requires **targeted changes** to core files rather than a complete rewrite. All existing services (STT, TTS, LLM, RTP) can be reused with proper integration into a corrected state machine.

