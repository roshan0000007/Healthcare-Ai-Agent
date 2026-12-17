"""
Centralized Multilingual Intent Detection & Entity Extraction Engine

Implements deterministic, context-aware intent and entity recognition for English, Hindi, and Hinglish.
Runs BEFORE general LLM/RAG to prevent hallucinated service matching and context loss.

PHASE 2 Implementation:
- Comprehensive English/Hindi/Hinglish alias matching
- Confidence-based intent classification
- Context-aware entity extraction
- Multilingual terminology normalization
- Support for STT transcription variations and typos
"""

import re
import logging
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timedelta
import unicodedata

logger = logging.getLogger(__name__)


class PrimaryIntent(str, Enum):
    """Primary intent categories"""
    GREETING = "GREETING"
    OPD_INFORMATION = "OPD_INFORMATION"
    APPOINTMENT_INFORMATION = "APPOINTMENT_INFORMATION"
    BOOKING_REQUEST = "BOOKING_REQUEST"
    SERVICE_INFORMATION = "SERVICE_INFORMATION"
    TEST_INFORMATION = "TEST_INFORMATION"
    PACKAGE_INFORMATION = "PACKAGE_INFORMATION"
    BLOOD_TEST_INFORMATION = "BLOOD_TEST_INFORMATION"  # 🔥 NEW
    LAB_TEST_INFORMATION = "LAB_TEST_INFORMATION"  # 🔥 NEW
    HOME_SAMPLE_COLLECTION = "HOME_SAMPLE_COLLECTION"
    XRAY_INFORMATION = "XRAY_INFORMATION"
    ULTRASOUND_INFORMATION = "ULTRASOUND_INFORMATION"
    PATIENT_INFORMATION = "PATIENT_INFORMATION"
    SLOT_AVAILABILITY = "SLOT_AVAILABILITY"
    BOOKING_CONFIRMATION = "BOOKING_CONFIRMATION"
    BOOKING_CANCELLATION = "BOOKING_CANCELLATION"
    BOOKING_RESCHEDULE = "BOOKING_RESCHEDULE"
    GENERAL_INFORMATION = "GENERAL_INFORMATION"
    UNKNOWN = "UNKNOWN"


@dataclass
class DetectedEntity:
    """Represents an extracted entity from user input"""
    entity_type: str  # 'service', 'date', 'time', 'location', 'name', 'age', 'gender'
    value: Any
    confidence: float  # 0.0-1.0
    source: str  # 'pattern_match', 'semantic_search', 'llm', 'context'
    raw_text: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class IntentClassification:
    """Complete intent classification result"""
    primary_intent: PrimaryIntent
    confidence: float  # 0.0-1.0
    language: str  # 'en', 'hi', 'bn'
    entities: List[DetectedEntity] = field(default_factory=list)
    conversation_context: Optional[Dict[str, Any]] = None
    matched_patterns: List[str] = field(default_factory=list)
    fallback_suggested: bool = False


