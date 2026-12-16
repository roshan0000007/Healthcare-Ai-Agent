# End-to-End Verification Guide

Complete testing guide for Healthcare AI Agent with all 4 audit fixes.

## Quick Test Checklist

- [ ] **Redis Auth**: No "Authentication required" errors in logs
- [ ] **Continuous Speech**: Caller can speak >15s without cutoff
- [ ] **Vector DB Context**: LLM responses include specific test/package names
- [ ] **Response Time**: 2-3s end-to-end (STT + LLM + TTS)

---

## Test Setup

### 1. Start the Application

```bash
cd d:\Apollo Healthcare
python main.py
```

**Expected startup logs:**
```
[STTManager] Initialized: provider=sarvam, language=en
[STTManager] 🔧 Noise cancellation pipeline pre-initialized (reused across calls)
[ChromaDB] ✅ Using BGE-M3 for dense embeddings (multilingual)
[VectorDB] 📊 Populated tests collection: 115 documents
[VectorDB] 📊 Populated services collection: 8 documents
```

### 2. Verify Vector DB Data

Before making calls, run the verification script:

```bash
python scripts/verify_vector_db.py
```

**Expected output:**
```
✅ Collection 'services': 8 documents
✅ Collection 'tests': 115 documents
✅ Collection 'diagnostics': 25 documents
✅ Collection 'faq': 35 documents
✅ Collection 'intent_examples': 28 documents
✅ Collection 'prep_rules': 20 documents
📊 Total Documents Across All Collections: 231
```

---

## Test 1: Redis Authentication Fix

### Objective
Verify Redis connection works without "Authentication required" errors despite `REDIS_PASSWORD=Seatech@123` containing special characters.

### Steps

1. **Monitor logs during app startup:**
   ```bash
   python main.py 2>&1 | grep -i "redis"
   ```

2. **Expected logs (NO authentication errors):**
   ```
   [Redis] Connecting to localhost:6379 (DB: 0)
   [Redis] ✅ Connection successful
   [SessionManager] ✅ Session created successfully
   ```

3. **If you see "Authentication required":**
   - Verify `.env` has `REDIS_PASSWORD=Seatech@123` (raw, not URL-encoded)
   - Verify `config.py` line 75 uses `quote_plus()` to encode password
   - Verify `receptionist_flow.py` line 283 builds Redis URL with encoding
   - Restart app and check again

### Verification Success Criteria
✅ No "Authentication required" errors in logs
✅ Redis connection established on startup
✅ Session history saved to Redis successfully

---

## Test 2: Continuous Utterance Capture Without Hard Cutoff

### Objective
Verify caller can speak >15 seconds without being cut off, while VAD detects active speech.

### Steps

1. **Make a test call to the system**

