# Test Scenario: Booking Response Flow with Acknowledgments

## Test Environment
- Database: MySQL (Apollo Healthcare)
- Language: Hindi (hi)
- Tenant: 1
- Test Date: December 16, 2026

---

## Scenario 1: Complete Hindi Booking Flow

### Setup
- Customer calls phone number: +919876543210
- Language detected: Hindi
- Caller is new patient (new_patient = True)

### Execution Flow

#### Turn 1: Service Selection (Hindi Package Name)
```
Customer Input: "मुझे सुपर पैकेज लेना है।"

Expected Processing:
1. [STTProcessor] Confidence: 0.80
   Input: "मुझे सुपर पैकेज लेना है।"

2. [BookingExtract] Field: selected_service
   - Clean query: "मुझे सुपर पैकेज लेना है" (remove danda)
   - Normalize: "मुझे super पैकेज लेना है" (apply hindi_package_map)
   - Filter: "super" (remove hindi_fillers)
   
3. [ServiceMatch] Match by keyword
   - Query: "super"
   - Target: "apollo prohealth super" (package code: SUPER)
   - Score: 1 common word ("super") / 2 total words = 0.5
   - Result: ✅ MATCH (score 0.5 > 0.4 threshold)
   - Returned: ServiceMatch(type='package', name='Apollo ProHealth Super', price=7400)

4. [BookingStateManager] Field collected
   - selected_service = {type: 'package', id: X, name: 'Apollo ProHealth Super', price: 7400}
   - Phase advance: PATIENT_DETAILS (for new patients)

5. [ReceptionistFlow] Generate acknowledgment
   - Method: BookingWorkflowOrchestrator.generate_field_acknowledgment()
   - Field: 'selected_service'
   - Language: 'hi'
   - Response: "बढ़िया! आपने Apollo ProHealth Super पैकेज (₹7400) चुना है। अब, आपका नाम क्या है?"

Expected Response: "बढ़िया! आपने Apollo ProHealth Super पैकेज (₹7400) चुना है। अब, आपका नाम क्या है?"
✅ MATCH - Specific to customer input, includes next question
```

#### Turn 2: Patient Name
```
Customer Input: "राजेश कुमार"

Expected Processing:
1. [BookingExtract] Field: patient_name
   - Validation: Valid name (letters only, length 2-100)
   - Value: "राजेश कुमार"
   - Stored: booking_manager.state.patient_name = "राजेश कुमार"

2. [ReceptionistFlow] Generate acknowledgment
   - Field: 'patient_name'
   - Language: 'hi'
   - Response: "धन्यवाद, राजेश कुमार। आप कितने साल के हैं?"

Expected Response: "धन्यवाद, राजेश कुमार। आप कितने साल के हैं?"
✅ MATCH - Acknowledges name, asks age
```

#### Turn 3: Patient Age
```
Customer Input: "पैंतीस साल" or "35"

Expected Processing:
1. [BookingExtract] Field: patient_age
   - Extract: 35 (regex: \d+)
   - Validation: 1 <= 35 <= 120 ✅
   - Stored: booking_manager.state.patient_age = 35

2. [ReceptionistFlow] Generate acknowledgment
   - Field: 'patient_age'
   - Language: 'hi'
   - Response: "ठीक है, आप 35 साल के हैं। आपका लिंग क्या है?"

Expected Response: "ठीक है, आप 35 साल के हैं। आपका लिंग क्या है?"
✅ MATCH - Confirms age, asks gender
```

#### Turn 4: Patient Gender
```
Customer Input: "पुरुष" or "male"

Expected Processing:
1. [BookingExtract] Field: patient_gender
   - Match: "पुरुष" found in hindi gender list → 'M'
   - Value: 'M'
   - Stored: booking_manager.state.patient_gender = 'M'

2. [BookingStateManager] Phase advance
   - All patient details collected
   - Advance to: DATE_SELECTION

3. [ReceptionistFlow] Generate acknowledgment
   - Field: 'patient_gender'
   - Language: 'hi'
   - Response: "बहुत अच्छा! अब, आप परीक्षण कब बुक करना चाहते हैं?"

Expected Response: "बहुत अच्छा! अब, आप परीक्षण कब बुक करना चाहते हैं?"
✅ MATCH - Transitions to date selection
```

