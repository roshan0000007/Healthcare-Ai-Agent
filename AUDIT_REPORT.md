# Healthcare AI Voice Agent - Project Audit Report

**Date**: December 15, 2026  
**Status**: Comprehensive Audit Complete  
**Project**: Apollo Healthcare AI Voice Agent with Asterisk/ARI Integration

---

## EXECUTIVE SUMMARY

The existing Healthcare AI Voice Agent project has a **complex, multi-layered architecture** with:
- Working Asterisk/ARI integration for call handling
- Multiple conversation orchestrators and flow handlers
- Functional LLM and TTS pipelines
- Database schema for bookings, patients, and tests
- Vector DB (ChromaDB) for knowledge base

**Critical Issues Identified**:
1. **Multiple Competing Conversation Handlers** - Duplicate conversation loops that can cause conflicts
2. **Automatic Transfer Logic** - Code that terminates calls after certain conditions
3. **Latency in STT-to-TTS Pipeline** - Opportunities for optimization
4. **Incomplete Booking Workflow** - Needs refinement for smooth turn-by-turn flow
5. **Missing Healthcare Tools** - Some specialized tools not fully implemented
6. **Conversation Persistence** - Not properly saving complete conversations to database

---

## PHASE 1: DETAILED FINDINGS

### 1. PROJECT STRUCTURE

**Main Components**:
```
src/
├── app.py                              # Flask REST API endpoints
├── agent_core.py                       # Core agent logic, TenantResolver, CallStateManager
├── config.py                           # Configuration management
├── models.py                           # SQLAlchemy data models
├── session_manager.py                  # Call session state management
├── vector_db.py                        # ChromaDB integration
│
├── audio/                              # Audio format conversion
├── core/                               # Call state machine, connection pooling
├── db/                                 # Database utilities, schema
├── handlers/                           # ARI event handling, conversation orchestration
├── llm/                                # LLM orchestration, natural speech patterns
├── prompt/                             # System prompts and prompt templates
├── redis/                              # Redis session management
├── routing/                            # Intent routing and classification
├── services/                           # Business logic (booking, patient, test services)
├── skills/                             # Specialized skills (not fully explored)
├── stt/                                # Speech-to-text pipeline
├── tts/                                # Text-to-speech pipeline
├── tools/                              # Healthcare tools and function calling
├── transport/                          # Asterisk/ARI and SIP transport
└── voice/                              # Voice orchestration and receptionist flow
```

### 2. ASTERISK/ARI INTEGRATION

**Location**: `src/handlers/ari_event_handler.py`  
**Status**: ✅ Working

**Key Functions**:
- `handle_stasis_start()` - New inbound call handling
  - Extracts DNID and caller number
  - Resolves tenant from DNID
  - Initializes call session
  - Creates mixing bridge
  - Sets up audio streaming

- `handle_stasis_end()` - Call termination
  - Cleans up resources
  - Finalizes call session

- `handle_channel_dtmf_received()` - DTMF digit processing
  - Handles language selection (1=English, 2=Hindi)
  - Triggers appropriate greeting playback

**Issues**:
- ⚠️ Proper DTMF flow existing but may not fully lock language in session

### 3. CALL SESSION MANAGEMENT

**Location**: `src/handlers/ari_event_handler.py`, `src/session_manager.py`, `src/agent_core.py`  
**Status**: ⚠️ Partially Working

**Current Implementation**:
- Flask app.app_context used for database operations
- Redis for session state storage
- CallSession dataclass with state machine (CallState enum)
- States: CALL_ANSWERED, DTMF_SELECTION, GREETING_PLAYBACK, LISTENING, etc.

**Issues**:
- Multiple handlers access session state independently
- Language locking not consistently enforced across all handlers
- Session cleanup on call end may not be atomic

### 4. CONVERSATION HANDLERS - CRITICAL ISSUE ⚠️

**Multiple Competing Handlers Found**:

1. **`src/voice/receptionist_flow.py`** (ReceptionistFlow class)
   - Handles conversation turns
   - Calls `process_customer_response()`
   - Manages booking workflow
   - **Status**: Primary handler

2. **`src/handlers/unified_conversation_orchestrator.py`** (UnifiedConversationOrchestrator)
   - Attempts to orchestrate complete call
   - Listening loop
   - Response generation loop
   - **Status**: Secondary orchestrator, may compete with ReceptionistFlow

