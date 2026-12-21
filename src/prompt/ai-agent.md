# AI Agent Integration Guide - Apollo Healthcare

---
inclusion: auto
name: AI Agent Config
description: Configuration and steering for AI Agent healthcare appointment booking backend integration with Kiro
---

## Overview

This steering file configures Kiro IDE integration for the AI Agent backend. It enables seamless multi-tenant, multilingual healthcare appointment booking conversations through a unified agent interface powered by OpenAI GPT-4o and Sarvam speech services.

## Quick Start for Kiro Users

### 1. Activate in Kiro

In `src/prompt/` or by command palette:
```
/disclose_context ai-agent
```

### 2. Available Commands

```kiro
# Start a healthcare appointment booking flow
/agent ai-agent {
  - initiate call with tenant DID
  - process turns until booking ready
  - confirm and create booking
}

# Get test information
/tool get_test {test_id: 1}

# Create a booking
/tool create_booking {
  tenant_id: 1,
  call_id: "...",
  test_ids: [1, 2],
  mode: "home",
  ...
}

# List available tenants
/tool list_tenants
```

### Configuration Files

```
src/
├── skills/
│   └── ai-agent.md                  # Skill capabilities
├── tools/
│   └── ai-agent-tools.json          # Tool definitions
└── prompt/
    └── ai-agent-prompt.md           # System prompt
```

## Backend Setup

### Installation (5 minutes)

1. **Clone/navigate to project**:
   ```bash
   cd d:\Apollo Healthcare
   ```

2. **Install Python**:
   ```bash
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3. **Configure .env**:
   ```bash
   # Edit .env with your credentials
   OPENAI_API_KEY=your_key_from_https://platform.openai.com
   SARVAM_API_KEY=your_sarvam_api_key
   MYSQL_PASSWORD=Seatech@123
   ```

4. **Initialize Database**:
   ```bash
   python seed_data.py
   ```

5. **Start Backend**:
   ```bash
   python main.py
   # Backend runs on http://0.0.0.0:8118
   ```

### Environment Variables

```ini
# Application
APP_NAME=AI Agent
APP_HOST=0.0.0.0
APP_PORT=8118
LOG_LEVEL=INFO

# Database (Required)
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=Seatech@123
DB_NAME=apolloAi

# LLM (Required)
LLM_PROVIDER=openai
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4o

# Speech Services (Required)
TTS_PROVIDER=sarvam
SARVAM_API_KEY=your_sarvam_api_key
SARVAM_STT_MODEL=saaras:v3
SARVAM_TTS_MODEL=bulbul:v3

# VoIP (Asterisk)
ASTERISK_IP=180.150.251.61
ARI_USER=ai-agent-user
ARI_PASS=ai_secure_password

# Server
PORT=8118
NODE_ENV=production
```

## Kiro Agent Configuration

Add to `.kiro/agents/ai-agent.json`:

```json
{
  "name": "ai-agent",
  "description": "AI Agent for multi-tenant, multilingual healthcare appointment booking",
  "skills": ["ai-agent"],
  "tools": ["ai-agent-tools"],
  "prompt": "ai-agent-prompt.md",
  "settings": {
    "baseUrl": "http://0.0.0.0:8118/api",
    "timeout": 30,
    "retryAttempts": 3,
    "cacheEnabled": true,
    "cacheTTL": 300,
    "languages": ["en", "hi", "bn"],
    "maxActiveCalls": 200,
    "threadPoolSize": 250,
    "tenants": [
      {
        "id": 1,
        "name": "Apollo",
        "did": "1800-123-4567"
      },
      {
        "id": 2,
        "name": "Suraksha",
        "did": "1800-567-8901"
      }
    ]
  }
}
```

## Common Workflows

### Workflow 1: Simple Appointment Booking

```kiro
// Start call for Apollo
1. initiate_call {did: "1800-123-4567"}
   → Returns call_id

// Caller: "I want to book an appointment"
2. process_turn {call_id: "...", text: "...", language: "en"}
   → Response: "Which service would you like?"

// Caller: "Blood test"
3. process_turn {call_id: "...", text: "Blood test", language: "en"}
   → Response: "Which test? CBC costs ₹350. Home or center?"

// Caller: "Home please"
4. process_turn {call_id: "...", text: "Home", language: "en"}
   → Response: "What's your address?"

