# PHASE 6: Asterisk Dialplan Configuration

## Critical Issue Fixed

**Problem**: Asterisk dialplan routed multiple extensions to Stasis apps without listener processes running, causing calls to hang in Stasis with no handler.

**Solution**: Ensure each Stasis app route has a corresponding listening Python process.

## Step 1: Edit Asterisk Extensions Configuration

On the Asterisk server, edit `/etc/asterisk/extensions.conf`:

```bash
sudo nano /etc/asterisk/extensions.conf
```

Find the section `[teststs-ai]` and apply the patch:

```diff
-exten => _7971100725,1,Stasis(Test_STS,${EXTEN})
 exten => 7971100726,1,Stasis(Health_STS,${EXTEN})
-exten => _7935X,1,Stasis(Health_STS,${EXTEN})
```

**Result**: Only 7971100726 routes to Health_STS (the AI Agent app that IS listening).

### Option A: Keep 7971100725 Commented (Recommended for single app)
```
; exten => 7971100725,1,Stasis(Test_STS,${EXTEN})
exten => 7971100726,1,Stasis(Health_STS,${EXTEN})
; exten => _7935X,1,Stasis(Health_STS,${EXTEN})
```

### Option B: Route 7971100725 to Same App (If single process handles both)
```
exten => 7971100725,1,Stasis(Health_STS,${EXTEN})
exten => 7971100726,1,Stasis(Health_STS,${EXTEN})
```

## Step 2: Reload Dialplan

After editing, reload the dialplan in Asterisk:

```bash
# Option 1: Reload via CLI
asterisk -rx "dialplan reload"

# Option 2: Full reload
asterisk -rx "core reload"

# Verify reload succeeded
asterisk -rx "dialplan show teststs-ai"
```

Expected output for 7971100726:
```
[ teststs-ai ]
'7971100726' (priority 1) ==> Stasis(Health_STS,7971100726)
```

## Step 3: Verify Stasis App is Registered

**While the Python process is running**, verify the app is registered:

```bash
asterisk -rx "ari show apps"
```

Expected output:
```
Application: Health_STS
  ...
  Status: RUNNING
  Subscriptions: channel:*
```

If Status is not RUNNING, the Python process is not connected to Asterisk.

## Step 4: Verify Call Routing

Make a test call to 7971100726:

```bash
# From SIP phone or using SIP testing tools
# Should see in Asterisk CLI:
[2026-12-09 14:30:00] VERBOSE[12345]: app_stasis.c:XYZ in start_stasis_app: 
  Added to Stasis(Health_STS,7971100726)
```

## Stale Channel Cleanup

After calls end, clean up any stuck channels:

```bash
# View all channels
asterisk -rx "core show channels verbose"

# Hangup all stuck channels
asterisk -rx "channel request hangup all"

# Remove stuck bridges
asterisk -rx "bridge show all"
# Then manually remove with database commands if needed
```

## Troubleshooting

### Call hangs in Stasis
**Cause**: No Python process listening on the Stasis app.
**Fix**: Ensure main.py is running and shows "Connected to Asterisk ARI" in logs.

### "Failed to route call" errors
**Cause**: Extension not in dialplan or routed to non-existent app.
**Fix**: Verify dialplan with `asterisk -rx "dialplan show teststs-ai"`

### Duplicate Stasis registrations
**Cause**: Multiple Python processes registering same app.
**Fix**: Kill all Python processes, restart one instance of main.py

### "App not found" in ARI
**Cause**: Stasis app name mismatch between code and dialplan.
**Fix**: Check STASIS_APP in .env matches dialplan Stasis(...) app name

## Safe Dialplan Format

Safe pattern to avoid routing conflicts:

```
[teststs-ai]

; === AI Healthcare Agent (Python process listening) ===
exten => 7971100726,1,Stasis(Health_STS,${EXTEN})

; === Fallback: No other extensions routed without listener process ===

exten => t,1,Hangup()
exten => i,1,Hangup()
```

## Verification Script

After setup, run from server:

```bash
#!/bin/bash
# Verify Asterisk dialplan setup

echo "1. Checking extensions..."
asterisk -rx "dialplan show teststs-ai | grep 797"

echo -e "\n2. Checking Stasis apps..."
asterisk -rx "ari show apps"

echo -e "\n3. Checking channels..."
asterisk -rx "core show channels verbose"

echo -e "\n4. Test dial 7971100726 and check logs"
```

## Files Changed

- `/etc/asterisk/extensions.conf` - dialplan configuration
- **NO changes** to Python code needed (uses STASIS_APP from config)

## References

- [Asterisk Dialplan Documentation](https://wiki.asterisk.org/wiki/display/AST/Dialplan+Basics)
- [Asterisk ARI and Stasis](https://wiki.asterisk.org/wiki/display/AST/Stasis+Application+Basics)
- [Asterisk Command Line Interface](https://wiki.asterisk.org/wiki/display/AST/Asterisk+Command+Line+Interface)
