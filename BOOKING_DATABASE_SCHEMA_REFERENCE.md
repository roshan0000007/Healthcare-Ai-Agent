# Booking Database Schema Reference

## Overview

The booking system uses 5 interconnected database tables to store all booking information with full audit trail.

---

## Table 1: Patient (patients)

Stores customer/patient information with auto-generated hospital ID.

### Schema
```sql
CREATE TABLE patients (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL FOREIGN KEY REFERENCES tenants(id),
    uhid VARCHAR(50) NOT NULL UNIQUE,  -- Hospital UHID identifier
    name VARCHAR(255) NOT NULL,
    mobile_e164 VARCHAR(20) NOT NULL UNIQUE,  -- E164 format phone
    age INTEGER,
    gender ENUM('M', 'F', 'O'),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    INDEX idx_mobile (mobile_e164),
    INDEX idx_tenant_uhid (tenant_id, uhid)
);
```

### Data Example
```
id: 25
tenant_id: 1
uhid: APL-2026-001  (Auto-generated: APL-{year}-{sequence})
name: Pandey
mobile_e164: +919876543210
age: 22
gender: O
created_at: 2026-12-17 16:30:00
```

### When Created
- **New patient booking:** Auto-created by `PatientLookupService.create_new_patient()`
- **Existing patient:** Pre-looked-up by phone number

---

## Table 2: Slot (slots)

Pre-configured appointment slots with availability tracking.

### Schema
```sql
CREATE TABLE slots (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    tenant_id INTEGER NOT NULL FOREIGN KEY REFERENCES tenants(id),
    date DATE NOT NULL,
    start TIME NOT NULL,
    end TIME NOT NULL,
    mode ENUM('center', 'home') NOT NULL,
    capacity INTEGER NOT NULL,  -- Total slots available
    booked INTEGER DEFAULT 0,   -- Currently booked (incremented atomically)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    INDEX idx_tenant_date (tenant_id, date),
    INDEX idx_slot_availability (tenant_id, date, booked, capacity)
);
```

### Data Example
```
id: 42
tenant_id: 1
date: 2026-12-18
start: 09:00:00
end: 09:30:00
mode: center
capacity: 10
booked: 5  (Incremented to 6 after this booking)
```

### During Booking
1. **Check:** Verify `booked < capacity` (race condition protection)
2. **Reserve:** Atomic increment `booked += 1` within transaction
3. **Result:** Slot now shows as 6/10 booked

---

## Table 3: Booking (bookings)

Main booking record linking patient to service and slot.

### Schema
```sql
CREATE TABLE bookings (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    booking_ref VARCHAR(50) NOT NULL UNIQUE,  -- APL-{tenant_id}-{random}
    tenant_id INTEGER NOT NULL FOREIGN KEY REFERENCES tenants(id),
    patient_id INTEGER NOT NULL FOREIGN KEY REFERENCES patients(id),
    call_id VARCHAR(50) NOT NULL,  -- Link to call
    mode ENUM('center', 'home') NOT NULL,
    address VARCHAR(500),  -- Collection address if home
    pin VARCHAR(10),       -- PIN code if home
    slot_id INTEGER NOT NULL FOREIGN KEY REFERENCES slots(id),
    status ENUM('pending', 'confirmed', 'completed', 'cancelled') DEFAULT 'pending',
    total DECIMAL(10, 2) NOT NULL,  -- Total amount
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    
    INDEX idx_call_id (call_id),
    INDEX idx_tenant_status (tenant_id, status),
    INDEX idx_booking_ref (booking_ref)
);
```

### Data Example
```
id: 100
booking_ref: APL-1-ABC12345  (Generated: APL-{tenant_id}-{uuid first 8 chars})
tenant_id: 1
patient_id: 25  (FK to patients)
call_id: 1797505118.1124311
mode: home
address: 123 Main Street
pin: 10001
slot_id: 42  (FK to slots)
status: confirmed  (Set to 'confirmed' immediately on successful booking)
total: 350.00
created_at: 2026-12-17 16:30:00
```

### Generation Details
- **booking_ref:** Unique identifier for customer reference
  - Format: `APL-{tenant_id}-{8_char_random}`
  - Example: `APL-1-ABC12345`
  - Customer sees this in confirmation message

