# Critical Bug Analysis & Root Causes

## A. Event Loop is Closed

### Root Cause
1. **Initialization timing mismatch**:
   - `main.py` calls `init_tts_service()` on the **main thread** (not in any event loop)
   - This creates `TTSManager` → `TTSProcessor` with `aiohttp.ClientSession = None`
   - Later, when greeting synthesis is called from `call_handler.py` (in ARI thread's event loop)
   - `TTSProcessor.initialize()` creates `aiohttp.ClientSession()` **without specifying an event loop**
   - aiohttp defaults to `asyncio.get_running_loop()` at session creation
   - But TTS manager might be created in a different event loop context

2. **Event loop closure**:
   - When `initialize()` is called, it's in the ARI thread's event loop context
   - If that event loop closes, the session becomes invalid
   - Subsequent synthesis requests fail with "Event loop is closed"

3. **Session reuse across event loops**:
   - `self.session` is created once and reused
   - If multiple synthesis requests span event loop closures, the session is dead

### Files Affected
- `src/tts/tts_processor.py:69` - `initialize()` creates session without loop specification
- `src/tts/tts_manager.py:73` - `__init__()` called on main thread
- `main.py:128-131` - `init_tts_service()` called on main thread before ARI thread starts

### Fix
- Create aiohttp session with explicit connector that handles loop binding
- OR use a lazy session creation that always uses the current running loop
- OR create session in the ARI thread context, not main thread

---

## B. HTTP 422: ExternalMedia Cannot Join Bridge

### Root Cause
1. **Missing app parameter**:
   - ExternalMedia created with `app=Health_STS` but might not be confirmed in Stasis
   - Channel belongs to app but isn't ready when bridge join is attempted

2. **Race condition - StasisStart event**:
   - `create_external_media()` returns channel ID immediately
   - But the channel might not have entered the Stasis app yet
   - `addChannel()` called before channel is fully in Stasis → HTTP 422

3. **Channel verification missing**:
   - No wait for ExternalMedia's StasisStart event
   - No confirmation that channel is in Health_STS Stasis app
   - Code assumes success without verification

### Files Affected
- `src/transport/asterisk.py:1065` - `create_external_media()` returns immediately
- `src/handlers/ari_event_handler.py:200` - `addChannel()` called without StasisStart confirmation

### Fix
- After creating ExternalMedia, wait for its StasisStart event
- Only call addChannel() AFTER StasisStart confirms channel is in Health_STS
- Use a per-call readiness event or channel registry

---

## C. StasisStart Event Classification Confusion

### Root Cause
1. **Duplicate processing**:
   - Caller StasisStart arrives → `handle_stasis_start()` creates bridge, ExternalMedia
   - ExternalMedia StasisStart arrives → `handle_stasis_start()` treats it as new call
   - Creates duplicate session, tries to process as caller

2. **Handler routing issue**:
   - Current code checks `if call_id.startswith("external-")` to ignore
   - But this check happens AFTER extracting caller/dnid
   - If those are null for ExternalMedia, error occurs before the check

3. **No per-call mapping**:
   - No registry of which channel is caller vs ExternalMedia for each call
   - Can't distinguish when processing events

### Files Affected
- `src/handlers/ari_event_handler.py:72-100` - `handle_stasis_start()` checks but after extraction
- No ExternalMedia channel registry exists

### Fix
- Create per-call mapping: `call_id → {caller_channel_id, external_media_id}`
- Check channel type FIRST, before extracting caller info
- Skip caller info extraction for ExternalMedia events

---

## D. Incorrect Hangup and Cleanup

### Root Cause
1. **Wrong channel ID used**:
   - Caller channel ID: `1796811937.235` (original)
   - ExternalMedia channel ID: `external-1796811937.235` (derived)
   - Cleanup tries to hangup caller using ExternalMedia ID or vice versa

2. **Missing ID mapping**:
   - No persistent mapping of which ID belongs to which role
   - During cleanup, can't determine correct channel to hangup

3. **Port release timing**:
   - Port allocated for call
   - On cleanup, port not found in pool immediately after allocation
   - Suggests port number mismatch or double allocation

4. **Cleanup not idempotent**:
   - Multiple cleanup calls create errors
   - 404 on second hangup attempt is logged as failure

### Files Affected
- `src/handlers/ari_event_handler.py:170-180` - Hangup uses call_id
- `src/handlers/call_handler.py:on_call_end` - Cleanup sequence
- `src/services/media_service.py` - Port allocation/release

### Fix
- Store both channel IDs in CallSession
- Hangup only the caller channel
- Make cleanup idempotent (ignore 404 errors)
- Verify port exists before release

---

## E. Redis Session Ordering

### Root Cause
1. **Async/await mismatch**:
   - `CallSession` creation is async
   - Updates attempted before creation completes
   - Redis reports "Cannot update non-existent session"

2. **Missing await**:
   - Session creation might not be awaited
   - Code continues assuming session exists

3. **Event loop context**:
   - Session creation in one event loop
   - Updates in another event loop
   - Race condition

### Files Affected
- `src/handlers/call_handler.py:on_call_start` - Session creation
- `src/handlers/ari_event_handler.py:handle_stasis_start` - Session updates

### Fix
- Ensure all session operations are properly awaited
- Add explicit session creation verification before updates
- Handle Redis failures without silent corruption

---

## F. Full Audio Flow Verification

### Current State (Likely Broken)
```
Caller
  ↓ SIP/RTP
Asterisk ARI → StasisStart
  ↓
Python (ARI thread)
  - Wait for greeting TTS (might fail with event loop closed)
  - Create bridge (might fail if ExternalMedia not in Stasis)
  - Try to add ExternalMedia (fails with 422)
  ↓ [STOPS HERE]
Caller hears silence
```

### Expected Codec Flow
**Incoming**:
- RTP from Asterisk: PCMU (µ-law), 8kHz, 160 bytes/frame → Python
- Decode µ-law to 16-bit PCM
- Send to STT (Sarvam)

**Outgoing**:
- LLM response text → Sarvam TTS
- TTS returns: WAV (16-bit PCM, 16kHz)
- Resample 16kHz → 8kHz
- Encode to µ-law
- Split into 160-byte RTP frames
- Send RTP at 20ms intervals (paced)

### Verification Points
- [ ] Codec: PCMU/µ-law
- [ ] Sample rate: 8000 Hz
- [ ] Mono audio
- [ ] RTP payload type: 0
- [ ] Frame size: 160 bytes
- [ ] Timing: 20ms intervals
- [ ] No WAV headers in RTP

---

## G. Testing Plan

1. Start application
2. Place call to 7971100726
3. Verify StasisStart for caller → bridge → ExternalMedia
4. Wait for greeting (should not error)
5. Speak and verify incoming RTP
6. Verify LLM response
7. Verify outgoing RTP to caller
8. Confirm caller hears response
9. Hang up and verify cleanup

---

## Summary of Root Causes

| Bug | Root Cause | Severity |
|-----|-----------|----------|
| Event loop closed | Session created on main thread, used in ARI thread | CRITICAL |
| HTTP 422 | Race condition - addChannel before StasisStart | CRITICAL |
| StasisStart confusion | No channel type check before processing | HIGH |
| Wrong hangup | No caller/ExternalMedia ID mapping | HIGH |
| Redis session order | Async/await mismatch | HIGH |

**All are fixable without architecture changes.**

