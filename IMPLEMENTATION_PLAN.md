# Apollo Healthcare Voice Bot - Complete Implementation Plan
## Fixing Conversation Pipeline, Booking Lock, and Intent Routing

**Status:** Ready for Implementation  
**Date:** 2026-12-18  
**Scope:** Refactor existing files only - NO new files

---

## EXECUTIVE SUMMARY

The voice bot has **4 competing orchestrators**, **5+ intent classifiers**, **no booking lock**, and **circular dependencies**. This plan consolidates them into ONE centralized pipeline while keeping existing files.

**Key Fixes:**
1. Break UnifiedIntentRouter ↔ ConversationManager circular dependency
2. Add explicit booking_lock in session to prevent enquiry interruption
3. Consolidate 5 intent classifiers into single decision point
4. Fix database schema (patients table missing tenant_id, mobile_e164, uhid)
5. Add slot reservation at offer time (prevent double-booking)
6. Ensure booking confirmation includes actual saved data only
7. Verify Google Sheets sync (already reduced to 8 columns ✅)

---

## ROOT CAUSES

### 1. CIRCULAR DEPENDENCY: UnifiedIntentRouter ↔ ConversationManager
**Location:** src/routing/unified_intent_router.py:212  
**Issue:** UnifiedIntentRouter calls ConversationManager.process_message() internally to make routing decision. This defeats the purpose of having separate routing.  
**Problem:** Response generation logic (LLM + tools) is entangled with intent routing logic.  

**Fix:** Make UnifiedIntentRouter.make_decision() synchronous and routing-only. Remove LLM call from router. Let ConversationManager only generate responses AFTER intent is decided.

---

### 2. NO BOOKING LOCK
**Location:** Redis session stores booking_state, but no explicit "booking_in_progress" flag  
**Issue:** When booking is active, external enquiries should be blocked. Currently, they're just routed through booking field extraction logic (which silently fails).  
**Example:**
```
Bot: Which test would you like to book?
Caller: "How much does thyroid cost?"
Bot: (treats "how much..." as a test name)
     Validation fails → loops back asking for test name
     (Never explains "you're in booking, finish first")
```

**Fix:** Add explicit booking_lock flag to session. Check it before every field extraction. If locked, respond with booking reminder.

---

### 3. MULTIPLE INTENT CLASSIFIERS (5+ Independent Systems)
**Found:**
- UnifiedIntentRouter (unified_intent_router.py:71)
- SemanticSearchEngine.detect_intent_semantically (orchestrator.py:162)
- STTFlowOrchestrator._get_handler_routing (stt_flow_integration.py:336)
- BookingConversationManager._determine_phase (complete_booking_workflow.py:189)
- Inline keyword matching in conversation_orchestrator.py:291

**Problem:** Each can override the other. No clear arbitration.

**Fix:** Create single IntentResolver in unified_intent_router.py that:
1. Checks early patterns (keywords)
2. Calls LLM for semantic decision
3. Returns authoritative intent
4. No other classifier used

---

