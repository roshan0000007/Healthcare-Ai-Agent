# PHASE 2: ARCHITECTURE DESIGN - NEW BOOKING MODULE

**Date**: 2026-12-15  
**Status**: Complete  
**Deliverables**: 
- Module structure and file organization
- Data models (BookingState, PatientInfo, SlotInfo)
- Constants and field definitions
- Context extraction architecture

---

## 1. NEW MODULE STRUCTURE

### Directory Layout

```
src/booking/
├── __init__.py                      # Module exports
├── booking_models.py                # Data models (complete) ✅
├── booking_constants.py             # Field definitions (complete) ✅
├── booking_context_extractor.py     # Field extraction (complete) ✅
├── booking_intent_router.py         # Intent detection (PHASE 3)
├── patient_service.py               # Patient lookup/create (PHASE 4)
├── service_catalog_service.py       # Test/package matching (PHASE 6)
├── slot_availability_service.py     # Slot queries (PHASE 7)
├── booking_repository.py            # Database transactions (PHASE 8)
├── booking_validator.py             # Field validation (PHASE 7)
├── booking_state_manager.py         # Redis session tracking (PHASE 9)
├── booking_orchestrator.py          # Main workflow controller (PHASE 5)
└── booking_response_handler.py      # TTS integration (PHASE 10)
```

---

## 2. DATA MODELS (COMPLETE)

### 2.1 Core Enums

#### **BookingPhase**
Workflow phases:
- `GREETING` → `SERVICE_SELECTION` → `PATIENT_IDENTIFICATION`
- If existing: → `COLLECTION_MODE`
- If new: → `PATIENT_DEMOGRAPHICS` → `COLLECTION_MODE`
- If home: → `COLLECTION_ADDRESS`
- → `DATE_SELECTION` → `SLOT_SELECTION` → `REVIEW_AND_CONFIRM` → `BOOKING_COMPLETE`
- Error: → `BOOKING_FAILED`

#### **BookingField**
Individual fields to collect:
- `SERVICE` - Test/package name
- `PATIENT_NAME` - Name
- `PATIENT_AGE` - Age (0-120)
- `PATIENT_GENDER` - M/F/O
- `COLLECTION_MODE` - center/home
- `COLLECTION_ADDRESS` - Home address
- `COLLECTION_PIN` - PIN code
- `BOOKING_DATE` - Date (YYYY-MM-DD)
- `BOOKING_TIME` - Time (HH:MM)
- `SLOT_ID` - Selected slot ID

### 2.2 Data Classes

#### **FieldExtractionResult**
```python
@dataclass
class FieldExtractionResult:
    field: Optional[BookingField]      # Which field extracted
    value: Optional[Any]               # Extracted value
    confidence: float                  # Confidence (0-1)
    validation_error: Optional[str]    # Error if validation failed
    raw_text: str                      # Original caller text
```

**Example**:
```python
# When caller says "I'm 35"
result = BookingContextExtractor.extract_patient_age("I'm 35")
# Returns: FieldExtractionResult(
#     field=BookingField.PATIENT_AGE,
#     value=35,
#     confidence=0.95,
#     validation_error=None,
#     raw_text="I'm 35"
# )
```

#### **PatientInfo**
```python
@dataclass
class PatientInfo:
    id: Optional[int]           # DB ID
    phone: str                  # Caller phone
    name: Optional[str]         # Name
    age: Optional[int]          # Age
    gender: Optional[str]       # M/F/O
    email: Optional[str]        # Email (optional)
    address: Optional[str]      # Address
    pin_code: Optional[str]     # PIN
    city: Optional[str]         # City
    is_existing: bool           # Found in database?
```

#### **SlotInfo**
```python
@dataclass
class SlotInfo:
    id: int                     # Slot ID
    date: date                  # Slot date
    time: time                  # Slot time
    collection_type: str        # 'center' or 'home'
    available_count: int        # Available slots
    booked_count: int           # Already booked
```

#### **BookingState**
```python
@dataclass
class BookingState:
    call_id: str                        # Unique call ID
    tenant_id: int                      # Organization ID
    patient_phone: str                  # Caller phone
    language: str = "en"                # Conversation language
    phase: BookingPhase = GREETING      # Current phase
    
    # Collected fields
    service_name: Optional[str]         # Test/package
    service_id: Optional[int]           # Test ID or Package ID
    service_type: Optional[str]         # 'test' or 'package'
    
    patient: PatientInfo                # Patient details
    
    collection_mode: Optional[str]      # 'center' or 'home'
    collection_address: Optional[str]
    collection_pin: Optional[str]
    
    booking_date: Optional[date]        # Selected date
    selected_slot: Optional[SlotInfo]   # Selected slot
    
    total_amount: Optional[float]       # Total cost
    turn_count: int = 0                 # Conversation turns
    
    # Tracking
    extracted_fields: Dict[BookingField, Any]  # All extracted fields
    validation_errors: Dict[BookingField, str] # Validation errors
```

