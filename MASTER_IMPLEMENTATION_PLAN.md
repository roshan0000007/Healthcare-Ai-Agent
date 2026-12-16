# Master Implementation Plan - Healthcare Receptionist

**Status**: Phase 1 - Audit Complete  
**Date**: December 15, 2026  
**Goal**: Production-ready healthcare receptionist with OPD, appointment booking, and service matching

---

## PHASE 1: ROOT CAUSE ANALYSIS

### Issues Identified

1. **Service Extraction Premature Attempt**
   - Issue: Booking intent detected but service extraction attempted without caller providing service
   - Root Cause: `booking_workflow_orchestrator.py` tries to extract service immediately after detecting booking intent
   - Fix: Implement intent detection → ask "which service" → extract service response

2. **Booking Context Loss**
   - Issue: Conversation context lost between turns
   - Root Cause: Redis session not properly maintained across conversation orchestrator and booking orchestrator
   - Fix: Unified Redis booking state using call_id as key

3. **Flask App Context Missing**
   - Issue: Database operations outside application context
   - Root Cause: Patient lookup and booking services not wrapped with `app.app_context()`
   - Fix: Use existing `app` import and wrap database calls

4. **Intent Router Returning None**
   - Issue: 'NoneType' object has no attribute 'get'
   - Root Cause: `intent_router.py` returning None instead of structured result
   - Fix: Always return valid structure, never None

5. **Service Alias Matching**
   - Issue: Caller says "CBC" but system doesn't match to service
   - Root Cause: No centralized alias registry
   - Fix: Create dynamic alias engine from database

6. **Caller Number Usage**
   - Issue: Hardcoded test numbers or missing caller numbers
   - Root Cause: Not extracting from Asterisk ARI channel metadata
   - Fix: Use actual call metadata throughout

---

## PHASE 2: IMPLEMENTATION SEQUENCE

### Stage 1: Intent Detection & Routing (Day 1)
1. Create centralized intent detector (Phase 2 from requirements)
2. Fix intent router to never return None (Phase 12)
3. Implement English & Hindi alias engine (Phases 2-3)

### Stage 2: Booking State Management (Day 1)
1. Fix Flask app context (Phase 8)
2. Create unified Redis booking session (Phase 9)
3. Implement booking state machine (Phase 5)

### Stage 3: Patient & Service Matching (Day 2)
1. Patient lookup using actual caller number (Phase 5.3)
2. Service matching with aliases (Phase 3)
3. Slot availability checking (Phase 6)

### Stage 4: Database Persistence (Day 2)
1. Implement patient persistence (Phase 7)
2. Implement booking persistence (Phase 7)
3. Implement slot reservation (Phase 7)

### Stage 5: Natural Conversation (Day 3)
1. Implement turn-by-turn field collection (Phase 5)
2. Context-aware response generation (Phase 4)
3. Natural Hindi/English receptionist tone (Phase 10)

### Stage 6: Testing & Refinement (Day 3)
1. Run 18 test scenarios (Phase 13)
2. Fix issues found
3. Verify database persistence

---

## CRITICAL IMPLEMENTATION FILES

### New Files to Create
1. `src/services/intent_detector.py` - Centralized intent detection
2. `src/services/alias_engine.py` - Dynamic service alias matching
3. `src/services/hindi_entity_extractor.py` - Hindi/English entity extraction
4. `src/db/booking_repository.py` - Database access layer for bookings

### Files to Modify
1. `src/handlers/conversation_orchestrator.py` - Add intent routing before booking
2. `src/services/booking_workflow_orchestrator.py` - Fix immediate service extraction
3. `src/handlers/dtmf_selection_flow.py` - Ensure proper caller number passing
4. `src/services/patient_lookup_service.py` - Add app context wrapper
5. `src/routing/intent_router.py` - Never return None
6. `src/llm/orchestrator.py` - Routing decision logic

---

## DATABASE SCHEMA REVIEW

### Expected Tables (Verify These Exist)
- `patients` - Patient records
- `bookings` - Booking records
- `slots` - Available appointment slots
- `services` / `tests` / `packages` - Service definitions
- `service_aliases` - Service name variations

### Migrations Needed
- Add `service_aliases` table if missing
- Add columns to `bookings` if missing (collection_type, collection_address, etc.)

---

## CRITICAL IMPLEMENTATION RULES

✅ **DO**:
- Use actual Asterisk caller number
- Implement app context for database operations
- Create structured intent responses
- Use transactional database writes
- Persist booking state to Redis
- Maintain context across conversation turns
- Ask one question at a time
- Use real slot availability

❌ **DON'T**:
- Hardcode test numbers
- Create duplicate patients
- Extract service without caller providing it
- Use LLM for final authority on database writes
- Invent services or slots
- Mix booking and information queries
- Lose context between turns

---

## SUCCESS CRITERIA

After implementation:
- [ ] TEST 1: Generic booking works (Ask for service)
- [ ] TEST 2: Booking with service works (Detect CBC, start booking)
- [ ] TEST 4: OPD information works (Don't start booking)
- [ ] TEST 6: Home sample detected (Match alias)
- [ ] TEST 11: New patient booking creates patient + booking record
- [ ] TEST 12: Existing patient reuses patient_id
- [ ] TEST 13: Slot unavailable → offer alternatives
- [ ] TEST 14: Context maintained across 5 turns
- [ ] All database writes atomic and consistent

---

Generated: December 15, 2026
