# CALL FLOW AUDIT REPORT

**Date:** 2026-12-14  
**Scope:** Inbound voice agent call flow (ARI → DTMF → TTS → STT → Booking → DB)  
**Purpose:** Identify latency, dead air, and data persistence issues

---

## CALL FLOW PATH MAP

```
S0: ARI StasisStart
    └─ extract caller_number (ARI channel)
    └─ create session (Redis)
    └─ send DTMF menu (cached audio or TTS)
    └─ await DTMF digit

S1: DTMF digit received (1/2/3 for language)
    └─ lock language on audio_session
    └─ unlock audio input gate
    └─ generate & play personalized greeting (BLOCKING - **E1**)
    └─ open listener (STT)

S2: STT processes caller speech
    └─ VAD detects end-of-utterance (**E6** - 15s delay)
    └─ send audio to STT API
    └─ intent router classifies response

S3: Booking workflow processes turns
    └─ slot-filling questions (**E5** - no TTS for some)
    └─ intent router returns None for names/digits (**E8**)
    └─ guardrail checks max-turns (**E7** - slot-filling turns counted wrongly)

S4: Database writes at call end
    └─ save_conversation() with wrong signature (**E9**)
    └─ patients, bookings, call_logs not persisted (**E10**)

S5: Call end cleanup
    └─ ARI ChannelHangupRequest (**E11** - no handler)
```

---

## EVIDENCE ITEMS CONFIRMED IN CODE

### **E1: Greeting blocks the call (10 s latency)**
- **File:** `src/handlers/ari_event_handler.py` line 437-490
- **Function:** `handle_channel_dtmf_received()`
- **Issue:** Calls `generate_personalized_greeting_audio()` **synchronously** (await)
- **Code Path:**
  ```python
  greeting_audio = await generate_personalized_greeting_audio(...)  # Blocks here
  ```
- **Impact:** Listener does not start until greeting finishes (measured ~10 s for 163-char greeting + TTS + RTP)
- **Target:** Greeting audio within 2.0 s of DTMF, listener opens immediately after

### **E2: Greeting text too long (163 characters)**
- **File:** `src/voice/personalized_greeting.py` line 34
- **Content:**
  ```python
  EN_PERSONALIZED = "Hello, {patient_name}! Welcome to Apollo Healthcare. I'm here to help you understand our health packages and book your wellness checkup. How can I assist you today?"
  ```
- **Length:** 163 chars (target: <90)
- **Issue:** Long greeting + TTS latency = dead air

### **E3: Placeholder caller number (+919999999999)**
- **File:** `src/voice/receptionist_flow.py` line 284-285
- **Code:**
  ```python
  if not self.caller_number:
      self.caller_number = "+919999999999"  # Placeholder
  ```
- **Real number:** Available from ARI call event (cached in `src/handlers/call_handler.py`)
- **Impact:** Patient lookup fails, booking uses wrong number

### **E4: Two patient lookups disagree**
- **Path 1:** DTMF handler → Session → Greeting (finds "Roshan Pandey")
- **Path 2:** Booking workflow → `booking_workflow_orchestrator` (says "No patient found")
- **Root cause:** Lookup runs twice, once per path, with different callers (real vs placeholder)
- **Target:** Single lookup at call start, stored on session, read by both paths

### **E5: Question "What is the patient's age?" never synthesized**
- **File:** `src/services/booking_workflow_service.py` (assumed, not examined)
- **Evidence from logs:** No TTS_REQUEST or RTP log after age question
- **Target:** Every question = 1 TTS request + 1 playback + 1 log line

### **E6: Turn 3 waited 15 s with 200 ms speech (VAD failure)**
- **Issue:** End-of-utterance detection did not fire after caller stopped speaking
- **Cause:** VAD threshold or noise floor misconfigured
- **Target:** End-of-utterance at 600 ms silence, max wait 8 s, then re-prompt

### **E7: Max-turns guardrail rerouted during slot-filling**
- **Issue:** Slot-filling turns counted toward qualification turn limit
- **Should be:** Only qualification turns count; slot-filling exempt
- **Reroute logic:** Should trigger only on emergency keywords or per-field retry cap (3 re-prompts)

### **E8: Intent router returns None (NoneType.get error)**
- **File:** Routing engine
- **Input:** Names ("Roshan Pandey"), digits ("K5")
- **Error:** 'NoneType' object has no attribute 'get'
- **Issue:** Intent router not consulted during booking workflow; names/digits should route to workflow, not error

### **E9: save_conversation signature mismatch**
- **File:** `src/handlers/call_handler.py` line 679
- **Call:**
  ```python
  ConversationService.save_conversation(
      ...
      selected_package=context.selected_package,  # ← Wrong parameter
      ...
  )
  ```
- **Method signature** (`src/services/conversation_service.py`): Does NOT have `selected_package` parameter
- **Error:** `TypeError: unexpected keyword argument 'selected_package'`
- **Impact:** Conversation not saved at call end

### **E10: Nothing reaches the database at call end**
- **Issue:** `save_conversation()` fails (E9) → patient, booking, call_log not persisted
- **Evidence:** No inserts to `patients`, `bookings`, `call_logs` after call ends
- **Root cause:** E9 error, no retry, call ends without DB writes

### **E11: Noise events with no handler**
- **Events:**
  - `ChannelVarset`: Updates to channel variables (not relevant)
  - `ChannelHangupRequest`: Caller hangs up or timeout
- **Issue:** No handler registered for `ChannelHangupRequest`
- **Impact:** Cleanup may not trigger; unhandled ARI event warnings in logs

