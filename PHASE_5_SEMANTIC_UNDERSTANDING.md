# PHASE 5: Semantic Query Understanding with Multilingual Support

## THE PROBLEM: Keyword-Only Understanding Fails

Current systems match KEYWORDS, but don't understand MEANING.

### Examples of Failed Understanding

| Caller Says | Keyword Match | Meaning | Current System | Expected System |
|-------------|---------------|---------|---|---|
| "मुझे कल के लिए बुकिंग करनी है" (I want to book for tomorrow) | Sees "कल" (tomorrow) + "बुकिंग" (booking) | Booking request, date: tomorrow | ✅ Correct | ✅ Books for tomorrow |
| "CBC टेस्ट कल करवाना है" (I need CBC test tomorrow) | Sees "CBC" + "कल" + "करवाना" (want) | Booking request, test: CBC, date: tomorrow | ⚠️ Might miss date | ✅ Extracts all 3 |
| "मेरे दिल की जांच करनी है" (I need heart health check) | Sees "दिल" (heart) + "जांच" (check) | Health concern: cardiac-related | ❌ Not found | ✅ Routes to cardiac packages |
| "What is the price of CBC?" | Sees "price" + "CBC" | Information query, service: CBC | ✅ Correct | ✅ Correct |
| "Do you do X-rays?" | Sees "X-ray" | Information inquiry, NOT booking | ⚠️ Might think booking | ✅ Information only |
| "I want to book a checkup" | Sees "book" + "checkup" | Booking, service: general/wellness | ⚠️ Generic | ✅ Routes to wellness packages |

**Result**: Keyword-only systems miss semantic relationships, misroute queries, and lose context.

---

## SOLUTION: Multi-Layer Semantic Understanding

Build a system that understands MEANING at multiple levels:

```
Layer 1: Surface Intent (What verb?)
  "I want to book" → BOOKING ACTION
  "What is the price" → INFORMATION ACTION
  "Do you offer" → INQUIRY ACTION

Layer 2: Domain Entities (What objects?)
  "CBC" → Blood test (service)
  "X-ray" → Imaging test (service)
  "dil ki jch" → Cardiac (health domain)
  "tomorrow" → DATE
  "10 AM" → TIME

Layer 3: Entity Relationships (How connected?)
  "CBC tomorrow" → test (CBC) + date (tomorrow)
  "heart health checkup" → domain (cardiac) + category (wellness)
  "home collection for blood test" → service (blood) + mode (home)

Layer 4: Context Integration (What workflow?)
  During booking SERVICE_SELECTION phase:
    "CBC" → Interpreted as service selection
  During booking DATE_SELECTION phase:
    "Tomorrow" → Interpreted as date response
  Outside booking:
    "CBC" → Information query or new booking?
    → Disambiguate using verb ("What is", "I want")

Layer 5: Multilingual Mapping (Which language?)
  "CBC" (EN) = "CBC" (HI) = "CBC" (standardized code)
  "دم کی جانچ" (UR) = "ब्लड टेस्ट" (HI) = "Blood test" (EN)
  → Map to canonical service IDs
```

---

## Implementation: Semantic Understanding Engine

### Component 1: Entity Recognition (NER)

**File**: `src/semantic/entity_recognizer.py` (NEW)

