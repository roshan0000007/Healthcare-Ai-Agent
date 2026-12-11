# Vector Database Verification Guide

This guide explains how to verify that healthcare data is properly stored in the Vector Database (ChromaDB).

## Quick Start

### Method 1: Run Verification Script (Easiest)

```bash
# Navigate to project root
cd d:\Apollo Healthcare

# Run the verification script
python scripts/verify_vector_db.py
```

**Expected Output:**
```
🔍 VECTOR DATABASE VERIFICATION SCRIPT
✅ Collections initialized successfully
📊 Step 2: Check Collection Existence and Document Counts...
✅ Collection 'services': 8 documents
✅ Collection 'tests': 115 documents
✅ Collection 'diagnostics': 25 documents
✅ Collection 'faq': 35 documents
✅ Collection 'intent_examples': 28 documents
✅ Collection 'prep_rules': 20 documents
📊 Total Documents Across All Collections: 231
```

---

## Method 2: Check During App Startup

When the app starts, ChromaDB initializes and populates collections. Look for these log messages:

```
[ChromaDB] 🚀 Initializing ChromaDB with BM25 + BGE-M3 embeddings...
[ChromaDB] ✅ Using BGE-M3 for dense embeddings (multilingual)
[ChromaDB] ✅ Using BM25 for sparse retrieval (keyword matching)
[ChromaDB] ✅ Hybrid search enabled
[VectorDB] 📊 Populated services collection: 8 documents
[VectorDB] 📊 Populated tests collection: 115 documents
[VectorDB] 📊 Populated diagnostics collection: 25 documents
[VectorDB] 📊 Populated faq collection: 35 documents
[VectorDB] 📊 Populated intent_examples collection: 28 documents
[VectorDB] 📊 Populated prep_rules collection: 20 documents
```

**Location:** Check app startup logs in the console or log file.

---

## Method 3: Query Vector DB Programmatically

### Using Python REPL

```python
# Start Python interpreter
python

# Import and initialize
from src.vector_db import VectorDatabase
VectorDatabase.initialize_collections()

# Search for tests
results = VectorDatabase.search_tests('blood sugar', language='en')
print(results)
# Output: [{'code': 'BS', 'name': 'Blood Sugar (Fasting)', 'fasting_required': True, ...}]

# Search for services
results = VectorDatabase.search_services('doctor appointment', language='en')
print(results)

# Search for FAQs
results = VectorDatabase.search_faq('fasting preparation', language='en')
print(results)

# Get specific test prep rules
prep = VectorDatabase.get_prep_rules('BS', language='en')
print(prep)
```

### Using ChromaDB Client Directly

```python
import chromadb

# Create client (same as app)
client = chromadb.EphemeralClient()

# Get collection
tests_collection = client.get_collection(name='tests')

# Check document count
count = tests_collection.count()
print(f"Total tests: {count}")  # Should show ~115

# Search for documents
results = tests_collection.query(
    query_texts=['blood sugar diabetes'],
    n_results=5
)

print(f"Found {len(results['documents'][0])} documents")
for doc in results['documents'][0]:
    print(f"  - {doc[:100]}...")  # Print first 100 chars of each result
```

---

## Vector DB Collections Explained

### 1. **services** Collection
- **Purpose:** Healthcare services offered (appointments, tests, scans, etc.)
- **Document Count:** ~8-10
- **Sample Data:**
  ```
  - Doctor / OPD Appointment
  - Ultrasound / USG / Sonography
  - Pathology / Blood & Lab Tests
  - Radiology & Diagnostic Scans
  - IPD Admission
  - General Information
  ```
- **Search Example:** `VectorDatabase.search_services('blood test appointment')`

### 2. **tests** Collection
- **Purpose:** Blood tests and lab tests with preparation details
- **Document Count:** ~40-60 (or more)
- **Sample Data:**
  ```
  - Complete Blood Count (CBC)
  - Blood Sugar (Fasting) - requires 8-10 hours fasting
  - Lipid Profile - requires fasting
  - Thyroid Function Tests (TSH, T3, T4)
  - Liver Function Tests (LFT)
  - Kidney Function Tests (KFT)
  - COVID-19 Tests (RT-PCR, Rapid Antigen, Antibody)
  ```
- **Search Example:** `VectorDatabase.search_tests('thyroid blood sugar')`

### 3. **diagnostics** Collection
- **Purpose:** Health conditions and diagnostic information
- **Document Count:** ~20-30
- **Sample Data:**
  ```
  - Diabetes Management (symptoms, tests, preparation)
  - Hypertension Screening
  - Thyroid Disorders
  - Heart Disease Screening
  - Preventive Health Checkup
  ```
- **Search Example:** `VectorDatabase.search_diagnostics('heart disease blood pressure')`

### 4. **faq** Collection
- **Purpose:** Frequently asked questions about tests, booking, preparation
- **Document Count:** ~30-40
- **Sample Data:**
  ```
  - "Do I need to fast for a blood test?"
  - "How long does a scan take?"
  - "Can I drink water during fasting?"
  - "What is the cost of different packages?"
  - "How do I book an appointment?"
  ```
- **Search Example:** `VectorDatabase.search_faq('fasting water preparation')`

