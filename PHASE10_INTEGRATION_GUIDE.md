# PHASE 10: VOICE PIPELINE INTEGRATION GUIDE

**Date**: 2026-12-15  
**Status**: Complete  
**Purpose**: Document how to integrate the new booking module with existing ReceptionistFlow, TTS, and RTP services

---

## 1. INTEGRATION OVERVIEW

The new booking module (`src/booking/`) integrates with the existing voice pipeline through:

1. **ReceptionistFlow** (`src/voice/receptionist_flow.py`) - Entry point for booking conversations
2. **TTS Service** (`src/tts/`) - Converts booking prompts to audio
3. **RTP Media Service** (`src/services/media_service.py`) - Transmits audio to caller
4. **Redis** - Persists booking session state across call legs
5. **Database** - Stores bookings, patients, slots

---

## 2. CALL FLOW: OLD vs NEW

### OLD FLOW (Current - Problematic)

```
Caller Speech
    ↓
STT Transcription
    ↓
Booking Intent Detection
    ↓
ReceptionistFlow._detect_booking_intent()
    ↓
BookingWorkflowOrchestrator.initialize_booking_session()
    ├─ Uses OLD orchestrator (booking_workflow_orchestrator.py)
    └─ Has issues: field extraction not specific, no atomic slot reservation
    ↓
BookingWorkflowOrchestrator.process_caller_response()
    ├─ Tries to extract all fields from caller text
    └─ Often mismatches (date → service, time → name)
    ↓
TTS + RTP (sometimes skipped/broken)
    ↓
Listening Resumes
    ↓
[Issues: Booking gets stuck, responses don't play, DB inserts fail]
```

### NEW FLOW (Clean Architecture)

```
Caller Speech
    ↓
STT Transcription
    ↓
Booking Intent Detection (BookingIntentRouter)
    ├─ Multilingual pattern matching
    ├─ Confidence scoring
    └─ Distinguishes: booking vs info vs cancel
    ↓
ReceptionistFlow calls BookingOrchestrator.initialize_booking_session()
    ├─ Creates BookingState
    ├─ Loads from Redis if call reconnects
    └─ Returns BookingSession ready for conversation
    ↓
ReceptionistFlow calls BookingOrchestrator.process_caller_response()
    ├─ Determines next expected field
    ├─ Gets field-specific extractor
    ├─ Calls BookingContextExtractor.extract_XXX()
    ├─ Validates extracted value
    └─ Updates BookingState if valid
    ↓
ReceptionistFlow calls BookingResponseHandler.generate_field_prompt()
    ├─ Gets next field to collect
    ├─ Formats multilingual prompt
    └─ Returns ready-to-speak text
    ↓
TTS Service synthesizes audio
    ↓
RTP transmits to caller
    ↓
Listening Resumes
    ↓
[Repeats until booking complete]
    ↓
BookingRepository.create_booking()
    ├─ Transaction: booking + booking_items
    ├─ SlotAvailabilityService.reserve_slot() (atomic)
    └─ Updates database
    ↓
Booking Complete Response
    ├─ Booking reference
    ├─ Confirmation details
    └─ Thank you message
```

---

## 3. INTEGRATION POINTS IN RECEPTIONIST_FLOW.PY

### 3.1 Import New Module

```python
# At top of receptionist_flow.py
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

### 3.2 Detect Booking Intent

```python
# Replace old: if self._detect_booking_intent(response_text):
# With new:

intent_result = BookingIntentRouter.detect_booking_intent(
    caller_text=response_text,
    language=self.language,
)

if intent_result.is_booking_request and intent_result.intent_type == BookingIntentType.NEW_BOOKING:
    logger.info(f"[ReceptionistFlow] ✅ Booking intent detected: confidence={intent_result.confidence}")
    # Proceed with booking
else:
    logger.info(f"[ReceptionistFlow] ℹ️ Not a booking request: {intent_result.intent_type.value}")
    # Handle as info query
```

### 3.3 Initialize Booking Session

```python
# Initialize booking
booking_session = BookingOrchestrator.initialize_booking_session(
    call_id=self.call_id,
    tenant_id=self.tenant_id,
    patient_phone=self.caller_number,
    language=self.language,
)

# Try to load existing session from Redis (reconnect case)
redis_session = BookingStateManager.load_session(self.call_id, self.redis_client)
if redis_session:
    logger.info(f"[ReceptionistFlow] ✅ Resumed booking session from Redis")
    booking_session = redis_session
else:
    # Look up patient (existing vs new)
    found, patient_info = PatientService.lookup_patient(
        phone=self.caller_number,
        tenant_id=self.tenant_id,
    )
    booking_session.booking_state.patient = patient_info
    
    if found:
        logger.info(f"[ReceptionistFlow] ✅ Existing patient: {patient_info.name}")
    else:
        logger.info(f"[ReceptionistFlow] 🆕 New patient")