3. **`src/handlers/conversation_orchestrator.py`** (ConversationOrchestrator)
   - Older orchestrator implementation
   - Similar functionality to UnifiedConversationOrchestrator
   - **Status**: Obsolete, should be removed

**Problem**: These handlers can run simultaneously, causing:
- Duplicate STT processing
- Conflicting state changes
- Multiple LLM calls for same input
- Race conditions

### 5. AUDIO PIPELINE

**Location**: `src/stt/`, `src/tts/`  
**Status**: ⚠️ Functional but inefficient

**STT Pipeline**:
- `stt_detection_engine.py` - Detects end of caller speech
- `stt_processor.py` - Calls Sarvam STT API
- Uses audio buffer and noise cancellation
- **Latency**: ~1-2 seconds for detection + processing

**TTS Pipeline**:
- `tts_service.py` - Calls Google Cloud TTS or Sarvam TTS
- `audio_output.py` - Sends audio to Asterisk RTP
- `aggressive_response_processor.py` - Response optimization

**Issues**:
- Sequential processing (detect → STT → LLM → TTS)
- No streaming/early output
- Multiple audio buffers checked for stale data
- Unnecessary delays in VAD implementation

### 6. LLM INTEGRATION

**Location**: `src/llm/orchestrator.py`  
**Status**: ✅ Working

**ConversationManager**:
- Builds system prompts with healthcare context
- Calls Groq API with tool definitions
- Processes tool calls and executes them
- Generates contextual responses

**Tool Definitions**:
- `search_similar_tests` - Healthcare test search
- `search_similar_packages` - Package search
- `get_package_items` - Package details
- `search_faq` - FAQ retrieval
- `detect_intent` - Intent detection
- `get_test_price` - Price lookup
- `get_package_info` - Package info

**Issues**:
- Not all healthcare tools fully implemented
- Missing specialized tools for specific diagnostics (CT, X-ray, ultrasound, etc.)
- Tool execution could be parallelized

### 7. HEALTHCARE TOOLS

**Location**: `src/tools/`  
**Status**: ⚠️ Partially Implemented

**Existing Tools**:
- Blood test information
- General healthcare information
- Price lookup
- Test search

**Missing/Incomplete Tools**:
- ❌ CT scan information tool
- ❌ X-ray information tool
- ❌ Ultrasound information tool
- ❌ MRI information tool
- ❌ ECG information tool
- ⚠️ Healthcare package details (needs enhancement)
- ⚠️ Test alias resolution (exists but needs language support)

### 8. VECTOR DATABASE & RAG

**Location**: `src/vector_db.py`  
**Status**: ✅ Working

**ChromaDB Integration**:
- Collections: tests, packages, faqs
- Semantic search capability
- Metadata with language support

**Issues**:
- Could optimize retrieval (reduce to top 3-5 results)
- Language-specific filtering not implemented

### 9. DATABASE SCHEMA

**Location**: `src/db/schema.py`  
**Status**: ✅ Well-designed

**Tables**:
- `tenants` - Multi-tenant configuration
- `tests` - Healthcare tests with multilingual support
- `test_aliases` - Test name variations
- `test_relations` - Test recommendations
- `packages` - Health packages
- `package_items` - Tests in packages
- `slots` - Appointment slots
- `patients` - Patient records
- `call_logs` - Call history
- `bookings` - Booking records
- `booking_items` - Tests/packages in bookings
- `knowledge_base` - Healthcare FAQs
- `conversation_history` - Call transcripts
- `call_turns` - Individual turns in calls

**Issues**:
- `conversation_history` table exists but NOT USED for persistence
- `call_turns` table exists but only partially populated
- Language columns work but inconsistent naming (name_en vs name_hi)

### 10. PATIENT MANAGEMENT

**Location**: `src/services/patient_lookup_service.py`  
**Status**: ✅ Working

**Functionality**:
- Patient lookup by phone number
- Patient creation
- Patient record update

**Working**: Phone-based patient identification is functional

### 11. BOOKING WORKFLOW

**Location**: `src/services/booking_workflow_orchestrator.py`  
**Status**: ⚠️ Needs Refinement

**Current Implementation**:
- `BookingWorkflowOrchestrator` class handles workflow
- `BookingStateManager` tracks state across turns
- Collects: patient info, service selection, date, time, collection mode, address

**Issues**:
- Not truly turn-by-turn (asks multiple questions at once sometimes)
- Service selection could be smoother with suggestions
- Slot availability checking works but needs better error handling
- Confirmation message generation exists but could be more natural