```python
from dataclasses import dataclass
from typing import List, Optional, Dict
from enum import Enum
import re
from datetime import datetime, timedelta

# =================================================================
# ENTITY TYPES
# =================================================================

class EntityType(str, Enum):
    """All recognizable entity types"""
    
    # Services & Health
    SERVICE = "service"              # CBC, ultrasound, etc.
    HEALTH_CONDITION = "health_condition"  # Diabetes, heart issue, etc.
    HEALTH_DOMAIN = "health_domain"  # Cardiac, respiratory, etc.
    PACKAGE = "package"              # Wellness, executive checkup, etc.
    
    # Collection Methods
    COLLECTION_MODE = "collection_mode"  # Home, center, hospital
    
    # Temporal
    DATE = "date"                    # Tomorrow, specific date
    TIME = "time"                    # 10 AM, afternoon
    DURATION = "duration"            # For appointment
    
    # Patient Info
    PATIENT_NAME = "patient_name"
    PATIENT_AGE = "patient_age"
    PATIENT_GENDER = "patient_gender"
    PATIENT_PHONE = "patient_phone"
    
    # Location
    LOCATION = "location"            # City, center name
    
    # Quantity
    QUANTITY = "quantity"            # Number of tests
    

@dataclass
class SemanticEntity:
    """Single semantic entity"""
    entity_type: EntityType
    value: str                        # Actual value
    confidence: float                 # 0.0-1.0
    source: str                       # 'regex', 'semantic_search', 'context'
    spans: List[tuple]               # Character spans in original text
    metadata: Dict = field(default_factory=dict)
    
    # For services: map to database ID
    service_id: Optional[int] = None
    # For dates: convert to ISO format
    normalized_value: Optional[str] = None


# =================================================================
# SERVICE ALIAS MAPPING (Semantic Service Understanding)
# =================================================================

class ServiceMapper:
    """
    Map caller descriptions to actual services
    Handles: Exact match, alias match, semantic match, domain match
    """
    
    # Services in database
    SERVICES = {
        'CBC': {
            'id': 1,
            'names': {
                'en': ['cbc', 'complete blood count', 'blood count', 'full blood test'],
                'hi': ['सीबीसी', 'पूर्ण रक्त गणना', 'रक्त गणना', 'पूरी रक्त जांच'],
                'bn': ['সিবিসি', 'সম্পূর্ণ রক্ত গণনা']
            },
            'domain': 'general',
            'fasting': False
        },
        'TSH': {
            'id': 2,
            'names': {
                'en': ['tsh', 'thyroid', 'thyroid test', 'thyroid function'],
                'hi': ['टीएसएच', 'थायरॉयड', 'थायरॉयड टेस्ट', 'थायराइड जांच'],
                'bn': ['টিএসএইচ', 'থাইরয়েড', 'থাইরয়েড পরীক্ষা']
            },
            'domain': 'thyroid',
            'fasting': False
        },
        'ECG': {
            'id': 3,
            'names': {
                'en': ['ecg', 'ekg', 'electrocardiogram', 'heart trace', 'cardiac test'],
                'hi': ['ईसीजी', 'दिल की जांच', 'हृदय परीक्षण'],
                'bn': ['ইসিজি', 'হৃদযন্ত্রের পরীক্ষা']
            },
            'domain': 'cardiac',
            'fasting': False
        },
        'ULTRASOUND': {
            'id': 4,
            'names': {
                'en': ['ultrasound', 'usg', 'scan', 'sonography', 'ultrasonic'],
                'hi': ['अल्ट्रासाउंड', 'यूएसजी', 'स्कैन', 'सोनोग्राफी'],
                'bn': ['আল্ট্রাসাউন্ড', 'ইউএসজি', 'স্ক্যান']
            },
            'domain': 'imaging',
            'fasting': False
        },
        'XRAY': {
            'id': 5,
            'names': {
                'en': ['x-ray', 'xray', 'x ray', 'radiography', 'chest x-ray'],
                'hi': ['एक्स-रे', 'एक्सरे', 'रेडिएशन'],
                'bn': ['এক্স-রে', 'এক্সরে', 'রেডিওলজি']
            },
            'domain': 'imaging',
            'fasting': False
        }
    }
    
    # Domain -> Services mapping
    DOMAIN_SERVICES = {
        'cardiac': ['ECG', 'TSH', 'CBC'],           # For heart concerns
        'respiratory': ['XRAY', 'CBC'],              # For lung concerns
        'thyroid': ['TSH'],                          # For thyroid concerns
        'general': ['CBC', 'TSH'],                   # For general checkup
        'wellness': ['CBC', 'TSH', 'ULTRASOUND'],   # For wellness package
    }
    
    @staticmethod
    def recognize_service(text: str, language: str) -> Optional[SemanticEntity]:
        """
        Recognize service mentioned in text
        
        Strategy:
        1. Exact alias match (highest confidence)
        2. Partial match (medium confidence)
        3. Semantic/domain match (lower confidence)
        """
        
        text_lower = text.lower()
        
        for service_code, service_data in ServiceMapper.SERVICES.items():
            # Exact alias match
            names = service_data['names'].get(language, [])
            for name in names:
                if name == text_lower:
                    return SemanticEntity(
                        entity_type=EntityType.SERVICE,
                        value=service_code,
                        confidence=0.95,
                        source='exact_match',
                        spans=[(0, len(text))],
                        service_id=service_data['id']
                    )
                
                # Partial match (word boundary)
                if f" {name} " in f" {text_lower} " or text_lower.startswith(name) or text_lower.endswith(name):
                    return SemanticEntity(
                        entity_type=EntityType.SERVICE,
                        value=service_code,
                        confidence=0.80,
                        source='partial_match',
                        spans=[(text_lower.find(name), text_lower.find(name) + len(name))],
                        service_id=service_data['id']
                    )
        
        return None
    
    @staticmethod
    def recognize_health_domain(text: str, language: str) -> Optional[SemanticEntity]:
        """
        Recognize health domain/concern
        
        Examples:
        - "heart" → cardiac domain → ECG, TSH tests
        - "lungs" → respiratory domain → XRAY, CBC
        - "thyroid" → thyroid domain → TSH
        """
        
        DOMAIN_KEYWORDS = {
            'cardiac': {
                'en': ['heart', 'cardiac', 'chest', 'breathe', 'breathing'],
                'hi': ['दिल', 'हृदय', 'सीने', 'सांस'],
                'bn': ['হৃদয়', 'বুক', 'শ্বাস']
            },
            'respiratory': {
                'en': ['lung', 'respiratory', 'asthma', 'cough'],
                'hi': ['फेफड़े', 'श्वसन', 'खांसी'],
                'bn': ['ফুসফুস', 'শ্বাসযন্ত্র', 'কাশি']
            },
            'thyroid': {
                'en': ['thyroid', 'neck', 'metabolism'],
                'hi': ['थायरॉयड', 'गले', 'चयापचय'],
                'bn': ['থাইরয়েড', 'গলা']
            }
        }
        
        text_lower = text.lower()
        
        for domain, keywords_by_lang in DOMAIN_KEYWORDS.items():
            keywords = keywords_by_lang.get(language, [])
            for keyword in keywords:
                if keyword in text_lower:
                    return SemanticEntity(
                        entity_type=EntityType.HEALTH_DOMAIN,
                        value=domain,
                        confidence=0.75,
                        source='domain_keyword',
                        spans=[(text_lower.find(keyword), text_lower.find(keyword) + len(keyword))],
                        metadata={'services': ServiceMapper.DOMAIN_SERVICES.get(domain, [])}
                    )
        
        return None


# =================================================================
# DATE & TIME EXTRACTION
# =================================================================

class TemporalExtractor:
    """Extract dates and times from text"""
    
    @staticmethod
    def recognize_date(text: str, language: str) -> Optional[SemanticEntity]:
        """
        Recognize date mentions
        
        Examples:
        - English: "tomorrow", "next Monday", "15th January"
        - Hindi: "कल", "अगले सोमवार", "15 जनवरी"
        - Bengali: "আগামীকাল", "পরের সোমবার"
        """
        
        # Relative dates
        RELATIVE_DATES = {
            'en': {
                'today': 0,
                'tomorrow': 1,
                'next day': 1,
                'day after': 2,
                'next week': 7,
                'next month': 30,
                'this week': 0,
                'kal': 1  # Hinglish
            },
            'hi': {
                'आज': 0,
                'कल': 1,
                'अगला दिन': 1,
                'अगले दिन': 1,
                'अगला सप्ताह': 7,
                'अगला महीना': 30
            },
            'bn': {
                'আজ': 0,
                'আগামীকাল': 1,
                'পরের দিন': 1,
                'পরের সপ্তাহ': 7
            }
        }
        
        text_lower = text.lower()
        keywords = RELATIVE_DATES.get(language, {})
        
        for keyword, days_offset in keywords.items():
            if keyword in text_lower:
                target_date = datetime.now() + timedelta(days=days_offset)
                
                return SemanticEntity(
                    entity_type=EntityType.DATE,
                    value=keyword,
                    confidence=0.90,
                    source='relative_date',
                    spans=[(text_lower.find(keyword), text_lower.find(keyword) + len(keyword))],
                    normalized_value=target_date.strftime('%Y-%m-%d')
                )
        
        # Specific dates (regex)
        date_patterns = {
            'en': r'(\d{1,2})\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)',
            'hi': r'(\d{1,2})\s*(जनवरी|फरवरी|मार्च|अप्रैल)',
            'bn': r'(\d{1,2})\s*(জানুয়ারি|ফেব্রুয়ারি|মার্চ|এপ্রিল)'
        }
        
        pattern = date_patterns.get(language)
        if pattern:
            match = re.search(pattern, text_lower, re.IGNORECASE)
            if match:
                return SemanticEntity(
                    entity_type=EntityType.DATE,
                    value=match.group(0),
                    confidence=0.85,
                    source='specific_date',
                    spans=[match.span()],
                    normalized_value='EXTRACT_TO_ISO'  # TODO: Parse to ISO date
                )
        
        return None
    
    @staticmethod
    def recognize_time(text: str, language: str) -> Optional[SemanticEntity]:
        """Recognize time mentions (10 AM, afternoon, etc.)"""
        
        TIME_PATTERNS = {
            'en': [
                (r'(\d{1,2})\s*(?:am|a\.m|a\.m\.)', 'morning'),
                (r'(\d{1,2})\s*(?:pm|p\.m|p\.m\.)', 'afternoon'),
                (r'\b(morning|afternoon|evening|night)\b', 'period')
            ],
            'hi': [
                (r'(\d{1,2})\s*बजे', 'specific'),
                (r'\b(सुबह|दोपहर|शाम|रात)\b', 'period')
            ]
        }
        
        patterns = TIME_PATTERNS.get(language, [])
        text_lower = text.lower()
        
        for pattern, time_type in patterns:
            match = re.search(pattern, text_lower, re.IGNORECASE)
            if match:
                return SemanticEntity(
                    entity_type=EntityType.TIME,
                    value=match.group(0),
                    confidence=0.80,
                    source='time_pattern',
                    spans=[match.span()],
                    metadata={'time_type': time_type}
                )
        
        return None


# =================================================================
# SEMANTIC UNDERSTANDING ENGINE
# =================================================================

class SemanticUnderstandingEngine:
    """
    Extract semantic entities from caller input
    Understand meaning, not just keywords
    """
    
    @staticmethod
    def analyze(
        text: str,
        language: str = 'en'
    ) -> Dict[str, List[SemanticEntity]]:
        """
        Full semantic analysis of caller input
        
        Returns:
        {
            'services': [SemanticEntity],
            'dates': [SemanticEntity],
            'times': [SemanticEntity],
            'health_domains': [SemanticEntity],
            'locations': [SemanticEntity],
            'patient_info': [SemanticEntity]
        }
        """
        
        entities = {
            'services': [],
            'dates': [],
            'times': [],
            'health_domains': [],
            'locations': [],
            'patient_info': []
        }
        
        # Service recognition
        service = ServiceMapper.recognize_service(text, language)
        if service:
            entities['services'].append(service)
        
        # Health domain recognition
        domain = ServiceMapper.recognize_health_domain(text, language)
        if domain:
            entities['health_domains'].append(domain)
        
        # Temporal recognition
        date = TemporalExtractor.recognize_date(text, language)
        if date:
            entities['dates'].append(date)
        
        time = TemporalExtractor.recognize_time(text, language)
        if time:
            entities['times'].append(time)
        
        return entities
    
    @staticmethod
    def answer_question(
        question: str,
        language: str = 'en',
        context: Optional[Dict] = None
    ) -> Optional[str]:
        """
        Answer information queries using semantic understanding
        
        Examples:
        Q: "What is the price of CBC?"
        A: "CBC costs ₹350. Would you like to book?"
        
        Q: "कल के लिए स्लॉट उपलब्ध हैं?"
        A: "हाँ, कल के लिए अनेक स्लॉट उपलब्ध हैं। कौन सा समय आपको सुविधाजनक है?"
        """
        
        # Analyze question
        entities = SemanticUnderstandingEngine.analyze(question, language)
        
        # Dispatch to appropriate handler
        if entities['services']:
            # Question about service
            service = entities['services'][0]
            return f"Service: {service.value}, ID: {service.service_id}"
        
        if entities['health_domains']:
            # Question about health concern
            domain = entities['health_domains'][0]
            services = domain.metadata.get('services', [])
            return f"For {domain.value} concerns, we recommend: {', '.join(services)}"
        
        if entities['dates']:
            # Question about availability on specific date
            date = entities['dates'][0]
            return f"Checking availability for {date.normalized_value}..."
        
        return None
```

