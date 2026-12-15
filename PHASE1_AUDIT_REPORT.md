# PHASE 1: AUDIT REPORT - EXISTING BOOKING IMPLEMENTATION

**Date**: 2026-12-15  
**Status**: Complete  
**Goal**: Identify all existing booking-related files, understand current architecture, document database schema, and create dependency report

---

## 1. DATABASE SCHEMA ANALYSIS

### Core Booking Tables

#### **1.1 BOOKINGS TABLE**
```sql
CREATE TABLE bookings (
  id INTEGER PRIMARY KEY AUTO_INCREMENT,
  booking_ref VARCHAR(50) UNIQUE NOT NULL,
  tenant_id INTEGER FOREIGN KEY NOT NULL,
  call_id VARCHAR(100) FOREIGN KEY,
  patient_id INTEGER FOREIGN KEY,
  collection_mode VARCHAR(20) DEFAULT 'center',
  collection_address TEXT,
  collection_pin VARCHAR(10),
  slot_id INTEGER FOREIGN KEY,
  total_amount DECIMAL(10,2),
  status VARCHAR(20) DEFAULT 'confirmed',
  created_at TIMESTAMP,
  updated_at TIMESTAMP
)
```

**Key Issue**: No test_id or package_id column! Service mapping uses separate `booking_items` table.

#### **1.2 BOOKING_ITEMS TABLE**
```sql
CREATE TABLE booking_items (
  id INTEGER PRIMARY KEY AUTO_INCREMENT,
  booking_id INTEGER FOREIGN KEY,
  test_id INTEGER FOREIGN KEY,
  package_id INTEGER FOREIGN KEY,
  amount DECIMAL(10,2),
  created_at TIMESTAMP
)
```

**Design**: Supports both individual tests and packages via nullable columns.

#### **1.3 PATIENTS TABLE**
```sql
CREATE TABLE patients (
  id INTEGER PRIMARY KEY AUTO_INCREMENT,
  phone VARCHAR(20) UNIQUE NOT NULL,
  name VARCHAR(255) NOT NULL,
  age INTEGER,
  gender CHAR(1),
  email VARCHAR(255),
  address TEXT,
  pin_code VARCHAR(10),
  city VARCHAR(100),
  created_at TIMESTAMP,
  updated_at TIMESTAMP
)
```

**Key Issue**: Phone is UNIQUE but NOT normalized. Current code uses `phone` column, not `mobile_e164`.

#### **1.4 SLOTS TABLE**
```sql
CREATE TABLE slots (
  id INTEGER PRIMARY KEY AUTO_INCREMENT,
  tenant_id INTEGER FOREIGN KEY,
  slot_date DATE NOT NULL,
  slot_time TIME NOT NULL,
  collection_type VARCHAR(50),
  available_count INTEGER DEFAULT 10,
  booked_count INTEGER DEFAULT 0,
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP
)
```

**Key Issue**: Naming: `slot_date` and `slot_time` are separate columns (not `date`/`start`/`end` as requirements state).

#### **1.5 SUPPORTING TABLES**
- **tests**: Individual blood test catalog (id, tenant_id, code, name_en/hi/bn, price, fasting_required, prep_instructions, active)
- **test_aliases**: Variations on test names for matching
- **packages**: Health packages (id, tenant_id, name_en/hi/bn, description, price, service_type, active)
- **package_items**: Tests included in packages (package_id, test_id)
- **call_logs**: Call metadata (call_id, tenant_id, phone, language, status, duration)
- **conversation**: Conversation history (call_id, turn_number, user_input, agent_response, intent)

---

## 2. EXISTING BOOKING-RELATED FILES

### **Files Found** (11 total)

#### **Core Booking Services**
1. **`src/services/booking_workflow_orchestrator.py`** (Type: Orchestrator)
   - Main booking workflow controller
   - Methods: `initialize_booking_session()`, `process_caller_response()`, `get_next_question()`, `confirm_and_persist_booking()`, `generate_confirmation_message()`
   - **Issue**: Returns static responses, doesn't use TTS pipeline properly

2. **`src/services/booking_state_manager.py`** (Type: State Manager)
   - Tracks current booking phase and collected fields
   - Classes: `BookingPhase` (enum), `BookingState`, `BookingStateManager`
   - **Issue**: Simplified get_next_question() (no DB queries but also no field-specific prompts)

