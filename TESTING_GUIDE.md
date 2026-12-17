# Conversation Persistence Fix - Testing Guide

## Quick Test (5 minutes)

### 1. Run a Test Call
```bash
# In production environment, make a test call:
# - Call the system
# - Say "I want to book a blood test"
# - Provide name and phone when asked
# - Say "confirm" or "yes" to complete booking
# - Let the call end naturally
```

### 2. Check Application Logs
```bash
# Look for these log messages during call end:
[CallHandler] 💾 Saving complete conversation history with all metadata...
[CallHandler] ✅ Conversation saved successfully
[CallHandler]    UUID: xxx-xxx-xxx
[CallHandler]    Intent: booking_inquiry
[CallHandler]    Sentiment: positive
[CallHandler]    Turns: 5
```

### 3. Query Database
```sql
-- Check the latest conversation saved
SELECT * FROM conversation_history 
ORDER BY created_at DESC 
LIMIT 1;

-- Expected: All fields populated (not NULL)
```

### 4. Verify Key Fields
```sql
-- Check if NULL fields are fixed
SELECT 
  call_id,
  detected_intent,
  sentiment,
  dominant_sentiment,
  total_turns,
  customer_name,
  extracted_slots,
  key_intents
FROM conversation_history
WHERE call_id = '<your_test_call_id>';

-- Expected output:
-- call_id | booking_inquiry | null | positive | 5 | John | {...} | [...]
```

## Detailed Test Scenarios

### Scenario 1: Booking Inquiry (Complete)
```
Expected Results:
  ✅ detected_intent = "booking_inquiry"
  ✅ customer_name = "John Smith" (name extracted)
  ✅ customer_phone = "+919999999999" (phone extracted)
  ✅ product_of_interest = "Basic Checkup" (service selected)
  ✅ total_turns > 0 (conversation tracked)
  ✅ total_customer_messages > 0
  ✅ total_shubh_messages > 0
  ✅ key_intents includes: ["booking_intent", "customer_identified", "contact_captured"]
  ✅ dominant_sentiment = "positive" (positive language used)
  ✅ extracted_slots contains all collected data as JSON

Query:
  SELECT detected_intent, sentiment, total_turns, customer_name 
  FROM conversation_history 
  WHERE call_id = '<call_id>';
  
  Expected:
  booking_inquiry | null | 5 | John Smith
```

### Scenario 2: Appointment Booking
```
Expected Results:
  ✅ detected_intent = "appointment_booking"
  ✅ appointment_date is captured
  ✅ key_intents includes "appointment_scheduled"

Query:
  SELECT detected_intent, extracted_slots 
  FROM conversation_history 
  WHERE call_id = '<call_id>';
  
  Expected:
  appointment_booking | {"appointment_date":"2026-12-20",...}
```

### Scenario 3: General Query (No Booking)
```
Expected Results:
  ✅ detected_intent = "general_query"
  ✅ customer_name may be NULL
  ✅ customer_phone may be NULL
  ✅ total_turns > 0 (conversation still tracked)
  ✅ dominant_sentiment = "neutral" or "positive"

Query:
  SELECT detected_intent, total_turns, dominant_sentiment
  FROM conversation_history 
  WHERE detected_intent = 'general_query';
  
  Expected:
  general_query | 3 | neutral
```

### Scenario 4: Negative Sentiment
```
Expected Results:
  ✅ dominant_sentiment = "negative"
  ✅ Logs show sentiment analysis worked

Keywords that trigger negative sentiment:
  - "bad", "terrible", "horrible", "poor", "awful", "hate", "angry", 
    "frustrated", "upset", "disappointed", "slow", "complicated", 
    "difficult", "expensive", "waste", "scam"

Test: Call and say something negative like:
  "Your service is terrible and expensive"
  
Expected sentiment: "negative"
```

### Scenario 5: Hindi Language Support
```
Expected Results:
  ✅ detected_language = "hi"
  ✅ Sentiment keywords in Hindi work:
    - Positive: अच्छा, बढ़िया, शानदार, खुश
    - Negative: बुरा, भयानक, निराश, कठिन

Test: Run test call in Hindi
  
Query:
  SELECT detected_language, dominant_sentiment 
  FROM conversation_history 
  WHERE detected_language = 'hi' 
  LIMIT 1;
```

## Verification Checklist

### During Call
- [ ] Call initiates without errors
- [ ] Speech is recognized and transcribed
- [ ] AI responds appropriately
- [ ] Booking flow works (if applicable)
- [ ] Call ends naturally or via hangup

### After Call Ends
- [ ] No errors in logs (check for exceptions)
- [ ] See "[CallHandler] ✅ Conversation saved successfully" log
- [ ] UUID is logged
- [ ] Intent is logged (not NULL)
- [ ] Sentiment is logged

### Database Queries
- [ ] conversation_history has new row (count increased)
- [ ] detected_intent is NOT NULL
- [ ] dominant_sentiment is NOT NULL
- [ ] total_turns > 0
- [ ] extracted_slots contains data (if collected)
- [ ] key_intents array is not empty (if applicable)
- [ ] customer_name populated (if provided)
- [ ] customer_phone populated (if provided)
- [ ] conversation_text is complete (not "No conversation recorded")

### SQL Query for Full Verification