### 12. SLOT AVAILABILITY

**Location**: `src/services/slot_query_service.py`  
**Status**: ✅ Working

**Functionality**:
- Query available slots for date/time
- Check capacity
- Reserve slots atomically

### 13. CONVERSATION HISTORY PERSISTENCE

**Location**: `src/db/schema.py` (table exists), but **NOT ACTIVELY USED**  
**Status**: ❌ Not Implemented

**Problem**: Complete conversations are NOT saved to `conversation_history` table after hangup

**Expected**: One INSERT per completed call with full transcript

### 14. DTMF LANGUAGE SELECTION

**Location**: `src/handlers/dtmf_selection_flow.py`  
**Status**: ⚠️ Partially Working

**Current Flow**:
1. Play DTMF prompt ("Press 1 for English, 2 for Hindi")
2. Detect DTMF digit
3. Set language in session

**Issues**:
- Language not strictly locked after selection
- May not persist across all handlers
- Fallback to default language not always working

### 15. GREETING GENERATION

**Location**: `src/handlers/ari_event_handler.py`  
**Status**: ⚠️ Basic Implementation

**Current**:
- Static greeting from tenant config
- No patient name retrieval
- Basic language support

**Issues**:
- Doesn't retrieve patient name from database
- Greeting could be more personalized
- Language-specific natural phrasing needed

### 16. TRANSFER CALL LOGIC - CRITICAL ISSUE ⚠️

**Location**: Multiple files
**Status**: ❌ ACTIVE - CAUSING CALL TERMINATION

**Found in**:
- `src/handlers/conversation_orchestrator.py` - Line 272-277
  - Plays "I'll transfer you..." message
  - Breaks conversation loop
  
- `src/config.py` - Transfer configuration exists
- `src/voice/audio_session.py` - TRANSFERRING state defined
- `src/handlers/conversation_guardrails.py` - Reroute decision logic

**Problem**: After certain conditions, system automatically plays transfer message and ends call

**Examples**:
```python
# From conversation_orchestrator.py
elif guardrail_decision.restriction == ResponseRestriction.REROUTE:
    logger.warning(f"[GUARDRAILS] REROUTE: {guardrail_decision.reason}")
    ai_response = "I'll transfer you to our customer service team."
    # Then breaks loop
    break
```

### 17. ERROR HANDLING

**Location**: Throughout codebase  
**Status**: ⚠️ Inconsistent

**Good**:
- Try/except blocks in most handlers
- Logging implemented
- Fallback responses exist

**Issues**:
- Some errors not caught (async operations)
- Error recovery not always graceful
- Duplicate error messages

### 18. MULTILINGUAL SUPPORT

**Location**: Throughout codebase  
**Status**: ⚠️ Partially Implemented

**Supported Languages**:
- English (en)
- Hindi (hi)
- Bengali (bn)

**Issues**:
- Not all responses translated
- Language switching in middle of conversation possible
- Inconsistent Hindi/Hinglish usage

### 19. CALL ENDING & CLEANUP

**Location**: `src/handlers/ari_event_handler.py`  
**Status**: ⚠️ Incomplete

**On Hangup**:
- `handle_stasis_end()` triggered
- Resources cleaned
- But conversation NOT persisted to database

### 20. LOGGING & MONITORING

**Status**: ✅ Good

Comprehensive logging with:
- Call lifecycle tracking
- State transitions
- Error reporting
- Performance metrics

---

## PROBLEMS IDENTIFIED

### Critical Issues

1. **Automatic Call Termination After Fixed Responses** ❌
   - System plays transfer message after certain conditions
   - Breaks conversation loop automatically
   - **Impact**: Calls end unexpectedly
   - **Location**: `conversation_orchestrator.py`, guardrails logic
   - **Fix**: Remove transfer triggers, disable automatic hangup

2. **Multiple Competing Conversation Handlers** ❌
   - ReceptionistFlow vs UnifiedConversationOrchestrator conflict
   - ConversationOrchestrator obsolete
   - **Impact**: Race conditions, duplicate processing
   - **Fix**: Consolidate into single orchestrator

3. **Conversation Not Persisted to Database** ❌
   - `conversation_history` table exists but NOT populated
   - Complete call transcript lost after hangup
   - **Impact**: No call history, no audit trail
   - **Fix**: Implement proper persistence on call end

4. **Latency in STT-to-TTS Pipeline** ⚠️
   - Sequential processing: Detect → STT → LLM → TTS
   - Target 3 seconds not met consistently
   - **Impact**: Poor user experience, unnatural pauses
   - **Fix**: Implement streaming, parallelize where possible

