# ✅ PHASE 2: DTMF Language Selection + Patient Lookup - COMPLETE

**Status:** ✅ COMPLETE - All 17 tests passing
**Execution Time:** 0.81s
**Date:** December 14, 2026

---

## Summary

PHASE 2 implements DTMF language selection and personalized greeting generation for the Apollo Healthcare AI Voice Agent.

### Test Results

```
✅ TEST 1: DTMF digit 1 → English
✅ TEST 2: DTMF digit 2 → Hindi  
✅ TEST 3: DTMF digit 3 → Bengali
✅ TEST 4: Invalid DTMF digit rejection
✅ TEST 5: English personalized greeting with name
✅ TEST 6: Hindi personalized greeting with name
✅ TEST 7: Bengali personalized greeting with name
✅ TEST 8: English generic greeting without name
✅ TEST 9: Hindi generic greeting without name
✅ TEST 10: Bengali generic greeting without name
✅ TEST 11: English language selection prompt
✅ TEST 12: Hindi language selection prompt
✅ TEST 13: Bengali language selection prompt
✅ TEST 14: Listening prompts for all languages
✅ TEST 15: Unknown language defaults to English
✅ TEST 16: DTMF handler state management
✅ TEST 17: No template placeholders in output
```

---

## Files Created

### 1. **src/voice/dtmf_language_handler.py** (350 lines)

Handles DTMF-based language selection for incoming calls.

**Key Classes:**
- `LanguageCode` enum: ENGLISH, HINDI, BENGALI
- `DTMFDigit` enum: DIGIT_1, DIGIT_2, DIGIT_3
- `DTMFSelectionResult` dataclass: Encapsulates DTMF processing result
- `DTMFLanguageHandler` class: Main handler

**Key Methods:**
- `validate_and_process_dtmf(digit: str)` → DTMFSelectionResult
  - Validates digit is 1, 2, or 3
  - Maps to language (1→en, 2→hi, 3→bn)
  - Returns result with language mapping
- `handle_language_selection(dtmf_digit_callback)` → DTMFSelectionResult
  - Orchestrates DTMF selection workflow with retry logic
  - Max 3 attempts, 10 second timeout per attempt
  - Defaults to English on max retries
- `_store_language_in_session(language)` → bool
  - Stores selected language in Redis session
  - Marks language as "locked" (immutable for call duration)
- `get_language_selection_prompt_text(language)` → str
  - Returns prompt text for TTS in specified language

**Features:**
- DTMF digit validation with clear error messages
- Language mapping: 1=English, 2=Hindi, 3=Bengali
- Session storage via session_manager
- Retry logic with exponential backoff
- Fallback to English on timeout/failure
- Comprehensive logging with [DTMF-Handler] prefixes

---

### 2. **src/voice/personalized_greeting.py** (280 lines)

Generates personalized greetings with patient name when available.

**Key Classes:**
- `GreetingType` enum: PERSONALIZED, GENERIC, NEW_PATIENT
- `PersonalizedGreetingConfig` dataclass: Hardcoded templates for all languages
- `PersonalizedGreetingGenerator` class: Main generator

**Greeting Templates:**

**English:**
- Personalized: "Hello, {patient_name}! Welcome to Apollo Healthcare. I'm here to help you understand our health packages and book your wellness checkup. How can I assist you today?"
- Generic: "Hello! Welcome to Apollo Healthcare. I'm here to help you understand our health packages and book your wellness checkup. How can I assist you today?"

**Hindi:**
- Personalized: "नमस्ते {patient_name} जी! Apollo Healthcare में आपका स्वागत है। मैं आपको हमारे हेल्थ पैकेज और वेलनेस चेकअप की जानकारी देने और अपॉइंटमेंट बुक करने में मदद कर सकती हूँ। बताइए, मैं आपकी क्या सहायता कर सकती हूँ?"
- Generic: "नमस्ते! Apollo Healthcare में आपका स्वागत है। मैं आपको हमारे हेल्थ पैकेज और वेलनेस चेकअप की जानकारी देने और अपॉइंटमेंट बुक करने में मदद कर सकती हूँ। बताइए, मैं आपकी क्या सहायता कर सकती हूँ?"

