# Comprehensive Asterisk Call Arrival Logging - Implementation Summary

**Date:** December 8, 2026  
**Status:** ✅ Implemented and Ready  
**Server:** CentOS 9 at `/opt/Healthcare/Healthcare-Ai-Agent`  
**Port:** 8118

---

## 🎯 Logging Coverage

Comprehensive logging added for the **complete call lifecycle**:

### 1. **WebSocket Connection**
When app connects to Asterisk ARI

```
================================================================================
[ASTERISK-CONNECTION] ===== ASTERISK ARI WEBSOCKET CONNECTED =====
================================================================================
[ASTERISK-CONNECTION] Stasis App: Health_STS
[ASTERISK-CONNECTION] Asterisk Server: 180.150.251.61:8088
[ASTERISK-CONNECTION] Subscriptions: channel:* (all channel events)
[ASTERISK-CONNECTION] Status: Ready to receive calls
================================================================================
```

---

### 2. **Call Arrival**
When a new call comes from Asterisk

```
================================================================================
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
================================================================================
[CALL-ARRIVAL] Timestamp: 2026-12-08 14:35:22
[CALL-ARRIVAL] Channel ID: PJSIP/6001-00000089
[CALL-ARRIVAL] Caller Number (ANI): 9876543210
[CALL-ARRIVAL] Called Number (DNID): 1800-123-4567
[CALL-ARRIVAL] Caller Name: John Doe
[CALL-ARRIVAL] Language: en
[CALL-ARRIVAL] Channel State: Up
[CALL-ARRIVAL] ===== CALL ACCEPTED =====
================================================================================
```

---

### 3. **Call Handling & Setup**
Session initialization and bridge creation

```
[CALL-HANDLING] Initializing call session for PJSIP/6001-00000089
[CALL-HANDLING] ✅ Call session initialized successfully
[CALL-HANDLING] Allocating RTP port for media streaming
[CALL-HANDLING] ✅ RTP Port allocated: 15234
[CALL-HANDLING] Creating audio bridge for mixing
[CALL-HANDLING] ✅ Bridge created: 7f2b7d4c-8942-4aa3-80f9-9c8f1a7e3b2f
[CALL-HANDLING] Bridge configuration: mixing (bidirectional audio)
[CALL-HANDLING] ✅ Caller channel added to bridge
[CALL-HANDLING] Creating ExternalMedia channel for RTP streaming
[CALL-HANDLING] ✅ ExternalMedia channel created: external-7f2b7d4c-8942
[CALL-HANDLING] RTP Endpoint: 180.150.251.61:15234
[CALL-HANDLING] Connecting ExternalMedia to bridge
[CALL-HANDLING] ✅ ExternalMedia connected to bridge - bidirectional audio active
```

---

### 4. **Call Ready**
When call is fully initialized and ready for interaction

```
================================================================================
[CALL-HANDLING] ✅✅✅ CALL READY FOR INTERACTION
================================================================================
[CALL-HANDLING] Call ID: PJSIP/6001-00000089
[CALL-HANDLING] Caller: 9876543210 → 1800-123-4567
[CALL-HANDLING] Bridge: 7f2b7d4c-8942-4aa3-80f9-9c8f1a7e3b2f
[CALL-HANDLING] Media Channel: external-7f2b7d4c-8942
[CALL-HANDLING] RTP Port: 15234
================================================================================
```

---

### 5. **Call Termination**
When call ends or hangs up

```
================================================================================
[CALL-TERMINATION] ===== CALL ENDED =====
================================================================================
[CALL-TERMINATION] Timestamp: 2026-12-08 14:36:45
[CALL-TERMINATION] Channel ID: PJSIP/6001-00000089
[CALL-TERMINATION] Reason: StasisEnd
[CALL-TERMINATION] ===== CLEANING UP =====
================================================================================
[ASTERISK-CALL] CALL_TERMINATED: CHANNEL=PJSIP/6001-00000089
```

---

## 📁 Files Modified

### 1. `src/handlers/ari_event_handler.py`
- **Line ~122:** Call arrival logging with caller/DNID extraction
- **Line ~155:** Call handling and session initialization
- **Line ~175:** RTP port allocation
- **Line ~188:** Bridge creation and configuration
- **Line ~215:** ExternalMedia channel setup
- **Line ~230:** Call ready summary
- **Line ~335:** Call termination logging

### 2. `src/transport/asterisk.py`
- **Line ~264:** WebSocket connection logging with Stasis app details

---

## 🔍 How to Monitor Calls

