# Apollo Healthcare AI Agent - Quick Start

## 🚀 Start the Project (One Line)

```bash
python main.py
```

**That's it!** The system will:
- ✅ Verify all configuration
- ✅ Initialize MySQL database
- ✅ Setup ChromaDB vector search
- ✅ Load seed data
- ✅ Start all services
- ✅ Run health checks
- ✅ Start Flask server

---

## 📋 Prerequisites

### Required
- Python 3.9+
- MySQL 5.7+
- Redis 6.0+
- pip packages: `pip install -r requirements.txt`

### Environment (.env file)
Must have these configured:
```
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=apolloAi

REDIS_HOST=localhost
REDIS_PORT=6379

GROQ_API_KEY=your_key
SARVAM_API_KEY=your_key
```

---

## 🔧 Setup (First Time Only)

### 1. Clone/Download Project
```bash
cd /path/to/Apollo Healthcare
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure .env
```bash
cp .env.example .env  # If available
# OR manually edit .env with your settings
```

### 4. Verify Database is Running
```bash
# MySQL
mysql -h localhost -u root -p -e "SELECT 1"

# Redis
redis-cli ping
# Should return: PONG
```

---

## ✅ Run the Project

### Start Everything
```bash
python main.py
```

### Expected Output
```
================================================================================
APOLLO HEALTHCARE AI AGENT - INITIALIZATION
================================================================================

📋 Checking environment configuration...
  ✅ DB_HOST
  ✅ DB_USER
  ...all checks pass...

🗄️  Initializing MySQL Database...
✅ Database schema created successfully

🔍 Initializing ChromaDB Vector Database...
✅ ChromaDB collections initialized

🌱 Checking seed data...
✅ Seed data already exists

🔧 Initializing services...
✅ TTS Service initialized
✅ STT Service initialized

🏥 Running health checks...
✅ All services OK

🚀 STARTING FLASK SERVER
📡 Server running on http://0.0.0.0:8118
```

### Server is Ready!
Access the API at: `http://localhost:8118`

---

## 🧪 Test the System

### 1. Health Check
```bash
curl http://localhost:8118/api/health
```

### 2. Initiate a Call
```bash
curl -X POST http://localhost:8118/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{"did": "1800-123-4567"}'
```

### 3. Process a Turn
```bash
curl -X POST http://localhost:8118/api/call/<call_id>/process \
  -H "Content-Type: application/json" \
  -d '{
    "text": "I want to book a blood test",
    "language": "en"
  }'
```

---

## 🛑 Stop the Server

```bash
# Press CTRL+C in the terminal
# Or:
kill -SIGTERM <pid>
```

---

## 📊 Database

### View Data
```bash
# Connect to MySQL
mysql -h localhost -u root -p apolloAi

# Show tables
SHOW TABLES;

# Check seed data
SELECT * FROM tenants;
SELECT * FROM tests;
SELECT * FROM patients;
```

---

## 🔍 Troubleshooting

### ❌ "Missing environment variables"
**Fix:** Configure all variables in `.env` file
```bash
cat .env | grep "="  # Check what's configured
```

### ❌ "MySQL connection failed"
**Fix:** Ensure MySQL is running
```bash
# Start MySQL
systemctl start mysql        # Linux
brew services start mysql    # macOS
# or start MySQL manually
```

### ❌ "Redis connection failed"
**Fix:** Ensure Redis is running
```bash
redis-cli ping  # Should return: PONG
# If not, start Redis:
redis-server
```

### ❌ "Port 8118 already in use"
**Fix:** Change port in `.env`
```
APP_PORT=8119  # Use different port
```

### ❌ "SQLite version error"
**Fix:** Already handled! Uses in-memory ChromaDB by default
- No changes needed
- System will work fine

---

## 📁 Project Structure

```
Apollo Healthcare/
├── main.py                    # ← Run this
├── seed_data.py              # Demo data
├── requirements.txt          # Dependencies
├── .env                       # Configuration
├── db.txt                     # Database schema
├── CHROMADB_SETUP_GUIDE.md  # ChromaDB help
├── STARTUP_GUIDE.md         # Detailed startup
├── QUICK_START.md           # This file
├── src/
│   ├── app.py              # Flask app
│   ├── config.py           # Settings
│   ├── models.py           # Database models
│   ├── vector_db.py        # ChromaDB setup
│   ├── llm/
│   ├── tts/
│   ├── stt/
│   └── ...
└── ...
```

---

## 🎯 What Happens on Startup

| Step | What | Time |
|------|------|------|
| 1 | Environment check | <1s |
| 2 | MySQL init | 1-2s |
| 3 | ChromaDB init | <1s |
| 4 | Seed data | 2-5s |
| 5 | Services init | 1-2s |
| 6 | Health checks | 1-2s |
| 7 | Flask startup | <1s |
| **Total** | **Full startup** | **~7-14s** |

---

## 📞 API Endpoints

### Available Endpoints
- `GET /api/health` - Health status
- `POST /api/call/initiate` - Start a call
- `POST /api/call/<call_id>/process` - Send caller input
- `POST /api/call/<call_id>/end` - End a call
- And more...

See `src/app.py` for all endpoints.

---

## 🐛 Debug Mode

### Enable Debug Logging
```bash
export LOG_LEVEL=DEBUG
python main.py
```

### View Logs in Real-Time
```bash
tail -f app.log | grep -E "ERROR|WARNING|DEBUG"
```

---

## 🚀 Production Deployment

### Using Gunicorn
```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8118 src.app:app
```

### Using Docker
```bash
docker build -t apollo-healthcare .
docker run -p 8118:8118 apollo-healthcare
```

---

## 📚 More Information

- **Full startup details**: See `STARTUP_GUIDE.md`
- **ChromaDB setup**: See `CHROMADB_SETUP_GUIDE.md`
- **Database schema**: See `db.txt`
- **API docs**: See `src/app.py`

---

## ✨ You're All Set!

The Apollo Healthcare AI Agent is ready to:
- 📞 Receive phone calls
- 💬 Understand customer queries
- 🩺 Provide healthcare information
- 📋 Book appointments
- 🗣️ Speak naturally in multiple languages

**Happy testing!** 🎉
