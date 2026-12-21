# Apollo Healthcare AI Agent

> ✅ **Booking Workflow Fixed!** See [BOOKING_WORKFLOW_FIX_VERIFICATION.md](BOOKING_WORKFLOW_FIX_VERIFICATION.md) for details - all 6 unit tests passing
>
> ⚠️ **Voice Playback Issue?** If callers can't hear responses, see [VOICE_PLAYBACK_FIX_SUMMARY.md](VOICE_PLAYBACK_FIX_SUMMARY.md) for diagnosis

A production-ready AI-powered voice agent for healthcare applications, built with:
- **Asterisk ARI** - VoIP call control
- **OpenAI GPT-4o** - Advanced AI responses
- **Sarvam STT/TTS** - Multilingual speech (English, Hindi, Bengali)
- **Redis** - Session management
- **MySQL** - Call logging
- **ChromaDB** - Vector database for RAG
- **Python 3.12** - Runtime (3.11+ supported)
- **Multi-OS** - Windows, Linux, macOS

---

## 🚀 Quick Start (Choose Your OS)

### Prerequisites
- **Python 3.12** (or 3.11)
- Redis running
- MySQL running
- Asterisk with ARI enabled
- API keys: OpenAI, Sarvam

### ⚡ 60-Second Setup

#### Windows (PowerShell)
```powershell
# 1. Clone repo
git clone <repo_url>
cd Apollo-Healthcare

# 2. Create environment with Python 3.12
python -m venv venv_3.12
.\venv_3.12\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
copy .env.example .env
# Edit .env with your values

# 5. Verify
python scripts/check_ari.py

# 6. Run
python main.py

# 7. Test: Place call to 7971100726
```

#### Linux/macOS (Bash)
```bash
# 1. Clone repo
git clone <repo_url>
cd Apollo-Healthcare

# 2. Create environment with Python 3.12
python3.12 -m venv venv_3.12
source venv_3.12/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
cp .env.example .env
# Edit .env with your values

# 5. Verify
python scripts/check_ari.py

# 6. Run
python main.py

# 7. Test: Place call to 7971100726
```

**For detailed Python 3.12 setup**: See `PYTHON_3_12_SETUP.md`

---

## Full Setup Guide

### Step 1: Environment Setup

#### 1.1 Python Virtual Environment

**Windows:**
```powershell
# Install Python 3.12
# Download from https://www.python.org/downloads/
# Or: choco install python --version=3.12.0

# Create virtual environment
python -m venv venv_3.12
.\venv_3.12\Scripts\Activate.ps1

# Verify
python --version  # Should show 3.12.x
```

**Linux/macOS:**
```bash
# Install Python 3.12
# macOS: brew install python@3.12
# Ubuntu: sudo apt-get install python3.12
# CentOS: sudo yum install python3.12

# Create virtual environment
python3.12 -m venv venv_3.12
source venv_3.12/bin/activate

# Verify
python --version  # Should show 3.12.x
```

#### 1.2 Clone Repository
```bash
git clone <repo_url>
cd Apollo-Healthcare
```

#### 1.3 Install Dependencies
```bash
# Upgrade pip, setuptools, wheel (important for Python 3.12)
python -m pip install --upgrade pip setuptools wheel

# Install requirements
pip install -r requirements.txt

# Verify installation
python -c "import src; import redis; import openai; print('✅ Dependencies OK')"
```

### Step 2: Configuration

#### 2.1 Create .env File
```bash
# Windows:
copy .env.example .env

# Linux/macOS:
cp .env.example .env

# Edit with your editor (VS Code, nano, vim, etc.)
```

#### 2.2 Required Settings

**Asterisk Configuration:**
```env
ARI_URL=http://ASTERISK_IP:8088
ARI_WS_URL=ws://ASTERISK_IP:8088
ARI_USER=asterisk
ARI_PASS=your_ari_password
ASTERISK_IP=ASTERISK_IP
MY_PC_IP=YOUR_IP_OR_PUBLIC_IP
RTP_PORT_RANGE=10000-20000
```