class MultilingualIntentEngine:
    """
    Centralized intent detection engine supporting English, Hindi, and Hinglish.
    
    Design principles:
    1. Deterministic pattern matching BEFORE LLM/semantic search
    2. Context-aware interpretation of ambiguous queries
    3. Confidence scoring based on multiple factors
    4. Graceful fallback for unknown intents
    5. Support for multilingual mixed queries
    """
    
    # ========================================================================
    # ENGLISH ALIASES
    # ========================================================================
    
    ENGLISH_ALIASES = {
        "OPD": {
            "exact": ["opd", "op.d", "o.p.d", "o.p", "pd"],
            "partial": ["opd", "outpatient department", "outpatient", "out patient", 
                       "doctor consultation", "doctor visit", "doctor appointment", 
                       "physician consultation", "general practitioner",
                       "opd timing", "opd hours", "opd schedule", "opd timings",
                       "opd consultation", "opd visit", "oped timing", "oped hours"],
            "variations": ["opt", "opg", "opp", "opd timing", "opd hours", "opd timing", 
                          "opd timings", "opd consultation", "opd visit", "oped", "oped timing"]
        },
        "APPOINTMENT": {
            "exact": ["appointment", "appt", "appt."],
            "partial": ["appointment booking", "book appointment", "schedule appointment",
                       "doctor appointment", "doctor meeting", "doctor visit",
                       "appointment schedule", "appointment time", "appointment slot",
                       "appoint", "appointement"],  # Common typos
            "variations": ["appoinment", "avaintment", "apointment", "appoinement",
                          "appointment", "appointmnet", "appointement", "appointmint",
                          "app", "appt", "appointment booking", "make appointment"]
        },
        "BOOKING": {
            "exact": ["book", "booking", "book a", "make booking"],
            "partial": ["book appointment", "book test", "book a test", "book my test",
                       "schedule", "schedule appointment", "reserve", "reservation",
                       "make appointment", "registration", "register"],
            "variations": ["booked", "booking", "book", "booking", "buk", "bookie",
                          "scheduled", "scheduling"]
        },
        "XRAY": {
            "exact": ["x-ray", "xray", "x ray"],
            "partial": ["x-ray test", "x ray test", "xray test", "x-ray scan",
                       "radiography", "x-ray imaging", "chest x-ray", "x-ray service"],
            "variations": ["exray", "xray", "x-ray", "x ray", "ray", "x-rayed"]
        },
        "ULTRASOUND": {
            "exact": ["ultrasound", "ultra sound", "usg", "ultrasonography"],
            "partial": ["ultrasound test", "ultrasound scan", "ultra sound scan",
                       "sonography", "usg scan", "ultrasound imaging", "ultrasound service"],
            "variations": ["ultra", "ultrasou", "trasound", "sonography", "usg"]
        },
        "HOME_SAMPLE": {
            "exact": ["home sample", "home collection", "home visit"],
            "partial": ["home sample collection", "sample collection at home",
                       "collect blood at home", "collect sample at home",
                       "home blood collection", "sample at home", "home blood test"],
            "variations": ["home visit", "collect blood", "collect sample"]
        },
        "HELP": {
            "exact": ["help", "assist", "support"],
            "partial": ["need help", "can you help", "help me", "need assistance"]
        }
    }
    
    # ========================================================================
    # HINDI ALIASES  
    # ========================================================================
    
    HINDI_ALIASES = {
        "OPD": {
            "exact": ["ओपीडी", "ओ पी डी", "ओ पी", "ओपी", "पीडी"],
            "partial": ["बाह्य रोगी विभाग", "डॉक्टर से मिलना", "डॉक्टर की सलाह",
                       "डॉक्टर से मिलाना", "डॉक्टर की परामर्श", "चिकित्सक परामर्श",
                       "चिकित्सा परामर्श", "ओपीडी टाइमिंग", "ओपीडी समय", 
                       "ओपीडी खुलने का समय", "ओपीडी कब खुला है"],
            "variations": ["ओपीडी", "ओपीडी टाइमिंग", "ओपीडी समय", "ओपीडी खुलने का समय"]
        },
        "APPOINTMENT": {
            "exact": ["अपॉइंटमेंट", "अपॉइंटमेंट"],
            "partial": ["अपॉइंटमेंट बुकिंग", "अपॉइंटमेंट चाहिए", "अपॉइंटमेंट लेना",
                       "अपॉइंटमेंट कराना", "अपॉइंटमेंट बनाना", "अपॉइंटमेंट बुक करो",
                       "डॉक्टर का अपॉइंटमेंट"],
            "variations": ["अपॉइंटमेंट", "अपॉइंटमेंट", "अपॉइंटमेंट"]
        },
        "BOOKING": {
            "exact": ["बुकिंग", "बुक"],
            "partial": ["बुकिंग कराना", "बुक कराना", "बुक करना", "बुक करवाना",
                       "टेस्ट बुक करना", "जांच बुक करना", "समय लेना", "स्लॉट बुक करना",
                       "रजिस्ट्रेशन", "पंजीकरण"],
            "variations": ["बुकिंग", "बुक", "बुकड", "बुकिंग"]
        },
        "XRAY": {
            "exact": ["एक्सरे", "एक्स-रे", "एक्स रे"],
            "partial": ["एक्सरे टेस्ट", "एक्सरे जांच", "एक्सरे करवाना",
                       "एक्स-रे टेस्ट", "एक्स-रे जांच", "एक्स-रे स्कैन"],
            "variations": ["एक्सरे", "एक्स रे", "एक्स-रे"]
        },
        "ULTRASOUND": {
            "exact": ["अल्ट्रासाउंड", "अल्ट्रा साउंड", "यूएसजी"],
            "partial": ["अल्ट्रासाउंड जांच", "अल्ट्रासाउंड स्कैन", "सोनोग्राफी",
                       "यूएसजी स्कैन", "अल्ट्रासाउंड करवाना"],
            "variations": ["अल्ट्रासाउंड", "अल्ट्रा साउंड", "यूएसजी"]
        },
        "HOME_SAMPLE": {
            "exact": ["होम सैंपल", "होम कलेक्शन", "घर पर सैंपल"],
            "partial": ["होम सैंपल कलेक्शन", "घर पर सैंपल लेना", "घर से सैंपल लेना",
                       "घर पर खून की जांच", "घर पर ब्लड टेस्ट", "घर से खून लेना",
                       "ओम सैंपल", "ओम सैंपल कलेक्शन"],
            "variations": ["होम सैंपल", "घर से", "ओम सैंपल"]
        },
        # 🔥 NEW: Hindi test/lab categories
        "BLOOD_TEST": {
            "exact": ["ब्लड टेस्ट", "खून की जांच", "खून टेस्ट", "रक्त जांच"],
            "partial": ["ब्लड टेस्ट कराना", "ब्लड टेस्ट करवाना", "खून की पूरी जांच",
                       "खून जांच", "रक्त परीक्षण", "रक्त जांच करवाना",
                       "CBC", "कम्पलीट ब्लड काउंट"],
            "variations": ["ब्लड टेस्ट", "खून की जांच", "खून जांच", "रक्त जांच"]
        },
        "LAB_TEST": {
            "exact": ["लैब टेस्ट", "प्रयोगशाला जांच", "टेस्ट"],
            "partial": ["लैब टेस्ट कराना", "लैब में जांच", "प्रयोगशाला परीक्षण",
                       "जांच कराना", "मेडिकल टेस्ट", "डायग्नोस्टिक टेस्ट",
                       "शुगर टेस्ट", "थायराइड टेस्ट", "लिवर टेस्ट"],
            "variations": ["लैब टेस्ट", "लैब जांच", "प्रयोगशाला", "डायग्नोस्टिक्स"]
        },
        "TEST_INFORMATION": {
            "exact": ["टेस्ट की जानकारी", "जांच की जानकारी", "टेस्ट कीमत"],
            "partial": ["टेस्ट कीमत क्या है", "टेस्ट की कीमत", "जांच कितने में होगी",
                       "टेस्ट में क्या होता है", "टेस्ट की तैयारी", "टेस्ट से पहले क्या करें",
                       "टेस्ट के बाद क्या हो", "टेस्ट का रिजल्ट कब मिलेगा"],
            "variations": ["टेस्ट की कीमत", "कीमत क्या है", "कितने में होगा"]
        },
        "SERVICE_INFORMATION": {
            "exact": ["सेवा की जानकारी", "सुविधाएं", "सेवाएं"],
            "partial": ["कौन सी सेवाएं हैं", "कौन सी सुविधाएं उपलब्ध हैं",
                       "आप क्या सेवाएं देते हैं", "कौन सी जांच होती है"],
            "variations": ["सेवाएं", "सुविधाएं", "जानकारी"]
        }
    }
    
    # ========================================================================
    # HINGLISH PATTERNS (Hindi-English Mixed)
    # ========================================================================
    
    HINGLISH_PATTERNS = [
        # Booking patterns
        (r"\b(mujhe|mujhe hi|mujhe to)\s+(booking|book)\s+(karni|chaiye|karna)\b", "BOOKING_REQUEST"),
        (r"\b(mujhe|mujhe hi)\s+(appointment|appt)\s+(chaiye|chahiye|karna|lena)\b", "APPOINTMENT_INFORMATION"),
        (r"\bkya\s+aap\s+(booking|appointment)\s+(dete|dete ho|deti ho)\b", "APPOINTMENT_INFORMATION"),
        
        # Service patterns
        (r"\b(mujhe|mujhe hi)\s+(cbc|sugar|thyroid|xray|ultrasound|usg)\s+(test|janch)\b", "BOOKING_REQUEST"),
        (r"\b(cbc|thyroid|sugar)\s+(ki|ka)\s+(janch|test)\b", "TEST_INFORMATION"),
        (r"\b(ghar\s+se|home)\s+(sample|blood)\s+(collection|lena)\b", "HOME_SAMPLE_COLLECTION"),
        
        # OPD patterns
        (r"\bopd\s+(ka|ke|time|timing|hours)\b", "OPD_INFORMATION"),
        (r"\b(doctor|daktar)\s+(se|ka)\s+(appointment|time)\b", "OPD_INFORMATION"),
        
        # Slot availability
        (r"\b(kal|kal se|aaj|aaj se)\s+(slot|samay|time|available|milega)\b", "SLOT_AVAILABILITY"),
        
        # 🔥 NEW: Devanagari/Hindi-only patterns (for pure Hindi text)
        (r"(ब्लड टेस्ट|खून की जांच|रक्त जांच)", "BOOKING_REQUEST"),
        (r"(शुगर टेस्ट|शुगर जांच|ब्लड शुगर)", "BOOKING_REQUEST"),
        (r"(थायराइड टेस्ट|थायराइड जांच|थायराइड प्रोफाइल)", "BOOKING_REQUEST"),
        (r"(लिवर टेस्ट|लिवर जांच|लीवर फंक्शन)", "BOOKING_REQUEST"),
        (r"(किडनी टेस्ट|किडनी जांच|किडनी फंक्शन)", "BOOKING_REQUEST"),
        (r"(होम सैंपल|घर से सैंपल|घर पर संग्रह)", "HOME_SAMPLE_COLLECTION"),
        (r"(टेस्ट की कीमत|जांच कितने में|दाम क्या है)", "TEST_INFORMATION"),
        (r"(कौन सी सेवाएं|सुविधाएं क्या हैं|आप क्या करते हैं)", "SERVICE_INFORMATION"),
    ]
    
    # ========================================================================
    # CONTEXT KEYWORDS - To disambiguate similar queries
    # ========================================================================
    
    CONTEXT_KEYWORDS = {
        "is_information_query": [
            # English
            "what", "which", "how", "can", "do", "have", "provide", "available",
            "timing", "hours", "price", "cost", "charges", "fee",
            # Hindi
            "क्या", "कौन", "कैसे", "कितना", "कहाँ", "कब", "समय", "घंटे",
            "दाम", "कीमत", "खर्च", "फीस"
        ],
        "is_booking_request": [
            # English
            "book", "booking", "schedule", "reserve", "register", "want", "need",
            "make", "set", "confirm", "appointment", "slot",
            # Hindi
            "बुकिंग", "बुक", "कराना", "चाहिए", "लेना", "पसंद", "करो", "करना"
        ]
    }
    
    @classmethod
    def normalize_text(cls, text: str) -> str:
        """
        Normalize text: Unicode normalization, whitespace cleanup, punctuation removal
        
        Handles:
        - Unicode NFD normalization (combining characters)
        - Whitespace normalization (multiple spaces → single space)
        - Punctuation cleanup
        - Case normalization (lowercase)
        """
        if not text:
            return ""
        
        # Unicode NFD normalization (decompose combined characters)
        text = unicodedata.normalize('NFD', text)
        
        # Remove zero-width characters
        text = re.sub(r'[\u200b-\u200d\ufeff]', '', text)
        
        # Normalize whitespace
        text = ' '.join(text.split())
        
        # Remove extra punctuation
        text = re.sub(r'[,\.\;\:\!\?]+', '', text)
        
        # Lowercase for matching
        text = text.lower()
        
        return text.strip()
    
    @classmethod
    def _detect_language(cls, text: str) -> str:
        """
        Detect language: English, Hindi, or Hinglish
        Returns: 'en', 'hi', or 'hinglish'
        """
        hindi_chars = re.findall(r'[\u0900-\u097F]', text)
        english_chars = re.findall(r'[a-zA-Z]', text)
        
        hindi_ratio = len(hindi_chars) / len(text) if text else 0
        english_ratio = len(english_chars) / len(text) if text else 0
        
        # If mixed significantly, it's Hinglish
        if hindi_chars and english_chars and hindi_ratio > 0.1 and english_ratio > 0.1:
            return 'hinglish'
        elif hindi_ratio > 0.3:
            return 'hi'
        else:
            return 'en'
    
    @classmethod
    def _match_aliases(cls, text: str, language: str) -> Tuple[Optional[str], List[str], float]:
        """
        Match text against predefined aliases.
        Returns: (matched_category, matched_patterns, confidence)
        """
        normalized = cls.normalize_text(text)
        matched_patterns = []
        best_match = None
        best_confidence = 0.0
        
        # Select alias dictionary based on language
        aliases = cls.ENGLISH_ALIASES if language in ['en', 'hinglish'] else cls.HINDI_ALIASES
        
        for category, patterns in aliases.items():
            # Try exact matches (highest confidence)
            for exact_pattern in patterns.get('exact', []):
                if cls.normalize_text(exact_pattern) == normalized or \
                   cls.normalize_text(exact_pattern) in normalized:
                    matched_patterns.append(f"exact:{category}")
                    best_match = category
                    best_confidence = max(best_confidence, 0.95)
            
            # Try partial matches (medium-high confidence)
            for partial_pattern in patterns.get('partial', []):
                if cls.normalize_text(partial_pattern) in normalized:
                    matched_patterns.append(f"partial:{category}")
                    best_match = category
                    best_confidence = max(best_confidence, 0.80)
            
            # Try variations (medium confidence)
            for variation in patterns.get('variations', []):
                if cls.normalize_text(variation) in normalized:
                    matched_patterns.append(f"variation:{category}")
                    best_match = category
                    best_confidence = max(best_confidence, 0.70)
        
        return best_match, matched_patterns, best_confidence
    
    @classmethod
    def _extract_service_entity(cls, text: str, language: str) -> Optional[Dict[str, Any]]:
        """
        🔥 NEW: Extract service/package/test keywords from user input
        
        Matches keywords like:
        - Booking: "book", "booking", "appointment", "schedule", "slot", "confirm", "reserve"
        - Packages: "package", "packages", "checkup", "full body", specific package names
        - Tests: "blood test", "CBC", "thyroid", "sugar", "HbA1c", test names
        
        Returns: Dict with service info if found, None otherwise
        
        Example:
        - Input: "Apollo Super Package"
        - Returns: {'type': 'package', 'name': 'Apollo Super Package', 'confidence': 0.95}
        
        - Input: "Blood test ABC"
        - Returns: {'type': 'test', 'name': 'Blood test', 'confidence': 0.90}
        """
        
        normalized = cls.normalize_text(text)
        
        # 🔥 COMPREHENSIVE KEYWORD LISTS
        
        # Booking keywords (all languages)
        booking_keywords_en = ['book', 'booking', 'appointment', 'schedule', 'slot', 'confirm', 'reserve', 'appt', 'make']
        booking_keywords_hi = ['बुकिंग', 'बुक', 'अपॉइंटमेंट', 'समय', 'स्लॉट', 'करना', 'लेना']
        booking_keywords_bn = ['booking', 'appointment', 'slot', 'book']
        
        # Package keywords
        package_keywords_en = ['package', 'packages', 'pkg', 'checkup', 'full body', 'prohealth', 'health', 'wellness', 'combo']
        package_keywords_hi = ['पैकेज', 'पैकेजेस', 'पीकेजी', 'चेकअप', 'पूर्ण शरीर', 'स्वास्थ्य', 'कॉम्बो']
        package_keywords_bn = ['package', 'checkup', 'combo', 'health']
        
        # Test keywords
        test_keywords_en = ['test', 'tests', 'blood', 'cbc', 'sugar', 'hba1c', 'thyroid', 'tsh', 'lipid', 'lft', 'kft', 'vitamin', 'urine', 'dengue', 'malaria', 'widal']
        test_keywords_hi = ['टेस्ट', 'जांच', 'ब्लड', 'ब्लड टेस्ट', 'खून', 'शुगर', 'थायराइड', 'लिवर', 'किडनी']
        test_keywords_bn = ['test', 'blood', 'sugar', 'thyroid']
        
        # Specific service/package names from database (examples - would be loaded from DB in production)
        specific_packages_en = ['apollo super package', 'apollo master package', 'apollo preventive', 'apollo executive']
        specific_packages_hi = []  # Would load from database
        
        all_keywords = {
            'booking': {
                'en': booking_keywords_en,
                'hi': booking_keywords_hi,
                'bn': booking_keywords_bn,
            },
            'package': {
                'en': package_keywords_en + specific_packages_en,
                'hi': package_keywords_hi,
                'bn': package_keywords_bn,
            },
            'test': {
                'en': test_keywords_en,
                'hi': test_keywords_hi,
                'bn': test_keywords_bn,
            }
        }
        
        # Check for keywords case-insensitively
        for service_type, lang_keywords in all_keywords.items():
            keywords = lang_keywords.get(language, lang_keywords.get('en', []))
            
            for keyword in keywords:
                keyword_normalized = cls.normalize_text(keyword)
                
                # Check if keyword appears as whole word (case-insensitive)
                if keyword_normalized in normalized or \
                   re.search(r'\b' + re.escape(keyword_normalized) + r'\b', normalized, re.IGNORECASE):
                    
                    # Return highest confidence for exact phrase match
                    confidence = 0.95 if keyword_normalized == normalized else 0.85
                    
                    logger.debug(f"[IntentEngine] 📌 Found {service_type} keyword: '{keyword}' in '{text}'")
                    
                    return {
                        'type': service_type,
                        'name': text.strip(),  # Return original text as service name
                        'keyword': keyword,
                        'confidence': confidence,
                        'language': language
                    }
        
        # Try to extract specific package/test names (e.g., "Apollo Super Package")
        # This matches the full phrase even if not in predefined list
        for service_type in ['package', 'test']:
            keywords = all_keywords[service_type].get(language, all_keywords[service_type].get('en', []))
            
            # If text contains package/test keywords, return as service entity
            for keyword in keywords:
                if cls.normalize_text(keyword) in normalized:
                    return {
                        'type': service_type,
                        'name': text.strip(),
                        'keyword': keyword,
                        'confidence': 0.80,
                        'language': language
                    }
        
        return None
    
    @classmethod
    def detect_intent(
        cls,
        user_input: str,
        active_booking_phase: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        language: Optional[str] = None
    ) -> IntentClassification:
        """
        Detect user intent with high confidence and contextual awareness.
        
        Strategy:
        1. Detect language
        2. Check for service/package/test keywords (NEW)
        3. Match against predefined aliases
        4. If in active booking phase, interpret input as response to current field
        5. Apply confidence threshold and context rules
        6. Return structured intent classification
        
        Args:
            user_input: Raw text from user
            active_booking_phase: Current booking phase if in booking workflow
            conversation_history: Previous turns for context
            language: Override language detection
        
        Returns:
            IntentClassification with intent, confidence, entities, etc.
        """
        
        if not user_input or not user_input.strip():
            return IntentClassification(
                primary_intent=PrimaryIntent.UNKNOWN,
                confidence=0.0,
                language='en',
                fallback_suggested=True
            )
        
        # Auto-detect language if not provided
        detected_language = language or cls._detect_language(user_input)
        
        # 🔥 NEW: Check for direct service/package/test keyword matching
        service_entity = cls._extract_service_entity(user_input, detected_language)
        if service_entity:
            logger.info(f"[IntentEngine] 🎯 Matched {service_entity['type']}: {service_entity['name']} (confidence: {service_entity['confidence']:.2f})")
            
            return IntentClassification(
                primary_intent=PrimaryIntent.BOOKING_REQUEST,
                confidence=service_entity['confidence'],
                language=detected_language,
                entities=[DetectedEntity(
                    entity_type='service',
                    value=service_entity['name'],
                    confidence=service_entity['confidence'],
                    source='keyword_match',
                    metadata={'service_type': service_entity['type']}
                )],
                matched_patterns=[f"service_keyword:{service_entity['type']}"]
            )
        
        # If in active booking phase, interpret as booking context
        if active_booking_phase:
            return cls._interpret_booking_context(
                user_input, active_booking_phase, detected_language
            )
        
        # Match against aliases
        matched_category, matched_patterns, alias_confidence = cls._match_aliases(
            user_input, detected_language
        )
        
        # Map category to primary intent
        intent_mapping = {
            "OPD": PrimaryIntent.OPD_INFORMATION,
            "APPOINTMENT": PrimaryIntent.APPOINTMENT_INFORMATION,
            "BOOKING": PrimaryIntent.BOOKING_REQUEST,
            "XRAY": PrimaryIntent.XRAY_INFORMATION,
            "ULTRASOUND": PrimaryIntent.ULTRASOUND_INFORMATION,
            "HOME_SAMPLE": PrimaryIntent.HOME_SAMPLE_COLLECTION,
            "HELP": PrimaryIntent.GENERAL_INFORMATION,
            # 🔥 NEW: Test categories map to BOOKING_REQUEST (implicit booking context)
            "BLOOD_TEST": PrimaryIntent.BOOKING_REQUEST,  
            "LAB_TEST": PrimaryIntent.BOOKING_REQUEST,
            "TEST_INFORMATION": PrimaryIntent.TEST_INFORMATION,
            "SERVICE_INFORMATION": PrimaryIntent.SERVICE_INFORMATION,
        }
        
        if matched_category and alias_confidence > 0.6:
            primary_intent = intent_mapping.get(matched_category, PrimaryIntent.UNKNOWN)
            
            logger.info(f"[IntentEngine] 🎯 Matched alias: {matched_category} (confidence: {alias_confidence:.2f})")
            logger.info(f"[IntentEngine]    ├─ Patterns: {matched_patterns}")
            logger.info(f"[IntentEngine]    └─ Language: {detected_language}")
            
            return IntentClassification(
                primary_intent=primary_intent,
                confidence=alias_confidence,
                language=detected_language,
                matched_patterns=matched_patterns,
                conversation_context={"from_alias_matching": True}
            )
        
        # Hinglish pattern matching (also works for pure Hindi now)
        if detected_language in ['hinglish', 'hi']:  # 🔥 UPDATED: Check pure Hindi too
            normalized = cls.normalize_text(user_input)
            for pattern, intent_str in cls.HINGLISH_PATTERNS:
                if re.search(pattern, user_input, re.IGNORECASE | re.UNICODE):  # 🔥 Use original text for Devanagari matching
                    intent_enum = PrimaryIntent[intent_str]
                    return IntentClassification(
                        primary_intent=intent_enum,
                        confidence=0.85,
                        language=detected_language,
                        matched_patterns=[f"pattern:{intent_str}"]
                    )
        
        # Context-based disambiguation
        context_intent = cls._disambiguate_by_context(user_input, detected_language)
        if context_intent:
            return context_intent
        
        # Default to UNKNOWN with fallback
        logger.warning(f"[IntentEngine] ❓ Unable to classify intent for: {user_input}")
        return IntentClassification(
            primary_intent=PrimaryIntent.UNKNOWN,
            confidence=0.3,
            language=detected_language,
            fallback_suggested=True
        )
        
        # If in active booking phase, interpret as booking context
        if active_booking_phase:
            return cls._interpret_booking_context(
                user_input, active_booking_phase, detected_language
            )
        
        # Match against aliases
        matched_category, matched_patterns, alias_confidence = cls._match_aliases(
            user_input, detected_language
        )
        
        # Map category to primary intent
        intent_mapping = {
            "OPD": PrimaryIntent.OPD_INFORMATION,
            "APPOINTMENT": PrimaryIntent.APPOINTMENT_INFORMATION,
            "BOOKING": PrimaryIntent.BOOKING_REQUEST,
            "XRAY": PrimaryIntent.XRAY_INFORMATION,
            "ULTRASOUND": PrimaryIntent.ULTRASOUND_INFORMATION,
            "HOME_SAMPLE": PrimaryIntent.HOME_SAMPLE_COLLECTION,
            "HELP": PrimaryIntent.GENERAL_INFORMATION,
            # 🔥 NEW: Test categories map to BOOKING_REQUEST (implicit booking context)
            "BLOOD_TEST": PrimaryIntent.BOOKING_REQUEST,  
            "LAB_TEST": PrimaryIntent.BOOKING_REQUEST,
            "TEST_INFORMATION": PrimaryIntent.TEST_INFORMATION,
            "SERVICE_INFORMATION": PrimaryIntent.SERVICE_INFORMATION,
        }
        
        if matched_category and alias_confidence > 0.6:
            primary_intent = intent_mapping.get(matched_category, PrimaryIntent.UNKNOWN)
            
            logger.info(f"[IntentEngine] 🎯 Matched alias: {matched_category} (confidence: {alias_confidence:.2f})")
            logger.info(f"[IntentEngine]    ├─ Patterns: {matched_patterns}")
            logger.info(f"[IntentEngine]    └─ Language: {detected_language}")
            
            return IntentClassification(
                primary_intent=primary_intent,
                confidence=alias_confidence,
                language=detected_language,
                matched_patterns=matched_patterns,
                conversation_context={"from_alias_matching": True}
            )
        
        # Hinglish pattern matching (also works for pure Hindi now)
        if detected_language in ['hinglish', 'hi']:  # 🔥 UPDATED: Check pure Hindi too
            normalized = cls.normalize_text(user_input)
            for pattern, intent_str in cls.HINGLISH_PATTERNS:
                if re.search(pattern, user_input, re.IGNORECASE | re.UNICODE):  # 🔥 Use original text for Devanagari matching
                    intent_enum = PrimaryIntent[intent_str]
                    return IntentClassification(
                        primary_intent=intent_enum,
                        confidence=0.85,
                        language=detected_language,
                        matched_patterns=[f"pattern:{intent_str}"]
                    )
        
        # Context-based disambiguation
        context_intent = cls._disambiguate_by_context(user_input, detected_language)
        if context_intent:
            return context_intent
        
        # Default to UNKNOWN with fallback
        logger.warning(f"[IntentEngine] ❓ Unable to classify intent for: {user_input}")
        return IntentClassification(
            primary_intent=PrimaryIntent.UNKNOWN,
            confidence=0.3,
            language=detected_language,
            fallback_suggested=True
        )
    
    @classmethod
    def _interpret_booking_context(
        cls,
        user_input: str,
        booking_phase: str,
        language: str
    ) -> IntentClassification:
        """
        When user is in active booking, interpret input as response to current field.
        
        Example:
        - Current phase: SERVICE_SELECTION
        - User says: "CBC"
        - Should NOT interpret as generic booking, but as service response
        """
        
        # Booking phases where we expect specific types of responses
        phase_contexts = {
            "SERVICE_SELECTION": PrimaryIntent.SERVICE_INFORMATION,
            "PATIENT_NAME": PrimaryIntent.PATIENT_INFORMATION,
            "DATE_SELECTION": PrimaryIntent.SLOT_AVAILABILITY,
            "TIME_SELECTION": PrimaryIntent.SLOT_AVAILABILITY,
            "CONFIRMATION": PrimaryIntent.BOOKING_CONFIRMATION,
        }
        
        expected_intent = phase_contexts.get(booking_phase)
        
        if expected_intent:
            # Check for farewell/cancel
            farewell_patterns = {
                'en': r'\b(cancel|exit|quit|bye|never mind)\b',
                'hi': r'\b(अलविदा|बाय|निकलो|खत्म)\b',
                'bn': r'\b(বাই|বিদায়|বাদ)\b'
            }
            
            if re.search(farewell_patterns.get(language, ''), user_input, re.IGNORECASE):
                return IntentClassification(
                    primary_intent=PrimaryIntent.BOOKING_CANCELLATION,
                    confidence=0.95,
                    language=language,
                    matched_patterns=["booking_context:farewell"]
                )
            
            # Otherwise, interpret as response to current phase
            return IntentClassification(
                primary_intent=expected_intent,
                confidence=0.90,
                language=language,
                conversation_context={"booking_phase": booking_phase, "is_booking_response": True},
                matched_patterns=[f"booking_context:{booking_phase}"]
            )
        
        return IntentClassification(
            primary_intent=PrimaryIntent.UNKNOWN,
            confidence=0.5,
            language=language
        )
    
    @classmethod
    def _disambiguate_by_context(
        cls,
        user_input: str,
        language: str
    ) -> Optional[IntentClassification]:
        """
        Use context keywords to disambiguate between similar intents.
        
        Example:
        - "Do you provide CBC?" → information query
        - "I want to book CBC" → booking request
        """
        
        normalized = cls.normalize_text(user_input)
        
        # Check for information query indicators
        info_keywords = cls.CONTEXT_KEYWORDS.get("is_information_query", [])
        for keyword in info_keywords:
            if cls.normalize_text(keyword) in normalized:
                logger.info(f"[IntentEngine] 📋 Detected as INFORMATION query (keyword: {keyword})")
                return IntentClassification(
                    primary_intent=PrimaryIntent.SERVICE_INFORMATION,
                    confidence=0.75,
                    language=language,
                    matched_patterns=[f"context_keyword:info:{keyword}"]
                )
        
        # Check for booking request indicators
        booking_keywords = cls.CONTEXT_KEYWORDS.get("is_booking_request", [])
        for keyword in booking_keywords:
            if cls.normalize_text(keyword) in normalized:
                logger.info(f"[IntentEngine] 📅 Detected as BOOKING request (keyword: {keyword})")
                return IntentClassification(
                    primary_intent=PrimaryIntent.BOOKING_REQUEST,
                    confidence=0.75,
                    language=language,
                    matched_patterns=[f"context_keyword:booking:{keyword}"]
                )
        
        return None


