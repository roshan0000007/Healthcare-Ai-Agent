# Patient Lookup & Creation System - Implementation Guide

## Overview

Implemented a **complete patient management system** that:
1. **Checks MySQL patient table on call arrival** - Identifies existing vs new patients
2. **Creates new patient records during booking** - Automatically creates UHID for new patients
3. **Updates patient info** - Captures caller details during conversation
4. **Maintains data isolation** - All queries tenant-scoped (GDPR compliant)

---

## Call Flow

### Phase 1: Call Arrival (Patient Lookup)

```
Call arrives (StasisStart)
   ↓
Answer caller
   ↓
Initialize session
   ↓
🔍 PATIENT DATABASE CHECK
   ├─ Normalize caller phone to E.164 format
   │  Example: 9876543210 → +919876543210
   │
   ├─ Query: SELECT * FROM patients 
   │          WHERE tenant_id = {tenant_id}
   │          AND mobile_e164 = "+919876543210"
   │
   ├─ Result: EXISTING PATIENT FOUND
   │  ├─ Patient ID: 1
   │  ├─ UHID: APL-1-20261211102030-ABC1
   │  ├─ Name: Raj Kumar
   │  ├─ Age: 35
   │  ├─ Gender: M
   │  └─ Store in session for booking flow
   │
   └─ Result: NEW PATIENT (Not found)
      ├─ Store status: "new" in session
      ├─ Store phone: 9876543210 for later creation
      └─ Ready for booking flow

Play welcome message + DTMF menu
   ↓
Language selection → Conversation starts
```

### Phase 2: Booking Query Detected

```
Caller: "I want to book blood test"
   ↓
STT: Transcription → "I want to book blood test"
   ↓
Intent Routing: booking_workflow detected
   ↓
LLM Processing with patient handling:
   │
   ├─ Check session for patient_status
   │
   ├─ If EXISTING patient:
   │  ├─ Use patient_id, patient_name, patient_age
   │  └─ Response: "Confirm booking for Raj Kumar?"
   │
   └─ If NEW patient:
      ├─ Create patient in DB
      │  ├─ Phone: Caller number
      │  ├─ Name: Extracted from conversation (or "Unknown")
      │  ├─ UHID: Auto-generated (APL-{tenant}-{timestamp}-{random})
      │  └─ Store in MySQL
      │
      └─ Response: "Great! I've created your record. 
                    Blood test for ₹300, slot tomorrow 9am. Confirm?"

Continue conversation
```

---

## Implementation Details

### File 1: Patient Lookup Service (NEW)

**Location:** `src/services/patient_lookup_service.py`

**Key Functions:**

1. **normalize_phone(phone_number)**
   ```python
   Input:  9876543210, +919876543210, 09876543210
   Output: +919876543210 (E.164 format)
   
   Process:
   - Remove all non-digits
   - Remove leading 0 if present
   - Add country code 91 if not present
   - Return with + prefix
   ```

2. **lookup_patient_by_phone(phone, tenant_id)**
   ```python
   Called: On call arrival
   Purpose: Check if patient exists
   
   Returns: (Patient object, status)
   - ("existing_patient") → Found
   - ("new_patient") → Not found
   - ("invalid_phone") → Bad number format
   - ("lookup_error") → DB error
   ```

3. **create_new_patient(tenant_id, phone, name, age, gender)**
   ```python
   Called: When booking detected for new patient
   Purpose: Create patient record in DB
   
   Process:
   1. Normalize phone
   2. Check again (race condition protection)
   3. Generate UHID: APL-{tenant}-{timestamp}-{random}
   4. Insert into patients table
   5. Return patient object
   
   Returns: (Patient object, status)
   - ("new_patient_created") → Success
   - ("invalid_phone") → Bad number
   - ("creation_error") → DB error
   ```