#### Turn 5: Preferred Date
```
Customer Input: "कल" or "कल सुबह" or "2026-12-17"

Expected Processing:
1. [SlotQueryService] Parse date expression
   - Input: "कल" (tomorrow)
   - Parsed: 2026-12-17 (from system date + 1 day)
   - Validation: Available slots exist for this date ✅

2. [BookingStateManager] Phase advance
   - Advance to: TIME_SELECTION

3. [ReceptionistFlow] Generate acknowledgment
   - Field: 'preferred_date'
   - Language: 'hi'
   - Response: "बढ़िया! तारीख 2026-12-17 पर सेट कर दी गई है। आप कौन सा समय पसंद करते हैं?"

Expected Response: "बढ़िया! तारीख 2026-12-17 पर सेट कर दी गई है। आप कौन सा समय पसंद करते हैं?"
✅ MATCH - Confirms date with specific date, asks time
```

#### Turn 6: Preferred Time
```
Customer Input: "सुबह 9 बजे" or "09:00" or "9 AM"

Expected Processing:
1. [BookingExtract] Field: preferred_time
   - Extract: 09:00 (regex: \d{1,2}:?\d{2}?)
   - Validation: 0 <= 9 <= 23 ✅
   - Stored: booking_manager.state.preferred_time = "09:00"

2. [BookingStateManager] Phase advance
   - Advance to: COLLECTION_MODE

3. [ReceptionistFlow] Generate acknowledgment
   - Field: 'preferred_time'
   - Language: 'hi'
   - Response: "शानदार! समय 09:00 पर सेट कर दिया गया है। क्या आप घर पर संग्रह या केंद्र पर जाना पसंद करते हैं?"

Expected Response: "शानदार! समय 09:00 पर सेट कर दिया गया है। क्या आप घर पर संग्रह या केंद्र पर जाना पसंद करते हैं?"
✅ MATCH - Confirms time, asks collection mode
```

#### Turn 7: Collection Mode
```
Customer Input: "घर" or "home" or "center" or "केंद्र"

Expected Processing (if "घर" / "home"):
1. [BookingExtract] Field: collection_mode
   - Match: "घर" in hindi filler list → 'home'
   - Stored: booking_manager.state.collection_mode = 'home'

2. [BookingStateManager] Phase advance
   - Advance to: ADDRESS_COLLECTION (because mode == 'home')

3. [ReceptionistFlow] Generate acknowledgment
   - Field: 'collection_mode'
   - Language: 'hi'
   - Mode: 'home'
   - Response: "ठीक है! घर पर संग्रह की पुष्टि की गई। क्या आप अपना पता दे सकते हैं?"

Expected Response: "ठीक है! घर पर संग्रह की पुष्टि की गई। क्या आप अपना पता दे सकते हैं?"
✅ MATCH - Confirms collection mode, asks address

---

Expected Processing (if "center" / "केंद्र"):
1. [BookingExtract] Field: collection_mode
   - Value: 'center'
   - Stored: booking_manager.state.collection_mode = 'center'

2. [BookingStateManager] Phase advance
   - Advance to: CONFIRMATION (no address needed)

3. [ReceptionistFlow] Generate acknowledgment
   - Field: 'collection_mode'
   - Language: 'hi'
   - Mode: 'center'
   - Response: "दुर्दान्त! केंद्र पर जाने की पुष्टि की गई। मैं आपकी बुकिंग का सारांश दूंगा।"

Expected Response: "दुर्दान्त! केंद्र पर जाने की पुष्टि की गई। मैं आपकी बुकिंग का सारांश दूंगा।"
✅ MATCH - Confirms center, moves to confirmation
```

#### Turn 8 (if home): Collection Address
```
Customer Input: "1234, MG Road, नई दिल्ली"

Expected Processing:
1. [BookingExtract] Field: collection_address
   - Value: "1234, MG Road, नई दिल्ली"
   - Validation: Length > 5 ✅
   - Stored: booking_manager.state.collection_address = "1234, MG Road, नई दिल्ली"

2. [BookingStateManager] Next field
   - Next field: 'collection_pin'

Expected Response: "Thank you! Now, please provide your 6-digit PIN code."
(or Hindi equivalent)
✅ MATCH - Asks for PIN
```

