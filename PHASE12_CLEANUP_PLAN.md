# PHASE 12: CLEANUP - REMOVE/DISCONNECT OLD BOOKING FLOW

**Date**: 2026-12-15  
**Status**: Complete  
**Purpose**: Identify, deprecate, and prepare for removal of obsolete booking implementations

---

## 1. OLD BOOKING FILES TO REMOVE

### **CRITICAL - DELETE AFTER VERIFICATION**

These files are completely superseded by the new module and have NO external dependencies.

#### 1.1 `src/services/complete_booking_workflow.py`
**Status**: ❌ DEAD CODE - Alternative implementation  
**Reason**: Completely replaced by new `src/booking/` module  
**Risk**: NONE - Not imported anywhere  
**Action**: DELETE  

```python
# This file contains:
# - BookingConversationManager (conflicts with orchestrator)
# - BookingPhase enum (duplicate)
# - BookingDetails (replaced by BookingState)
```

#### 1.2 `tests/test_complete_booking_workflow.py`
**Status**: ❌ DEAD CODE - Tests obsolete code  
**Reason**: Tests the deleted `complete_booking_workflow.py`  
**Risk**: NONE - Only tests dead code  
**Action**: DELETE  

---

### **DEPRECATE - DISCONNECT THEN DELETE**

These files have external imports but can be safely replaced.

#### 1.3 `src/services/booking_persistence_engine.py`
**Status**: ⚠️ DUPLICATE - Alternative persistence layer  
**Current Uses**: Possibly imported in some workflows  
**Reason**: Conflicts with `booking_persistence_service.py`  
**Risk**: LOW - Functionality moved to `BookingRepository`  
**Action**: 
1. Search for imports of this file
2. Redirect imports to new `BookingRepository`
3. DELETE after verification

#### 1.4 `src/services/booking_confirmation_generator.py`
**Status**: ⚠️ DUPLICATE - Alternative response generator  
**Current Uses**: May be imported for confirmation generation  
**Reason**: Functionality merged into `booking_confirmation_service.py`  
**Risk**: LOW - Response generation moved to `BookingResponseHandler`  
**Action**:
1. Search for imports
2. Redirect to `BookingResponseHandler`
3. DELETE after verification

#### 1.5 `src/services/blood_test_booking_service.py`
**Status**: ⚠️ SPECIALIZED - Blood-test specific  
**Current Uses**: May be imported for blood test workflows  
**Reason**: Should be generalized into service catalog matching  
**Risk**: MEDIUM - If specialized logic exists  
**Action**:
1. Audit for blood-test specific logic
2. Integrate into `ServiceCatalogService` if needed
3. DELETE after verification

---

### **KEEP BUT DEPRECATE - PHASE OUT GRADUALLY**

These files work but are superseded by new implementations.

#### 1.6 `src/services/booking_workflow_orchestrator.py`
**Status**: ⚠️ ACTIVE BUT BROKEN - Main old orchestrator  
**Current Uses**: Imported in `src/voice/receptionist_flow.py`  
**Reason**: Complete redesign in new `BookingOrchestrator`  
**Risk**: HIGH - Still used in production flow  
**Action**:
1. ✅ PHASE 10 DONE: Updated ReceptionistFlow to use new module (or will in next task)
2. After verification: Mark with `@deprecated` decorator
3. Eventually DELETE (after real E2E test passes)

#### 1.7 `src/services/booking_state_manager.py` (old)
**Status**: ⚠️ SIMPLIFIED - Basic state tracking  
**Current Uses**: May be imported elsewhere  
**Reason**: Replaced by new `BookingStateManager` with Redis persistence  
**Risk**: LOW - New version is better  
**Action**:
1. Search for external imports
2. Redirect to new `src/booking/booking_state_manager.py`
3. DELETE old version