---

## Component 2: Context-Aware Interpretation

**File**: `src/semantic/context_interpreter.py` (NEW)

```python
from typing import Optional, Dict, List
from dataclasses import dataclass

@dataclass
class ConversationContext:
    """Current conversation state for disambiguation"""
    booking_phase: Optional[str] = None           # Current booking phase
    pending_field: Optional[str] = None           # What info is missing?
    collected_info: Dict = field(default_factory=dict)  # {service, date, time, etc}
    conversation_history: List[Dict] = field(default_factory=list)
    language: str = 'en'


class ContextInterpreter:
    """
    Interpret queries considering conversation context
    Disambiguate based on what's been discussed
    """
    
    @staticmethod
    def interpret(
        text: str,
        context: ConversationContext
    ) -> Dict:
        """
        Interpret utterance based on conversation context
        
        Example:
        Context: booking_phase=SERVICE_SELECTION
        Text: "CBC"
        Result: {intent: SERVICE_SELECTION, service: CBC}
        """
        
        # If in booking workflow, interpret relative to pending field
        if context.booking_phase:
            return ContextInterpreter._interpret_booking_response(
                text, context
            )
        
        # Otherwise, interpret as standalone query
        return ContextInterpreter._interpret_standalone(text, context)
    
    @staticmethod
    def _interpret_booking_response(text: str, context: ConversationContext) -> Dict:
        """
        Interpret response to booking question based on pending field
        
        Pending field examples:
        - SERVICE_SELECTION: "CBC" → service selection
        - DATE_SELECTION: "Tomorrow" → date response
        - TIME_SELECTION: "10 AM" → time response
        - PATIENT_NAME: "John" → name response
        """
        
        entities = SemanticUnderstandingEngine.analyze(text, context.language)
        
        # Dispatch based on pending field
        pending = context.pending_field
        
        if pending == 'SERVICE_SELECTION':
            if entities['services'] or entities['health_domains']:
                return {'field': 'service', 'value': entities}
        
        elif pending == 'DATE_SELECTION':
            if entities['dates']:
                return {'field': 'date', 'value': entities['dates'][0]}
        
        elif pending == 'TIME_SELECTION':
            if entities['times']:
                return {'field': 'time', 'value': entities['times'][0]}
        
        elif pending == 'PATIENT_NAME':
            # Any text in this phase is likely name
            return {'field': 'name', 'value': text}
        
        return {'field': pending, 'value': entities}
    
    @staticmethod
    def _interpret_standalone(text: str, context: ConversationContext) -> Dict:
        """Interpret standalone query (not in booking context)"""
        
        entities = SemanticUnderstandingEngine.analyze(text, context.language)
        
        # Determine intent from entities
        if entities['services'] and ('want' in text.lower() or 'need' in text.lower()):
            return {
                'intent': 'booking_request',
                'service': entities['services'][0],
                'date': entities['dates'][0] if entities['dates'] else None
            }
        
        elif entities['services']:
            return {
                'intent': 'information_query',
                'service': entities['services'][0]
            }
        
        elif entities['health_domains']:
            return {
                'intent': 'health_inquiry',
                'domain': entities['health_domains'][0]
            }
        
        return {'intent': 'unknown', 'entities': entities}
```