3. **`src/services/booking_confirmation_service.py`** (Type: Response Generator)
   - Generates booking summary and confirmation messages
   - Handles language-specific responses
   - Methods: `generate_booking_summary()`, `generate_booking_reference()`, `handle_language_switch_during_confirmation()`

4. **`src/services/booking_confirmation_generator.py`** (Type: Response Generator - Duplicate?)
   - Similar functionality to booking_confirmation_service.py
   - **Issue**: Potential duplicate, should consolidate

5. **`src/services/booking_persistence_service.py`** (Type: Repository)
   - Database operations for bookings
   - Methods for saving booking, updating slot, retrieving patient

6. **`src/services/booking_persistence_engine.py`** (Type: Repository - Duplicate?)
   - **Issue**: Another persistence layer, potentially conflicting with booking_persistence_service.py

7. **`src/services/booking_workflow_service.py`** (Type: Service)
   - Wrapper around workflow operations
   - **Issue**: Unclear distinction from orchestrator

8. **`src/services/booking_context_manager.py`** (Type: Context Manager)
   - Maintains booking context during conversation
   - **Issue**: Unclear difference from booking_state_manager.py

9. **`src/services/blood_test_booking_service.py`** (Type: Specific Service)
   - Blood test-specific booking logic
   - **Issue**: Specialized service, should be integrated into main orchestrator

#### **Supporting Files**
10. **`src/services/complete_booking_workflow.py`** (Type: Workflow - Alternative Implementation)
    - Complete booking workflow with phases
    - Classes: `BookingPhase`, `BookingDetails`, `BookingConversationManager`
    - **Issue**: DUPLICATE implementation! Conflicts with booking_workflow_orchestrator.py

11. **`tests/test_complete_booking_workflow.py`** (Type: Tests)
    - Tests for complete booking workflow
    - **Issue**: Only tests the duplicate/alternative workflow

### **Integration Points**

#### **In ReceptionistFlow** (`src/voice/receptionist_flow.py`)
```python
# Lines 467-561
- BookingWorkflowOrchestrator.initialize_booking_session()
- BookingWorkflowOrchestrator.process_caller_response()
- BookingWorkflowOrchestrator.get_next_question()
- BookingWorkflowOrchestrator.confirm_and_persist_booking()
- BookingWorkflowOrchestrator.generate_confirmation_message()
- BookingWorkflowOrchestrator.save_session_state()
- BookingWorkflowOrchestrator.load_session_state()
```

#### **In Intent Detection** (`src/services/multilingual_intent_engine.py`)
```python
- _interpret_booking_context() - Maps booking phrases to context
```

#### **In Routing** (`src/routing/intent_router.py`, `src/routing/routing_engine.py`)
```python
- handle_booking_workflow() - Routes to booking flow
- TEST_BOOKING, OPD_BOOKING intents
```

---

## 3. CURRENT EXECUTION FLOW

```
Caller Speech
    ↓
STT Transcription
    ↓
Booking Intent Detection (multilingual_intent_engine.py)
    ├─ Detects: "मुझे बुकिंग करनी है" → BOOKING intent
    ├─ Language: Hindi
    └─ Confidence: Score calculated
    ↓
Route to Booking Workflow
    ├─ receptionist_flow.py:_detect_booking_intent()
    └─ BookingWorkflowOrchestrator.initialize_booking_session()
    ↓
Initialize Booking Session
    ├─ Create BookingStateManager
    ├─ Set initial phase
    ├─ Save to Redis
    └─ Ask first question
    ↓
Get Caller Response
    ↓
BookingWorkflowOrchestrator.process_caller_response()
    ├─ Extract field value
    ├─ Validate against database
    └─ Advance phase
    ↓
Get Next Question
    ├─ BookingWorkflowOrchestrator.get_next_question()
    ├─ BookingStateManager.get_next_field_to_collect()
    └─ Return prompt
    ↓
TTS + RTP Playback (via receptionist_flow.py)
    ├─ _synthesize_and_send()
    ├─ media_service.send_audio_response()
    └─ Wait for playback complete
    ↓
Listening Resumes
    ↓
[Repeat from "Get Caller Response" until booking complete]
    ↓
Booking Confirmation
    ├─ Validate all required fields
    ├─ BookingWorkflowOrchestrator.confirm_and_persist_booking()
    └─ Generate confirmation message
    ↓
Database Persistence
    ├─ booking_persistence_service.py
    ├─ Create patient (if new)
    ├─ Create booking
    ├─ Create booking_items
    └─ Update slot booked_count
    ↓
Playback Confirmation Message
    ↓
Call Continues/Ends
```

