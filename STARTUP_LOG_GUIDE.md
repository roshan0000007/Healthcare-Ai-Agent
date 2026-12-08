# Apollo Healthcare AI Agent - Startup Log Guide

**Complete Reference for Understanding Log Output**

---

## 🚀 When You Run `python main.py`

Here's exactly what you'll see and what it means:

---

## Phase 1: Application Initialization

```
================================================================================
APOLLO HEALTHCARE AI AGENT - INITIALIZATION
================================================================================
```

**What it means:** App is starting up

---

## Phase 2: Environment Validation

```
📋 Checking environment configuration...

  ✅ DB_HOST
  ✅ DB_USER
  ✅ DB_PASSWORD
  ✅ DB_NAME
  ✅ REDIS_HOST
  ✅ REDIS_PORT
  ✅ GROQ_API_KEY
  ✅ SARVAM_API_KEY
```

**What it means:** All required .env variables are present and readable

---

## Phase 3: Database Connection

```
🗄️  Initializing MySQL Database...

  📡 Connection details:
     - Host: localhost
     - Port: 3306
     - User: root
     - Database: apolloAi

✅ Database connection verified
```

**What it means:** MySQL is running and accessible

---

## Phase 4: ChromaDB (Vector Database)

```
🔍 Initializing ChromaDB Vector Database...

✅ ChromaDB collections initialized
```

**What it means:** Vector database for semantic search is ready

---

## Phase 5: Services Initialization

```
🔧 Initializing services...

✅ TTS Service initialized
✅ STT Service initialized
✅ LLM Service (Groq) ready
```

**What it means:**
- **TTS:** Text-to-Speech (Sarvam API) working
- **STT:** Speech-to-Text (Sarvam API) working
- **LLM:** Language Model (Groq API) working

---

## ⭐ Phase 6: Asterisk Configuration Check (NEW!)

This is the critical section showing Asterisk integration:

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
```

**What each part means:**

| Section | Meaning |
|---------|---------|
| **Asterisk Server IP** | Where Asterisk is running |
| **Port 8088** | ARI WebSocket connection point |
| **ARI User/Pass** | Authentication for Asterisk |
| **Stasis App** | Asterisk app that routes calls to Python |
| **Python Server IP** | Where this app is running |
| **RTP Port Range** | Audio can use any port from 10000-40000 |
| **Codec: ULAW** | Audio format (telephony standard) |
| **Sample Rate 8000 Hz** | 8,000 samples per second (CD quality = 44,100) |
| **Bit Rate 64 kbps** | Bandwidth per call |
| **Frame 20ms** | Audio arrives in 20-millisecond chunks |

---

## Phase 7: Health Checks

```
🏥 Running health checks...

  Health Check Results:

    ✅ MySQL: OK
    ⚠️  Redis: ISSUES
    ✅ ChromaDB: OK
    ✅ GROQ: OK
```

**What each means:**
- ✅ **MySQL:** Database working
- ⚠️ **Redis:** Optional (caching/sessions) - app works without it
- ✅ **ChromaDB:** Vector search working
- ✅ **GROQ:** LLM API accessible

---

## Phase 8: Flask Server Configuration

```
================================================================================
🚀 STARTING FLASK SERVER
================================================================================

📡 Server Configuration:
   Host: 0.0.0.0
   Port: 8118
   Debug: False
   Log Level: INFO

📍 API Endpoints:
   - POST /api/call/initiate - Start a call
   - POST /api/call/<call_id>/process - Process call turn
   - POST /api/call/<call_id>/end - End call
   - GET /api/health - Health check

🌐 Visit: http://180.150.251.61:8118

================================================================================

 * Serving Flask app 'src.app'
 * Debug mode: off
 * Running on http://0.0.0.0:8118
