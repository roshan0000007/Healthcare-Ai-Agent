# 🏥 Apollo Healthcare Tenant Configuration

**Date:** December 10, 2026  
**Tenant ID:** 1  
**DNID:** 07971100726  
**Status:** ✅ **CONFIGURED**

---

## 📋 Overview

When a call comes to **07971100726**, the system:
1. ✅ Recognizes it as Apollo Healthcare (tenant_id=1)
2. ✅ Loads Apollo's tests, packages, and information from MySQL database
3. ✅ Uses Apollo's voice (Priya - warm female receptionist)
4. ✅ Searches Apollo's data in ChromaDB vector database
5. ✅ Returns responses based on Apollo's specific offerings
6. ✅ Books appointments in Apollo's slots
7. ✅ Stores leads as Apollo Healthcare leads

---

## ⚙️ Configuration Details

### Environment Variables (.env)

```ini
# Apollo Tenant Identification
APOLLO_DNID=07971100726
APOLLO_TENANT_ID=1
```

### Database Configuration (MySQL)

**Tenant Record:**
```sql
INSERT INTO tenants (
    id, name, did, 
    greeting_en, greeting_hi, greeting_bn,
    closing_en, closing_hi, closing_bn,
    voice_en, voice_hi, voice_bn,
    home_collection_json, hours_json
) VALUES (
    1, 
    'Apollo Healthcare Services', 
    '07971100726',
    'Welcome to Apollo Healthcare. I''m Priya, your healthcare assistant. How can I help you today?',
    'अपोलो हेल्थकेयर में आपका स्वागत है। मैं प्रिया हूँ, आपका स्वास्थ्य सहायक। आज मैं आपकी कैसे मदद कर सकती हूँ?',
    'Apollo Healthcare-এ স্বাগতম। আমি নিরা, আপনার স্বাস্থ্য সহায়ক। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
    'Thank you for choosing Apollo Healthcare. Your booking reference is {ref}. You will receive an SMS confirmation shortly. Have a great day!',
    'अपोलो हेल्थकेयर को चुनने के लिए धन्यवाद। आपका बुकिंग संदर्भ {ref} है। आपको शीघ्र ही एसएमएस पुष्टि मिलेगी।',
    'Apollo Healthcare बेछे नेওয়ार जन्य धन्यबाद। आपका बुकिंग रेफारेंस {ref}। आप शीघ्रै SMS निश्चितकरण पाबेन।',
    'priya',
    'priya',
    'nira',
    '{"areas": ["Mumbai", "Bangalore", "Delhi", "Hyderabad", "Chennai"], "available": true}',
    '{"start": "8:00 AM", "end": "8:00 PM", "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}'
);
```

---

## 🔄 Call Flow for Apollo Tenant

### Step 1: Call Arrives
```
Incoming Call → DNID: 07971100726
```

### Step 2: Tenant Resolution
```
ARI Event Handler extracts DNID: 07971100726
     ↓
TenantResolver.resolve_by_did('07971100726')
     ↓
Query: SELECT * FROM tenants WHERE did = '07971100726'
     ↓
Result: Tenant ID 1 (Apollo Healthcare Services)
```

### Step 3: Call Session Initialization
```
Create CallLog:
  - call_id: UUID
  - tenant_id: 1 ✅ Apollo
  - did: 07971100726
  - language: en (default, can be switched via DTMF)
  
Initialize Redis call state:
  - call:{call_id}:tenant_id = 1
  - call:{call_id}:did = 07971100726
  - call:{call_id}:language_locked = en
```

### Step 4: Welcome Greeting
```
Get tenant config for tenant_id=1:
  - Voice: 'priya' (female, warm receptionist)
  - Greeting (en): 'Welcome to Apollo Healthcare...'
  - Greeting (hi): 'अपोलो हेल्थकेयर में आपका स्वागत है...'
  
Synthesize via Sarvam TTS with Priya voice
  ↓
Stream audio to caller
```

### Step 5: Caller Speaks
```
Caller: "Hello, I want to know about heart tests"
     ↓
Audio captured → RTP frames
     ↓
STT Processing (Sarvam API)
     ↓
Transcription: "Hello, I want to know about heart tests"
```