---

## 4. IDENTIFIED ISSUES IN CURRENT IMPLEMENTATION

### **Critical Issues**

1. **Duplicate Booking Implementations**
   - `booking_workflow_orchestrator.py` vs `complete_booking_workflow.py`
   - Two different BookingPhase enums
   - Two different state managers
   - Only one is active (orchestrator), other is dead code

2. **Duplicate Persistence Layers**
   - `booking_persistence_service.py` vs `booking_persistence_engine.py`
   - Unclear which is used

3. **Context Extraction Not Field-Specific**
   - Current implementation: Pass entire caller sentence to field extractor
   - Problem: Date sentences get matched as service names
   - Example: "कल के लिए" (tomorrow) → Tries service matching instead of date extraction

4. **Date/Time Extraction Issues**
   - No dedicated date parser
   - Relative dates ("कल", "आज", "परसों") not handled
   - Times ("सुबह", "दोपहर") not extracted

5. **Service Matching Confusion**
   - Service is extracted from arbitrary caller text
   - No field-specific context
   - When booking question is "What service?", response might be date/time instead

6. **Slot Concurrency Not Atomic**
   - Current: Check available, then update
   - Problem: Race condition between check and update
   - Two simultaneous callers can book last slot twice

7. **Patient Lookup Issues**
   - Uses `phone` column, not normalized
   - Current code doesn't validate caller phone from Asterisk/ARI
   - New patients inserted without validation

8. **State Transitions Unclear**
   - BookingPhase enum has 13+ phases
   - Not clear which fields are collected in which order
   - Some phases might be skipped or repeated

9. **Language Restriction Not Enforced**
   - Previous fixes added checks but orchestrator doesn't use them
   - Responses might still be in wrong language

10. **Response Lifecycle Not Tracked**
    - Previous fixes added lifecycle tracking
    - Booking flow doesn't integrate with it
    - Unclear if playback actually happens

### **Moderate Issues**

11. **Context Manager vs State Manager Duplication**
    - `booking_context_manager.py` and `booking_state_manager.py` seem similar
    - Unclear which should be used

12. **Blood Test Specific Service**
    - `blood_test_booking_service.py` only handles blood tests
    - Should be generalized for packages too

13. **No Automated Tests for Current Flow**
    - `test_complete_booking_workflow.py` tests dead code
    - No tests for active orchestrator

14. **Redis State Storage Not Validated**
    - State saved to Redis without encryption
    - No validation on load

15. **Foreign Key Relationships**
    - `call_id` in bookings references call_logs
    - But call_logs might not exist if call is still active
    - Consider: Create call_log entry at call start

---

## 5. DATABASE SCHEMA DISCREPANCIES

### **Requirement vs Actual Schema**

| Requirement | Actual Schema | Issue |
|---|---|---|
| slots.date | slots.slot_date | Different column name |
| slots.start, slots.end | slots.slot_time (single TIME) | Only one time, should be start-end range |
| slots.mode | slots.collection_type | Different column name, different values |
| slots.capacity | slots.available_count | Different semantics (capacity vs available) |
| slots.booked | slots.booked_count | Different column name |
| patients.uhid | ❌ Missing | Schema has no UHID, only id |
| patients.mobile_e164 | patients.phone | Not normalized, not e164 format |
| patients.gender | patients.gender | ✓ Exists but not M/F/O values |
| bookings.address | bookings.collection_address | ✓ Exists (renamed) |
| bookings.pin | bookings.collection_pin | ✓ Exists (renamed) |
| booking_items (service mapping) | ✓ Exists | booking_items table supports both test_id and package_id |

---

## 6. DEPENDENCY REPORT

### **Safe to Replace** (Can Remove, No External Dependencies)
- ❌ `booking_confirmation_generator.py` - Duplicate of booking_confirmation_service.py
- ❌ `booking_persistence_engine.py` - Duplicate/conflicting with booking_persistence_service.py
- ❌ `complete_booking_workflow.py` - Alternative implementation, not used
- ❌ `tests/test_complete_booking_workflow.py` - Tests dead code
- ⚠️ `blood_test_booking_service.py` - Specialized service, should be generalized

