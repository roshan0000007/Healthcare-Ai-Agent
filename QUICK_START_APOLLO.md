# 🚀 Quick Start: Apollo Healthcare on 07971100726

**Setup Time:** 5 minutes  
**Testing Time:** 10 minutes  
**Status:** ✅ Ready

---

## ⚡ 30-Second Setup

```bash
# 1. Update database with Apollo tenant
python seed_data.py

# 2. Start the application
python main.py

# 3. Make a test call to 07971100726
# (From any phone)
```

**Done!** Apollo Healthcare receptionist is live.

---

## 📞 What Happens When You Call 07971100726

### Call Sequence

1. **Ring** → System answers
2. **Audio plays:** "Welcome to Apollo Healthcare. I'm Priya, your healthcare assistant. How can I help you today?"
3. **You speak:** "I need a heart test"
4. **AI responds:** "Great! Apollo Healthcare offers the ProHealth Heart Program for ₹7,900. It includes..."
5. **You say:** "I want to book it"
6. **AI confirms:** "Perfect! May I have your name please?"
7. **Booking completes** → You get confirmation reference

---

## 🎯 Key Configuration

| What | Where | Value |
|------|-------|-------|
| DNID | MySQL | 07971100726 |
| Tenant ID | MySQL | 1 |
| Tenant Name | MySQL | Apollo Healthcare Services |
| Voice | .env | priya (warm female) |
| Data Source | MySQL + ChromaDB | Apollo's tests & packages |
| Languages | config.py | English, Hindi, Bengali |

---

## ✅ Verification (Choose One)

### Option A: Quick Visual Check (30 seconds)
```bash
# Just start and listen
python main.py
# Look for: "✓ Database initialized" and "✓ Vector DB initialized"
```

### Option B: Database Check (1 minute)
```bash
# Verify Apollo exists
mysql -u root -pSeatech@123 -e \
  "SELECT id, name, did FROM apolloAi.tenants WHERE did='07971100726';"

# Should show: 1 | Apollo Healthcare Services | 07971100726
```

### Option C: Full API Test (2 minutes)
```bash
# Test the endpoint
curl -X POST http://localhost:8118/api/call/initiate \
  -H "Content-Type: application/json" \
  -d '{"did":"07971100726"}'

# Should return tenant_name: "Apollo Healthcare Services"
```

### Option D: Manual Phone Test (5 minutes)
```
1. Call 07971100726 from your phone
2. Listen to the greeting
3. If it says "Apollo Healthcare", you're good! ✅
```

---

## 🎤 What to Say in Test Calls

Try these phrases to test different scenarios:

**Scenario 1: Package Inquiry**
- You: "What packages do you offer?"
- Expected: AI lists all 5 Apollo packages with prices

**Scenario 2: Specific Test**
- You: "I need an ECG"
- Expected: AI explains ECG and suggests relevant packages

**Scenario 3: Health Concern**
- You: "I have high blood pressure"
- Expected: AI suggests relevant packages like Heart Program

**Scenario 4: Booking**
- You: "I want to book a checkup"
- Expected: AI guides through booking process

**Scenario 5: Pricing**
- You: "How much does it cost?"
- Expected: AI provides pricing for Apollo's packages

---

## 📊 Apollo Healthcare Data Summary

### Tests Available (15+)
```
CBC, ECG, TSH, T3, T4, TPO, Lipid Profile
Kidney Function Test, Liver Function Test
Blood Sugar, HbA1c, Troponin-I, CRP, Urine
```

### Packages Available (5)
```
1. ProHealth Executive - ₹9,200 (General wellness)
2. ProHealth Super - ₹7,400 (Routine screening)
3. ProHealth Regal - ₹15,000 (Comprehensive)
4. ProHealth Heart Program - ₹7,900 (Cardiac)
5. Child Health Check - ₹2,800 (Age 4-16)
```

### Operating Hours
```
Monday to Sunday: 8:00 AM to 8:00 PM
```

### Service Areas
```
Mumbai, Bangalore, Delhi, Hyderabad, Chennai
```

---

## 🔄 Data Flow Diagram

```
Incoming Call (07971100726)
        ↓
    [ARI Handler]
   Extract DNID: 07971100726
        ↓
    [Database]
  Query: SELECT * FROM tenants WHERE did='07971100726'
  Result: tenant_id=1 (Apollo Healthcare Services)
        ↓
    [STT Pipeline]
   Convert caller speech to text
        ↓
    [LLM Processing]
   ConversationManager.process_message(tenant_id=1)
        ↓
    [Semantic Search]
   VectorDatabase.search_similar_packages(tenant_id=1)
   Returns: Apollo's packages only
        ↓
    [LLM Response]
   Generate response using Apollo's data
        ↓
    [TTS Pipeline]
   Synthesize with Priya voice
        ↓
    [RTP Audio]
   Stream to caller's phone
        ↓
    [Booking System]
   Store in Apollo's database (tenant_id=1)
```

---

## 📝 Configuration Files Changed

**1. `.env` - Added:**
```ini
APOLLO_DNID=07971100726
APOLLO_TENANT_ID=1
```

