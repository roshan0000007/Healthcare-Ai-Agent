# Booking Workflow - Log Reference Guide

## What to Watch in Logs During Booking

This guide shows you what logs to look for when testing the booking workflow end-to-end.

---

## Phase 1: Booking Intent Detection

**When customer says:** "Book my slot"

**Expected logs:**
```
[ReceptionistFlow] ============ TURN X ============
[ReceptionistFlow] Session: {call_id}
[ReceptionistFlow] 👤 Customer input: Book my slot

[ReceptionistFlow] 🔍 Checking for booking intent in: 'Book my slot...'
[ReceptionistFlow] 🔍 Detecting booking intent for: 'Book my slot'
[ReceptionistFlow]    Layer 1: Booking keywords detected

[IntentEngine] 🎯 Matched alias: BOOKING (confidence: 0.95)

[ReceptionistFlow] ✅ Booking intent confirmed (confidence: 0.95)
[ReceptionistFlow]    ├─ Booking intent detected: True
```

**What it means:** System recognized "Book my slot" as a booking intent

---

## Phase 2: Booking Workflow Initialization

**Expected logs:**
```
[ReceptionistFlow] 🎯 BOOKING INTENT DETECTED - Initializing booking workflow

[ReceptionistFlow] 🎯 INITIALIZING BOOKING WORKFLOW
[ReceptionistFlow]    ├─ Call ID: {call_id}
[ReceptionistFlow]    ├─ Caller number: +919876543210
[ReceptionistFlow]    ├─ Tenant ID: 1
[ReceptionistFlow]    ├─ Language: en
[ReceptionistFlow]    └─ Initial input: 'Book my slot...'

[BookingOrch] 🆕 Initializing booking session
[BookingOrch]    ├─ Call ID: {call_id}
[BookingOrch]    ├─ Tenant ID: 1
[BookingOrch]    ├─ Caller: +919876543210
[BookingOrch]    └─ Language: en

[BookingOrch] ✅ Existing patient found: John Doe
OR
[BookingOrch] 🆕 New patient - will collect details after service

[BookingOrch] ✅ Session initialized, phase: service_selection
[BookingOrch]    Is new patient: True (or False)
[BookingOrch]    Will collect: service, name (if new), age, gender, date, time
```

**What it means:** Booking manager created, patient looked up (if exists), phase set to SERVICE_SELECTION

---

## Phase 3: Fresh Booking Detection (THE FIX!)

**Expected logs:**
```
[ReceptionistFlow] 📋 PROCESSING BOOKING WORKFLOW
[ReceptionistFlow]    ├─ Current phase: service_selection
[ReceptionistFlow]    ├─ Caller response: 'Book my slot...'
[ReceptionistFlow]    └─ Processing...

[ReceptionistFlow] 🔥 Fresh booking workflow - ask for service directly
[ReceptionistFlow]    Next field to collect: selected_service

[ReceptionistFlow] ❓ FIRST BOOKING QUESTION (service): Which test or health package would you like to book?
[ReceptionistFlow] ✅ Booking service question asked, waiting for caller response
```

**What it means:** ✅ FIXED - System correctly identifies fresh booking and asks for service directly (NO SUGGESTIONS!)

**❌ WRONG (Before Fix):**
```
[BookingOrch] ❌ No match found for: Book my slot
[BookingOrch] 💡 SUGGESTIONS_NEEDED marker detected
[ReceptionistFlow] 💡 Service not recognized - providing service suggestions
[ReceptionistFlow] ❓ SUGGESTIONS: We offer several tests including...
```

---

## Phase 4: Service Collection

**When customer says:** "Blood test"

**Expected logs:**
```
[ReceptionistFlow] 👤 Customer input: Blood test

[ReceptionistFlow] 📥 Calling BookingWorkflowOrchestrator.process_caller_response()

[BookingOrch] 📝 Processing response for field: selected_service
[BookingOrch]    Caller said: 'Blood test'

[ServiceMatch] Matching: 'Blood test' (lang: en)
[ServiceMatch] ✅ Matched: Blood Test (ID: 1, Price: 500)

[ReceptionistFlow] ✅ Processed field: selected_service
[ReceptionistFlow]    ├─ Success: True
[ReceptionistFlow]    ├─ Field value: {...service details...}
[ReceptionistFlow]    └─ Collected details: 1

[BookingStateManager] Recorded selected_service={...} (confidence: 0.95)
```

**What it means:** Service extracted and saved to booking state

---

## Phase 5: Patient Details Collection (Turns 3-6)