// ... continue through 9-step workflow ...

// End call
5. end_call {call_id: "..."}
   → Returns booking_ref
```

### Workflow 2: Package Inquiry

```kiro
// Start call
1. initiate_call {did: "1800-123-4567"}

// Caller: "What packages do you have?"
2. process_turn {text: "What packages do you have?"}
   → Response with package list

// Get package details
3. get_package {package_id: 1}
   → Returns full package info

// Continue with booking if interested
```

### Workflow 3: Multilingual Call (Hindi)

```kiro
// Start call in Hindi
1. initiate_call {did: "1800-123-4567", language: "hi"}
   → Greeting in Hindi

// Caller: "मुझे थायराइड टेस्ट करवाना है"
2. process_turn {text: "मुझे थायराइड टेस्ट करवाना है", language: "hi"}
   → Response in Hindi

// Language is locked after 2 turns
// Can still switch if explicitly requested
```

## Tool Reference

### Call Management

#### `initiate_call`
Starts a new blood test booking call.

**Input**:
```json
{
  "did": "1800-123-4567",
  "language": "en"
}
```

**Output**:
```json
{
  "call_id": "uuid-123...",
  "tenant_id": 1,
  "tenant_name": "Apollo",
  "greeting": "Welcome to Apollo Diagnostics..."
}
```

#### `process_turn`
Process caller input and get response.

**Input**:
```json
{
  "call_id": "uuid-123...",
  "text": "I want thyroid test",
  "language": "en"
}
```

**Output**:
```json
{
  "response": "Thyroid profile includes TSH, T3...",
  "turn_number": 1,
  "language": "en"
}
```

#### `end_call`
End call and save records.

**Input**:
```json
{
  "call_id": "uuid-123..."
}
```

**Output**:
```json
{
  "status": "completed",
  "call_id": "uuid-123...",
  "duration_seconds": 180
}
```

### Booking

#### `create_booking`
Create blood test booking.

**Input**:
```json
{
  "tenant_id": 1,
  "call_id": "uuid-123...",
  "test_ids": [1, 2],
  "mode": "home",
  "address": "123 Main St",
  "pin": "400001",
  "slot_id": 5
}
```

**Output**:
```json
{
  "success": true,
  "booking_ref": "BK20240115120000",
  "booking_id": 42
}
```

#### `get_booking`
Get booking status.

**Input**:
```json
{
  "booking_id": 42
}
```

**Output**:
```json
{
  "booking_ref": "BK20240115120000",
  "status": "confirmed",
  "total": 1050.50,
  "items": [...]
}
```

### Tests & Packages

#### `list_tests`
List all tests for tenant.

**Output**: Array of test objects with id, code, name, price

#### `get_test`
Get test details.

**Output**: Full test info with multilingual names, prep instructions, etc.

#### `list_packages`
List packages for tenant.

**Output**: Array of package objects

#### `get_package`
Get package details.

**Output**: Full package info with descriptions and inclusions

### Configuration

#### `list_tenants`
Get all available tenants.

#### `get_tenant_config`
Get tenant-specific configuration including greetings, voices, service areas.

## Safety & Compliance Rules

### Medical Advice Detection ⚠️

**Automatically deflects if caller asks:**
- "What does my result mean?"
- "Which medicine should I take?"
- "Do I have [disease]?"

**Response**: "I cannot interpret medical results. Please consult with a doctor. Would you like to book a consultation?"

### Emergency Escalation ⚠️

**Escalates immediately on keywords:**
- Emergency, urgent, ambulance, hospital, sos
- Chest pain, difficulty breathing
- Severe bleeding, allergic reaction

**Response**: "I'm connecting you to emergency support immediately."

### Price Validation ✓

- All prices from database (never invented)
- Output guard validates before speaking
- If mismatch: Safe fallback response

## Performance Optimization

### Caching

Enable caching in agent config:
```json
{
  "cacheEnabled": true,
  "cacheTTL": 300
}
```

Caches:
- Test information (5 minutes)
- Package information (5 minutes)
- Tenant configuration (1 hour)

### Connection Pooling

Backend automatically uses:
- MySQL connection pooling (10 connections)
- ChromaDB connection reuse
- Redis connection persistence

### Latency Targets

- API response: <1 second
- LLM turn: <1 second
- End-to-end: <2-3 seconds

## Debugging & Logs

### View Backend Logs

```bash
# Terminal where app.py is running
# Shows all requests, errors, latencies
```

### Test a Single Call

```bash
# Use test script
python test_agent.py