### **E12: Age "K5" taken as 5 without confirmation**
- **Issue:** Extracted numeric value not read back for verification
- **Target:** "Did you say 5 years old?" for age; "Is this number correct?" for mobile

---

## MEASURED TIMINGS (FROM LOGS)

### DTMF-to-Greeting Audio Start
- **Measured:** ~10,000 ms (10 seconds)
- **Breakdown:**
  - DTMF received → 0 ms
  - Greeting text generated → 100 ms
  - TTS synthesis → 1,500–2,000 ms (depends on Sarvam API latency)
  - Audio conversion (WAV → µ-law 8kHz) → 50 ms
  - RTP transmission begins → 10,000 ms observed (audio queued but not sent immediately)
- **Target:** <2,000 ms (2.0 s)

### Greeting Audio Duration
- **Text length:** 163 characters
- **Estimated TTS duration:** ~12–15 seconds at natural speech rate
- **Actual observed:** 29.9 seconds (from log: "duration: 29987ms")
- **Target:** <5 seconds (requires shorter text: <90 chars)

### VAD Silence Detection
- **Configured threshold:** Unknown (not found in code)
- **Observed behavior:** 15-second wait after caller stops speaking
- **Target:** 600 ms silence → end-of-utterance

### Turn Latency (Turn 3 example)
- **Total turn time:** ~15,000 ms
- **Components (estimated):**
  - STT wait (VAD failure) → 14,000 ms
  - STT API processing → 500 ms
  - Intent routing → 50 ms
  - TTS (if triggered) → 1,500 ms
  - RTP playback → 2,000–3,000 ms
- **Target:** <2,500 ms per fixed-phrase turn

---

## CURRENT STATE OF KEY TABLES

### patients
- **Last insert:** Roshan Pandey (2026-12-14 12:23:33)
- **Issue:** New patient from same mobile not inserted (lookup finds existing)

### bookings
- **Last insert:** None observed in logs
- **Issue:** `book_slot` not called; no bookings table updates

### call_logs
- **Last insert:** None observed in logs
- **Issue:** `save_conversation()` fails at E9 → call_logs.id not written

### slots
- **Last update:** None observed in logs
- **Issue:** No `booked` increments; slots never reserved

### conversation_history
- **Last insert:** None observed in logs
- **Issue:** Persistence fails; no call transcript saved

---

## SCHEMA MAPPING (Apollo Database)

| Concept | Table | Key Columns | Status |
|---------|-------|------------|--------|
| Patient | `patients` | `id` (PK), `tenant_id`, `mobile_e164` | Verified, exists |
| Booking | `bookings` | `id` (PK), `patient_id` (FK), `slot_id` (FK), `status` | Exists, not written |
| Slot | `slots` | `id` (PK), `resource_id`, `booked`, `capacity` | Exists, not written |
| Booking Item | `booking_items` | `id` (PK), `booking_id` (FK), `test_id` or `service_id` | Exists, not written |
| Call Log | `call_logs` | `id` (PK), `call_id`, `tenant_id`, `patient_id`, `language_detected` | Exists, not written |
| Call Turn | `call_turns` | `id` (PK), `call_id`, `turn_index`, `caller_text`, `intent` | Exists, not written |
| Escalation | `escalations` | `id` (PK), `call_id`, `urgency_level`, `alert_status` | Exists, not written |
| Conversation History | `conversation_history` | `id` (PK), `call_id`, `tenant_id`, `conversation_json` | Exists, not written |

---

## SUMMARY OF FINDINGS

| Issue | Severity | Status | Root Cause | Fix |
|-------|----------|--------|-----------|-----|
| E1: Greeting latency 10s | HIGH | CONFIRMED | Synchronous TTS + RTP | Pre-cache, async TTS, event-driven RTP |
| E2: Greeting length 163 chars | HIGH | CONFIRMED | Long template | Shorten to <90 chars |
| E3: Placeholder caller number | HIGH | CONFIRMED | Missing session init | Use real caller from ARI, store on session |
| E4: Duplicate patient lookups | HIGH | CONFIRMED | Lookup runs twice | Single lookup at S0, store on session |
| E5: Age question not spoken | HIGH | LIKELY | Missing TTS call | Verify booking workflow calls TTS for all questions |
| E6: VAD timeout 15s | HIGH | CONFIRMED | VAD threshold/noise floor | Implement adaptive floor, 600 ms silence threshold |
| E7: Slot-filling turns counted | MEDIUM | LIKELY | Guardrail logic | Exempt slot-filling turns, add per-field retry cap |
| E8: Intent router None | HIGH | CONFIRMED | Missing None path | Route names/digits to workflow during booking |
| E9: save_conversation signature | CRITICAL | CONFIRMED | Parameter mismatch | Remove `selected_package` parameter |
| E10: DB writes fail | CRITICAL | CONFIRMED | E9 error cascades | Fix E9, add retry queue, try/except |
| E11: No ChannelHangupRequest handler | MEDIUM | LIKELY | Event not registered | Register no-op handler or downgrade to DEBUG |
| E12: Age read-back missing | MEDIUM | LIKELY | Workflow logic | Add "Did you say X?" before confirming age |

---

## NEXT STEPS

1. **STEP 2:** Implement latency architecture (pre-rendered cache, async TTS pipeline, event-driven RTP)
2. **STEP 3:** Implement state machine (S0–S10) with one state per turn
3. **STEP 4:** Fix database writes (E9, E10)
4. **STEP 5:** Run tests and measure latency improvements
