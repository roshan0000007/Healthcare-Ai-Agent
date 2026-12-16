# End-to-End Booking Workflow Implementation Guide

**Status:** Complete  
**Last Updated:** December 11, 2026  
**Version:** 1.0

---

## Overview

This document describes the complete end-to-end appointment/test booking workflow that has been implemented for the Apollo Healthcare AI Agent. The workflow includes instant patient lookup, state machine-driven field collection, MySQL persistence, and natural language confirmation.

## Architecture

```
┌────────────────────────────────────────────────────────────────┐
│ BOOKING WORKFLOW COMPONENTS                                   │
└────────────────────────────────────────────────────────────────┘

[Caller Makes Booking Intent]
         ↓
[BookingWorkflowOrchestrator.initialize_booking_session]
         ↓
┌─────────────────────────────────────────────────────────────┐
│ INSTANT PATIENT LOOKUP (PatientLookupService)              │
├─────────────────────────────────────────────────────────────┤
│ Query MySQL by phone number (E164 format)                  │
│ ├─ Existing Patient → Skip registration, go to service    │
│ └─ New Patient → Start patient details collection         │
└─────────────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────────────┐
│ STATE MACHINE (BookingStateManager)                         │
├─────────────────────────────────────────────────────────────┤
│ Phases: GREETING → PATIENT_DETAILS → SERVICE_SELECTION    │
│         → DATE_SELECTION → TIME_SELECTION                  │
│         → COLLECTION_MODE → ADDRESS → CONFIRMATION         │
│                                                              │
│ One Question Per Turn:                                      │
│ - Ask ONE field                                             │
│ - Wait for response                                         │
│ - Extract and validate                                      │
│ - Move to next field                                        │
└─────────────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────────────┐
│ SERVICE MATCHING (TestPackageMatchingService)              │
├─────────────────────────────────────────────────────────────┤
│ Match caller query to actual test/package                   │
│ 1. Alias matching (fastest)                                │
│ 2. Keyword matching                                         │
│ 3. Vector DB semantic search (fallback)                     │
│ → Returns test_id, package_id, name, price                │
└─────────────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────────────┐
│ SLOT AVAILABILITY (SlotQueryService)                       │
├─────────────────────────────────────────────────────────────┤
│ Parse caller date input (today, tomorrow, 29th, etc.)      │
│ Query MySQL slots table for available capacity             │
│ Check booked count vs capacity                             │
│ Format slots naturally for caller                          │
└─────────────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────────────┐
│ ATOMIC PERSISTENCE (BookingPersistenceService)             │
├─────────────────────────────────────────────────────────────┤
│ Transaction: Patient → Booking → BookingItem → Slot        │
│ ├─ Create/verify patient record                            │
│ ├─ Create booking record (booking_ref generated)           │
│ ├─ Create booking_item (test/package link)                 │
│ ├─ Increment slot.booked count                             │
│ └─ Rollback on ANY error (race condition safe)             │
└─────────────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────────────┐
│ CONFIRMATION (BookingConfirmationGenerator)                │
├─────────────────────────────────────────────────────────────┤
│ Format date naturally (today, tomorrow, day name)           │
│ Format time naturally (10 AM, 10:30 AM, with AM/PM)        │
│ Include booking reference, collection location             │
│ Add preparation instructions if applicable                 │
│ Multilingual (en/hi/bn)                                    │
└─────────────────────────────────────────────────────────────┘
         ↓
[Caller receives confirmation in natural voice]
```

## Core Services

### 1. BookingStateManager (`booking_state_manager.py`)

**Purpose:** Track booking state machine, one-turn field collection

**Key Methods:**
- `get_next_field_to_collect()` - Returns next field to ask for
- `get_next_question()` - Returns prompt in target language
- `collect_response(field_name, value)` - Store collected response
- `mark_complete()` - Validate all required fields collected
- `advance_phase(new_phase)` - Move to next booking phase

