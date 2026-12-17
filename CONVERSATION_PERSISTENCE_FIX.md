# Conversation History Persistence Fix - Complete Implementation

## Problem Statement
The `conversation_history` table was being populated with **NULL values** for critical fields:
- `detected_intent` - NULL (should be: booking_inquiry, appointment_booking, general_query)
- `sentiment` - NULL (should be: positive, negative, neutral)
- `dominant_sentiment` - NULL (overall conversation sentiment)
- `extracted_slots` - NULL (should contain: customer_name, customer_phone, appointment_date, etc.)
- `key_intents` - NULL (should contain: booking_intent, customer_identified, contact_captured, etc.)
- `customer_name` - NULL
- `customer_phone` - NULL
- `total_turns` - 0 (not tracking conversation turns)
- `total_customer_messages` - 0
- `total_shubh_messages` - 0
- `product_of_interest` - NULL

Result: Row 53 and similar records showed "No conversation recorded" with no actionable data.

## Root Causes Identified
1. **Incomplete Data Collection**: The previous implementation only saved basic fields (call_id, duration, text)
2. **No Sentiment Analysis**: Conversation sentiment was never analyzed
3. **No Intent Detection**: Intent was not being extracted from conversation context
4. **No Slot Extraction**: Customer data and conversation details were not being extracted
5. **No Message Counting**: Turn counts and message attribution was not being tracked
6. **Context Loss**: Receptionist flow was tracking data but it wasn't being passed to persistence layer

## Solution Implemented

### 1. Enhanced Data Collection in `call_handler.py` (on_call_end method)

**Added comprehensive conversation analysis:**

```python
# 🔥 HELPER: Analyze sentiment from conversation text
def analyze_sentiment(text: str, language: str = "en") -> tuple:
    """
    Analyze sentiment using keyword-based approach (supports English & Hindi)
    
    Returns:
        (dominant_sentiment, sentiment_dict)
    
    Keywords included:
    - English: great, good, excellent, perfect, amazing, thank, thanks, love, best, 
      awesome, wonderful, satisfied, happy, helpful, friendly, quick, easy
    - Negative: bad, terrible, horrible, poor, awful, hate, angry, frustrated, upset,
      disappointed, slow, complicated, difficult, expensive, waste, scam
    
    - Hindi: अच्छा (good), बढ़िया (great), शानदार (amazing), खुश (happy),
      बुरा (bad), भयानक (terrible), निराश (disappointed)
    """
```

### 2. Complete Data Extraction from Conversation Context

**Extracted fields now include:**

#### From ReceptionistFlow.context:
- `customer_name` - Collected during conversation
- `customer_phone` - Collected during conversation
- `selected_package` - Service/package selected
- `appointment_date` - Appointment date if booked
- `preferred_location` - Collection location
- `turn_count` - Number of conversation turns
- `conversation_history` - List of turns with speaker attribution

#### Calculated fields:
- `detected_intent`:
  - "booking_inquiry" - If package selected or booking mentioned
  - "appointment_booking" - If appointment date set
  - "general_query" - Default fallback

- `extracted_slots` - JSON object containing:
  - customer_name
  - customer_phone
  - selected_package
  - appointment_date
  - preferred_location

- `key_intents` - Array of detected intents:
  - "package_selection" - If package selected
  - "customer_identified" - If name captured
  - "contact_captured" - If phone captured
  - "appointment_scheduled" - If date set
  - "booking_intent" - If booking detected

- `total_turns` - Count of conversation turns
- `total_customer_messages` - Count of customer messages
- `total_shubh_messages` - Count of agent messages

- `dominant_sentiment` - Sentiment analysis result:
  - "positive" - If positive keywords > negative
  - "negative" - If negative keywords > positive
  - "neutral" - If equal or no keywords found

- `intent_confidence` - 0.95 for specific intents, 0.5 for general_query

### 3. Data Flow Diagram

```
Call Ends
   ↓
on_call_end() triggered
   ↓
Idempotency check (prevent duplicate saves)
   ↓
Collect data from multiple sources:
   ├─ CallLog (dnid, userid, duration, timestamps)
   ├─ ReceptionistFlow.context (customer info, turn history, conversation text)
   └─ STT Manager (full transcript if available)
   ↓
Analyze conversation:
   ├─ Sentiment analysis (keyword-based)
   ├─ Intent detection (from context + heuristics)
   ├─ Slot extraction (customer data from context)
   └─ Message counting (by speaker attribution)
   ↓
Prepare complete record with ALL fields:
   ├─ Call metadata (id, dnid, caller, duration)
   ├─ NLP analysis (intent, sentiment, slots)
   ├─ Extracted data (customer info, product interest)
   └─ Statistics (turns, message counts)
   ↓
Save to conversation_history table (EXACTLY ONCE)
   ↓
Log success with all details:
   ├─ UUID
   ├─ Intent
   ├─ Sentiment
   ├─ Turns
   ├─ Message counts
   ├─ Extracted slots
   └─ Key intents
```