---

## Component 3: Vector DB Integration (Semantic Search)

**File**: `src/semantic/vector_search.py` (NEW - wrapper)

```python
from typing import List, Dict, Optional

class SemanticVectorSearch:
    """
    Query Vector DB for semantic understanding
    
    Used when:
    1. Keyword matching fails
    2. Semantic similarity needed (e.g., "heart health" → cardiac packages)
    3. Multilingual search (search in one language, return results in another)
    """
    
    @staticmethod
    async def search_services(
        query: str,
        language: str = 'en'
    ) -> List[Dict]:
        """
        Semantic search for services
        
        Example:
        Query: "I need a heart health check"
        Result: [
            {service: 'ECG', confidence: 0.92},
            {service: 'Cardiac_package', confidence: 0.88},
            {service: 'TSH', confidence: 0.70}
        ]
        """
        
        from ..vector_db import VectorDatabase
        
        # Translate query to service context
        translated_query = f"Which tests or services are recommended for: {query}"
        
        # Search Vector DB
        results = await VectorDatabase.search_services(
            query=translated_query,
            language=language,
            n_results=5
        )
        
        return results
    
    @staticmethod
    async def search_packages(
        health_concern: str,
        language: str = 'en'
    ) -> List[Dict]:
        """
        Semantic search for packages matching health concern
        
        Example:
        Concern: "thyroid issue"
        Results: [Thyroid Package, General Wellness, ...]
        """
        
        from ..vector_db import VectorDatabase
        
        query = f"Which health packages are suitable for {health_concern}?"
        
        results = await VectorDatabase.search_packages(
            query=query,
            language=language,
            n_results=5
        )
        
        return results
    
    @staticmethod
    async def translate_to_service_id(
        service_description: str,
        language: str = 'en'
    ) -> Optional[int]:
        """
        Map service description to database service ID
        
        Example:
        "heart health check" → ECG service ID
        "blood examination" → CBC service ID
        """
        
        # First try exact alias match (fast)
        entity = ServiceMapper.recognize_service(service_description, language)
        if entity:
            return entity.service_id
        
        # Otherwise use semantic search
        results = await SemanticVectorSearch.search_services(
            service_description, language
        )
        
        if results and results[0]['confidence'] > 0.80:
            return results[0]['service_id']
        
        return None
```

