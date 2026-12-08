# Asterisk RTP & Configuration Diagnostic Logging

**Date:** December 8, 2026  
**Status:** ✅ Implemented  
**Server:** CentOS 9 at `/opt/Healthcare/Healthcare-Ai-Agent`  
**Port:** 8118

---

## 🎯 What Gets Logged on Startup

When you run `python main.py`, the application will now display comprehensive Asterisk configuration and RTP details.

---

## 📋 Asterisk Configuration Check Log

```
================================================================================
📡 Asterisk ARI Configuration Check...

  ✓ Asterisk Server Configuration:
     - Asterisk IP: 180.150.251.61
     - Asterisk Port: 8088 (ARI WebSocket)
     - ARI User: ai-agent-user
     - Stasis App: Health_STS

  ✓ Agent/Python Configuration:
     - Python Server IP: 180.150.251.61
     - Public RTP IP: 180.150.251.61
     - Local RTP IP: 180.150.251.61
     - Agent Context: teststs-ai
     - Agent Extension: agent

  ✓ RTP Configuration:
     - RTP Port Range: 10000 - 40000
     - Total Available Ports: 30001
     - Codec: ULAW (μ-law, 8-bit, 8kHz)
     - Sample Rate: 8000 Hz (Asterisk standard)
     - Bit Rate: 64 kbps per channel
     - Frame Size: 20ms (160 samples per frame)

  ✓ Connection Flow:
     1. Incoming call arrives at Asterisk
     2. Asterisk routes to Stasis app 'Health_STS'
     3. Asterisk notifies Python via WebSocket
     4. Python creates ExternalMedia channel
     5. RTP stream established between Asterisk ↔ Python
     6. Audio flows via RTP at 180.150.251.61:10000-40000

✅ Asterisk ARI configuration verified
================================================================================
```

---

## 🔌 WebSocket Connection Log

When the app connects to Asterisk:

```
================================================================================
[ASTERISK-CONNECTION] ===== ASTERISK ARI WEBSOCKET CONNECTED =====
================================================================================
[ASTERISK-CONNECTION] Stasis App: Health_STS
[ASTERISK-CONNECTION] Asterisk Server: 180.150.251.61:8088
[ASTERISK-CONNECTION] Subscriptions: channel:* (all channel events)
[ASTERISK-CONNECTION] Status: Ready to receive calls

[RTP-CONFIG] Audio Transport Configuration:
[RTP-CONFIG]   Server IP: 180.150.251.61
[RTP-CONFIG]   RTP Port Range: 10000-40000
[RTP-CONFIG]   Codec: ULAW (G.711 µ-law)
[RTP-CONFIG]   Sample Rate: 8000 Hz (8 kHz)
[RTP-CONFIG]   Bit Depth: 8-bit samples
[RTP-CONFIG]   Bit Rate: 64 kbps per channel
[RTP-CONFIG]   Frame Duration: 20ms
[RTP-CONFIG]   Samples per Frame: 160 (8000 Hz * 0.02s)
[RTP-CONFIG]   Audio Format: Mono (1 channel)
[RTP-CONFIG]   RTP Payload Type: 0 (PCMU/ULAW)
[RTP-CONFIG]   Packet Size: 180 bytes (~160 samples + 20 byte header)

[CONNECTION-FLOW] Call Connection Sequence:
[CONNECTION-FLOW]   1. Incoming call arrives at Asterisk
[CONNECTION-FLOW]   2. Asterisk routes to Stasis app 'Health_STS'
[CONNECTION-FLOW]   3. Asterisk sends StasisStart event via WebSocket
[CONNECTION-FLOW]   4. Python receives event and extracts: ANI, DNID, Channel ID
[CONNECTION-FLOW]   5. Python creates ExternalMedia channel in Asterisk
[CONNECTION-FLOW]   6. Python allocates RTP port from range 10000-40000
[CONNECTION-FLOW]   7. Asterisk bridges caller ↔ ExternalMedia channel
[CONNECTION-FLOW]   8. RTP audio streams to Python at 180.150.251.61:ALLOCATED_PORT
[CONNECTION-FLOW]   9. Python processes audio: STT → LLM → TTS
[CONNECTION-FLOW]   10. Python sends response audio back via RTP
[CONNECTION-FLOW]   11. Asterisk bridges response to caller speaker
================================================================================
```

---

## 📊 Configuration Details Reference

### Audio Codec Specifications