# ============================================================================
# TEST CASES & EXAMPLES
# ============================================================================

if __name__ == "__main__":
    # Test cases
    test_cases = [
        ("What are your OPD timings?", "en", None, "OPD_INFORMATION"),
        ("Do you provide CBC test?", "en", None, "SERVICE_INFORMATION"),
        ("I want to book an appointment", "en", None, "BOOKING_REQUEST"),
        ("Mujhe CBC test book karna hai", "hinglish", None, "BOOKING_REQUEST"),
        ("ओपीडी का समय क्या है?", "hi", None, "OPD_INFORMATION"),
        ("मुझे अपॉइंटमेंट चाहिए", "hi", None, "APPOINTMENT_INFORMATION"),
        ("CBC", "en", "SERVICE_SELECTION", "SERVICE_INFORMATION"),
        ("28", "en", "PATIENT_AGE", "PATIENT_INFORMATION"),
        ("bye", "en", "SERVICE_SELECTION", "BOOKING_CANCELLATION"),
    ]
    
    print("\n" + "="*80)
    print("MULTILINGUAL INTENT ENGINE - TEST CASES")
    print("="*80 + "\n")
    
    for user_input, lang, phase, expected in test_cases:
        result = MultilingualIntentEngine.detect_intent(
            user_input,
            active_booking_phase=phase,
            language=lang
        )
        status = "✓" if result.primary_intent.value == expected else "✗"
        print(f"{status} Input: '{user_input}' (phase: {phase})")
        print(f"   → Intent: {result.primary_intent.value} (confidence: {result.confidence:.2f})")
        print(f"   → Language: {result.language}")
        if result.matched_patterns:
            print(f"   → Patterns: {result.matched_patterns}")
        print()
