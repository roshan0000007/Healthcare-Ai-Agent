# Healthcare Voice Agent - Implementation Plan for Phases 3-14

**Status**: Strategic Implementation Plan  
**Date**: December 15, 2026

---

## PHASES 3-14: INTEGRATED IMPLEMENTATION STRATEGY

This document outlines the consolidated implementation approach for core functionality. These phases are interconnected and should be implemented in stages.

### Phase Grouping Strategy

**Group A (Call Flow Mechanics - Phases 3-6)**
- Phase 3: DTMF language selection & session initialization
- Phase 4: Greeting with patient name retrieval
- Phase 5: STT-to-TTS pipeline optimization
- Phase 6: Intent detection & tool routing

**Group B (Healthcare Intelligence - Phases 7-10)**
- Phase 7: Healthcare knowledge base & test aliases
- Phase 8: Follow-up question management
- Phase 9: Booking workflow refinement
- Phase 10: Multilingual system-wide consistency

**Group C (System Quality - Phases 11-14)**
- Phase 11: (Already done - removed transfer logic)
- Phase 12: Conversation persistence & session management
- Phase 13: Error handling & recovery
- Phase 14: Natural conversation & medical safety

---

## PHASE 3: INBOUND CALL & DTMF FLOW

### Current State
- DTMF selection working in `src/handlers/dtmf_selection_flow.py`
- Language locked in session but not strictly enforced
- Session initialized in `ari_event_handler.py`

### Required Changes

**File: `src/handlers/ari_event_handler.py`** (handle_stasis_start)
- Enhance language locking mechanism
- Store language_locked flag in Redis
- Initialize CallSession with all required fields

**File: `src/handlers/dtmf_selection_flow.py`**
- Ensure language strictly locked (cannot be changed during call)
- Add enforcement checks before every LLM call
- Validate DTMF timeout behavior

### Implementation Checklist
- [ ] Language locked flag persisted to Redis with TTL
- [ ] DTMF timeout handled correctly (repeat prompt or use default)
- [ ] Session includes: call_id, tenant_id, caller_number, language, patient_id
- [ ] Greeting playback deferred until after DTMF

---

## PHASE 4: GREETING WITH PATIENT NAME

### Current State
- Static greeting from tenant config
- No patient name retrieval
- Greeting sent after DTMF selection

### Required Implementation

**File: `src/handlers/ari_event_handler.py`** (after DTMF)
```python
1. Extract caller number from channel
2. Query patients table by phone number
3. If patient found:
   - Retrieve patient.name
   - Generate personalized greeting
   Else:
   - Use generic greeting
4. Generate language-specific greeting
5. Send via TTS + RTP
6. Wait for playback completion
7. Enable listening for caller
```

**File: Create `src/services/greeting_service.py`** (New)
```python
class GreetingService:
    @staticmethod
    def generate_greeting(tenant_id, patient_name=None, language='en'):
        """Generate language-specific greeting
        
        English:
        - With name: "Namaste, {name}! Welcome to Apollo Healthcare..."
        - Without: "Welcome to Apollo Healthcare..."
        
        Hindi:
        - With name: "नमस्ते {name} जी! अपोलो हेल्थकेयर में आपका स्वागत है..."
        - Without: "नमस्ते! अपोलो हेल्थकेयर में स्वागत है..."
        """
        # Implementation
```

**File: `src/models.py` or new `src/db/patient_queries.py`**
```python
def get_patient_by_phone(phone, tenant_id=None):
    """Query patient by phone number"""
    # Implementation
```

### Implementation Checklist
- [ ] Patient lookup by caller phone working
- [ ] Personalized greeting generated correctly
- [ ] Language-specific greetings for EN/HI/BN
- [ ] Greeting completes before listening starts
- [ ] RTP completion detection working

---

## PHASE 5: STT-TO-TTS PIPELINE OPTIMIZATION

### Current State
- Sequential processing: Detect → STT → LLM → TTS → RTP
- Latency: 3-5 seconds (above target)
- Opportunities for parallel processing