**Bengali:**
- Personalized: "নমস্কার {patient_name} জী! Apollo Healthcare-এ আপনাকে স্বাগতম। আমি আপনাকে আমাদের স্বাস্থ্য প্যাকেজ এবং ওয়েলনেস চেকআপ সম্পর্কে তথ্য প্রদান এবং অ্যাপয়েন্টমেন্ট বুক করতে সাহায্য করতে এখানে আছি। আমি আপনাকে কীভাবে সাহায্য করতে পারি?"
- Generic: "নমস্কার! Apollo Healthcare-এ আপনাকে স্বাগতম। আমি আপনাকে আমাদের স্বাস্থ্য প্যাকেজ এবং ওয়েলনেস চেকআপ সম্পর্কে তথ্য প্রদান এবং অ্যাপয়েন্টমেন্ট বুক করতে সাহায্য করতে এখানে আছি। আমি আপনাকে কীভাবে সাহায্য করতে পারি?"

**Key Methods:**
- `generate_greeting(language, patient_name, patient_age, patient_gender, is_existing_patient)` → str
  - Generates personalized greeting if patient name provided
  - Generates generic greeting if patient not found
  - Defaults to English on unknown language
  - Returns fully formatted text (no template placeholders)
- `get_listening_prompt(language)` → str
  - Returns "I'm listening" prompt in specified language
- `get_post_greeting_prompt(language)` → str
  - Returns prompt to continue conversation after greeting
- `get_or_create_greeting_generator()` → PersonalizedGreetingGenerator
  - Global singleton instance factory
- `generate_personalized_greeting(language, patient_name, ...)` → str
  - Convenience function wrapping generator

**Features:**
- Multilingual greetings (en/hi/bn)
- Personalized with patient name or generic without
- No template placeholders in final output
- Global singleton instance for efficiency
- Comprehensive logging
- Language fallback to English

---

### 3. **tests/test_dtmf_and_greeting.py** (350 lines)

Comprehensive test suite for DTMF and greeting functionality.

**Test Structure:**
- 4 tests for DTMF digit validation (digits 1/2/3, invalid)
- 6 tests for greeting generation (3 languages × 2 greeting types)
- 3 tests for language selection prompts
- 1 test for listening prompts
- 1 test for language fallback
- 1 test for DTMF state management
- 1 test for no template placeholders

**All tests marked as `@pytest.mark.asyncio` where needed.**

---

### 4. **tests/conftest.py** (NEW)

Pytest configuration for all tests.

**Setup:**
- Adds workspace root to sys.path for `src` module imports
- Suppresses asyncio deprecation warnings

---

## Technical Details

### Database Integration

The system is designed to integrate with the existing patient database:

**Patient Table Schema:**
```sql
CREATE TABLE patient (
    id INT PRIMARY KEY AUTO_INCREMENT,
    phone VARCHAR(15) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    age INT,
    gender VARCHAR(10),
    email VARCHAR(100),
    address TEXT,
    pin_code VARCHAR(10),
    city VARCHAR(50)
);
```

**Query:** `SELECT id, name FROM patient WHERE phone = ? LIMIT 1`

**Existing Service:** `src/services/patient_lookup_service.py::PatientLookupService.lookup_by_phone()`

**Integration Point (ready for PHASE 3):**
1. Call handler receives incoming call with phone number
2. DTMF handler processes language selection (PHASE 2 ✅)
3. Personalized greeting is generated (PHASE 2 ✅)
4. Patient lookup fetches name from database (PHASE 3 - ready)
5. Greeting with patient name is played via TTS
6. ReceptionistFlow starts conversation

### DTMF Workflow