# Option 1: Run automated scenario
# Option 5: Interactive mode for manual testing
```

### Database Queries

```bash
python -c "
from models import *
from app import app

with app.app_context():
    # View recent calls
    calls = CallLog.query.order_by(CallLog.created_at.desc()).limit(5).all()
    for call in calls:
        print(f'{call.call_id}: {call.status}')
    
    # View bookings
    bookings = Booking.query.all()
    print(f'Total bookings: {len(bookings)}')
"
```

## Integration with Other Kiro Features

### Using with Chat Context

```kiro
// In chat, reference the agent:
You can use the blood test booking agent.

// Get information:
@blood-test-agent get_test {test_id: 1}

// Or execute workflow:
@blood-test-agent {
  - initiate call
  - process turns
  - create booking
}
```

### Combining with Other Agents

```kiro
// Hand off to payment agent after booking:
@blood-test-agent {- create booking}
→ booking_ref captured
@payment-agent {- process payment for booking_ref}

// Or escalate to human support:
@blood-test-agent {- detect escalation}
→ escalation_reason captured
@human-support {- handle escalation}
```

## Troubleshooting

### "Cannot connect to backend"

**Check:**
1. Backend running: `python main.py`
2. Port 8118 not in use
3. .env configured correctly

**Fix:**
```bash
cd d:\Apollo Healthcare
python main.py
# Should show: * Running on http://0.0.0.0:8118
```

### "Database connection error"

**Check:**
1. MySQL running: `mysql -u root -p`
2. Database exists: `SHOW DATABASES;`
3. MYSQL_PASSWORD in .env (should be: Seatech@123)

**Fix:**
```bash
mysql -u root -p
CREATE DATABASE seatechcc;
```

### "OpenAI API key invalid"

**Check:**
1. Key from https://platform.openai.com/api-keys
2. Added to .env
3. No extra spaces or characters

**Fix:**
```bash
# Get key, add to .env:
OPENAI_API_KEY=sk-proj-your_actual_key
# Restart app
```

### "Sarvam speech service error"

**Check:**
1. API key valid
2. Network connectivity to Sarvam API
3. SARVAM_API_KEY in .env

**Fix:**
```bash
# Verify API key and restart
# Check network: ping api.sarvam.ai
```

### "LLM response slow"

**Solutions:**
1. Check network: `ping api.openai.com`
2. Check OpenAI API status at https://status.openai.com
3. Add Redis cache: Enable in config


## Documentation

**In this directory:**
- `../skills/ai-agent.md` - Skill documentation
- `../tools/ai-agent-tools.json` - Tool definitions
- `ai-agent-prompt.md` - System prompt

**In project root:**
- `README.md` - Full system documentation
- `QUICKSTART.md` - 5-minute setup
- `API_SPECIFICATION.md` - Complete API reference
- `DEPLOYMENT_CHECKLIST.md` - Production deployment
- `ENV_UPDATE_SUMMARY.md` - Configuration guide

## Best Practices

✅ **DO:**
- Use tools for all data retrieval
- Follow 9-step booking workflow
- Detect medical advice early
- Confirm before creating bookings
- Handle errors gracefully
- Keep responses short and simple
- Use caller's preferred language

❌ **DON'T:**
- Invent prices or information
- Give medical advice
- Skip booking steps
- Assume patient info
- Use markdown in responses
- Rush through the process
- Ignore language preferences

## Support & Contact

For technical issues:
1. Check troubleshooting section above
2. Review documentation in `src/steering/` directory
3. Run `python test_agent.py` to verify setup
4. Check Flask logs for errors

## Version & Status

- **Version:** 1.0.0
- **Last Updated:** January 2024
- **Status:** ✅ Production Ready
- **Backend URL:** http://0.0.0.0:8118
- **API Documentation:** See API_SPECIFICATION.md
- **Application Name:** AI Agent
- **Company:** Apollo Healthcare Services

---

**Ready to use!** Start with `/disclose_context ai-agent` in Kiro.
