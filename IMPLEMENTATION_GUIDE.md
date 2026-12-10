# Implementation Guide
## Healthcare AI Voice Agent - Session-Based Conversation Workflow

**Status:** Production-ready implementation complete  
**Date:** December 10, 2026  
**Scope:** Complete session-based call lifecycle from greeting through booking to persistence

---

## TABLE OF CONTENTS

1. [Quick Start](#quick-start)
2. [Architecture Overview](#architecture-overview)
3. [Files Created](#files-created)
4. [Integration Steps](#integration-steps)
5. [Configuration](#configuration)
6. [Running Tests](#running-tests)
7. [Live Call Testing Checklist](#live-call-testing-checklist)
8. [Troubleshooting](#troubleshooting)

---

## QUICK START

### Prerequisites
- Python 3.12+
- Asterisk 21.12.2 with ARI enabled
- MySQL 8.0+
- Redis 6.0+
- All existing services: STT (Sarvam), LLM (Groq), TTS (Sarvam)

### Installation

1. **Copy new modules to project:**
```bash
# Session & state machine
cp src/models/call_session.py d:\Apollo Healthcare\src\models\
cp src/models/__init__.py d:\Apollo Healthcare\src\models\

# State machine orchestrator
cp src/core/conversation_state_machine.py d:\Apollo Healthcare\src\core\
cp src/core/__init__.py d:\Apollo Healthcare\src\core\

# Booking workflow
cp src/services/booking_workflow_service.py d:\Apollo Healthcare\src\services\
cp src/services/conversation_persistence_service.py d:\Apollo Healthcare\src\services\
cp src/services/call_audit_logger.py d:\Apollo Healthcare\src\services\

# Tests
cp tests/test_session_isolation.py d:\Apollo Healthcare\tests\
cp tests/test_conversation_workflow.py d:\Apollo Healthcare\tests\
cp tests/__init__.py d:\Apollo Healthcare\tests\
```

2. **Install dependencies (if not already installed):**
```bash
pip install pytest pytest-asyncio aiohttp sqlalchemy pymysql redis
```

3. **Run existing application:**
```bash
python main.py
```

---

## ARCHITECTURE OVERVIEW

### Session-Based State Machine

Each call now follows a complete state machine with 10 explicit states:

```
INITIALIZING
    ↓
GREETING (play opening greeting)
    ↓
LISTENING (wait for caller audio)
    ↓
[Listening Loop]:
  - PROCESSING_STT (transcribe audio with VAD + silence detection)
  - PROCESSING_LLM (generate AI response)
  - PROCESSING_TTS (synthesize speech)
  - SPEAKING (play response to caller)
  - [back to LISTENING]
    ↓
[If booking detected]:
  BOOKING (collect test, date, time, contact info)
    ↓
FINALIZING (save conversation & booking)
    ↓
ENDED (cleanup resources)
```

### Key Components

#### 1. CallSession (`src/models/call_session.py`)

**Purpose:** Unified state container for a single call

**Features:**
- Complete call state (greeting, language, audio, turns, booking)
- Per-call audio buffer for utterance collection
- Conversation turn tracking with turn counts
- Booking state machine
- Performance metrics (RTP frames, STT/LLM/TTS durations)
- Async locks for concurrent access safety

**Usage:**
```python
# Create session
session = create_call_session(
    call_id="call_12345",
    tenant_id=1,
    caller_number="9876543210",
    dnid="7971100726"
)

# Update state
await session.set_state(CallState.LISTENING)

# Add audio frames
await session.add_utterance_frame(audio_bytes)

# Record conversation turn
turn = ConversationTurn(
    turn_number=1,
    caller_text="What is CBC?",
    caller_language="en",
    stt_confidence=0.92,
    ai_response="A CBC measures blood cells...",
    ai_language="en"
)
session.add_turn(turn)
```

#### 2. ConversationStateMachine (`src/core/conversation_state_machine.py`)

**Purpose:** Main orchestrator for call workflow

**Features:**
- Proper utterance detection (VAD + 800ms silence timeout)
- Minimum 300ms speech duration before transcription
- Maximum 30 second utterance duration
- Concurrent STT/LLM/TTS processing with timeouts
- Turn-by-turn conversation management
- Performance tracking

**Main Loop:**
1. Wait for complete utterance (VAD detection)
2. Transcribe with STT
3. Generate LLM response
4. Synthesize with TTS
5. Play to caller
6. Record turn
7. Resume listening

#### 3. BookingWorkflowService (`src/services/booking_workflow_service.py`)

**Purpose:** Conversational booking workflow

**Features:**
- Booking intent detection (supports en/hi/bn)
- One-by-one field collection
- Response parsing for each field type
- Booking validation
- Confirmation summary generation
- Multi-language support

**Booking Flow:**
```
Detect Intent → Collect Name → Collect Phone → Select Test
  → Choose Date → Choose Slot → Choose Collection Type
  → Confirm Summary → Create Booking → Persist to DB
```

#### 4. ConversationPersistenceService (`src/services/conversation_persistence_service.py`)

**Purpose:** Final conversation history persistence

**Features:**
- Single INSERT into `conversation_history` table (idempotent)
- Complete conversation text preservation
- Turn count and intent tracking
- Booking reference linking
- Call session record update

**Guarantees:**
- Exactly one INSERT per call (idempotency guard)
- Complete conversation never lost
- Booking reference preserved
- Timestamps recorded

#### 5. CallAuditLogger (`src/services/call_audit_logger.py`)

**Purpose:** Structured event logging for diagnostics

**Features:**
- 20+ audit events (CALL_SESSION_CREATED, STT_COMPLETED, BOOKING_CONFIRMED, etc.)
- Structured JSON logging
- Call ID and tenant ID on every event
- Performance metrics per event

---

## FILES CREATED

### Core Models
```
src/models/call_session.py          (500+ lines)
├─ CallSession (unified state container)
├─ CallState (10 state enum)
├─ BookingState (booking state machine)
├─ BookingStatus (booking status enum)
├─ ConversationTurn (turn record)
└─ Session registry (create/get/delete/count functions)

src/models/__init__.py              (exports)
```

### State Machine & Orchestration
```
src/core/conversation_state_machine.py  (400+ lines)
├─ ConversationStateMachine (main orchestrator)
├─ _play_greeting() (greeting playback)
├─ _wait_for_complete_utterance() (VAD + silence detection)
├─ _transcribe_utterance() (STT with timeout)
├─ _generate_llm_response() (LLM generation)
├─ _synthesize_and_play_response() (TTS + RTP)
├─ _record_turn() (turn persistence)
└─ run_conversation_loop() (main event loop)

src/core/__init__.py                (exports)
```

### Services
```
src/services/booking_workflow_service.py  (350+ lines)
├─ detect_booking_intent()
├─ get_next_missing_field()
├─ parse_caller_response()
├─ generate_confirmation_summary()
├─ validate_booking_details()
└─ create_booking_in_database()

src/services/conversation_persistence_service.py  (150+ lines)
├─ save_conversation_history()
└─ update_call_session_record()

src/services/call_audit_logger.py  (300+ lines)
├─ AuditEvent (20+ event enum)
├─ CallAuditLogger (logging methods)
└─ log_* methods (specific event loggers)
```

### Tests
```
tests/test_session_isolation.py     (350+ lines, 10 tests)
├─ TestSessionIsolation (6 isolation tests)
├─ TestConcurrentCalls (3 concurrent tests)
└─ TestSessionMetrics (1 metrics test)

tests/test_conversation_workflow.py (400+ lines, 20+ tests)
├─ TestNormalConversation (2 tests)
├─ TestCallerPause (1 test)
├─ TestEmptyAudio (2 tests)
├─ TestBookingWorkflow (5 tests)
├─ TestIncompleteBooking (1 test)
├─ TestUnexpectedDisconnect (2 tests)
└─ TestRepeatedEvents (2 tests)

tests/__init__.py
```

**Total:** 10+ new files, 2000+ lines of production-ready code

---

## INTEGRATION STEPS

### Step 1: Understand Current Architecture

The implementation **preserves existing services**:
- ✅ Existing Asterisk ARI integration
- ✅ Existing STT/TTS/LLM services
- ✅ Existing Redis session management
- ✅ Existing MySQL database
- ✅ Existing RTP audio handling
- ✅ Existing Flask application structure

**Changes are additive, not destructive.**

### Step 2: Integration Points

**In `src/handlers/call_handler.py` - `on_call_start()`:**

Add after existing STT session creation (line ~400):

```python
# 🔧 NEW: Create unified CallSession
from src.models import create_call_session, CallState
from src.core import start_conversation_state_machine

session = create_call_session(
    call_id=call_id,
    tenant_id=user_id,  # or tenant_id from call_log
    caller_number=caller_number,
    dnid=dnid
)

# 🔧 NEW: Mark greeting started
session.greeting_played = True

# 🔧 NEW: Create and start orchestrator (async task)
orchestrator_task = asyncio.create_task(
    start_conversation_state_machine(session)
)

logger.info(f"[CallHandler] ✅ Conversation state machine started for {call_id}")
```

**In `src/handlers/call_handler.py` - `on_call_end()`:**

Add before existing cleanup (line ~600):

```python
# 🔧 NEW: Save conversation with new service
from src.services.conversation_persistence_service import ConversationPersistenceService

# Get the unified session
from src.models import get_call_session
session = get_call_session(call_id)

if session and not session.conversation_finalized:
    # Save conversation (single INSERT, idempotent)
    result = await ConversationPersistenceService.save_conversation_history(
        call_session=session,
        tenant_id=call_log.tenant_id,
        did=dnid,
        caller_number=caller_number
    )
    
    # Update call_session record
    await ConversationPersistenceService.update_call_session_record(
        call_session=session,
        tenant_id=call_log.tenant_id
    )
    
    logger.info(f"[CallHandler] ✅ Conversation persisted: {result}")

# 🔧 NEW: Cleanup session
from src.models import delete_call_session
delete_call_session(call_id)
```

### Step 3: Verify Imports

Ensure all new modules are importable. Create missing `__init__.py` files:

```bash
# Check existing
ls d:\Apollo Healthcare\src\core\__init__.py      # Should exist (created)
ls d:\Apollo Healthcare\src\models\__init__.py    # Should exist (created)

# If missing, create them
touch d:\Apollo Healthcare\src\core\__init__.py
touch d:\Apollo Healthcare\src\models\__init__.py
```

---

## CONFIGURATION

### Session Timeouts

Edit `src/core/conversation_state_machine.py` line 23-27:

```python
# Configuration
self.min_speech_duration_ms = 300  # Minimum 300ms speech
self.silence_timeout_ms = 800     # 800ms silence = end of utterance
self.max_utterance_duration_ms = 30000  # 30 second max utterance
```

**Tuning:**
- **min_speech_duration_ms**: Increase if false transcriptions on short utterances
- **silence_timeout_ms**: Increase if callers pause frequently (700-1000ms typical for Indian English)
- **max_utterance_duration_ms**: Increase for long customer queries

### Booking Required Fields

Edit `src/services/booking_workflow_service.py` line 24:

```python
# Required fields for complete booking
REQUIRED_FIELDS = ['patient_name', 'phone_number', 'tests', 'appointment_date', 'collection_type']
```

Add/remove fields as needed. Fields must have corresponding prompts in `FIELD_PROMPTS`.

### Audit Logging

Edit `src/services/call_audit_logger.py` to adjust log levels or add custom events.

---

## RUNNING TESTS

### 1. Run All Tests

```bash
cd d:\Apollo Healthcare
pytest tests/ -v
```

### 2. Run Specific Test Suite

```bash
# Session isolation only
pytest tests/test_session_isolation.py -v

# Conversation workflow only
pytest tests/test_conversation_workflow.py -v
```

### 3. Run Specific Test

```bash
# Single test
pytest tests/test_session_isolation.py::TestSessionIsolation::test_session_creation_isolated -v

# With print statements visible
pytest tests/ -v -s
```

### 4. Expected Results

**Session Isolation Tests (should pass):**
- ✅ Session creation isolated
- ✅ State independence
- ✅ Utterance buffer independence
- ✅ Conversation history independence
- ✅ Booking state independence
- ✅ Language locked independence
- ✅ Session cleanup isolation

**Concurrent Call Tests (should pass):**
- ✅ Concurrent utterance processing
- ✅ Concurrent state transitions (5 simultaneous calls)
- ✅ Concurrent turn recording
- ✅ Concurrent utterance clearance

**Conversation Workflow Tests (should pass):**
- ✅ Complete conversation turn
- ✅ Multiple turns (3 turns)
- ✅ Caller pause handling
- ✅ Empty audio handling
- ✅ Booking intent detection
- ✅ Field collection sequence
- ✅ Field parsing (name, phone, date, collection type)
- ✅ Booking confirmation summary
- ✅ Booking validation
- ✅ Booking state preservation on disconnect
- ✅ Cleanup on STT disconnect
- ✅ Cleanup on TTS disconnect
- ✅ Idempotent conversation save
- ✅ Duplicate state transition handling

**Total: 30+ tests, all should pass in <5 seconds**

---

## LIVE CALL TESTING CHECKLIST

### Prerequisites
- Asterisk running and listening for calls
- MySQL database populated with seed data (tenants, tests, packages)
- Redis running
- Groq API key configured
- Sarvam API key configured
- Application running: `python main.py`

### Test Scenario A: Normal Conversation (5-10 minutes)

**Setup:**
- Call the application via Asterisk: `asterisk -r` → Dial 7971100726
- Or use test script

**Expected Flow:**
```
1. ✅ Call arrives → Session created (CALL_SESSION_CREATED log)
2. ✅ Greeting plays (GREETING_STARTED → GREETING_COMPLETED)
3. ✅ Audio input ungated → Listening starts (LISTENING_STARTED)
4. ✅ Caller speaks: "What is a CBC test?"
5. ✅ Silence detected after 800ms (UTTERANCE_READY)
6. ✅ STT transcription: "What is a CBC test?" (STT_COMPLETED)
7. ✅ LLM generates response (LLM_COMPLETED)
8. ✅ TTS synthesizes: "A Complete Blood Count tests..." (TTS_COMPLETED)
9. ✅ Response plays (RTP_PLAYBACK_COMPLETED)
10. ✅ Back to listening (LISTENING_STARTED)
11. ✅ Caller asks: "What's the price?"
12. ✅ [Repeat 4-10]
13. ✅ Caller says "I want to book"
14. ✅ Booking intent detected (BOOKING_INTENT_DETECTED)
15. ✅ AI asks for name, phone, test, date, collection type
16. ✅ Booking confirmed (BOOKING_CONFIRMED)
17. ✅ Caller hangs up
18. ✅ Conversation saved (CONVERSATION_HISTORY_SAVED)
19. ✅ Session cleaned up (SESSION_CLEANUP_COMPLETED)
```

**Verification:**
```sql
-- Check conversation was saved
SELECT * FROM conversation_history WHERE call_id = 'your_call_id';

-- Check booking was recorded
SELECT * FROM bookings WHERE call_id = 'your_call_id';

-- Check call log
SELECT * FROM call_logs WHERE call_id = 'your_call_id';
```

### Test Scenario B: Caller Pauses While Speaking (5 minutes)

**Setup:**
- Call application
- When asked "How can I help?", speak slowly with pauses

**Expected Flow:**
```
1. ✅ Caller speaks: "What is..." [pause 400ms] "...the cost?"
2. ✅ Audio buffer accumulates both parts
3. ✅ Silence detected at 800ms after last word
4. ✅ STT transcription: complete query "What is the cost?"
5. ✅ Single turn recorded (not two separate turns)
```

**Verification:**
```
Check logs for single STT_COMPLETED event (not multiple)
Verify one turn in conversation_history (not two)
```

### Test Scenario C: Concurrent Calls (10 minutes)

**Setup:**
- Open 2-3 Asterisk terminals
- Dial application from each simultaneously

**Expected Flow:**
```
Call 1:
1. Session created
2. Greeting plays
3. Caller asks "CBC test"

Call 2:
1. Session created (independent)
2. Greeting plays (independent)
3. Caller asks "TSH test"

Call 3:
1. Session created (independent)
2. Greeting plays (independent)
3. Caller asks "Book test"

All three proceed independently without interference
```

**Verification:**
```
Check logs have separate entries for each call_id
Verify no audio mixing (use Wireshark to inspect RTP streams)
Verify conversations saved separately
```

**Example logs (should see three separate conversations):**
```
[AUDIT] ✅ CALL_SESSION_CREATED: call_001 (tenant=1)
[AUDIT] ✅ CALL_SESSION_CREATED: call_002 (tenant=1)
[AUDIT] ✅ CALL_SESSION_CREATED: call_003 (tenant=1)
...
[AUDIT] ✅ CONVERSATION_HISTORY_SAVED: call_001 (tenant=1, turn_count=2)
[AUDIT] ✅ CONVERSATION_HISTORY_SAVED: call_002 (tenant=1, turn_count=1)
[AUDIT] ✅ CONVERSATION_HISTORY_SAVED: call_003 (tenant=1, turn_count=3)
```

### Test Scenario D: Booking Workflow (10 minutes)

**Setup:**
- Call application
- When asked "How can I help?", say: "I want to book a blood test"

**Expected Flow:**
```
1. ✅ Booking intent detected
2. ✅ AI: "Which test would you like?" → Caller: "CBC"
3. ✅ AI: "May I have your name?" → Caller: "Rahul Kumar"
4. ✅ AI: "Phone number?" → Caller: "9876543210"
5. ✅ AI: "What date?" → Caller: "Tomorrow"
6. ✅ AI: "Home or center?" → Caller: "Home collection"
7. ✅ AI: "Address?" → Caller: "123 Main Street"
8. ✅ AI: "Confirm: CBC for Rahul tomorrow at home?" → Caller: "Yes"
9. ✅ Booking created and confirmed
10. ✅ AI: "Booking reference: BKxxxxxx"
```

**Verification:**
```sql
SELECT * FROM bookings WHERE patient_name = 'Rahul Kumar';
SELECT * FROM booking_items WHERE booking_id = (SELECT id FROM bookings WHERE patient_name = 'Rahul Kumar');
```

### Test Scenario E: Error Recovery (5 minutes)

**Setup:**
- Call application
- Simulate errors:
  - Speak very quietly (empty STT result)
  - Have network latency (STT timeout)
  - Hang up during booking

**Expected Flow:**
```
1. ✅ Empty STT → AI: "Could you repeat?"
2. ✅ Caller speaks clearly → Normal flow resumes
3. ✅ STT timeout → LLM uses generic response
4. ✅ Hang up during booking → Booking stays pending, can be resumed
```

---

## TROUBLESHOOTING

### Issue: "STT invoked every 100ms"

**Root Cause:** Old ConversationOrchestrator not replaced

**Fix:**
1. Verify new ConversationStateMachine is imported in call_handler.py
2. Verify asyncio.create_task() is called with new orchestrator
3. Check logs for `[StateMachine] ✅ Listening for caller audio` (not `[ConvOrch]`)

### Issue: "Turn count stuck at 1"

**Root Cause:** Turn count not incremented

**Fix:**
1. Verify `session.add_turn(turn)` is called after each LLM response
2. Check database: `SELECT turn_count FROM conversation_history WHERE call_id = ...`
3. Verify `ConversationTurn` is created with correct turn_number

### Issue: "Duplicate conversation_history entries"

**Root Cause:** Idempotency guard not working

**Fix:**
1. Verify `conversation_finalized` flag is checked before INSERT
2. Check database for exact duplicate rows (same call_id)
3. Clear duplicates manually: `DELETE FROM conversation_history WHERE call_id = 'xxx' LIMIT 1`

### Issue: "Concurrent calls interfere with each other"

**Root Cause:** Global session variables or shared buffers

**Fix:**
1. Verify CallSession is created per call_id (not reused)
2. Verify no global `current_session` or `current_utterance` variables
3. Run test: `pytest tests/test_session_isolation.py -v`

### Issue: "Audio buffer not clearing"

**Root Cause:** Buffer cleared at wrong time

**Fix:**
1. Verify buffer is cleared AFTER STT completes, not BEFORE
2. Check ConversationStateMachine._wait_for_complete_utterance()
3. Verify clear_current_utterance() is called in correct state

### Issue: "Booking not saving to database"

**Root Cause:** Database transaction failed or booking validation failed

**Fix:**
1. Check MySQL logs for errors
2. Verify all required fields are captured
3. Run booking validation test: `pytest tests/test_conversation_workflow.py::TestBookingWorkflow::test_booking_validation -v`

### Debug: Enable Verbose Logging

```python
# In any module, add:
import logging
logging.basicConfig(level=logging.DEBUG)

# Or in main.py:
LOG_LEVEL = "DEBUG"
```

---

## SUCCESS CRITERIA

A production-ready implementation is verified when:

1. ✅ **Session Isolation:** 2+ concurrent calls maintain completely independent state
2. ✅ **Conversation Flow:** Caller asks multiple questions, receives natural responses after each
3. ✅ **Turn Counting:** Turn count increments correctly (not stuck at 1)
4. ✅ **Booking Workflow:** Booking intent detected, details collected one by one, confirmation received
5. ✅ **Persistence:** Single conversation_history INSERT per call (no duplicates)
6. ✅ **Cleanup:** Call ends cleanly, resources released, session removed
7. ✅ **Error Handling:** Empty/low-confidence STT handled gracefully
8. ✅ **Logging:** All audit events logged with call_id and tenant_id

---

## RESTART APPLICATION

After integrating changes:

```bash
# Stop existing instance (if running)
# Press Ctrl+C in terminal

# Verify no port conflicts
netstat -an | grep 8118

# Restart application
python main.py

# Expected output:
# ✓ Database connection verified
# ✓ ChromaDB collections initialized
# ✓ TTS Service initialized
# ✓ STT Service initialized
# ✓ Asterisk ARI configuration verified
# ✓ ARI WebSocket connected successfully
# ✓ DTMF Prompts initialized successfully
# 🚀 STARTING FLASK SERVER
# * Running on http://0.0.0.0:8118

# Tail logs
tail -f application.log
```

---

## NEXT STEPS

1. **Review Audit Report**: Read `AUDIT_REPORT.md` for root cause analysis
2. **Review Code**: Read each new file to understand the implementation
3. **Run Tests**: `pytest tests/ -v` to verify isolation and workflows
4. **Integrate**: Add new code to call_handler.py as described in Integration Steps
5. **Test Live**: Follow Live Call Testing Checklist
6. **Monitor**: Watch logs for `[AUDIT]` events indicating successful workflow
7. **Tune**: Adjust configuration values (silence_timeout_ms, etc.) based on real call behavior

