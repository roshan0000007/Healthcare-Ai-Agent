# Apollo Healthcare AI Agent - Startup Guide

## Quick Start

### Prerequisites
- Python 3.9+
- MySQL 5.7+
- Redis 6.0+
- Dependencies installed: `pip install -r requirements.txt`

### Start the Project (One Command)

```bash
python main.py
```

That's it! The main.py script will:
1. ✅ Check environment configuration
2. ✅ Initialize MySQL database
3. ✅ Initialize ChromaDB vector database
4. ✅ Load seed data (if needed)
5. ✅ Initialize all services (TTS, STT, LLM)
6. ✅ Run health checks
7. ✅ Start Flask server

---

## What main.py Does (Step-by-Step)

### Step 1: Environment Setup
- Loads `.env` file
- Verifies required environment variables:
  - Database credentials (DB_HOST, DB_USER, DB_PASSWORD, DB_NAME)
  - Redis configuration (REDIS_HOST, REDIS_PORT)
  - API keys (GROQ_API_KEY, SARVAM_API_KEY)

**Output:**
```
📋 Checking environment configuration...
  ✅ DB_HOST
  ✅ DB_USER
  ✅ DB_PASSWORD
  ✅ DB_NAME
  ✅ REDIS_HOST
  ...
```

### Step 2: MySQL Database Initialization
- Creates all tables (tenants, tests, patients, bookings, etc.)
- Verifies database connection
- Sets up schema

**Output:**
```
🗄️  Initializing MySQL Database...
✅ Database schema created successfully
✅ Database connection verified
```

### Step 3: ChromaDB Vector Database
- Initializes in-memory vector store (default)
- Creates collections: tests, packages, faq, prep_rules, intent_examples, safe_replies
- Handles graceful fallback if SQLite issues occur

**Output:**
```
🔍 Initializing ChromaDB Vector Database...
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
✅ ChromaDB collections initialized
```

### Step 4: Seed Data
- Checks if database is empty
- Auto-seeds with demo data (tenants, tests, packages, patients)
- Shows existing data counts if already seeded

**Output:**
```
🌱 Checking seed data...
  📊 Existing data:
     - Tenants: 2
     - Tests: 7
     - Patients: 5
  ✅ Seed data already exists
```

### Step 5: Service Initialization
- TTS (Text-to-Speech) Service
- STT (Speech-to-Text) Service
- LLM (Language Model) Service - Groq

**Output:**
```
🔧 Initializing services...
✅ TTS Service initialized
✅ STT Service initialized
✅ LLM Service (Groq) ready
```

### Step 6: Health Checks
- Tests MySQL connection
- Tests Redis connection
- Tests ChromaDB connectivity
- Verifies API key availability

**Output:**
```
🏥 Running health checks...
  Health Check Results:
    ✅ MySQL: OK
    ✅ Redis: OK
    ✅ ChromaDB: OK
    ✅ GROQ: OK
```

### Step 7: Server Startup
- Starts Flask development or production server
- Displays API endpoints
- Logs server configuration

**Output:**
```
🚀 STARTING FLASK SERVER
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

🌐 Visit: http://0.0.0.0:8118
```

---

## Full Startup Output Example

```
================================================================================
APOLLO HEALTHCARE AI AGENT - INITIALIZATION
================================================================================

📋 Checking environment configuration...
  ✅ DB_HOST
  ✅ DB_USER
  ✅ DB_PASSWORD
  ✅ DB_NAME
  ✅ REDIS_HOST
  ✅ REDIS_PORT
  ✅ GROQ_API_KEY
  ✅ SARVAM_API_KEY

🗄️  Initializing MySQL Database...
✅ Database schema created successfully
✅ Database connection verified

🔍 Initializing ChromaDB Vector Database...
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
✅ ChromaDB collections initialized

🌱 Checking seed data...
  📊 Existing data:
     - Tenants: 2
     - Tests: 7
     - Patients: 5
  ✅ Seed data already exists

🔧 Initializing services...
✅ TTS Service initialized
✅ STT Service initialized
✅ LLM Service (Groq) ready

🏥 Running health checks...
  Health Check Results:
    ✅ MySQL: OK
    ✅ Redis: OK
    ✅ ChromaDB: OK
    ✅ GROQ: OK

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

🌐 Visit: http://0.0.0.0:8118

================================================================================

 * Running on http://0.0.0.0:8118
 * Press CTRL+C to quit
```

