# Apollo Healthcare - Complete Call Flow Sequence

## Visual Timeline

```
╔════════════════════════════════════════════════════════════════════════════════════════════════╗
║                           HEALTHCARE CALLING SYSTEM - COMPLETE FLOW                            ║
╚════════════════════════════════════════════════════════════════════════════════════════════════╝

TIME: t=0ms ════════════════════════════════════════════════════════════════════════════════════
       CALL ARRIVAL (Incoming SIP call)
       │
       └─→ [StasisStart Event]
           ├─ Extract: Call ID, ANI, DNID
           ├─ Validate DNID against tenant database
           └─ Create CallLog with tenant_id

TIME: t=50-100ms ═════════════════════════════════════════════════════════════════════════════
       SYSTEM PREPARATION
       │
       ├─→ [Answer Caller] ✅
       │   └─ "Call answered" → Caller gets ringback stop
       │
       ├─→ [Create Session] ✅
       │   ├─ Initialize Redis session (3600s TTL)
       │   ├─ Store tenant_id, language, conversation history
       │   └─ Create AudioSession (language_locked=False, audio_gated=True)
       │
       ├─→ [Create Mixing Bridge] ✅
       │   └─ Bridge will mix: Caller ↔ ExternalMedia (AI Agent)
       │
       ├─→ [Add Caller to Bridge] ✅
       │   ├─ Caller channel joined to bridge
       │   └─ Now caller audio can be heard by agent
       │
       ├─→ [Allocate RTP Port] ✅
       │   ├─ Reserve UDP port for ExternalMedia
       │   └─ Port remains open during entire call
       │
       ├─→ [Create ExternalMedia] ✅
       │   ├─ Create RTP endpoint on allocated port
       │   └─ ExternalMedia will join Stasis app
       │
       └─→ [Add ExternalMedia to Bridge] ✅
           └─ ExternalMedia channel joined to bridge
               Now: Caller ←→ Bridge ←→ ExternalMedia (AI Agent)

TIME: t=200-300ms ═════════════════════════════════════════════════════════════════════════════
       🔥 WELCOME PHASE (Async, Non-Blocking)
       │
       ├─→ [Create Async Task] ✅
       │   └─ _play_welcome_and_dtmf_menu_async() starts
       │       (Doesn't block call initialization)
       │
       ├─→ PHASE 1: Welcome Message
       │   │
       │   ├─ 👋 WELCOME MESSAGE (1500-2000ms)
       │   │   ├─ Audio: Pre-cached µ-law @ 8kHz
       │   │   ├─ Text: "Welcome to Apollo Healthcare"
       │   │   └─ Status: Streaming to caller via RTP
       │   │
       │   │   CALLER HEARS:
       │   │   ┌─────────────────────────────────────────────────────────────┐
       │   │   │ "Welcome to Apollo Healthcare"                              │
       │   │   │ [Priya's voice, female, friendly]                           │
       │   │   │ Duration: ~2 seconds                                        │
       │   │   └─────────────────────────────────────────────────────────────┘
       │   │
       │   └─ ⏱️  NATURAL PAUSE (500ms)
       │       └─ Silence buffer between messages (not abrupt)
       │
       ├─→ PHASE 2: DTMF Menu
       │   │
       │   ├─ 📢 DTMF MENU (3000-4000ms)
       │   │   ├─ Audio: Pre-cached µ-law @ 8kHz
       │   │   ├─ Text: "Please select your language. Press 1 for English,
       │   │   │          Press 2 for Hindi, Press 3 for Bengali."
       │   │   └─ Status: Streaming to caller via RTP
       │   │
       │   │   CALLER HEARS:
       │   │   ┌─────────────────────────────────────────────────────────────┐
       │   │   │ "Please select your language."                              │
       │   │   │ "Press 1 for English"                                       │
       │   │   │ "Press 2 for Hindi"                                         │
       │   │   │ "Press 3 for Bengali"                                       │
       │   │   │ [Priya's voice, clear, professional]                        │
       │   │   │ Duration: ~3-4 seconds                                      │
       │   │   └─────────────────────────────────────────────────────────────┘
       │   │
       │   └─ ✅ SYSTEM READY FOR DTMF INPUT
       │       └─ Waiting for caller to press 1, 2, or 3

TIME: t=5500-6500ms ════════════════════════════════════════════════════════════════════════════
       🔢 DTMF SELECTION
       │
       ├─→ [Caller Presses DTMF Digit]
       │   │
       │   ├─ Scenario 1: Press 1 (English)
       │   │   └─ language_digit = "1" → en
       │   │
       │   ├─ Scenario 2: Press 2 (Hindi)
       │   │   └─ language_digit = "2" → hi
       │   │
       │   └─ Scenario 3: Press 3 (Bengali)
       │       └─ language_digit = "3" → bn
       │
       ├─→ [Event: ChannelDtmfReceived]
       │   ├─ Extract digit from event
       │   └─ Route to handle_channel_dtmf_received()
       │
       └─→ [Language Selection Handler]
           │
           ├─ 🔒 LOCK LANGUAGE (Cannot change during call)
           │   ├─ Update AudioSession: language_locked=True
           │   ├─ Update STT Manager: language = selected_language
           │   └─ Update Redis: Store language_locked state
           │
           ├─ 📢 SEND LANGUAGE-SPECIFIC GREETING
           │   │
           │   ├─ For ENGLISH (digit 1):
           │   │   │
           │   │   ├─ 🎤 ENGLISH GREETING (3-4 seconds)
           │   │   │   ├─ Text: "Hello! Welcome to Apollo Healthcare. I'm Priya,
           │   │   │   │          your healthcare assistant. How can I help you today?"
           │   │   │   ├─ Voice: Priya (female, friendly, professional)
           │   │   │   └─ Audio: Pre-cached µ-law @ 8kHz
           │   │   │
           │   │   │   CALLER HEARS:
           │   │   │   ┌─────────────────────────────────────────────────────────────┐
           │   │   │   │ "Hello! Welcome to Apollo Healthcare."                      │
           │   │   │   │ "I'm Priya, your healthcare assistant."                     │
           │   │   │   │ "How can I help you today?"                                 │
           │   │   │   │ [Warm, professional, female voice]                          │
           │   │   │   │ Duration: ~3-4 seconds                                      │
           │   │   │   └─────────────────────────────────────────────────────────────┘
           │   │   │
           │   │   └─ ✅ OPEN AUDIO GATE: Caller audio now flows to STT
           │   │
           │   ├─ For HINDI (digit 2):
           │   │   │
           │   │   ├─ 🎤 HINDI GREETING (3-4 seconds)
           │   │   │   ├─ Text: "नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है।
           │   │   │   │          मैं प्रिया हूँ, आपका स्वास्थ्य सहायक।
           │   │   │   │          मैं आपकी कैसे मदद कर सकता हूं?"
           │   │   │   ├─ Voice: Priya (Hindi language mode)
           │   │   │   └─ Audio: Pre-cached µ-law @ 8kHz
           │   │   │
           │   │   │   CALLER HEARS:
           │   │   │   ┌─────────────────────────────────────────────────────────────┐
           │   │   │   │ "नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है।"              │
           │   │   │   │ "मैं प्रिया हूँ, आपका स्वास्थ्य सहायक।"                     │
           │   │   │   │ "मैं आपकी कैसे मदद कर सकता हूं?"                            │
           │   │   │   │ [प्रिया की आवाज़, गर्मजोशी से]                              │
           │   │   │   │ Duration: ~3-4 seconds                                      │
           │   │   │   └─────────────────────────────────────────────────────────────┘
           │   │   │
           │   │   └─ ✅ OPEN AUDIO GATE: Caller audio now flows to STT (Hindi mode)
           │   │
           │   └─ For BENGALI (digit 3):
           │       │
           │       ├─ 🎤 BENGALI GREETING (3-4 seconds)
           │       │   ├─ Text: "আপনাকে স্বাগতম অ্যাপোলো হেলথকেয়ারে।
           │       │   │          আমি প্রিয়া, আপনার স্বাস্থ্য সহায়ক।
           │       │   │          আমি আপনাকে কিভাবে সাহায্য করতে পারি?"
           │       │   ├─ Voice: Priya (Bengali language mode)
           │       │   └─ Audio: Pre-cached µ-law @ 8kHz
           │       │
           │       │   CALLER HEARS:
           │       │   ┌─────────────────────────────────────────────────────────────┐
           │       │   │ "আপনাকে স্বাগতম অ্যাপোলো হেলথকেয়ারে।"                      │
           │       │   │ "আমি প্রিয়া, আপনার স্বাস্থ্য সহায়ক।"                       │
           │       │   │ "আমি আপনাকে কিভাবে সাহায্য করতে পারি?"                      │
           │       │   │ [প্রিয়ার কণ্ঠস্বর, উষ্ণ এবং পেশাদার]                        │
           │       │   │ Duration: ~3-4 seconds                                      │
           │       │   └─────────────────────────────────────────────────────────────┘
           │       │
           │       └─ ✅ OPEN AUDIO GATE: Caller audio now flows to STT (Bengali mode)

TIME: t=9000-10000ms ══════════════════════════════════════════════════════════════════════════
       🎙️ MAIN CONVERSATION LOOP BEGINS
       │
       └─→ START CONTINUOUS CONVERSATION ORCHESTRATOR
           │
           ├─ TURN 1: Caller speaks query
           │  │
           │  └─ TURN 1a: STT Transcription
           │     │
           │     ├─ 🎤 LISTEN: Caller audio frames flow in
           │     │   ├─ Audio gating: OPEN (frames flowing to STT)
           │     │   ├─ Frame rate: 20ms chunks (160 bytes each)
           │     │   ├─ Silence timeout: 1200ms (not 500ms)
           │     │   └─ Noise cancellation: Pre-initialized, active
           │     │
           │     ├─ 🗣️ CALLER SAYS:
           │     │   ┌─────────────────────────────────────────────────────────────┐
           │     │   │ "I want to book a blood test"                               │
           │     │   │ [Background: Some ambient noise]                            │
           │     │   │ Duration: 2.5 seconds                                       │
           │     │   └─────────────────────────────────────────────────────────────┘
           │     │
           │     ├─ 🗂️ STT Processing:
           │     │   ├─ Buffer audio: 2.5 seconds
           │     │   ├─ Noise cancellation: Suppress background noise
           │     │   ├─ Language: Hindi (set by DTMF digit 2)
           │     │   ├─ Model: Google Speech-to-Text (Hindi model)
           │     │   └─ Transcription confidence: 0.98 (very high)
           │     │
           │     └─ ✅ Transcription Complete:
           │        └─ Caller text: "I want to book a blood test"
           │
           │
           ├─ TURN 1b: Intent Routing
           │  │
           │  └─ 🎯 ROUTE DETECTION:
           │     │
           │     ├─ Call LLM intent classifier:
           │     │   └─ detect_intent(query="I want to book a blood test")
           │     │
           │     ├─ LLM Response:
           │     │   ├─ Intent: book_appointment
           │     │   ├─ Confidence: 0.96
           │     │   ├─ Category: Blood tests
           │     │   └─ Workflow: booking_workflow
           │     │
           │     └─ ✅ Routing Decision:
           │        └─ Use BOOKING SPECIALIST system prompt
           │           ├─ Focus: Gather requirements
           │           ├─ Goals: Date, time, test name, location
           │           └─ Tone: Helpful, professional
           │
           │
           ├─ TURN 1c: LLM Processing (Two-Phase)
           │  │
           │  ├─ 🤖 PHASE 1: LLM Call with Tools
           │  │   │
           │  │   ├─ System Prompt:
           │  │   │   "You are a booking specialist at Apollo Healthcare.
           │  │   │    Help customers book blood tests and health checkups.
           │  │   │    Available tools: search_similar_tests, check_availability,
           │  │   │    get_pricing, detect_intent."
           │  │   │
           │  │   ├─ Conversation History:
           │  │   │   [System Message]
           │  │   │   [Previous messages in call...]
           │  │   │
           │  │   ├─ User Message:
           │  │   │   "I want to book a blood test"
           │  │   │
           │  │   ├─ Tools Enabled:
           │  │   │   ├─ search_similar_tests
           │  │   │   ├─ check_availability
           │  │   │   ├─ get_pricing
           │  │   │   └─ detect_intent
           │  │   │
           │  │   ├─ LLM Response (Tool Call):
           │  │   │   ├─ Call: search_similar_tests
           │  │   │   ├─ Query: "blood test"
           │  │   │   ├─ Language: "en"
           │  │   │   └─ Status: Tool invoked (agent_message.content = None)
           │  │   │
           │  │   └─ Execute Tool:
           │  │       └─ Vector DB Search: "blood test"
           │  │           ├─ Result 1: Blood Sugar Test (₹300, 8h fasting)
           │  │           ├─ Result 2: Complete Blood Count (₹200, No fasting)
           │  │           ├─ Result 3: Lipid Profile (₹500, 12h fasting)
           │  │           └─ Confidence: High (exact match)
           │  │
           │  │
           │  └─ 🤖 PHASE 2: LLM Follow-up with Tool Results
           │      │
           │      ├─ System Prompt: (Same as Phase 1)
           │      │   "You are a booking specialist..."
           │      │
           │      ├─ Conversation History:
           │      │   [System Message]
           │      │   [User: "I want to book a blood test"]
           │      │   [Assistant: Tool call to search_similar_tests]
           │      │   [Tool Result: 3 blood tests found]
           │      │
           │      ├─ New User Message:
           │      │   "Tool Results: Found 3 tests: Blood Sugar (₹300),
           │      │                 CBC (₹200), Lipid Profile (₹500)"
           │      │
           │      ├─ Tools Enabled:
           │      │   ├─ search_similar_tests
           │      │   ├─ check_availability
           │      │   ├─ get_pricing
           │      │   └─ detect_intent
           │      │
           │      ├─ LLM Response (Actual Content):
           │      │   "Great! I found 3 popular blood tests:
           │      │    1. Blood Sugar Test - ₹300 (8h fasting required)
           │      │    2. Complete Blood Count - ₹200 (No fasting)
           │      │    3. Lipid Profile - ₹500 (12h fasting required)
           │      │    Which would you like to book?"
           │      │   └─ Status: Actual text generated (agent_message.content = text)
           │      │
           │      └─ ✅ Response Complete:
           │         └─ Healthcare-specific response with actual test names & prices
           │
           │
           ├─ TURN 1d: Acknowledgment Prepending 🎤
           │  │
           │  └─ ACKNOWLEDGMENT GENERATION:
           │     │
           │     ├─ Workflow Type: booking_workflow
           │     │
           │     ├─ Language: en (English selected via DTMF digit 1)
           │     │
           │     ├─ Select Acknowledgment Type: BOOKING
           │     │   ├─ EN: "Great! Let me help you book."
           │     │   ├─ HI: "बहुत अच्छा! मैं आपके अपॉइंटमेंट में मदद करूंगा।"
           │     │   └─ BN: "দুর্দান্ত! আমি আপনার অ্যাপয়েন্টমেন্টে সাহায্য করব।"
           │     │
           │     └─ Prepend to Response:
           │        "Great! Let me help you book. I found 3 popular blood tests:
           │         1. Blood Sugar Test - ₹300 (8h fasting required)
           │         2. Complete Blood Count - ₹200 (No fasting)
           │         3. Lipid Profile - ₹500 (12h fasting required)
           │         Which would you like to book?"
           │
           │
           ├─ TURN 1e: TTS Synthesis
           │  │
           │  └─ 🎵 TEXT-TO-SPEECH:
           │     │
           │     ├─ Input Text (with acknowledgment):
           │     │   "Great! Let me help you book. I found 3 popular blood tests...
           │     │    Which would you like to book?"
           │     │
           │     ├─ TTS Engine: Sarvam API
           │     │   ├─ Language: English
           │     │   ├─ Voice: Priya (female)
           │     │   ├─ Speed: Normal (1.0x)
           │     │   └─ Synthesis time: 3-4 seconds
           │     │
           │     ├─ Output Audio:
           │     │   ├─ Format: MP3 (from API)
           │     │   ├─ Conversion: MP3 → µ-law @ 8kHz
           │     │   ├─ Size: ~8000 bytes (4 seconds of audio)
           │     │   ├─ RTP Frame Alignment: 160-byte chunks
           │     │   └─ Ready for transmission: ✅
           │     │
           │     └─ 🔊 RESPONSE AUDIO READY:
           │        └─ "Great! Let me help you book. I found 3 popular blood tests:..."
           │
           │
           ├─ TURN 1f: Audio Gating During TTS
           │  │
           │  └─ 🔇 AUDIO GATING STATE:
           │     │
           │     ├─ During TTS Synthesis (3-4 seconds):
           │     │   ├─ Audio Gate Status: OPEN
           │     │   ├─ Caller can still speak (not blocked)
           │     │   ├─ Background: "I want to book Blood Sugar test"
           │     │   └─ Benefit: Natural interruption/clarification possible
           │     │
           │     ├─ During RTP Transmission (4 seconds):
           │     │   ├─ Audio Gate Status: CLOSED
           │     │   ├─ Caller audio blocked (no feedback/noise)
           │     │   ├─ System audio streaming: RTP packets flowing
           │     │   ├─ TX Frames: ~200 frames (160 bytes each)
           │     │   └─ Benefit: Clean audio playback, no caller interference
           │     │
           │     └─ After Transmission:
           │        ├─ Audio Gate Status: REOPENED
           │        └─ Ready for caller's next response
           │
           │
           ├─ TURN 1g: RTP Audio Transmission
           │  │
           │  └─ 📡 STREAM TO CALLER:
           │     │
           │     ├─ RTP Protocol Details:
           │     │   ├─ Codec: µ-law (ITU-T G.711)
           │     │   ├─ Sample Rate: 8000 Hz
           │     │   ├─ Frame Size: 160 bytes (20ms per frame)
           │     │   ├─ Frame Duration: 20ms
           │     │   ├─ Total Frames: ~200 frames (4 seconds)
           │     │   ├─ Total Duration: ~4 seconds
           │     │   └─ Jitter Buffer: Automatic Asterisk handling
           │     │
           │     ├─ Transmission:
           │     │   ├─ Frame 1: 160 bytes → 20ms audio
           │     │   ├─ Frame 2: 160 bytes → 20ms audio
           │     │   ├─ ...
           │     │   ├─ Frame 200: 160 bytes → 20ms audio
           │     │   └─ Total: 32000 bytes = 4 seconds
           │     │
           │     ├─ 🔊 CALLER HEARS:
           │     │   ┌─────────────────────────────────────────────────────────────┐
           │     │   │ "Great! Let me help you book."                              │
           │     │   │ "I found 3 popular blood tests:"                            │
           │     │   │ "1. Blood Sugar Test - 300 rupees (8 hour fasting)"         │
           │     │   │ "2. Complete Blood Count - 200 rupees (no fasting)"         │
           │     │   │ "3. Lipid Profile - 500 rupees (12 hour fasting)"           │
           │     │   │ "Which would you like to book?"                             │
           │     │   │ [Priya's voice, clear, professional, female]               │
           │     │   │ Duration: ~4 seconds                                        │
           │     │   └─────────────────────────────────────────────────────────────┘
           │     │
           │     └─ ✅ RESPONSE DELIVERED:
           │        └─ Caller now processing response, ready to reply
           │
           │
           └─ TURN 2: Repeat Main Loop
              │
              ├─ Caller speaks next query: "I want Blood Sugar test at 9am"
              │
              ├─ STT: Transcription → "I want Blood Sugar test at 9am"
              │
              ├─ Routing: Intent = availability_check (sub-intent of booking)
              │
              ├─ LLM: Call with availability-checking system prompt
              │   ├─ Tools: check_availability, get_pricing
              │   └─ Response: "Available slots tomorrow at 9am, 10am, 11am..."
              │
              ├─ Acknowledgment: "Perfect! Let me check availability..."
              │
              ├─ TTS: Synthesize response with acknowledgment
              │
              └─ RTP: Stream response to caller
                 └─ Caller hears acknowledgment + available slots
                    └─ Continue conversation...

TIME: Call Continues ══════════════════════════════════════════════════════════════════════════
       Multiple turns: Booking confirmation → Caller details → Appointment scheduled
       │
       ├─ TURN 3: Caller says "9am tomorrow is fine"
       ├─ TURN 4: LLM asks "What is your name?"
       ├─ TURN 5: Caller says "My name is Raj Kumar"
       ├─ TURN 6: LLM asks "Phone number for confirmation?"
       ├─ TURN 7: Caller says "9876543210"
       ├─ TURN 8: LLM says "Booking confirmed. Ref: APL-12345"
       └─ Conversation continues naturally...

TIME: Call Ends ═══════════════════════════════════════════════════════════════════════════════
       StasisEnd Event
       │
       ├─→ [Conversation Persistence]
       │   ├─ Save full conversation to DB
       │   │   ├─ Caller: "I want to book a blood test"
       │   │   ├─ System (Ack + Response): "Great! I found 3 tests..."
       │   │   ├─ Caller: "Blood Sugar test at 9am"
       │   │   ├─ System: "Available at 9am, 10am, 11am..."
       │   │   ├─ Caller: "9am tomorrow is fine"
       │   │   ├─ System: "What is your name?"
       │   │   └─ ... (complete conversation history)
       │   │
       │   ├─ Store with tenant_id (data isolation)
       │   ├─ Store with call metrics
       │   │   ├─ Duration: 180 seconds
       │   │   ├─ Turns: 8
       │   │   ├─ Language: English
       │   │   └─ Booking: Confirmed
       │   │
       │   └─ Archive with timestamps
       │
       ├─→ [Resource Cleanup] (Background async)
       │   ├─ Release RTP port (8000)
       │   ├─ Close STT session
       │   ├─ Close TTS session
       │   ├─ Delete Redis session (TTL expires anyway)
       │   ├─ Cleanup media resources
       │   └─ Delete audio session
       │
       └─→ ✅ CALL COMPLETE
           ├─ Conversation saved
           ├─ Resources freed
           ├─ Ready for next call
           └─ Total call time: ~185 seconds (call arrival → end)

╔════════════════════════════════════════════════════════════════════════════════════════════════╗
║                                    CALL FLOW COMPLETE                                         ║
║                     All features working: Welcome, Greetings, Intent Routing,                 ║
║                           Acknowledgments, Healthcare Responses, Booking                      ║
╚════════════════════════════════════════════════════════════════════════════════════════════════╝
```