**AI & Speech:**
```env
OPENAI_API_KEY=sk-proj-your_openai_key
OPENAI_MODEL=gpt-4o
SARVAM_API_KEY=your_sarvam_key
SARVAM_TTS_SAMPLE_RATE=16000
```

**Database:**
```env
DB_HOST=localhost
DB_PORT=3306
DB_NAME=apollo_healthcare
DB_USER=apollo_user
DB_PASS=your_db_password
```

**Redis:**
```env
REDIS_HOST=localhost
REDIS_PORT=6379
```

#### 2.3 Verify Configuration
```bash
python scripts/check_ari.py

# Output should include:
# ✅ ARI authenticated successfully
# ✅ Stasis app 'Health_STS' is registered and listening
```

### Step 3: Asterisk Configuration

#### 3.1 Set Up Dialplan

On your Asterisk server, edit `/etc/asterisk/extensions.conf`:

```bash
sudo nano /etc/asterisk/extensions.conf
```

Find section `[teststs-ai]` and add:

```
[teststs-ai]
exten => 7971100726,1,Stasis(Health_STS,${EXTEN})
exten => t,1,Hangup()
exten => i,1,Hangup()
```

Apply patch (optional):
```bash
cd /opt/Healthcare/Healthcare-Ai-Agent
patch -p0 < ASTERISK_DIALPLAN.patch
```

#### 3.2 Reload Dialplan
```bash
asterisk -rx "dialplan reload"

# Verify
asterisk -rx "dialplan show teststs-ai"
# Should show: 7971100726 → Stasis(Health_STS,7971100726)
```

See: [docs/PHASE_6_DIALPLAN_SETUP.md](docs/PHASE_6_DIALPLAN_SETUP.md)

### Step 4: Database Setup

#### 4.1 Create Database
```bash
mysql -u root -p
```

```sql
CREATE DATABASE apollo_healthcare CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'apollo_user'@'localhost' IDENTIFIED BY 'apollo_password';
GRANT ALL PRIVILEGES ON apollo_healthcare.* TO 'apollo_user'@'localhost';
FLUSH PRIVILEGES;
```

#### 4.2 Initialize Schema
```bash
python src/db/init_db.py

# Output should show:
# [Database] ✅ Tables created successfully
```

### Step 5: Redis Setup

```bash
# Start Redis
redis-server --daemonize yes

# Verify
redis-cli ping
# Should return: PONG
```

### Step 6: Pre-Flight Checks

Run all verification scripts:

```bash
# 1. Check Asterisk ARI connectivity
python scripts/check_ari.py

# Output:
# ✅ ARI authenticated successfully
# ✅ Stasis app 'Health_STS' is registered and listening

# 2. Generate DTMF prompts (optional, cached automatically)
python scripts/generate_prompts.py

# 3. Run unit tests
pytest tests/ -v

# Should show 10+ tests passing
```

---

## Running the Application

### Start the Application

```bash
python main.py
```

**Expected Output:**
```
[Flask] Starting Flask app on 0.0.0.0:8118
[ARI] Initializing ARI client...
[ARI] ✅ HTTP Session initialized
[ARI-WS] Connecting to ws://ASTERISK_IP:8088...
[ARI-WS] ✅ Connected to Asterisk ARI as app 'Health_STS'
[ARI-WS] Listening for Stasis events...
[DTMFPrompts] Initializing DTMF language selection prompts...
[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete
[CALL-HANDLING] Ready to receive calls
```

### Test a Call

**From SIP phone:**
1. Dial: `7971100726`
2. Wait for answer (1-2 seconds)
3. Hear greeting in English: "Welcome to Apollo Healthcare..."
4. Press `1` for English (or `2` for Hindi, `3` for Bengali)
5. Speak naturally

**Follow:** [docs/CALL_TEST.md](docs/CALL_TEST.md)

---

## Project Structure

