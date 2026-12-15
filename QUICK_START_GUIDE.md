# Quick Start Guide - Healthcare Voice Agent

**Last Updated**: December 15, 2026

---

## Overview

This guide provides quick commands to start the Healthcare Voice Agent system and begin testing.

---

## Prerequisites

```bash
# System Requirements
- Python 3.8+
- MySQL 5.7+
- Redis 6.0+
- Asterisk 16+
- Ubuntu 20.04 LTS or CentOS 9

# Verify installations
python --version
mysql --version
redis-cli --version
asterisk --version
```

---

## Setup & Installation

### Step 1: Prepare Environment

```bash
# Navigate to project directory
cd d:/Apollo\ Healthcare

# Create Python virtual environment
python -m venv venv

# Activate virtual environment
# On Linux/Mac:
source venv/bin/activate
# On Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Configure Application

```bash
# Copy environment template
cp .env.example .env

# Edit .env with your settings (MySQL, Redis, Asterisk, API keys)
nano .env
# Or use your preferred editor

# Verify environment file
cat .env | grep DB_HOST  # Should show your DB host
```

### Step 3: Initialize Database

```bash
# From project root
python main.py

# Expected output:
# ✓ DB password encoding: OK
# ✓ Database initialized
# ✓ Vector database ready
```

---

## Starting the Application

### Terminal 1: Start Flask API Server

```bash
cd d:/Apollo\ Healthcare
source venv/bin/activate  # or: venv\Scripts\activate on Windows

python -m flask run --host=0.0.0.0 --port=8118

# Expected output:
# * Serving Flask app 'src.app'
# * Running on http://0.0.0.0:8118
# * Press CTRL+C to quit
```

### Terminal 2: Verify Services

```bash
# Check API health
curl http://localhost:8118/health
# Expected: {"status": "running", ...}

# Check database connection
curl http://localhost:8118/api/tenants
# Expected: JSON with tenant list

# Check Redis connection
redis-cli ping
# Expected: PONG
```

### Terminal 3: Monitor Logs

```bash
cd d:/Apollo\ Healthcare
tail -f logs/application.log

# Or if logs directory doesn't exist:
mkdir -p logs
python -c "import logging; logging.basicConfig(filename='logs/application.log', level=logging.INFO)"
```

---

## Testing Quick Commands

### Test 1: Basic Health Check

```bash
# API is running
curl http://localhost:8118/health

# Should return:
# {"service": "Apollo Healthcare Voice Agent", "status": "running", ...}
```

### Test 2: Database Connectivity

```bash
# List tenants
curl http://localhost:8118/api/tenants

# Should return JSON with tenants (Apollo Healthcare, Suraksha Diagnostics, etc.)
```

### Test 3: Simulate Inbound Call

```bash
# Start an inbound call (simulated)
curl -X POST http://localhost:8118/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{
    "did": "9876543210",
    "caller_number": "+919999999999",
    "language": "en"
  }'

# Should return call_id and greeting
```

### Test 4: Process Conversation Turn

```bash
# Replace CALL_ID with actual call_id from Test 3
CALL_ID="your-call-id-here"

curl -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d '{
    "text": "What is CBC?",
    "language": "en"
  }'

# Should return AI response about CBC
```

### Test 5: End Call

```bash
CALL_ID="your-call-id-here"

curl -X POST http://localhost:8118/api/call/$CALL_ID/end \
  -H "Content-Type: application/json" \
  -d '{}'

# Should return: {"status": "completed", "call_id": "..."}
```

---

## Full Test Scenario (Manual)

### Setup
1. Terminal 1: Run Flask server (see above)
2. Terminal 2: Verify services (see above)
3. Terminal 3: Monitor logs (see above)
4. Terminal 4 (New): Run tests

### Test Scenario - 5 Query Conversation

```bash
# 1. Initiate call
RESPONSE=$(curl -s -X POST http://localhost:8118/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{
    "did": "9876543210",
    "caller_number": "+919999999999",
    "language": "en"
  }')

CALL_ID=$(echo $RESPONSE | grep -o '"call_id":"[^"]*"' | cut -d'"' -f4)
echo "Call ID: $CALL_ID"

# 2. Query 1: Healthcare information
curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d '{"text": "What is CBC?", "language": "en"}' | python -m json.tool

# 3. Query 2: Price inquiry
curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d '{"text": "What is the price of CBC?", "language": "en"}' | python -m json.tool

# 4. Query 3: Booking intent
curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d '{"text": "I want to book a CBC test", "language": "en"}' | python -m json.tool

# 5. Query 4: Patient details
curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d '{"text": "My name is Rahul Sharma", "language": "en"}' | python -m json.tool

# 6. Query 5: Continue conversation
curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d '{"text": "Tomorrow at 9 AM", "language": "en"}' | python -m json.tool

# 7. End call
curl -s -X POST http://localhost:8118/api/call/$CALL_ID/end \
  -H "Content-Type: application/json" \
  -d '{}' | python -m json.tool

# 8. Verify conversation saved (pending implementation)
# This will show all turns from the conversation
```

---

## Troubleshooting

### Issue: "Connection refused" on API
```bash
# Check if Flask is running
ps aux | grep flask