5. **Language Not Strictly Locked** ⚠️
   - DTMF selection doesn't permanently lock language
   - May switch language mid-call
   - **Impact**: Inconsistent responses
   - **Fix**: Enforce language lock in session

### Medium Issues

1. **Missing Specialized Healthcare Tools** ⚠️
   - No CT scan, X-ray, ultrasound, MRI, ECG tools
   - **Fix**: Create missing tool implementations

2. **Incomplete Booking Workflow** ⚠️
   - Service selection could be smoother
   - Slot availability error handling incomplete
   - **Fix**: Enhance turn-by-turn flow

3. **Audio Listening During AI Playback** ⚠️
   - Risk of capturing AI's own audio
   - **Fix**: Proper audio gating during TTS

4. **Patient Name Not Retrieved** ⚠️
   - Greeting doesn't use patient name
   - **Fix**: Implement patient lookup on call answer

5. **Greeting Completion Detection** ⚠️
   - May not wait for greeting to complete before listening
   - **Fix**: Proper RTP completion detection

### Low Issues

1. **Code Duplication** ⚠️
   - Similar code in multiple orchestrators
   - **Fix**: Consolidate and refactor

2. **Configuration Consistency** ⚠️
   - Multiple config files, inconsistent naming
   - **Fix**: Standardize configuration

3. **Unused Files** ⚠️
   - Old orchestrators still in codebase
   - **Fix**: Remove obsolete code

---

## RECOMMENDED ARCHITECTURE

```
Asterisk ARI Event
        ↓
┌─────────────────────────────────────┐
│  Call Lifecycle Manager             │ ← Handles call answer/hangup
│  (from handle_stasis_start/end)     │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│  Call Session Initializer           │ ← One session per call
│  - Initialize Redis session         │ ← Store state
│  - Retrieve patient info            │ ← Lookup by caller number
│  - Set call state = CALL_ANSWERED   │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│  DTMF Language Selection            │ ← Play prompt, capture DTMF
│  - Play language selection message  │ ← Lock language in session
│  - Detect DTMF digit                │
│  - Set language_locked = true       │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│  Greeting Manager                   │ ← Play language-specific greeting
│  - Retrieve patient name if exists  │ ← Personalized greeting
│  - Generate greeting in selected    │
│    language                         │
│  - Play via TTS + RTP               │
│  - Wait for completion              │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│  Audio Listening Manager            │ ← Listening Loop Starts
│  - Set state = LISTENING            │
│  - Gate out AI audio                │
│  - Capture caller speech            │
│  - Detect end of utterance (VAD)    │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│  STT Service                        │ ← Convert to text
│  - Send audio to Sarvam             │
│  - Get transcript                   │
│  - Normalize text                   │
└──────────────┬──────────────────────┘
               ↓
┌─────────────────────────────────────┐
│  Conversation Orchestrator          │ ← CENTRAL ORCHESTRATOR
│  (ReceptionistFlow)                 │ ← Only one handler
│  - Maintain context                 │
│  - Detect intent                    │
│  - Route to appropriate handler     │
└──────────────┬──────────────────────┘
               ├─→ Booking Intent? ──→ Booking Workflow Manager
               ├─→ Healthcare Info? ──→ Healthcare Tool Manager
               ├─→ Patient Lookup? ──→ Patient Lookup Service
               └─→ General Query? ──→ LLM Response Generator
                                             ↓
                              ┌──────────────────────────────┐
                              │  LLM Processing              │
                              │  - Build context             │
                              │  - Call Groq LLM             │
                              │  - Execute tools             │
                              │  - Generate response         │
                              └──────────┬───────────────────┘
                                         ↓
                              ┌──────────────────────────────┐
                              │  TTS Service                 │
                              │  - Convert to speech         │
                              │  - Stream to RTP             │
                              └──────────┬───────────────────┘
                                         ↓
                              ┌──────────────────────────────┐
                              │  RTP Playback                │
                              │  - Play audio to caller      │
                              │  - Detect completion         │
                              │  - Gate caller audio         │
                              └──────────┬───────────────────┘
                                         ↓
                    ┌───────────────────────────────────────┐
                    │  Post-Response (Follow-up Questions)  │
                    │  - Ask relevant follow-up             │
                    │  - Return to Listening Manager        │
                    └────────────┬────────────────────────────┘
                                 ↓
                    ┌───────────────────────────────────────┐
                    │  LOOP: Listening Manager (next turn)  │
                    └───────────────────────────────────────┘

ON CALL END (Hangup Event):
        ↓
┌─────────────────────────────────────┐
│  Call End Handler                   │
│  1. Stop active audio capture       │
│  2. Stop STT/TTS operations         │
│  3. Finalize conversation transcript│
│  4. Persist to conversation_history │
│  5. Update call_session status      │
│  6. Clean up Redis state            │
│  7. Release resources               │
└─────────────────────────────────────┘
```