4. **update_patient_info(patient_id, name, age, gender)**
   ```python
   Called: When caller provides additional info
   Purpose: Update patient record with new data
   
   Returns: (Patient object, status)
   - ("updated") → Changes saved
   - ("no_changes") → No new info
   - ("update_error") → DB error
   ```

5. **get_patient_dict(patient)**
   ```python
   Purpose: Convert Patient object to dict for LLM context
   
   Returns: {
       "patient_id": 1,
       "uhid": "APL-1-20261211102030-ABC1",
       "name": "Raj Kumar",
       "phone": "+919876543210",
       "age": 35,
       "gender": "M",
       "is_existing": True
   }
   ```

### File 2: Call Handler Integration

**Location:** `src/handlers/call_handler.py` (on_call_start method)

**Changes:**
```python
# 🔥 NEW: Patient lookup on call arrival
patient, lookup_status = PatientLookupService.lookup_patient_by_phone(
    phone_number=caller_number,
    tenant_id=user_id
)

# Store in session based on result
if patient:
    # Existing patient
    await session_mgr.update_session(
        call_id,
        {
            "patient_id": patient.id,
            "patient_uhid": patient.uhid,
            "patient_name": patient.name,
            "patient_age": patient.age,
            "patient_gender": patient.gender,
            "patient_status": "existing"
        }
    )
else:
    # New patient
    await session_mgr.update_session(
        call_id,
        {
            "patient_status": "new",
            "patient_phone": caller_number  # For later creation
        }
    )
```

**Logs:**
```
[CallHandler] 🔍 Checking patient database...
[CallHandler] ✅ Existing patient identified
[CallHandler]    ├─ Patient ID: 1
[CallHandler]    ├─ UHID: APL-1-20261211102030-ABC1
[CallHandler]    ├─ Name: Raj Kumar
[CallHandler]    ├─ Age: 35
[CallHandler]    ├─ Gender: M
[CallHandler]    └─ Status: Ready for booking (existing patient)
```

OR

```
[CallHandler] ℹ️ New patient (not in database)
[CallHandler]    └─ Will create patient record if booking is initiated
[CallHandler] ✅ New patient flow initialized
```

### File 3: LLM Orchestrator Integration

**Location:** `src/llm/orchestrator.py` (process_message method)

**Changes:**
```python
# 🔥 NEW: Patient handling for booking flow
if routing_context.get("workflow_type") == "booking_workflow":
    patient_status = session_data.get("patient_status")
    
    if patient_id:
        # Use existing patient
        routing_context["patient_id"] = patient_id
    else:
        # Create new patient
        new_patient, status = PatientLookupService.create_new_patient(
            tenant_id=tenant_id,
            phone_number=caller_phone,
            name=caller_name,
            age=None,
            gender=None
        )
        
        if new_patient:
            routing_context["patient_id"] = new_patient.id
            routing_context["patient_uhid"] = new_patient.uhid
```

**Logs:**
```
[ConversationManager] 🔥 Booking workflow detected - checking patient status
[ConversationManager] ✅ Existing patient found: ID=1
```

OR

```
[ConversationManager] 🆕 Creating new patient for booking
[ConversationManager] ✅ New patient created: APL-1-20261211102030-ABC1
```

---

## MySQL Patient Table

```sql
CREATE TABLE patients (
    id INT PRIMARY KEY AUTO_INCREMENT,
    tenant_id INT NOT NULL,
    uhid VARCHAR(50) NOT NULL,              -- Unique Health ID
    name VARCHAR(255) NOT NULL,
    mobile_e164 VARCHAR(20) NOT NULL,       -- E.164 format: +919876543210
    age INT NOT NULL,
    gender ENUM('M', 'F', 'O') NOT NULL,
    created_at DATETIME DEFAULT NOW(),
    
    FOREIGN KEY (tenant_id) REFERENCES tenants(id),
    INDEX idx_mobile(mobile_e164),
    INDEX idx_tenant(tenant_id)
);
```