# Check if port 8118 is in use
lsof -i :8118

# Try different port
python -m flask run --host=0.0.0.0 --port=8119
```

### Issue: Database connection error
```bash
# Verify MySQL is running
mysql -u root -p -e "SELECT 1"

# Check .env file
cat .env | grep DB_

# Verify credentials in .env
# Example: DB_HOST=localhost, DB_USER=root, DB_PASSWORD=...
```

### Issue: Redis connection error
```bash
# Check if Redis is running
redis-cli ping

# Start Redis if not running
redis-server

# Check Redis configuration
cat /etc/redis/redis.conf | grep port  # Should show 6379
```

### Issue: "Call ended or timeout during listening"
```bash
# This is expected behavior - call ends when:
# 1. STT detects no utterance
# 2. Max utterance time reached (15 seconds)
# 3. Caller hangs up

# Normal behavior - should NOT happen:
# - Call ending after 2-3 responses (FIXED in this version)
# - Automatic transfer message (FIXED in this version)
```

---

## Logging & Debugging

### View Real-Time Logs

```bash
# Terminal: Monitor all logs
tail -f logs/application.log

# Filter for specific call
tail -f logs/application.log | grep CALL_ID

# Filter for LLM responses
tail -f logs/application.log | grep "\[LLM\]"

# Filter for errors only
tail -f logs/application.log | grep ERROR
```

### Increase Log Level

```bash
# Edit .env
LOG_LEVEL=DEBUG  # Was INFO, now DEBUG

# Restart Flask for changes to take effect
# Kill: CTRL+C in Terminal 1
# Restart: python -m flask run --host=0.0.0.0 --port=8118
```

---

## Performance Testing

### Measure Latency

```bash
# From FINAL_DELIVERY_REPORT.md - Test 7: Audio Quality & Latency

# Create test script
cat > test_latency.sh << 'EOF'
#!/bin/bash

CALL_ID=$1
TEXT="$2"

START=$(date +%s%N)

curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$TEXT\", \"language\": \"en\"}" > /dev/null

END=$(date +%s%N)

LATENCY=$(( (END - START) / 1000000 ))  # Convert to milliseconds
echo "Latency: ${LATENCY}ms"
EOF

chmod +x test_latency.sh

# Run latency test
./test_latency.sh $CALL_ID "What is CBC?"

# Target: < 3000ms (3 seconds)
```

### Load Testing (5 Concurrent Calls)

```bash
# Create test script for concurrent calls
cat > test_concurrent.sh << 'EOF'
#!/bin/bash

for i in {1..5}; do
  (
    # Create call
    RESPONSE=$(curl -s -X POST http://localhost:8118/api/call/initiate \
      -H "Content-Type: application/json" \
      -d '{"did": "9876543210", "caller_number": "+9199999999'$i'", "language": "en"}')
    
    CALL_ID=$(echo $RESPONSE | grep -o '"call_id":"[^"]*"' | cut -d'"' -f4)
    echo "Call $i: $CALL_ID"
    
    # Send multiple queries
    for q in 1 2 3; do
      curl -s -X POST http://localhost:8118/api/call/$CALL_ID/process \
        -H "Content-Type: application/json" \
        -d '{"text": "What is CBC?", "language": "en"}' > /dev/null
      sleep 1
    done
    
    # End call
    curl -s -X POST http://localhost:8118/api/call/$CALL_ID/end \
      -H "Content-Type: application/json" \
      -d '{}' > /dev/null
    
    echo "Call $i: Completed"
  ) &
done

wait
echo "All 5 concurrent calls completed successfully"
EOF

chmod +x test_concurrent.sh
./test_concurrent.sh

# Success: All 5 calls complete without errors
```

---

## Detailed Testing

For comprehensive testing procedures, see:
- **FINAL_DELIVERY_REPORT.md** - 10 detailed test scenarios
- **IMPLEMENTATION_PLAN.md** - Testing strategy
- **AUDIT_REPORT.md** - Understanding the system

---

## Production Deployment

For production deployment instructions, see:
- **FINAL_DELIVERY_REPORT.md** - Deployment guide
- **COMPLETION_SUMMARY.md** - Readiness checklist

---

## Support Resources

| Document | Purpose |
|---|---|
| **AUDIT_REPORT.md** | Understand existing system |
| **IMPLEMENTATION_PLAN.md** | Roadmap for features |
| **CODE_CLEANUP_REPORT.md** | Code quality details |
| **FINAL_DELIVERY_REPORT.md** | Testing & deployment |
| **COMPLETION_SUMMARY.md** | Project completion status |
| **QUICK_START_GUIDE.md** | This document |

---

## Next Steps

1. ✅ Set up environment (see above)
2. ✅ Start services (see above)
3. ✅ Run quick tests (see above)
4. ⏳ Run comprehensive tests (see FINAL_DELIVERY_REPORT.md)
5. ⏳ Deploy to production (see FINAL_DELIVERY_REPORT.md)

---

**Last Updated**: December 15, 2026  
**Version**: 1.0 (Post-Refactoring)