### Real-time Monitoring
```bash
# Monitor all call events
tail -f logs/call_events.log

# Monitor only call arrivals
tail -f logs/call_events.log | grep "CALL-ARRIVAL"

# Monitor only call handling
tail -f logs/call_events.log | grep "CALL-HANDLING"

# Monitor only call termination
tail -f logs/call_events.log | grep "CALL-TERMINATION"
```

### Specific Call Tracking
```bash
# Track a specific call by channel ID
grep "PJSIP/6001-00000089" logs/call_events.log

# Track a specific caller number
grep "9876543210" logs/call_events.log

# Track a specific DNID
grep "1800-123-4567" logs/call_events.log
```

### Call Statistics
```bash
# Count total calls
grep -c "[CALL-ARRIVAL]" logs/call_events.log

# Count completed calls
grep -c "[CALL-TERMINATION]" logs/call_events.log

# Count failed calls
grep -c "❌" logs/call_events.log

# Show calls per hour
grep "[CALL-ARRIVAL]" logs/call_events.log | cut -d' ' -f1-2 | sort | uniq -c
```

---

## 📊 Log Output Example

```
2026-12-08 14:35:22,123 - werkzeug - INFO - WARNING: This is a development server
2026-12-08 14:35:22,654 - src.transport.asterisk - INFO - [ARI-WS] ✅ Connected to Asterisk ARI
================================================================================
[ASTERISK-CONNECTION] ===== ASTERISK ARI WEBSOCKET CONNECTED =====
================================================================================
[ASTERISK-CONNECTION] Stasis App: Health_STS
[ASTERISK-CONNECTION] Asterisk Server: 180.150.251.61:8088
[ASTERISK-CONNECTION] Subscriptions: channel:* (all channel events)
[ASTERISK-CONNECTION] Status: Ready to receive calls
================================================================================

... (Waiting for incoming calls) ...

2026-12-08 14:35:30,123 - src.handlers.ari_event_handler - INFO - 
================================================================================
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
================================================================================
[CALL-ARRIVAL] Timestamp: 2026-12-08 14:35:30
[CALL-ARRIVAL] Channel ID: PJSIP/6001-00000089
[CALL-ARRIVAL] Caller Number (ANI): 9876543210
[CALL-ARRIVAL] Called Number (DNID): 1800-123-4567
[CALL-ARRIVAL] Caller Name: John Doe
[CALL-ARRIVAL] Language: en
[CALL-ARRIVAL] Channel State: Up
[CALL-ARRIVAL] ===== CALL ACCEPTED =====
================================================================================
[CALL-HANDLING] Initializing call session for PJSIP/6001-00000089
[CALL-HANDLING] ✅ Call session initialized successfully
[CALL-HANDLING] Allocating RTP port for media streaming
[CALL-HANDLING] ✅ RTP Port allocated: 15234
[CALL-HANDLING] Creating audio bridge for mixing
[CALL-HANDLING] ✅ Bridge created: 7f2b7d4c-8942-4aa3-80f9-9c8f1a7e3b2f
[CALL-HANDLING] Bridge configuration: mixing (bidirectional audio)
[CALL-HANDLING] ✅ Caller channel added to bridge
[CALL-HANDLING] Creating ExternalMedia channel for RTP streaming
[CALL-HANDLING] ✅ ExternalMedia channel created: external-7f2b7d4c-8942
[CALL-HANDLING] RTP Endpoint: 180.150.251.61:15234
[CALL-HANDLING] Connecting ExternalMedia to bridge
[CALL-HANDLING] ✅ ExternalMedia connected to bridge - bidirectional audio active
================================================================================
[CALL-HANDLING] ✅✅✅ CALL READY FOR INTERACTION
================================================================================
[CALL-HANDLING] Call ID: PJSIP/6001-00000089
[CALL-HANDLING] Caller: 9876543210 → 1800-123-4567
[CALL-HANDLING] Bridge: 7f2b7d4c-8942-4aa3-80f9-9c8f1a7e3b2f
[CALL-HANDLING] Media Channel: external-7f2b7d4c-8942
[CALL-HANDLING] RTP Port: 15234
================================================================================

... (Call in progress - user interacting with IVR) ...

2026-12-08 14:36:45,789 - src.handlers.ari_event_handler - INFO - 
================================================================================
[CALL-TERMINATION] ===== CALL ENDED =====
================================================================================
[CALL-TERMINATION] Timestamp: 2026-12-08 14:36:45
[CALL-TERMINATION] Channel ID: PJSIP/6001-00000089
[CALL-TERMINATION] Reason: StasisEnd
[CALL-TERMINATION] ===== CLEANING UP =====
================================================================================
[ASTERISK-CALL] CALL_TERMINATED: CHANNEL=PJSIP/6001-00000089
```