**ULAW (G.711 µ-law)**
- **Standard:** ITU-T G.711
- **Algorithm:** Logarithmic compression
- **Sample Rate:** 8000 Hz (8 kHz)
- **Bit Rate:** 64 kbps
- **Sample Size:** 8 bits
- **Frame Duration:** 20ms
- **Samples per Frame:** 160
- **RTP Payload Type:** 0 (PCMU)
- **Audio Quality:** Telephony grade (MOS ~4.1)

### RTP Configuration

**Port Range:** 10000-40000
- Provides 30,001 simultaneous port allocations
- Each call uses one port for bidirectional audio
- Maximum concurrent calls: 30,001 (resource limited)
- Typical allocation: 1 port per call

**Packet Characteristics:**
- **Header:** 12 bytes (RTP)
- **Payload:** 160 bytes (8kHz, 20ms frame)
- **Total Packet Size:** ~172 bytes
- **Packets per Second:** 50 (at 20ms frame rate)
- **Bandwidth per Call:** ~69 kbps RTP payload + overhead

### Audio Flow Path

```
Caller Phone
    ↓
[Asterisk PBX]
    ↓ (PJSIP/SIP)
StasisStart Event (WebSocket)
    ↓
[Python Apollo Agent] - Receives call data
    ↓
Create ExternalMedia Channel
    ↓ (Allocate RTP port)
Establish RTP Bridge
    ↓
[Bidirectional RTP Audio Stream]
    ↓                    ↑
  STT Engine        TTS Engine
    ↓                    ↑
[LLM Processing]
    ↓
Caller Hears Response
```

---

## 🔍 How to Verify During Startup

### 1. Check Configuration Log on Startup
```bash
cd /opt/Healthcare/Healthcare-Ai-Agent
source venv/bin/activate
python main.py 2>&1 | head -100
```

**Expected output includes:**
- Asterisk IP address
- Python/Agent IP address
- Stasis App name (Health_STS)
- RTP port range (10000-40000)
- Codec details (ULAW, 8kHz, 64kbps)

### 2. Monitor for WebSocket Connection
```bash
tail -f logs/call_events.log | grep "ASTERISK-CONNECTION\|RTP-CONFIG\|CONNECTION-FLOW"
```

**Should see within 5-10 seconds of startup:**
```
[ASTERISK-CONNECTION] ===== ASTERISK ARI WEBSOCKET CONNECTED =====
[RTP-CONFIG] Audio Transport Configuration:
[CONNECTION-FLOW] Call Connection Sequence:
```

### 3. Test with Incoming Call
```bash
# Send test call from Asterisk to Health_STS app
# Monitor logs while call is active
tail -f logs/call_events.log
```

**Should see:**
```
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
[CALL-ARRIVAL] Channel ID: PJSIP/6001-00000089
[CALL-ARRIVAL] Caller Number (ANI): 9876543210
[CALL-ARRIVAL] Called Number (DNID): 1800-123-4567
[CALL-HANDLING] ✅ RTP Port allocated: 15234
[CALL-HANDLING] RTP Endpoint: 180.150.251.61:15234
```

---

## 📁 Configuration Files

### .env File (Asterisk Settings)
```bash
# Asterisk Server
ASTERISK_IP=180.150.251.61
MY_PC_IP=180.150.251.61
ARI_USER=ai-agent-user
ARI_PASS=ai_secure_password
PUBLIC_RTP_IP=180.150.251.61

# Stasis App
STASIS_APP=Health_STS
AGENT_CONTEXT=teststs-ai
AGENT_EXT=agent
AGENT_PRIORITY=1

# RTP Ports
RTP_START_PORT=10000
RTP_END_PORT=40000
LOCAL_RTP_IP=180.150.251.61
```

### Asterisk Dialplan (extensions.conf)
```
[teststs-ai]
exten => agent,1,Stasis(Health_STS)
same => n,Hangup()
```

### Asterisk ARI Configuration (ari.conf)
```ini
[general]
enabled = yes

[ai-agent-user]
type=user
password=ai_secure_password
read_only=no
```

---

## 🔧 Troubleshooting Guide

### Issue: Configuration not shown on startup

**Check 1:** Verify .env file is in place
```bash
ls -la /opt/Healthcare/Healthcare-Ai-Agent/.env
cat /opt/Healthcare/Healthcare-Ai-Agent/.env | grep ASTERISK
```