---

## Table 4: BookingItem (booking_items)

Links test or package to booking (one or more per booking).

### Schema
```sql
CREATE TABLE booking_items (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    booking_id INTEGER NOT NULL FOREIGN KEY REFERENCES bookings(id),
    test_id INTEGER FOREIGN KEY REFERENCES tests(id),  -- NULL if package
    package_id INTEGER FOREIGN KEY REFERENCES packages(id),  -- NULL if test
    price DECIMAL(10, 2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    INDEX idx_booking_id (booking_id)
);
```

### Data Example
```
id: 500
booking_id: 100  (FK to bookings)
test_id: 5       (FK to tests - this is a test booking)
package_id: NULL (NULL because booking is for test, not package)
price: 350.00    (Price at time of booking)
```

### Notes
- **One per item:** Most bookings have 1 BookingItem (one test or package)
- **Package bookings:** Might link to package with multiple tests
- **Price:** Stored to preserve historical pricing (even if test price changes later)

---

## Table 5: CallLog (call_logs)

Links booking to call with metadata and timing.

### Schema
```sql
CREATE TABLE call_logs (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    call_id VARCHAR(50) NOT NULL UNIQUE,
    tenant_id INTEGER NOT NULL FOREIGN KEY REFERENCES tenants(id),
    patient_id INTEGER FOREIGN KEY REFERENCES patients(id),  -- NULL if no patient lookup
    did VARCHAR(20) NOT NULL,  -- DID called
    language ENUM('en', 'hi', 'bn') NOT NULL,
    status ENUM('ongoing', 'completed', 'failed') DEFAULT 'ongoing',
    booking_id INTEGER FOREIGN KEY REFERENCES bookings(id),  -- Set after booking created
    start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMP,  -- Set when booking completes
    duration_seconds INTEGER,  -- Calculated: (end_time - start_time)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    INDEX idx_call_id (call_id),
    INDEX idx_tenant_time (tenant_id, start_time),
    INDEX idx_booking_id (booking_id)
);
```

### Data Example (Before Booking)
```
id: 1000
call_id: 1797505118.1124311
tenant_id: 1
patient_id: NULL  (Initially NULL, set after patient lookup/creation)
did: 9876543210
language: en
status: ongoing   (During call)
booking_id: NULL  (Initially NULL)
start_time: 2026-12-17 16:15:00
end_time: NULL    (NULL while call ongoing)
duration_seconds: NULL
```

### Data Example (After Booking)
```
id: 1000
call_id: 1797505118.1124311
tenant_id: 1
patient_id: 25         (Updated after patient creation)
did: 9876543210
language: en
status: completed      (After booking completes)
booking_id: 100        (Updated: FK link to booking)
start_time: 2026-12-17 16:15:00
end_time: 2026-12-17 16:18:25
duration_seconds: 205  (Calculated from start/end)
```

### Timeline
1. **Call starts:** Create CallLog, booking_id=NULL, status='ongoing'
2. **Patient lookup:** Update patient_id
3. **Patient created:** Create new patient record
4. **Booking created:** Update booking_id = new booking ID
5. **Call ends:** Set end_time, calculate duration_seconds, status='completed'

---

## Table 6: CallTurn (call_turns)

Per-turn conversation history with full audit trail.

### Schema
```sql
CREATE TABLE call_turns (
    id INTEGER PRIMARY KEY AUTO_INCREMENT,
    call_id VARCHAR(50) NOT NULL FOREIGN KEY REFERENCES call_logs(call_id),
    turn_number INTEGER NOT NULL,
    caller_text TEXT(2000) NOT NULL,
    caller_language ENUM('en', 'hi', 'bn') NOT NULL,
    query_type VARCHAR(50) NOT NULL,
    agent_text TEXT(2000) NOT NULL,
    agent_language ENUM('en', 'hi', 'bn') NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    INDEX idx_call_id (call_id),
    INDEX idx_turn_number (call_id, turn_number)
);
```

