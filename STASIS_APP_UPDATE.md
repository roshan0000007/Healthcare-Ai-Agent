# STASIS_APP Configuration Update

## ✅ Update Complete

STASIS_APP has been updated from `Test_STS` to `Health_STS` throughout the project.

---

## Files Updated

| File | Old Value | New Value |
|------|-----------|-----------|
| `.env` | `STASIS_APP=Test_STS` | `STASIS_APP=Health_STS` |
| `src/config.py` | `'bloodtest'` (default) | `'Health_STS'` (default) |

---

## What is STASIS_APP?

**STASIS_APP** is the name of the Asterisk Stasis Application that the Apollo Healthcare AI Agent registers with.

- **Stasis**: Asterisk's application model for custom call control
- **Health_STS**: The name of your healthcare-specific Stasis application
- Used by: ARI (Asterisk REST Interface) to route events to your application

---

## Where STASIS_APP is Used

### 1. **Environment Configuration** (`.env`)
```
STASIS_APP=Health_STS
```

### 2. **Python Configuration** (`src/config.py`)
```python
STASIS_APP = os.getenv('STASIS_APP', 'Health_STS')
```
- Loaded from `.env`
- Default fallback: `'Health_STS'`

### 3. **Asterisk Transport** (`src/transport/asterisk.py`)
```python
from ..core.config import STASIS_APP

# WebSocket connection
params={
    "app": STASIS_APP,  # Register as Health_STS
    "subscriptions": ["channel:*"]
}

# External Media creation
external_media_data = {
    "app": STASIS_APP,  # Use Health_STS
    ...
}
```

### 4. **Call Handlers** (uses via transport layer)
- Automatic: Handlers receive events routed by Asterisk using Health_STS

---

## Asterisk Configuration Required

For this to work, your Asterisk dialplan must have a matching context:

**In `/etc/asterisk/extensions.conf`:**

```
[from-external]
exten => _X.,1,Noop(Call to ${EXTEN})
exten => _X.,n,Stasis(Health_STS)
exten => _X.,n,Hangup()

; Or more specifically for inbound calls
[inbound]
exten => _X.,1,Stasis(Health_STS)
exten => _X.,n,Hangup()
```

**Key point:** The Asterisk extension must call `Stasis(Health_STS)` to send events to your app.

---

## Event Flow

```
1. Incoming Call to Asterisk
   ↓
2. Asterisk matches dialplan
   ↓
3. Asterisk executes: Stasis(Health_STS)
   ↓
4. Asterisk sends WebSocket event to your app
   (Using STASIS_APP=Health_STS to route)
   ↓
5. Your app receives:
   - StasisStart (call incoming)
   - StasisEnd (call ended)
   - Other events
   ↓
6. ari_event_handler.py processes events
```

---

## Logging Output

You'll see STASIS_APP in logs like:

```
[ARI] ✅ HTTP Session initialized: http://asterisk-ip:8088
[ARI]    Auth: ai-agent-user@asterisk-ip:8088
[ARI]    Stasis App: Health_STS
[ARI]    Ready for bridge/ExternalMedia operations

[ARI-WS] Connecting to ws://asterisk-ip:8088/ari/events as app 'Health_STS'...
[ARI-WS] ✅ Connected to Asterisk ARI as app 'Health_STS'
[ARI-WS] Listening for Stasis events...

[ARI] ✅ Ignoring ExternalMedia channel StasisStart: external-123456
[ARI] StasisStart: Incoming call (1000 → 101)
```

---

## Verification

### Check Configuration
```bash
# View current STASIS_APP value
grep STASIS_APP .env
# Output: STASIS_APP=Health_STS

# Or via Python
python -c "from src.config import STASIS_APP; print(f'STASIS_APP: {STASIS_APP}')"
# Output: STASIS_APP: Health_STS
```

### Verify Connection
When the app starts, you should see:
```
[ARI]    Stasis App: Health_STS
```

### Test with Asterisk
```bash
# Check if Asterisk can find the app
# In Asterisk CLI:
asterisk -r
> dialplan show from-external
> stasis show applications
```

---

## Configuration Priority

STASIS_APP is determined in this order:

1. **Environment variable** `.env`: `STASIS_APP=Health_STS` ✅ (highest priority)
2. **Python code default** `src/config.py`: `'Health_STS'` (fallback)

Since `.env` has `STASIS_APP=Health_STS`, this will be used.

---

## Related Configurations

| Config | Value | Purpose |
|--------|-------|---------|
| `STASIS_APP` | `Health_STS` | Stasis application name |
| `AGENT_CONTEXT` | `teststs-ai` | Extension context for transfers |
| `AGENT_EXT` | `agent` | Extension for AI agent |
| `ASTERISK_IP` | `180.150.251.61` | Asterisk server IP |
| `ARI_USER` | `ai-agent-user` | ARI authentication user |
| `ARI_PASS` | `ai_secure_password` | ARI authentication password |

---

## Impact on Calls

The STASIS_APP value affects:

✅ **Event Routing**: Events come from `Health_STS` application
✅ **WebSocket Subscription**: Subscribe to events from `Health_STS`
✅ **External Media Bridge**: Creates bridge with `Health_STS` as app
✅ **Call Identification**: Events tagged with `Health_STS` app context

---

## Troubleshooting

### "Unable to connect to Stasis application"
**Cause**: Asterisk can't route to `Health_STS`
**Fix**: 
1. Verify dialplan has: `Stasis(Health_STS)`
2. Reload dialplan: `asterisk -rx "dialplan reload"`
3. Check `.env` has: `STASIS_APP=Health_STS`

### "No events received"
**Cause**: STASIS_APP doesn't match Asterisk configuration
**Fix**: Ensure both sides use same value: `Health_STS`

### "StasisStart events not being processed"
**Cause**: Application name mismatch
**Fix**: Verify in logs: `[ARI] Stasis App: Health_STS`

---

## Production Deployment

Before deploying to production:

- [ ] Asterisk dialplan uses: `Stasis(Health_STS)`
- [ ] `.env` configured: `STASIS_APP=Health_STS`
- [ ] ARI credentials correct in `.env`
- [ ] Asterisk ARI module enabled: `ari.conf`
- [ ] Log shows: `[ARI] Stasis App: Health_STS`
- [ ] Test call received: `[ARI] StasisStart` events

---

## References

- **Asterisk Stasis**: https://wiki.asterisk.org/wiki/display/AST/Stasis
- **ARI Documentation**: https://wiki.asterisk.org/wiki/display/AST/Asterisk+REST+Interface
- **Dialplan**: https://wiki.asterisk.org/wiki/display/AST/Dialplan+Basics

---

**Updated**: December 2024
**Value Changed**: `Test_STS` → `Health_STS`
**Files Modified**: `.env`, `src/config.py`
**Status**: ✅ Complete and Ready