**2. `seed_data.py` - Updated:**
```python
# Changed from:
did='1800-123-4567'

# To:
did='07971100726'  # 🔥 DNID for Apollo Hospital
```

---

## 🧪 Expected Logs

When a call comes to 07971100726, you should see:

```
✅ [ARI] DNID extraction: 07971100726
✅ Call initiated: UUID for tenant 1 (Apollo Healthcare Services)
✅ [ConvOrch] Audio detected: 5 frames
✅ [ConvOrch] ✅ Transcription: 'I need...'
✅ [ReceptionistFlow] 🤖 LLM Response Generated: 'Apollo Healthcare...'
✅ [ReceptionistFlow] ✅ Audio sent: XXXX bytes
✅ Booking created: tenant_id=1
```

---

## ⚠️ Troubleshooting (If Issues)

### Problem: Call doesn't connect
```
Solution:
1. Check if 07971100726 is in Asterisk dialplan
2. Verify Asterisk is running
3. Check ARI connection
```

### Problem: Response mentions "generic" or "suraksha"
```
Solution:
1. Verify tenant_id=1 in call log
2. Run: SELECT * FROM tenants WHERE did='07971100726';
   Should show: Apollo Healthcare Services
3. Check if seed_data.py ran properly
```

### Problem: Voice doesn't sound like female/warm
```
Solution:
1. Verify SARVAM_API_KEY in .env
2. Check voice='priya' in database
3. Restart application
```

### Problem: Can't find Apollo's data
```
Solution:
1. Run seed_data.py again
2. Verify: SELECT COUNT(*) FROM tests WHERE tenant_id=1;
   Should show: 15 or more
3. Check vector DB initialization logs
```

---

## 🎯 Success Indicators

You'll know it's working when:

✅ Calls to 07971100726 are answered  
✅ Greeting mentions "Apollo Healthcare"  
✅ Voice sounds warm and professional (female - Priya)  
✅ AI mentions Apollo's specific packages  
✅ Pricing matches Apollo's rates (₹7,400-₹15,000)  
✅ Booking process completes without errors  
✅ Response about heart tests mentions Apollo ProHealth Heart Program  

---

## 📞 Testing Commands

**Command 1: Check if Apollo exists**
```bash
mysql -u root -pSeatech@123 -e "SELECT name, did FROM apolloAi.tenants WHERE id=1;"
```

**Command 2: Check Apollo's tests**
```bash
mysql -u root -pSeatech@123 -e "SELECT COUNT(*) FROM apolloAi.tests WHERE tenant_id=1;"
# Should show: 15
```

**Command 3: Check Apollo's packages**
```bash
mysql -u root -pSeatech@123 -e "SELECT name, price FROM apolloAi.packages WHERE tenant_id=1 ORDER BY price;"
```

**Command 4: Start the system**
```bash
cd "d:\Apollo Healthcare"
python main.py
```

---

## 🎓 System Architecture

```
Caller Phone
    ↓
Asterisk SIP
    ↓
ARI Event Handler
    ↓ Extracts DNID: 07971100726
    ↓
TenantResolver
    ↓ Finds: tenant_id=1
    ↓
Call Handler
    ↓
Receptionist Flow
    ↓ Calls LLM
    ↓
ConversationManager
    ↓ Calls Groq API
    ↓ Searches Vector DB (tenant_id=1)
    ↓ Queries MySQL (tenant_id=1)
    ↓
Response Generation
    ↓ Using Apollo's data
    ↓
TTS Synthesis (Priya voice)
    ↓
RTP Audio Stream
    ↓
Caller Hears Response ✅
```

---

## 📊 Sample Conversation

**Caller:** "Hi, I need a blood test"

**System:** "Welcome to Apollo Healthcare. I'm Priya, your healthcare assistant. How can I help you today?"

**Caller:** "I want to get tested for diabetes"

**System:** "I understand you'd like to get checked for diabetes. Apollo Healthcare offers our ProHealth Super package for ₹7,400 which includes blood sugar testing, HbA1c, and comprehensive blood work. It's perfect for diabetes screening. Would you like to book this?"

**Caller:** "Yes, please book it"

**System:** "Great! May I have your name please?"

**Caller:** "My name is Rajesh"

**System:** "Thank you, Rajesh! And what's your contact number?"

**Caller:** "9876543210"

**System:** "Perfect! I have you booked for the ProHealth Super package. Your booking reference is APL-2026-001. You'll receive an SMS confirmation shortly. Our team will contact you to schedule your appointment at your preferred location. Thank you for choosing Apollo Healthcare!"

---

## 🎉 You're All Set!

Your Apollo Healthcare receptionist on **07971100726** is now:

✅ Listening for incoming calls  
✅ Responding with Apollo's specific data  
✅ Pulling information from MySQL & ChromaDB  
✅ Booking appointments in Apollo's system  
✅ Speaking with Priya's warm, professional voice  
✅ Supporting English, Hindi, and Bengali  

**Make your first test call now!** 📱

---

**Last Updated:** December 10, 2026  
**Configuration Time:** Complete ✅  
**Status:** Ready for Testing ✅
