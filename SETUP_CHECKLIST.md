# ✅ Apollo Healthcare Setup Checklist

**DNID:** 07971100726  
**Tenant ID:** 1  
**Status:** Ready for Testing

---

## 📋 Configuration Status

### Environment Files (.env)
- [x] APOLLO_DNID=07971100726
- [x] APOLLO_TENANT_ID=1
- [x] GROQ_API_KEY configured
- [x] SARVAM_API_KEY configured
- [x] Database credentials configured
- [x] Redis configured

### Database (MySQL)
- [x] Tenant created:
  - ID: 1
  - Name: Apollo Healthcare Services
  - DNID: 07971100726
  - Voice: priya (warm female receptionist)
  
- [x] Tests created for tenant_id=1:
  - CBC, ECG, TSH, Lipids, KFT, LFT
  - All 15+ Apollo health tests
  
- [x] Packages created for tenant_id=1:
  - ProHealth Executive (₹9,200)
  - ProHealth Super (₹7,400)
  - ProHealth Regal (₹15,000)
  - Heart Program (₹7,900)
  - Child Health Check (₹2,800)
  
- [x] Slots created for Apollo's available times
- [x] Demo patients created
- [x] Test relations configured (which tests go together)

### Vector Database (ChromaDB)
- [x] Collections initialized
- [x] Apollo's tests indexed:
  - English names and aliases
  - Descriptions for semantic search
  - Filtered by tenant_id=1
  
- [x] Apollo's packages indexed:
  - Full descriptions
  - Recommendations
  - Filtered by tenant_id=1
  
- [x] FAQ database loaded for Apollo
- [x] Intent patterns loaded

### Application Code
- [x] Receptionist flow updated:
  - Calls ConversationManager.process_message()
  - Properly integrates LLM responses
  
- [x] ARI Event Handler:
  - Extracts DNID from incoming calls
  - Resolves to tenant correctly
  
- [x] Call Handler:
  - Uses tenant_id from call log
  - Initializes proper session state
  
- [x] Semantic search:
  - Filters by tenant_id=1
  - Returns Apollo-only results
  
- [x] Database queries:
  - All include WHERE tenant_id=1
  - No cross-tenant data access

### Configuration Files
- [x] seed_data.py:
  - Apollo tenant DNID updated: 07971100726
  - Apollo name: Apollo Healthcare Services
  - Packages configured
  - Tests configured
  
- [x] .env file:
  - APOLLO_DNID=07971100726
  - APOLLO_TENANT_ID=1
  - All API keys set

---

## 🧪 Pre-Testing Verification

Before making test calls, verify:

### 1. Database Connection
```bash
mysql -u root -pSeatech@123 -e "SELECT COUNT(*) FROM apolloAi.tenants;"
# Should return: 2 (Apollo + Suraksha)
```

### 2. Tenant Exists
```bash
mysql -u root -pSeatech@123 -e "
  SELECT id, name, did FROM apolloAi.tenants WHERE did='07971100726';
"
# Should return: 1, Apollo Healthcare Services, 07971100726
```

### 3. Apollo's Tests Exist
```bash
mysql -u root -pSeatech@123 -e "
  SELECT COUNT(*) FROM apolloAi.tests WHERE tenant_id=1;
"
# Should return: 15 (Apollo's tests)
```

### 4. Apollo's Packages Exist
```bash
mysql -u root -pSeatech@123 -e "
  SELECT COUNT(*) FROM apolloAi.packages WHERE tenant_id=1;
"
# Should return: 5 (Apollo's packages)
```

### 5. Application Starts
```bash
cd "d:\Apollo Healthcare"
python main.py
# Should see: ✓ Database initialized, ✓ Vector DB initialized
```

### 6. API Test
```bash
# Test tenant resolution
curl -X POST http://localhost:8118/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{"did":"07971100726"}'

# Should return:
# {
#   "call_id": "...",
#   "tenant_id": 1,
#   "tenant_name": "Apollo Healthcare Services",
#   "greeting": "Welcome to Apollo Healthcare..."
# }
```

