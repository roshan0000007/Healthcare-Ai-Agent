# Google Sheets Booking Exporter - 8 Column Update

## Status: ✅ COMPLETED

Updated Google Sheets booking exporter to export ONLY 8 required columns after booking confirmation. Removed all unnecessary columns and simplified the export flow.

---

## Changes Made

### 1. `src/services/google_sheets_booking_exporter.py`
**Changes:**
- Replaced 45-column FIELD_MAPPING with 8-column mapping only
- Updated REQUIRED_FIELDS to include only 8 fields
- Cleaned up duplicate class definitions (file had duplicate code)
- Updated column header names to match user specification format:
  - `'Total Amount (₹)'` - shows currency symbol
  - `'Date (DD-Mon-YYYY)'` - shows expected format
  - `'Time (HH:MM)'` - shows expected format
  - `'Collection Mode (Center/Home)'` - shows options

**8 Required Columns in Order:**
1. Booking Reference (`booking_ref`)
2. Patient Name (`patient_name`)
3. Service Name (`service_name`)
4. Total Amount (₹) (`total_amount`)
5. Date (DD-Mon-YYYY) (`appointment_date`)
6. Time (HH:MM) (`appointment_time`)
7. Collection Mode (Center/Home) (`collection_mode`)
8. Collection Address (`collection_address`)

**Updated Methods:**
- `initialize_sheet_headers()` - Now creates headers with only 8 columns
- `export_booking()` - Validates only 8 required fields
- `_validate_required_fields()` - Checks only 8 fields are present
- `_prepare_payload()` - Maps only 8 fields to column names
- `prepare_booking_export_data()` - Returns only 8 required columns (removed: booking_id, call_id, tenant_id, patient_id, patient_phone, patient_age, patient_gender, service_type, service_id, service_price, slot_id, collection_center, collection_pin, payment_status, booking_status, confirmation_sent, call_duration, call_language, stt_confidence, turns_taken, timestamps)

---

### 2. `src/voice/receptionist_flow.py`
**Location:** Lines 391-417 (booking export section)

**Changes:**
- Updated `sheets_data` dictionary to include ONLY 8 required columns
- Removed 20+ unnecessary fields from export data
- Added log message indicating "8 columns" export
- Simplified data preparation with clean field mapping

**Before:** 24 fields exported
**After:** 8 fields exported

**Fields Removed from Export:**
- booking_id, call_id, tenant_id, patient_id, patient_phone, patient_age, patient_gender
- service_type, service_id, service_price
- collection_center, collection_pin
- payment_status, booking_status, confirmation_sent
- call_language, booking_created_at, exported_at

---

## Verification

✅ Both files compile without syntax errors:
- `src/services/google_sheets_booking_exporter.py` - OK
- `src/voice/receptionist_flow.py` - OK

---

## Flow After Booking Confirmation

1. **Booking Complete** → `booking_state` confirmed
2. **Prepare Export Data** → Extract only 8 required columns from `booking_manager.state`
3. **Export to Google Sheets** → Send 8-column row to webhook/API
4. **Initialize Columns** → Sheet headers auto-created with 8 columns on first run
5. **Record Booking** → Row added with only required data

---

## Google Sheet Structure

| Booking Reference | Patient Name | Service Name | Total Amount (₹) | Date (DD-Mon-YYYY) | Time (HH:MM) | Collection Mode (Center/Home) | Collection Address |
|---|---|---|---|---|---|---|---|
| APL-1-XXXXXXXX | John Doe | Doctor/OPD | 500 | 20-Dec-2026 | 10:00 | Center | Apollo Health Center, Main St |

---

## Configuration

No changes needed to environment variables or configuration:
- `GOOGLE_APPLICATION_CREDENTIALS` - Same
- `GOOGLE_SHEET_ID` - Same
- `GOOGLE_SHEET_TAB` - Same (default: 'Apollo_healthcare')

---

## Testing Checklist

- [ ] Run application and trigger booking flow
- [ ] Verify booking confirmation message plays after booking completes
- [ ] Check Google Sheet has 8 columns after first booking export
- [ ] Verify exported row contains only 8 columns
- [ ] Confirm column headers match specification:
  - Booking Reference
  - Patient Name
  - Service Name
  - Total Amount (₹)
  - Date (DD-Mon-YYYY)
  - Time (HH:MM)
  - Collection Mode (Center/Home)
  - Collection Address

---

## Notes

- All 8 columns are REQUIRED for export to succeed
- If any of the 8 fields is missing/None, export will fail with error log
- Webhook receives only 8 columns in `data` payload
- Sheet headers auto-created on first run if not present
- Existing sheets with old columns (45+) will not be modified; new bookings will only export 8 columns
