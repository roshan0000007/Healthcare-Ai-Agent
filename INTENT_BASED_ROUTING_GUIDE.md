# Intent-Based Routing System - Implementation Guide

## Overview

Implemented a comprehensive **intent-based routing engine** that:
- Detects customer intent (blood test, booking, health checkup, preparation inquiry, etc.)
- Routes to appropriate workflow with specific prompts
- Captures structured data for each workflow
- Returns specialized responses with correct data

---

## Architecture

### Components

```
Customer Query
     ↓
STT Transcription
     ↓
Intent Detection (Vector DB)
     ↓
Routing Decision (IntentRouter)
     ↓
Workflow-Specific System Prompt
     ↓
LLM Processing (with workflow context)
     ↓
Specialized Response
```

### New Files Created

1. **`src/routing/intent_router.py`** - Main routing engine
   - `IntentType` enum - All supported intents
   - `RoutingContext` - Routing decision data
   - `IntentRouter` - Routing logic
   - `WorkflowHandler` - Workflow-specific handling
   - `RoutingDecision` - Makes routing decision

2. **`src/routing/__init__.py`** - Module exports

---

## Supported Workflows

### 1. **Booking Workflow** (book_test, book_appointment)
**Entry:** Customer says "I want to book blood test" or "Schedule appointment"

**Data Captured:**
- Patient full name
- Phone number (10 digits)
- Tests/services to book
- Appointment date (today, tomorrow, specific date)
- Time slot (morning, afternoon, evening)
- Collection type (home or center)
- Collection address (if home)

**Response Format:**
- Specific booking guidance
- Confirmation summary
- Booking reference

**Example Flow:**
```
Customer: "I want to book blood test"
System:   "Great! I'll help you book. What's your full name?"
Customer: "John Doe"
System:   "Thank you John. Can you share your phone number?"
Customer: "9876543210"
System:   "Perfect! Which test would you like - Blood Sugar (₹300), CBC (₹200), or Lipid Profile (₹500)?"
```

### 2. **Test Inquiry Workflow** (test_inquiry, pricing_inquiry)
**Entry:** Customer asks "What tests are available?" or "Tell me about blood sugar test"

**Data Retrieved from Vector DB:**
- Test name and description
- Clinical significance
- Fasting requirements
- Preparation instructions
- Pricing
- Turnaround time
- Sample collection process

**Response Format:**
- Comprehensive test information
- Preparation guidelines
- Pricing details
- Booking option

**Example Flow:**
```
Customer: "What is a blood sugar test?"
System:   "Blood Sugar Test measures glucose levels. It requires 8-10 hours fasting. 
            The cost is ₹300. Here's how to prepare..."
```

### 3. **Health Checkup Workflow** (health_checkup, service_inquiry)
**Entry:** Customer asks "I want health checkup" or "Tell me about checkup packages"

**Data Captured from Customer:**
- Age
- Existing health conditions
- Specific health concerns
- Budget range (optional)

**Data Retrieved from Vector DB:**
- Available packages
- Tests included in each package
- Price ranges
- Health benefits

**Response Format:**
- Personalized package recommendations
- Package details and pricing
- Health benefits explanation
- Booking option

**Example Flow:**
```
Customer: "I want a complete health checkup"
System:   "Great! To recommend the right package, could you tell me your age?"
Customer: "35"
System:   "And do you have any existing health conditions?"
Customer: "No"
System:   "Perfect! I recommend our Standard Health Checkup (₹8,000) which includes:
            - Blood tests (CBC, Liver, Kidney, Thyroid)
            - ECG and vital checks
            - Doctor consultation
            Shall I book this for you?"
```

### 4. **Preparation Inquiry Workflow** (preparation_inquiry)
**Entry:** Customer asks "How should I prepare?" or "Do I need fasting?"

**Data Retrieved from Vector DB:**
- Fasting requirements
- Timing recommendations
- Medication instructions
- Diet restrictions
- Sample collection details

**Response Format:**
- Detailed preparation steps
- Do's and don'ts
- Timing guidance
- Contact info for questions

**Example Flow:**
```
Customer: "How do I prepare for blood test?"
System:   "For blood tests, here's what you need to know:
            - Fast for 8-10 hours (no food/drinks except water)
            - Wear comfortable clothes
            - Come early if possible
            - Avoid strenuous activity the night before"
```