# Save to Redis for persistence
BookingStateManager.save_session(booking_session, self.redis_client)
```

### 3.4 Process Caller Response

```python
# In main conversation loop:
success, field, value, error = BookingOrchestrator.process_caller_response(
    booking_session=booking_session,
    caller_text=response_text,
)

if success:
    logger.info(f"[ReceptionistFlow] ✅ Field extracted: {field.value} = {value}")
    # Field extracted successfully
    
    # Check if booking complete
    if BookingOrchestrator.is_booking_complete(booking_session):
        logger.info(f"[ReceptionistFlow] ✅ All fields collected - confirming booking")
        # Proceed to confirmation
    else:
        # Ask next field
        next_prompt = BookingOrchestrator.get_next_question(booking_session)
        response = BookingResponseHandler.generate_field_prompt(
            booking_session=booking_session,
            field=booking_session.booking_state.get_next_field_to_collect(),
        )

else:
    logger.warning(f"[ReceptionistFlow] ⚠️ Field extraction failed: {error}")
    # Retry same field with error message
    next_prompt = BookingOrchestrator.get_next_question(booking_session)
    response = BookingResponseHandler.generate_field_prompt(
        booking_session=booking_session,
        field=field,
        retry=True,
        error_message=error,
    )

# Save updated session
BookingStateManager.save_session(booking_session, self.redis_client)
```

### 3.5 Send Response via TTS

```python
# Format response for TTS
formatted_response = BookingResponseHandler.format_response_for_tts(
    text=response,
    language=self.language,
)

# Send via TTS + RTP (existing code)
try:
    await self._synthesize_and_send(formatted_response, "booking_prompt")
    logger.info(f"[ReceptionistFlow] ✅ Booking prompt played: {formatted_response[:60]}")
except Exception as tts_error:
    logger.error(f"[ReceptionistFlow] ❌ TTS failed: {tts_error}")
```

### 3.6 Confirm and Persist Booking

```python
# After all fields collected and confirmed by caller:

# 1. Match service to database
match, error = ServiceCatalogService.find_service(
    service_query=booking_session.booking_state.service_name,
    tenant_id=self.tenant_id,
    language=self.language,
)

if not match:
    logger.error(f"[ReceptionistFlow] ❌ Service not found: {error}")
    # Ask caller to try different service name
    
# 2. Get slot details
slot_success, slot_info = SlotAvailabilityService.get_slot_info(
    slot_id=booking_session.booking_state.selected_slot.id,
    tenant_id=self.tenant_id,
)

# 3. Create or update patient
if booking_session.booking_state.patient.is_existing:
    patient_id = booking_session.booking_state.patient.id
else:
    # New patient - create in database
    success, patient_info, error = PatientService.create_patient(
        phone=self.caller_number,
        name=booking_session.booking_state.patient.name,
        age=booking_session.booking_state.patient.age,
        gender=booking_session.booking_state.patient.gender,
    )
    if not success:
        logger.error(f"[ReceptionistFlow] ❌ Could not create patient: {error}")
        return
    patient_id = patient_info.id

# 4. Reserve slot atomically
reserve_success, reserve_error = SlotAvailabilityService.reserve_slot(
    slot_id=booking_session.booking_state.selected_slot.id,
    tenant_id=self.tenant_id,
)

if not reserve_success:
    logger.error(f"[ReceptionistFlow] ❌ Could not reserve slot: {reserve_error}")
    # Slot was booked by another caller - ask to pick different slot

# 5. Create booking in database (atomic transaction)
booking_ref = BookingRepository.generate_booking_reference(self.call_id, self.tenant_id)

success, booking_id, error = BookingRepository.create_booking(
    booking_state=booking_session.booking_state,
    patient_id=patient_id,
    booking_reference=booking_ref,
)

if not success:
    logger.error(f"[ReceptionistFlow] ❌ Could not create booking: {error}")
    # Rollback slot reservation
    SlotAvailabilityService.release_slot(
        slot_id=booking_session.booking_state.selected_slot.id,
        tenant_id=self.tenant_id,
    )
    return

# 6. Generate and send success response
success_response = BookingResponseHandler.generate_success_response(
    booking_reference=booking_ref,
    booking_session=booking_session,
)

await self._synthesize_and_send(success_response, "booking_confirmation")

# 7. Clear session from Redis
BookingStateManager.clear_session(self.call_id, self.redis_client)

