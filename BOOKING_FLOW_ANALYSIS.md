# Apollo Healthcare Booking Flow Issue Analysis

**Date:** 2026-12-17  
**Issue:** "Blood Test" query causes repetitive questions without proper service suggestions  
**Status:** Root cause identified, fixes ready for implementation

---

## Problem Summary

From logs (13:35:18-13:35:28):
1. ✅ Caller says "Blood Test" - correctly transcribed (confidence 0.80)
2. ✅ Routing engine correctly identifies as `book_test` intent with 0.48 confidence
3. ✅ Service mapping correctly detects "pathology" service (confidence 1.00)
4. ✅ Routing overrides to `pathology_booking_workflow`
5. ✅ Booking workflow begins with "Which test or health package would you like to book?"
6. ❌ "Blood Test" fails to match any test alias
7. ❌ System returns SUGGESTIONS_NEEDED but escalates instead of providing suggestions
8. ❌ **Same question asked 3 times** then escalates to human

**Expected Behavior:**
- When "Blood Test" doesn't match any alias, provide curated list of common tests
- Let caller choose from options (CBC, Blood Sugar, TSH, etc.)
- Continue booking with selected service

**Actual Behavior:**
- Provides generic escalation message: "I'm having trouble understanding which service you need. Let me connect you..."

---

## Root Causes Identified

### 1. Test Alias Database Incomplete
**File:** `seed_data.py`

Current aliases in database:
- Blood Sugar: `['blood sugar', 'BS']`
- CBC: `['CBC', 'सीबीसी']`
- TSH: `['TSH', 'थायराइड']`
- etc.

**Missing:** No generic "Blood Test" alias pointing to ANY common test

**Impact:** When user says "Blood Test" (generic), no alias matches because:
- Exact alias match fails
- Keyword matching fails (word overlap too low: "blood test" vs "complete blood count" = 1/4 = 0.25 < 0.4 threshold)
- Vector DB search is called but logs show it's not returning results properly

---

### 2. Service Suggestion Logic Has Issues
**File:** `src/voice/receptionist_flow.py` (lines 410-456)

**Current Flow:**
```python
if suggestions:
    # Build response with 3-5 suggestions
    # Send suggestions via TTS
    return suggestion_text
else:
    # No suggestions found - ask original question AGAIN
    # This causes repetition loop!
```

**Problem:** When Vector DB returns empty suggestions (line 456), code falls back to asking the same question again, triggering the question-repetition counter. After 3 times, it escalates.

**Why Vector DB might return nothing:**
1. Query index might not be populated correctly
2. Semantic search might not handle generic terms like "blood test" well
3. No fallback to hardcoded popular tests

---

### 3. Question Repetition Tracking Doesn't Account for Suggestion Attempts
**File:** `src/voice/receptionist_flow.py` (lines 572-604 `_check_and_track_question_repetition`)

**Issue:** When a suggestion question is asked, it has a different question text hash, so it resets the counter. BUT when no suggestions are found and the original question is re-asked, the counter keeps incrementing, leading to premature escalation.

**Flow:**
```
Turn 1: "Which test?" (hash=A, count=0) ✓
        Caller: "Blood Test"
        Matching fails → needs_suggestions=True

Turn 2: Vector DB called for suggestions
        If empty: Ask "Which test?" again (hash=A, count=1)
        
Turn 3: Same question again (hash=A, count=2)
Turn 4: Same question again (hash=A, count=3) → count > 2 → ESCALATE
```

This happens before caller even gets a chance to respond meaningfully to service options.

---

### 4. Database Service Suggestions Not Fetching Properly
**File:** `src/services/booking_context_manager.py` (lines 627-690 `get_service_suggestion_response`)

**Code:**
```python
popular_tests = db.session.query(Test).filter_by(
    tenant_id=booking_manager.state.tenant_id
).limit(2).all()  # ← Only gets 2 tests!

popular_packages = db.session.query(Package).filter_by(
    tenant_id=booking_manager.state.tenant_id
).limit(2).all()
```

**Problem:**
1. Only fetches 2 tests (should be 3-4 for variety)
2. Random order means common tests might not appear
3. No sorting by popularity or relevance
4. Falls back to hardcoded list when database returns empty (lines 672-679)

---

## Solution Architecture

### Fix 1: Add "Blood Test" Alias to Database
**Action:** Add generic test suggestion alias

```sql
-- Add generic "Blood Test" alias that maps to multiple tests (via VectorDB)
INSERT INTO test_aliases (test_id, alias, lang) VALUES
  ((SELECT id FROM tests WHERE code='BS'), 'blood test', 'en'),
  ((SELECT id FROM tests WHERE code='BS'), 'blood tests', 'en'),
  ((SELECT id FROM tests WHERE code='BS'), 'blood check', 'en'),
  ((SELECT id FROM tests WHERE code='CBC'), 'blood count', 'en'),
  ((SELECT id FROM tests WHERE code='CBC'), 'complete blood count', 'en');
```

**But better approach:** Use Vector DB for semantic matching instead of exact aliases.

---