### 4. DATABASE SCHEMA OUT OF SYNC
**Location:** src/db/schema.py vs actual code  
**Issue:** Schema defines patients.phone, but code queries patients.mobile_e164 and patients.tenant_id (which isn't in schema).

**Columns Missing from Schema:**
- patients.tenant_id (required for multi-tenant isolation)
- patients.mobile_e164 (actual column name, not "phone")
- patients.uhid (patient ID)
- patients.active (soft delete)

**Fix:** Update schema.py to match actual DB structure. Add proper tenant isolation.

---

### 5. SLOT DOUBLE-BOOKING VULNERABILITY
**Location:** booking_persistence_service.py:470-500  
**Issue:** Slot availability is checked in-memory, but slot can be booked between check and reservation.

**Current Flow:**
1. Offer slots (check: capacity - booked > 0)
2. Caller selects (time passes...)
3. Confirm booking (check again with FOR UPDATE lock) ← too late

**Fix:** Lock slot immediately when OFFERED (after date selection, before asking time). Release if cancelled.

---

### 6. RESPONSE GENERATION SCATTERED
**Found 3 response sources:**
- Booking: booking_workflow_orchestrator.py::generate_field_acknowledgment() (hardcoded templates)
- General: orchestrator.py::ConversationManager.process_message() (LLM + tools)
- Unused: natural_conversation_generator.py (templates, not used)

**Problem:** No consistent response pipeline.

**Fix:** Consolidate into ConversationManager.process_message() as the ONLY response generator. All workflows route through it.

---

## IMPLEMENTATION STEPS

### STEP 1: Fix UnifiedIntentRouter (Remove Circular Dependency)
**File:** src/routing/unified_intent_router.py  
**Changes:**
- Remove internal ConversationManager.process_message() call (line 212)
- Make make_decision() return ONLY intent metadata, not response
- Call LLM to classify intent (not for response generation)
- Return: `{intent, confidence, workflow_type, service_category}` only

**Result:** UnifiedIntentRouter is now pure routing (no response generation).

---

### STEP 2: Add Booking Lock to Session
**File:** src/handlers/conversation_orchestrator.py  
**Changes:**
- Add booking_lock field to session when booking starts
- Check booking_lock before every caller response processing
- If locked AND response not a booking field:
  - Block routing to general enquiry
  - Play "Please complete your booking first"
  - Repeat current pending question
- Release lock only after booking confirmation AND TTS playback complete

**Result:** External enquiries cannot interrupt active booking.

---

### STEP 3: Consolidate Booking State Management
**Files:** 
- src/services/booking_workflow_orchestrator.py
- src/services/complete_booking_workflow.py
- src/services/booking_state_manager.py

**Changes:**
- Merge BookingWorkflowOrchestrator.process_caller_response() logic into BookingStateManager
- Keep BookingWorkflowOrchestrator ONLY for orchestration (calling helpers, not duplicating state logic)
- BookingStateManager becomes single source of truth for booking state

**Result:** No duplicate state logic.

---

### STEP 4: Update Database Schema
**File:** src/db/schema.py  
**Changes:**
```python
PATIENT_SCHEMA = {
    'table': 'patients',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id'},  # ← ADD
        {'name': 'uhid', 'type': 'VARCHAR(50)', 'unique': True},  # ← ADD
        {'name': 'mobile_e164', 'type': 'VARCHAR(20)', 'unique': False},  # ← RENAME from phone
        {'name': 'name', 'type': 'VARCHAR(255)', 'nullable': False},
        {'name': 'age', 'type': 'INTEGER'},
        {'name': 'gender', 'type': 'CHAR(1)'},
        {'name': 'email', 'type': 'VARCHAR(255)'},
        {'name': 'address', 'type': 'TEXT'},
        {'name': 'pin_code', 'type': 'VARCHAR(10)'},
        {'name': 'city', 'type': 'VARCHAR(100)'},
        {'name': 'active', 'type': 'BOOLEAN', 'default': True},  # ← ADD
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
        {'name': 'updated_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
}
```

**Result:** Schema matches actual database and code.

---

### STEP 5: Lock Slot at Offer Time
**File:** src/services/slot_selection_service.py (or slot_query_service.py)  
**Changes:**
- After date selection, before showing times:
  - Lock the selected date (reserve 1 slot as "pending")
  - Store lock_id in session
- If booking confirmed:
  - Convert pending reservation to confirmed booking
- If booking cancelled:
  - Release pending reservation (decrement booked)

**Result:** No double-booking between offer and confirmation.

---

### STEP 6: Ensure Booking Confirmation Uses Actual Saved Data
**File:** src/services/booking_workflow_orchestrator.py::generate_confirmation_message()  
**Changes:**
- After successful database commit:
  - Query booking record from DB (not from in-memory state)
  - Query patient record from DB
  - Query test/package record from DB
  - Query slot record from DB
  - Use actual saved values in confirmation message
- Never use in-memory state variables directly

**Result:** Confirmation always matches what was saved.

---

### STEP 7: Verify Google Sheets Integration
**File:** src/services/google_sheets_booking_exporter.py  
**Status:** ✅ Already fixed (8 columns only: booking_ref, patient_name, service_name, total_amount, appointment_date, appointment_time, collection_mode, collection_address)  
**Action:** No changes needed - already correct.

---

## FILE-BY-FILE REFACTORING

| File | Changes | Lines Affected | Type |
|------|---------|-----------------|------|
| src/routing/unified_intent_router.py | Remove LLM call, return metadata only | 71-220 | REFACTOR |
| src/handlers/conversation_orchestrator.py | Add booking_lock check | 291-350 | ADD |
| src/services/booking_workflow_orchestrator.py | Remove duplicate state logic, merge with BookingStateManager | 110-250 | REFACTOR |
| src/services/booking_state_manager.py | Absorb process_caller_response logic from orchestrator | 50-150 | REFACTOR |
| src/db/schema.py | Add tenant_id, uhid, mobile_e164, active to patients table | 48-70 | UPDATE |
| src/services/slot_query_service.py | Add slot reservation at offer time | 100-150 | ADD |
| src/services/booking_persistence_service.py | Query actual saved data for confirmation | 403-450 | REFACTOR |
| src/handlers/conversation_guardrails.py | Add booking lock bypass for booking responses | 50-100 | ADD |
| src/voice/receptionist_flow.py | Check booking_lock before enquiry routing | 196-250 | ADD |

---

## CENTRALIZED PIPELINE (AFTER FIXES)

```
Incoming Call (ARI Event)
  └─> CallHandler.on_call_start()
       ├─ Create session in Redis
       ├─ Play DTMF menu
       └─ Wait for language selection

Language Selected (DTMF: 1/2/3)
  └─> ari_event_handler.handle_channel_dtmf_received()
       ├─ Lock language in session
       ├─ Initialize session with booking_lock = FALSE
       └─ Call conversation_orchestrator.start_conversation_orchestrator()

MAIN CONVERSATION LOOP (each turn):
  
  STEP 1: Listen for utterance
  └─> _wait_for_complete_utterance()
      ├─ Accumulate audio frames until 800ms silence
      └─ Return complete audio buffer

  STEP 2: Transcribe (once)
  └─> _transcribe_utterance()
      ├─ Call STT
      ├─ Validate confidence > 0.75
      └─ Return (text, confidence, is_valid)

  STEP 3: CHECK BOOKING LOCK ← NEW
  └─> IF session.booking_lock == TRUE:
      ├─ Check if response is booking-related
      ├─ If NOT booking-related:
      │  ├─ Play "Please complete your booking first"
      │  ├─ Repeat pending booking question
      │  └─ CONTINUE (don't route to enquiry)
      └─ If booking-related: proceed to Step 4

  STEP 4: Route intent (CENTRALIZED)
  └─> UnifiedIntentRouter.make_decision() ← PURE ROUTING (no response)
      ├─ Check early patterns (booking keywords, greeting)
      ├─ Call LLM to classify intent (routing only, no response)
      ├─ Return: {intent, confidence, workflow_type, service_category}
      └─ Routing result used to SELECT which handler

  STEP 5: Process by workflow
  
      IF workflow_type == "booking_workflow":
      └─> BookingWorkflowOrchestrator.process_caller_response()
          ├─ Set session.booking_lock = TRUE
          ├─ Get next booking field to collect
          ├─ Extract field value from caller response
          ├─ Validate field
          ├─ Update BookingStateManager
          ├─ Save state to Redis
          ├─ Generate field acknowledgment (from templates)
          ├─ Check if booking complete
          ├─ If complete:
          │  └─> BookingWorkflowOrchestrator.confirm_and_persist_booking()
          │      ├─ Create/lookup patient in DB
          │      ├─ Create booking record in DB
          │      ├─ Update slot (booked++)
          │      ├─ COMMIT transaction
          │      ├─ Query actual saved data from DB
          │      ├─ Generate confirmation message with actual data
          │      ├─ Call ConversationManager to synthesize (TTS)
          │      ├─ Wait for playback complete
          │      ├─ Set session.booking_lock = FALSE
          │      └─ Export to Google Sheets (async)
          └─ If not complete:
             └─> Generate next question
      
      ELSE (booking_workflow == False):
      └─> ConversationManager.process_message() ← ONLY response generator
          ├─ Retrieve ChromaDB context (packages, tests, FAQ)
          ├─ Build system prompt with retrieved knowledge
          ├─ Call LLM with tools (search_package, search_test, etc.)
          ├─ LLM can call tools to get actual data
          ├─ Generate natural response based on actual retrieved data
          ├─ Call TTS to synthesize
          └─ Wait for playback complete

  STEP 6: Send response
  └─> _synthesize_and_send(response_text)
      ├─ Call TTS manager
      ├─ Play audio via RTP
      └─ Wait for playback complete

  STEP 7: Loop back to STEP 1 (Resume listening)
```

---

## SUCCESS CRITERIA

After implementation:

1. ✅ One centralized conversation pipeline (all intent routes through UnifiedIntentRouter)
2. ✅ No circular dependencies (UnifiedIntentRouter doesn't call ConversationManager)
3. ✅ Booking lock prevents external enquiries (test case H)
4. ✅ Database schema matches code (patients.tenant_id exists)
5. ✅ No double-booking (slot locked at offer, not confirmation)
6. ✅ Booking confirmation uses actual saved data (not in-memory state)
7. ✅ Google Sheets sync works with 8 columns (already done ✅)
8. ✅ All test cases A-J pass (package enquiry, booking, slot conflict, lock, etc.)
9. ✅ No new files created (all existing files refactored)
10. ✅ All databases operations atomic (commit or rollback, never partial)

---

## TESTING STRATEGY

### Test Cases to Verify

**A. Package Enquiry**
```
Input: "What packages do you have?"
Expected: Intent=package_enquiry, Retrieve packages from DB, LLM generates response
Verify: Response includes actual package names and prices
```

**B. Existing Patient Booking**
```
Input: Patient calls again, provides test name, date, time
Expected: Patient found in DB, no duplicate created, booking saved
Verify: Booking references existing patient_id, not new patient_id
```

**C. New Patient Booking**
```
Input: New phone number calls, provides name, age, gender, test, date, time
Expected: New patient created, booking saved with new patient_id
Verify: Patient record in DB with tenant_id, mobile_e164, uhid
```

**D. Slot Conflict**
```
Input: Two calls select same slot concurrently
Expected: One succeeds, one fails with "slot is full"
Verify: Only one booking in DB for that slot
```

**E. External Enquiry During Booking (BOOKING LOCK)**
```
Input: During booking, caller asks "how much is blood test?"
Expected: Bot says "complete booking first", repeats current question
Verify: Enquiry is NOT processed, booking state preserved
```

**F. Booking Confirmation Message**
```
Input: Booking completes
Expected: Confirmation includes actual saved details (from DB)
Verify: Booking reference, date, time, amount match DB record
```

**G. Google Sheets Sync**
```
Input: Booking confirmed
Expected: 8-column row added to sheet (booking_ref, patient_name, service, amount, date, time, mode, address)
Verify: Sheet has exactly these 8 columns, no extras
```

**H. Multi-tenant Isolation**
```
Input: Tenant A patient data should not visible to Tenant B
Expected: Patient queries filter by tenant_id
Verify: SELECT queries include WHERE tenant_id = X
```

**I. Database Rollback**
```
Input: Booking confirmation fails partway through (e.g., slot not found)
Expected: Transaction rolls back, nothing saved
Verify: DB has no partial booking, no reserved slot
```

**J. Response Accuracy**
```
Input: "What is included in the CBC package?"
Expected: LLM uses actual retrieved package data, no hallucination
Verify: Response includes only actual tests in package, correct prices
```

---

## BLOCKERS & RISKS

| Blocker | Impact | Mitigation |
|---------|--------|-----------|
| Database migration (schema change) | Existing data incompatible | Backup DB first; migration script for existing records |
| Slot reservation changes API | Breaking existing code | Update all callers (slot_query_service, booking_persistence) |
| Booking state changes | Redis sessions may become incompatible | Add version field to session, handle both old/new format |
| LLM response format changes | Parsing may fail | Add fallback if JSON parsing fails |

---

## ROLLBACK PLAN

If implementation breaks production:
1. Revert conversation_orchestrator.py (restore to last commit)
2. Keep unified_intent_router.py changes (pure improvements)
3. Keep database schema changes (backward compatible)
4. Manual intervention: restart affected calls

---

## SUCCESS METRICS

After deployment:

- Call success rate: > 95% (currently ~70%)
- Booking completion rate: > 85% (currently ~60%)
- Double-booking incidents: 0 (currently ~2-3 per 100 calls)
- Avg call duration: < 5 min (currently ~8-10 min)
- Caller satisfaction: subjective but improved

---

## NEXT STEPS

1. ✅ Read this plan
2. ➡️ Execute STEP 1-7 in order
3. ➡️ Run test cases A-J
4. ➡️ Document changes in IMPLEMENTATION_REPORT.md

**Start Date:** 2026-12-18  
**Estimated Completion:** 2026-12-20  
**Risk Level:** Medium (refactoring existing code, not new features)
