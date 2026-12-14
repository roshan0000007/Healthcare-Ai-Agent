# PHASE 2 Integration Plan: DTMF Language Selection + Patient Lookup

**Status:** ✅ Tests Complete (17/17 passing)
**Next Phase:** Integration into call flow

---

## Executive Summary

PHASE 2 has successfully created and tested the DTMF language selection and personalized greeting components:

- ✅ **DTMFLanguageHandler** - Processes DTMF digits (1→en, 2→hi, 3→bn)
- ✅ **PersonalizedGreetingGenerator** - Generates personalized greetings with patient names
- ✅ **17 Integration Tests** - All passing in 0.81s

**Files Created:**
1. `src/voice/dtmf_language_handler.py` (350 lines)
2. `src/voice/personalized_greeting.py` (280 lines)
3. `tests/test_dtmf_and_greeting.py` (350 lines)
4. `tests/conftest.py` (pytest configuration)

---

## Architecture Overview

### Current System State

The Apollo Healthcare system currently has:

1. **Call Handler** (`src/handlers/call_handler.py`)
   - Receives incoming calls
   - Normalizes phone numbers
   - Does patient lookup
   - Plays welcome + DTMF menu prompts

2. **DTMF Selection Flow** (`src/handlers/dtmf_selection_flow.py`)
   - References `create_dtmf_handler()` and `get_dtmf_handler()` (not yet implemented)
   - Provides orchestration framework for DTMF processing

3. **Audio Session** (`src/voice/audio_session.py`)
   - Manages audio state machine
   - Gates input during synthesis/playback
   - Language selection tracking

4. **Patient Lookup Service** (`src/services/patient_lookup_service.py`)
   - Looks up patient by phone
   - Returns patient record with name

5. **TTS Service** (`src/tts/`)
   - Converts text to speech
   - Handles multiple languages

### PHASE 2 New Components

1. **DTMFLanguageHandler** (`src/voice/dtmf_language_handler.py`)
   - Validates DTMF digits (1, 2, 3)
   - Maps to languages (English, Hindi, Bengali)
   - Stores language in session
   - Manages retry logic (max 3 attempts)

2. **PersonalizedGreetingGenerator** (`src/voice/personalized_greeting.py`)
   - Generates personalized greetings with patient names
   - Generates generic greetings without names
   - Supports 3 languages (en, hi, bn)
   - No template placeholders in output

---

## Integration Points

### 1. DTMFLanguageHandler Integration

**Location:** `src/handlers/dtmf_selection_flow.py`

**Current State:**
- References `create_dtmf_handler(call_id)` (line 72)
- References `get_dtmf_handler(call_id)` (line 240)
- These functions are not implemented

**What PHASE 2 Provides:**
- `DTMFLanguageHandler` class with all required methods
- Async support for event handling

**Integration Steps:**

```python
# In dtmf_selection_flow.py

from ..voice.dtmf_language_handler import DTMFLanguageHandler
from ..redis.session_manager import get_session_manager

# Global cache for DTMF handlers
_dtmf_handlers: Dict[str, DTMFLanguageHandler] = {}

async def create_dtmf_handler(call_id: str) -> DTMFLanguageHandler:
    """Create and cache DTMF handler for call"""
    session_manager = get_session_manager()
    handler = DTMFLanguageHandler(call_id, session_manager)
    _dtmf_handlers[call_id] = handler
    return handler

async def get_dtmf_handler(call_id: str) -> Optional[DTMFLanguageHandler]:
    """Get cached DTMF handler"""
    return _dtmf_handlers.get(call_id)

async def cleanup_dtmf_handler(call_id: str) -> bool:
    """Clean up DTMF handler after call"""
    if call_id in _dtmf_handlers:
        del _dtmf_handlers[call_id]
    return True
```

### 2. PersonalizedGreetingGenerator Integration

**Location:** `src/handlers/call_handler.py` or `src/handlers/dtmf_selection_flow.py`

**Current State:**
- No personalized greeting playback after DTMF selection
- Welcome message is played, but not personalized with patient name

**What PHASE 2 Provides:**
- `PersonalizedGreetingGenerator` class
- Methods to generate greetings in 3 languages
- Proper handling of patient names (with/without escaping)

**Integration Steps:**