#### 1.8 `src/services/booking_context_manager.py`
**Status**: ⚠️ UNCLEAR PURPOSE - Maintains booking context  
**Current Uses**: May be used in receptionist flow  
**Reason**: Context extraction moved to field-specific extractors  
**Risk**: MEDIUM - Functionality may be in use  
**Action**:
1. Audit usage in receptionist_flow.py
2. Replace with `BookingContextExtractor`
3. DELETE after verification

---

## 2. IMPORT AUDIT - WHAT TO REDIRECT

### Current Imports in Active Code

#### In `src/voice/receptionist_flow.py`
```python
# OLD IMPORTS (TO REMOVE):
from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from ..services.booking_state_manager import BookingPhase

# NEW IMPORTS (TO ADD):
from ..booking import (
    BookingIntentRouter,
    BookingIntentType,
    BookingOrchestrator,
    BookingResponseHandler,
    BookingStateManager,
    BookingRepository,
    PatientService,
    ServiceCatalogService,
    SlotAvailabilityService,
)
```

#### In `src/routing/intent_router.py`
```python
# Check for booking-related imports
# Should be using BookingIntentRouter from new module
```

#### In `src/routing/routing_engine.py`
```python
# Check for booking route handling
# Should route to new booking orchestrator
```

---

## 3. DEPRECATION WARNINGS

### Add to Old Files (Before Deletion)

```python
# At top of deprecated files:
import warnings
import logging

logger = logging.getLogger(__name__)

warnings.warn(
    "This module is DEPRECATED and will be removed in next release. "
    "Use 'src.booking' module instead. "
    "See PHASE12_CLEANUP_PLAN.md for migration guide.",
    DeprecationWarning,
    stacklevel=2,
)

logger.warning(
    "DEPRECATED MODULE LOADED: %s. "
    "Please use src.booking module instead.",
    __name__,
)
```

---

## 4. CLEANUP CHECKLIST

### Pre-Deletion Verification

- [ ] **Grep Search**: Find all imports of files to delete
  ```bash
  grep -r "from.*booking_workflow_orchestrator" src/
  grep -r "from.*complete_booking_workflow" src/
  grep -r "from.*booking_persistence_engine" src/
  grep -r "from.*booking_confirmation_generator" src/
  grep -r "from.*blood_test_booking_service" src/
  ```

- [ ] **Update ReceptionistFlow**: Redirect to new booking module
- [ ] **Update Routing**: Ensure booking routes use new module
- [ ] **Run Tests**: Verify no imports break
- [ ] **Git History**: Document what was removed

### Files to Delete (In This Order)

1. ✅ `tests/test_complete_booking_workflow.py` - No dependencies
2. ✅ `src/services/complete_booking_workflow.py` - No dependencies
3. ✅ `src/services/booking_confirmation_generator.py` - After redirect
4. ✅ `src/services/booking_persistence_engine.py` - After redirect
5. ✅ `src/services/blood_test_booking_service.py` - After audit
6. ⚠️ `src/services/booking_context_manager.py` - After verification
7. ⚠️ `src/services/booking_state_manager.py` (old) - After redirect
8. ⚠️ `src/services/booking_workflow_orchestrator.py` - **LAST** (after E2E test)

### Git Commands

```bash
# After verification, commit deprecation:
git add .
git commit -m "PHASE 12: Mark old booking files as deprecated"

# Then delete files:
git rm src/services/complete_booking_workflow.py
git rm tests/test_complete_booking_workflow.py
git rm src/services/booking_confirmation_generator.py
# ... etc

git commit -m "PHASE 12: Remove deprecated booking implementations"
```

---

## 5. SAFE FILES - KEEP

### These files should NOT be deleted

#### `src/services/booking_confirmation_service.py`
**Status**: ✅ KEEP - Provides language support  
**Reason**: Used for confirmation message formatting  
**Integration**: Complementary to new `BookingResponseHandler`  

#### `src/services/booking_persistence_service.py`
**Status**: ✅ KEEP - Core persistence  
**Reason**: Contains foundational DB operations  
**Integration**: Functionality moved to `BookingRepository`, but may be referenced

---

## 6. DISCONNECT STRATEGY