**Phases:**
1. GREETING - Initial greeting
2. PATIENT_LOOKUP - Check if patient exists
3. PATIENT_DETAILS - Collect name, age, gender (new patients)
4. SERVICE_SELECTION - Choose test/package
5. DATE_SELECTION - Choose date
6. TIME_SELECTION - Choose time slot
7. COLLECTION_MODE - Home or center
8. ADDRESS_COLLECTION - Address & PIN (if home)
9. CONFIRMATION - Review & confirm
10. BOOKING_COMPLETE - Done

**Example Usage:**
```python
from src.services.booking_state_manager import BookingStateManager, BookingState

# Initialize
state = BookingState(call_id="123", tenant_id=1, caller_number="+919876543210")
manager = BookingStateManager(state)

# Get next question
next_q = manager.get_next_question()
# Returns: {'field': 'patient_name', 'prompt': "May I have the patient's name?"}

# Collect response
manager.collect_response('patient_name', 'Rajesh Kumar', turn_number=1)

# Check if complete
if manager.mark_complete():
    print("All fields collected")
```

### 2. PatientLookupService (`patient_lookup_service.py`)

**Purpose:** Instant patient lookup by phone, new patient registration

**Key Methods:**
- `lookup_by_phone(phone, tenant_id)` - Find existing patient
- `create_new_patient(tenant_id, phone, name, age, gender)` - Register new patient
- `update_patient_details(patient_id, **kwargs)` - Update profile
- `search_patients(tenant_id, search_term)` - Search by name or phone
- `get_patient_greeting(patient)` - Natural welcome message

**Example Usage:**
```python
from src.services.patient_lookup_service import PatientLookupService

# Lookup
result = PatientLookupService.lookup_by_phone("+919876543210", tenant_id=1)
if result.found:
    print(f"Welcome back, {result.name}!")
else:
    print("New patient - register now")

# Register
success, patient_id, error = PatientLookupService.create_new_patient(
    tenant_id=1,
    caller_number="+919876543210",
    name="Rajesh Kumar",
    age=35,
    gender="M"
)
```

### 3. SlotQueryService (`slot_query_service.py`)

**Purpose:** Query available slots, parse dates, format naturally

**Key Methods:**
- `parse_date_expression(date_expr, language)` - Parse "today", "tomorrow", "29th" to YYYY-MM-DD
- `get_available_slots(tenant_id, date)` - Query MySQL slots by date
- `get_available_dates(tenant_id, days_ahead)` - Get dates with availability
- `format_slot_naturally(slot, language)` - Format as "Monday, 29 December at 10:30 AM"

**Example Usage:**
```python
from src.services.slot_query_service import SlotQueryService

# Parse date
date = SlotQueryService.parse_date_expression("tomorrow", language="en")
# Returns: "2026-12-12"

# Get available slots
slots = SlotQueryService.get_available_slots(
    tenant_id=1,
    date="2026-12-12",
    collection_mode="center"
)

# Format naturally
for slot in slots:
    text = SlotQueryService.format_slot_naturally(slot, language="en")
    # Returns: "Monday, 12 December at 10:00 AM (center)"
```

### 4. BookingPersistenceService (`booking_persistence_service.py`)

**Purpose:** Atomic MySQL persistence with transaction handling

**Key Methods:**
- `persist_complete_booking(...)` - Single atomic transaction for entire booking
- `update_booking_status(booking_id, status)` - Change booking status
- `cancel_booking(booking_id)` - Cancel and release slot
- `get_booking_details(booking_id)` - Retrieve booking info

**Atomic Transaction Details:**
1. ✅ Patient record (create if new)
2. ✅ Booking record (generates booking_ref)
3. ✅ BookingItem records (test/package links)
4. ✅ Reserve slot (increment booked count)
5. ✅ Update call log
6. ✅ Commit or rollback everything