**Key Fields:**
- **mobile_e164** - Indexed for fast phone lookup
- **tenant_id** - For multi-tenant data isolation
- **uhid** - Unique identifier within system
- **created_at** - Track new vs existing patients

---

## Phone Number Normalization

### Examples

| Input | Output | Notes |
|-------|--------|-------|
| 9876543210 | +919876543210 | 10-digit Indian number |
| +919876543210 | +919876543210 | Already E.164 |
| 919876543210 | +919876543210 | Missing + |
| 09876543210 | +919876543210 | Leading 0 removed |
| 91-9876543210 | +919876543210 | Hyphens removed |
| +1-989-654-3210 | Invalid | Non-Indian number |
| 123 | Invalid | Too short |
| abc9876543210 | +919876543210 | Only digits extracted |

---

## UHID Generation

**Format:** `APL-{tenant_id}-{timestamp}-{random}`

**Example:**
```
APL-1-20261211102030-ABC1
├─ APL: Apollo prefix
├─ 1: Tenant ID
├─ 20261211102030: Timestamp (YYYYMMDDHHMMSS)
└─ ABC1: Random 4-char suffix (A-Z, 0-9)
```

**Uniqueness:** 
- Timestamp ensures different patients get different times
- Random suffix handles multiple patients at exact same second
- Tenant prefix enables multi-tenant uniqueness

---

## Existing vs New Patient Flows

### Existing Patient Flow

```
1. Call arrives
   ↓
2. 🔍 Lookup by phone: FOUND
   ├─ Patient ID: 1
   ├─ UHID: APL-1-20261211102030-ABC1
   ├─ Name: Raj Kumar (from DB)
   └─ Age, Gender: (from DB)
   ↓
3. Store in session: patient_status = "existing"
   ↓
4. Booking query detected
   ↓
5. LLM accesses patient info:
   "Confirm booking for Raj Kumar (35, M)?"
   ↓
6. Use existing patient_id for booking
```

### New Patient Flow

```
1. Call arrives
   ↓
2. 🔍 Lookup by phone: NOT FOUND
   ├─ Store phone for later
   └─ Store status: "new"
   ↓
3. Booking query detected
   ↓
4. 🆕 Create patient record:
   ├─ UHID: APL-1-20261211102030-ABC1
   ├─ Phone: +919876543210
   ├─ Name: Extracted or "Unknown"
   ├─ Age, Gender: Extracted from call or defaults
   └─ Inserted into DB
   ↓
5. LLM uses new patient_id:
   "Great! Booking confirmed for new patient ID 123"
   ↓
6. Continue booking process
```

---

## Session Data Structure

### Existing Patient Session
```python
session = {
    "call_id": "SIP/2000-00000001",
    "patient_id": 1,
    "patient_uhid": "APL-1-20261211102030-ABC1",
    "patient_name": "Raj Kumar",
    "patient_age": 35,
    "patient_gender": "M",
    "patient_status": "existing",
    ...
}
```

### New Patient Session
```python
session = {
    "call_id": "SIP/2000-00000001",
    "patient_status": "new",
    "patient_phone": "9876543210",  # For creation later
    ...
}

# After booking detected and patient created:
session = {
    "call_id": "SIP/2000-00000001",
    "patient_id": 2,
    "patient_uhid": "APL-1-20261211102031-DEF2",
    "patient_name": "Unknown",  # Will be updated when caller provides
    "patient_age": 0,
    "patient_gender": "O",
    "patient_status": "new",
    ...
}
```

---

## Error Handling

### Invalid Phone Number
```
Input: "abc123" or "" or None
   ↓
normalize_phone() → ""
   ↓
lookup_patient_by_phone() → (None, "invalid_phone")
   ↓
System: Store as new patient, continue call
```