### Data Example
```
Turn 1:
  id: 10001
  call_id: 1797505118.1124311
  turn_number: 1
  caller_text: Blood test
  caller_language: en
  query_type: booking_service_selection
  agent_text: We offer many blood tests. Which would you prefer?
  agent_language: en
  created_at: 2026-12-17 16:15:05

Turn 2:
  id: 10002
  call_id: 1797505118.1124311
  turn_number: 2
  caller_text: CBC please
  caller_language: en
  query_type: booking_service_confirmation
  agent_text: Great! Complete Blood Count, ₹350. What's your name?
  agent_language: en
  created_at: 2026-12-17 16:15:15

Turn 3:
  id: 10003
  call_id: 1797505118.1124311
  turn_number: 3
  caller_text: Pandey
  caller_language: en
  query_type: booking_field_collection
  agent_text: Thank you, Pandey. How old are you?
  agent_language: en
  created_at: 2026-12-17 16:15:25
```

### Query Types Used in Booking
- `booking_service_selection` - Customer selecting service
- `booking_field_collection` - Collecting patient details, date, time, address, PIN
- `booking_confirmation` - Confirming final details before persisting
- `booking_complete` - Final confirmation message

---

## Relationships & Foreign Keys

```
patients (1) ─── (N) bookings
  │
  └─ Patient has many bookings

slots (1) ─── (N) bookings
  │
  └─ Slot can have many bookings

bookings (1) ─── (N) booking_items
  │
  ├─ Booking has 1+ BookingItems
  └─ Each item references test OR package

call_logs (1) ─── (N) call_turns
  │
  ├─ Call has many turns
  └─ All turns belong to same call

call_logs (1) ─── (N) bookings
  │
  └─ Call can result in 1 booking (or 0 if no booking)
```

### Diagram
```
        ┌─────────────┐
        │  CALL_LOGS  │
        │  (call_id)  │
        └─────────────┘
              │
              ├─── calls linked by call_id ───┐
              │                                │
              ▼                                ▼
        ┌──────────────┐              ┌──────────────┐
        │  CALL_TURNS  │              │  BOOKINGS    │
        │(turn_number) │              │(booking_ref) │
        └──────────────┘              └──────────────┘
                                            │
                                            ├─── patient_id ───┐
                                            │                  │
                                            ├─── slot_id ──────┐
                                            │                  │
                                            └─── booking_id ───┐
                                                        │       │        │
                                                        ▼       ▼        ▼
                                                   ┌───────┐ ┌─────┐ ┌───────┐
                                                   │PATIENT│ │SLOT │ │BOOKING│
                                                   │(UHID) │ │(avl)│ │_ITEMS │
                                                   └───────┘ └─────┘ └───────┘
```

---

## Data Flow During Booking

### 1. Call Starts
```
INSERT INTO call_logs (call_id, tenant_id, did, language, status, start_time)
VALUES ('call_123', 1, '9876543210', 'en', 'ongoing', NOW())
→ call_logs.id = 1000, booking_id = NULL
```

### 2. Service Selected
```
INSERT INTO call_turns (call_id, turn_number, caller_text, agent_text, query_type)
VALUES ('call_123', 1, 'blood test', '...', 'booking_service_selection')
→ call_turns.id = 10001
```

### 3. All Fields Collected
```
-- 9 turns logged (service, name, age, gender, date, time, mode, address, PIN)
INSERT INTO call_turns ... (turns 1-9)
→ call_turns.ids = 10001-10009
```

### 4. Patient Created (If New)
```
INSERT INTO patients (tenant_id, uhid, name, mobile_e164, age, gender)
VALUES (1, 'APL-2026-001', 'Pandey', '+919876543210', 22, 'O')
→ patients.id = 25

UPDATE call_logs SET patient_id = 25 WHERE call_id = 'call_123'
```

### 5. Booking Created (Atomic Transaction)
```
BEGIN TRANSACTION
  -- Create booking
  INSERT INTO bookings (booking_ref, tenant_id, patient_id, call_id, slot_id, total, status)
  VALUES ('APL-1-ABC12345', 1, 25, 'call_123', 42, 350.00, 'confirmed')
  → bookings.id = 100

  -- Create booking item
  INSERT INTO booking_items (booking_id, test_id, price)
  VALUES (100, 5, 350.00)
  → booking_items.id = 500

  -- Reserve slot
  UPDATE slots SET booked = booked + 1 WHERE id = 42
  → slots.booked = 6 (was 5)

  -- Link booking to call
  UPDATE call_logs SET booking_id = 100, status = 'completed', end_time = NOW()
  WHERE call_id = 'call_123'

COMMIT
```

