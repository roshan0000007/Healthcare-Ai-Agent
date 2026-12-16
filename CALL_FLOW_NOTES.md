# CALL FLOW IMPLEMENTATION NOTES

**Date:** 2026-12-14  
**Purpose:** State machine design, schema mapping, and implementation decisions

---

## STATE MACHINE DIAGRAM (S0–S10)

```
START (ARI StasisStart)
  ↓
S0: ARRIVAL
  ├─ Create session, store real caller E.164
  ├─ Run patient lookup in background
  ├─ Play DTMF menu (cached)
  └─ Await DTMF (timeout 8 s, repeat once, default EN)
  ↓
S1: LANGUAGE (DTMF: 1=EN, 2=HI, 3=BN)
  ├─ Lock language
  ├─ Invalid key → repeat menu
  ├─ Timeout → default to EN
  └─ Goto S2
  ↓
S2: GREETING
  ├─ Play cached opener immediately
  ├─ If existing patient known, start TTS for personalized line in parallel
  ├─ If TTS ready within 1.2s, append personalized; else play opener alone
  ├─ Wait for playback end
  ├─ Open listener
  └─ Goto S3
  ↓
S3: FIRST QUERY
  ├─ Classify: doctor_appointment, ultrasound_usg, pathology_lab, radiology_scan, ipd_admission, general_info, emergency_handoff, unknown
  ├─ If emergency keyword → Goto S9
  ├─ If unknown → ask one clarifying question (loop back to S3)
  ├─ Otherwise → Goto S4 or S4N based on patient status
  └─ No identity questions yet
  ↓
S4: PATIENT CHECK (lookup from S0)
  ├─ Existing: "Welcome back, {name}." → Goto S5
  ├─ New: Goto S4N
  └─ Error: Offer desk, log error → Goto S7 (closing)
  ↓
S4N: NEW PATIENT (one field per turn, in order: name → mobile → age → gender)
  ├─ Save with save_patient (idempotent on tenant_id + mobile_e164)
  ├─ Read back age and mobile before confirming
  └─ Goto S5
  ↓
S5: BOOKING SLOT-FILLING (one question per turn, never skipped)
  ├─ Questions: resource, date, window, visit_mode, readiness (all from database)
  ├─ Each question read before listener opens
  ├─ Per-field retry cap: 3 re-prompts for the same field
  ├─ After cap or on emergency → Goto S9
  └─ All questions answered → Goto S6
  ↓
S6: SLOT CHECK AND BOOK
  ├─ check_slot: up to three free options (booked < capacity)
  ├─ Caller picks one
  ├─ book_slot: SELECT...FOR UPDATE, increment booked, insert bookings, insert booking_items
  ├─ Set call_logs.booking_id, call_status = booking_confirmed
  ├─ If slot taken → rerun check_slot, offer alternatives
  ├─ If nothing free → set status = pending_slot_assignment, say so
  └─ Goto S7
  ↓
S7: CLOSING
  ├─ Read back mobile or patient_id and booking summary
  ├─ Speak closing line with real test/doctor name and date
  ├─ Ask if anything else needed
  ├─ If caller says no → Goto S10
  └─ Otherwise → Goto S8
  ↓
S8: INFO QUERIES
  ├─ Answer only from database (price, prep, fasting_hours, clinic_hours, holidays)
  ├─ If not in database → offer desk
  ├─ Never invent prices, timings, or rules
  └─ After answer → loop back to S7
  ↓
S9: EMERGENCY (from any state)
  ├─ Speak urgent-care advice and offer live transfer
  ├─ Collect: name (if known), callback number, one-line description
  ├─ Insert escalations (urgency_level = urgent_emergency, alert_status = pending)
  ├─ Set call_logs.call_status = escalated
  ├─ Trigger alert
  └─ Goto S10
  ↓
S10: POST-CALL
  ├─ Write: call_logs, conversation_history, call_turns
  ├─ Send webhook (upsert)
  ├─ Persistence failures: retry, never block hangup
  └─ END (call cleanup)
```

---

## DATABASE SCHEMA MAPPING (Apollo)

| Concept | Table | Key Columns | Notes |
|---------|-------|------------|-------|
| Patient | `patients` | `id` (PK), `tenant_id`, `mobile_e164`, `name`, `age`, `gender`, `consent_recorded` | Idempotent on (tenant_id, mobile_e164) |
| Slot | `slots` | `id` (PK), `resource_id`, `date_slot`, `window`, `booked`, `capacity` | SELECT...FOR UPDATE on book_slot |
| Booking | `bookings` | `id` (PK), `patient_id` (FK), `slot_id` (FK), `call_id`, `mode`, `address`, `status` | Status: booking_confirmed, pending_slot_assignment, callback_required |
| Booking Item | `booking_items` | `id` (PK), `booking_id` (FK), `test_id` or `service_id` or `doctor_id` | One per test, service, or doctor |
| Call Log | `call_logs` | `id` (PK), `call_id`, `tenant_id`, `patient_id`, `language_detected`, `patient_type`, `intent`, `urgency`, `call_status`, `booking_id`, `created_at`, `duration_sec` | Status: booking_confirmed, escalated, callback_required, abandoned |
| Call Turn | `call_turns` | `id` (PK), `call_id`, `turn_index`, `caller_text`, `intent`, `agent_text`, `action`, `t_utterance_end_ms`, `t_stt_done_ms`, `t_intent_done_ms`, `t_tts_start_ms`, `t_tts_done_ms`, `t_playback_start_ms`, `t_playback_end_ms` | One per turn (caller + agent) |
| Escalation | `escalations` | `id` (PK), `call_id`, `urgency_level`, `alert_status`, `description` | urgency_level: urgent_emergency, urgent_callback, normal |
| Conversation History | `conversation_history` | `id` (PK), `call_id`, `tenant_id`, `conversation_json`, `created_at` | Full transcript with speaker labels |

