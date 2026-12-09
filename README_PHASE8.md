# Apollo Healthcare AI Agent - Complete Setup & Testing Guide

**Version**: 1.0 (Post Phase 1-8 Fixes)  
**Date**: December 2026  
**Status**: Production Ready

## Table of Contents
1. [Quick Start](#quick-start)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Running the Agent](#running-the-agent)
5. [Testing](#testing)
6. [Troubleshooting](#troubleshooting)
7. [Architecture](#architecture)

## Quick Start

### Prerequisites
- Python 3.11+ (conda env recommended)
- Asterisk with ARI enabled
- MySQL database
- Redis instance
- Groq API key
- Sarvam API key (for STT/TTS)

### 1. Clone & Setup
```bash
cd /opt/Healthcare/Healthcare-Ai-Agent
conda activate apollo  # Or source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env
# Edit .env with your credentials
nano .env
```

### 2. Generate Prompts (Offline)
```bash
python scripts/generate_prompts.py
# Creates: prompts/*.ulaw files and prompts/manifest.json
```

### 3. Start the Agent
```bash
python main.py
# Should output: "[ARI-WS] Connected to Asterisk ARI as app 'Health_STS'"
```

### 4. Test Live Call
```bash
# From another terminal:
python scripts/check_ari.py
# From phone: dial 7971100726
```

## Installation

### System Requirements
- **OS**: CentOS Stream 9 / Ubuntu 22.04 LTS
- **Python**: 3.11 (required, 3.13+ removes audioop)
- **RAM**: 2GB minimum
- **Disk**: 5GB minimum

### Step 1: Python Environment Setup
```bash
# Using conda (recommended)
conda create -n apollo python=3.11
conda activate apollo

# Or using venv
python3.11 -m venv venv
source venv/bin/activate
```

### Step 2: Install Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt --no-cache-dir

# Verify critical packages
python -c "import aiohttp, redis.asyncio, groq; print('✅ OK')"
```

### Step 3: Verify Audio Module
```bash
python -c "from src.audio.converter import wav_to_ulaw_8k; print('✅ Audio module OK')"
```

## Configuration

### 1. Create .env File
```bash
cp .env.example .env
nano .env
```

### Critical Settings (must configure)
```
# Asterisk
ASTERISK_IP=your.asterisk.server
MY_PC_IP=your.python.server
ARI_USER=asterisk
ARI_PASS=your_ari_password

# APIs
GROQ_API_KEY=gsk_...
SARVAM_API_KEY=...

# Database
DB_HOST=localhost
DB_USER=apollo_user
DB_PASSWORD=secure_password

# Redis
REDIS_HOST=localhost
```

### 2. Asterisk Dialplan Setup
```bash
# Edit /etc/asterisk/extensions.conf
sudo nano /etc/asterisk/extensions.conf
```

Add to `[teststs-ai]` context:
```
exten => 7971100726,1,Stasis(Health_STS,${EXTEN})
```

Reload:
```bash
asterisk -rx "dialplan reload"
```

### 3. Test Configuration
```bash
# Verify all settings are loaded
python scripts/check_ari.py
```

## Running the Agent

### Start Main Service
```bash
python main.py
```

**Expected output**:
```
[ARI-CONFIG] ✓ ARI_URL: http://localhost:8088
[ARI] ✅ HTTP Session initialized
[ARI-WS] ✅ Connected to Asterisk ARI as app 'Health_STS'
[ASTERISK-CONNECTION] Ready to receive calls
```

### Start with Logging to File
```bash
python main.py > apollo_$(date +%Y%m%d_%H%M%S).log 2>&1 &
```

### Keep Service Running (systemd)
Create `/etc/systemd/system/apollo-ai.service`:

```ini
[Unit]
Description=Apollo Healthcare AI Agent
After=network.target mysql.service redis-server.service

[Service]
Type=simple
User=apollo
WorkingDirectory=/opt/Healthcare/Healthcare-Ai-Agent
Environment="PATH=/opt/Healthcare/Healthcare-Ai-Agent/venv/bin"
ExecStart=/opt/Healthcare/Healthcare-Ai-Agent/venv/bin/python main.py
Restart=on-failure
RestartSec=10
StandardOutput=append:/var/log/apollo-ai/app.log
StandardError=append:/var/log/apollo-ai/error.log

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable apollo-ai
sudo systemctl start apollo-ai
sudo systemctl status apollo-ai
```

## Testing

### 1. Pre-Test: Verify Setup
```bash
python scripts/check_ari.py
```

Expected output:
```
✅ ARI authenticated successfully
✅ Stasis app 'Health_STS' is registered and listening
```

### 2. Live Call Test
Follow the detailed checklist in `docs/CALL_TEST.md`:

```bash
# Terminal 1: Monitor Asterisk
asterisk -rvvv

# Terminal 2: Monitor Python
python main.py

# Terminal 3: Make test call
# From phone: dial 7971100726
```

**Success criteria**:
- Call connects within 2s
- Language prompt plays (English, Hindi, Bengali options)
- DTMF digit selects language
- Greeting plays in chosen language
- Agent responds to speaker input
- Call ends cleanly
- Port is released to pool

### 3. Unit Tests
```bash
pytest tests/ -v --cov=src
```

### 4. Audio Conversion Test
```bash
python -c "
from src.audio.converter import wav_to_ulaw_8k, duration_seconds

# Test with real WAV file
with open('prompts/language_selection.ulaw', 'rb') as f:
    ulaw_data = f.read()
    
print(f'Duration: {duration_seconds(ulaw_data):.1f}s')
print(f'✅ Audio processing OK')
"
```

## Troubleshooting

### "Connection refused" on startup
```bash
# Check Asterisk is running
ps aux | grep asterisk

# Check ARI endpoint is accessible
curl -u asterisk:password http://ASTERISK_IP:8088/ari/asterisk/info
```

### "Health_STS not registered"
```bash
# Verify Python process
ps aux | grep main.py

# Check Asterisk logs
asterisk -rx "core show verbose 3"

# Verify dialplan
asterisk -rx "dialplan show teststs-ai | grep 797"
```

### "Port unavailable" errors
```bash
# Check for port leaks
netstat -ulnp | grep python
# Should show decreasing port count as calls end

# Release stuck ports
kill -9 $(pgrep -f main.py)
# Then restart
python main.py
```

### Audio plays too fast/slow
```bash
# Verify audio converter
python scripts/check_ari.py

# Check TTS output sample rate
# Should be 16kHz (converted to 8kHz by wav_to_ulaw_8k)
```

### Database connection fails
```bash
# Check MySQL is running
systemctl status mysql

# Verify credentials
mysql -h DB_HOST -u DB_USER -p DB_PASSWORD -e "SELECT 1"

# Check .env encoding
file .env
```

### Redis connection fails
```bash
# Check Redis is running
redis-cli ping
# Should return: PONG

# Verify credentials in .env
redis-cli -h REDIS_HOST AUTH REDIS_PASSWORD
```

## Architecture

### Call Flow
```
1. Caller dials 7971100726
   ↓
2. Asterisk routes to Stasis(Health_STS)
   ↓
3. Python receives StasisStart event
   ↓
4. Create:
   - Call session (Redis)
   - Media session (RTP socket)
   - Bridge (Asterisk)
   - ExternalMedia channel (Asterisk)
   ↓
5. Play language selection prompt (pre-cached)
   ↓
6. Wait for DTMF digit (1=EN, 2=HI, 3=BN)
   ↓
7. Play greeting in selected language
   ↓
8. Transcribe caller speech (Sarvam STT)
   ↓
9. Generate response (Groq LLM)
   ↓
10. Synthesize response audio (Sarvam TTS)
    ↓
11. Stream response via RTP
    ↓
12. Repeat steps 8-11 until hangup
    ↓
13. StasisEnd event
    ↓
14. Cleanup:
    - Release RTP port
    - Delete session
    - Close bridge
    - Save call record
```

### Key Components
- **asterisk.py**: ARI REST API client
- **audio/converter.py**: WAV → µ-law 8kHz converter
- **media_service.py**: RTP socket management
- **ari_event_handler.py**: Call orchestration
- **call_handler.py**: Session lifecycle
- **redis/**: Session storage

### Ports & Services
- **8088**: Asterisk ARI (HTTP + WebSocket)
- **10000-20000**: RTP audio (UDP)
- **3306**: MySQL
- **6379**: Redis
- **8118**: Flask API (optional)

## Deployment Checklist

Before deploying to production:

- [ ] Configure all .env values (copy from .env.example)
- [ ] Run `python scripts/generate_prompts.py` for audio prompts
- [ ] Run `python scripts/check_ari.py` - all checks pass
- [ ] Execute live call test from `docs/CALL_TEST.md`
- [ ] Verify port cleanup (run 10 test calls, check port count)
- [ ] Review logs for any errors
- [ ] Setup systemd service for auto-start
- [ ] Configure monitoring/alerting
- [ ] Backup database before first production use

## Support & References

- **Asterisk ARI Docs**: https://wiki.asterisk.org/wiki/display/AST/Asterisk+REST+Interface
- **Groq API**: https://console.groq.com/docs/
- **Sarvam API**: https://www.sarvam.ai/
- **Redis Docs**: https://redis.io/docs/
- **SQLAlchemy**: https://docs.sqlalchemy.org/

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | Dec 2026 | Initial production release (Phases 1-8 complete) |

---

**Last Updated**: December 9, 2026  
**Maintained by**: Apollo Healthcare Team