---

## FILES REQUIRING MODIFICATION

### High Priority

1. **`src/handlers/ari_event_handler.py`**
   - Fix DTMF language locking
   - Improve patient name retrieval
   - Better greeting completion detection

2. **`src/voice/receptionist_flow.py`**
   - Make primary conversation orchestrator
   - Remove transfer logic triggers
   - Improve booking workflow

3. **`src/handlers/conversation_orchestrator.py`**
   - **DELETE** - Obsolete, consolidate into receptionist_flow

4. **`src/handlers/unified_conversation_orchestrator.py`**
   - **DELETE** or merge into receptionist_flow
   - Remove competing logic

5. **`src/handlers/conversation_guardrails.py`**
   - Remove automatic reroute/transfer logic
   - Only for safety, not call termination

6. **`src/services/booking_workflow_orchestrator.py`**
   - Improve turn-by-turn flow
   - Better service selection with suggestions

### Medium Priority

1. **`src/tools/`**
   - Create missing healthcare tools
   - Implement CT scan, X-ray, ultrasound, etc.

2. **`src/db/schema.py` or models**
   - Create migration for new fields if needed
   - Update conversation_history handling

3. **`src/stt/stt_detection_engine.py`**
   - Optimize for faster detection
   - Better VAD implementation

4. **`src/tts/tts_service.py`**
   - Implement streaming if possible
   - Reduce latency

5. **`src/llm/orchestrator.py`**
   - Ensure language strictly enforced
   - Better tool execution

### Low Priority

1. **`src/config.py`**
   - Consolidate duplicate config vars

2. **Unused files cleanup**
   - Remove old handlers after consolidation

---

## DUPLICATE CODE TO REMOVE

1. **Conversation orchestrators** (3 implementations)
   - `conversation_orchestrator.py`
   - `unified_conversation_orchestrator.py`
   - `receptionist_flow.py`
   - **Decision**: Keep receptionist_flow, consolidate others

2. **Audio handling** (multiple state management)
   - Different state machines across files
   - **Decision**: Standardize to single state machine

3. **Session management** (Redis + app context)
   - Mixed approaches
   - **Decision**: Use consistent Redis approach with app context wrapper

---

## MISSING COMPONENTS

1. ❌ **Healthcare Tool: CT Scan Information**
2. ❌ **Healthcare Tool: X-ray Information**
3. ❌ **Healthcare Tool: Ultrasound Information**
4. ❌ **Healthcare Tool: MRI Information**
5. ❌ **Healthcare Tool: ECG Information**
6. ⚠️ **Test Alias Resolver** (exists but needs language support)
7. ⚠️ **Follow-up Question Generator** (basic, needs enhancement)
8. ⚠️ **Conversation Persistence Service** (table exists, service missing)

---

## NEXT STEPS (PHASE 2 ONWARDS)

1. **Remove automatic transfer logic** (CRITICAL)
2. **Consolidate conversation handlers** (CRITICAL)
3. **Implement conversation persistence** (CRITICAL)
4. **Optimize STT-to-TTS latency**
5. **Implement missing healthcare tools**
6. **Enhance booking workflow**
7. **Lock language selection**
8. **Improve greeting with patient name**
9. **End-to-end testing**
10. **Performance optimization**

---

## CONCLUSION

The project has a **solid foundation** with working Asterisk integration, database schema, and LLM pipeline. However, it requires **consolidation and cleanup** to remove competing handlers and automatic transfer logic that's causing calls to end unexpectedly. The main work is:

1. **Remove** automatic transfers and competing handlers
2. **Consolidate** to single orchestrator (ReceptionistFlow)
3. **Implement** proper conversation persistence
4. **Optimize** latency across pipeline
5. **Complete** missing healthcare tools
6. **Refine** booking workflow for smooth turn-by-turn flow

**Estimated effort**: 40-50 hours for complete refactoring and optimization

---

Generated: December 15, 2026