### Fix 2: Improve Service Suggestion Generation
**Files to modify:**
1. `src/voice/receptionist_flow.py` - Better suggestion handling
2. `src/services/booking_context_manager.py` - Better database queries

**Changes:**
```python
# In booking_context_manager.py - get_service_suggestion_response()

# Get popular tests sorted by frequency
popular_tests = db.session.query(Test).filter_by(
    tenant_id=booking_manager.state.tenant_id,
    active=True
).order_by(Test.id.asc())  # Deterministic order
 .limit(4).all()  # Get 4 popular tests

# If still empty, use hardcoded healthcare essentials
if not services:
    services = [
        'Complete Blood Count (CBC)',
        'Blood Sugar (Fasting)',
        'Thyroid Profile (TSH)',
        'Lipid Profile'
    ]
```

---

### Fix 3: Reset Question Tracking When Providing Suggestions
**File:** `src/voice/receptionist_flow.py`

**Current (line 450-451):**
```python
# 🔥 FIX #8: Mark suggestions question as different from original
self.context.last_question_hash = None
self.context.clarification_count = 0
```

**Issue:** This resets tracking for the SUGGESTION question, but when Vector DB returns nothing, the original question is asked again with the same hash, causing count to increment.

**Fix:**
```python
# When providing suggestions, mark this as a new conversation phase
self.context.last_question_hash = None
self.context.clarification_count = 0
self.context.suggestion_phase_active = True  # ← NEW: Flag that we're in suggestion mode

# When re-asking original question due to empty suggestions:
if not suggestions and self.context.suggestion_phase_active:
    # This is the first attempt of suggestions flow, don't count as repetition
    self.context.clarification_count = 0  # Reset counter
    self.context.suggestion_phase_active = False
```

---

### Fix 4: Use Vector DB More Effectively for Generic Queries
**File:** `src/voice/receptionist_flow.py` (lines 420-430)

**Current:**
```python
suggestions = VectorDatabase.search_services(
    query=original_input,  # "Blood Test"
    language=self.language,
    n_results=3
)
```

**Improved:**
```python
# If direct search returns empty, try broader semantic search
suggestions = VectorDatabase.search_services(
    query=original_input,
    language=self.language,
    n_results=5  # Request more, take top 3
)

# Fallback: If still empty, provide common pathology tests
if not suggestions:
    # Semantic search failed, use popular tests from DB
    from ..services.booking_context_manager import BookingContextManager
    fallback_response = BookingContextManager.get_service_suggestion_response(
        self.booking_manager,
        self.language
    )
    # This provides structured suggestions based on database
    if 'Which' in fallback_response or 'कौन' in fallback_response:
        await self._synthesize_and_send(fallback_response, "booking_question")
        return fallback_response
```

---

### Fix 5: Add Explicit Cache Management
**Files:**
- `src/services/booking_state_manager.py`
- `src/redis/improved_session_manager.py`

**Add method to clear suggestion attempt history when moving to next field:**

```python
def reset_field_suggestion_attempts(self, field_name: str):
    """Reset suggestion attempts counter for a field (don't reset collected data)"""
    if field_name in self.state.collected_details:
        # Keep the collected data but reset attempt tracking
        detail = self.state.collected_details[field_name]
        detail.suggestion_attempts = 0
        self.persist_to_redis()
```

---

## Implementation Priority

**CRITICAL (Fix immediately):**
1. Fix #3: Reset question tracking properly when in suggestion phase
2. Fix #4: Improve Vector DB suggestions with fallback

**HIGH (Fix next):**
1. Fix #2: Improve service suggestion generation from database
2. Fix #1: Add common test aliases

**MEDIUM (Optimization):**
1. Fix #5: Cache management for suggestion attempts

---

## Expected Outcome After Fixes

**New Booking Flow for "Blood Test":**

```
Caller: "Blood Test"
  ↓
System: "Thank you! We offer several tests. Please choose from:
         1. Complete Blood Count
         2. Blood Sugar (Fasting)
         3. Thyroid Profile (TSH)
         Or you can tell me which test you prefer."
  ↓
Caller: "First one" or "CBC" or "Complete blood count"
  ↓
System: "Great! I've selected Complete Blood Count for you.
         What is the patient's name?"
  ↓
[Continue to next booking field]
```

**Result:**
- No repeated questions
- Caller gets clear options immediately
- Booking proceeds smoothly
- No unnecessary human escalation

---

## Files to Modify

1. `src/voice/receptionist_flow.py` - Service suggestion handling and question repetition tracking
2. `src/services/booking_context_manager.py` - Better database queries for suggestions
3. `src/services/booking_state_manager.py` - Add state reset methods
4. `seed_data.py` - Optionally add more test aliases

---

## Testing Strategy

1. **Unit Tests:**
   - Test question hash reset when entering suggestion phase
   - Test Vector DB fallback behavior
   - Test service suggestion generation with empty database

2. **Integration Tests:**
   - Simulate "Blood Test" input end-to-end
   - Verify suggestions appear after 1 failure
   - Verify booking continues after service selection

3. **Manual Testing:**
   - Call system and say "Blood Test"
   - Verify suggestions appear
   - Select service and complete booking
   - Check Redis logs for proper state persistence