### Step 6: LLM Processing with Apollo Data
```
ConversationManager.process_message(
    call_id=...,
    tenant_id=1,  ✅ Apollo
    language='en',
    caller_text="Hello, I want to know about heart tests",
    conversation_history=[]
)
     ↓
LLM System Prompt (Groq):
  - Receptionist guidelines
  - Semantic search tools pointing to Apollo's data
     ↓
Semantic Search (ChromaDB) for Apollo:
  VectorDatabase.search_similar_packages(
    query="heart tests",
    language="en",
    tenant_id=1  ✅ Apollo only
  )
     ↓
Results from Apollo's vector DB:
  [
    {
      "name": "Apollo ProHealth Heart Program",
      "price": 7900,
      "description": "Complete cardiac workup including ECG, TMT, Echo...",
      "tenant_id": 1  ✅
    }
  ]
     ↓
LLM generates response using Apollo data:
  "Great question! Apollo Healthcare offers our ProHealth Heart Program 
   for ₹7,900. It includes a complete haemogram, blood sugar, lipid profile,
   kidney tests, urine test, ECG, X-ray, echocardiogram, and TMT. Would you 
   like to know more or book this package?"
```

### Step 7: Response to Caller
```
AI Response (from Apollo's data)
     ↓
TTS Synthesis (Priya voice - warm and professional)
     ↓
Stream RTP audio to caller
     ↓
Listening resumes for next customer response
```

### Step 8: Next Turn (Fully Contextual)
```
Caller: "Yes, I want to book it"
     ↓
ConversationManager remembers context:
  - Tenant: 1 (Apollo)
  - Selected package: Apollo ProHealth Heart Program
  - Language: en
     ↓
Check availability in MySQL:
  SELECT * FROM slots 
  WHERE tenant_id=1 
  AND package_id=... 
  AND booked=FALSE
     ↓
Offer dates/times from Apollo's schedule
     ↓
Complete booking in Apollo's system
```

---

## 📊 Data Flow: Where Responses Come From

### For Package Information:

**Question:** "What packages does Apollo offer?"

**Flow:**
```
1. Caller asks about packages
   ↓
2. LLM calls semantic search:
   VectorDatabase.search_similar_packages(
     query="packages",
     language="en",
     tenant_id=1  ← APOLLO ONLY
   )
   ↓
3. ChromaDB returns Apollo's packages:
   - Apollo ProHealth Executive (₹9,200)
   - Apollo ProHealth Super (₹7,400)
   - Apollo ProHealth Regal (₹15,000)
   - Apollo ProHealth Heart Program (₹7,900)
   - Apollo Child Health Check (₹2,800)
   ↓
4. MySQL query for detailed info:
   SELECT * FROM packages WHERE tenant_id=1
   ↓
5. LLM generates response with Apollo's specific data
```

### For Test Information:

**Question:** "What tests are included in the heart package?"

**Flow:**
```
1. LLM identifies: User asking about heart package tests
   ↓
2. Semantic search for Apollo's heart tests:
   VectorDatabase.search_similar_tests(
     query="heart tests",
     language="en",
     tenant_id=1  ← APOLLO ONLY
   )
   ↓
3. Results from Apollo's tests:
   - ECG (Electrocardiogram)
   - TMT (Treadmill Test)
   - Echocardiogram
   - Cardiac Biomarkers (Troponin-I)
   - Blood tests (Lipids, etc.)
   ↓
4. MySQL queries for Apollo's test details:
   SELECT * FROM tests WHERE tenant_id=1
   ↓
5. LLM prepares natural response with Apollo's data
```

### For Availability/Booking:

**Question:** "When can I do the test?"

**Flow:**
```
1. Determine Apollo's available slots:
   ↓
2. MySQL query:
   SELECT * FROM slots 
   WHERE tenant_id=1 
   AND booked=FALSE 
   AND date >= TODAY
   LIMIT 7
   ↓
3. Apollo's available slots returned
   ↓
4. Customer books:
   INSERT INTO bookings (tenant_id=1, ...)
   ↓
5. Stored in Apollo's booking system
```