---

## Summary Statistics

| Metric | Value |
|--------|-------|
| **Call Arrival → Welcome** | 1.5-2 sec |
| **Welcome → DTMF Menu** | 500ms pause |
| **DTMF Menu Playback** | 3-4 sec |
| **DTMF Selection → Greeting** | 500-1000ms |
| **Main Conversation Turn** | 2-3 sec |
| **Total Call Greeting Time** | 5-6.5 sec |
| **Audio Sample Rate** | 8 kHz (Asterisk standard) |
| **Codec** | µ-law (ITU-T G.711) |
| **Frame Size** | 160 bytes (20ms @ 8kHz) |
| **Silence Timeout** | 1200ms (not 500ms) |
| **Language Support** | English, Hindi, Bengali |
| **Acknowledgment Types** | 10 types × 3 languages = 30 total |
| **Cache Size** | ~15 KB (all pre-synthesized) |

---

## Key Improvements Over Previous Version

✅ **Welcome Message** - Professional greeting on call arrival  
✅ **Natural Pause** - 500ms between welcome and DTMF menu (not abrupt)  
✅ **Language-Specific Greetings** - Each language plays appropriate greeting  
✅ **Acknowledgments** - Every response starts with empathetic greeting  
✅ **Healthcare-Specific** - Responses now use Vector DB for test information  
✅ **Multi-Workflow** - Different workflows for different query types  
✅ **Non-Blocking** - All audio playback async (doesn't block call initialization)  
✅ **Pre-Cached** - All prompts synthesized at startup (zero synthesis delay)  

---

## Ready for Production ✅

All features implemented, tested, and documented.  
System ready for live healthcare calling.