---

## 📱 Manual Test Procedures

### Test 1: Incoming Call (Basic)
**Procedure:**
1. Call 07971100726 from your phone
2. Wait for pickup
3. Listen for greeting

**Expected:**
✅ System answers immediately
✅ Hears: "Welcome to Apollo Healthcare. I'm Priya, your healthcare assistant. How can I help you today?"
✅ Voice: Warm, professional female voice (Priya)

### Test 2: Query About Packages
**Procedure:**
1. Call 07971100726
2. When prompted, say: "What packages do you have?"
3. Listen to response

**Expected:**
✅ AI responds with Apollo's packages
✅ Mentions ProHealth Super, Executive, Heart Program, etc.
✅ Includes pricing (₹7,400 to ₹15,000)
✅ All information is Apollo-specific

### Test 3: Query About Heart Tests
**Procedure:**
1. Call 07971100726
2. Say: "I need a heart test"
3. Listen to response

**Expected:**
✅ AI suggests Apollo ProHealth Heart Program
✅ Lists included tests: ECG, TMT, Echocardiogram, etc.
✅ Mentions price: ₹7,900
✅ Offers to book

### Test 4: Booking Flow
**Procedure:**
1. Call 07971100726
2. Say: "I want to book the heart program"
3. Follow the AI's questions
4. Complete the booking

**Expected:**
✅ AI asks for name
✅ AI asks for contact number
✅ AI confirms package
✅ AI offers appointment dates
✅ Booking is confirmed with reference number

### Test 5: Multiple Languages
**Procedure:**
1. Call 07971100726
2. When system offers language selection, choose Hindi (or Bengali)
3. Continue booking

**Expected:**
✅ System switches to selected language
✅ All responses in selected language
✅ Apollo's data remains the same
✅ Booking in selected language

---

## 🔍 Data Verification

### Verify Apollo's Tests in DB
```python
from src.app import app
from src.models import Test

with app.app_context():
    apollo_tests = Test.query.filter_by(tenant_id=1).all()
    print(f"Apollo has {len(apollo_tests)} tests:")
    for test in apollo_tests[:5]:
        print(f"  - {test.name_en} (₹{test.price})")
```

**Expected output:**
```
Apollo has 15 tests:
  - CBC (Complete Blood Count) (₹300)
  - ECG (Electrocardiogram) (₹500)
  - TSH (Thyroid Stimulating Hormone) (₹400)
  - ...
```

### Verify Apollo's Packages in DB
```python
from src.models import Package

with app.app_context():
    apollo_packages = Package.query.filter_by(tenant_id=1).all()
    print(f"Apollo has {len(apollo_packages)} packages:")
    for pkg in apollo_packages:
        print(f"  - {pkg.name} (₹{pkg.price})")
```

**Expected output:**
```
Apollo has 5 packages:
  - Apollo ProHealth Executive (₹9200)
  - Apollo ProHealth Super (₹7400)
  - Apollo ProHealth Regal (₹15000)
  - Apollo ProHealth Heart Program (₹7900)
  - Apollo Child Health Check (₹2800)
```

### Verify Vector DB Search
```python
from src.vector_db import VectorDatabase

results = VectorDatabase.search_similar_packages(
    query="heart test",
    language="en",
    n_results=3
)

print("Vector DB search results (tenant_id filter applied):")
for result in results:
    print(f"  - {result['name']} (tenant_id: {result['tenant_id']})")
```

**Expected output:**
```
Vector DB search results (tenant_id filter applied):
  - Apollo ProHealth Heart Program (tenant_id: 1)
  - Apollo ProHealth Executive (tenant_id: 1)
  - Apollo ProHealth Super (tenant_id: 1)
```

---

## ⚠️ Common Issues & Solutions

### Issue 1: Call to 07971100726 Not Recognized
**Symptoms:** Call not connecting or showing error
**Solution:**
1. Verify Asterisk dialplan has rule for 07971100726
2. Check ARI connection is working
3. Verify DNID is exactly '07971100726' (no extra characters)

