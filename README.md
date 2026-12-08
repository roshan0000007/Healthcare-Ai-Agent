# Blood Test Voice Agent - Backend Implementation

Complete Python backend implementation of the Blood Test Voice Agent for Apollo Healthcare and Suraksha Diagnostics. This is an end-to-end conversational AI system for booking blood tests via voice.

## Architecture Overview

```
Caller (Phone/Softphone) → Asterisk ARI → Agent Backend
                                             ├── TenantResolver (Multi-tenant)
                                             ├── LanguageManager (EN/HI/BN)
                                             ├── QueryClassifier
                                             ├── TestResolver
                                             ├── KnowledgeRetriever
                                             ├── SafetyManager
                                             ├── BookingEngine
                                             ├── LLM Orchestrator (Groq)
                                             ├── Vector DB (ChromaDB)
                                             └── MySQL Database
```

## System Components

### 1. **Configuration & Models** (`config.py`, `models.py`)
- Tenant configuration for Apollo and Suraksha
- SQLAlchemy models for all entities
- Safety rules and emergency keywords

### 2. **Database Layer** (`models.py`)
- **MySQL**: Structured data (prices, tests, packages, bookings, slots)
- **ChromaDB**: Multilingual semantic search (descriptions, FAQs, prep rules)
- **Redis**: Call state management, caching, real-time event streaming

### 3. **Core Agent Components** (`agent_core.py`)
- **TenantResolver**: Multi-tenant support via DID
- **LanguageManager**: Language detection and locking
- **QueryClassifier**: Intent classification (12 query types)
- **TestResolver**: Semantic test name resolution
- **KnowledgeRetriever**: Facts from MySQL + descriptions from ChromaDB
- **BookingEngine**: 9-step booking workflow
- **OutputGuard**: Safety validation before output
- **SafetyManager**: Medical advice detection, escalation

### 4. **Vector Database** (`vector_db.py`)
- ChromaDB integration for semantic search
- Collections: tests, packages, prep_rules, faq, intent_examples, safe_replies
- Multi-language support (EN/HI/BN)
- Fallback to local storage

### 5. **LLM Orchestrator** (`llm_orchestrator.py`)
- Groq API integration (mixtral-8x7b or gpt-oss-20b)
- Tool definitions: get_test_price, get_package_info, check_availability, book_test
- Multi-turn conversation management
- Context preservation

### 6. **Flask REST API** (`app.py`)
- `/api/call/initiate` - Start a call
- `/api/call/<call_id>/process` - Process turn
- `/api/call/<call_id>/end` - End call
- `/api/booking/*` - Booking operations
- `/api/tests/*` - Test information
- `/api/packages/*` - Package information
- `/api/tenants/*` - Tenant configuration

## Setup Instructions

### Prerequisites
- Python 3.9+
- MySQL 8.0+
- Redis 6.0+
- ChromaDB (optional, can run locally)
- Groq API key
- Sarvam API key (for STT/TTS integration)

### 1. Environment Setup

```bash
# Clone/create project
cd d:\Apollo Healthcare

# Create virtual environment
python -m venv venv
venv\Scripts\activate  # On Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy and edit .env
cp .env.example .env

# Edit .env with your credentials:
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_password
MYSQL_DATABASE=blood_test_agent

GROQ_API_KEY=your_groq_key
SARVAM_API_KEY=your_sarvam_key

REDIS_HOST=localhost
REDIS_PORT=6379

CHROMADB_HOST=localhost
CHROMADB_PORT=8000
```

### 3. Initialize Database

```bash
# Create MySQL database
mysql -u root -p
> CREATE DATABASE blood_test_agent;
> EXIT;

# Seed data
python seed_data.py

# Output should show:
# ✓ Database seeding completed successfully!
# ✓ Added test documents to vector DB
# - Apollo DID: 1800-123-4567
# - Suraksha DID: 1800-567-8901
```

### 4. Start Vector Database (Optional)

```bash
# If using hosted ChromaDB
# Already configured in vector_db.py

# Or run locally:
pip install chroma-db
chroma run --host 127.0.0.1 --port 8000
```