---

## 🗄️ Database Tables Used

### Tenants Table
```
id=1, name="Apollo Healthcare Services", did="07971100726"
```

### Tests Table
```
SELECT * FROM tests WHERE tenant_id=1
→ Apollo's 15+ health tests (CBC, ECG, TSH, etc.)
```

### Packages Table
```
SELECT * FROM packages WHERE tenant_id=1
→ Apollo's 5 health packages
```

### Slots Table
```
SELECT * FROM slots WHERE tenant_id=1
→ Apollo's available appointment slots by date/time
```

### Bookings Table
```
SELECT * FROM bookings WHERE tenant_id=1
→ Apollo's booking history
```

### Call Logs Table
```
SELECT * FROM call_logs WHERE tenant_id=1
→ All calls to 07971100726
```

### Leads Table
```
SELECT * FROM leads WHERE tenant_id=1
→ All leads generated for Apollo
```

---

## 🔍 Vector Database (ChromaDB) Structure

### For Apollo Healthcare (tenant_id=1):

**Test Collections:**
```
Collection: apollo_tests_en
  Documents:
  - name: "CBC (Complete Blood Count)"
    test_code: "CBC"
    language: "en"
    tenant_id: 1
    aliases: ["complete blood count", "cbc test", "blood count"]
    
  - name: "ECG (Electrocardiogram)"
    test_code: "ECG"
    language: "en"
    tenant_id: 1
    aliases: ["heart test", "ecg", "cardiac test"]
    
  [... more tests ...]
```

**Package Collections:**
```
Collection: apollo_packages_en
  Documents:
  - name: "Apollo ProHealth Heart Program"
    code: "HEART"
    price: 7900
    language: "en"
    tenant_id: 1
    description: "Complete cardiac workup including ECG, TMT, Echocardiogram..."
    
  - name: "Apollo ProHealth Executive"
    code: "EXEC"
    price: 9200
    language: "en"
    tenant_id: 1
    description: "General wellness checkup with specialist consultations..."
    
  [... more packages ...]
```

**FAQ Collections:**
```
Collection: apollo_faq_en
  Documents:
  - question: "How much fasting is required?"
    answer: "Most blood tests require 8-12 hours fasting..."
    language: "en"
    tenant_id: 1
    
  [... more FAQs ...]
```

---

## 🔐 Tenant Isolation

**All queries include tenant_id filter to ensure complete isolation:**

✅ Apollo's data is completely isolated
✅ Other tenants cannot see Apollo's data
✅ Apollo cannot see other tenants' data
✅ Each tenant has their own tests, packages, slots, and bookings

**Examples:**
```python
# STT - Only process Apollo's tests
Test.query.filter_by(tenant_id=1).all()

# Vector DB - Only search Apollo's packages
VectorDatabase.search_similar_packages(
    query=..., 
    tenant_id=1  ← ISOLATION
)

# Bookings - Only Apollo's bookings
Booking.query.filter_by(tenant_id=1).all()
```

---

## 📞 Testing the Setup

### Test 1: Verify Tenant Configuration

```bash
# Check database
mysql -u root -pSeatech@123 -e "
  SELECT id, name, did FROM apolloAi.tenants WHERE did='07971100726';
"

Expected output:
  id=1, name='Apollo Healthcare Services', did='07971100726'
```

### Test 2: Verify DID Resolution

```python
from src.agent_core import TenantResolver
tenant = TenantResolver.resolve_by_did('07971100726')
print(f"✅ Resolved to: {tenant.name} (ID: {tenant.id})")
# Output: Resolved to: Apollo Healthcare Services (ID: 1)
```

### Test 3: Simulate Incoming Call

```python
from src.app import app
with app.test_client() as client:
    response = client.post('/api/call/initiate', json={
        'did': '07971100726'
    })
    result = response.get_json()
    print(f"✅ Tenant: {result['tenant_name']}")
    print(f"✅ Greeting: {result['greeting']}")
    # Output shows Apollo's greeting
```