```python
# In dtmf_selection_flow.py or call_handler.py

from ..voice.personalized_greeting import get_or_create_greeting_generator

async def play_personalized_greeting(
    call_id: str,
    language: str,
    patient_name: Optional[str] = None
) -> bool:
    """Play personalized greeting after DTMF selection"""
    
    # Get greeting generator
    generator = get_or_create_greeting_generator()
    
    # Generate greeting
    greeting_text = generator.generate_greeting(
        language=language,
        patient_name=patient_name,
        is_existing_patient=bool(patient_name)
    )
    
    # Convert to speech and play
    tts_service = get_tts_service()
    result = await tts_service.convert_response_to_speech(
        call_id=call_id,
        text=greeting_text,
        language=language
    )
    
    if result.get('success'):
        # Play audio to caller
        audio_data = result.get('audio_data')
        media_service = get_media_service()
        media_session = await media_service.get_session(call_id)
        await media_session.send_audio_response(audio_data)
        return True
    
    return False
```

### 3. Patient Lookup Integration

**Location:** `src/handlers/call_handler.py`

**Current State:**
- Patient lookup already implemented (around line 300)
- Stores patient info in session
- Uses `PatientIdentificationService.lookup_patient_by_mobile()`

**What PHASE 2 Expects:**
- Patient name from lookup result
- Pass to PersonalizedGreetingGenerator

**Example Usage:**

```python
# After patient lookup (already in call_handler)
patient = await patient_service.lookup_by_phone(normalized_number)

# Pass patient name to greeting generator
greeting_generator = get_or_create_greeting_generator()
greeting_text = greeting_generator.generate_greeting(
    language=selected_language,
    patient_name=patient.name if patient else None,
    is_existing_patient=bool(patient)
)
```

---

## Call Flow After Integration

```
┌─────────────────────────────────────┐
│ 1. Incoming Call                    │
│    call_handler.on_call_start()     │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 2. Normalize Phone Number           │
│    Remove leading 0, keep digits    │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 3. Create Session                   │
│    Store caller_number in Redis     │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 4. Create AudioSession              │
│    Gate input (wait for DTMF)       │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 5. Create Media Session             │
│    Initialize RTP stream            │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 6. Play Welcome Message             │
│    "Welcome to Apollo Healthcare"   │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 7. Play DTMF Language Selection     │
│    "Press 1 for EN, 2 for HI..."    │
│    ⏱️ Wait for digit (10s timeout)  │
└──────────────┬──────────────────────┘
               │
      ┌────────┴────────┐
      │                 │
   ✅ Digit        ❌ Timeout
   Received         (default)
      │                 │
      ▼                 ▼
   Process         Use English
   DTMF                │
      │                │
      └────────┬───────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 8. Lookup Patient by Phone          │
│    Query: SELECT name FROM patient  │
└──────────────┬──────────────────────┘
               │
      ┌────────┴────────┐
      │                 │
   ✅ Found        ❌ Not Found
   (get name)     (use generic)
      │                 │
      └────────┬────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 9. Generate Personalized Greeting   │
│    With/without patient name        │
│    Language: en/hi/bn               │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 10. Convert Greeting to Speech      │
│     TTS synthesis                   │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 11. Play Greeting Audio             │
│     "Hello, Rahul! Welcome..."      │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 12. Enable Audio Input              │
│     Caller can now speak            │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│ 13. Start Receptionist Flow         │
│     Begin conversation              │
└─────────────────────────────────────┘
```

---

## Implementation Checklist

### Phase 2.1: DTMFLanguageHandler Integration
- [ ] Create `create_dtmf_handler()` function in dtmf_selection_flow.py
- [ ] Create `get_dtmf_handler()` function in dtmf_selection_flow.py
- [ ] Connect DTMFLanguageHandler to dtmf_selection_flow
- [ ] Test DTMF digit processing in call flow
- [ ] Verify language is stored in Redis session

### Phase 2.2: PersonalizedGreetingGenerator Integration
- [ ] Create helper function to generate and play greeting
- [ ] Integrate with TTS service
- [ ] Connect to media service for audio playback
- [ ] Add after DTMF digit is received
- [ ] Test personalized greeting playback

