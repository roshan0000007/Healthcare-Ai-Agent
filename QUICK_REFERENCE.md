# Booking Flow - Quick Reference Guide

## What Was Fixed ✅

### 1. Import Error (CRITICAL)
**Error Message**: `cannot import name 'db' from 'src.db'`

**What was wrong:**
```python
# ❌ WRONG - doesn't exist
from src.db import db

# ✅ CORRECT - defined in models.py
from src.models import db
```

**Where fixed:**
- `src/handlers/call_handler.py` (2 locations)
- `src/services/healthcare_intent_matcher.py`

---

## Complete Booking Flow (Now Working ✅)

### Flow Diagram
```
Customer Says "Book a slot"
        ↓
Booking Intent Detected ✅
        ↓
Collect Details One-by-One ✅
   1. Service (Test/Package) ✅
   2. Patient Name ✅
   3. Patient Age ✅
   4. Patient Gender ✅
   5. Appointment Date ✅
   6. Appointment Time ✅
   7. Collection Mode (Center/Home) ✅
        ↓
Save to Database (ATOMIC) ✅
   - Create/lookup patient
   - Create booking record
   - Create booking items
   - Reserve slot (increment counter)
   - Link to call log
        ↓
Export to Google Sheets ✅
   (Async, doesn't block call)
        ↓
Generate Confirmation Message ✅
   (With ALL booking details)
        ↓
Play Confirmation Audio ✅
   (Multilingual: EN, HI, BN)
        ↓
Save Conversation to Database ✅
   (Full call transcript)
        ↓
Call Ends
```

---

## Booking Details Collected & Saved

### Every booking saves:

| Field | Saved To | Sample Value |
|-------|----------|--------------|
| **Booking Reference** | DB + Confirmation | APL-1-A7F3C5B2 |
| **Patient Name** | DB + Google Sheets | Roshan Pandey |
| **Patient Age** | DB + Google Sheets | 22 |
| **Patient Gender** | DB + Google Sheets | M/F/O |
| **Patient Phone** | DB + Google Sheets | +919876543210 |
| **Service/Test** | DB + Google Sheets | Thyroid Stimulating Hormone |
| **Service Price** | DB + Google Sheets | ₹400 |
| **Appointment Date** | DB + Google Sheets | 2026-12-19 |
| **Appointment Time** | DB + Google Sheets | 12:00 |
| **Collection Mode** | DB + Google Sheets | Center / Home |
| **Collection Address** | DB + Google Sheets | (if home) Address line |
| **Collection PIN** | DB + Google Sheets | (if home) PIN code |
| **Call ID** | DB + Google Sheets | call_xyz_123 |
| **Call Language** | DB + Google Sheets | en / hi / bn |
| **Full Conversation** | Database | Complete transcript |

---

## Logs to Check

### Success Flow Logs
```
[ReceptionistFlow] ✅ Booking workflow initialized
[ReceptionistFlow] ✅ Processed field: service_name
[ReceptionistFlow] ✅ Processed field: patient_name
[ReceptionistFlow] 🎉 ALL BOOKING DETAILS COLLECTED
[BookingOrch] ✅ BOOKING PERSISTED SUCCESSFULLY
[ReceptionistFlow] ✅ BOOKING SAVED SUCCESSFULLY
[ReceptionistFlow] ✅ Google Sheets export successful
[ReceptionistFlow] ✅✅✅ BOOKING FLOW COMPLETE
```

### Error Logs (Before Fix)
```
⚠️ Error updating CallLog: cannot import name 'db' from 'src.db'
```
**Status**: ✅ FIXED

---

## Database Tables Updated Per Booking

### patients table
```sql
INSERT INTO patients (phone, name, age, gender, created_at)
VALUES ('+919876543210', 'Roshan Pandey', 22, 'O', NOW())
```

### bookings table
```sql
INSERT INTO bookings (booking_ref, tenant_id, patient_id, call_id, slot_id, total, status)
VALUES ('APL-1-A7F3C5B2', 1, 123, 'call_xyz', 456, 400, 'confirmed')
```

### booking_items table
```sql
INSERT INTO booking_items (booking_id, test_id, price)
VALUES (789, 2, 400)
```

### slots table (Updated)
```sql
UPDATE slots SET booked = booked + 1 WHERE id = 456
```

### call_logs table
```sql
UPDATE call_logs 
SET booking_id = 789,
    patient_id = 123,
    conversation_text = '[Full conversation text...]',
    end_time = NOW(),
    duration_seconds = 180
WHERE call_id = 'call_xyz'
```

---

## Confirmation Message Example

### English
```
Your booking has been confirmed successfully!

Booking Details:
📋 Reference Number: APL-1-A7F3C5B2
👤 Patient Name: Roshan Pandey
🏥 Service: Thyroid Stimulating Hormone
💰 Total Amount: ₹400
📅 Date: 19-Dec-2026
⏰ Time: 12:00
📍 Collection Mode: Center

Please save your reference number APL-1-A7F3C5B2 for your records.
You will receive a confirmation SMS shortly.
Thank you for choosing Apollo Healthcare!
```