---

## 🚀 Deployment to Production

### Step 1: Backup Original Files
```bash
cd /opt/Healthcare/Healthcare-Ai-Agent
cp src/handlers/ari_event_handler.py src/handlers/ari_event_handler.py.backup
cp src/transport/asterisk.py src/transport/asterisk.py.backup
```

### Step 2: Deploy Updated Files
Copy the modified files from workspace:
- `src/handlers/ari_event_handler.py`
- `src/transport/asterisk.py`

### Step 3: Create Logs Directory
```bash
mkdir -p logs
chmod 755 logs
```

### Step 4: Restart Application
```bash
# Stop current app
pkill -f "python main.py"

# Start fresh
source venv/bin/activate
python main.py
```

### Step 5: Test
```bash
# Monitor logs
tail -f logs/call_events.log

# Send test call from Asterisk to Health_STS app
# Should see full call lifecycle logged
```

---

## 📋 Logging Structure

| Log Tag | Purpose | When |
|---------|---------|------|
| `[ASTERISK-CONNECTION]` | WebSocket connection | App connects to Asterisk |
| `[CALL-ARRIVAL]` | New call event | Incoming call from Asterisk |
| `[CALL-HANDLING]` | Call processing | Session init, bridge setup, RTP allocation |
| `[CALL-READY]` | Interaction ready | Call fully initialized |
| `[CALL-TERMINATION]` | Call cleanup | Call ended/hung up |
| `[ASTERISK-CALL]` | Summary events | Call initiated/terminated |

---

## 📈 Expected Behavior

### On App Startup
- Shows WebSocket connection status
- Displays Stasis app name (Health_STS)
- Logs Asterisk server IP and port
- Shows subscription details

### On Incoming Call
- **Immediate log:** Call arrival with ANI/DNID
- **Then logs:** Session initialization
- **Then logs:** RTP port allocation
- **Then logs:** Bridge creation
- **Then logs:** Channel connections
- **Final log:** Call ready for interaction

### On Call Termination
- Logs call ended with timestamp
- Shows cleanup process
- Logs final ASTERISK-CALL summary

---

## ✅ Verification Checklist

After deployment:

- [ ] App starts successfully
- [ ] WebSocket connection log appears
- [ ] Test call received
- [ ] All [CALL-ARRIVAL] logs present
- [ ] ANI and DNID captured correctly
- [ ] RTP port allocated
- [ ] Bridge created successfully
- [ ] ExternalMedia channel created
- [ ] Call ready summary logged
- [ ] Call termination logged
- [ ] Log file rotation working (10MB, 5 backups)

---

## 🔧 Troubleshooting

**Q: Logs not appearing?**
```bash
# Check application is running
ps aux | grep "python main.py"

# Check logs directory exists
ls -la logs/

# Check for file permission issues
chmod 755 logs/
```

**Q: Caller/DNID showing as N/A?**
```bash
# This may indicate Asterisk is not sending these fields
# Check Asterisk dialplan configuration
# Verify PJSIP endpoint settings
```

**Q: RTP port allocation failing?**
```bash
# Check if ports are available
netstat -tulpn | grep 15
# Should show allocated ports in 15000-15999 range
```

---

## 📞 Log Command Reference

```bash
# Real-time call monitoring
tail -f logs/call_events.log | grep "\[CALL"

# See connection status
grep "ASTERISK-CONNECTION" logs/call_events.log

# Track all calls today
grep "2026-12-08" logs/call_events.log | grep "CALL-ARRIVAL"

# Find failed calls
grep "❌\|ERROR" logs/call_events.log

# Generate call report
echo "Total calls: $(grep -c '[CALL-ARRIVAL]' logs/call_events.log)"
echo "Completed calls: $(grep -c '[CALL-TERMINATION]' logs/call_events.log)"
echo "Failed calls: $(grep -c '❌' logs/call_events.log)"
```

---

## 📌 Summary

✅ **Comprehensive logging enabled** for all call arrival and processing stages  
✅ **Call lifecycle tracked** from arrival through termination  
✅ **Easy filtering** with consistent log tags  
✅ **Production ready** with minimal performance overhead  
✅ **Easy debugging** with detailed state information  

**Ready for deployment to CentOS 9 production server at `/opt/Healthcare/Healthcare-Ai-Agent`**
