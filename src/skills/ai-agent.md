# Blood Test Voice Agent Skill

## Overview

This skill enables integration with the Blood Test Voice Agent backend for handling multi-tenant, multilingual blood test bookings via AI-powered conversations.

## Capabilities

### Call Management
- Initiate blood test booking calls
- Process multi-turn conversations
- Handle language switching (EN/HI/BN)
- End calls and track booking results

### Test & Package Information
- Retrieve test prices and details
- Get package information and inclusions
- List available tests and packages per tenant
- Handle multilingual requests

### Booking Operations
- Create blood test bookings
- Validate booking requirements
- Track booking status
- Generate booking references

### Safety & Compliance
- Detect medical advice questions
- Handle emergency escalations
- Validate price information
- Ensure HIPAA-compatible responses

## Usage Examples

### Start a Blood Test Call

```python
# Initiate a call for Apollo tenant
result = await skill.initiate_call({
    'did': '1800-123-4567',  # Apollo DID
    'language': 'en'
})

# Returns:
# {
#     'call_id': 'uuid-123...',
#     'tenant_id': 1,
#     'tenant_name': 'Apollo',
#     'greeting': 'Welcome to Apollo Diagnostics...'
# }
```

### Process Caller Input

```python
# Process what the caller said
result = await skill.process_turn({
    'call_id': 'uuid-123...',
    'text': 'I want a thyroid test',
    'language': 'en'
})

# Returns:
# {
#     'response': 'Thyroid profile includes TSH, T3 and T4...',
#     'turn_number': 1,
#     'language': 'en'
# }
```

### Get Test Information

```python
# Get test details
test_info = await skill.get_test({
    'test_id': 1,
    'language': 'en'
})

# Returns test name, price, fasting requirements, etc.
```

### Create a Booking

```python
# Create booking after collecting all info
booking = await skill.create_booking({
    'tenant_id': 1,
    'call_id': 'uuid-123...',
    'test_ids': [1, 2],
    'mode': 'home',
    'address': '123 Main St',
    'pin': '400001',
    'slot_id': 5
})

# Returns:
# {
#     'success': True,
#     'booking_ref': 'BK20240115120000',
#     'booking_id': 42
# }
```

## Configuration

### Required Environment Variables

```env
# Database
MYSQL_HOST=localhost
MYSQL_USER=root
MYSQL_PASSWORD=password
MYSQL_DATABASE=blood_test_agent

# LLM
OPENAI_API_KEY=your_key
OPENAI_MODEL=gpt-4o

# APIs
SARVAM_API_KEY=your_key

# Server
PORT=8118
NODE_ENV=production
```

### Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Seed database:
   ```bash
   python seed_data.py
   ```

3. Start backend:
   ```bash
   python app.py
   ```

## Supported Query Types

- `test_info` - Information about specific tests
- `test_price` - Test pricing queries
- `test_prep` - Test preparation requirements
- `package_info` - Package information
- `package_price` - Package pricing
- `compare_packages` - Compare two packages
- `home_collection` - Home collection availability
- `report_time` - Report turnaround time
- `booking` - Start booking process
- `reschedule` - Reschedule existing booking
- `cancel` - Cancel booking
- `other` - Out of scope queries

## Supported Languages

- **English** (en)
- **Hindi** (hi) with Devanagari script
- **Bengali** (bn) with Bengali script

Language is automatically detected and locked after 2 consistent turns.

## Tenants Supported

- **Apollo Diagnostics** (DID: 1800-123-4567)
- **Suraksha Diagnostics** (DID: 1800-567-8901)

Each tenant has:
- Separate test catalog
- Unique package offerings
- Independent patient records
- Tenant-specific voice and greeting

## Safety Features

### Medical Advice Detection
Automatically detects and deflects medical advice questions:
- "What does my result mean?"
- "Which medicine should I take?"
- Provides approved safe response
- Offers doctor consultation referral

### Emergency Keyword Recognition
Detects emergency situations:
- Keywords: emergency, urgent, ambulance, hospital, sos
- Escalates to human agent immediately
- Works in all 3 languages