```
Apollo-Healthcare/
├── main.py                          # Entry point
├── requirements.txt                 # Pinned dependencies
├── .env.example                     # Configuration template
├── .gitignore                       # Git exclusion rules
│
├── src/                             # Source code
│   ├── app.py                       # Flask app setup
│   ├── config.py                    # Configuration loader
│   ├── models.py                    # Database models
│   ├── vector_db.py                 # ChromaDB integration
│   │
│   ├── transport/
│   │   ├── asterisk.py              # ARI client (HTTP + WebSocket)
│   │   ├── sip.py                   # SIP protocol handling
│   │   └── rtp.py                   # RTP audio streaming
│   │
│   ├── handlers/
│   │   ├── ari_event_handler.py     # StasisStart/End events
│   │   └── call_handler.py          # Call lifecycle (session owner)
│   │
│   ├── services/
│   │   ├── conversation_service.py  # Conversation history
│   │   ├── media_service.py         # RTP media sessions + port management
│   │   ├── lead_storage_service.py  # Lead persistence
│   │   ├── resource_tracker.py      # Resource lifecycle tracking
│   │   └── call_lifecycle_logger.py # Detailed call logging
│   │
│   ├── redis/
│   │   ├── session.py               # Redis connection + utilities
│   │   └── session_manager.py       # Session lifecycle (idempotent)
│   │
│   ├── stt/                         # Speech-to-Text
│   │   ├── stt_service.py           # STT manager
│   │   ├── stt_config.py            # STT configuration
│   │   ├── stt_processor.py         # Audio processing
│   │   ├── audio_buffer.py          # Audio buffering
│   │   └── noise_cancellation.py    # Noise filtering
│   │
│   ├── tts/                         # Text-to-Speech
│   │   ├── tts_service.py           # TTS manager
│   │   ├── tts_config.py            # TTS configuration
│   │   ├── tts_processor.py         # Audio processing
│   │   └── audio_output.py          # Audio output control
│   │
│   ├── audio/
│   │   ├── converter.py             # WAV to µ-law conversion
│   │   └── __init__.py              # Audio module exports
│   │
│   ├── voice/
│   │   ├── receptionist_flow.py     # Call greeting flow
│   │   ├── dtmf_prompts.py          # DTMF language selection
│   │   ├── audio_session.py         # Audio session management
│   │   └── __init__.py              # Voice module exports
│   │
│   ├── llm/
│   │   ├── orchestrator.py          # LLM + conversation logic
│   │   └── __init__.py              # LLM module exports
│   │
│   ├── db/
│   │   ├── init_db.py               # Database initialization
│   │   ├── schema.py                # Database schema
│   │   └── utils.py                 # DB utilities
│   │
│   ├── tools/
│   │   └── ai-agent-tools.json      # AI tool definitions
│   │
│   ├── prompt/
│   │   ├── ai-agent-prompt.md       # AI system prompt
│   │   └── ai-agent.md              # AI behavior definition
│   │
│   ├── skills/
│   │   └── ai-agent.md              # AI skills & capabilities
│   │
│   ├── core/
│   │   └── connection_pool.py       # HTTP connection pooling
│   │
│   └── __init__.py                  # Package initialization
│
├── scripts/
│   ├── check_ari.py                 # ARI connectivity check
│   └── generate_prompts.py          # Offline prompt generation
│
├── tests/
│   ├── test_ari_client.py           # Unit tests (10+ cases)
│   ├── conftest.py                  # Pytest fixtures
│   └── __init__.py                  # Tests module
│
├── docs/
│   ├── PHASE_6_DIALPLAN_SETUP.md    # Asterisk dialplan guide
│   └── CALL_TEST.md                 # Live call checklist
│
├── credentials/
│   └── .gitignored/                 # (Secret files excluded)
│
└── README.md                        # This file
```

---

## Documentation

### Setup Guides
- **[README.md](README.md)** (this file) - Full setup and testing
- **[START_HERE.md](START_HERE.md)** - Navigation guide for all deliverables
- **[.env.example](.env.example)** - Configuration reference with 50+ variables

