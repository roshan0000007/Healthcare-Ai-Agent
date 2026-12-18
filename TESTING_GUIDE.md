# Testing Guide - Apollo Healthcare Booking Flow Fixes

## Quick Test Scenario

### Setup
1. Ensure MySQL is running and database is populated
2. Start the application: `python main.py`
3. Make a test call to the system

### Test Case 1: Complete Booking (User Provides All Details)

**Steps:**
1. Call arrives
2. Select language (press 1 for English)
3. Say "I want to book an appointment"
4. Select test type (e.g., "Thyroid test")
5. Provide name, age, gender, date, time, collection mode
6. Confirm booking

**Expected Results:**
```
✅ bookings table: Row inserted with status='confirmed'
✅ slots table: booked counter incremented
✅ patients table: New patient or existing found
✅ conversation_history: Saved with detected_intent='booking_inquiry'
✅ customer_name: Populated (extracted from "Thank you, X")
✅ extracted_slots: Contains all booking details
✅ Google Sheets: New row exported
```

**Verification SQL:**
```sql
SELECT * FROM conversation_history ORDER BY created_at DESC LIMIT 1;
SELECT * FROM bookings ORDER BY created_at DESC LIMIT 1;
SELECT * FROM slots WHERE id = {slot_id};
SELECT * FROM patients WHERE caller_phone = '+917991730704';
```

---

### Test Case 2: Incomplete Booking (User Hangs Up Mid-Booking)

**Steps:**
1. Call arrives
2. Select language
3. Say "I want to book an appointment"
4. Select test type
5. Provide name and age
6. **User hangs up during booking (before completing all fields)**

**Expected Results:**
```
✅ conversation_history: Full conversation saved
✅ detected_intent: 'booking_inquiry' (from conversation keywords)
✅ customer_name: 'Okay' (extracted from assistant's "Thank you, Okay")
✅ extracted_slots: Populated with captured fields (name, age, service)
✅ bookings table: Entry created if package + slot captured ✨ NEW
✅ slots table: booked incremented if booking saved ✨ NEW
✅ patients table: Patient created/found ✨ NEW
✅ Google Sheets: Export triggered for partial booking ✨ NEW
```

**Verification SQL:**
```sql
SELECT conversation_text, detected_intent, customer_name, extracted_slots 
FROM conversation_history ORDER BY created_at DESC LIMIT 1;

SELECT * FROM bookings ORDER BY created_at DESC LIMIT 1;
```

---

### Test Case 3: Check Logs

**Expected Log Patterns:**

For conversation saving:
```
[ConvService] 🔥 DETECTED BOOKING INTENT FROM CONVERSATION
[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from Thank you): Okay
[ConvService] ✅ CONVERSATION SAVED SUCCESSFULLY
```

For partial booking persistence:
```
[CallHandler] 💾 BOOKING FLOW WAS ACTIVE - Attempting to persist partial booking...
[CallHandler] 🔍 Partial booking found:
[CallHandler]    ├─ Patient: Okay
[CallHandler]    ├─ Phone: +917991730704
[CallHandler] ✅ PARTIAL BOOKING PERSISTED!
[CallHandler]    ├─ Booking ID: {id}
[CallHandler]    ├─ Reference: {booking_ref}
[CallHandler] 📊 Triggering Google Sheets export for partial booking...
[CallHandler] ✅ Google Sheets export triggered
```

---

## Detailed Testing Checklist

### Part 1: Conversation Saving

- [ ] **Greeting is captured**
  - SQL: `SELECT conversation_text FROM conversation_history LIMIT 1;`
  - Should contain: "Assistant: [Greeting message]"

- [ ] **Full conversation is saved**
  - SQL: `SELECT conversation_text FROM conversation_history ORDER BY created_at DESC LIMIT 1;`
  - Should contain entire call transcript

- [ ] **Intent is detected correctly**
  - SQL: `SELECT detected_intent FROM conversation_history WHERE conversation_text LIKE '%book%';`
  - Should show: `booking_inquiry` or `appointment_booking`

- [ ] **Customer name is extracted**
  - SQL: `SELECT customer_name FROM conversation_history WHERE customer_name IS NOT NULL;`
  - Should show extracted names (e.g., "Okay", "John", etc.)

---

### Part 2: Booking Persistence

- [ ] **Bookings are saved**
  - SQL: `SELECT COUNT(*) FROM bookings;`
  - Should be > 0 after test calls

- [ ] **Booking reference generated**
  - SQL: `SELECT booking_ref FROM bookings LIMIT 1;`
  - Should be: `APL-{tenant_id}-{random}`

- [ ] **Patient linked correctly**
  - SQL: `SELECT patient_id, patient_name FROM bookings LIMIT 1;`
  - Should have valid patient_id

- [ ] **Slot linked correctly**
  - SQL: `SELECT slot_id FROM bookings LIMIT 1;`
  - Should have valid slot_id

---

### Part 3: Slots Update

- [ ] **Booked counter incremented**
  - SQL: `SELECT booked FROM slots WHERE id IN (SELECT DISTINCT slot_id FROM bookings);`
  - Should show booked >= 1