### Phase 2.3: Patient Lookup Integration
- [ ] Verify patient lookup is working in call_handler
- [ ] Extract patient name from lookup result
- [ ] Pass patient name to greeting generator
- [ ] Test with existing and new patients

### Phase 2.4: Audio Gating Integration
- [ ] Gate audio input during DTMF prompt playback
- [ ] Gate audio input during greeting playback
- [ ] Re-enable audio input after greeting completes
- [ ] Test audio gating lifecycle

### Phase 2.5: End-to-End Testing
- [ ] Test complete flow: Call → DTMF → Greeting → Listening
- [ ] Test all 3 languages (en, hi, bn)
- [ ] Test existing patient greeting
- [ ] Test new patient greeting
- [ ] Test DTMF timeout and default to English
- [ ] Test multiple concurrent calls

### Phase 2.6: Integration Testing
- [ ] Verify PHASE 1 tests still pass
- [ ] Run all PHASE 2 tests
- [ ] Create integration test suite
- [ ] Test with actual Asterisk calls (if available)

---

## Code Examples

### Example 1: Creating DTMF Handler

```python
from src.voice.dtmf_language_handler import DTMFLanguageHandler
from src.redis.session_manager import get_session_manager

# Create handler
session_manager = get_session_manager()
handler = DTMFLanguageHandler(call_id="call_123", session_manager=session_manager)

# Process DTMF digit
result = await handler.validate_and_process_dtmf("1")

if result.success:
    print(f"Language selected: {result.language}")  # OUTPUT: LanguageCode.ENGLISH
else:
    print(f"Invalid digit: {result.reason}")
```

### Example 2: Generating Personalized Greeting

```python
from src.voice.personalized_greeting import get_or_create_greeting_generator

# Get generator
generator = get_or_create_greeting_generator()

# Generate greeting with patient name
greeting = generator.generate_greeting(
    language="en",
    patient_name="Rahul Sharma",
    is_existing_patient=True
)

print(greeting)
# OUTPUT: "Hello, Rahul Sharma! Welcome to Apollo Healthcare. I'm here to help..."
```

### Example 3: Complete Integration

```python
# In dtmf_selection_flow.py

async def handle_dtmf_digit(call_id, digit):
    # 1. Get DTMF handler
    dtmf_handler = await get_dtmf_handler(call_id)
    
    # 2. Process DTMF digit
    result = await dtmf_handler.validate_and_process_dtmf(digit)
    
    if not result.success:
        # Retry (handled by dtmf_handler)
        return False
    
    # 3. Get selected language
    selected_language = result.language.value  # "en", "hi", or "bn"
    
    # 4. Get patient info from session
    session = await session_manager.get_session(call_id)
    patient_name = session.get("patient_name")
    
    # 5. Generate greeting
    generator = get_or_create_greeting_generator()
    greeting_text = generator.generate_greeting(
        language=selected_language,
        patient_name=patient_name,
        is_existing_patient=bool(patient_name)
    )
    
    # 6. Play greeting
    tts_result = await tts_service.convert_response_to_speech(
        call_id=call_id,
        text=greeting_text,
        language=selected_language
    )
    
    if tts_result.get('success'):
        media_session = await media_service.get_session(call_id)
        await media_session.send_audio_response(tts_result['audio_data'])
    
    return True
```

---

## Testing Strategy

### Unit Tests (Already Complete)
- ✅ DTMF digit validation
- ✅ Language mapping
- ✅ Greeting generation
- ✅ Personalized vs generic greetings
- ✅ Language fallback
- ✅ No template placeholders

### Integration Tests (Ready for Implementation)

**Test 1: DTMF → Greeting Flow**
```python
async def test_dtmf_digit_triggers_greeting():
    """When caller presses 1, greeting plays in English"""
    # 1. Create call
    # 2. Wait for DTMF prompt
    # 3. Simulate pressing digit "1"
    # 4. Verify English greeting plays
    # 5. Verify "Hello, [name]!" or "Hello!" in audio
```

**Test 2: Patient Name in Greeting**
```python
async def test_existing_patient_gets_personalized_greeting():
    """Existing patient hears name in greeting"""
    # 1. Setup: Patient "Rahul" exists in database
    # 2. Call from Rahul's phone
    # 3. Select language (press 1)
    # 4. Verify greeting contains "Rahul"
```