---

## Troubleshooting

### ❌ Error: Missing environment variables
**Solution:** Configure `.env` file with all required variables. See `.env` template.

```bash
# Check which variables are missing
grep -E "^[A-Z_]+=" .env | wc -l
```

### ❌ Error: MySQL Connection Failed
**Check:**
```bash
# Verify MySQL is running
mysql -h localhost -u root -p -e "SELECT 1"

# Or check connection settings in .env
cat .env | grep DB_
```

### ❌ Error: ChromaDB SQLite Version
**Solution:** Already handled! Uses EphemeralClient by default (no SQLite needed).

**If using HttpClient:**
```bash
# Start separate ChromaDB server
docker run -p 8000:8000 chromadb/chroma
```

### ❌ Error: Redis Connection Failed
**Check:**
```bash
# Verify Redis is running
redis-cli ping
# Should return: PONG

# Check Redis configuration in .env
cat .env | grep REDIS_
```

### ❌ Error: API key issues (GROQ, SARVAM)
**Solution:** Verify keys in `.env`
```bash
grep -E "GROQ_API_KEY|SARVAM_API_KEY" .env
```

---

## Development vs Production

### Development Mode
```bash
# Set environment
export FLASK_ENV=development

# Run with auto-reload
python main.py
```

### Production Mode
```bash
# Set environment
export FLASK_ENV=production

# Run with gunicorn
gunicorn -w 4 -b 0.0.0.0:8118 src.app:app
```

---

## Common Startup Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| Port already in use | Another app using port | Change APP_PORT in .env |
| Database locked | MySQL not responding | Restart MySQL service |
| Redis connection failed | Redis not running | Start Redis: `redis-server` |
| Missing seed data | First run | Automatically loaded by main.py |
| Slow startup | Seed data loading | Only happens on first run |

---

## Verification

After startup, verify the system is working:

```bash
# 1. Check if server is running
curl http://localhost:8118/api/health

# Expected response:
# {"status": "ok", "timestamp": "2024-12-06T12:34:56"}

# 2. Test database
curl -X GET http://localhost:8118/api/tenants

# 3. Test voice capabilities
curl -X POST http://localhost:8118/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{"did": "1800-123-4567"}'
```

---

## Configuration Files

### Key Files
- `.env` - Environment variables and secrets
- `src/config.py` - Configuration loading
- `src/app.py` - Flask app setup
- `src/models.py` - Database models
- `seed_data.py` - Demo data

### Configuration Priority
1. Environment variables (from `.env`)
2. Config defaults (from `src/config.py`)
3. Hardcoded defaults (fallback)

---

## Logs and Monitoring

### View Logs
```bash
# Real-time logs
tail -f app.log

# Search logs
grep "error\|ERROR" app.log

# Filter by component
grep "\[ChromaDB\]" app.log
grep "\[API\]" app.log
grep "\[CallHandler\]" app.log
```

### Log Levels
```bash
# Set log level in .env
LOG_LEVEL=DEBUG    # Verbose
LOG_LEVEL=INFO     # Default
LOG_LEVEL=WARNING  # Quiet
LOG_LEVEL=ERROR    # Errors only
```

---

## Shutdown

### Graceful Shutdown
```bash
# Press CTRL+C in terminal
# Or send signal:
kill -SIGTERM <pid>
```

### Force Shutdown
```bash
# If needed:
kill -SIGKILL <pid>

# Or find by port:
lsof -ti:8118 | xargs kill -9
```

---

## Next Steps

After startup:
1. ✅ System is initialized and running
2. 📞 Ready to receive calls
3. 🔍 Vector DB ready for semantic search
4. 💬 LLM ready for conversations
5. 🗣️ TTS/STT ready for voice

**Check the API documentation** for call flow and endpoints.

---

**Last Updated:** December 2024
**Version:** 1.0
**Status:** Production Ready