**Example Usage:**
```python
from src.services.booking_persistence_service import BookingPersistenceService

result = BookingPersistenceService.persist_complete_booking(
    tenant_id=1,
    call_id="123",
    patient_id=42,
    patient_name="Rajesh Kumar",
    patient_phone="+919876543210",
    service_type="test",
    service_id=15,
    service_name="Blood Sugar Test",
    service_price=200.0,
    slot_id=789,
    collection_mode="center"
)

if result.success:
    print(f"Booked! Ref: {result.booking_ref}")
else:
    print(f"Error: {result.error}")
```

### 5. TestPackageMatchingService (`test_package_matching_service.py`)

**Purpose:** Match caller queries to tests/packages

**Key Methods:**
- `match_service(query, tenant_id, language)` - Find best match
- `search_services(tenant_id, term, language)` - Search multiple results

**Matching Strategy:**
1. **Alias matching** (fastest) - Exact test aliases
2. **Keyword matching** - Fuzzy word matching
3. **Vector DB** (fallback) - Semantic search

**Example Usage:**
```python
from src.services.test_package_matching_service import TestPackageMatchingService

match = TestPackageMatchingService.match_service(
    "blood sugar test",
    tenant_id=1,
    language="en"
)

if match:
    print(f"Found: {match.name} (₹{match.price})")
    print(f"Confidence: {match.confidence:.0%}")
```

### 6. BookingConfirmationGenerator (`booking_confirmation_generator.py`)

**Purpose:** Generate natural confirmation messages

**Key Methods:**
- `generate_confirmation(...)` - Create full confirmation message
- Automatic date/time formatting
- Multilingual support
- Preparation instructions included

**Example Usage:**
```python
from src.services.booking_confirmation_generator import BookingConfirmationGenerator
from datetime import date

confirmation = BookingConfirmationGenerator.generate_confirmation(
    booking_id=1234,
    booking_ref="BK202612112056",
    patient_name="Rajesh Kumar",
    service_name="Blood Sugar Test",
    service_type="test",
    date_obj=date(2026, 12, 12),
    time_str="10:00",
    collection_mode="center",
    total_price=200.0,
    language="en",
    include_prep=True
)

print(confirmation)
# Output: "Perfect! Your appointment is confirmed. Here are the details. 
# Rajesh Kumar, your Blood Sugar Test has been booked for Monday, 12 December 
# at 10 AM. The collection will be at our center. The total amount is ₹200.00. 
# Your booking reference is BK202612112056. ..."
```

### 7. BookingContextManager (`booking_context_manager.py`)

**Purpose:** Integrate booking state into LLM responses

**Key Methods:**
- `build_booking_system_prompt(base_prompt, booking_manager)` - Inject booking context
- `extract_field_from_response(manager, response)` - Parse caller response for field
- `validate_field_value(field_name, value)` - Validate extracted value

**Example Usage:**
```python
from src.services.booking_context_manager import BookingContextManager

# Enhance LLM system prompt with booking context
enhanced_prompt = BookingContextManager.build_booking_system_prompt(
    base_system_prompt=llm_prompt,
    booking_manager=manager,
    language="en"
)

# Extract field from response
field_value = BookingContextManager.extract_field_from_response(
    booking_manager=manager,
    caller_response="I want to do a blood test",
    language="en"
)

# Validate
is_valid, error = BookingContextManager.validate_field_value(
    'patient_name',
    'Rajesh Kumar'
)
```

### 8. BookingWorkflowOrchestrator (`booking_workflow_orchestrator.py`)

**Purpose:** Orchestrate complete booking journey

**Key Methods:**
- `initialize_booking_session()` - Start booking, do instant patient lookup
- `process_caller_response()` - Process each caller response
- `get_next_question()` - Get next question to ask
- `get_available_slots_for_date()` - Show available slots
- `confirm_and_persist_booking()` - Persist to database
- `generate_confirmation_message()` - Create confirmation
- `save_session_state()` - Save to Redis
- `load_session_state()` - Load from Redis