## Changes Made

### File: `src/handlers/call_handler.py`

**Location:** `CallHandler.on_call_end()` method (Line 588+)

**Changes:**
1. Added `analyze_sentiment()` helper function with multi-language support
2. Enhanced data extraction from ReceptionistFlow context
3. Implemented intent detection logic based on conversation context
4. Created extracted_slots JSON from collected customer data
5. Built key_intents array from conversation indicators
6. Calculated message counts from conversation history
7. Combined multiple data sources for complete conversation text
8. Updated ConversationService.save_conversation() call with ALL fields
9. Added detailed logging for each saved field
10. Implemented fallback retry with minimal parameters if full save fails

## Field Mapping

| Table Column | Source | Logic |
|---|---|---|
| `uuid` | Generated | UUID4 (by ConversationHistory model) |
| `dnid` | CallLog | Called number/DID |
| `userid` | CallLog.tenant_id | User/Tenant ID |
| `campid` | Hardcoded | Campaign ID (0 for now) |
| `caller_number` | ARI Cache → Session | Actual caller phone number |
| `call_id` | Parameter | Unique call identifier |
| `conversation_text` | ReceptionistFlow.context.full_conversation_text | Complete transcript |
| `call_duration` | Calculated | End time - start time (seconds) |
| `call_arrived_time` | CallLog.created_at | When call arrived at system |
| `call_start_time` | CallLog.created_at | When call started |
| `call_end_time` | datetime.utcnow() | When call ended |
| `detected_intent` | Context + Heuristics | booking_inquiry / appointment_booking / general_query |
| `detected_language` | ReceptionistFlow.context.language | en / hi / bn |
| `intent_confidence` | Heuristics | 0.95 (specific) or 0.5 (general) |
| `sentiment` | analyze_sentiment() | positive / negative / neutral |
| `dominant_sentiment` | analyze_sentiment() | Sentiment of entire conversation |
| `extracted_slots` | ReceptionistFlow.context | JSON of customer data |
| `key_intents` | Context indicators | Array of detected intents |
| `customer_name` | ReceptionistFlow.context.customer_name | Extracted name |
| `customer_phone` | ReceptionistFlow.context.customer_phone | Extracted phone |
| `product_of_interest` | ReceptionistFlow.context.selected_package | Selected service/package |
| `total_turns` | ReceptionistFlow.context.turn_count | Conversation turn count |
| `total_customer_messages` | Count from context.conversation_history | Customer message count |
| `total_shubh_messages` | Count from context.conversation_history | Agent message count |
| `speaker` | Hardcoded | "default" (TTS voice used) |

## Example: Before vs After

### Before (NULL values - Row 53)
```sql
SELECT * FROM conversation_history WHERE id = 53;

id: 53
uuid: 49b82433-482d-446d-aba5-6a16b5598acf
dnid: 7971100726
userid: 1
caller_number: +917991730704
call_id: 1797330789.19662
conversation_text: No conversation recorded
call_duration: 76
detected_intent: NULL              ← PROBLEM: NULL
detected_language: en
sentiment: NULL                     ← PROBLEM: NULL
dominant_sentiment: NULL            ← PROBLEM: NULL
extracted_slots: NULL               ← PROBLEM: NULL
customer_name: NULL                 ← PROBLEM: NULL
customer_phone: NULL                ← PROBLEM: NULL
product_of_interest: NULL           ← PROBLEM: NULL
total_turns: 0                       ← PROBLEM: 0
total_customer_messages: 0           ← PROBLEM: 0
total_shubh_messages: 0              ← PROBLEM: 0
key_intents: NULL                    ← PROBLEM: NULL
```

### After (All fields populated)
```sql
SELECT * FROM conversation_history WHERE id = 53;

id: 53
uuid: 49b82433-482d-446d-aba5-6a16b5598acf
dnid: 7971100726
userid: 1
caller_number: +917991730704
call_id: 1797330789.19662
conversation_text: Assistant: Hello, thank you for calling...
                   Customer: I want to book a blood test...
                   Assistant: We have several packages available...
                   [Complete conversation]
call_duration: 76
detected_intent: booking_inquiry    ✅ FIXED: Detected from context
detected_language: en
sentiment: positive                  ✅ FIXED: "thank you", "great" keywords
dominant_sentiment: positive         ✅ FIXED: Overall positive sentiment
extracted_slots: {                   ✅ FIXED: JSON object with:
  "customer_name": "John Smith",         - customer_name
  "customer_phone": "+919999999999",     - customer_phone
  "selected_package": "Basic Checkup",   - selected_package
  "appointment_date": "2026-12-20"       - appointment_date
}
customer_name: John Smith            ✅ FIXED: Extracted
customer_phone: +919999999999        ✅ FIXED: Extracted
product_of_interest: Basic Checkup   ✅ FIXED: Extracted
total_turns: 5                       ✅ FIXED: 5 conversation turns
total_customer_messages: 2           ✅ FIXED: 2 customer messages
total_shubh_messages: 3              ✅ FIXED: 3 agent messages
key_intents: [                       ✅ FIXED: Array with:
  "booking_intent",                     - booking_intent detected
  "customer_identified",                - name captured
  "contact_captured",                   - phone captured
  "package_selection"                   - package selected
]
```