**Expected log pattern for each field:**

```
[ReceptionistFlow] ============ TURN 3 ============
[ReceptionistFlow] 👤 Customer input: John Doe

[BookingOrch] 📝 Processing response for field: patient_name
[BookingOrch]    Caller said: 'John Doe'

[ReceptionistFlow] ✅ Processed field: patient_name
[ReceptionistFlow]    ├─ Success: True
[ReceptionistFlow]    ├─ Current phase: service_selection
[ReceptionistFlow]    └─ Collected details: 2 (service + name)

[BookingStateManager] Recorded patient_name=John Doe (confidence: 0.95)
```

**Fields collected in order:**
1. Turn 2: Service
2. Turn 3: Patient Name
3. Turn 4: Patient Age
4. Turn 5: Patient Gender
5. Turn 6: Preferred Date
6. Turn 7: Preferred Time
7. Turn 8: Collection Mode
8. Turn 9: Collection Address (if home)
9. Turn 10: Collection PIN (if home)

---

## Phase 6: Booking Completion

**When all 9 fields collected:**

**Expected logs:**
```
[ReceptionistFlow] 🎉 ALL BOOKING DETAILS COLLECTED - MOVING TO CONFIRMATION
[ReceptionistFlow]    ├─ Patient: John Doe
[ReceptionistFlow]    ├─ Service: Blood Test
[ReceptionistFlow]    ├─ Date: 25-Dec-2026
[ReceptionistFlow]    ├─ Time: 10:00 AM
[ReceptionistFlow]    └─ Collection: Home
```

**What it means:** All fields collected successfully, ready for confirmation

---

## Phase 7: Database Save

**Expected logs:**
```
[ReceptionistFlow] 💾 Persisting booking to database...

[BookingOrch] 🔥 6-STEP ATOMIC BOOKING PERSISTENCE
[BookingOrch] 1️⃣  STEP 1: Validate all fields... ✅
[BookingOrch] 2️⃣  STEP 2: Create/Update Patient... ✅ Patient ID: 42
[BookingOrch] 3️⃣  STEP 3: Create Booking Transaction... ✅ Booking ID: 1234
[BookingOrch] 4️⃣  STEP 4: Persist all data... ✅
[BookingOrch] 5️⃣  STEP 5: Log completion event... ✅
[BookingOrch] 6️⃣  STEP 6: Schedule async export... ✅ (Google Sheets)

[ReceptionistFlow] ✅ BOOKING SAVED SUCCESSFULLY
[ReceptionistFlow]    ├─ Booking reference: APL-1-XYZ789
[ReceptionistFlow]    ├─ Booking ID: 1234
[ReceptionistFlow]    ├─ Patient ID: 42
[ReceptionistFlow]    ├─ Slot ID: 567
[ReceptionistFlow]    └─ 📊 Database saved: patient, booking, booking_items, slot, call_log
```

**What it means:** All 5 tables saved successfully with atomic transaction

**❌ ERROR (if database fails):**
```
[ReceptionistFlow] ❌ BOOKING DATABASE PERSISTENCE FAILED
[ReceptionistFlow]    Details: {error message}
```

---

## Phase 8: Confirmation Message Generation

**Expected logs:**
```
[BookingOrch] 📢 Generating confirmation message...
[BookingOrch] ✅ Message generated

[ReceptionistFlow] 📢 CONFIRMATION MESSAGE WITH ALL DETAILS:
[ReceptionistFlow]    Your booking reference is: APL-1-XYZ789
[ReceptionistFlow]    For: John Doe (Age: 35, Male)
[ReceptionistFlow]    Service: Blood Test - Rs. 500
[ReceptionistFlow]    Date: 25-Dec-2026, Time: 10:00 AM
[ReceptionistFlow]    Collection: Home - 123 Main Street, PIN 400001
[ReceptionistFlow]    Total: Rs. 500
```

**What it means:** Confirmation message generated with all details

---

## Phase 9: TTS Synthesis

**Expected logs:**
```
[ReceptionistFlow] 🎙️ Starting response synthesis: {response_id}
[ReceptionistFlow]    ├─ Purpose: booking_confirmation
[ReceptionistFlow]    ├─ Language: en
[ReceptionistFlow]    └─ Text: Your booking reference is...

[TTSService] 🌍 LANGUAGE RESTRICTION CHECK
[TTSService]    ├─ Target language: en
[TTSService]    └─ ✅ Language: English (no restriction)

[TTSService] 🔥 PHASE 5: Processing response for natural delivery...

[AudioGater] 🔇 Audio input GATED (response {response_id})
[AudioGater]    ├─ Phase: INPUT_GATED_BEFORE_SYNTHESIS
[AudioGater]    ├─ Reason: Entering TTS/playback context
[AudioGater]    └─ STT/VAD ingestion: DISABLED
```