### 5. Start Redis (If not running)

```bash
# Windows (via WSL or Docker):
redis-server

# Or using Docker:
docker run -p 6379:6379 redis:latest
```

### 6. Run Backend Server

```bash
# Start Flask app
python app.py

# Output:
# * Running on http://127.0.0.1:5000
# * Press CTRL+C to quit
```

## API Usage Examples

### 1. Initiate Call

```bash
curl -X POST http://localhost:5000/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{
    "did": "1800-123-4567"
  }'

# Response:
{
  "call_id": "uuid-1234-5678",
  "tenant_id": 1,
  "tenant_name": "Apollo",
  "greeting": "Welcome to Apollo Diagnostics..."
}
```

### 2. Process Turn (Caller Input)

```bash
curl -X POST http://localhost:5000/api/call/uuid-1234-5678/process \
  -H "Content-Type: application/json" \
  -d '{
    "text": "I want a thyroid test",
    "language": "en"
  }'

# Response:
{
  "response": "Thyroid profile includes TSH, T3 and T4...",
  "turn_number": 1,
  "language": "en"
}
```

### 3. Get Test Information

```bash
curl http://localhost:5000/api/test/1

# Response:
{
  "id": 1,
  "code": "CBC",
  "name": {"en": "Complete Blood Count", "hi": "पूर्ण रक्त गणना", "bn": "সম্পূর্ণ রক্ত গণনা"},
  "price": 350.0,
  "fasting_hours": 0,
  "tat_hours": 24,
  "home_ok": true
}
```

### 4. Get Package Information

```bash
curl http://localhost:5000/api/package/1

# Response:
{
  "id": 1,
  "code": "EXEC",
  "name": "Apollo ProHealth Executive",
  "price": 9200.0,
  "description": {
    "en": "Lipid profile, liver and thyroid tests...",
    "hi": "लिपिड प्रोफाइल, यकृत और थायराइड परीक्षण...",
    "bn": "লিপিড প্রোফাইল, লিভার এবং থাইরয়েড পরীক্ষা..."
  }
}
```

### 5. Create Booking

```bash
curl -X POST http://localhost:5000/api/booking \
  -H "Content-Type: application/json" \
  -d '{
    "tenant_id": 1,
    "call_id": "call-123",
    "test_ids": [1, 2],
    "mode": "home",
    "address": "123 Main St",
    "pin": "400001",
    "slot_id": 1
  }'

# Response:
{
  "success": true,
  "booking_ref": "BK20231215120000",
  "booking_id": 1
}
```

### 6. End Call

```bash
curl -X POST http://localhost:5000/api/call/uuid-1234-5678/end \
  -H "Content-Type: application/json" \
  -d '{}'

# Response:
{
  "status": "completed",
  "call_id": "uuid-1234-5678"
}
```

## Multi-Language Support

The system supports three languages:
- **English (en)**: Default
- **Hindi (hi)**: Devanagari script
- **Bengali (bn)**: Bengali script

Language is detected and locked after 2 consistent turns. All content is available in all three languages.

## Safety & Compliance

### Medical Advice Detection
- Automatically detects medical advice requests
- Provides approved decline response
- Offers doctor consultation referral

### Emergency Handling
- Detects emergency keywords in all 3 languages
- Escalates to human agent
- Keywords: emergency, urgent, ambulance, hospital, sos

### Output Validation
- Prices validated against MySQL only
- No markdown in outputs
- Sentences kept short and simple
- Medical information filtered

## Booking Flow (9 Steps)

1. **Tests Confirmed** - Confirm which tests to book
2. **Patient Type** - New or existing patient
3. **Identity** - Get patient identity info
4. **Collection Mode** - Center or home collection
5. **Address & Pin** - For home collection
6. **Date & Slot** - Select appointment slot
7. **Fasting Info** - Confirm preparation requirements
8. **Mobile Readback** - Confirm contact number
9. **Booking Confirmation** - Create booking, send reference

## Database Schema