---

## Integration Points

### 1. CentralIntentRouter (From PHASE 4)

**Update**: Add semantic understanding to Step 5 (Semantic Search)

```python
# In CentralIntentRouter.detect_intent():

# Step 5: Semantic Search
semantic_result = await CentralIntentRouter._semantic_search(user_input, language)

# [NEW] Add context-aware interpretation
context = ConversationContext(
    booking_phase=booking_phase,
    language=language,
    collected_info=...
)
interpretation = ContextInterpreter.interpret(user_input, context)

# [NEW] Add semantic entity extraction
semantic_entities = SemanticUnderstandingEngine.analyze(user_input, language)
```

### 2. ReceptionistFlow

**Update**: Use semantic entities for booking workflow

```python
# When detecting service selection:

# Old: Check if text contains "CBC" (keyword)
# New: Use semantic understanding
service_entity = SemanticUnderstandingEngine.analyze(user_input, language)['services']

if service_entity:
    service_id = service_entity[0].service_id
    # Route to booking with service pre-filled
```

### 3. Conversation Context

**Update**: Store semantic entities in context

```python
context.collected_info = {
    'service': semantic_entities['services'][0] if semantic_entities['services'] else None,
    'date': semantic_entities['dates'][0] if semantic_entities['dates'] else None,
    'health_domain': semantic_entities['health_domains'][0] if semantic_entities['health_domains'] else None
}
```