2. **Caller action:** Speak for 20+ seconds about health symptoms
   - Example: "Mujhe last week se fever aa raha hai, aur body pain bhi ho raha hai. Mera temperature 101 degree ho gaya tha kl. Mujhe kya test karana chahiye?"
   - (I've had fever for the past week and body pain too. My temperature was 101 degrees yesterday. What test should I get?)

3. **Monitor logs** while caller is speaking:
   ```bash
   python main.py 2>&1 | grep -i "utterance\|speech\|vad"
   ```

4. **Expected log sequence:**
   ```
   [ConvOrch] 🎤 Waiting for utterance (min=300ms, silence=800ms, max=30000ms)
   [ConvOrch]    ⚠️ CONTINUOUS SPEECH MODE: Will allow caller to speak beyond 15s if VAD detects speech
   [ConvOrch] ✅ Audio detected! (XXX frames, 5000ms)
   [ConvOrch] 📈 New frames: 100 → 200 frames   # Frames increasing = caller still speaking
   [ConvOrch]    ✅ Long utterance detected (20000ms) but VAD shows active speech - CONTINUE LISTENING
   [ConvOrch] 📈 New frames: 200 → 300 frames   # Still accumulating
   [ConvOrch] ✅ Utterance complete: 20500ms speech + 850ms silence   # Only returns on silence timeout
   ```

5. **If you see old behavior:**
   ```
   [ConvOrch] ✅ Long speech detected: 15000ms (returning without silence), XXX bytes  # ❌ WRONG
   ```
   - Verify `conversation_orchestrator.py` line 155-220 has the new code
   - Check that VAD status is being checked (`has_active_speech`)
   - Restart app

### Verification Success Criteria
✅ Caller can speak 20+ seconds without being cut off
✅ Logs show "CONTINUE LISTENING" for long utterances
✅ System returns only after 550-700ms silence detected
✅ No hard 15s cutoff applied while VAD detects speech

---

## Test 3: STT Processor & Noise Pipeline Pre-Initialization

### Objective
Verify noise cancellation pipeline is initialized once at startup and reused across calls, reducing per-utterance overhead.

### Steps

1. **Monitor app startup:**
   ```bash
   python main.py 2>&1 | grep -i "noise\|pipeline"
   ```

2. **Expected startup log (should appear ONCE, at beginning):**
   ```
   [STTManager] 🔧 Noise cancellation pipeline pre-initialized (reused across calls)
   ```

3. **Make multiple test calls and monitor STT logs:**
   ```bash
   python main.py 2>&1 | grep "Using pre-initialized noise pipeline"
   ```

4. **Expected per-call logs (should NOT recreate pipeline):**
   ```
   [STTProcessor] Using pre-initialized noise pipeline
   [STTProcessor] ✅ Noise cancellation applied @ 8kHz:
   [STTProcessor]    ├─ Has Speech: True
   [STTProcessor]    ├─ VAD Confidence: 0.95
   ```

5. **If you see pipeline being recreated per call:**
   ```
   [STTProcessor] Created on-demand noise pipeline (slower fallback)  # ❌ WRONG
   ```
   - Verify `stt_manager.py` line 73-93 creates `self.noise_pipeline` at init
   - Verify `stt_processor.py` line 54-62 accepts `noise_pipeline` parameter
   - Verify pipeline is being passed to both `processor` and `batch_processor`
   - Restart app

### Performance Verification
- **Before fix:** ~100ms per-utterance overhead for pipeline init
- **After fix:** <5ms reuse overhead
- **Expected total STT time:** 1-2 seconds (mostly Sarvam API network latency)

### Verification Success Criteria
✅ Noise pipeline initialized once at startup
✅ Same pipeline instance reused across all calls
✅ Logs show "Using pre-initialized noise pipeline" for each utterance
✅ No "Created on-demand" messages in logs

---

## Test 4: Vector DB Grounding in LLM Responses

### Objective
Verify LLM responses include specific healthcare data from Vector DB (test names, prices, preparation rules) rather than generic responses.

### Steps

1. **Make a test call and ask about healthcare services**

2. **Caller queries (try these sequentially):**

   **Query A (English):** "I want to do a blood test"
   ```
   Expected response: "Great! We have several blood tests available. 
   The most common are Complete Blood Count (CBC), Blood Sugar testing, 
   and Lipid Profile screening. Which one interests you?"
   ```
   ✅ Response includes **specific test names from Vector DB**
   ❌ Bad: "Let me help you with a blood test"

   **Query B (Hindi):** "Mujhe blood sugar check karana hai" (I want blood sugar test)
   ```
   Expected response: "Perfect! We have Blood Sugar (Fasting) test 
   which requires 8-10 hours fasting. It costs ₹300 and helps detect 
   diabetes early. Would you like to proceed with booking?"
   ```
   ✅ Response includes **test name, fasting requirements, pricing**
   ❌ Bad: "I can help with that"

   **Query C (FAQ):** "Kya khali pet test karana padega?" (Do I need to fast?)
   ```
   Expected response: "Yes, that's a good question! For most blood tests, 
   we do recommend fasting for 8-10 hours. So ideally, avoid food and water 
   from midnight if you're getting tested in the morning."
   ```
   ✅ Response includes **specific preparation rules from FAQ**
   ❌ Bad: "It depends on the test"

3. **Monitor logs during response generation:**
   ```bash
   python main.py 2>&1 | grep -i "vector\|search\|context"
   ```

4. **Expected log sequence:**
   ```
   [ReceptionistFlow] 🔍 Searching Vector DB for healthcare context...
   [ReceptionistFlow]    ✅ Found 3 relevant tests
   [ReceptionistFlow]       - Complete Blood Count (CBC)
   [ReceptionistFlow]       - Blood Sugar (Fasting)
   [ReceptionistFlow]       - Lipid Profile
   [ReceptionistFlow]    ✅ Found 2 relevant packages
   [ReceptionistFlow]       - Pathology / Blood & Lab Tests
   [ReceptionistFlow]    ✅ Found 2 FAQ matches
   [ReceptionistFlow] 🔍 Vector DB context prepared (7 items)
   [ReceptionistFlow] 🤖 Calling LLM with context:
   [ReceptionistFlow]    ├─ Vector DB context: 1250 chars
   [ConversationManager] 🔄 Processing message:
   [ConversationManager]    ├─ Caller text: 'blood sugar test'
   [ConversationManager] ✅ Generated response: 'Perfect! We have Blood Sugar...'
   ```

5. **If Vector DB search is not happening:**
   ```
   [ReceptionistFlow] 🔍 Searching Vector DB for healthcare context...  # ❌ Missing
   ```
   - Verify `receptionist_flow.py` line 328+ has Vector DB search code
   - Verify `vector_db.py` is imported and callable
   - Verify test/service collections are populated (run verification script)
   - Restart app

### Response Quality Check

**Check 1: Specificity**
- ✅ Response mentions actual test/package names (not generic)
- ✅ Includes pricing if relevant
- ✅ Mentions preparation requirements
- ❌ Generic: "Let me help you with that"
- ❌ Generic: "I can search for that for you"

**Check 2: Context Awareness**
- ✅ Response acknowledges customer's specific need
- ✅ Suggests relevant alternatives
- ✅ Provides actionable next steps
- ❌ Loss: One-size-fits-all responses
- ❌ Loss: No follow-up options

**Check 3: Natural Language**
- ✅ Warm, conversational tone
- ✅ Short sentences suitable for voice
- ✅ No markdown, lists, or symbols
- ❌ Bad: Robotic delivery
- ❌ Bad: Long paragraphs
- ❌ Bad: Bullet points or formatting

### Verification Success Criteria
✅ LLM responses include specific test/package names from Vector DB
✅ Responses include preparation rules and pricing from database
✅ Logs show Vector DB search happening for every query
✅ Responses are warm, natural, and healthcare-specific
✅ No generic responses like "Let me help you with that"

---

## Test 5: Response Time (2-3 Seconds End-to-End)

### Objective
Verify complete call-to-response time is 2-3 seconds (acceptable for real-time calls).

### Steps

1. **Make a test call and measure total time**

2. **Calculate time breakdown:**
   ```
   Caller speaks: "Blood test"
   
   Timeline:
   T0: Caller stops speaking (silence detected)
   T0+100ms: STT processing (Sarvam API)
   T0+1500ms: Transcription received: "Blood test"
   T0+1600ms: Vector DB search (tests, packages, FAQ)
   T0+1800ms: LLM call to Groq
   T0+2300ms: LLM response received
   T0+2400ms: TTS synthesis starts
   T0+3200ms: TTS audio received and RTP transmission starts
   T0+3300ms: Caller hears response
   
   Total end-to-end: ~3.3 seconds
   - Acceptable: 2-4 seconds for healthcare context
   ```

3. **Monitor logs for timing:**
   ```bash
   python main.py 2>&1 | grep -E "STT result|LLM response|TTS result|elapsed|processing_time_ms"
   ```

4. **Expected logs with timing:**
   ```
   [STTProcessor] ✅ Noise cancellation applied @ 8kHz: (elapsed: 150ms)
   [STTManager] ✅ Transcription: 'blood test' (confidence: 0.95)
   [ReceptionistFlow] 🔍 Searching Vector DB (elapsed: 200ms)
   [ConversationManager] ✅ Generated response (elapsed: 500ms)
   [ReceptionistFlow] 🎵 TTS task starting
   [TTS] ✅ Audio converted (elapsed: 800ms)
   [Media] ✅ RTP transmission started
   ```

5. **If response time exceeds 5 seconds:**
   - Check Sarvam STT API latency (network issue)
   - Check Groq LLM API latency (usually <500ms)
   - Verify Vector DB search is not hanging (run verification script)
   - Check system CPU/memory usage

### Timing Breakdown Target
```
Noise Cancellation:  ~100-150ms (now reused, minimal)
STT (Sarvam):       ~1000-1500ms (network, unavoidable)
Vector DB Search:   ~100-200ms (semantic search)
LLM (Groq):         ~300-800ms (depends on response length)
TTS (Sarvam):       ~500-1500ms (depends on response length)
RTP Transmission:   ~100-200ms (network)
─────────────────────────────────
Total:              ~2500-5300ms (acceptable)
```

### Verification Success Criteria
✅ STT processing: 1-2 seconds
✅ Vector DB search: <300ms
✅ LLM response: <1 second
✅ TTS synthesis: 500ms-2s
✅ Total end-to-end: 2-4 seconds

---

## Test 6: Multi-Turn Conversation Context

### Objective
Verify Redis history retrieval works correctly and LLM maintains conversation context across turns.

### Steps

1. **Make a test call with multiple turns:**

   **Turn 1 (Caller):** "I want a blood test"
   ```
   Bot response: "We have Complete Blood Count, Blood Sugar test, 
   and Lipid Profile. Which interests you?"
   ```
   ✅ Vector DB context used

   **Turn 2 (Caller):** "Tell me about blood sugar"
   ```
   Bot response (should reference previous context): "Blood Sugar test 
   is perfect for checking diabetes risk. It requires 8-10 hours fasting 
   and costs ₹300. Ready to book?"
   ```
   ✅ Maintains context from Turn 1

   **Turn 3 (Caller):** "Yes, let's book"
   ```
   Bot response (should reference both previous turns): "Great! 
   I'll schedule your Blood Sugar test. When works best for you?"
   ```
   ✅ Uses full conversation history

2. **Monitor Redis history retrieval:**
   ```bash
   python main.py 2>&1 | grep -i "redis\|conversation_history\|updated_history"
   ```

3. **Expected logs:**
   ```
   Turn 1:
   [ReceptionistFlow] 📋 Retrieved conversation history from Redis: 0 previous messages
   [ReceptionistFlow]    📊 This is the first message (no previous history)
   [ReceptionistFlow] ✅ LLM Response Generated
   [ReceptionistFlow] ✅ Saved updated conversation history to Redis (2 messages)
   
   Turn 2:
   [ReceptionistFlow] 📋 Retrieved conversation history from Redis: 2 previous messages
   [ReceptionistFlow]    📊 Conversation context (last 4 messages):
   [ReceptionistFlow]       [0] user: I want a blood test
   [ReceptionistFlow]       [1] assistant: We have Complete Blood Count...
   [ConversationManager] 📚 Building message context with 2 previous messages
   [ReceptionistFlow] ✅ Saved updated conversation history to Redis (4 messages)
   ```

4. **If Redis errors appear:**
   ```
   [ReceptionistFlow] ⚠️ Could not retrieve conversation history from Redis: Authentication required
   ```
   - Verify `.env` has `REDIS_PASSWORD=Seatech@123`
   - Run Redis connection test:
     ```bash
     python -c "from src.redis.session import init_redis; asyncio.run(init_redis())"
     ```
   - Restart app and try again

### Verification Success Criteria
✅ Conversation history saved to Redis after each turn
✅ History retrieved correctly without auth errors
✅ LLM responses reference previous turns
✅ Context maintained across 3+ turns

---

## Troubleshooting Guide

### Issue: "Authentication required" Redis errors

**Solution:**
1. Check `.env` file: `REDIS_PASSWORD=Seatech@123` (raw, not encoded)
2. Check `config.py` line 75: Uses `quote_plus()` to encode password
3. Verify Redis is running: `redis-cli ping` → `PONG`
4. Restart app: `python main.py`

### Issue: Caller speech gets cut off at 15 seconds

**Solution:**
1. Verify `conversation_orchestrator.py` has latest code (line 155+)
2. Check VAD is reporting active speech in logs
3. If VAD confidence is 0, check audio input quality
4. Restart app

### Issue: LLM responses are generic ("Let me help you with that")

**Solution:**
1. Run Vector DB verification: `python scripts/verify_vector_db.py`
2. Check if Vector DB collections have data
3. Monitor logs for Vector DB search errors
4. Verify `receptionist_flow.py` line 328+ has search code
5. Restart app

### Issue: Response time exceeds 5 seconds

**Solution:**
1. Check network latency to Sarvam/Groq APIs
2. Run test with shorter query to isolate LLM latency
3. Monitor system resources (CPU, memory)
4. Check if Vector DB search is hanging (logs will show it)

### Issue: Vector DB data not found

**Solution:**
1. Run verification script: `python scripts/verify_vector_db.py`
2. Check app startup logs for ChromaDB initialization
3. Data is in-memory (EphemeralClient) - lost on app restart
4. Data is recreated on startup (run app again)
5. If needed, switch to persistent ChromaDB (see config.py CHROMADB_MODE)

---

## Success Criteria Summary

After completing all tests, verify:

### ✅ Redis Authentication
- [ ] No "Authentication required" errors
- [ ] Multi-turn history saved/retrieved
- [ ] Conversation context maintained

### ✅ Continuous Utterance Capture
- [ ] Caller can speak 20+ seconds
- [ ] VAD status checked during capture
- [ ] Only returns on silence timeout
- [ ] No hard 15s cutoff applied

### ✅ STT Performance
- [ ] Noise pipeline initialized once at startup
- [ ] Pipeline reused across calls
- [ ] Per-call overhead minimized
- [ ] Transcription time 1-2 seconds

### ✅ Vector DB Grounding
- [ ] LLM responses include specific test names
- [ ] Responses include prices/preparation rules
- [ ] Vector DB search before every LLM call
- [ ] Healthcare context in every response

### ✅ Response Time
- [ ] Total end-to-end: 2-4 seconds
- [ ] STT: 1-2s, LLM: <1s, TTS: 1-2s
- [ ] No delays or timeouts
- [ ] Caller interruption possible during TTS

---

## Production Testing

For live healthcare calls, additionally verify:

1. **Call Quality:**
   - Audio clarity sufficient for STT accuracy
   - No RTP packet loss or jitter
   - Caller can hear response clearly

2. **Healthcare Accuracy:**
   - Test names match actual offerings
   - Pricing matches current rates
   - Preparation rules are medically correct
   - No sensitive health data logged

3. **User Experience:**
   - Response timing feels natural (not too fast, not delayed)
   - Bot tone is warm and professional
   - Caller feels understood and assisted
   - Booking process is smooth

4. **Reliability:**
   - App stays stable under 50+ concurrent calls
   - No memory leaks over 24-hour operation
   - Database connections recover from failures
   - Error recovery is graceful

---

## Support & Debugging

For detailed logs, run:

```bash
LOG_LEVEL=DEBUG python main.py 2>&1 | tee call.log
```

This creates `call.log` with full debugging information for troubleshooting.

For specific component debugging:

```bash
# Redis only
python main.py 2>&1 | grep Redis

# STT/Noise only
python main.py 2>&1 | grep STT

# Vector DB only
python main.py 2>&1 | grep VectorDB\|ChromaDB\|search

# LLM only
python main.py 2>&1 | grep Conversation\|LLM

# Full RTP audio flow
python main.py 2>&1 | grep RTP\|media\|audio
```