### Core Tables
- `tenants` - Multi-tenant config
- `tests` - Blood test catalog
- `test_aliases` - Test name variations (multilingual)
- `test_relations` - Related tests (panels)
- `packages` - Health check packages
- `package_items` - Package contents
- `slots` - Appointment slots
- `patients` - Patient records

### Transaction Tables
- `bookings` - Booking records
- `booking_items` - Tests in booking
- `call_logs` - Call records
- `call_turns` - Turn-by-turn transcript
- `leads` - Lead information
- `escalations` - Escalation records

## ChromaDB Collections

### Content
- **tests** - Test descriptions and aliases (multilingual)
- **packages** - Package descriptions
- **prep_rules** - Fasting, preparation guidelines
- **faq** - Frequently asked questions
- **intent_examples** - Query classification examples
- **safe_replies** - Approved decline messages

### Metadata
- `tenant_id` - For multi-tenant filtering
- `lang` - Language (en/hi/bn)
- `type` - Content type
- `entity_id` - Reference to main entity

## LLM Integration

### Model: Groq API
- **Model**: mixtral-8x7b-32768 (default) or gpt-oss-20b
- **Temperature**: 0.3 (low reasoning, factual)
- **Max Tokens**: 500
- **Tool Calling**: Yes

### Available Tools
- `get_test_price` - Price lookup
- `get_package_info` - Package details
- `get_related_tests` - Related test suggestions
- `check_availability` - Slot availability
- `book_test` - Create booking

## Redis Usage

### Call State Management
```
call:{call_id}
  - tenant_id
  - language_locked
  - selected_tests
  - selected_package
  - conversation_history
  - booking_id
  - turn_count
```

## Testing

### Manual Test Script
```bash
# Start a conversation
python test_agent.py

# Input: "I want a thyroid test"
# Output: Agent response with related tests

# Input: "Home collection please"
# Output: Address and date selection prompts

# Input: "Confirm booking"
# Output: Booking reference and confirmation
```

## Troubleshooting

### Database Connection Error
```
Error: Access denied for user 'root'@'localhost'
Solution: Check MYSQL_PASSWORD in .env
```

### ChromaDB Connection Error
```
Error: Failed to connect to ChromaDB
Solution: ChromaDB will fallback to local storage
Run: pip install chroma-db
```

### Groq API Error
```
Error: Invalid API key
Solution: Get API key from https://console.groq.com
Set GROQ_API_KEY in .env
```

### Redis Connection Error
```
Error: Connection refused at 127.0.0.1:6379
Solution: Start Redis server
docker run -p 6379:6379 redis:latest
```

## Performance Metrics

### Expected Latencies (per turn)
- STT Processing: ~0.5s
- LLM Response: ~0.8s
- TTS Generation: ~0.4s
- Database Queries: <100ms
- **Total End-to-End**: ~2-3 seconds

## Scaling Considerations

### For 100+ Concurrent Calls
1. Use connection pooling (SQLAlchemy)
2. Redis cluster for state management
3. Load balancer for Flask instances
4. ChromaDB cloud deployment
5. Groq API rate limiting: 30 req/min

### Database Optimization
- Indexes on: (tenant_id, code), (call_id), (tenant_id, status)
- Partitioning by date for call_logs
- Archive old records monthly

## Deployment Checklist

- [ ] MySQL database created and seeded
- [ ] Redis running
- [ ] ChromaDB (local or remote)
- [ ] Groq API key configured
- [ ] Sarvam API key configured
- [ ] Environment variables set
- [ ] Flask app tested locally
- [ ] Asterisk ARI configured
- [ ] DID mapped to tenant
- [ ] SSL/TLS configured for production

## Support & Debugging

### Enable Debug Logging
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### View Call Transcript
```python
from models import CallTurn
turns = CallTurn.query.filter_by(call_id='call-id').all()
for turn in turns:
    print(f"{turn.caller_text} -> {turn.agent_text}")
```

### Check Booking Status
```python
from models import Booking
booking = Booking.query.filter_by(booking_ref='BK123').first()
print(booking.status, booking.total)
```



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

Internal Apollo Healthcare Project

## Contact

For questions or issues, contact the development team.