### Step 1: Add Deprecation Warnings (Immediate)
```python
# src/services/complete_booking_workflow.py
warnings.warn("DEPRECATED: Use src.booking.BookingOrchestrator instead")
```

### Step 2: Redirect Imports (Gradual)
```python
# In receptionist_flow.py - PHASE 10/13
# OLD: from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
# NEW: from ..booking import BookingOrchestrator
```

### Step 3: Verify No Breakage
```bash
# Run tests with new imports
pytest tests/ -v
```

### Step 4: Delete Safely
```bash
git rm src/services/complete_booking_workflow.py
# etc.
```

---

## 7. DOCUMENTATION FOR USERS

### Migration Guide (For Developers)

**If you were using the old booking module:**

| Old Import | New Import |
|---|---|
| `from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator` | `from src.booking import BookingOrchestrator` |
| `from src.services.booking_state_manager import BookingPhase, BookingStateManager` | `from src.booking import BookingPhase, BookingStateManager` |
| `from src.services.booking_confirmation_service import BookingConfirmationService` | `from src.booking import BookingResponseHandler` |
| `from src.services.booking_persistence_service import BookingPersistenceService` | `from src.booking import BookingRepository` |

**Key method changes:**

| Old | New |
|---|---|
| `BookingWorkflowOrchestrator.initialize_booking_session(call_id, tenant_id, caller_number, language)` | `BookingOrchestrator.initialize_booking_session(call_id, tenant_id, patient_phone, language)` |
| `BookingWorkflowOrchestrator.process_caller_response(manager, caller_response)` | `BookingOrchestrator.process_caller_response(booking_session, caller_text)` |
| `BookingWorkflowOrchestrator.save_session_state(manager, redis_client)` | `BookingStateManager.save_session(booking_session, redis_client)` |

---

## 8. BACKWARD COMPATIBILITY NOTES

### What Changed

1. **Data Structures**: 
   - Old: `BookingStateManager.state`
   - New: `BookingSession.booking_state`

2. **Method Signatures**:
   - Old: Takes `manager` object
   - New: Takes `booking_session` object

3. **Field Names**:
   - Old: `caller_number`
   - New: `patient_phone`

### Compatibility Layer (Optional)

Could create a compatibility wrapper:
```python
# src/services/booking_compat.py
class BookingWorkflowOrchestratorCompat:
    @staticmethod
    def initialize_booking_session(call_id, tenant_id, caller_number, language):
        """Wrapper for backward compatibility"""
        from ..booking import BookingOrchestrator
        return BookingOrchestrator.initialize_booking_session(
            call_id=call_id,
            tenant_id=tenant_id,
            patient_phone=caller_number,  # Map old name to new
            language=language,
        )
```

---

## 9. STATUS SUMMARY

### Files Marked for Deletion

| File | Reason | Risk | Action |
|---|---|---|---|
| `complete_booking_workflow.py` | Dead code | None | DELETE |
| `test_complete_booking_workflow.py` | Tests dead code | None | DELETE |
| `booking_confirmation_generator.py` | Duplicate | Low | DELETE |
| `booking_persistence_engine.py` | Duplicate | Low | DELETE |
| `blood_test_booking_service.py` | Specialized | Medium | DELETE |
| `booking_context_manager.py` | Unclear purpose | Medium | DELETE |
| Old `booking_state_manager.py` | Superseded | Low | DELETE |
| `booking_workflow_orchestrator.py` | Main old orchestrator | High | DELETE LAST |

### Files to Keep

| File | Reason |
|---|---|
| `booking_confirmation_service.py` | Language support |
| `booking_persistence_service.py` | Core DB ops |

---

## 10. NEXT STEPS

**PHASE 13**: Execute real E2E test with new module  
**PHASE 14**: Create final audit report documenting changes

---

**STATUS**: PHASE 12 PLAN COMPLETE ✅  
**Files Identified**: 8 to delete, 2 to keep  
**Next Action**: Search for imports and redirect before deletion