**Test 3: New Patient Generic Greeting**
```python
async def test_new_patient_gets_generic_greeting():
    """New patient (not in database) gets generic greeting"""
    # 1. Call from unknown number
    # 2. No patient found in lookup
    # 3. Select language (press 2)
    # 4. Verify greeting is generic "Hello!" not "Hello, [name]!"
```

### End-to-End Tests (Ready for Implementation)

**Scenario 1: English Existing Patient**
```
Call → Normalize(9876543210) → Lookup(found: Rahul) → 
DTMF(1) → Greeting(en, "Hello, Rahul!") → Listen
```

**Scenario 2: Hindi New Patient**
```
Call → Normalize(9123456789) → Lookup(not found) → 
DTMF(2) → Greeting(hi, "नमस्ते!") → Listen
```

**Scenario 3: DTMF Timeout → English**
```
Call → Normalize(phone) → Lookup(maybe found) → 
DTMF(timeout 10s) → Default(en) → Greeting(en) → Listen
```

---

## Risk Assessment

### Low Risk
- ✅ DTMF digit validation (fully tested)
- ✅ Greeting text generation (fully tested)
- ✅ Language mapping (fully tested)
- ✅ No breaking changes to existing code

### Medium Risk
- ⚠️ Session storage (depends on Redis)
- ⚠️ Patient lookup (depends on database query)
- ⚠️ TTS service availability

### Mitigation Strategies
- Fallback to English on any error
- Fallback to generic greeting if patient lookup fails
- Comprehensive logging for debugging
- Graceful degradation

---

## Deployment Checklist

Before deploying PHASE 2 to production:

- [ ] All 17 unit tests pass
- [ ] All integration tests pass
- [ ] All end-to-end tests pass
- [ ] PHASE 1 tests still pass (10/10)
- [ ] Code review completed
- [ ] Performance testing (concurrent calls)
- [ ] Load testing (high call volume)
- [ ] Asterisk/ARI integration verified
- [ ] Database connectivity verified
- [ ] TTS service verified
- [ ] Redis connectivity verified
- [ ] Audio quality verification
- [ ] Multilingual verification (en, hi, bn)
- [ ] Logging and monitoring setup

---

## Post-Deployment Monitoring

**Metrics to Track:**
- DTMF recognition rate
- Average time to language selection
- Greeting playback success rate
- Patient lookup success rate
- Call completion rate
- Error rates by step

**Logs to Monitor:**
- DTMF digit reception
- Language selection
- Patient lookup results
- Greeting generation
- TTS conversion
- Audio playback

---

## Next Steps (PHASE 3)

After PHASE 2 is integrated:

### PHASE 3: Intent Classification & Routing
- [ ] Extend intent classification (GREETING, HEALTHCARE_INFO, BOOKING, etc.)
- [ ] Route by intent to appropriate handler
- [ ] Implement greeting response handler
- [ ] Implement healthcare query handler
- [ ] Implement booking workflow handler

### PHASE 4: Conversation Context
- [ ] Maintain conversation context across turns
- [ ] Track conversation state machine
- [ ] Handle follow-up questions
- [ ] Context-aware responses

### PHASE 5: Advanced Features
- [ ] Multilingual support for all responses
- [ ] Patient preference learning
- [ ] Call history tracking
- [ ] Advanced analytics

---

## References

**Files Created in PHASE 2:**
- `src/voice/dtmf_language_handler.py` - DTMF processing
- `src/voice/personalized_greeting.py` - Greeting generation
- `tests/test_dtmf_and_greeting.py` - Unit tests
- `tests/conftest.py` - Pytest configuration

**Existing Files to Integrate With:**
- `src/handlers/call_handler.py` - Call initialization
- `src/handlers/dtmf_selection_flow.py` - DTMF orchestration
- `src/services/patient_lookup_service.py` - Patient database
- `src/voice/audio_session.py` - Audio state management
- `src/tts/` - Text-to-speech service
- `src/services/media_service.py` - RTP audio streaming

**Test Files:**
- `tests/test_greeting_fix.py` - PHASE 1 (10/10 passing)
- `tests/test_dtmf_and_greeting.py` - PHASE 2 (17/17 passing)

---

**Status:** ✅ PHASE 2 Complete, Ready for Integration