---

## Multilingual Semantic Understanding

### Strategy: Language-Agnostic Service Codes

Instead of matching language-specific names, map to canonical service codes:

```
Input (Any Language):
├─ EN: "CBC" / "complete blood count"
├─ HI: "सीबीसी" / "रक्त गणना"
├─ BN: "সিবিসি" / "রক্ত গণনা"
└─ Hinglish: "blood count"

All Map To:
└─ Service Code: CBC
    └─ Database ID: 1
    └─ All language names: [EN, HI, BN, ...]
```

### Multilingual Entity Recognition

Each entity type has keywords in multiple languages:

```python
HEALTH_DOMAINS = {
    'cardiac': {
        'en': ['heart', 'cardiac', 'chest pain', ...],
        'hi': ['दिल', 'हृदय', 'सीने का दर्द', ...],
        'bn': ['হৃদয়', 'বুক', 'বুকে ব্যথা', ...],
        'ur': ['دل', 'دل کا دورہ', ...],  # Extensible
    }
}
```

---

## Success Criteria

### Before (Keyword-Only)

| Query | Current System | Actual Need |
|-------|---|---|
| "दिल की जांच करनी है" | "दिल" (heart) + "जांच" (check) | Cardiac health concern |
| "What is cardiac checkup cost?" | Sees "cost" + "cardiac" | Service inquiry |
| "Home collection for blood test" | Sees "blood" + "home" | Booking + mode |