### 6. Final State
```
✓ call_logs.booking_id = 100
✓ call_logs.status = 'completed'
✓ call_logs.duration_seconds = 185
✓ bookings.status = 'confirmed'
✓ slots.booked = 6/10
✓ patients has new record
✓ All 9 call_turns linked to booking via call_logs
✓ Google Sheets export queued in background
```

---

## Queries for Analytics & Reporting

### Get All Bookings for a Date
```sql
SELECT b.booking_ref, p.name, t.name_en, b.total, b.mode
FROM bookings b
JOIN patients p ON b.patient_id = p.id
JOIN booking_items bi ON b.id = bi.booking_id
JOIN tests t ON bi.test_id = t.id
WHERE DATE(b.created_at) = '2026-12-18'
ORDER BY b.created_at;
```

### Get Booking with Full Conversation
```sql
SELECT 
  b.booking_ref,
  p.name,
  ct.turn_number,
  ct.caller_text,
  ct.agent_text,
  ct.created_at
FROM bookings b
JOIN call_logs cl ON b.id = cl.booking_id
JOIN call_turns ct ON cl.call_id = ct.call_id
WHERE b.booking_ref = 'APL-1-ABC12345'
ORDER BY ct.turn_number;
```

### Get Booking Status Summary
```sql
SELECT 
  DATE(created_at) as booking_date,
  status,
  COUNT(*) as count,
  SUM(total) as total_amount
FROM bookings
WHERE tenant_id = 1
GROUP BY DATE(created_at), status
ORDER BY booking_date DESC;
```

### Get Call Duration Stats
```sql
SELECT 
  DATE(start_time) as call_date,
  COUNT(*) as total_calls,
  SUM(IF(booking_id IS NOT NULL, 1, 0)) as bookings_made,
  ROUND(AVG(duration_seconds), 1) as avg_duration_sec,
  MAX(duration_seconds) as max_duration_sec
FROM call_logs
WHERE tenant_id = 1 AND DATE(start_time) >= DATE(NOW()) - INTERVAL 7 DAY
GROUP BY DATE(start_time)
ORDER BY call_date DESC;
```

---

## Indexes for Performance

| Table | Index | Columns | Purpose |
|-------|-------|---------|---------|
| patients | idx_mobile | mobile_e164 | Fast phone lookup |
| slots | idx_tenant_date | tenant_id, date | Find slots by date |
| slots | idx_slot_availability | tenant_id, date, booked, capacity | Check availability |
| bookings | idx_call_id | call_id | Link to call |
| bookings | idx_tenant_status | tenant_id, status | Report queries |
| call_logs | idx_call_id | call_id | Call lookup |
| call_logs | idx_tenant_time | tenant_id, start_time | Time-based reports |
| call_logs | idx_booking_id | booking_id | Link to booking |
| call_turns | idx_call_id | call_id | Turn lookup |

---

## Summary

| Table | Purpose | Records Per | Timing |
|-------|---------|-------------|--------|
| **patients** | Store patient info | 1 per unique customer | Created when new patient books |
| **slots** | Appointment slots | Pre-configured | Setup before operations |
| **bookings** | Main booking | 1 per booking | Created when booking completes |
| **booking_items** | Test/package link | 1+ per booking | Created with booking |
| **call_logs** | Call metadata | 1 per call | Created at call start, updated at end |
| **call_turns** | Conversation turns | 1 per turn (9-10 typical) | Created per turn during call |

**Total records for 1 complete booking:**
- 1 Patient record (if new)
- 1 Booking record
- 1 BookingItem record
- 1 CallLog record (updated)
- 9-10 CallTurn records
- **Total: ~13-14 database operations**

All within **single atomic transaction** (steps 1-5 are all-or-nothing).

---

**Status:** ✅ **PRODUCTION READY**