**Complete Flow Example:**
```python
from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator

# 1. Initialize when booking intent detected
manager = BookingWorkflowOrchestrator.initialize_booking_session(
    call_id="123",
    tenant_id=1,
    caller_number="+919876543210",
    language="en"
)
# If existing patient, skips to SERVICE_SELECTION
# If new patient, starts with PATIENT_DETAILS

# 2. Each turn, process caller response
success, field_name, field_data = BookingWorkflowOrchestrator.process_caller_response(
    manager=manager,
    caller_response="Rajesh Kumar"
)

# 3. Get next question
next_question = BookingWorkflowOrchestrator.get_next_question(manager)
# Ask caller: next_question

# 4. When date selected, show available slots
slots_info = BookingWorkflowOrchestrator.get_available_slots_for_date(
    manager=manager,
    date_str="2026-12-12"
)

# 5. When all details collected, persist
success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(manager)

# 6. Generate confirmation
confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(manager, details)

# 7. Save state for future reference
BookingWorkflowOrchestrator.save_session_state(manager, redis_client)
```

---

## MySQL Schema Integration

### Patient Table
```sql
CREATE TABLE patients (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL,
    uhid VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    mobile_e164 VARCHAR(20) UNIQUE NOT NULL,
    age INTEGER,
    gender CHAR(1),
    email VARCHAR(255),
    address TEXT,
    pin_code VARCHAR(10),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    INDEX idx_mobile(mobile_e164)
);
```

### Booking Table
```sql
CREATE TABLE bookings (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    booking_ref VARCHAR(50) UNIQUE NOT NULL,
    tenant_id INTEGER NOT NULL,
    patient_id INTEGER NOT NULL,
    call_id VARCHAR(100) NOT NULL,
    mode VARCHAR(20),
    address VARCHAR(500),
    pin VARCHAR(10),
    slot_id INTEGER NOT NULL,
    total DECIMAL(10,2),
    status VARCHAR(20) DEFAULT 'confirmed',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    FOREIGN KEY (patient_id) REFERENCES patients(id),
    FOREIGN KEY (slot_id) REFERENCES slots(id),
    INDEX idx_call_id(call_id),
    INDEX idx_booking_ref(booking_ref)
);
```

### Booking Item Table
```sql
CREATE TABLE booking_items (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    booking_id INTEGER NOT NULL,
    test_id INTEGER,
    package_id INTEGER,
    amount DECIMAL(10,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (booking_id) REFERENCES bookings(id),
    FOREIGN KEY (test_id) REFERENCES tests(id),
    FOREIGN KEY (package_id) REFERENCES packages(id)
);
```

### Slot Table
```sql
CREATE TABLE slots (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL,
    slot_date DATE NOT NULL,
    slot_time TIME NOT NULL,
    collection_type VARCHAR(50),
    available_count INTEGER DEFAULT 10,
    booked_count INTEGER DEFAULT 0,
    active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    INDEX idx_slot_availability(tenant_id, slot_date, booked_count, available_count)
);
```

---

## Integration with ReceptionistFlow

The booking workflow integrates with ReceptionistFlow as follows:

```python
# In receptionist_flow.py
async def process_customer_response(self, response_text: str) -> Optional[str]:
    # ... existing code ...
    
    # Check if booking workflow is active
    if not hasattr(self, 'booking_manager'):
        # First, detect booking intent
        from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
        
        if self._detect_booking_intent(response_text):
            # Initialize booking session
            self.booking_manager = BookingWorkflowOrchestrator.initialize_booking_session(
                call_id=self.call_id,
                tenant_id=self.context.tenant_id,
                caller_number=self.caller_number,
                language=self.language
            )
    
    if hasattr(self, 'booking_manager'):
        # Process in booking workflow
        success, field, data = BookingWorkflowOrchestrator.process_caller_response(
            manager=self.booking_manager,
            caller_response=response_text
        )
        
        # Get next question or booking confirmation
        if self.booking_manager.state.phase == BookingPhase.CONFIRMATION:
            # Persist booking
            success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(
                self.booking_manager
            )
            
            if success:
                # Generate confirmation
                confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(
                    self.booking_manager, details
                )
                return confirmation
        else:
            # Get next question
            next_q = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
            if next_q:
                return next_q
    
    # Normal LLM response if not in booking
    return await self._generate_contextual_response(response_text)
```