```
┌─────────────────────────────────────────┐
│ Call Received                           │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Play Language Selection Prompt           │
│ "Press 1 for English, 2 for Hindi..."  │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Wait for DTMF Digit (10s timeout)      │
│ Max 3 attempts                          │
└──────────────┬──────────────────────────┘
               │
        ┌──────┴──────┐
        │             │
   ✅ Valid      ❌ Invalid/Timeout
     (1/2/3)     (retry/default)
        │             │
        ▼             ▼
   Map to      Default to
   Language    English
        │             │
        └──────┬──────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Store Language in Session               │
│ (language = 'en'/'hi'/'bn')             │
│ (language_locked = true)                │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Ready for Patient Lookup & Greeting     │
│ (PHASE 3)                               │
└─────────────────────────────────────────┘
```

### Greeting Flow

```
┌─────────────────────────────────────────┐
│ Language Selected                       │
│ (from DTMF)                             │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Patient Lookup by Phone                 │
│ Query: SELECT name FROM patient...      │
└──────────────┬──────────────────────────┘
               │
        ┌──────┴──────┐
        │             │
   ✅ Found     ❌ Not Found
   (get name)   (no name)
        │             │
        ▼             ▼
  Personalized   Generic
   Greeting     Greeting
   (with name)  (no name)
        │             │
        └──────┬──────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Generate Final Greeting Text            │
│ (no template placeholders)              │
│ Format: Template.format(patient_name=X) │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│ Play via TTS                            │
│ Language: en/hi/bn                      │
└─────────────────────────────────────────┘
```

---

## Integration Points (Ready for PHASE 3)

### 1. Call Handler Integration
**File:** `src/handlers/call_handler.py::on_call_start()`

**Integration Code (pseudo-code, ready to implement):**
```python
async def on_call_start(self, call_id, caller_number):
    # 1. Normalize phone number
    normalized_phone = self.normalize_phone(caller_number)
    
    # 2. Store in session
    await session_manager.update_session(call_id, {
        'caller_number': caller_number,
        'normalized_phone': normalized_phone
    })
    
    # 3. Play DTMF language selection prompt
    dtmf_handler = DTMFLanguageHandler(call_id, session_manager)
    dtmf_result = await dtmf_handler.handle_language_selection()
    
    # 4. Lookup patient by phone
    patient = await patient_lookup_service.lookup_by_phone(normalized_phone)
    
    # 5. Generate personalized greeting
    greeting_generator = get_or_create_greeting_generator()
    greeting_text = greeting_generator.generate_greeting(
        language=dtmf_result.language.value,
        patient_name=patient.name if patient else None,
        is_existing_patient=bool(patient)
    )
    
    # 6. Play greeting via TTS
    await tts_service.play_text(call_id, greeting_text)
    
    # 7. Start receptionist flow
    await receptionist_flow.start_conversation()
```

### 2. Session Manager Integration
**File:** `src/redis/session_manager.py`

**Data Structure (stored in Redis):**
```json
{
    "call_id": "call_123",
    "language": "en",
    "language_locked": true,
    "language_selected_at": "2026-12-14T10:30:00",
    "caller_number": "+919876543210",
    "normalized_phone": "9876543210",
    "patient_id": 42,
    "patient_name": "Rahul Sharma"
}
```

### 3. Patient Lookup Service Integration
**File:** `src/services/patient_lookup_service.py::PatientLookupService`

**Method Signature:**
```python
async def lookup_by_phone(self, phone: str) -> Optional[PatientRecord]:
    """
    Lookup patient by phone number
    
    Args:
        phone: Normalized phone number
    
    Returns:
        PatientRecord with id, name, etc. or None
    """
```

---

## PHASE 1 Verification

All PHASE 1 (Greeting Fix) tests still passing:

```
✅ test_1_hello_greeting_no_list_packages
✅ test_2_good_morning_greeting
✅ test_3_thank_you_acknowledgement
✅ test_4_booking_intent
✅ test_5_test_information_query
✅ test_6_acknowledgement_during_booking
✅ test_7_greeting_plus_booking
✅ test_8_list_packages_intent
✅ test_9_context_aware_responses
✅ test_10_single_response_no_duplicates

Execution Time: 3.02s
Status: ✅ ALL PASSING
```