#### Turn 9 (if home): Collection PIN
```
Customer Input: "110001" or "110001"

Expected Processing:
1. [BookingExtract] Field: collection_pin
   - Extract: 110001 (regex: \d{6})
   - Validation: Valid PIN ✅
   - Stored: booking_manager.state.collection_pin = "110001"

2. [BookingStateManager] Phase advance
   - All details collected
   - Advance to: CONFIRMATION

3. [ReceptionistFlow] No specific acknowledgment
   - Falls back to next question
   - Next: Mark complete and move to confirmation

Expected Response: Booking summary and confirmation
```

#### Turn 10: Final Confirmation
```
Processing:
1. [BookingWorkflowOrchestrator] confirm_and_persist_booking()
   - Create patient (new): New UHID generated
   - Create booking: Booking record in DB
   - Reserve slot: Increment booked counter
   - Generate confirmation

2. [BookingConfirmationGenerator] generate_confirmation()
   - Format: Multilingual with all booking details
   - Includes: Booking ref, date, time, collection mode, address

Expected Response (Hindi):
"शुक्रिया! आपकी बुकिंग सफल हुई।
बुकिंग संदर्भ: BK-20261216-XXXXX
पेशेंट नाम: राजेश कुमार
सेवा: Apollo ProHealth Super
तारीख: 17 दिसंबर 2026
समय: 09:00 AM
संग्रह: घर पर
पता: 1234, MG Road, नई दिल्ली
PIN: 110001
कुल मूल्य: ₹7400

तैयारी: खाली पेट आना चाहिए।"

Expected Database State:
- Patient record created with UHID
- Booking record created with status "CONFIRMED"
- Booking items created for selected package tests
- Slot reserved for 2026-12-17 09:00
- Call log updated with booking reference
```

---

## Scenario 2: English Booking Flow (Quick)

```
Turn 1: "I want the Executive package"
→ Match score: Excellent (keyword "executive" matches directly)
→ Acknowledgment: "Great! You selected the Apollo ProHealth Executive package (₹9200). Now, what's your name?"

Turn 2: "John Smith"
→ Acknowledgment: "Thank you, John Smith. How old are you?"

Turn 3: "42"
→ Acknowledgment: "Got it, you're 42 years old. What's your gender?"

Turn 4: "Male"
→ Acknowledgment: "Perfect! Now, when would you like to book the test?"

...continues to completion
```

---

## Expected Logs

### Success Path
```
✅ [ServiceMatch] ✅ Keyword match: query='super' matched package Apollo ProHealth Super (score: 0.50)
✅ [BookingOrch] ✅ Collected selected_service = Apollo ProHealth Super
✅ [BookingExtract] Extracted name: राजेश कुमार
✅ [ReceptionistFlow] 📢 FIELD ACKNOWLEDGMENT: धन्यवाद, राजेश कुमार। आप कितने साल के हैं?
✅ [ReceptionistFlow] 🎙️ Playing field acknowledgment and next question via TTS
✅ [ReceptionistFlow] ✅ Response played, waiting for caller response
✅ [BookingOrch] 💾 Session saved to Redis: booking:call_id_xyz
✅ [BookingOrch] ✅ BOOKING SAVED SUCCESSFULLY - Booking ID: 12345
```

### Common Issues to Avoid
```
❌ [ServiceMatch] ❌ No match found for: मुझे सुपर पैकेज लेना है।
   → FIX: Verify hindi_fillers are being removed properly
   
❌ [ReceptionistFlow] ⚠️  Asking field again: selected_service
   → FIX: Check match score calculation in _calculate_match_score()

❌ [BookingStateManager] ⚠️ No more fields to collect
   → FIX: Verify all required fields are marked in REQUIRED_FIELDS

❌ [ReceptionistFlow] Error processing response: KeyError: 'value'
   → FIX: Ensure field_data handling in generate_field_acknowledgment()
```

---

## Validation Checklist

- [ ] Hindi package query "मुझे सुपर पैकेज लेना है।" matches with score > 0.4
- [ ] Service acknowledgment mentions package name and price
- [ ] Name acknowledgment includes confirmed name
- [ ] Age acknowledgment confirms age in format "X years old"
- [ ] Gender acknowledgment transitions smoothly to date
- [ ] Date acknowledgment shows specific date (YYYY-MM-DD format)
- [ ] Time acknowledgment shows specific time (HH:MM format)
- [ ] Collection mode acknowledgment differs for 'home' vs 'center'
- [ ] Final booking saved to database with all details
- [ ] Booking reference generated and confirmed to customer
- [ ] All responses are in correct language (multilingual support)
- [ ] Redis persistence works for each field
- [ ] No redundant questions asked twice

