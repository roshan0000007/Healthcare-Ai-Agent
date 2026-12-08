# Call Hangup Issue - Root Cause & Fix

**Problem:** Calls arriving from Asterisk are hanging up immediately without reaching your code.

**Root Cause:** Event handlers were NOT registered! 

---

## 🔴 The Issue

When a call arrived at Asterisk:

1. ✅ Asterisk sent StasisStart event via WebSocket
2. ✅ Python received the event (appeared in logs)
3. ❌ **No handler was called** - `route_ari_event` was never triggered
4. ❌ Call initialization never happened
5. ❌ Asterisk had no ExternalMedia channel → **Call hung up**

---

## 🔧 What Was Wrong

**File:** `src/transport/asterisk.py`

The `route_ari_event()` function in `ari_event_handler.py` was defined but **never registered** as a handler!

```python
# ❌ WRONG - Handlers dict is empty
_event_handlers: Dict[str, Callable] = {}  # Always empty!

# When event arrives:
if event_type in _event_handlers:  # This is always False
    await handler(event)
else:
    log.debug("No handler")  # Always takes this path
```

---

## ✅ The Fix

**Modified:** `init_ari_session()` in `src/transport/asterisk.py`

Added handler registration code:

```python
# ✅ Register handlers for all event types
from ..handlers.ari_event_handler import route_ari_event

register_event_handler("StasisStart", lambda event: route_ari_event("StasisStart", event))
register_event_handler("StasisEnd", lambda event: route_ari_event("StasisEnd", event))
register_event_handler("ChannelDtmfReceived", lambda event: route_ari_event("ChannelDtmfReceived", event))

log.info(f"[ARI] ✅ Event handlers registered:")
log.info(f"[ARI]    ✓ StasisStart → route_ari_event")
log.info(f"[ARI]    ✓ StasisEnd → route_ari_event")
log.info(f"[ARI]    ✓ ChannelDtmfReceived → route_ari_event")
```

---

## 📊 Expected Logs on Startup (After Fix)

```
[ARI] ✅ HTTP Session initialized: http://180.150.251.61:8088
[ARI]    Auth: ai-agent-user@180.150.251.61:8088
[ARI]    Stasis App: Health_STS
[ARI]    Ready for bridge/ExternalMedia operations

[ARI] 📍 Registering ARI event handlers...
[ARI] ✅ Event handlers registered:
[ARI]    ✓ StasisStart → route_ari_event
[ARI]    ✓ StasisEnd → route_ari_event
[ARI]    ✓ ChannelDtmfReceived → route_ari_event
```

---

## 📞 Expected Logs When Call Arrives (After Fix)

```
[ARI-EVENT] 📨 Received event: StasisStart
[ARI-EVENT] 🔄 Dispatching StasisStart to registered handler
[ARI-EVENT] ✅ Handler completed for StasisStart

================================================================================
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
================================================================================
[CALL-ARRIVAL] Timestamp: 2026-12-08 14:35:30
[CALL-ARRIVAL] Channel ID: PJSIP/6001-00000089
[CALL-ARRIVAL] Caller Number (ANI): 9876543210
[CALL-ARRIVAL] Called Number (DNID): 1800-123-4567
[CALL-ARRIVAL] ===== CALL ACCEPTED =====
================================================================================

[CALL-HANDLING] Initializing call session for PJSIP/6001-00000089
[CALL-HANDLING] ✅ Call session initialized successfully
[CALL-HANDLING] ✅ RTP Port allocated: 15234
[CALL-HANDLING] ✅ Bridge created: 7f2b7d4c-8942-4aa3-80f9...
[CALL-HANDLING] ✅ ExternalMedia channel created: external-7f2b7d4c-8942
[CALL-HANDLING] ✅ ExternalMedia connected to bridge - bidirectional audio active

================================================================================
[CALL-HANDLING] ✅✅✅ CALL READY FOR INTERACTION
================================================================================
```

---

## 🚀 Deployment Steps

1. **Update files** (already done in workspace):
   - `src/transport/asterisk.py` - Handler registration added
   - `src/handlers/ari_event_handler.py` - Already has event handlers

2. **Copy to CentOS server:**
   ```bash
   scp src/transport/asterisk.py root@180.150.251.61:/opt/Healthcare/Healthcare-Ai-Agent/src/transport/
   ```

3. **Restart app:**
   ```bash
   cd /opt/Healthcare/Healthcare-Ai-Agent
   source venv/bin/activate
   pkill -f "python main.py"
   python main.py
   ```

4. **Verify handlers registered:**
   ```bash
   # Should see in logs within first 30 seconds:
   tail -50 logs/call_events.log | grep "Event handlers registered"
   ```

5. **Test with incoming call:**
   ```bash
   # Monitor logs
   tail -f logs/call_events.log
   
   # From Asterisk, call Health_STS app
   # Should see:
   # - [ARI-EVENT] 📨 Received event: StasisStart
   # - [CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
   # - [CALL-HANDLING] - all initialization steps
   # - Call should NOT hang up
   ```

---

## 📋 Before vs After

| Phase | Before | After |
|-------|--------|-------|
| **Event arrives** | Log shows event but no handler | Handler called immediately |
| **Initialization** | Never happens | Runs `handle_stasis_start()` |
| **Bridge creation** | Never happens | Bridge created with RTP |
| **Call status** | ❌ Hangs up | ✅ Ready for interaction |

---

## 🔍 Additional Improvements Made

Also improved `_dispatch_event()` function with better logging:

```python
# Log all events
log.info(f"[ARI-EVENT] 📨 Received event: {event_type}")

# Track handler dispatch
log.debug(f"[ARI-EVENT] 🔄 Dispatching {event_type} to registered handler")
await handler(event)
log.debug(f"[ARI-EVENT] ✅ Handler completed for {event_type}")

# Warn if no handler registered
if event_type not in _event_handlers:
    log.warning(f"[ARI-EVENT] ⚠️  No handler registered for event type: {event_type}")
    log.debug(f"[ARI-EVENT]    Available handlers: {list(_event_handlers.keys())}")
```

---

## ✅ Verification Checklist

After deployment:

- [ ] App starts successfully
- [ ] Handler registration logs appear
- [ ] Send test call
- [ ] [ARI-EVENT] 📨 Received event: StasisStart appears
- [ ] [CALL-ARRIVAL] NEW CALL ARRIVED appears
- [ ] [CALL-HANDLING] all steps logged
- [ ] Call does NOT hang up
- [ ] Can interact with call
- [ ] RTP audio flows
- [ ] STT/LLM/TTS working

---

## 🎯 Summary

**What was broken:** Event handlers never registered → events never dispatched → calls hung up

**What's fixed:** Handler registration added to `init_ari_session()` → events now dispatched → calls proceed normally

**Files changed:** 
- `src/transport/asterisk.py` - Added handler registration + improved event logging

**Testing:** Send incoming call and verify full call lifecycle proceeds without hangup

---

**Status:** ✅ Fix ready for production deployment
**Impact:** Calls will now reach your code and process normally