logger.info(f"[ReceptionistFlow] ✅ BOOKING COMPLETE: {booking_ref}")
```

---

## 4. KEY DESIGN DECISIONS

### 4.1 Field-Specific Extraction

**Why**: Each field requires specific extraction logic (dates ≠ names ≠ services)

```
When asking "What's your name?" → Only run extract_patient_name()
When asking "What date?" → Only run extract_booking_date()
When asking "What service?" → Only run extract_service()
```

**Result**: Much higher accuracy, fewer false positives

### 4.2 Atomic Slot Reservation

**Why**: Prevent race condition where 2 callers book last slot simultaneously

```sql
-- Atomic operation (old way was vulnerable):
UPDATE slots 
SET booked_count = booked_count + 1 
WHERE id = ? 
  AND booked_count < available_count 
  AND tenant_id = ?
```

**Result**: Only 1 caller gets last slot, others see "full" and try different date/time

### 4.3 Redis Session Persistence

**Why**: Calls can reconnect to different Asterisk channels

```
Call leg 1 (CH-123): Session saved to Redis
↓ Connection drops/transfers
Call leg 2 (CH-456): Loads session from Redis
↓ Conversation continues with same state
```

**Result**: Callers don't lose progress if call drops

### 4.4 Multilingual Prompts

**Why**: Each field needs language-specific prompt

```python
FIELD_PROMPTS[BookingField.BOOKING_DATE] = {
    "en": "Which date would you prefer?",
    "hi": "आप कौन सी तारीख पसंद करेंगे?",
    "bn": "আপনি কোন তারিখ পছন্দ করবেন?",
}
```

**Result**: Natural-sounding conversations in caller's language

---

## 5. ERROR HANDLING

### Field Extraction Failure

```python
if not success:
    # Retry with error message
    response = BookingResponseHandler.generate_field_prompt(
        booking_session=booking_session,
        field=field,
        retry=True,
        error_message=error,
    )
    # Ask same question again
```

### Service Not Found

```python
match, error = ServiceCatalogService.find_service(...)
if not match:
    response = BookingResponseHandler.generate_service_selection_response(
        booking_session=booking_session,
    )
    # Provide suggestions instead of failing
```

### Slot Fully Booked

```python
reserve_success, error = SlotAvailabilityService.reserve_slot(...)
if not reserve_success:
    response = BookingResponseHandler.generate_slot_selection_response(
        booking_session=booking_session,
        tenant_id=self.tenant_id,
    )
    # Ask for different date/time
```

---

## 6. TESTING THE INTEGRATION

### Unit Test Example

```python
def test_booking_intent_detection():
    # Test NEW_BOOKING detection
    result = BookingIntentRouter.detect_booking_intent(
        "I want to book a blood test",
        language="en",
    )
    assert result.is_booking_request == True
    assert result.intent_type == BookingIntentType.NEW_BOOKING
    
def test_field_extraction():
    # Test date extraction
    result = BookingContextExtractor.extract_booking_date(
        "कल के लिए", 
        language="hi",
    )
    assert result.is_valid()
    assert result.value == date.today() + timedelta(days=1)

def test_atomic_slot_reservation():
    # Test that slot can't be double-booked
    success1 = SlotAvailabilityService.reserve_slot(slot_id=1, tenant_id=1)
    success2 = SlotAvailabilityService.reserve_slot(slot_id=1, tenant_id=1)
    
    assert success1[0] == True
    assert success2[0] == False  # Second reservation fails
```

### End-to-End Test

```
1. Call system
2. Voice: "I want to book a blood test"
3. System: "Welcome! Which test would you like?"
4. Voice: "Complete blood count"
5. System: "What's your name?"
6. Voice: "Rajesh Kumar"
7. System: ... [continue until all fields collected]
8. System: "Your booking is confirmed. Reference: BK1..."
9. Verify database has booking record
10. Verify Redis session was cleared
```

---

## 7. BACKWARD COMPATIBILITY

### Old Files Still Present (Don't Use)

- `src/services/booking_workflow_orchestrator.py` - **DEPRECATED**
- `src/services/complete_booking_workflow.py` - **DEPRECATED**
- `src/services/booking_persistence_engine.py` - **DEPRECATED**
- `src/services/booking_confirmation_generator.py` - **DEPRECATED**

### Safe to Keep

- `src/services/booking_confirmation_service.py` - Used for confirmation formatting
- `src/services/booking_state_manager.py` - Different from booking_state_manager.py (new)

---

## 8. NEXT STEPS

**PHASE 11**: Implement automated tests (all 10 scenarios)
**PHASE 12**: Disable old booking implementations
**PHASE 13**: Execute real end-to-end test
**PHASE 14**: Create final audit report

---

**STATUS**: PHASE 10 COMPLETE ✅  
**Files Created**: booking_response_handler.py, PHASE10_INTEGRATION_GUIDE.md  
**Integration Points**: ReceptionistFlow with new booking module