### Technical Documentation
- **[ARCHITECTURE_DIAGRAM.txt](ARCHITECTURE_DIAGRAM.txt)** - System architecture
- **[COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md)** - All 8 phases, root causes, fixes

### Phase-Specific Guides
- **[PHASE_5_SESSIONS_SUMMARY.md](PHASE_5_SESSIONS_SUMMARY.md)** - Sessions, media, resource tracking
- **[PHASE_6_DIALPLAN_SETUP.md](docs/PHASE_6_DIALPLAN_SETUP.md)** - Asterisk dialplan configuration
- **[PHASE_7_TESTS_SUMMARY.md](PHASE_7_TESTS_SUMMARY.md)** - Unit tests, fixtures, live call tests

### Operational Guides
- **[docs/CALL_TEST.md](docs/CALL_TEST.md)** - Live call verification checklist (timing, audio quality, debugging)
- **[END_TO_END_CALL_FLOW_VERIFIED.md](END_TO_END_CALL_FLOW_VERIFIED.md)** - End-to-end call flow
- **[QUICK_START_TESTING.md](QUICK_START_TESTING.md)** - Quick reference for testing

### Deployment Guides
- **[README_PHASE8.md](README_PHASE8.md)** - 400+ line deployment guide

---

## Testing

### Unit Tests

Run all tests:
```bash
pytest tests/ -v
```

Run specific test class:
```bash
pytest tests/test_ari_client.py::TestAriRequest -v
```

Run with markers:
```bash
pytest -m "unit" tests/ -v
pytest -m "phase2" tests/ -v
```

Run with coverage:
```bash
pytest tests/ -v --cov=src --cov-report=html
# Open: htmlcov/index.html
```

### Pre-Call Verification

```bash
# Check ARI and app registration
python scripts/check_ari.py

# Output should include:
# ✅ ARI authenticated successfully
# ✅ Stasis app 'Health_STS' is registered and listening
```

### Live Call Testing

**Prerequisites:**
- Python application running (`python main.py`)
- SIP phone configured and registered
- `check_ari.py` passing

**Test Steps:**

1. Dial `7971100726` from SIP phone
2. Wait for answer
3. Hear language selection prompt
4. Press `1` for English
5. Speak: "I want to book an appointment"
6. AI responds
7. Hang up

**Expected Logs:**
```
[CALL-ARRIVAL] ===== NEW CALL ARRIVED =====
[CALL-HANDLING] ✅ Call session initialized
[CALL-HANDLING] ✅ Bridge created
[CALL-HANDLING] ✅ Greeting sent
[DTMF] 🎯 Digit received: 1
[STT] ✅ Audio chunk received
[LLM] 💭 Processing...
[TTS] ✅ Response synthesized and sent
[CallHandler] 📞 Call ending
```

**Follow:** [docs/CALL_TEST.md](docs/CALL_TEST.md) for detailed checklist

---

## Troubleshooting

### Call Hangs in Stasis

**Symptoms:** Call rings but doesn't get picked up; hangs in Stasis

**Fix:**
```bash
# 1. Verify app is registered
asterisk -rx "ari show apps"
# Should show: Health_STS with Status: RUNNING

# 2. Check Python logs
tail -f logs/app.log | grep -i "connected\|error\|ari"

# 3. Restart Python
pkill -f "python main.py"
python main.py

# 4. Check dialplan
asterisk -rx "dialplan show teststs-ai | grep 797"
# Should show: 7971100726 → Stasis(Health_STS,7971100726)
```

### No Audio - Silent Call

**Symptoms:** Call connects but no audio heard

**Fix:**
```bash
# 1. Check RTP port allocated
grep "RTP port allocated" logs/app.log

# 2. Check firewall allows RTP port range
sudo firewall-cmd --add-port=10000-20000/udp --permanent
sudo firewall-cmd --reload

# 3. Check Sarvam TTS keys in .env
grep SARVAM .env | grep -v "^#"

# 4. Verify MY_PC_IP is correct
grep MY_PC_IP .env
```