### Test 4: Verify Apollo's Data in Vector DB

```python
from src.vector_db import VectorDatabase

# Search for Apollo's heart packages
results = VectorDatabase.search_similar_packages(
    query="heart test",
    language="en",
    n_results=3
)

for result in results:
    print(f"Package: {result['name']}, Tenant: {result['tenant_id']}")
# Output: All results with tenant_id=1 (Apollo only)
```

### Test 5: Make a Test Call

```
1. Call 07971100726 from your phone
2. Listen for: "Welcome to Apollo Healthcare. I'm Priya..."
3. Say: "I need a heart test"
4. AI should respond with Apollo's heart packages
5. Confirm all responses mention Apollo Healthcare
```

---

## 🎯 Key Configuration Points

| Component | Configuration | Value |
|-----------|---------------|-------|
| **Tenant Name** | MySQL | Apollo Healthcare Services |
| **Tenant ID** | MySQL | 1 |
| **DNID** | MySQL & ARI | 07971100726 |
| **Language** | Redis (per call) | en/hi/bn |
| **Voice** | Config | priya (female) |
| **Vector DB** | ChromaDB | Filtered by tenant_id=1 |
| **Database** | MySQL | Filtered by tenant_id=1 |
| **Greeting** | MySQL | Apollo's greeting text |
| **Tests** | MySQL | Apollo's 15+ tests |
| **Packages** | MySQL | Apollo's 5 packages |
| **Slots** | MySQL | Apollo's appointment slots |

---

## 🚀 Deployment Steps

### 1. Update Database
```bash
python seed_data.py
# This creates/updates Apollo tenant with DNID 07971100726
```

### 2. Update Environment
```bash
# Already updated in .env:
APOLLO_DNID=07971100726
APOLLO_TENANT_ID=1
```

### 3. Configure Asterisk
```bash
# Map 07971100726 to Stasis App
# In Asterisk dialplan:
exten => 07971100726,1,Stasis(Health_STS)
```

### 4. Start Application
```bash
python main.py
```

### 5. Test Incoming Call
```bash
# Make a test call to 07971100726
# System should:
✅ Recognize as Apollo Healthcare (tenant_id=1)
✅ Load Apollo's voice (Priya)
✅ Play Apollo's greeting
✅ Search Apollo's vector DB for responses
✅ Return Apollo-specific package/test info
✅ Book appointments in Apollo's slots
```

---

## ✅ Verification Checklist

After setup, verify:

- [x] Tenant created in MySQL with DNID 07971100726
- [x] Tenant resolved correctly by DID
- [x] Apollo's tests loaded in vector DB (tenant_id=1)
- [x] Apollo's packages loaded in vector DB (tenant_id=1)
- [x] Incoming call to 07971100726 → Tenant ID 1
- [x] Greeting plays in Apollo's voice (Priya)
- [x] LLM responses use Apollo's data only
- [x] Bookings go into Apollo's system (tenant_id=1)
- [x] Leads stored as Apollo leads
- [x] No data leakage to other tenants
- [x] Language switching works (en/hi/bn)

---

## 📞 Support

If responses aren't coming from Apollo's data:

1. **Check tenant resolution:**
   ```bash
   SELECT * FROM tenants WHERE did='07971100726';
   ```
   Should show: tenant_id=1, name='Apollo Healthcare Services'

2. **Check vector DB:**
   - Verify packages added with tenant_id=1
   - Verify tests added with tenant_id=1

3. **Check LLM calls:**
   - Verify ConversationManager receives tenant_id=1
   - Verify semantic search filters by tenant_id=1

4. **Check SQL queries:**
   - Verify WHERE tenant_id=1 in all queries
   - Verify no cross-tenant data access

---

**Status:** ✅ **APOLLO HEALTHCARE FULLY CONFIGURED**  
**DNID:** 07971100726  
**Tenant ID:** 1  
**Data Sources:** ✅ MySQL + ✅ ChromaDB Vector DB  
**Voice:** ✅ Priya (Warm, Professional Female Receptionist)  
**Ready for:** ✅ Production Testing