**Key Methods**:
- `get_next_field_to_collect()` - Determine next field to ask
- `is_complete()` - Check if all required fields collected
- `to_dict()` / `from_dict()` - Redis serialization

#### **BookingSession**
```python
@dataclass
class BookingSession:
    booking_state: BookingState    # Current state
    session_id: str                # Redis key
    last_activity: datetime        # Last update
```

---

## 3. FIELD EXTRACTION ARCHITECTURE

### 3.1 Field-Specific Extractors

Each field has a dedicated extractor function in `BookingContextExtractor`:

#### **extract_service(caller_text, language, tenant_id)**
- Matches against tests and packages in database
- Returns best matching test/package
- Example: "complete blood test" → test_id=5, service_type='test'

#### **extract_patient_name(caller_text, language)**
- Removes prefixes: "my name is", "मेरा नाम है"
- Validates: 2-100 chars, letters only
- Example: "My name is Rajesh" → "Rajesh"

#### **extract_patient_age(caller_text, language)**
- Finds first number
- Validates: 0-120 years
- Example: "I'm 35 years old" → 35

#### **extract_patient_gender(caller_text, language)**
- Matches keywords: male/female/other (English), पुरुष/महिला/अन्य (Hindi)
- Example: "I'm female" → "F"

#### **extract_collection_mode(caller_text, language)**
- Matches: center/clinic/lab vs home/house/doorstep
- Example: "I'd prefer home collection" → "home"

#### **extract_collection_address(caller_text, language)**
- Validates: 10-500 characters
- Returns full text as address
- Example: "123 Main Street, Apt 4B" → "123 Main Street, Apt 4B"

#### **extract_collection_pin(caller_text, language)**
- Finds number sequence 4-10 digits
- Example: "My pin is 560001" → "560001"

#### **extract_booking_date(caller_text, language)**
- Relative dates: "कल" → tomorrow, "परसों" → day after tomorrow
- Absolute dates: "15/12/2025", "15-12"
- Validates: 1-90 days ahead
- Example: "कल के लिए" → 2026-12-16 (if today is 2026-12-15)

#### **extract_booking_time(caller_text, language)**
- Time slots: "morning" → 09:00, "afternoon" → 14:30, "evening" → 18:00
- Explicit times: "2:30 PM" → 14:30
- Example: "सुबह" → "09:00"

### 3.2 Extraction Result Format

All extractors return `FieldExtractionResult`:

```python
# Success case
FieldExtractionResult(
    field=BookingField.PATIENT_AGE,
    value=35,
    confidence=0.95,
    validation_error=None,
    raw_text="I'm 35"
)

# Validation error case
FieldExtractionResult(
    field=BookingField.PATIENT_AGE,
    value=None,
    confidence=0.0,
    validation_error="Age must be 0-120 (got 150)",
    raw_text="I'm 150 years old"
)

# Parsing error case
FieldExtractionResult(
    field=BookingField.PATIENT_AGE,
    value=None,
    confidence=0.0,
    validation_error="No age number found",
    raw_text="very old"
)
```

### 3.3 Extraction Workflow

```
Caller Response
    ↓
BookingOrchestrator.process_response()
    ↓
Determine next field: booking_state.get_next_field_to_collect()
    ↓
Get extractor: get_field_extractor(BookingField.XXX)
    ↓
Extract: extractor(caller_text, language, context...)
    ↓
Return FieldExtractionResult
    ├─ If valid → Store in booking_state.extracted_fields
    ├─ If validation error → Ask same question again
    └─ If parse error → Ask same question again
```

---

## 4. CONSTANTS & FIELD DEFINITIONS

### 4.1 Field Order

**For New Patients**:
```
SERVICE → PATIENT_NAME → PATIENT_AGE → PATIENT_GENDER 
→ COLLECTION_MODE → [COLLECTION_ADDRESS + PIN if home] 
→ BOOKING_DATE → BOOKING_TIME
```

**For Existing Patients**:
```
SERVICE → COLLECTION_MODE → [COLLECTION_ADDRESS + PIN if home]
→ BOOKING_DATE → BOOKING_TIME
```

### 4.2 Field Prompts (Multilingual)

Each field has prompts in English, Hindi, Bengali:

```python
FIELD_PROMPTS[BookingField.SERVICE] = {
    "en": "Which test or health package would you like to book?",
    "hi": "आप कौन सा टेस्ट या हेल्थ पैकेज बुक करना चाहते हैं?",
    "bn": "আপনি কোন পরীক্ষা বা স্বাস্থ্য প্যাকেজ বুক করতে চান?",
}
```

### 4.3 Validation Rules

```python
VALIDATION_RULES = {
    "patient_name": {
        "min_length": 2,
        "max_length": 100,
        "pattern": r"^[a-zA-Z\s\u0900-\u097F]*$",  # Letters, spaces, Hindi
    },
    "patient_age": {
        "min": 0,
        "max": 120,
    },
    "booking_date": {
        "min_days_ahead": 1,     # Must be tomorrow or later
        "max_days_ahead": 90,    # Can't book 90+ days ahead
    },
}
```