### 5. **Home Collection Workflow** (home_collection)
**Entry:** Customer asks "Can you come to my home?" or "Do you have home collection?"

**Data Captured:**
- Customer address
- Preferred time

**Data Retrieved from Vector DB:**
- Coverage areas
- Available time slots
- Pricing info
- Booking process

**Response Format:**
- Availability in coverage area
- Time options
- Pricing
- Booking instructions

---

## Implementation Details

### Integration Points

#### 1. **Conversation Orchestrator** (`src/handlers/conversation_orchestrator.py`)
```python
# After STT transcription
await _transcribe_utterance(stt_manager, call_id, utterance_audio)

# NEW: Detect intent and get routing context
from src.routing.intent_router import RoutingDecision

workflow_type, workflow_config, system_prompt = await RoutingDecision.make_decision(
    customer_input=stt_result,
    language=language,
    call_id=call_id,
    tenant_id=1,
    conversation_history=conversation_history,
    vector_db=None
)

# Store routing context
receptionist.routing_context = {
    "workflow_type": workflow_type,
    "workflow_config": workflow_config,
    "system_prompt_override": system_prompt,
}

# Continue with LLM processing
ai_response = await receptionist.process_customer_response(stt_result)
```

#### 2. **Receptionist Flow** (`src/voice/receptionist_flow.py`)
```python
# When calling LLM, pass routing context
ai_response, updated_history = ConversationManager.process_message(
    call_id=self.call_id,
    tenant_id=tenant_id,
    language=self.language,
    caller_text=customer_input,
    conversation_history=enhanced_history,
    routing_context=getattr(self, 'routing_context', None),  # Pass routing context
)
```

#### 3. **LLM Orchestrator** (`src/llm/orchestrator.py`)
```python
def process_message(
    call_id: str,
    tenant_id: int,
    language: str,
    caller_text: str,
    conversation_history: List[Dict],
    routing_context: Optional[Dict] = None,  # NEW parameter
) -> Tuple[str, List[Dict]]:
    
    # Use routing-based system prompt if provided
    if routing_context and routing_context.get('system_prompt_override'):
        system_prompt = routing_context['system_prompt_override']
    else:
        system_prompt = ConversationManager.build_system_prompt(tenant_id, language)
    
    # Rest of LLM processing with workflow-specific prompt
```

---

## Workflow-Specific System Prompts

### Booking Workflow System Prompt
```
You are a healthcare appointment booking specialist.

Your role: Help customer book tests or appointments with ALL required details:
1. Patient full name
2. Phone number (10 digits)
3. Test/service selection
4. Appointment date
5. Preferred time slot
6. Collection type
7. Collection address

WORKFLOW STEPS:
- Ask for each field one at a time
- Confirm each detail before moving forward
- For test selection, search Vector DB and provide specific test names with prices
- Once all details collected, present confirmation summary
- Ask "Should I proceed with booking?"
- If confirmed, guide through completion

TONE: Professional, warm, and efficient.
```

### Test Inquiry System Prompt
```
You are a healthcare test information specialist.

Your role: Provide comprehensive information about blood tests and diagnostics.

INFORMATION TO PROVIDE:
1. Test name and what it measures
2. Why this test is important
3. Normal reference ranges
4. Fasting requirements
5. Preparation instructions
6. Typical turnaround time
7. Sample collection process
8. Cost/pricing
9. Option to book

TONE: Informative, reassuring, medical-accurate but simple language.
```

### Health Checkup System Prompt
```
You are a preventive health specialist recommending wellness packages.

Your role: Recommend appropriate health checkup packages based on:
- Age and health status
- Specific health concerns
- Budget
- Lifestyle

WORKFLOW:
1. Ask customer's age
2. Ask if they have health conditions
3. Ask about specific health concerns
4. Ask budget range (optional)
5. Recommend 2-3 specific packages
6. Explain what each package includes
7. Help with booking if interested

TONE: Caring, preventive-focused, non-alarmist but thorough.
```

---

## Data Structures

### RoutingContext
```python
@dataclass
class RoutingContext:
    intent: str  # From vector DB intent detection
    service: Optional[str]  # Service category
    confidence: float  # Confidence score (0-1)
    customer_input: str  # Original query
    language: str  # Language code
    call_id: str  # Call identifier
    tenant_id: int  # Organization ID
    conversation_history: List[Dict]  # Multi-turn context
    current_state: str  # Conversation state
```