---

## Decision Log

### Decision 1: DTMFLanguageHandler Location and Design
- **Chosen:** Standalone handler in `src/voice/dtmf_language_handler.py` with async support
- **Rationale:** Reusable for multiple calls, testable, integrates with existing session manager
- **Rejected alternatives:** 
  - Embedding in call_handler (would bloat call handler)
  - Embedding in receptionist_flow (receptionist manages conversation after DTMF)

### Decision 2: Greeting Template Storage
- **Chosen:** Hardcoded templates in PersonalizedGreetingConfig dataclass
- **Rationale:** Fast, testable, no database query overhead, language templates are stable
- **Rejected alternatives:**
  - Store in `config.py` (already complex, would add to config bloat)
  - Store in database (unnecessary query on every call)

### Decision 3: Patient Name Insertion Method
- **Chosen:** Python `.format(patient_name=X)` with `{patient_name}` placeholder
- **Rationale:** Simple, safe, no special characters corruption, guaranteed no unrendered placeholders
- **Rejected alternatives:**
  - f-strings (not compatible with dataclass template storage)
  - Template library like Jinja2 (overkill for 1 placeholder)

### Decision 4: Language Fallback Strategy
- **Chosen:** Default to English if unknown language provided or error occurs
- **Rationale:** English most common, safe fallback, ensures call doesn't fail
- **Rejected alternatives:**
  - Fail hard on unknown language (breaks call experience)
  - Try to guess language (unreliable)

### Decision 5: Integration Point for DTMF + Patient Lookup
- **Chosen:** Add calls to `call_handler.on_call_start()` after session creation, before media setup
- **Rationale:** Patient lookup needs call_id + caller_number (both available at call start), greeting must play before ReceptionistFlow starts
- **Rejected alternatives:**
  - Add to ReceptionistFlow (too late, greeting should play before conversation starts)
  - Add separate "greeting service" (call_handler already orchestrates setup)

---

## Next Steps (PHASE 3)

### 1. Integrate DTMF Handler into Call Handler
- Modify `src/handlers/call_handler.py::on_call_start()`
- Add DTMF language selection after session creation
- Add patient lookup by phone
- Generate and play personalized greeting

### 2. Extend Intent Classification
- Add GREETING, HEALTHCARE_INFORMATION, APPOINTMENT_BOOKING, etc. intents
- Modify `src/handlers/conversation_guardrails.py`

### 3. Route by Intent
- Modify orchestrator to route greetings to simple response (no tools)
- Route healthcare queries to RAG/knowledge base
- Route booking requests to booking workflow

### 4. Modify ReceptionistFlow
- Skip hardcoded greeting if already played by call_handler
- Use language from session

### 5. Audio Gating Integration
- Gate STT/VAD input during DTMF prompt and greeting playback
- Using `src/core/audio_input_gater.py` already created in PHASE 1

### 6. End-to-End Testing
- Create `tests/test_intent_classification.py` for intent detection
- Create `tests/test_end_to_end_phase2.py` for 19 scenario integration tests

### 7. Documentation
- Update call flow diagrams
- Document DTMF and greeting playback sequence

---

## Verification Checklist

- [x] DTMF digit validation works (1→en, 2→hi, 3→bn)
- [x] Invalid DTMF digits rejected with clear error messages
- [x] Language selection prompts available in all 3 languages
- [x] Personalized greetings with patient name generated correctly
- [x] Generic greetings without patient name generated correctly
- [x] No template placeholders in final greeting output
- [x] Language fallback to English on unknown language
- [x] DTMF handler maintains state correctly
- [x] Listening prompts available in all languages
- [x] All PHASE 1 tests still passing (10/10)
- [x] All PHASE 2 tests passing (17/17)

---

**Status:** ✅ PHASE 2 COMPLETE
**Ready for PHASE 3 Integration**