- [ ] **Capacity respected**
  - SQL: `SELECT booked, capacity FROM slots;`
  - Booked should never exceed capacity

---

### Part 4: Patients Table

- [ ] **New patients created**
  - SQL: `SELECT COUNT(*) FROM patients;`
  - Should increase with new caller numbers

- [ ] **Existing patients found**
  - SQL: `SELECT * FROM patients WHERE caller_phone = '+917991730704';`
  - Should reuse if caller calls again

- [ ] **Patient details captured**
  - SQL: `SELECT name, age, gender FROM patients;`
  - Should have populated fields (if provided during booking)

---

### Part 5: Extracted Slots

- [ ] **Slots object is JSON**
  - SQL: `SELECT extracted_slots FROM conversation_history LIMIT 1;`
  - Should be valid JSON: `{...fields...}`

- [ ] **Contains booking details**
  - Should include: customer_name, service_id, slot_id, collection_mode, etc.

- [ ] **No NULL values in slots**
  - Only fields with actual values should be present

---

### Part 6: Google Sheets Export

- [ ] **Webhook URL configured**
  - Check `.env`: `GOOGLE_SHEETS_WEBHOOK_URL` should be set

- [ ] **Export triggered**
  - Check logs for: `[BookingOrch] ✅ Step 6: Preparing Google Sheets export (async)`

- [ ] **Sheet received data**
  - Check Google Sheets: New row with booking details

- [ ] **Async export doesn't block**
  - Booking should be saved even if Sheets export fails
  - Check logs for: `⚠️ Error triggering Google Sheets export` (warning, not error)

---

## Common Issues & Troubleshooting

### Issue: `customer_name` is still NULL

**Check:**
1. Is "Thank you, X" pattern being used? 
   - Logs should show: `[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from Thank you): X`
2. Is receptionist.context.customer_name being passed?
   - Check logs: `[CallHandler]    └─ customer_name: {value}`
3. Is database column nullable?
   - SQL: `DESC conversation_history;` - check customer_name field

**Fix:**
- If pattern not matching, check actual conversation text in DB
- Add additional extraction pattern if needed

---

### Issue: `bookings` table still empty

**Check:**
1. Is booking_manager initialized?
   - Logs should show: `[ReceptionistFlow] 🎯 BOOKING INTENT DETECTED - Initializing booking workflow`
2. Are minimum fields captured?
   - Logs should show: `[CallHandler] 🔍 Partial booking found:`
3. Is persistence called?
   - Logs should show: `[CallHandler] 💾 BOOKING FLOW WAS ACTIVE - Attempting to persist partial booking...`

**Fix:**
- Check if booking flow is being triggered
- Verify booking_manager.state has selected_package_id and slot_id
- Check for errors in `persist_complete_booking()` logs

---

### Issue: `slots.booked` not incrementing

**Check:**
1. Is booking actually saved?
   - SQL: `SELECT * FROM bookings;` should have entries
2. Is slot_id valid?
   - SQL: `SELECT * FROM slots WHERE id = {slot_id};` should exist
3. Is database transaction committed?
   - Check logs for: `✅ BOOKING PERSISTED SUCCESSFULLY`

**Fix:**
- Ensure booking saves successfully first
- Check `BookingPersistenceService.persist_complete_booking()` logs for STEP 5

---

### Issue: Google Sheets not receiving data

**Check:**
1. Is webhook URL set?
   - `grep GOOGLE_SHEETS_WEBHOOK_URL .env`
2. Is export triggered?
   - Logs should show: `📊 Triggering Google Sheets export`
3. Is async task started?
   - Should see background thread start

**Fix:**
- Verify webhook URL is correct
- Check network connectivity to Google Sheets
- Monitor logs for export errors (may be async, check after 2-3 seconds)

---

## Regression Testing

After fixes, verify existing functionality still works:

- [ ] Non-booking calls still save to conversation_history
- [ ] General queries still detected as "general_query" (not all calls are bookings)
- [ ] Call logs created correctly
- [ ] Audio still plays and records properly
- [ ] STT still transcribes correctly
- [ ] TTS still responds correctly

---

## Performance Checks

- [ ] Partial booking persistence doesn't slow down call_end
  - Should complete in < 500ms
  - Check logs for timing

- [ ] Google Sheets export doesn't block conversation save
  - Export should be async (fire-and-forget)
  - Conversation save should complete in < 100ms

- [ ] No memory leaks with global registry
  - `_active_conversations` should clean up entries
  - `remove_receptionist_flow(call_id)` called on cleanup

---

## Deployment Checklist

- [ ] Code passes syntax check
- [ ] No new dependencies added
- [ ] No breaking changes to existing APIs
- [ ] Database schema unchanged (only logic changes)
- [ ] Logging doesn't create excessive output
- [ ] All changes in existing files only (no new files)
- [ ] Can rollback by reverting two files:
  - `src/services/conversation_service.py`
  - `src/handlers/call_handler.py`

---

## Support

For issues:
1. Check logs for error messages
2. Verify database connectivity
3. Check `.env` configuration (especially GOOGLE_SHEETS_WEBHOOK_URL)
4. Run SQL verification queries above
5. Check if syntax errors with: `python -m py_compile src/handlers/call_handler.py`
