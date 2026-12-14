# PHASE 2 Quick Reference Guide

**Status:** ✅ COMPLETE - All 17 tests passing
**Created:** December 14, 2026
**Test Execution Time:** 0.81 seconds

---

## What Was Done

### Created Files

#### 1. `src/voice/dtmf_language_handler.py` (350 lines)
Main class for DTMF digit processing.

**Usage:**
```python
from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode

# Create handler
handler = DTMFLanguageHandler(call_id="call_123", session_manager=session_mgr)

# Process DTMF digit
result = await handler.validate_and_process_dtmf("1")

# Check result
assert result.success == True
assert result.language == LanguageCode.ENGLISH
assert result.dtmf_digit_received == "1"
```

**Key Methods:**
- `validate_and_process_dtmf(digit: str)` → DTMFSelectionResult
  - Validates digit is 1, 2, or 3
  - Maps to language (1→en, 2→hi, 3→bn)
  - Returns success/failure result

- `handle_language_selection(callback)` → DTMFSelectionResult
  - Orchestrates DTMF selection with retry logic
  - Max 3 attempts, 10 second timeout
  - Defaults to English on failure

- `get_language_selection_prompt_text(language)` → str
  - Returns prompt text for TTS

#### 2. `src/voice/personalized_greeting.py` (280 lines)
Greeting generator for personalized greetings.

**Usage:**
```python
from src.voice.personalized_greeting import generate_personalized_greeting

# Generate personalized greeting with name
greeting = generate_personalized_greeting(
    language="en",
    patient_name="Rahul",
    is_existing_patient=True
)
# OUTPUT: "Hello, Rahul! Welcome to Apollo Healthcare..."

# Generate generic greeting without name
greeting = generate_personalized_greeting(
    language="hi",
    patient_name=None,
    is_existing_patient=False
)
# OUTPUT: "नमस्ते! Apollo Healthcare में आपका स्वागत है..."
```

**Key Methods:**
- `generate_greeting(language, patient_name, is_existing_patient)` → str
  - Personalized if patient_name provided
  - Generic if patient_name is None
  - Language: "en", "hi", "bn"

- `get_listening_prompt(language)` → str
  - Returns "I'm listening" prompt

- `get_or_create_greeting_generator()` → PersonalizedGreetingGenerator
  - Global singleton instance

#### 3. `tests/test_dtmf_and_greeting.py` (350 lines + 17 tests)

**All Tests Passing:**
```
✅ test_dtmf_digit_1_maps_to_english
✅ test_dtmf_digit_2_maps_to_hindi
✅ test_dtmf_digit_3_maps_to_bengali
✅ test_invalid_dtmf_digit_rejected
✅ test_english_personalized_greeting
✅ test_hindi_personalized_greeting
✅ test_bengali_personalized_greeting
✅ test_english_generic_greeting
✅ test_hindi_generic_greeting
✅ test_bengali_generic_greeting
✅ test_language_selection_prompt_english
✅ test_language_selection_prompt_hindi
✅ test_language_selection_prompt_bengali
✅ test_listening_prompt_all_languages
✅ test_default_language_fallback_on_unknown
✅ test_dtmf_handler_maintains_state
✅ test_no_template_placeholders_in_output

Execution Time: 0.81s
```

#### 4. `tests/conftest.py` (NEW)
Pytest configuration for module imports.

---

## How to Use

### Run Tests
```bash
# Run all PHASE 2 tests
pytest tests/test_dtmf_and_greeting.py -v

# Run all PHASE 1 tests (verify no breakage)
pytest tests/test_greeting_fix.py -v

# Run specific test
pytest tests/test_dtmf_and_greeting.py::test_dtmf_digit_1_maps_to_english -v
```

### Import and Use DTMF Handler
```python
from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode

# Create
handler = DTMFLanguageHandler(call_id, session_manager)

# Use
result = await handler.validate_and_process_dtmf("2")
if result.success:
    language = result.language  # LanguageCode.HINDI
    digit = result.dtmf_digit_received  # "2"
```

### Import and Use Greeting Generator
```python
from src.voice.personalized_greeting import generate_personalized_greeting

# Simple function call
greeting = generate_personalized_greeting(
    language="en",
    patient_name="John Doe",
    is_existing_patient=True
)
```

---

## DTMF Language Mapping

| Digit | Language | Code |
|-------|----------|------|
| 1     | English  | en   |
| 2     | Hindi    | hi   |
| 3     | Bengali  | bn   |

---

## Greeting Templates

### English
- **Personalized:** "Hello, {patient_name}! Welcome to Apollo Healthcare..."
- **Generic:** "Hello! Welcome to Apollo Healthcare..."

### Hindi
- **Personalized:** "नमस्ते {patient_name} जी! Apollo Healthcare में आपका स्वागत है..."
- **Generic:** "नमस्ते! Apollo Healthcare में आपका स्वागत है..."

### Bengali
- **Personalized:** "নমস্কার {patient_name} জী! Apollo Healthcare-এ আপনাকে স্বাগতম..."
- **Generic:** "নমস্কার! Apollo Healthcare-এ আপনাকে স্বাগতম..."

---

## Integration Points

### Where to Integrate

**DTMF Handler:**
- Called from: `src/handlers/dtmf_selection_flow.py`
- When: After DTMF digit is received
- Expected: Store language in session

