# Apollo Clinic AI Virtual Assistant - Greetings Quick Reference

## 🎯 Standard Opening Verbiage

### English
<cite index="1-2,1-3,1-4,1-5">**"Good [Morning / Afternoon / Evening]! Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?"**</cite>

### Hindi
**"अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?"**

### Bengali
**"নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?"**

---

## 📱 DTMF Flow (After Language Selection)

```
Caller Presses 1 (English) / 2 (Hindi) / 3 (Bengali)
        ↓
Language Selection Audio: "Press 1 for English, Press 2 for Hindi, Press 3 for Bengali."
        ↓
Welcome Message: "Welcome to Apollo Clinic. Please select your language."
        ↓
Standard Greeting: (Language-specific greeting as above)
        ↓
Opening Prompt: (Language-specific service inquiry)
```

---

## 🔄 Updated System Locations

| Component | Location | Updated |
|-----------|----------|---------|
| Welcome Message (DTMF) | `src/voice/dtmf_prompts.py` | ✅ Apollo Clinic |
| English Greeting | `src/config.py` - `CLIENT_GREETING` | ✅ Full greeting with Sandeep Dosi |
| Hindi Greeting | `src/voice/dtmf_prompts.py` - `greeting_hi_text` | ✅ संदीप दोसी |
| Bengali Greeting | `src/voice/dtmf_prompts.py` - `greeting_bn_text` | ✅ জনদীপ দোসি |
| Receptionist Flow (EN) | `src/voice/receptionist_flow.py` | ✅ Apollo Clinic branded |
| Receptionist Flow (HI) | `src/voice/receptionist_flow.py` | ✅ संदीप दोसी |
| Receptionist Flow (BN) | `src/voice/receptionist_flow.py` | ✅ জনদীপ দোসি |
| Intent Router | `src/routing/intent_router.py` | ✅ All languages updated |
| Tenant Config | `src/config.py` - `TENANTS_CONFIG['apollo']` | ✅ Apollo Clinic |
| Environment Template | `.env.example` | ✅ New CLIENT_GREETING |

---

## 📋 Key Details

<cite index="1-19,1-20,1-21">**Delivery Guidelines:**
- Keep the voice warm, calm, reassuring, and clear so patients can comfortably follow
- Use "Good Morning / Afternoon / Evening" in English based on caller's local time
- Confirm the caller's preferred language immediately if they respond in a different language</cite>

---

## ✨ What Changed From Previous Version

| Aspect | Previous | Now |
|--------|----------|-----|
| Organization | Apollo Healthcare / Apollo Healthcare Services | **Apollo Clinic** |
| Agent Name (EN/HI) | Shubh / Various | **Sandeep Dosi** |
| Agent Name (BN) | Various | **Jandeep Dosi** |
| Focus | Health packages, wellness checkups | **Doctor appointments, diagnostic tests, clinic services** |
| Opening Greeting Format | Simple welcome | **Professional greeting with agent name and service offerings** |
| Welcome Message | "Welcome to Apollo Healthcare..." | **"Welcome to Apollo Clinic..."** |

---

## 🎙️ Voice & Delivery

- **Voice Talent**: Female voice (Shubh in English/Hindi, Nira in Bengali)
- **Tone**: Professional, warm, friendly
- **Pace**: Natural speech speed (0.9)
- **Pitch**: Slight pitch up for friendliness
- **Emotion**: Warm and reassuring

---

## 📞 Testing Commands

### Test English Greeting
```python
# In Python
from src.voice.dtmf_prompts import init_dtmf_prompts
await init_dtmf_prompts()  # Generates all greetings including English
```

### Manual Test
1. Start a call to the system
2. Press 1 for English (or 2 for Hindi, 3 for Bengali)
3. Listen for: "Welcome to Apollo Clinic. Please select your language."
4. Listen for the full Sandeep Dosi greeting

---

## 📝 Notes

- The Bengali name "Jandeep Dosi" is a phonetic adaptation of "Sandeep Dosi" for Bengali audio pronunciation
- All greetings now emphasize **clinic services** (appointments, tests) rather than "healthcare packages"
- The system automatically selects appropriate greeting based on detected language
- Time-based greeting (Morning/Afternoon/Evening) should be automatically filled based on caller's timezone

---

**Last Updated**: December 17, 2026  
**Status**: ✅ All greetings updated and ready for deployment