---

## Testing Scenarios

### Scenario 1: Existing Patient Booking Test

```
Caller: "I want to book a blood test"
System: "Welcome back, Rajesh! I see you're in our system. Which test would you like?"
Caller: "Blood sugar test"
System: "Great! What date would you prefer?"
Caller: "Tomorrow"
System: "Perfect! We have slots at 10 AM, 11 AM, or 2 PM. Which works for you?"
Caller: "10 AM"
System: "Excellent! Is center collection okay?"
Caller: "Yes"
System: "Perfect! Your blood sugar test is confirmed for tomorrow at 10 AM at our center. 
         Your reference is BK202612112056. Please come 10 minutes early. Thank you!"
```

**Key Points:**
- Existing patient skips registration
- One question per turn
- Natural date/time formatting
- Confirmation includes booking reference

### Scenario 2: New Patient Registration + Booking

```
Caller: "I'd like to book an appointment for a checkup"
System: "Great! I'd be happy to help. May I have your name?"
Caller: "Priya Sharma"
System: "Nice to meet you, Priya! What's your age?"
Caller: "28"
System: "Thank you. Are you male, female, or other?"
Caller: "Female"
System: "Perfect! Which health package interests you? We have basic checkup, 
         advanced health screening, and wellness packages."
Caller: "Advanced health screening"
System: "Excellent choice! That's ₹5000 and includes blood tests and imaging. 
         When would you like to book? Today, tomorrow, or a specific date?"
Caller: "Day after tomorrow"
System: "Great! We have slots at 9 AM, 10 AM, or 3 PM. Which suits you?"
Caller: "9 AM"
System: "Perfect! For collection, would you prefer our center or home collection?"
Caller: "Home please"
System: "Sure! What's your address?"
Caller: "123 MG Road, Apartment 4B"
System: "And your PIN code?"
Caller: "560001"
System: "Wonderful! Let me confirm your booking. Priya Sharma, your Advanced Health 
         Screening package is confirmed for December 13 at 9 AM at your home address. 
         Total: ₹5000. Your booking reference is BK202612112057. 
         Please have light fasting from 8 PM the night before. Thank you!"
```

**Key Points:**
- One field per turn for new patient
- Clear acknowledgment of each response
- Natural progression from registration to booking
- Home collection address collected
- Prep instructions included

### Scenario 3: Slot Unavailable - Rebook

```
Caller: "I want to book for tomorrow morning"
System: "I'm sorry, we don't have any slots available tomorrow morning. 
         How about the day after tomorrow? We have slots at 9 AM, 10 AM, or 2 PM."
Caller: "2 PM works"
System: "Perfect! 2 PM on December 13 is booked for your blood test. 
         Reference: BK202612112058."
```

**Key Points:**
- Handles race condition gracefully (slot fills between selection and booking)
- Offers alternative immediately
- No error shown to caller - natural redirection

### Scenario 4: Multilingual Booking (Hindi)

```
Caller: "Mujhe blood test karana hai" (I want to do blood test)
System: "स्वागत है! कौन सा blood test चाहिए?" (Welcome! Which blood test do you want?)
Caller: "Sugar test"
System: "बिल्कुल! कौन सी तारीख ठीक है?" (Sure! What date works for you?)
Caller: "कल" (Tomorrow)
System: "शानदार! कल के लिए हमारे पास 10 AM, 11 AM, और 2 PM के स्लॉट हैं। कौन सा चुनते हैं?"
(Great! Tomorrow we have slots at 10 AM, 11 AM, and 2 PM. Which would you like?)
Caller: "10 AM"
System: "बिल्कुल! आपकी बुकिंग कल 10 AM पर ठीक है। संदर्भ: BK202612112059"
(Perfect! Your booking is confirmed for tomorrow at 10 AM. Reference: BK202612112059)
```