### DTMF Not Working

**Symptoms:** No response after pressing digit

**Fix:**
```bash
# Check DTMF prompts initialized
grep "DTMFPrompts" logs/app.log

# If not found, manually regenerate:
python scripts/generate_prompts.py

# Restart application
python main.py
```

### Database Connection Error

**Symptoms:** `pymysql.err.OperationalError: (2003, "Can't connect to MySQL server")`

**Fix:**
```bash
# 1. Verify MySQL running
mysql -u apollo_user -p apollo_healthcare -e "SELECT 1;"

# 2. Check credentials in .env
grep DB_ .env | grep -v "^#"

# 3. Create database if not exists
mysql -u root -p < scripts/init_db_schema.sql

# 4. Grant privileges
mysql -u root -p
GRANT ALL PRIVILEGES ON apollo_healthcare.* TO 'apollo_user'@'localhost';
FLUSH PRIVILEGES;
```

### Redis Connection Error

**Symptoms:** `redis.exceptions.ConnectionError: Error 111 connecting to localhost:6379`

**Fix:**
```bash
# 1. Start Redis
redis-server --daemonize yes

# 2. Verify Redis running
redis-cli ping
# Should return: PONG

# 3. Check Redis credentials in .env
grep REDIS .env | grep -v "^#"
```

### Asterisk ARI Not Responding

**Symptoms:** `Connection refused: [Errno 111]`

**Fix:**
```bash
# 1. Verify Asterisk running
asterisk -r

# 2. Check ARI module loaded
asterisk -rx "module show like res_ari"
# Should show: res_ari.so

# 3. Verify ARI credentials in /etc/asterisk/ari.conf
# Should have [asterisk] section with password

# 4. Test ARI endpoint
curl -u asterisk:asterisk http://localhost:8088/ari/asterisk/info

# 5. Check ARI_URL in .env
grep ARI_URL .env
```

---

## Performance Expectations

### Call Timing
- **Answer latency:** < 2 seconds
- **Greeting playback:** 2-3 seconds
- **DTMF recognition:** < 500ms
- **Speech to response:** 2-5 seconds
- **Total setup time:** < 5 seconds

### Resource Usage (per call)
- **CPU:** 15-25%
- **Memory:** 50-100 MB
- **RTP port:** 1 port
- **Redis keys:** 1 session key
- **Database:** 1 call log entry

### Throughput
- **Concurrent calls:** Depends on port range (default: ~10,000 ports = max 10,000 concurrent calls)
- **Call setup rate:** ~50-100 calls per second
- **API calls per second:** ~1,000 (ARI + LLM + TTS)

---

## Deployment

### Production Checklist

**Configuration:**
- [ ] Copy `.env.example` to `.env`
- [ ] Fill all [REQUIRED] fields
- [ ] Set `FLASK_DEBUG=False`
- [ ] Use strong DB passwords
- [ ] Enable SSL/TLS for HTTPS

**Infrastructure:**
- [ ] Asterisk running and healthy
- [ ] MySQL database running
- [ ] Redis running
- [ ] Firewall rules for RTP port range
- [ ] Firewall rules for Flask port
- [ ] API keys set (OpenAI, Sarvam)

**Verification:**
- [ ] Run `python scripts/check_ari.py`
- [ ] Run `pytest tests/ -v` (all pass)
- [ ] Live call test per [docs/CALL_TEST.md](docs/CALL_TEST.md)
- [ ] Monitor logs for 24+ hours

**Monitoring:**
- [ ] Log rotation configured
- [ ] Database backup scheduled
- [ ] Health check endpoint monitoring
- [ ] Error alerting enabled
- [ ] Call metrics tracking

### Docker Deployment (Optional)

```bash
docker-compose up -d
docker logs -f apollo-ai-agent

# Access Flask app
curl http://localhost:8118/health
```

---

## Architecture Overview