### Hindi
```
आपकी बुकिंग सफलतापूर्वक पूरी हो गई है!

बुकिंग विवरण:
📋 संदर्भ नंबर: APL-1-A7F3C5B2
👤 रोगी का नाम: Roshan Pandey
🏥 सेवा: Thyroid Stimulating Hormone
💰 कुल राशि: ₹400
📅 तारीख: 19-Dec-2026
⏰ समय: 12:00
📍 संग्रह विधि: केंद्र पर

कृपया अपने संदर्भ नंबर APL-1-A7F3C5B2 को नोट करें।
आपको कुछ समय में एक पुष्टि एसएमएस प्राप्त होगा।
धन्यवाद! अपॉलो हेल्थकेयर में आपका स्वागत है।
```

### Bengali
```
আপনার বুকিং সফলভাবে সম্পন্ন হয়েছে!

বুকিং বিবরণ:
📋 রেফারেন্স নম্বর: APL-1-A7F3C5B2
👤 রোগীর নাম: Roshan Pandey
🏥 সেবা: Thyroid Stimulating Hormone
💰 মোট পরিমাণ: ₹400
📅 তারিখ: 19-Dec-2026
⏰ সময়: 12:00
📍 সংগ্রহ পদ্ধতি: কেন্দ্রে

অনুগ্রহ করে আপনার রেফারেন্স নম্বর APL-1-A7F3C5B2 মনে রাখুন।
আপনি শীঘ্রই একটি নিশ্চিতকরণ এসএমএস পাবেন।
ধন্যবাদ! অ্যাপোলো হেলথকেয়ারে আপনাকে স্বাগতম।
```

---

## Testing

### Quick Test
```bash
# Test the complete booking flow
python scripts/test_booking_e2e_flow.py
```

### Expected Output
```
🧪 BOOKING FLOW END-TO-END TEST
   ✅ Booking initialized
   ✅ Details collected (7 fields)
   ✅ Database persisted (Booking: APL-1-XXXXX)
   ✅ Confirmation message generated
   ✅ Google Sheets export queued

✅✅✅ END-TO-END TEST SUCCESSFUL
🎉 ALL TESTS PASSED!
```

---

## Troubleshooting

### Problem: No booking saved to database
**Check:**
1. ✅ Database connection: `SQLALCHEMY_DATABASE_URI` correct?
2. ✅ Tables exist: Run schema creation script
3. ✅ User permissions: Can INSERT to patients, bookings, booking_items?
4. ✅ Logs: Look for `[BookingOrch]` error messages

### Problem: Google Sheets not updating
**Check:**
1. ✅ Webhook URL: `GOOGLE_SHEETS_WEBHOOK_URL` set?
2. ✅ Credentials: `GOOGLE_APPLICATION_CREDENTIALS` valid?
3. ✅ Sheet ID: `GOOGLE_SHEET_ID` correct?
4. ✅ Logs: Look for `[GoogleSheets]` messages

### Problem: Confirmation message not played
**Check:**
1. ✅ TTS service running?
2. ✅ Media service has available port?
3. ✅ Audio codec settings correct?
4. ✅ Logs: Look for TTS synthesis errors

### Problem: Import error still appears
**Check:**
1. ✅ Restart application after changes
2. ✅ Verify files modified:
   - `src/handlers/call_handler.py`
   - `src/services/healthcare_intent_matcher.py`
3. ✅ Check for `from src.models import db` (not `from src.db`)

---

## Key Files

| File | Purpose | Status |
|------|---------|--------|
| `src/handlers/call_handler.py` | Handles call lifecycle | ✅ Fixed |
| `src/voice/receptionist_flow.py` | Manages booking flow | ✅ Working |
| `src/services/booking_workflow_orchestrator.py` | Orchestrates booking steps | ✅ Working |
| `src/services/booking_persistence_service.py` | Saves to database | ✅ Working |
| `src/services/google_sheets_booking_exporter.py` | Exports to sheets | ✅ Working |
| `src/services/healthcare_intent_matcher.py` | Intent detection | ✅ Fixed |
| `src/models.py` | Database models | ✅ Working |

---

## Configuration

### Environment Variables Needed
```bash
# Database
SQLALCHEMY_DATABASE_URI=mysql+pymysql://user:password@localhost/apollo_healthcare

# Google Sheets
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service_account.json
GOOGLE_SHEET_ID=your_spreadsheet_id
GOOGLE_SHEET_TAB=Apollo_healthcare

# Optional: Webhook (alternative to direct API)
GOOGLE_SHEETS_WEBHOOK_URL=https://webhook.site/your_webhook_id
```

---

## Summary ✅

**All Issues Fixed:**
- ✅ Import error resolved
- ✅ Booking details collected and logged
- ✅ Database persistence working (atomic transaction)
- ✅ Google Sheets export async (non-blocking)
- ✅ Confirmation message generated (multilingual)
- ✅ Confirmation played via TTS
- ✅ Call log updated with conversation

**Status**: ✅ READY FOR PRODUCTION

**Documentation:**
- 📄 `BOOKING_FLOW_COMPLETE.md` - Detailed documentation
- 📄 `FIXES_APPLIED_SESSION.md` - All fixes and verification
- 📄 `QUICK_REFERENCE.md` - This file (quick guide)
- 🧪 `scripts/test_booking_e2e_flow.py` - Test script

---

**Last Updated**: 2026-12-18