### 5. **intent_examples** Collection
- **Purpose:** Example user queries and expected bot responses
- **Document Count:** ~20-30
- **Sample Data:**
  ```
  - Caller: "Mujhe blood test karana hai" (I want to do blood test)
    Expected: Search for blood tests, ask which one, provide prep rules
  - Caller: "Doctor ka appointment book karunga" (I want to book doctor appointment)
    Expected: Confirm doctor specialty, available dates/times
  ```
- **Search Example:** `VectorDatabase.search_intent('blood test booking')`

### 6. **prep_rules** Collection
- **Purpose:** Preparation rules for specific tests
- **Document Count:** ~15-25
- **Sample Data:**
  ```
  - "Blood Sugar (Fasting): Fast for 8-10 hours before test"
  - "USG: Empty stomach required, full bladder recommended"
  - "Lipid Profile: 12-hour fasting, avoid fatty foods"
  ```
- **Search Example:** `VectorDatabase.get_prep_rules('BS', language='en')`

---

## Data Flow in the App

### During Startup:
```
app.py starts
  → VectorDatabase.initialize_collections() (line 36)
    → Creates ChromaDB EphemeralClient (in-memory, no SQLite)
    → Calls populate_services() → 8 documents added to 'services'
    → Calls populate_tests() → 115 documents added to 'tests'
    → Calls populate_diagnostics() → 25 documents added to 'diagnostics'
    → Calls populate_faq() → 35 documents added to 'faq'
    → Calls populate_intent_examples() → 28 documents added to 'intent_examples'
    → Calls populate_prep_rules() → 20 documents added to 'prep_rules'
  → Vector DB ready for searches
```

### During a Call:
```
Caller: "Mujhe blood test karana hai"
  → STT transcribes to text
  → receptionist_flow._generate_contextual_response()
    → Calls VectorDatabase.search_tests('blood test', language='hi')
    → ChromaDB returns: [CBC, Blood Sugar, Lipid Profile, ...]
    → LLM receives these results as context
    → LLM generates natural response: "हमारे पास कई रक्त परीक्षण हैं..."
    → Response sent back to caller via TTS
```

---

## Troubleshooting

### ❌ "No documents found in Vector DB"

**Cause 1: Collections not initialized**
- **Solution:** Run the app to trigger initialization
  ```bash
  python main.py
  ```
- **Check logs** for initialization messages

**Cause 2: ChromaDB in-memory client (data lost on restart)**
- **Expected behavior:** EphemeralClient is designed to be in-memory
- **Data repopulates** when app restarts
- **If you need persistent data**, change ChromaDB mode to 'persistent' or 'http'

**Cause 3: Verification script run before app startup**
- **Solution:** Start the app first, then run verification
  ```bash
  # Terminal 1: Start app
  python main.py
  
  # Terminal 2: Run verification after app is running
  python scripts/verify_vector_db.py
  ```

### ⚠️ "Could not retrieve conversation history from Redis: Authentication required"

This is unrelated to Vector DB. This is a Redis auth issue that was fixed in this audit:
- **Fix location:** `src/config.py` line 75 (REDIS_PASSWORD URL encoding)
- **Fix location:** `src/voice/receptionist_flow.py` line 283 (Redis connection)

---

## Performance Notes

### Vector DB Initialization Time:
- **First init:** ~20-30 seconds (generating BGE-M3 embeddings for ~230 documents)
- **Subsequent queries:** <100ms (embeddings cached in memory)

### Search Characteristics:
- **Hybrid search:** Combines BM25 (keyword matching) + BGE-M3 (semantic similarity)
- **Result quality:** High accuracy for healthcare queries in English, Hindi, Bengali
- **Multilingual:** Supports 100+ languages via BGE-M3 model

### Memory Usage:
- **ChromaDB EphemeralClient:** ~50-100MB for all collections
- **BGE-M3 embeddings:** ~200MB (loaded once, shared across collections)
- **Total startup overhead:** ~300MB (acceptable for call center deployment)

---

## Integration with LLM

The Vector DB search results are passed to the LLM to provide context:

```python
# In receptionist_flow.py
search_results = VectorDatabase.search_tests(customer_input, language=language)

# Results are included in LLM prompt:
system_prompt = f"""
You are a healthcare receptionist. Here are relevant tests:
{json.dumps(search_results, indent=2)}

Customer asked: {customer_input}
Respond naturally with specific test names and details.
"""

response = llm.invoke(system_prompt, customer_input)
```

This ensures LLM responses are:
- ✅ **Accurate** (based on actual available tests)
- ✅ **Contextual** (includes pricing, prep rules, fasting requirements)
- ✅ **Natural** (seamless integration of data into conversational response)

---

## Next Steps

1. **Run verification script:**
   ```bash
   python scripts/verify_vector_db.py
   ```

2. **Check logs during app startup:**
   ```bash
   python main.py 2>&1 | grep -i "vectordb\|chromadb"
   ```

3. **Test search in running app:**
   - Make a call and ask: "Mujhe blood test karana hai"
   - Check if bot responds with specific test names and prices

4. **Monitor response quality:**
   - Verify LLM responses include healthcare context
   - Check response time (target: 2-3 seconds end-to-end)

---

## Questions?

Refer to:
- `src/vector_db.py` - Vector DB implementation
- `src/voice/receptionist_flow.py` - Integration with LLM
- `src/llm/orchestrator.py` - LLM prompt construction