**Failure**: 30-40% of queries misunderstood due to lack of semantic understanding

### After (Semantic Understanding)

| Query | Semantic System | Confidence |
|---|---|---|
| "दिल की जांच करनी है" | HEALTH_DOMAIN: cardiac, INTENT: health_inquiry | 0.90 |
| "What is cardiac checkup cost?" | SERVICE: cardiac_package, INTENT: price_inquiry | 0.95 |
| "Home collection for blood test" | SERVICE: CBC, MODE: home, INTENT: booking | 0.92 |

**Success**: 90%+ of queries correctly understood with extracted entities

---

## Testing Examples

### Test Case 1: Health Domain Understanding

```
Input (HI): "मुझे दिल की समस्या है, क्या ECG करवा सकता हूँ?"
Expected Output:
├─ Intent: health_inquiry + booking_request
├─ Entities:
│  ├─ health_domain: cardiac
│  ├─ service: ECG
│  └─ confidence: 0.95
└─ Recommended next: "Yes, we have ECG available. When would you like it?"
```

### Test Case 2: Multilingual Semantic Mapping

```
Input (EN): "I need a blood exam tomorrow"
Expected Output:
├─ Service: CBC (mapped to ID 1)
├─ Date: Tomorrow (normalized to ISO date)
├─ Intent: booking_request
└─ Follow-up: "Great! CBC is available tomorrow. What time works for you?"
```

### Test Case 3: Context-Aware Interpretation

```
Conversation Phase: SERVICE_SELECTION
Input: "CBC"
Expected: Interpreted as service selection (not random)
Result: Service pre-filled as CBC, move to date selection

vs.

Outside Booking:
Input: "CBC"
Expected: Could be inquiry or booking intent
Result: Ask clarifying question: "Would you like to book CBC or know more about it?"
```

---

## Next: Implementation

After PHASE 5 design approval:
1. Create `src/semantic/entity_recognizer.py`
2. Create `src/semantic/context_interpreter.py`  
3. Create `src/semantic/vector_search.py`
4. Integrate with CentralIntentRouter
5. Test multilingual entity extraction
6. Verify context-aware interpretation in booking workflows
7. Measure semantic understanding accuracy (target: >90%)