### Workflow Config
Each workflow returns configuration dictionary:
```python
{
    "workflow_type": "booking",
    "required_fields": ["patient_name", "phone_number", ...],
    "optional_fields": [...],
    "language": "en",
    "service": "pathology_lab",
    "initial_prompt": "Great! I'll help you book...",
    "data_capture": {
        "patient_name": {
            "type": "string",
            "prompt": "What is your full name?"
        },
        ...
    }
}
```

---

## Intent Types Supported

```
├─ BOOK_TEST - Customer wants to book blood/diagnostic test
├─ BOOK_APPOINTMENT - Customer wants to book doctor appointment
├─ CHECK_AVAILABILITY - Customer checking available slots
├─ TEST_INQUIRY - Customer asking about specific test
├─ SERVICE_INQUIRY - Customer asking about services
├─ PREPARATION_INQUIRY - Customer asking how to prepare
├─ HEALTH_CHECKUP - Customer wants health checkup package
├─ HOME_COLLECTION - Customer asking about home collection
├─ GENERAL_INQUIRY - General questions
├─ PRICING_INQUIRY - Customer asking about pricing
├─ FAQ_INQUIRY - Customer asking common questions
├─ BOOKING_MODIFICATION - Customer modifying existing booking
└─ UNKNOWN - Intent not detected with confidence
```

---

## Call Flow Example

### Scenario: Blood Test Booking

```
1. DTMF: Caller presses 1 (English)
   ↓
2. STT: "I want to book blood test"
   ↓
3. INTENT DETECTION:
   ├─ Intent: "book_test"
   ├─ Confidence: 0.95
   ├─ Service: "pathology_lab"
   ↓
4. ROUTING:
   ├─ Workflow: "booking_workflow"
   ├─ Config: (booking-specific fields)
   ├─ System Prompt: (booking specialist prompt)
   ↓
5. LLM PROCESSING:
   ├─ Receives workflow-specific prompt
   ├─ Knows to ask for: name, phone, tests, date, slot, collection type
   ├─ Can access Vector DB for available tests
   ↓
6. RESPONSE: "Great! Let me help you book. What's your full name?"
   ↓
7. CONTINUE: Next turn, capture name → next field → continue
   ↓
8. CONFIRMATION: "Here's your booking summary: [details]... Confirm?"
   ↓
9. BOOKING: Create booking record when confirmed
```

---

## Logging Output

Monitor logs for routing decisions:

```
[IntentRouter] 🔀 Routing decision for call xxxxx:
[IntentRouter]    ├─ Intent: book_test
[IntentRouter]    ├─ Confidence: 0.95
[IntentRouter]    ├─ Language: en
[IntentRouter]    └─ Service: pathology_lab

[IntentRouter] 📅 Routing to BOOKING workflow

[ConversationManager] 🔀 Using routing-based system prompt for workflow: booking_workflow
```

---

## Testing Checklist

- [ ] **Blood Test Query:** "I want blood test"
  - Expected: Routed to test_inquiry or booking workflow
  - Response: Specific test information or booking flow

- [ ] **Booking Request:** "Book appointment for tomorrow"
  - Expected: Routed to booking_workflow
  - Response: Asks for name, phone, test, date, slot, collection type

- [ ] **Preparation Question:** "How to prepare for blood test?"
  - Expected: Routed to preparation_workflow
  - Response: Detailed preparation instructions from FAQ

- [ ] **Health Checkup:** "I want complete health checkup"
  - Expected: Routed to health_checkup_workflow
  - Response: Asks age, conditions, recommends packages

- [ ] **Low Confidence Query:** Unclear/garbled input
  - Expected: Fallback to general_llm_conversation
  - Response: LLM asks clarifying questions naturally

---

## Benefits

1. **Specialized Responses:** Each intent type gets tailored response
2. **Structured Data Capture:** Booking, health info, etc. captured systematically
3. **Vector DB Integration:** Specific test names, prices, preparation info
4. **Multi-turn Context:** Conversation history for natural flow
5. **Language Support:** All workflows support en, hi, bn
6. **Easy to Extend:** Add new workflows by extending IntentType and WorkflowHandler

---

## Future Enhancements

1. **Context Persistence:** Save routing context in Redis
2. **Analytics:** Track which workflows are most used
3. **Dynamic Pricing:** Get real-time pricing from backend
4. **Availability Check:** Query actual appointment slots
5. **Custom Workflows:** Per-tenant workflow customization

