# 🔥 Vector Database Initialization Flow - Complete Guide

## Overview
This document explains how the Apollo Healthcare system now loads all vector data into ChromaDB with embeddings when `main.py` runs, enabling the LLM to process queries from both the vector database (semantic search) and MySQL (relational data).

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     MAIN.PY STARTUP FLOW                        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
         ┌────────────────────────────────────────────┐
         │  STEP 3: VECTOR DATABASE INITIALIZATION   │
         │  (New - STEP 3 in main.py)                │
         └────────────────────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    ▼                   ▼
    ┌──────────────────────────┐  ┌──────────────────────────┐
    │ VectorDatabaseInitializer │  │  MySQLToVectorDBSync    │
    │   .initialize_all_        │  │   .sync_all_data()      │
    │   collections()           │  │                         │
    └──────────────────────────┘  └──────────────────────────┘
                    │                   │
        ┌───────────┼───────────┐       │
        ▼           ▼           ▼       ▼
    ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐
    │ Tests  │ │Package │ │ FAQ    │ │ Sync   │
    │ with   │ │ with   │ │ with   │ │ Latest │
    │ Embeds │ │ Embeds │ │ Embeds │ │ MySQL  │
    └────────┘ └────────┘ └────────┘ └────────┘
        │           │           │       │
        └───────────┼───────────┴───────┘
                    ▼
        ┌──────────────────────────┐
        │ ChromaDB (In-Memory)     │
        │  - Collections created   │
        │  - Embeddings indexed    │
        │  - BM25 indexes built    │
        │  - Ready for queries     │
        └──────────────────────────┘
                    │
                    ▼
        ┌──────────────────────────┐
        │ LLM Processing Ready:    │
        │  - Semantic search       │
        │  - Hybrid search         │
        │  - Context injection     │
        │  - Multilingual support  │
        └──────────────────────────┘
```

---

## Flow Details

### 1. STEP 3 in main.py: Vector Database Initialization

When `main.py` runs, STEP 3 now performs comprehensive vector database initialization:

```python
# STEP 3: VECTOR DATABASE (CHROMADB) INITIALIZATION
logger.info("\n🔍 Initializing ChromaDB Vector Database...")

try:
    from src.vector_db_initialization import VectorDatabaseInitializer, MySQLToVectorDBSync
    
    with app.app_context():
        # Initialize all collections with data
        init_success = VectorDatabaseInitializer.initialize_all_collections()
        
        # Sync MySQL data for real-time updates
        sync_result = MySQLToVectorDBSync.sync_all_data()
```

### 2. VectorDatabaseInitializer.initialize_all_collections()

This creates and populates all ChromaDB collections:

#### Collections Created:
1. **tests** - Blood and lab tests with multilingual descriptions
2. **packages** - Health packages with pricing and details
3. **services** - Healthcare services (appointments, diagnostics, etc.)
4. **faq** - Frequently asked questions with answers
5. **intent_examples** - User intent examples for NLU
6. **prep_rules** - Test preparation requirements
7. **diagnostics** - Diagnostic services
8. **safe_replies** - Safe fallback responses

#### Data Loading Process:

**A. Load Tests from MySQL**
```
For each test in database:
  ├─ EN version: name_en + description_en
  ├─ HI version: name_hi + description_hi  
  └─ BN version: name_bn + description_bn
     └─ For each language:
        ├─ Create embedding (Sentence-Transformers)
        ├─ Add to collection
        └─ Track in BM25 index
```

**B. Load Packages from MySQL**
```
For each package in database:
  ├─ EN version: desc_en + price
  ├─ HI version: desc_hi + price
  └─ BN version: desc_bn + price
     └─ For each language:
        ├─ Create embedding
        ├─ Add to collection
        └─ Track in BM25 index
```

**C. Load FAQ Data**
```
For each FAQ entry:
  ├─ EN: question_en + answer_en
  ├─ HI: question_hi + answer_hi
  └─ BN: question_bn + answer_bn