**What it means:** Confirmation message being converted to audio (TTS), audio input gated to prevent interference

---

## Phase 10: Google Sheets Export

**Expected logs:**
```
[BookingOrch] 📤 ASYNC: Exporting to Google Sheets...
[BookingOrch]    Booking ref: APL-1-XYZ789
[BookingOrch]    Webhook: {webhook_url}
[BookingOrch]    ✅ Export queued (non-blocking)

[WebhookClient] 📡 Sending POST to: {webhook_url}
[WebhookClient] ✅ Response: 200 OK
[WebhookClient] ✅ Booking row created in Google Sheets
```

**What it means:** Booking data sent to Google Sheets via webhook (doesn't block confirmation)

**Check Google Sheets:**
- New row appears with: Booking Ref, Name, Service, Date, Time, Total, Status

---

## Phase 11: Booking Complete

**Expected logs:**
```
[ReceptionistFlow] ✅✅✅ BOOKING FLOW COMPLETE - ALL DETAILS SAVED TO DATABASE AND GOOGLE SHEETS

[CallAuditLogger] 📊 Logged booking: APL-1-XYZ789
[CallAuditLogger]    ├─ Patient: John Doe
[CallAuditLogger]    ├─ Service: Blood Test
[CallAuditLogger]    └─ Amount: Rs. 500
```

**What it means:** ✅ ENTIRE BOOKING WORKFLOW COMPLETE

---

## Common Error Patterns to Watch For

### ❌ Error 1: Suggestions Instead of Question
**Wrong logs:**
```
[BookingOrch] ❌ No match found for: Book my slot
[ReceptionistFlow] 💡 Service not recognized - providing service suggestions
```
**Fix applied:** Skip service extraction for fresh booking, ask directly

### ❌ Error 2: Database Connection
**Wrong logs:**
```
pymysql.err.OperationalError: (1045, "Access denied for user 'root'@'localhost'")
```
**Solution:** Check MySQL running, verify credentials in `.env`

### ❌ Error 3: Missing Fields
**Wrong logs:**
```
[BookingStateManager] ⚠️  Missing fields: ['patient_name', 'patient_age']
```
**Solution:** Ensure all 9 fields collected before saving

### ❌ Error 4: Vector DB Not Found
**Wrong logs:**
```
[VectorDatabase] ❌ Chroma client not initialized
```
**Solution:** Ensure ChromaDB is initialized with documents

---

## Quick Verification Checklist

When testing booking workflow, verify these logs appear IN ORDER:

- [ ] Booking intent detected: `✅ Booking intent confirmed (confidence: 0.95)`
- [ ] Booking initialized: `✅ Session initialized, phase: service_selection`
- [ ] Fresh booking detected: `🔥 Fresh booking workflow - ask for service directly`
- [ ] Service collected: `✅ Processed field: selected_service`
- [ ] Patient details collected (7 more fields)
- [ ] All fields complete: `🎉 ALL BOOKING DETAILS COLLECTED`
- [ ] Database saved: `📊 Database saved: patient, booking, booking_items, slot, call_log`
- [ ] Confirmation generated: `📢 Generating confirmation message...`
- [ ] Confirmation played: `🎙️ Starting response synthesis: booking_confirmation`
- [ ] Google Sheets exported: `📤 Exporting to Google Sheets...`
- [ ] Workflow complete: `✅✅✅ BOOKING FLOW COMPLETE`

---

## Testing Commands

### Unit Tests Only (No Database)
```bash
python scripts/test_booking_logic.py
```
Expected: 6/6 PASS

### Full E2E Test (Requires Database)
```bash
python scripts/test_booking_workflow_e2e.py
```
Expected: All database tables populated, confirmation message generated

### Manual Testing
1. Start application: `python main.py`
2. Place a call to the system
3. When asked to speak, say: "Book my slot"
4. Follow system prompts to provide booking details
5. Watch logs for phases 1-11 above
6. Check database for 5 populated tables
7. Check Google Sheets for new booking row

---

## Support

If logs don't match expected pattern:
1. Check the error pattern against "Common Error Patterns" section
2. Verify database credentials and connectivity
3. Review `BOOKING_WORKFLOW_FIX_VERIFICATION.md` for overview
4. Check `README.md` for overall system setup