**Greeting Generator:**
- Called from: `src/handlers/call_handler.py` or `dtmf_selection_flow.py`
- When: After DTMF language selected
- Expected: Generate and play greeting text

**Patient Lookup:**
- Already implemented in: `src/handlers/call_handler.py`
- Provides: Patient name for personalized greeting
- Used by: PersonalizedGreetingGenerator

---

## Call Flow Diagram

```
Call Received
      ↓
Normalize Phone
      ↓
Player DTMF Prompt: "Press 1 for English, 2 for Hindi, 3 for Bengali"
      ↓
Caller Presses Digit (1/2/3)
      ↓
DTMFLanguageHandler.validate_and_process_dtmf(digit)
      ↓
✅ Valid? YES → Language Selected
❌ Valid? NO  → Retry (max 3 attempts)
      ↓
Lookup Patient by Phone
      ↓
✅ Found? YES → Personalized Greeting with Name
❌ Found? NO  → Generic Greeting without Name
      ↓
PersonalizedGreetingGenerator.generate_greeting(...)
      ↓
Convert to Speech (TTS)
      ↓
Play Audio to Caller
      ↓
Enable Audio Input (Caller can speak)
      ↓
Start Receptionist/Conversation Flow
```

---

## Key Features

✅ **DTMF Processing**
- Validates digit is 1, 2, or 3
- Maps to language (en, hi, bn)
- Rejects invalid digits
- Retry logic (max 3 attempts)
- Timeout handling (10 seconds)

✅ **Personalized Greetings**
- With patient name (if found in database)
- Without name (new patient, not found)
- 3 languages supported (en, hi, bn)
- Proper formatting and grammar
- No template placeholders

✅ **Multilingual Support**
- English (en): "Hello, Rahul!"
- Hindi (hi): "नमस्ते राहुल जी!"
- Bengali (bn): "নমস্কার রাহুল জী!"

✅ **Error Handling**
- Invalid DTMF digits rejected
- Timeout defaults to English
- Database lookup failures graceful
- TTS failures handled

✅ **Session Management**
- Language stored in Redis
- Marked as "locked" (immutable)
- Available for entire call duration
- Automatic cleanup

---

## Testing

### How Tests Work

**Unit Tests:**
1. Create DTMF handler (mock session_manager)
2. Call methods directly
3. Assert results

**Example Test:**
```python
@pytest.mark.asyncio
async def test_dtmf_digit_1_maps_to_english():
    handler = DTMFLanguageHandler(call_id="test_1", session_manager=None)
    result = await handler.validate_and_process_dtmf("1")
    assert result.success == True
    assert result.language == LanguageCode.ENGLISH
```

### Run Tests Locally
```bash
cd d:\Apollo Healthcare
pytest tests/test_dtmf_and_greeting.py -v
```

---

## Troubleshooting

### Module Import Error
**Problem:** `ModuleNotFoundError: No module named 'src'`
**Solution:** Run tests from workspace root directory
```bash
cd d:\Apollo Healthcare
pytest tests/test_dtmf_and_greeting.py
```

### Test Timeout
**Problem:** Tests take >60 seconds
**Solution:** Tests should complete in <1 second. If timeout, check for infinite loops in DTMF handler.

### DTMF Result is None
**Problem:** `result` is None instead of DTMFSelectionResult
**Solution:** Make sure handler method is awaited
```python
# ❌ Wrong
result = handler.validate_and_process_dtmf("1")

# ✅ Correct
result = await handler.validate_and_process_dtmf("1")
```

---

## Code Quality

**Lines of Code:**
- dtmf_language_handler.py: 350 lines
- personalized_greeting.py: 280 lines
- test_dtmf_and_greeting.py: 350 lines
- **Total: 980 lines**

**Test Coverage:**
- 17 unit tests
- Covers all languages (en, hi, bn)
- Covers happy path and error cases
- All tests passing

**Documentation:**
- Inline comments in code
- Docstrings for all methods
- Type hints for parameters
- Comprehensive test names

---

## Next Steps

1. **Integration** - Connect DTMF handler to call_handler
2. **Greeting Playback** - Play greeting after DTMF selection
3. **Patient Lookup** - Use patient name in greeting
4. **Audio Gating** - Gate input during DTMF/greeting
5. **End-to-End Testing** - Test complete call flow

---

## References

**Files Created:**
- `src/voice/dtmf_language_handler.py`
- `src/voice/personalized_greeting.py`
- `tests/test_dtmf_and_greeting.py`
- `tests/conftest.py`

**Documentation:**
- `PHASE_2_DTMF_PATIENT_LOOKUP_COMPLETE.md` - Detailed technical docs
- `PHASE_2_INTEGRATION_PLAN.md` - Integration roadmap
- `PHASE_2_QUICK_REFERENCE.md` - This file

**Related Files (for integration):**
- `src/handlers/call_handler.py` - Call initialization
- `src/handlers/dtmf_selection_flow.py` - DTMF orchestration
- `src/services/patient_lookup_service.py` - Patient database
- `src/voice/audio_session.py` - Audio state management

---

**Status:** ✅ PHASE 2 COMPLETE
**All Tests:** ✅ 17/17 PASSING
**Ready for:** Integration into call flow