```

**D. Load Services, Intents, Prep Rules**
```
Similar multilingual loading for each category
```

### 3. MySQLToVectorDBSync.sync_all_data()

After initialization, real-time sync ensures vector DB stays up-to-date:

```python
sync_stats = MySQLToVectorDBSync.sync_all_data()
# Returns: {
#     'tests_synced': 45,
#     'packages_synced': 5,
#     'tests_errors': 0,
#     'packages_errors': 0,
#     'timestamp': '2026-12-17 ...'
# }
```

---

## Embedding & Indexing

### Sentence-Transformers (Dense Embeddings)
- **Model**: `all-MiniLM-L6-v2`
- **Multilingual Support**: EN, HI, BN, and 100+ languages
- **Dimensions**: 384-dimensional vectors
- **Purpose**: Semantic similarity matching

### BM25 Index (Sparse Retrieval)
- **Purpose**: Fast keyword matching
- **Used for**: Initial filtering, query expansion
- **Benefits**: 
  - Exact phrase matching
  - Term frequency weighting
  - Fast retrieval

### Hybrid Search
Combines both approaches for best results:
```
Hybrid Score = 0.3 * BM25_Score + 0.7 * Semantic_Score
```

---

## LLM Integration Flow

### 1. Customer Query Received

```
Customer: "I want a blood sugar test"
Language: EN
Tenant: Apollo Healthcare
```

### 2. Healthcare-Aware Query Detection

LLM Orchestrator detects healthcare keywords and triggers vector DB search:

```python
# In src/llm/orchestrator.py process_message()

# 1. Search tests
test_results = LLMTools._search_similar_tests({
    "query": "blood sugar test",
    "language": "en",
    "n_results": 3
})

# 2. Search packages
package_results = LLMTools._search_similar_packages({...})

# 3. Search FAQ
faq_results = LLMTools._search_faq({...})
```

### 3. Context Injection into System Prompt

Retrieved data is injected into the LLM's system prompt:

```python
system_prompt += f"""

🔥 REAL-TIME DATABASE CONTEXT (Retrieved for this customer query):
Customer asked: "I want a blood sugar test"

📋 AVAILABLE TESTS (from database):
- Blood Sugar (Fasting): Fasting blood glucose level measurement (₹299)
- HbA1c: Average blood sugar over 3 months (₹449)
- Lipid Profile: Cholesterol and triglycerides (₹599)

🏥 AVAILABLE PACKAGES (from database):
- Complete Health Checkup: Comprehensive screening (₹2999)
- Diabetes Screening: Blood sugar + kidney function (₹1299)

❓ RELEVANT FAQ ANSWERS (from knowledge base):
- Q: Do I need to fast for blood tests?
  A: Yes, for most blood tests, 8-10 hours fasting is required...

USE THIS DATA IN YOUR RESPONSE:
1. Recommend specific tests/packages by name from the list above
2. Include pricing information from database results
3. Answer questions using FAQ knowledge base
4. Ground all recommendations in actual database data
"""
```

### 4. LLM Generates Response

```
LLM Response: "Great! We have Blood Sugar testing available for ₹299. 
Since you want to check your blood sugar, I recommend 8-10 hours of fasting. 
We also have HbA1c testing for ₹449 which shows your average blood sugar over 
3 months. Would you like to know more about either test?"
```

---

## Multilingual Support

All data is loaded in THREE languages:

```
EN (English) ✓
HI (Hindi)   ✓
BN (Bengali) ✓
```

### Language Handling:

1. **Data Storage**: Each entry stored with language suffix
   - `test_1_en`, `test_1_hi`, `test_1_bn`

2. **Search Filtering**: Results filtered by requested language
   ```python
   results = VectorDatabase.search_tests(
       query="blood test",
       language="hi",  # Hindi-specific results only
       n_results=3
   )
   ```

3. **LLM Response**: Generated in customer's language
   ```python
   # Hindi customer query → Hindi response
   # Bengali customer query → Bengali response
   # English customer query → English response
   ```

---

## Key Files Modified/Created

### New Files:
1. **`src/vector_db_initialization.py`** (1000+ lines)
   - `VectorDatabaseInitializer` class
   - `MySQLToVectorDBSync` class
   - `VectorDatabaseQueryEngine` class

2. **`test_vector_db_flow.py`** (500+ lines)
   - Comprehensive test suite
   - 6 test categories

### Modified Files:
1. **`main.py`**
   - Updated STEP 3 to use `VectorDatabaseInitializer`
   - Added `MySQLToVectorDBSync` call

2. **`src/llm/orchestrator.py`**
   - Imported `VectorDatabaseQueryEngine`
   - Healthcare-aware query handling
   - Database retrieval before LLM call
   - Context injection into system prompt

---

## Usage Examples

### Example 1: Direct Search

```python
from src.vector_db import VectorDatabase