### Latency Measurements Required

Track these metrics in `src/services/response_lifecycle_tracker.py`:
1. Audio capture time (until VAD triggers)
2. STT processing time (upload + recognition)
3. LLM processing time (input → output)
4. TTS generation time (text → audio)
5. RTP playback start time (from queue to first packet)
6. Total end-to-end latency

### Optimization Strategy

**Audio Capture**
- Use aggressive VAD (Voice Activity Detection)
- Shorter silence timeout (500ms instead of 1200ms)
- Minimum speech threshold: 100ms

**STT Optimization**
- Use streaming/chunked upload if available
- Parallel STT requests if multiple buffers
- Cache common phrases

**LLM Optimization**
- Keep system prompt in context (not regenerated per call)
- Use tool definitions cached in memory
- Parallel tool execution where possible
- Early response generation (don't wait for all tools)

**TTS Optimization**
- Stream TTS output (don't wait for complete file)
- Start playback immediately (early chunks)
- Use lower quality/faster model for time-sensitive responses

**RTP Pipeline**
- Pre-allocate RTP ports
- Queue audio early (don't wait for complete TTS)
- Implement jitter buffer for smooth playback

### Implementation Checklist
- [ ] Latency tracking implemented
- [ ] Audio capture timeout reduced to 500ms
- [ ] STT streaming enabled (if available)
- [ ] Tool execution parallelization implemented
- [ ] TTS streaming enabled
- [ ] RTP early queueing implemented
- [ ] Target 3-second latency achieved (or logged)

---

## PHASE 6: AGENTIC INTENT DETECTION & HEALTHCARE TOOLS

### Tool Architecture

**File: `src/tools/tool_registry.py`** (Create New)
```python
class ToolRegistry:
    """Central registry of all available tools
    
    Responsibilities:
    - Register tools with metadata
    - Validate tool calls
    - Execute tools with proper error handling
    - Track tool usage
    """
    
    TOOLS = {
        'get_healthcare_packages': {
            'function': get_healthcare_packages,
            'description': 'Retrieve available health packages...',
            'parameters': {...}
        },
        'get_blood_test_information': {...},
        'get_thyroid_test_information': {...},
        # Missing tools to implement:
        'get_ct_scan_information': {...},
        'get_xray_information': {...},
        'get_ultrasound_information': {...},
        'get_mri_information': {...},
        'get_ecg_information': {...},
        # Booking tools:
        'check_slot_availability': {...},
        'create_booking': {...},
        'get_patient_by_phone': {...},
        # Knowledge tools:
        'search_healthcare_knowledge': {...},
        'resolve_test_alias': {...},
    }
```

### Missing Healthcare Tools Implementation

**File: `src/tools/healthcare_tools.py`** (Enhance)

Implement missing tools:
1. **CT Scan Information**
   - CT scan types (chest, abdomen, brain, etc.)
   - Preparation instructions
   - Pricing
   - Availability

2. **X-ray Information**
   - X-ray types (chest, spine, limbs, etc.)
   - Preparation
   - Pricing
   - Turnaround time

3. **Ultrasound Information**
   - Ultrasound types (abdominal, pelvic, pregnancy, etc.)
   - Fasting requirements
   - Duration
   - Cost

4. **MRI Information**
   - MRI body parts
   - Contraindications (pacemakers, metal implants)
   - Duration
   - Pricing

5. **ECG Information**
   - ECG types (resting, stress, Holter)
   - Preparation
   - Cost
   - Results timeline

### Test Alias Resolution

**File: `src/services/test_alias_resolver.py`** (Create New)
```python
class TestAliasResolver:
    """Resolve test names from various aliases
    
    Examples:
    - "sugar ki janch" → Blood Sugar (Fasting)
    - "CBC" → Complete Blood Count
    - "थायराइड" (Thyroid) → Thyroid Panel
    """
    
    @staticmethod
    def resolve_test(query, language='en', tenant_id=None):
        """Resolve test from caller query
        
        Returns: {
            'found': bool,
            'test_id': int,
            'test_name': str,
            'confidence': float,
            'alternatives': [...]
        }
        """
        # Implementation
```

### Implementation Checklist
- [ ] Tool registry created with all tools
- [ ] CT scan information tool implemented
- [ ] X-ray information tool implemented
- [ ] Ultrasound information tool implemented
- [ ] MRI information tool implemented
- [ ] ECG information tool implemented
- [ ] Test alias resolver implemented
- [ ] Tool execution with error handling
- [ ] Tool response formatting

---

## PHASE 7: HEALTHCARE KNOWLEDGE BASE & ALIASES

### Database Enhancements

**File: `src/db/schema.py`** (Update)

Ensure tables have:
1. **tests** table
   - Multilingual fields: name_en, name_hi, name_bn
   - Aliases stored in separate test_aliases table
   - Price fields
   - Preparation instructions

2. **test_aliases** table
   - test_id foreign key
   - alias_en, alias_hi, alias_bn
   - Confidence scoring

3. **packages** table
   - Multilingual descriptions
   - Included tests (via package_items)
   - Pricing

### Vector Database Optimization

**File: `src/vector_db.py`** (Enhance)

1. Improve retrieval thresholds
2. Add language-aware filtering
3. Implement hierarchical search (category → specific)
4. Cache frequently accessed queries

### Structured Query Implementation

**File: `src/services/healthcare_query_service.py`** (Create New)

Separate concerns:
- **Vector search**: Semantic/fuzzy matching for descriptions
- **Structured queries**: Exact matches for prices, IDs, availability
- **Hybrid approach**: Combine both for best results

```python
class HealthcareQueryService:
    @staticmethod
    def search_tests(query, language='en', tenant_id=None):
        """Search tests using hybrid approach
        
        1. Try exact alias match (fastest)
        2. Try vector similarity search
        3. Return normalized results
        """
    
    @staticmethod
    def get_test_details(test_id, language='en'):
        """Get complete test details (structured query)"""
        # Price, preparation, timing, etc.
    
    @staticmethod
    def resolve_test_ambiguity(partial_match, language='en'):
        """Handle ambiguous test references
        
        "Do you mean CBC, TSH, or Thyroid Profile?"
        """
```

### Implementation Checklist
- [ ] Test alias table fully populated
- [ ] Multilingual aliases for EN/HI/BN
- [ ] Vector DB retrieval optimized
- [ ] Hybrid search implemented
- [ ] Structured queries for prices/availability
- [ ] Ambiguity resolution working

---

## PHASE 8: FOLLOW-UP QUESTION MANAGEMENT

### Context-Aware Follow-ups

**File: `src/services/followup_question_generator.py`** (Create New)

```python
class FollowupQuestionGenerator:
    """Generate context-appropriate follow-up questions
    
    Rules:
    - Don't repeat same followup for same query type
    - Don't force artificial sequences
    - Only ask if relevant to conversation
    """
    
    @staticmethod
    def generate_followup(last_response, context, language='en'):
        """Generate natural follow-up
        
        Examples:
        AI: "CBC costs Rs. 500"
        → Follow-up: "Would you like to know the preparation requirements?"
        
        AI: "We have CT scans available"
        → Follow-up: "Would you like to book one or learn more?"
        """
```

### Mapping of Follow-ups by Response Type

| Response Type | Follow-up Question |
|---|---|
| Test Price | Would you like to know preparation requirements? |
| Package Info | Would you like to book this or know more? |
| Preparation | Should I help you schedule an appointment? |
| Availability | Would you like to book a slot? |
| General Info | Is there anything else I can help you with? |

### Implementation Checklist
- [ ] FollowupQuestionGenerator created
- [ ] Context tracking in conversation
- [ ] Language-specific follow-ups
- [ ] No repeated follow-ups for same query
- [ ] Natural integration with responses

---

## PHASE 9: APPOINTMENT & BOOKING AGENT (REFINEMENT)

### Turn-by-Turn Collection

Current implementation in `booking_workflow_orchestrator.py` needs refinement:

1. **Service Selection**
   - Offer suggestions if query ambiguous
   - Don't force user to name exact service
   - Accept natural descriptions

2. **Patient Details Collection**
   - Only ask once per call
   - Use existing patient data if available
   - For new patients: name → age → gender

3. **Date/Time Selection**
   - Offer available slots naturally
   - Accept relative dates ("tomorrow", "next week")
   - Confirm selected slot

4. **Collection Mode**
   - Center vs. Home collection
   - For home: collect address + pin code

5. **Confirmation & Persistence**
   - Read back booking details
   - Get explicit confirmation
   - Atomic database transaction
   - Generate booking reference

### Implementation Checklist
- [ ] Service selection with suggestions
- [ ] Patient data reuse for existing patients
- [ ] Relative date parsing
- [ ] Natural slot presentation
- [ ] Atomic booking transaction
- [ ] Booking reference generation
- [ ] Confirmation message in target language

---

## PHASE 10: MULTILINGUAL RESPONSE SYSTEM

### Enforcement Strategy

**File: `src/services/language_enforcement_service.py`** (Create New)

```python
class LanguageEnforcementService:
    """Ensure language consistency throughout call
    
    Responsibilities:
    - Lock language after DTMF selection
    - Validate every LLM/TTS call uses locked language
    - Reject language mismatch requests
    """
    
    @staticmethod
    def lock_language(call_id, language):
        """Lock language for entire call"""
        # Store in Redis with flag
    
    @staticmethod
    def get_locked_language(call_id):
        """Retrieve locked language"""
        # Check Redis
    
    @staticmethod
    def validate_language_consistency(call_id, language):
        """Ensure language matches locked selection"""
        # Raise error if mismatch
```

### Multilingual Component Checklist
- [ ] Language locked after DTMF
- [ ] Every LLM call validates language
- [ ] Every TTS call validates language
- [ ] All system prompts language-specific
- [ ] All tool responses language-specific
- [ ] All database lookups return correct language version
- [ ] No mixed-language responses
- [ ] Hinglish properly handled (normalized to Hindi)

---

## PHASE 12: CONVERSATION PERSISTENCE

### Critical: Save Complete Conversation on Hangup

**File: Create `src/services/conversation_persistence_service.py`** (New)

```python
class ConversationPersistenceService:
    """Persist complete call conversation to database
    
    Triggered: On call end (StasisEnd event)
    
    Data Structure:
    {
        "call_id": "...",
        "tenant_id": 1,
        "patient_id": null or int,
        "language": "en",
        "start_time": "2026-12-15T10:00:00Z",
        "end_time": "2026-12-15T10:05:30Z",
        "duration_seconds": 330,
        "transcript": [
            {"role": "assistant", "text": "greeting...", "timestamp": "..."},
            {"role": "user", "text": "query...", "timestamp": "..."},
            {"role": "assistant", "text": "response...", "timestamp": "..."},
        ],
        "booking_id": null or int,
        "booking_ref": null or str,
    }
    """
    
    @staticmethod
    def persist_complete_conversation(call_id):
        """Save complete conversation after call ends
        
        Steps:
        1. Retrieve conversation history from Redis
        2. Get call metadata from call_session table
        3. Build complete transcript
        4. Atomic INSERT into conversation_history table
        5. Idempotent guard (prevent duplicates)
        6. Clean up Redis session
        """
```

### On Call Hangup (StasisEnd)

**File: `src/handlers/ari_event_handler.py`** (handle_stasis_end)

```python
async def handle_stasis_end(event):
    # Existing cleanup...
    
    # 🔥 NEW: Save conversation to database
    await ConversationPersistenceService.persist_complete_conversation(call_id)
    
    # Existing cleanup...
```

### Implementation Checklist
- [ ] conversation_persistence_service.py created
- [ ] Retrieve full conversation from Redis
- [ ] Build complete transcript with timestamps
- [ ] Atomic INSERT into conversation_history
- [ ] Idempotent guard (prevent duplicates)
- [ ] Handle database errors gracefully
- [ ] Clean up Redis after save

---

## PHASE 13: ERROR HANDLING & RECOVERY

### Error Scenarios & Recovery

| Error | Recovery |
|---|---|
| STT timeout | "I didn't catch that. Could you please repeat?" |
| STT empty | "Could you speak a bit louder?" |
| LLM timeout | "I'm having trouble. Let me try again." |
| TTS failure | Play fallback audio or transcribe to voice |
| Database error | "I'm having a temporary issue. Please try again in a moment." |
| Redis failure | Use in-memory session (graceful degradation) |
| Tool error | "That information isn't available right now." |
| Booking transaction failure | "I couldn't complete the booking. Let me try again." |

### Implementation
- [ ] All exceptions caught with specific handlers
- [ ] User-facing error messages (non-technical)
- [ ] Retry logic with exponential backoff
- [ ] Graceful degradation (fallback options)
- [ ] Comprehensive logging

---

## PHASE 14: NATURAL CONVERSATION & MEDICAL SAFETY

### Receptionist Guidelines

1. **Warmth & Professionalism**
   - "I'd be happy to help you with that"
   - "That's a great question"
   - Acknowledge feelings

2. **Clarity**
   - Short sentences
   - Simple vocabulary
   - No medical jargon unless necessary

3. **Safety**
   - Don't diagnose
   - Don't prescribe
   - Don't make medical recommendations
   - For emergencies: transfer to emergency services

### Medical Safety Guardrails

**File: `src/handlers/medical_safety_guardrails.py`** (Create New)

```python
class MedicalSafetyGuardrails:
    """Prevent unsafe medical advice"""
    
    DANGEROUS_KEYWORDS = [
        'medicine', 'drug', 'treatment', 'surgery',
        'diagnose', 'disease', 'symptom', 'emergency'
    ]
    
    EMERGENCY_KEYWORDS = [
        'chest pain', 'difficulty breathing', 'unconscious',
        'severe bleeding', 'poisoning', '999', '911'
    ]
    
    @staticmethod
    def check_medical_safety(text):
        """Flag dangerous content"""
        # Return: safe, medical, emergency
```

### Implementation Checklist
- [ ] MedicalSafetyGuardrails implemented
- [ ] Emergency detection working
- [ ] Medical advice prevention working
- [ ] All responses reviewed for safety
- [ ] Appropriate disclaimers added

---

## Implementation Order

**Recommended sequence**:
1. Phase 3: DTMF (foundation)
2. Phase 4: Greeting (builds on 3)
3. Phase 5: STT-to-TTS (optimization)
4. Phase 6: Tools (agentic routing)
5. Phase 7: Knowledge base (data foundation)
6. Phase 8: Follow-ups (conversation quality)
7. Phase 9: Booking (complex workflow)
8. Phase 10: Multilingual (consistency)
9. Phase 12: Persistence (data integrity)
10. Phase 13: Error handling (robustness)
11. Phase 14: Safety (medical compliance)

---

## Success Metrics

- [ ] Inbound calls answered correctly
- [ ] DTMF selection working, language locked
- [ ] Personalized greetings with patient name
- [ ] STT-to-response latency < 3 seconds
- [ ] 10+ different healthcare questions answered correctly
- [ ] Test aliases resolved (CBC, TSH, etc.)
- [ ] Booking workflow turn-by-turn collection
- [ ] Multilingual consistency (no language switching)
- [ ] 100% of conversations saved to database
- [ ] No automatic transfers (all calls user-controlled)
- [ ] Natural conversation quality (female receptionist tone)
- [ ] Medical safety guardrails active
- [ ] Multiple concurrent calls isolated
- [ ] All errors handled gracefully

---

Generated: December 15, 2026