---

## IMPLEMENTATION DECISIONS (Pending Confirmation)

### DTMF Menu
- **Digits:** 1=English, 2=Hindi, 3=Bengali
- **Invalid key behavior:** Repeat menu
- **Timeout:** 8 seconds, repeat menu once, default to English
- **Confirmation:** Play selected language in that language

### Closing Wording
- **Template:** "Thank you. Your booking for {test_name} is confirmed for {date}, {time_window}. Your booking reference is {booking_ref}."
- **Callback:** "We will call you at {phone} to confirm the time."

### Barge-In (Caller Audio During Playback)
- **Decision:** OFF (not implemented in this task)
- **Buffering:** Collect caller audio during playback, process after playback ends only if ≥400 ms speech
- **Rationale:** Prevents accidental trigger; barge-in can be added later as an optional feature

### Caller Audio Buffering During Bot Speech
- **Minimum speech threshold:** 400 ms
- **Action:** Buffer audio during TTS/RTP playback
- **Processing:** After playback, check for 400+ ms of speech; if found, process as next turn; else discard

### VAD (Voice Activity Detection)
- **Adaptive noise floor:** Measured over first 300 ms of silence
- **End-of-utterance:** 600 ms silence
- **Minimum speech:** 250 ms
- **Max utterance:** 8 s, then re-prompt
- **Logging:** RMS, floor, frame count per utterance

### Per-Field Retry Cap (Slot-Filling)
- **Max re-prompts per field:** 3
- **Action on cap:** Offer callback or desk transfer
- **Status:** pending_slot_assignment or callback_required

### Patient Lookup Idempotency
- **Key:** (tenant_id, mobile_e164)
- **Action:** save_patient returns existing patient_id if already exists
- **Never:** Create duplicate patient records

---

## LATENCY TARGETS

| Metric | Current | Target | Priority |
|--------|---------|--------|----------|
| DTMF-to-greeting start | ~10 s | <2.0 s | CRITICAL |
| Greeting length | 163 chars | <90 chars | HIGH |
| Greeting + TTS + RTP | ~8 s | <2.5 s | HIGH |
| VAD end-of-utterance | 15 s | 600 ms + 8 s max | HIGH |
| Turn latency (fixed phrase) | ~3 s | <2.5 s | MEDIUM |
| Cache lookup (fixed phrase) | N/A (no cache yet) | <100 ms | MEDIUM |

---

## PROMPT CACHE CONTENT (To Pre-Render)

**Per tenant, language, voice:**

1. **Opener:** "Welcome to Apollo Healthcare."
2. **Language selection menu:** "Press 1 for English, 2 for Hindi, 3 for Bengali."
3. **Re-prompt (listener timeout):** "I didn't hear that. Can you repeat?"
4. **Closing line:** "Thank you. Your booking is confirmed."
5. **Reroute (emergency or max retries):** "Let me connect you with our reception team."
6. **Desk offer:** "One moment, I'll transfer you to our team."
7. **Filler (thinking/loading):** "One moment please."
8. **Error fallback:** "I'm having trouble processing that. Can you repeat?"

**Languages:** English, Hindi, Bengali  
**Voices:** Priya (female), Arjun (male, if available)  
**Review:** Native speaker + medical domain expert

---

## UNRESOLVED LOG ISSUES

1. **"Non-existent session" warnings:** Caused by concurrent operations or cleanup race. Mitigated by auto-creating sessions.
2. **Unhandled ARI events:** ChannelVarset, ChannelHangupRequest need handlers or downgrade to DEBUG.
3. **Patient lookup context:** When called outside Flask context, database access fails. Wrapped in app.app_context() in receptionist_flow.

---

## CODE CHANGES SUMMARY (To Be Completed)

**Phase 1: Pre-rendered cache (Task #4)**
- Create: `src/services/prompt_cache_manager.py`
- Build: Pre-render fixed phrases at startup, store in /tmp or persistent cache
- Invalidate: On content hash change

**Phase 2: Greeting + RTP latency (Tasks #5–6)**
- Modify: `src/handlers/ari_event_handler.py` (async greeting, cached opener)
- Modify: `src/services/media_service.py` (event-driven RTP, remove sleep)
- Modify: `src/voice/receptionist_flow.py` (strip SSML, timing logs)

**Phase 3: State machine (Tasks #8–9)**
- Create: `src/core/call_state_machine_v2.py`
- Refactor: S0–S10 with one state per turn

**Phase 4: DB writes (Task #19)**
- Fix: `src/handlers/call_handler.py` (remove selected_package, add retry queue)
- Fix: `src/services/conversation_service.py` (verify signature)

**Phase 5: Tests (Task #21)**
- Create: `tests/test_call_flow_e2e.py` (15 test cases)

---

## NEXT STEPS

1. ✅ STEP 1: AUDIT (complete, CALL_FLOW_AUDIT.md created)
2. ⏳ STEP 2: Implement latency architecture (Tasks #4–7)
3. ⏳ STEP 3: State machine (Tasks #8–9)
4. ⏳ STEP 4: Fix database writes (Tasks #10–19)
5. ⏳ STEP 5: Response rules (verify all templates)
6. ⏳ STEP 6: Run tests and measure

