# DTMF Language Selection & Patient Lookup Implementation Plan

**Status:** Planning Phase  
**Date:** December 14, 2024  

## Architecture Review Summary

### Current State

**Call Lifecycle:**
1. `call_handler.py::on_call_start()` - Initializes session, caches caller number
2. `asterisk.py` - Receives ARI events
3. `receptionist_flow.py` - Manages conversation
4. `unified_conversation_orchestrator.py` - Handles response pipeline
5. Database: `patient` table with columns: `id, phone, name, age, gender, email, address, pin_code, city`

**Current Issues:**
- No DTMF language selection before main conversation
- No patient lookup using incoming caller number
- No personalized greeting with patient name
- Greeting response not differentiated from healthcare queries
- Multiple response generators (potential duplicates)

### Key Components to Implement

1. **DTMF Language Selection Handler** (NEW)
   - File: `src/voice/dtmf_language_handler.py`
   - Play language selection prompt
   - Detect DTMF digit (1=en, 2=hi)
   - Store language in call session
   - Transition to next phase

2. **Patient Lookup Service** (Enhancement)
   - File: `src/services/patient_lookup_service.py`
   - Query patient table by normalized phone number
   - Cache result in session
   - Handle missing patient (new patient flow)

3. **Personalized Greeting Generator** (NEW)
   - File: `src/voice/personalized_greeting.py`
   - Generate greeting with/without patient name
   - Support en/hi/bn with proper grammar
   - Store in session

4. **Intent Classification Enhancement** (Modify)
   - File: `src/handlers/conversation_guardrails.py`
   - Extend with GREETING, HEALTHCARE_INFORMATION, APPOINTMENT_BOOKING intents
   - Route to appropriate handler

5. **Call Flow Orchestration** (Modify)
   - File: `src/handlers/call_handler.py::on_call_start()`
   - Add DTMF language selection step
   - Add patient lookup step
   - Add personalized greeting playback
   - Gate audio input until language selected

### Implementation Phases

**PHASE 1: DTMF Language Selection**
- Create DTMF handler
- Integrate into call_handler.on_call_start()
- Play language prompt, detect DTMF, store language
- Tests: Verify DTMF detection, language storage

**PHASE 2: Patient Lookup**
- Create/enhance patient lookup service
- Query patient table by normalized phone
- Handle new vs existing patient
- Tests: Verify lookup works, handles missing patients

**PHASE 3: Personalized Greeting**
- Create greeting generator
- Support multilingual templates (en/hi/bn)
- Use patient name when available
- Tests: Verify greeting text, TTS playback

**PHASE 4: Intent Classification**
- Extend intent classifier with healthcare-specific intents
- Distinguish GREETING vs HEALTHCARE_INFORMATION
- Route to appropriate handler
- Tests: Verify intent detection, routing

**PHASE 5: Audio Gating & Playback Sync**
- Gate STT/VAD input during DTMF and greeting playback
- Verify playback complete before accepting caller speech
- Tests: Verify audio gating, playback timing

**PHASE 6: Testing & Integration**
- End-to-end test scenarios (19 scenarios defined in requirements)
- Verify complete call flow
- Verify no duplicate responses
- Verify natural conversation

---

## Database Schema

**Patient Table:**
```sql
CREATE TABLE patient (
  id INTEGER PRIMARY KEY AUTO_INCREMENT,
  phone VARCHAR(20) UNIQUE NOT NULL,  ← Used for lookup
  name VARCHAR(255) NOT NULL,         ← Used for greeting
  age INTEGER,
  gender CHAR(1),
  email VARCHAR(255),
  address TEXT,
  pin_code VARCHAR(10),
  city VARCHAR(100),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
```

**Lookup Query:**
```sql
SELECT id, name, age, gender, email, address
FROM patient
WHERE phone = ? LIMIT 1
```

---

## Language Configuration

**Supported Languages:**
- English (en): "Press 1 for English"
- Hindi (hi): "हिंदी के लिए 2 दबाएँ"
- Bengali (bn): "বাংলার জন্য 3 টিপুন"

**Configuration File:** `src/config.py`
- Language options
- Greeting templates
- TTS voices
- DTMF mappings

---

## Implementation Files to Create/Modify

**Files to CREATE:**
1. `src/voice/dtmf_language_handler.py` (150-200 lines)
2. `src/voice/personalized_greeting.py` (200-250 lines)
3. `tests/test_dtmf_language_selection.py` (200+ lines)
4. `tests/test_patient_lookup.py` (150+ lines)
5. `tests/test_personalized_greeting.py` (100+ lines)

**Files to MODIFY:**
1. `src/handlers/call_handler.py` (add DTMF + patient lookup calls)
2. `src/services/patient_lookup_service.py` (add phone-based lookup)
3. `src/handlers/conversation_guardrails.py` (extend intent types)
4. `src/voice/receptionist_flow.py` (use personalized greeting)
5. `src/config.py` (add greeting templates)

---

## Testing Strategy

**Unit Tests:**
- DTMF detection logic
- Phone number normalization
- Patient lookup queries
- Greeting template rendering

**Integration Tests:**
- DTMF selection → Patient lookup → Personalized greeting flow
- Language persistence across conversation
- Audio gating behavior
- TTS playback timing

**End-to-End Tests:**
19 scenarios defined in requirements document

---

## Expected Behavior After Implementation

**Flow for Existing Patient (Mobile: 9876543210):**
```
1. Call arrives
2. DTMF language prompt plays
3. Caller presses 1 (English)
4. Patient lookup: Found (Rahul, 35yo, Male)
5. Personalized greeting plays: "Hello, Rahul! Welcome to Apollo Healthcare..."
6. Listening enabled
7. Caller: "Hello"
8. Intent: GREETING
9. Response: "Hello! How can I help you today?"
10. Continue conversation naturally
```

**Flow for New Patient (Mobile: 9999888877):**
```
1. Call arrives
2. DTMF language prompt plays
3. Caller presses 2 (Hindi)
4. Patient lookup: Not found (new patient)
5. Generic greeting plays: "नमस्ते! Apollo Healthcare में आपका स्वागत है..."
6. Listening enabled
7. Caller: "मुझे blood test करवाना है"
8. Intent: APPOINTMENT_BOOKING
9. Create new patient record if booking confirmed
10. Continue booking flow
```

---

**Next Steps:**
1. Implement PHASE 1 (DTMF Language Selection)
2. Implement PHASE 2 (Patient Lookup)
3. Implement PHASE 3 (Personalized Greeting)
4. Implement PHASE 4 (Intent Classification)
5. Implement PHASE 5 (Audio Gating)
6. Run all test scenarios