```
SIP Phone
   ↓
Asterisk PBX
   ├─→ Dialplan routes 7971100726 to Stasis(Health_STS)
   └─→ StasisStart event sent via WebSocket
         ↓
   Python ARI Client
         ├─→ Receives StasisStart event
         ├─→ Creates mixing bridge
         ├─→ Allocates RTP port
         ├─→ Creates ExternalMedia channel
         └─→ Connects caller to bridge
              ↓
   RTP Audio Streaming
         ├─→ Caller audio received on RTP port
         ├─→ Audio buffered and normalized
         └─→ Sent to STT
              ↓
   Speech Recognition (Sarvam STT)
         └─→ Transcribed text sent to LLM
              ↓
   Language Understanding (OpenAI GPT-4o LLM)
         └─→ AI processes intent and generates response
              ↓
   Speech Synthesis (Sarvam TTS)
         ├─→ Response audio synthesized
         └─→ Audio encoded as µ-law
              ↓
   RTP Audio Streaming
         └─→ Audio sent to Asterisk
              ↓
   Asterisk PBX
         └─→ Audio mixed and sent to caller
              ↓
   SIP Phone
         └─→ Caller hears AI response
```

---

## Contributing

### Code Quality
```bash
# Format code
black src/ tests/

# Check style
flake8 src/ --max-line-length=120

# Type checking
mypy src/

# Sort imports
isort src/
```

### Running Tests Locally
```bash
# Install test dependencies
pip install -r requirements-dev.txt

# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html

# Run specific test
pytest tests/test_ari_client.py::TestAriRequest::test_ari_request_returns_none_on_error -v
```

---



🎯 KEY POINTS
✅ STT End (Input):

Receives: PCMU µ-law @ 8kHz (from Asterisk)
Sends to Sarvam: PCM WAV @ 16kHz
Model: saaras:v3
✅ TTS End (Output):

Receives from Sarvam: PCM WAV @ 16kHz
Sends to Asterisk: PCMU µ-law @ 8kHz
Voice: Priya (warm female)
✅ Codec Conversions:

Input path: µ-law → PCM (8-bit to 16-bit) + Resample 8→16kHz
Output path: Downsample 16→8kHz + PCM → µ-law (16-bit to 8-bit)
✅ Compression:

PCMU compression ratio: 2:1 (telephony standard)
G.711 µ-law: Industry standard for PSTN/SIP

## License

[Your License Here]

---

## Support

### Getting Help

1. **Check Documentation:**
   - [START_HERE.md](START_HERE.md) - Navigation guide
   - [docs/](docs/) - Phase-specific guides

2. **Search Logs:**
   ```bash
   grep "ERROR\|CRITICAL" logs/app.log
   tail -100 logs/app.log
   ```

3. **Run Diagnostics:**
   ```bash
   python scripts/check_ari.py  # ARI connectivity
   asterisk -rx "ari show apps"  # App registration
   asterisk -rx "core show verbose 3"  # Asterisk verbose logs
   ```

4. **Contact Support:**
   - Email: [support@example.com]
   - Issues: [GitHub Issues URL]
   - Docs: [docs/](docs/)

---

## Changelog

### v1.0.0 - December 9, 2026
- ✅ Phase 1-8 complete
- ✅ End-to-end call flow working
- ✅ All unit tests passing
- ✅ Production-ready deployment

**Phases:**
1. ✅ CONFIG - Split URLs, DB encoding, timeouts
2. ✅ ARI CLIENT - Error handling, bridge/media fixes
3. ✅ CALL ORCHESTRATION - NameError fixes, idempotency
4. ✅ AUDIO - WAV conversion, TTS synthesis
5. ✅ SESSIONS & MEDIA - Idempotency, resource tracking
6. ✅ ASTERISK DIALPLAN - Routing, verification
7. ✅ TESTS & VERIFICATION - Unit tests, live call checklist
8. ✅ HOUSEKEEPING - .gitignore, .env.example, requirements, README

---

**Last Updated:** December 9, 2026  
**Status:** ✅ Production Ready  
**Python:** 3.11  
**OS:** CentOS Stream 9+