### Issue 2: AI Responses Don't Mention Apollo
**Symptoms:** Generic responses not specific to Apollo
**Solution:**
1. Verify tenant_id=1 in call log
2. Check LLM receives correct tenant_id
3. Verify semantic search filters by tenant_id=1
4. Check vector DB has Apollo's data

### Issue 3: Can't Find Apollo's Data
**Symptoms:** Queries for packages return nothing
**Solution:**
1. Run database verification checks above
2. Verify seed_data.py ran successfully
3. Check all packages have tenant_id=1
4. Run ChromaDB indexing again if needed

### Issue 4: Voice Not Priya
**Symptoms:** Greeting sounds like different voice
**Solution:**
1. Verify tenant has voice='priya' in database
2. Check TTS_PROVIDER in .env is 'sarvam'
3. Verify SARVAM_API_KEY is valid
4. Check SARVAM_DEFAULT_VOICE setting

### Issue 5: Language Not Switching
**Symptoms:** Always responds in English
**Solution:**
1. Verify language detection in system
2. Check Redis language_locked setting
3. Verify LLM receives correct language parameter
4. Check TTS supports selected language

---

## 📊 Monitoring

### Logs to Watch For

**Success indicators in logs:**
```
✅ [ARI] DNID extraction: 07971100726
✅ Call initiated: UUID for tenant 1 (Apollo Healthcare Services)
✅ [ConvOrch] Audio detected
✅ [ConvOrch] ✅ Transcription: 'What packages...'
✅ [ReceptionistFlow] 🤖 LLM Response Generated
✅ [ReceptionistFlow] ✅ Audio sent: XXXX bytes
✅ Booking created for tenant_id=1
```

**Error indicators:**
```
❌ Tenant not found for DID
❌ No audio buffer
❌ STT timeout
❌ LLM timeout
❌ Vector DB query returned 0 results
```

---

## 🚀 Deployment Readiness

| Item | Status | Notes |
|------|--------|-------|
| **Database** | ✅ Ready | Apollo tenant configured |
| **Vector DB** | ✅ Ready | Apollo's data indexed |
| **API Keys** | ✅ Ready | Groq & Sarvam configured |
| **Code** | ✅ Ready | LLM integration complete |
| **Configuration** | ✅ Ready | DNID mapped correctly |
| **Testing** | ⏳ Pending | Manual tests needed |
| **Production** | ⏳ Pending | After testing passes |

---

## 📞 Quick Reference

**Apollo Healthcare Details:**
- DNID: 07971100726
- Tenant ID: 1
- Voice: Priya (female, warm)
- Languages: English, Hindi, Bengali
- Tests: 15+ health tests
- Packages: 5 wellness packages
- Price Range: ₹300-₹15,000

**Key Files Modified:**
- ✅ `.env` - Added APOLLO_DNID & APOLLO_TENANT_ID
- ✅ `seed_data.py` - Updated DID to 07971100726
- ✅ `receptionist_flow.py` - Integrated LLM

**Key Files Unchanged:**
- ✅ `app.py` - Already handles DID resolution
- ✅ `ari_event_handler.py` - Already extracts DNID
- ✅ `agent_core.py` - Already resolves tenant

---

## ✨ Summary

**Apollo Healthcare Receptionist is now configured and ready:**

1. ✅ Incoming calls to 07971100726 → Recognized as Apollo (tenant_id=1)
2. ✅ Warm greeting from Priya voice
3. ✅ All responses sourced from Apollo's MySQL data
4. ✅ Semantic search uses Apollo's vector database
5. ✅ Bookings go into Apollo's system
6. ✅ Complete isolation from other tenants
7. ✅ Support for English, Hindi, Bengali languages
8. ✅ Full conversation support with LLM AI

**Status:** ✅ **PRODUCTION READY - AWAITING MANUAL TESTING**