```

**What it means:** Flask web server started and ready for API calls

---

## ⭐ Phase 9: Asterisk WebSocket Connection (After ~2-5 seconds)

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

**What it means:**
- ✅ Connected to Asterisk successfully
- ✅ Ready to receive calls
- ✅ Audio configuration verified
- ✅ Call flow sequence documented

---

## 📞 When a Call Arrives

After the logs above, when someone calls:

```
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
```

**What it means:**
- Call received with ANI (caller) and DNID (called number)
- RTP port allocated (15234 in this example)
- Audio bridge created and connected
- Ready to process caller input

---

## 🔴 Troubleshooting: What If Something's Wrong?

### ❌ Database Connection Failed

```
❌ Database connection failed: (1045, "Access denied for user 'root'@'localhost'")
```

**Fix:**
```bash
# Check MySQL password in .env
cat .env | grep DB_PASSWORD

# Verify MySQL is running
systemctl status mysqld

# Test connection manually
mysql -h localhost -u root -p
```

### ❌ Asterisk Configuration Not Shown

```
(No [ASTERISK-CONFIG] logs appear)
```

**Fix:**
```bash
# Check .env has Asterisk settings
cat .env | grep ASTERISK

# Should see:
# ASTERISK_IP=180.150.251.61
# STASIS_APP=Health_STS
# ARI_USER=ai-agent-user
```

### ❌ WebSocket Connection Never Appears

```
(No [ASTERISK-CONNECTION] logs after 10 seconds)
```

**Fix:**
```bash
# Check if Asterisk is running
asterisk -rvvv

# From Asterisk CLI:
# core show config user ai-agent-user
# ari show status

# Check firewall
sudo firewall-cmd --permanent --add-port=8088/tcp
sudo firewall-cmd --reload
```

### ❌ Call Arrives but RTP Port Allocation Fails

```
[CALL-HANDLING] ❌ Failed to allocate RTP port
```

**Fix:**
```bash
# Check RTP ports aren't in use
netstat -tlnp | grep -E "(1[0-3][0-9]{3}|40000)"

# Check firewall
sudo firewall-cmd --permanent --add-port=10000-40000/udp
sudo firewall-cmd --reload

# Check OS resource limits
ulimit -n  # Should be > 65536
```

---

## 📊 Expected Timing

| Phase | Expected Time |
|-------|----------------|
| Environment check | < 1 second |
| Database init | 1-2 seconds |
| ChromaDB init | 1-2 seconds |
| Services init | 2-5 seconds |
| Asterisk config check | < 1 second |
| Health checks | 2-3 seconds |
| Flask startup | < 1 second |
| **Total startup** | **10-15 seconds** |
| WebSocket connect | 2-5 seconds after startup |
| Ready for first call | ~20-25 seconds |

---

## ✅ Success Indicators

App is working correctly when you see:

1. ✅ All environment variables checked
2. ✅ Database connection verified
3. ✅ All services initialized
4. ✅ Asterisk ARI configuration checked and verified
5. ✅ Health checks pass (at least MySQL, ChromaDB, GROQ)
6. ✅ Flask server running on port 8118
7. ✅ WebSocket connection to Asterisk appears within 10 seconds
8. ✅ RTP configuration details logged

---

## 📝 Log Files Location

```
/opt/Healthcare/Healthcare-Ai-Agent/logs/
├── call_events.log          # All call logs
├── call_events.log.1        # Rotated archive
└── ...
```

---

## 🔍 Commands to Verify Everything's Working

```bash
# 1. Check app is running
ps aux | grep main.py

# 2. Check logs show proper startup
tail -50 logs/call_events.log

# 3. Check WebSocket connected
grep "ASTERISK-CONNECTION" logs/call_events.log

# 4. Check RTP configuration logged
grep "RTP-CONFIG" logs/call_events.log

# 5. Test HTTP API
curl http://180.150.251.61:8118/api/health

# 6. Monitor for incoming calls
tail -f logs/call_events.log | grep "CALL-"
```

---

## 🎯 Next Steps

After seeing successful startup logs:

1. **Send test call** to Asterisk
2. **Monitor logs** for call arrival events
3. **Verify RTP** port allocation
4. **Check audio** flows both ways
5. **Monitor** STT/LLM/TTS processing

---

**Status:** ✅ All logging configured and ready
**Expected Log Lines on Startup:** 100-150 lines
**Production Ready:** Yes