```sql
-- Run this to verify the fix works
SELECT 
  id,
  uuid,
  call_id,
  detected_intent,
  dominant_sentiment,
  total_turns,
  total_customer_messages,
  total_shubh_messages,
  customer_name,
  customer_phone,
  extracted_slots,
  key_intents,
  conversation_text,
  CASE 
    WHEN detected_intent IS NOT NULL THEN '✅ Has Intent'
    ELSE '❌ NULL Intent'
  END as intent_check,
  CASE 
    WHEN dominant_sentiment IS NOT NULL THEN '✅ Has Sentiment'
    ELSE '❌ NULL Sentiment'
  END as sentiment_check,
  CASE 
    WHEN total_turns > 0 THEN '✅ Has Turns'
    ELSE '❌ No Turns'
  END as turns_check,
  CASE
    WHEN conversation_text NOT LIKE 'No conversation%' THEN '✅ Full Text'
    ELSE '❌ Empty Text'
  END as text_check
FROM conversation_history 
WHERE created_at > DATE_SUB(NOW(), INTERVAL 1 HOUR)
ORDER BY created_at DESC 
LIMIT 10;

-- Expected: All check columns show ✅
```

## Troubleshooting

### Issue: detected_intent still NULL

**Possible Causes:**
1. ConversationContext not initialized properly
2. Receptionist flow not running
3. Exception in intent detection logic

**Debug Steps:**
```sql
-- Check if context data was collected
SELECT extracted_slots, total_turns, conversation_text 
FROM conversation_history 
WHERE call_id = '<call_id>';

-- Check logs for errors
grep "detected_intent\|Error\|Exception" <log_file>
```

### Issue: sentiment always NULL or "neutral"

**Possible Causes:**
1. Conversation text doesn't contain sentiment keywords
2. Sentiment analysis function not called
3. Language not detected correctly

**Debug Steps:**
```python
# Test sentiment analysis directly
from src.handlers.call_handler import analyze_sentiment

test_text = "Great service, thank you so much!"
result = analyze_sentiment(test_text, "en")
print(result)  # Should be ("positive", {...})
```

**Sentiment Keywords to Test:**
```
Positive test:
  "Thank you, this is great and amazing"
  → Should be "positive"

Negative test:
  "This is terrible and awful"
  → Should be "negative"

Neutral test:
  "Tell me about your services"
  → Should be "neutral"
```

### Issue: extracted_slots is NULL or empty

**Possible Causes:**
1. Customer data not collected during conversation
2. Context fields not populated
3. Exception in slot extraction

**Debug Steps:**
```sql
-- Check if any customer data was collected
SELECT customer_name, customer_phone, product_of_interest, appointment_date
FROM conversation_history 
WHERE call_id = '<call_id>';

-- If all NULL, customer data wasn't collected during call
```

### Issue: total_turns is 0

**Possible Causes:**
1. Conversation history not being tracked
2. turn_count not incremented
3. Context reset before save

**Debug Steps:**
```python
# Check conversation history during call
# Add debug logs in receptionist_flow.py:
logger.info(f"Turn count: {self.context.turn_count}")
logger.info(f"Conversation history: {self.context.conversation_history}")
```

### Issue: Duplicate conversations saved

**Solution:** Idempotency guard should prevent duplicates
```sql
-- Check for duplicates
SELECT call_id, COUNT(*) as count
FROM conversation_history
GROUP BY call_id
HAVING count > 1;

-- If you see duplicates, they're from before the fix
-- After fix, each call_id should appear exactly once
```

## Performance Testing

### Test Multiple Concurrent Calls

```bash
# Simulate 10 concurrent calls
for i in {1..10}; do
  # Trigger call
  curl -X POST http://localhost:8118/api/call/initiate \
    -H "Content-Type: application/json" \
    -d '{"did":"7971100726"}' &
done
wait

# Check database
SELECT COUNT(*) as total_conversations,
       COUNT(CASE WHEN detected_intent IS NOT NULL THEN 1 END) as with_intent
FROM conversation_history
WHERE created_at > DATE_SUB(NOW(), INTERVAL 10 MINUTE);

# Expected: total_conversations = 10, with_intent = 10
```

### Check Database Performance

```sql
-- Verify indexes are working
EXPLAIN SELECT * FROM conversation_history 
WHERE detected_intent = 'booking_inquiry' 
AND created_at > DATE_SUB(NOW(), INTERVAL 1 DAY);

-- Should show index usage (key != NULL)
```

## Rollback Steps (If Needed)

If you need to revert the changes:

1. **Restore previous version of call_handler.py:**
   ```bash
   git checkout src/handlers/call_handler.py
   ```

2. **Restart application:**
   ```bash
   systemctl restart apollo-healthcare-ai
   # or
   python main.py
   ```

3. **Verify rollback:**
   ```sql
   -- New conversations will have NULL fields again
   SELECT detected_intent, dominant_sentiment 
   FROM conversation_history 
   WHERE created_at > NOW() - INTERVAL 5 MINUTE;
   ```

## Success Criteria

✅ **All tests pass if:**

1. ✅ Conversations have NON-NULL detected_intent
2. ✅ Conversations have NON-NULL dominant_sentiment
3. ✅ total_turns > 0 for all conversations
4. ✅ Booking inquiries have customer data extracted
5. ✅ key_intents array contains detected intents
6. ✅ No duplicate records (call_id is unique)
7. ✅ Logs show successful saves with all details
8. ✅ Call handling not blocked by persistence
9. ✅ Error handling works (graceful degradation)
10. ✅ Multi-language support works (en, hi, bn)

## Support Resources

- **Full Documentation**: See `CONVERSATION_PERSISTENCE_FIX.md`
- **Flow Diagram**: See `CONVERSATION_FLOW_DIAGRAM.txt`
- **Summary**: See `CHANGES_SUMMARY.txt`
- **Logs**: Check application logs for `[CallHandler]` messages
- **Database**: Query `conversation_history` table directly

## Next Steps

After confirming fix works:
1. Monitor production for 24 hours
2. Check data quality metrics:
   - % conversations with intent detected
   - % conversations with sentiment analyzed
   - % conversations with customer data extracted
3. Gather feedback from operations team
4. Document any edge cases or improvements needed