### **Must Rewrite** (Too Many Issues, Best to Start Fresh)
- 🔴 `booking_workflow_orchestrator.py` - Core logic but has issues with field extraction
- 🔴 `booking_state_manager.py` - Has been simplified, needs proper field tracking
- ⚠️ `booking_context_manager.py` - Unclear purpose, might be redundant

### **Should Keep/Enhance** (Working, Reusable)
- ✅ `booking_confirmation_service.py` - Good language support, keep for confirmation
- ✅ `booking_persistence_service.py` - Core database operations, enhance with transactions
- ✅ `src/voice/receptionist_flow.py` - Integration point, don't remove, only update calls
- ✅ `src/routing/intent_router.py` - Booking routing, keep
- ✅ Database schema - Keep as-is (slight mismatches but functional)

### **Shared with Other Systems** (Cannot Break)
- ✅ `src/handlers/conversation_orchestrator.py` - Used by all flows
- ✅ `src/llm/orchestrator.py` - LLM processing, all flows use
- ✅ `src/tts/` modules - Audio pipeline, all flows use
- ✅ `src/services/media_service.py` - RTP transmission, all flows use
- ✅ Database connection pool - Shared resource
- ✅ Redis connection - Shared session storage

---

## 7. ARCHITECTURE ISSUES

### **Problem 1: Layering Confusion**
```
Current:
  ReceptionistFlow → BookingOrchestrator → BookingStateManager → database

Issues:
- Orchestrator and StateManager have overlapping responsibilities
- Field extraction logic unclear
- Database operations scattered
```

### **Problem 2: Intent Routing Ambiguity**
```
When caller says "मुझे कल के लिए बुकिंग करनी है":

Current:
1. Detect BOOKING intent ✓
2. Ask "Which service?"
3. Extract from "कल" → Service matching ✗ (should extract date)

Required:
1. Extract ALL available information first (date, time, service)
2. Determine NEXT MISSING field
3. Ask for only the missing field
```

### **Problem 3: State Machine Unclear**
```
BookingPhase enum has ~13 phases but unclear transitions:
- GREETING
- SERVICE_SELECTION
- PATIENT_NAME
- PATIENT_AGE
- PATIENT_GENDER
- BOOKING_MODE
- ADDRESS_COLLECTION
- DATE_SELECTION
- SLOT_SELECTION
- BOOKING_REVIEW
- BOOKING_CONFIRMATION
- BOOKING_COMPLETED
- BOOKING_FAILED

Questions:
- Which phases are skipped for existing patients?
- What happens if caller interrupts?
- How do we handle language switches?
```

---

## 8. SUMMARY & RECOMMENDATION

### **What Works**
- ✅ Database schema is functional (with minor naming differences)
- ✅ Booking persistence to database works
- ✅ Slot management exists
- ✅ Patient lookup by phone works
- ✅ Integration with ReceptionistFlow is in place
- ✅ Intent detection for booking phrases works

### **What Doesn't Work**
- ❌ Field-specific extraction (dates treated as services)
- ❌ Atomic slot reservation (race condition possible)
- ❌ Proper state machine transitions
- ❌ Language enforcement in booking flow
- ❌ Response lifecycle tracking in booking
- ❌ Duplicate implementations (dead code)

### **Recommendation**
**BUILD NEW BOOKING MODULE** with clean architecture:
1. Remove duplicate files (complete_booking_workflow.py, booking_persistence_engine.py, booking_confirmation_generator.py)
2. Create new `src/booking/` module with clean separation of concerns
3. Implement proper field-specific extraction
4. Add atomic slot reservation with MySQL transactions
5. Implement proper state machine
6. Integrate with existing voice pipeline
7. Keep existing database schema (with workarounds for naming differences)

---

## 9. NEW ARCHITECTURE PLAN

```
src/booking/
├── __init__.py
├── booking_models.py          # Dataclasses and enums
├── booking_constants.py        # Constants and mappings
├── booking_intent_router.py    # Intent detection + routing
├── booking_orchestrator.py     # Main workflow controller
├── booking_state_manager.py    # Session state tracking
├── booking_context_extractor.py # Field-specific extraction
├── patient_service.py          # Patient lookup/creation
├── service_catalog_service.py  # Test/package matching
├── slot_availability_service.py # Slot queries and reservation
├── booking_repository.py       # Database transactions
├── booking_validator.py        # Field validation
└── booking_response_handler.py # TTS integration
```

---

**STATUS**: AUDIT COMPLETE ✅  
**Next Phase**: PHASE 2 - Design & Create New Booking Module