### Price Validation
- All prices from database only (never invented)
- Output guard validates price mentions
- Prevents misinformation

## API Endpoints

### Call Management
- `POST /api/call/initiate` - Start call
- `POST /api/call/<id>/process` - Process turn
- `POST /api/call/<id>/end` - End call

### Booking
- `POST /api/booking` - Create booking
- `GET /api/booking/<id>` - Get status

### Tests
- `GET /api/tests/<tenant_id>` - List tests
- `GET /api/test/<id>` - Get details

### Packages
- `GET /api/packages/<tenant_id>` - List packages
- `GET /api/package/<id>` - Get details

### Configuration
- `GET /api/tenants` - List tenants
- `GET /api/tenant/<id>` - Get config

### Health
- `GET /health` - Health check

## Performance

### Expected Latency
- API Response: <1 second
- LLM Processing: ~0.8 seconds
- End-to-end Turn: ~2-3 seconds

### Throughput
- Concurrent Calls: 50-100 per instance
- Bookings/Hour: 500+ per instance

### Availability
- Uptime Target: 99%+
- Error Rate: <0.5%

## Common Operations

### Initialize Connection

```python
# In your Kiro agent
from blood_test_agent_skill import BloodTestAgentSkill

skill = BloodTestAgentSkill(
    api_url='http://localhost:8118/api',
    timeout=30
)
```

### Handle a Complete Call Flow

```python
# Step 1: Start call
call_result = await skill.initiate_call({
    'did': '1800-123-4567'
})
call_id = call_result['call_id']

# Step 2: Process turns in a loop
for caller_input in call_inputs:
    response = await skill.process_turn({
        'call_id': call_id,
        'text': caller_input,
        'language': 'en'
    })
    
# Step 3: End call
await skill.end_call({'call_id': call_id})
```

## Error Handling

The skill handles:
- Database connection failures (fallback to cache)
- LLM API failures (graceful degradation)
- Invalid input validation
- Network timeouts (retry logic)
- Medical compliance violations

## Troubleshooting

### Database Connection Error
```
Error: Cannot connect to MySQL
Solution: Check MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD in .env
```

### LLM API Error
```
Error: Invalid OpenAI API key
Solution: Verify OPENAI_API_KEY in .env from https://platform.openai.com/api-keys
```

### Booking Creation Failed
```
Error: Booking creation failed
Solution: Ensure all required fields (tests, slot_id, mode) are provided
```

## Integration with Kiro

### As a Custom Agent

Add to `.kiro/agents/blood-test-agent.json`:

```json
{
  "name": "blood-test-agent",
  "description": "Blood Test Voice Agent for multi-tenant, multilingual bookings",
  "skills": ["blood-test-agent"],
  "tools": ["blood-test-agent-tools"],
  "prompt": "blood-test-agent-prompt.md"
}
```

### In Your Workflow

```kiro
// Execute blood test booking flow
execute skill: blood-test-agent {
  - initiate call with tenant DID
  - process turns until booking ready
  - create booking
  - return booking reference
}
```

## Advanced Features

### Multilingual Support
Automatically handles language switching and maintains context across languages.

### Multi-Tenant Management
Routes calls to correct tenant based on DID.

### Semantic Test Resolution
Understands test name variations: "sugar ki janch" → Blood Sugar, "thyroid" → TSH profile.

### Related Test Suggestions
Suggests tests normally booked together (e.g., TSH → T3, T4).

### Booking State Persistence
Maintains booking state across turns via Redis cache.

## Documentation

- `README.md` - Full system documentation
- `QUICKSTART.md` - 5-minute setup guide
- `API_SPECIFICATION.md` - Complete API reference
- `IMPLEMENTATION_SUMMARY.md` - Architecture overview

## Support

For issues:
1. Check `src/steering/blood-test-agent.md`
2. Review `README.md` Troubleshooting section
3. Run `python test_agent.py` for verification
4. Check Flask logs for error details

## Version

- **Skill Version:** 1.0.0
- **Backend Version:** 1.0.0
- **Updated:** December 2026 (OpenAI GPT-4o)
- **Status:** Production Ready