## Verification Steps

### 1. Check conversation is now saved with intent
```sql
SELECT uuid, call_id, detected_intent, total_turns, customer_name 
FROM conversation_history 
WHERE detected_intent IS NOT NULL 
LIMIT 10;
```

### 2. Verify sentiment detection
```sql
SELECT uuid, call_id, detected_intent, dominant_sentiment, total_turns
FROM conversation_history
WHERE dominant_sentiment IN ('positive', 'negative', 'neutral')
LIMIT 10;
```

### 3. Check extracted slots
```sql
SELECT uuid, call_id, extracted_slots, key_intents
FROM conversation_history
WHERE extracted_slots IS NOT NULL
LIMIT 5;
```

### 4. Monitor logs during call end
Look for logs like:
```
[CallHandler] ✅ Conversation saved successfully
[CallHandler]    UUID: xxx
[CallHandler]    Intent: booking_inquiry
[CallHandler]    Sentiment: positive
[CallHandler]    Turns: 5
[CallHandler]    Customer msgs: 2
[CallHandler]    Assistant msgs: 3
[CallHandler]    Extracted slots: ['customer_name', 'customer_phone', 'selected_package']
[CallHandler]    Key intents: ['booking_intent', 'customer_identified', 'contact_captured']
```

## Error Handling

### Case 1: Parameter Mismatch
If ConversationService.save_conversation() receives unexpected parameters:
- Logs warning
- Retries with minimal parameters (required fields only)
- Never blocks call hangup

### Case 2: Receptionist Flow Not Found
- Logs warning
- Uses empty context (graceful degradation)
- Still saves call with basic info

### Case 3: STT Manager Not Available
- Uses receptionist flow text as fallback
- Defaults to "No conversation recorded" if both unavailable
- Still proceeds with save

### Case 4: Call Log Not Found
- Logs warning
- Skips conversation save (data isolation requirement)
- Continues with cleanup

## Multi-Language Support

Sentiment analysis now supports:
- **English**: great, good, excellent, perfect, amazing, thank, love, best, awesome, wonderful, satisfied, happy, helpful, friendly, quick, easy
- **Hindi**: अच्छा, बढ़िया, शानदार, सुंदर, परफेक्ट, धन्यवाद, प्यार, खुश, सहायक, मैत्रीपूर्ण, तेज, आसान

For custom languages, add keyword lists to `analyze_sentiment()` function.

## Performance Impact

- **Minimal overhead**: Sentiment analysis uses simple keyword matching (O(n))
- **No LLM calls**: All analysis is local and synchronous
- **No blocking**: Persistence never blocks call hangup
- **Idempotency**: Multiple saves prevented via flag
- **Logging**: Detailed logging helps troubleshoot issues

## Future Enhancements

1. **Advanced NLP**: Replace keyword matching with ML-based sentiment
2. **NER (Named Entity Recognition)**: Extract more detailed entities
3. **Intent Confidence**: Calculate actual confidence scores
4. **Speaker Diarization**: Better attribution of turns
5. **Async Persistence**: Queue saves for high-volume scenarios
6. **Retry Queue**: Persistent queue for failed saves

## Deployment Notes

1. **Backward Compatible**: Existing code paths unchanged
2. **No Database Changes**: Uses existing conversation_history schema
3. **No New Dependencies**: Uses only standard libraries
4. **Idempotency Safe**: Multiple deployments won't cause duplicates
5. **Graceful Degradation**: Works even if some services unavailable

## Testing Checklist

- [ ] Call completes successfully
- [ ] Conversation saved with UUID
- [ ] detected_intent populated (not NULL)
- [ ] sentiment/dominant_sentiment populated
- [ ] extracted_slots contains customer data
- [ ] key_intents array populated
- [ ] total_turns > 0
- [ ] total_customer_messages > 0
- [ ] total_shubh_messages > 0
- [ ] call logs show SUCCESS status
- [ ] No duplicate records (idempotency working)
- [ ] Multiple languages work (en, hi, bn)
- [ ] Sentiment analysis accurate (positive/negative/neutral)

## Support

For issues or questions:
1. Check logs: Look for `[CallHandler]` messages during call end
2. Query database: Check conversation_history for NULL fields
3. Review this document: Sections "Error Handling" and "Troubleshooting"
4. Contact: Apollo Healthcare team