### Database Errors
```
DB Connection Error / Query Error
   ↓
catch Exception
   ↓
Log warning (non-blocking)
   ↓
Continue call without patient info
   ↓
Booking will proceed (less personalized but works)
```

### Race Condition (Patient Created Between Checks)
```
1. lookup() → NOT FOUND
2. Time passes (network delay, etc.)
3. Another call creates patient with same phone
4. create_new_patient() checks again before creating
5. Finds existing patient
6. Returns existing patient (no duplicate created)
```

---

## Tenant Data Isolation

**All queries are tenant-scoped:**

```python
# CORRECT: Tenant-scoped query
patient = Patient.query.filter_by(
    tenant_id=tenant_id,              # 🔥 CRITICAL
    mobile_e164=normalized_phone
).first()

# WRONG: Missing tenant_id filter (security issue!)
# patient = Patient.query.filter_by(mobile_e164=normalized_phone).first()
# This would return patient from ANY tenant
```

**Result:** 
- Tenant 1's patient data never visible to Tenant 2
- Each patient belongs to exactly one tenant
- GDPR compliant data isolation

---

## Logs Overview

### Startup
```
(No specific logs - service loads on demand)
```

### Call Arrival
```
[CallHandler] 🔍 Checking patient database...
[CallHandler] ✅ Existing patient identified
[CallHandler]    ├─ Patient ID: 1
[CallHandler]    ├─ UHID: APL-1-20261211102030-ABC1
[CallHandler]    ├─ Name: Raj Kumar
[CallHandler]    ├─ Age: 35
[CallHandler]    ├─ Gender: M
[CallHandler]    └─ Status: Ready for booking (existing patient)
[CallHandler] ✅ Existing patient info stored in session
```

OR

```
[CallHandler] ℹ️ New patient (not in database)
[CallHandler]    └─ Will create patient record if booking is initiated
[CallHandler] ✅ New patient flow initialized
```

### Booking Detected
```
[ConversationManager] 🔥 Booking workflow detected - checking patient status
[ConversationManager] ✅ Existing patient found: ID=1
```

OR

```
[ConversationManager] 🆕 Creating new patient for booking
[ConversationManager] ✅ New patient created: APL-1-20261211102031-DEF2
[ConversationManager]    ├─ Patient ID: 2
[ConversationManager]    ├─ UHID: APL-1-20261211102031-DEF2
[ConversationManager]    ├─ Name: Unknown
[ConversationManager]    ├─ Phone: +919876543210
[ConversationManager]    ├─ Age: 0
[ConversationManager]    └─ Gender: O
```

---

## Testing Checklist

- [ ] Call arrival: Existing patient lookup works
- [ ] Call arrival: New patient flow initialized
- [ ] Phone normalization: 10-digit → E.164
- [ ] Phone normalization: Leading 0 removed
- [ ] Phone normalization: Country code added
- [ ] Booking query: New patient created
- [ ] Booking query: Existing patient used
- [ ] Session storage: Patient info persisted
- [ ] Tenant isolation: Patient not visible across tenants
- [ ] UHID: Unique for each patient
- [ ] Error handling: Invalid phone handled gracefully
- [ ] Error handling: DB error doesn't crash call

---

## Performance

**Database Queries:**
- Patient lookup: O(1) with index on mobile_e164 + tenant_id
- Patient creation: O(1) insert
- Patient update: O(1) where-based update

**Expected Times:**
- Phone normalization: < 1ms
- DB lookup: 2-5ms (with index)
- DB creation: 5-10ms
- Total patient handling: < 20ms (non-blocking)

---

## Future Enhancements

1. **Duplicate Phone Handling** - What if same phone registered to multiple patients?
2. **Phone Updates** - Allow patient to update phone number
3. **Patient Merge** - Merge duplicate patient records
4. **Historical Bookings** - Display patient's past bookings during call
5. **Patient Preferences** - Store preferred test types, locations, timing
6. **Consent Management** - Track patient consent for data usage