**Check 2:** Verify Python can read config
```bash
cd /opt/Healthcare/Healthcare-Ai-Agent
python -c "from src.config import ASTERISK_IP, STASIS_APP; print('ASTERISK_IP:', ASTERISK_IP); print('STASIS_APP:', STASIS_APP)"
```

Expected output:
```
ASTERISK_IP: 180.150.251.61
STASIS_APP: Health_STS
```

### Issue: WebSocket connection log not appearing

**Check 1:** Verify Asterisk is running
```bash
# From Asterisk CLI
asterisk -rvvv
core show config user ai-agent-user
ari show status
```

**Check 2:** Check firewall
```bash
# Verify port 8088 is open
netstat -tlnp | grep 8088
sudo firewall-cmd --list-all | grep 8088
```

**Check 3:** Verify ARI credentials
```bash
# Test ARI connection manually
curl -u ai-agent-user:ai_secure_password http://180.150.251.61:8088/ari/channels
```

### Issue: RTP port allocation failing

**Check 1:** Verify ports are available
```bash
# Check if RTP port range is in use
netstat -tlnp | grep -E "1[0-3][0-9]{3}|14[0-3][0-9]{2}|144[0-9]{2}|15[0-9]{3}|...40[0-9]{3}"

# Or simpler: check random RTP port
netstat -tlnp | grep 15234
```

**Check 2:** Check firewall rules
```bash
sudo firewall-cmd --permanent --add-port=10000-40000/udp
sudo firewall-cmd --reload
```

**Check 3:** Check OS resource limits
```bash
ulimit -n  # Should be > 65536
ulimit -a
```

---

## 📊 Performance Expectations

### CPU Usage
- **Idle (connected, no calls):** < 1%
- **Per active call:** 5-15% (depends on LLM processing)
- **Max calls on 4-core CPU:** 2-4 concurrent

### Memory Usage
- **Idle:** 150-200 MB
- **Per call:** 50-100 MB
- **Max concurrent calls:** Limited by available RAM

### Network Usage
- **Per call:** ~69 kbps RTP + WebSocket overhead
- **100 calls:** ~7 Mbps

### RTP Reliability
- **Packet Loss Tolerance:** < 2% (voice quality acceptable)
- **Jitter Tolerance:** < 100ms
- **Latency:** 150-300ms round-trip acceptable

---

## ✅ Verification Checklist

Before running in production:

- [ ] .env file contains correct ASTERISK_IP
- [ ] .env file contains correct MY_PC_IP
- [ ] .env file contains Stasis app name (Health_STS)
- [ ] Asterisk is running: `asterisk -rvvv`
- [ ] Asterisk has ARI enabled
- [ ] Asterisk user 'ai-agent-user' configured
- [ ] ARI credentials correct in .env
- [ ] Firewall allows port 8088 (ARI WebSocket)
- [ ] Firewall allows ports 10000-40000 (RTP)
- [ ] RTP port range doesn't conflict with other services
- [ ] Dialplan routes to Stasis app
- [ ] Python app starts and shows config log
- [ ] WebSocket connection appears in logs
- [ ] Test call completes successfully

---

## 📞 Log Command Reference

```bash
# Real-time Asterisk connection monitoring
tail -f logs/call_events.log | grep "ASTERISK"

# View complete startup sequence
head -200 logs/call_events.log

# Check RTP configuration details
grep "RTP-CONFIG" logs/call_events.log

# View connection flow explanation
grep "CONNECTION-FLOW" logs/call_events.log

# Monitor call lifecycle
grep "\[CALL-" logs/call_events.log

# Search for errors
grep "ERROR\|❌" logs/call_events.log
```

---

## 🚀 Deployment Checklist

**Files Modified:**
- ✅ `main.py` - Added Asterisk configuration check
- ✅ `src/transport/asterisk.py` - Added RTP & connection flow logging

**On Production Server:**

1. Backup current files:
```bash
cp main.py main.py.backup
cp src/transport/asterisk.py src/transport/asterisk.py.backup
```

2. Deploy updated files

3. Create logs directory:
```bash
mkdir -p logs && chmod 755 logs
```

4. Restart application:
```bash
source venv/bin/activate
python main.py
```

5. Verify logs:
```bash
# Should show Asterisk config within first 10 seconds
grep "ASTERISK-CONNECTION" logs/call_events.log
```

---

**Status:** ✅ Ready for production deployment
**Expected Logs on Startup:** 20-30 configuration details lines
**Connection Time:** 2-5 seconds after app starts
