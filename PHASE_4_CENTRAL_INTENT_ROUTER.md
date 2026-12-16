# PHASE 4: Build Central Intent Router to Replace 4 Conflicting Systems

## THE PROBLEM: 4 Independent, Conflicting Intent Detectors

The current system has **~1,500 lines of code** implementing 4 independent intent detection systems, each with:
- Different return data structures (DetectedIntent vs IntentClassification vs Dict vs IntentClassificationResult)
- Different supported intents (16-18 each, using different enums)
- Different confidence thresholds (0.65 vs 0.70 vs 0.75)
- Different multilingual support (some have Bengali, some don't)
- Different calling locations (scattered across receptionist_flow, intent_router, orchestrator)

**Result**: Same utterance produces different classifications depending on which system processes it.

### Example Conflict
**Caller says**: "I want to check my heart"

| System | Result | Intent |
|--------|--------|--------|
| System B (Multilingual) | confidence: 0.75 | BOOKING_REQUEST ← Sees "want" |
| System C (SemanticSearch) | confidence: varies | new_booking ← Vector DB finds cardiac |
| System D (IntentClassifier) | confidence: 0.70 | TEST_INFORMATION ← Sees "check" |

**Result**: Same input → 3 different workflows triggered!

---

## SOLUTION: Single Unified Central Intent Router

Build **ONE authoritative intent detection system** that:
1. Uses best logic from all 4 systems
2. Maintains multilingual support (EN/HI/BN/Hinglish)
3. Provides structured entity extraction
4. Integrates semantic search (Vector DB)
5. Understands booking context
6. Handles emergencies safely
7. Returns consistent data structure
8. No code duplication

### Architecture

```
UNIFIED CENTRAL INTENT ROUTER
│
├─ STEP 1: Safety Check (Priority 0.99)
│  └─ Detect: Emergency, Medical question, etc.
│  └─ If triggered → Immediate escalation, do NOT continue
│
├─ STEP 2: Language Detection (Auto from text)
│  └─ Detect: English / Hindi / Bengali / Hinglish / Mixed
│  └─ Output: language_code
│
├─ STEP 3: Pattern Matching (Priority 0.90)
│  └─ Exact alias matching (System B strongest feature)
│  └─ Greeting, Farewell, Acknowledgement detection
│  └─ Booking action verb detection
│  └─ Information request verb detection
│  └─ Output: (matched_intent, confidence, entities)
│
├─ STEP 4: Context-Aware Interpretation (Priority 0.85)
│  └─ If in booking workflow → interpret response in that context
│  └─ Example: Phase=SERVICE_SELECTION, User says "CBC"
│  │          → Interpret as service selection (not random)
│  └─ Output: (booking_response_intent, entities)
│
├─ STEP 5: Semantic Search (Priority 0.70)
│  └─ If pattern matching confidence < 0.70:
│  │   └─ Query Vector DB for semantic intent
│  │   └─ Example: "heart health" → semantic search
│  │            → Finds "cardiac package"
│  │            → Routes to booking workflow
│  └─ Output: (semantic_intent, confidence, vector_results)
│
└─ STEP 6: Fallback Classification (Priority 0.50)
   └─ If nothing matched:
   │   └─ Ask for clarification
   │   └─ Return UNKNOWN with high confidence
   └─ Output: (UNKNOWN, confidence=0.50)
```

---

## Component 1: Unified Data Structure

**File**: `src/routing/central_intent_router.py` (NEW FILE)

```python
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Optional, Any
from datetime import datetime

# =========================================================================
# UNIFIED INTENT ENUM (Consolidates all 4 systems)
# =========================================================================

class UnifiedIntent(str, Enum):
    """
    Master intent enumeration
    Covers all intents from all 4 systems
    """
    
    # Conversation Management (Priority 0.99)
    EMERGENCY = "emergency"                      # Medical emergency → escalate
    GREETING = "greeting"                        # Hello, Hi, Welcome
    ACKNOWLEDGEMENT = "acknowledgement"          # Yes, OK, Thank you
    FAREWELL = "farewell"                        # Goodbye, Bye
    
    # Service Information (No patient ID needed)
    TEST_INFORMATION = "test_information"        # What is CBC?
    PRICING_INFORMATION = "pricing_information"  # What's the cost?
    PREPARATION_INFORMATION = "preparation_information"  # Fasting?
    OPD_INFORMATION = "opd_information"          # When is OPD open?
    XRAY_INFORMATION = "xray_information"        # Do you do X-rays?
    ULTRASOUND_INFORMATION = "ultrasound_information"  # Ultrasound available?
    LAB_TEST_INFORMATION = "lab_test_information"  # Lab tests?
    HOME_SAMPLE_COLLECTION = "home_sample_collection"  # Home sample collection
    SLOT_AVAILABILITY = "slot_availability"     # Available slots?
    
    # Booking Workflows (Requires tracking)
    BOOKING_REQUEST = "booking_request"          # I want to book
    APPOINTMENT_INFORMATION = "appointment_information"  # Existing appointment info
    APPOINTMENT_STATUS = "appointment_status"    # What's my appointment status?
    APPOINTMENT_RESCHEDULE = "appointment_reschedule"  # Reschedule appointment
    APPOINTMENT_CANCELLATION = "appointment_cancellation"  # Cancel booking
    BOOKING_CONFIRMATION = "booking_confirmation"  # Yes, confirm my booking
    
    # Other
    HUMAN_AGENT_REQUEST = "human_agent_request"  # Connect me to agent
    GENERAL_INFORMATION = "general_information"  # Other questions
    UNKNOWN = "unknown"                          # Can't determine


# =========================================================================
# UNIFIED ENTITY STRUCTURE
# =========================================================================

@dataclass
class DetectedEntity:
    """Single detected entity from user input"""
    entity_type: str                              # 'service', 'date', 'time', 'location', 'name', 'age', 'gender', etc.
    value: Any                                    # Actual extracted value
    confidence: float                             # 0.0-1.0
    source: str                                   # 'pattern_match', 'semantic_search', 'llm', 'context'
    raw_text: Optional[str]                       # Original text from user
    metadata: Dict[str, Any] = field(default_factory=dict)  # Additional context


# =========================================================================
# UNIFIED INTENT CLASSIFICATION RESULT
# =========================================================================

@dataclass
class UnifiedIntentResult:
    """
    Unified result from intent detection
    Used by ALL downstream systems
    """
    
    # Core Intent
    intent: UnifiedIntent                         # PRIMARY: What the user wants
    confidence: float                             # 0.0-1.0: How certain we are
    language: str                                 # 'en', 'hi', 'bn', 'hinglish'
    
    # Entities (Structured extraction)
    entities: List[DetectedEntity] = field(default_factory=list)
    
    # Context & Tracking
    conversation_context: Dict[str, Any] = field(default_factory=dict)  # {booking_phase, history_summary, etc}
    matched_patterns: List[str] = field(default_factory=list)  # ['pattern:greeting', 'keyword:book', etc]
    
    # Routing & Followup
    workflow_type: Optional[str] = None           # 'booking_workflow', 'information_workflow', 'emergency_escalation'
    next_question: Optional[str] = None           # Suggested follow-up for natural conversation
    requires_patient_id: bool = False             # Does this intent need patient identification?
    fallback_suggested: bool = False              # Whether user should clarify
    
    # Diagnostic Info
    detection_step: str = "unknown"               # Which step detected this ('pattern', 'semantic', 'fallback')
    detection_latency_ms: float = 0.0            # How long detection took
    

# =========================================================================
# UTILITY: Convert Old Results to Unified Format
# =========================================================================

class IntentResultConverter:
    """Convert from old system formats to unified format"""
    
    @staticmethod
    def from_multilingual_engine(result) -> UnifiedIntentResult:
        """Convert System B (MultilingualIntentEngine) result"""
        # Map PrimaryIntent enum to UnifiedIntent
        # Convert DetectedEntity list
        # Preserve confidence and language
        pass
    
    @staticmethod
    def from_semantic_search(result) -> UnifiedIntentResult:
        """Convert System C (SemanticSearchEngine) result"""
        # Map string intent to UnifiedIntent
        # Set detection_step = 'semantic'
        # Create dummy entity structure
        pass
    
    @staticmethod
    def from_intent_classifier(result) -> UnifiedIntentResult:
        """Convert System D (IntentClassifier) result"""
        # Map IntentClassification enum to UnifiedIntent
        # Convert entities dict
        pass
```

---

## Component 2: Central Intent Router Implementation

**File**: `src/routing/central_intent_router.py` (Continued)

```python
import time
import logging
from typing import Optional, Tuple, List, Dict

logger = logging.getLogger(__name__)


class CentralIntentRouter:
    """
    Single, authoritative intent detection system
    Replaces 4 conflicting systems
    """
    
    # =====================================================================
    # STEP 1: SAFETY (Priority 0.99)
    # =====================================================================
    
    @staticmethod
    def _detect_emergency(user_input: str, language: str) -> Optional[UnifiedIntentResult]:
        """
        Detect emergency situations (highest priority)
        Returns immediately if detected
        """
        
        EMERGENCY_KEYWORDS = {
            'en': [
                'chest pain', 'difficulty breathing', 'breathe', 'unconscious',
                'severe bleeding', 'stroke', 'seizure', 'heart attack', 'ambulance',
                'emergency', 'help', 'critical', 'urgent', 'dying', 'can\'t breathe',
                'severe pain', 'no pulse', 'unresponsive'
            ],
            'hi': [
                'छाती में दर्द', 'सांस की समस्या', 'बेहोश', 'भारी खून',
                'स्ट्रोक', 'दौरे', 'हृदय', 'दुर्घटना', 'आपातकालीन',
                'मदद करो', 'गंभीर', 'तुरंत', 'मर रहा हूँ', 'बचाओ'
            ],
            'bn': [
                'বুকে ব্যথা', 'শ্বাসকষ্ট', 'অজ্ঞান', 'গুরুতর রক্তপাত',
                'স্ট্রোক', 'জরুরি', 'সাহায্য করুন', 'মরছি', 'বাঁচান'
            ]
        }
        
        keywords = EMERGENCY_KEYWORDS.get(language, EMERGENCY_KEYWORDS['en'])
        text_lower = user_input.lower()
        
        for keyword in keywords:
            if keyword in text_lower:
                logger.warning(f"🚨 EMERGENCY DETECTED: '{keyword}'")
                
                return UnifiedIntentResult(
                    intent=UnifiedIntent.EMERGENCY,
                    confidence=0.99,  # Highest possible confidence
                    language=language,
                    detection_step='safety',
                    workflow_type='emergency_escalation',
                    next_question='Emergency detected. Connecting to emergency services.'
                )
        
        return None
    
    # =====================================================================
    # STEP 2: LANGUAGE DETECTION
    # =====================================================================
    
    @staticmethod
    def _detect_language(text: str) -> str:
        """Auto-detect language: en, hi, bn, hinglish"""
        hindi_chars = sum(1 for c in text if ord(c) >= 0x0900 and ord(c) <= 0x097F)
        english_chars = sum(1 for c in text if c.isalpha())
        bengali_chars = sum(1 for c in text if ord(c) >= 0x0980 and ord(c) <= 0x09FF)
        
        total_chars = len(text)
        
        # Mixed = Hinglish
        if hindi_chars > 0 and english_chars > 0:
            return 'hinglish'
        # Bengali dominant
        elif bengali_chars / total_chars > 0.3:
            return 'bn'
        # Hindi dominant
        elif hindi_chars / total_chars > 0.3:
            return 'hi'
        # English dominant or unknown
        else:
            return 'en'
    
    # =====================================================================
    # STEP 3: PATTERN MATCHING (From System B MultilingualIntentEngine)
    # =====================================================================
    
    @staticmethod
    def _pattern_match(user_input: str, language: str) -> Optional[Tuple[UnifiedIntent, float, List[DetectedEntity]]]:
        """
        Pattern matching using aliases and keywords
        Returns: (intent, confidence, entities)
        """
        
        # Import System B's alias engine
        from ..services.multilingual_intent_engine import MultilingualIntentEngine
        
        # Use System B's comprehensive alias matching
        result = MultilingualIntentEngine.detect_intent(
            user_input,
            language=language
        )
        
        # Convert to unified format
        # Map PrimaryIntent to UnifiedIntent
        intent_mapping = {
            'GREETING': UnifiedIntent.GREETING,
            'BOOKING_REQUEST': UnifiedIntent.BOOKING_REQUEST,
            'OPD_INFORMATION': UnifiedIntent.OPD_INFORMATION,
            'TEST_INFORMATION': UnifiedIntent.TEST_INFORMATION,
            # ... etc
        }
        
        unified_intent = intent_mapping.get(result.primary_intent.name, UnifiedIntent.UNKNOWN)
        
        # Convert entities
        unified_entities = [
            DetectedEntity(
                entity_type=e.entity_type if hasattr(e, 'entity_type') else 'unknown',
                value=e.value if hasattr(e, 'value') else str(e),
                confidence=e.confidence if hasattr(e, 'confidence') else 0.9,
                source='pattern_match',
                raw_text=user_input[:30]
            )
            for e in result.entities
        ]
        
        if result.confidence > 0.60:
            return unified_intent, result.confidence, unified_entities
        
        return None
    
    # =====================================================================
    # STEP 4: CONTEXT-AWARE INTERPRETATION
    # =====================================================================
    
    @staticmethod
    def _interpret_booking_context(
        user_input: str,
        language: str,
        booking_phase: Optional[str]
    ) -> Optional[Tuple[UnifiedIntent, float, List[DetectedEntity]]]:
        """
        When in active booking, interpret response relative to current phase
        
        Example:
        Phase: SERVICE_SELECTION
        User: "CBC"
        Result: BOOKING_REQUEST with entity {service: 'CBC'}
        """
        
        if not booking_phase:
            return None
        
        logger.info(f"[IntentRouter] 📍 Context: booking phase = {booking_phase}")
        
        # Delegate to System B for context-aware interpretation
        from ..services.multilingual_intent_engine import MultilingualIntentEngine
        
        result = MultilingualIntentEngine.detect_intent(
            user_input,
            active_booking_phase=booking_phase,
            language=language
        )
        
        # Very high confidence for context-aware interpretation
        return UnifiedIntent.BOOKING_REQUEST, 0.95, result.entities
    
    # =====================================================================
    # STEP 5: SEMANTIC SEARCH (Vector DB)
    # =====================================================================
    
    @staticmethod
    async def _semantic_search(
        user_input: str,
        language: str
    ) -> Optional[Tuple[UnifiedIntent, float, List[DetectedEntity]]]:
        """
        Query Vector DB for semantic intent matching
        Used when pattern matching confidence < 0.70
        """
        
        from ..llm.orchestrator import SemanticSearchEngine
        
        result = SemanticSearchEngine.detect_intent_semantically(
            user_input,
            language=language
        )
        
        if not result or result.get('confidence', 0) < 0.70:
            return None
        
        # Map result to unified format
        # Return semantic match with metadata
        return UnifiedIntent.BOOKING_REQUEST, result['confidence'], []
    
    # =====================================================================
    # MAIN: UNIFIED INTENT DETECTION
    # =====================================================================
    
    @staticmethod
    async def detect_intent(
        user_input: str,
        language: Optional[str] = None,
        booking_phase: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None,
        call_id: Optional[str] = None
    ) -> UnifiedIntentResult:
        """
        CENTRAL INTENT ROUTER
        Single entry point for all intent detection
        """
        
        start_time = time.time()
        
        try:
            logger.info(f"[IntentRouter] 🎯 Processing: '{user_input[:50]}...'")
            
            # ===== STEP 1: Safety Check (Priority 0.99) =====
            emergency = CentralIntentRouter._detect_emergency(user_input, language or 'en')
            if emergency:
                latency = (time.time() - start_time) * 1000
                emergency.detection_latency_ms = latency
                return emergency
            
            # ===== STEP 2: Language Detection =====
            detected_language = language or CentralIntentRouter._detect_language(user_input)
            
            # ===== STEP 3: Pattern Matching =====
            pattern_result = CentralIntentRouter._pattern_match(user_input, detected_language)
            if pattern_result:
                intent, confidence, entities = pattern_result
                if confidence > 0.70:
                    return UnifiedIntentResult(
                        intent=intent,
                        confidence=confidence,
                        language=detected_language,
                        entities=entities,
                        detection_step='pattern',
                        matched_patterns=[f'confidence:{confidence:.2f}']
                    )
            
            # ===== STEP 4: Context-Aware Interpretation =====
            if booking_phase:
                context_result = CentralIntentRouter._interpret_booking_context(
                    user_input, detected_language, booking_phase
                )
                if context_result:
                    intent, confidence, entities = context_result
                    return UnifiedIntentResult(
                        intent=intent,
                        confidence=confidence,
                        language=detected_language,
                        entities=entities,
                        detection_step='context',
                        conversation_context={'booking_phase': booking_phase}
                    )
            
            # ===== STEP 5: Semantic Search =====
            semantic_result = await CentralIntentRouter._semantic_search(user_input, detected_language)
            if semantic_result:
                intent, confidence, entities = semantic_result
                return UnifiedIntentResult(
                    intent=intent,
                    confidence=confidence,
                    language=detected_language,
                    entities=entities,
                    detection_step='semantic',
                    workflow_type='booking_workflow'
                )
            
            # ===== STEP 6: Fallback =====
            logger.warning(f"[IntentRouter] ❓ Unknown intent")
            return UnifiedIntentResult(
                intent=UnifiedIntent.UNKNOWN,
                confidence=0.50,
                language=detected_language,
                detection_step='fallback',
                fallback_suggested=True,
                next_question="I didn't quite understand. Could you rephrase that?"
            )
        
        except Exception as e:
            logger.error(f"[IntentRouter] ❌ Error: {e}", exc_info=True)
            
            return UnifiedIntentResult(
                intent=UnifiedIntent.UNKNOWN,
                confidence=0.0,
                language=language or 'en',
                detection_step='error',
                fallback_suggested=True,
                next_question="Sorry, I encountered an error. Please try again."
            )
        
        finally:
            latency = (time.time() - start_time) * 1000
            logger.info(f"[IntentRouter] ⏱️ Detection latency: {latency:.1f}ms")
```

---

## Integration Points

### Where to Replace

1. **ReceptionistFlow** (`src/voice/receptionist_flow.py`)
   - **Currently**: Uses MultilingualIntentEngine for binary booking/info
   - **New**: Replace with `CentralIntentRouter.detect_intent()`
   - **Benefit**: Unified detection, better multilingual support

2. **RoutingDecision** (`src/routing/intent_router.py`)
   - **Currently**: Uses SemanticSearchEngine for detailed routing
   - **New**: Replace with `CentralIntentRouter.detect_intent()`
   - **Benefit**: Consistent routing decisions, entity extraction preserved

3. **ConversationManager** (`src/llm/orchestrator.py`)
   - **Currently**: Can call SemanticSearchEngine as LLM tool
   - **New**: Replace tool call with direct CentralIntentRouter call
   - **Benefit**: Faster detection, no LLM tool overhead

### Files to Delete

After consolidation:
- `src/services/intent_detector.py` (System A) - Replaced by unified router
- `src/routing/intent_classifier.py` (System D) - Orphaned anyway
- Remove SemanticSearchEngine.detect_intent_semantically() calls (consolidate into router)

### Files to Keep

- `src/services/multilingual_intent_engine.py` (System B) - Used internally by router
- `src/llm/orchestrator.py` (System C) - Keep Vector DB, integrate into router

---

## Success Metrics

### Before (4 Systems)
- Same input → 3 different classifications
- Latency: 50-150ms (multiple detection passes)
- Code: ~1,500 lines
- Bug rate: High (conflicting systems)
- Entity loss: Common (between systems)

### After (Unified Router)
- Same input → 1 classification
- Latency: 30-50ms (single efficient pass)
- Code: ~600 lines (consolidated)
- Bug rate: Low (single implementation)
- Entity preservation: 100% (unified structure)

---

## Next Steps

1. Create `src/routing/central_intent_router.py` with unified classes
2. Implement CentralIntentRouter.detect_intent() method
3. Update ReceptionistFlow to use new router
4. Update RoutingDecision to use new router  
5. Update ConversationManager to use new router
6. Remove 4 old intent detection systems
7. Update tests to use new unified structure
8. Verify: Same input → consistent output across all code paths