**Key Points:**
- All prompts in target language
- Date/time formatted naturally in Hindi
- Multilingual support throughout

---

## Error Handling & Edge Cases

### Race Condition (Slot Fills During Booking)
```python
# When confirming booking, if slot capacity exceeded:
# BookingPersistenceService detects in atomic transaction
# Returns: BookingPersistenceResult(success=False, error="Slot is now full")
# 
# Recovery:
# - Automatically offer next available slots
# - Don't charge caller for the error
# - Rebook on next available slot
```

### Invalid Phone Number
```python
# PatientLookupService.lookup_by_phone() validates:
# - Must be 10 digits
# - Formats to E164 (+91XXXXXXXXXX)
# - If invalid, returns PatientLookupResult(found=False, error="Invalid format")
```

### Network Failure During Booking
```python
# BookingPersistenceService transaction:
# - If ANY step fails, entire transaction rolled back
# - Slot reservation NOT committed
# - Caller informed: "Sorry, could not complete booking. Please try again."
```

### Ambiguous Service Match
```python
# If TestPackageMatchingService can't confidently match:
# - Returns match with confidence < 0.5
# - Ask clarification: "Did you mean X or Y?"
# - Don't guess - ask caller to choose
```

---

## Deployment Checklist

- [ ] All services imported in respective `__init__.py` files
- [ ] Redis client configured for session persistence
- [ ] MySQL connection pool verified
- [ ] Vector DB accessible for semantic search
- [ ] All test/package data loaded in MySQL
- [ ] All slot data seeded in MySQL
- [ ] Payment integration ready (if applicable)
- [ ] SMS/Email confirmation service ready
- [ ] Logging configured for all services
- [ ] Error handling tested for all edge cases
- [ ] Multilingual prompts verified for en/hi/bn
- [ ] Load testing performed for slot queries

---

## Performance Considerations

| Operation | Latency | Notes |
|-----------|---------|-------|
| Patient lookup | <100ms | Indexed on mobile_e164 |
| Test matching | <200ms | Alias → keyword → vector |
| Slot query | <150ms | Indexed on tenant_id, date |
| Booking persistence | <500ms | Atomic transaction with rollback |
| Total booking flow | 2-5 min | 1 turn per field, natural conversation |

---

## Security & Compliance

- ✅ Phone numbers stored in E164 format
- ✅ Transactions rolled back on errors (no partial bookings)
- ✅ Slot capacity prevents double-booking
- ✅ Booking reference unique per booking
- ✅ Patient data scoped by tenant_id (multi-tenant safe)
- ✅ All inputs validated before database operations
- ✅ Sensitive data not logged (phone numbers masked)

---

## Future Enhancements

1. **Payment Integration:** Add payment processing before booking confirmation
2. **SMS Confirmation:** Send SMS with booking reference and details
3. **Email Reminders:** Send email reminders before appointment
4. **Rescheduling:** Allow caller to reschedule within X days
5. **Cancellation:** Allow cancellation with slot release
6. **Callback Booking:** "Call me back when slot available" functionality
7. **Preferred Slots:** Store patient's preferred times/collection mode
8. **Insurance Integration:** Check insurance coverage during booking
9. **Doctor Selection:** Allow booking with specific doctor if applicable
10. **Addon Services:** Recommend related tests during booking

---

## Support & Documentation

For implementation questions, refer to:
- **Service Implementations:** `src/services/booking_*.py`
- **Models & Schema:** `src/models.py`, `src/db/schema.py`
- **Example Usage:** Scroll to "Integration with ReceptionistFlow" section

---

**End of Document**