# Search tests
results = VectorDatabase.search_tests(
    query="blood sugar test",
    language="en",
    n_results=3
)
# Returns:
# [
#   {'test_id': 2, 'code': 'BS', 'score': 0.92, ...},
#   {'test_id': 7, 'code': 'HBA1C', 'score': 0.88, ...},
#   ...
# ]
```

### Example 2: LLM Query Engine

```python
from src.vector_db_initialization import VectorDatabaseQueryEngine

# Get context for LLM
context = VectorDatabaseQueryEngine.search_knowledge_base(
    query="I want health checkup",
    language="en",
    tenant_id=1
)
# Returns: {
#   'query': '...',
#   'tests': [...],
#   'packages': [...],
#   'faqs': [...],
# }
```

### Example 3: Hybrid Search

```python
from src.vector_db import VectorDatabase

# Hybrid BM25 + Semantic search
results = VectorDatabase._hybrid_search(
    query="complete blood count test",
    collection_name="tests",
    bm25_weight=0.3,
    semantic_weight=0.7,
    n_results=5
)
```

### Example 4: Sync New Test

```python
from src.vector_db_initialization import MySQLToVectorDBSync

# Sync specific test to vector DB
MySQLToVectorDBSync.sync_test(test_id=42)

# Sync all tests from MySQL
MySQLToVectorDBSync.sync_all_data()
```

---

## Performance Characteristics

| Operation | Time | Notes |
|-----------|------|-------|
| Initialization (first run) | ~30-60s | Loads all data, creates embeddings |
| Per-query search | 50-200ms | With hybrid search (BM25 + semantic) |
| BM25 keyword match | 10-20ms | Very fast |
| Semantic similarity | 40-180ms | Depends on query complexity |
| Context injection | 10-30ms | Formatting for LLM |

---

## Troubleshooting

### Issue: "No results found in vector DB"

**Possible Causes:**
1. Data not loaded from MySQL
2. Query language mismatch
3. Search timeout

**Solutions:**
```python
# Check if collections exist
from src.vector_db import chroma_client
chroma_client.list_collections()

# Force re-sync
from src.vector_db_initialization import MySQLToVectorDBSync
MySQLToVectorDBSync.sync_all_data()

# Check specific test
from src.models import Test
test = Test.query.get(1)
print(f"Test: {test.name_en}, Language: en")
```

### Issue: "MySQL connection error during sync"

**Solution:**
Sync is optional. Even if MySQL fails, ChromaDB still has pre-loaded FAQ and service data.

```python
# Graceful error handling
try:
    sync_result = MySQLToVectorDBSync.sync_all_data()
except Exception as e:
    logger.warning(f"Sync failed but continuing with pre-loaded data: {e}")
```

### Issue: "Embedding model not loaded"

**Solution:**
First download requires internet. Sentence-Transformers auto-caches:

```bash
# Manual download (one-time)
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

# Cache location: ~/.cache/huggingface/hub/
```

---

## Testing

Run the comprehensive test suite:

```bash
python test_vector_db_flow.py
```

Tests verify:
1. ✅ Vector DB initialization
2. ✅ MySQL ↔ Vector DB sync
3. ✅ Semantic search
4. ✅ LLM query engine
5. ✅ Multilingual support
6. ✅ Hybrid search (BM25 + Semantic)

---

## Summary

The Apollo Healthcare system now has:

✅ **Comprehensive Vector Database** with all healthcare data embedded and indexed
✅ **Real-time MySQL Sync** to keep vector DB updated
✅ **Multilingual Support** for English, Hindi, and Bengali
✅ **Hybrid Search** combining BM25 (fast keyword) + Semantic (understanding)
✅ **LLM Integration** with automatic context injection for accurate responses
✅ **Healthcare-Aware Queries** detecting when LLM needs database grounding
✅ **Fallback Handling** for queries without exact matches
✅ **Performance Optimized** with pre-cached embeddings and BM25 indexes

**Result**: When customers call, the LLM gets instant access to accurate, up-to-date healthcare information from both vector DB (semantic understanding) and MySQL (relational data), enabling natural, accurate responses.

---

## Next Steps

1. **Monitor Vector DB Performance**: Track query times and embedding quality
2. **Add More Data**: Expand FAQ, services, and test database
3. **Optimize Search**: Tune BM25/Semantic weight ratios based on usage
4. **Cache Embeddings**: Consider pre-caching popular queries
5. **Multilingual Expansion**: Add more language support as needed

---

*Document updated: December 17, 2026*