---

## 5. INTEGRATION POINTS

### 5.1 Connection to ReceptionistFlow

```python
# In src/voice/receptionist_flow.py

# Initialize booking
booking_session = BookingOrchestrator.initialize(
    call_id=call_id,
    tenant_id=tenant_id,
    patient_phone=caller_phone,
    language=language,
)

# Process caller response
result = BookingOrchestrator.process_response(
    booking_session=booking_session,
    caller_text=response_text,
)

if result.is_valid():
    # Field extracted successfully
    # Get next question and ask
    next_q = booking_session.get_next_question()
    # Send via TTS + RTP
    
elif result.validation_error:
    # Field validation failed
    # Ask same question again with error message
```

### 5.2 Connection to Database

```python
# booking_repository.py handles all database operations
# Uses connection pool from src/core/connection_pool.py

booking_id = BookingRepository.create_booking(
    booking_state=booking_state,
    patient_id=patient_id,
)

# Atomic slot reservation
success = SlotAvailabilityService.reserve_slot(
    slot_id=slot_id,
    booking_id=booking_id,
)
```

### 5.3 Connection to Redis

```python
# booking_state_manager.py saves/loads from Redis

BookingStateManager.save(
    booking_session=booking_session,
    redis_client=redis_client,
)

booking_session = BookingStateManager.load(
    call_id=call_id,
    redis_client=redis_client,
)
```

---

## 6. PHASE BREAKDOWN

| Phase | Module | Status | Purpose |
|-------|--------|--------|---------|
| 2 | booking_models.py | ✅ COMPLETE | Core data structures |
| 2 | booking_constants.py | ✅ COMPLETE | Field definitions |
| 2 | booking_context_extractor.py | ✅ COMPLETE | Field extraction |
| 3 | booking_intent_router.py | NEXT | Detect booking intent |
| 4 | patient_service.py | PHASE 4 | Patient lookup/create |
| 5 | booking_orchestrator.py | PHASE 5 | Main workflow controller |
| 6 | service_catalog_service.py | PHASE 6 | Test/package matching |
| 7 | slot_availability_service.py | PHASE 7 | Slot queries |
| 7 | booking_validator.py | PHASE 7 | Field validation |
| 8 | booking_repository.py | PHASE 8 | Database persistence |
| 9 | booking_state_manager.py | PHASE 9 | Redis session tracking |
| 10 | booking_response_handler.py | PHASE 10 | TTS integration |

---

## 7. KEY DESIGN DECISIONS

### Decision 1: Field-Specific Extraction

**Why**: Current implementation tries to extract all fields from every caller response.
- Example: "कल के लिए" (tomorrow) → Tries service matching → Fails

**Solution**: Each field has dedicated extractor with specific patterns.
- When asking "What date?", only extract_booking_date() runs
- More accurate, fewer false positives

### Decision 2: Separation of Concerns

**Why**: Original has overlapping responsibilities.

**Solution**: Clear layers:
- `BookingOrchestrator` - Workflow control
- `BookingContextExtractor` - Field extraction
- `BookingRepository` - Database operations
- `BookingStateManager` - Session persistence
- `PatientService` - Patient operations
- `ServiceCatalogService` - Service matching
- `SlotAvailabilityService` - Slot management

### Decision 3: Redis for Session State

**Why**: Calls can span multiple Asterisk channels, need persistent state.

**Solution**: Store `BookingState` in Redis with TTL (30 minutes).
- On call reconnect, reload state
- State survives channel failures

### Decision 4: Keep Existing Database Schema

**Why**: Rewriting schema is risky, existing app depends on it.

**Solution**: Use existing schema with naming workarounds:
- `slot_date` + `slot_time` instead of `start`/`end`
- `collection_type` for mode
- `available_count` / `booked_count` for capacity

### Decision 5: Atomic Slot Reservation with MySQL

**Why**: Current UPDATE then CHECK pattern has race conditions.
- Two calls can book last slot simultaneously

**Solution**: Single atomic UPDATE with capacity check:
```sql
UPDATE slots 
SET booked_count = booked_count + 1 
WHERE id = ? 
  AND booked_count < available_count 
  AND tenant_id = ?
```

---

## 8. NEXT STEPS

**PHASE 3** (booking_intent_router.py):
- Detect booking intent from caller phrases
- Distinguish from info queries
- Route to booking orchestrator

**PHASE 4** (patient_service.py):
- Lookup patient by phone
- Create new patient if needed
- Handle phone normalization

**PHASE 5** (booking_orchestrator.py):
- Main workflow controller
- Orchestrate field extraction
- Manage phase transitions
- Call other services

---

**STATUS**: PHASE 2 COMPLETE ✅  
**Files Created**: 3 (models, constants, extractor)  
**Lines of Code**: ~1,200  
**Next**: PHASE 3 - Booking Intent Router

