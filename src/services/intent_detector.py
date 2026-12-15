"""
🎯 CENTRALIZED INTENT DETECTION ENGINE
Runs BEFORE general LLM/RAG processing
Determines: What does the caller actually want?
"""

import logging
import re
from enum import Enum
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class PrimaryIntent(Enum):
    """Supported primary intents"""
    GREETING = "greeting"
    OPD_INFORMATION = "opd_information"
    APPOINTMENT_INFORMATION = "appointment_information"
    BOOKING_REQUEST = "booking_request"
    SERVICE_INFORMATION = "service_information"
    TEST_INFORMATION = "test_information"
    PACKAGE_INFORMATION = "package_information"
    HOME_SAMPLE_COLLECTION = "home_sample_collection"
    XRAY_INFORMATION = "xray_information"
    ULTRASOUND_INFORMATION = "ultrasound_information"
    LAB_TEST_INFORMATION = "lab_test_information"
    PATIENT_INFORMATION = "patient_information"
    SLOT_AVAILABILITY = "slot_availability"
    BOOKING_CONFIRMATION = "booking_confirmation"
    BOOKING_CANCELLATION = "booking_cancellation"
    BOOKING_RESCHEDULE = "booking_reschedule"
    GENERAL_INFORMATION = "general_information"
    UNKNOWN = "unknown"


@dataclass
class DetectedIntent:
    """Result of intent detection"""
    intent: PrimaryIntent
    confidence: float  # 0.0-1.0
    entities: Dict[str, any]  # Extracted entities
    language: str  # 'en' or 'hi'
    raw_input: str
    
    def to_dict(self) -> dict:
        return {
            'intent': self.intent.value,
            'confidence': self.confidence,
            'entities': self.entities,
            'language': self.language,
        }


class IntentDetector:
    """
    Centralized intent detection
    
    Rules:
    1. Distinguish between OPD_INFO, APPOINTMENT_INFO, and BOOKING_REQUEST
    2. Never return None - always return valid structure
    3. Use pattern matching first, LLM only for ambiguous cases
    4. Consider language and context
    """
    
    # English patterns
    BOOKING_PATTERNS_EN = {
        'book': r'\b(book|booking|booked|schedule|scheduling|reserve|registration)\b',
        'appointment': r'\b(appointment|appoinment|avaintment|appoint)\b',
        'test': r'\b(test|check|checkup|screening|test for|book a test)\b',
    }
    
    OPD_PATTERNS_EN = {
        'opd': r'\b(opd|o\.p\.d|o\.p|pd|opt|opg|out patient department|outpatient department|outpatient|doctor consultation|doctor visit|opd timing|opd hours)\b',
    }
    
    APPOINTMENT_INFO_PATTERNS_EN = {
        'available': r'\b(available|slots|slot|timing|time|when|appointment available)\b',
    }
    
    # Hindi patterns
    BOOKING_PATTERNS_HI = {
        'book': r'(बुकिंग|बुक कराना|बुक करना|बुक करवाना|टेस्ट बुक करना|जांच बुक करना|समय लेना|स्लॉट बुक करना|रजिस्ट्रेशन)',
        'appointment': r'(अपॉइंटमेंट|अपॉइंटमेंट बुकिंग|अपॉइंटमेंट चाहिए|अपॉइंटमेंट लेना|अपॉइंटमेंट कराना|अपॉइंटमेंट बनाना|अपॉइंटमेंट बुक करो)',
    }
    
    OPD_PATTERNS_HI = {
        'opd': r'(ओपीडी|ओ पी डी|ओ पी|ओपी|पीडी|ओपीडी टाइमिंग|डॉक्टर से मिलना|डॉक्टर की सलाह|बाह्य रोगी विभाग)',
    }
    
    @staticmethod
    def detect(caller_input: str, language: str = 'en', active_booking_phase: Optional[str] = None) -> DetectedIntent:
        """
        Detect caller intent
        
        Args:
            caller_input: Caller's speech text
            language: 'en' or 'hi'
            active_booking_phase: Current booking phase if in booking workflow
        
        Returns:
            DetectedIntent with intent, confidence, and entities
        """
        
        try:
            logger.info(f"[IntentDetector] 🎯 Detecting intent")
            logger.info(f"[IntentDetector]    ├─ Input: '{caller_input}'")
            logger.info(f"[IntentDetector]    ├─ Language: {language}")
            logger.info(f"[IntentDetector]    └─ Active phase: {active_booking_phase}")
            
            # Normalize input
            normalized = IntentDetector._normalize(caller_input, language)
            
            # If in active booking, use context-aware interpretation
            if active_booking_phase:
                return IntentDetector._interpret_booking_context(normalized, language, active_booking_phase)
            
            # Else, detect standalone intent
            return IntentDetector._detect_standalone_intent(normalized, language)
        
        except Exception as e:
            logger.error(f"[IntentDetector] ❌ Error detecting intent: {e}")
            return DetectedIntent(
                intent=PrimaryIntent.UNKNOWN,
                confidence=0.0,
                entities={},
                language=language,
                raw_input=caller_input
            )
    
    @staticmethod
    def _normalize(text: str, language: str) -> str:
        """Normalize text for matching"""
        # Remove extra whitespace
        text = ' '.join(text.split())
        # Remove punctuation but keep alphanumeric and Hindi Unicode
        if language == 'hi':
            # Keep Hindi Unicode characters
            text = re.sub(r'[^\w\u0900-\u097F\s]', ' ', text)
        else:
            text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
        # Convert to lowercase for English
        if language == 'en':
            text = text.lower()
        return text.strip()
    
    @staticmethod
    def _detect_standalone_intent(normalized: str, language: str) -> DetectedIntent:
        """Detect intent when not in active booking"""
        
        # Check for greeting
        greeting_patterns = {
            'en': r'\b(hello|hi|hey|good morning|good afternoon|good evening|namaste|namaskar)\b',
            'hi': r'(नमस्ते|नमस्कार|हेलो|हाय|सुप्रभात|नमस्कारम)',
        }
        if re.search(greeting_patterns.get(language, ''), normalized):
            logger.info(f"[IntentDetector] ✅ GREETING detected")
            return DetectedIntent(
                intent=PrimaryIntent.GREETING,
                confidence=0.95,
                entities={},
                language=language,
                raw_input=normalized
            )
        
        # Check for OPD information
        opd_patterns = IntentDetector.OPD_PATTERNS_HI if language == 'hi' else IntentDetector.OPD_PATTERNS_EN
        if re.search(opd_patterns.get('opd', ''), normalized):
            logger.info(f"[IntentDetector] ✅ OPD_INFORMATION detected")
            return DetectedIntent(
                intent=PrimaryIntent.OPD_INFORMATION,
                confidence=0.9,
                entities={},
                language=language,
                raw_input=normalized
            )
        
        # Check for booking request (MUST include booking action word)
        booking_patterns = IntentDetector.BOOKING_PATTERNS_HI if language == 'hi' else IntentDetector.BOOKING_PATTERNS_EN
        booking_match = False
        for key, pattern in booking_patterns.items():
            if re.search(pattern, normalized):
                booking_match = True
                logger.info(f"[IntentDetector] ✅ BOOKING_REQUEST detected (keyword: {key})")
                break
        
        if booking_match:
            # This is a booking request
            # Extract any service mentioned
            entities = IntentDetector._extract_service_entities(normalized, language)
            
            return DetectedIntent(
                intent=PrimaryIntent.BOOKING_REQUEST,
                confidence=0.9,
                entities=entities,
                language=language,
                raw_input=normalized
            )
        
        # Check for appointment information (availability, slots, timing)
        if re.search(r'\b(available|slots|slot|timing|time|when|appointment available)\b', normalized):
            logger.info(f"[IntentDetector] ✅ APPOINTMENT_INFORMATION detected")
            return DetectedIntent(
                intent=PrimaryIntent.APPOINTMENT_INFORMATION,
                confidence=0.8,
                entities={},
                language=language,
                raw_input=normalized
            )
        
        # Check for test/service information
        test_patterns = {
            'en': r'\b(what|cbc|blood|test|price|cost|information|details|tell me|show me)\b',
            'hi': r'(क्या|कीमत|दाम|जानकारी|विवरण|बताइए|दिखाइए|सीबीसी|ब्लड|टेस्ट)',
        }
        if re.search(test_patterns.get(language, ''), normalized):
            logger.info(f"[IntentDetector] ✅ SERVICE_INFORMATION detected")
            return DetectedIntent(
                intent=PrimaryIntent.SERVICE_INFORMATION,
                confidence=0.7,
                entities={},
                language=language,
                raw_input=normalized
            )
        
        # Default: unknown
        logger.warning(f"[IntentDetector] ⚠️ Unknown intent")
        return DetectedIntent(
            intent=PrimaryIntent.UNKNOWN,
            confidence=0.5,
            entities={},
            language=language,
            raw_input=normalized
        )
    
    @staticmethod
    def _interpret_booking_context(normalized: str, language: str, booking_phase: str) -> DetectedIntent:
        """
        Interpret input in context of active booking phase
        
        Example:
        Phase: SERVICE_SELECTION
        Input: "CBC"
        → Intent: BOOKING_REQUEST, entities: {selected_service: 'CBC'}
        """
        
        logger.info(f"[IntentDetector] 📍 Interpreting in booking phase: {booking_phase}")
        
        # Extract entities based on booking phase
        entities = {}
        
        if booking_phase == 'SERVICE_SELECTION':
            # Caller should be saying a service name
            service_match = IntentDetector._extract_service_entities(normalized, language)
            entities.update(service_match)
            
            if 'selected_service' in service_match:
                logger.info(f"[IntentDetector] ✅ Service extracted: {service_match['selected_service']}")
                return DetectedIntent(
                    intent=PrimaryIntent.BOOKING_REQUEST,
                    confidence=0.95,
                    entities=entities,
                    language=language,
                    raw_input=normalized
                )
        
        elif booking_phase == 'DATE_SELECTION':
            # Caller should be saying a date
            date_match = IntentDetector._extract_date_entities(normalized, language)
            entities.update(date_match)
            
            if 'preferred_date' in date_match:
                logger.info(f"[IntentDetector] ✅ Date extracted: {date_match['preferred_date']}")
                return DetectedIntent(
                    intent=PrimaryIntent.BOOKING_REQUEST,
                    confidence=0.95,
                    entities=entities,
                    language=language,
                    raw_input=normalized
                )
        
        elif booking_phase == 'PATIENT_NAME':
            # Caller should be saying their name
            # Usually any non-trivial text in this phase is the name
            if len(normalized) > 2:
                entities['patient_name'] = normalized
                logger.info(f"[IntentDetector] ✅ Name extracted: {normalized}")
                return DetectedIntent(
                    intent=PrimaryIntent.BOOKING_REQUEST,
                    confidence=0.9,
                    entities=entities,
                    language=language,
                    raw_input=normalized
                )
        
        elif booking_phase == 'PATIENT_AGE':
            # Caller should be saying their age
            age_match = re.search(r'\b(\d{1,3})\b', normalized)
            if age_match:
                age = int(age_match.group(1))
                if 1 <= age <= 120:
                    entities['patient_age'] = age
                    logger.info(f"[IntentDetector] ✅ Age extracted: {age}")
                    return DetectedIntent(
                        intent=PrimaryIntent.BOOKING_REQUEST,
                        confidence=0.95,
                        entities=entities,
                        language=language,
                        raw_input=normalized
                    )
        
        # Fallback: treat as booking request with extracted entities
        return DetectedIntent(
            intent=PrimaryIntent.BOOKING_REQUEST,
            confidence=0.7,
            entities=entities,
            language=language,
            raw_input=normalized
        )
    
    @staticmethod
    def _extract_service_entities(normalized: str, language: str) -> Dict[str, any]:
        """Extract service-related entities from text"""
        # TODO: Integrate with alias_engine.py
        # For now, simple pattern matching
        
        entities = {}
        
        # Simple hardcoded examples (replace with alias_engine later)
        if 'cbc' in normalized or 'complete blood count' in normalized:
            entities['selected_service'] = 'CBC'
        elif 'thyroid' in normalized or 'tsh' in normalized:
            entities['selected_service'] = 'Thyroid Profile'
        elif 'ultrasound' in normalized or 'usg' in normalized:
            entities['selected_service'] = 'Ultrasound'
        elif 'xray' in normalized or 'x-ray' in normalized:
            entities['selected_service'] = 'X-Ray'
        
        return entities
    
    @staticmethod
    def _extract_date_entities(normalized: str, language: str) -> Dict[str, any]:
        """Extract date-related entities from text"""
        entities = {}
        
        # Simple patterns
        if 'tomorrow' in normalized or 'कल' in normalized:
            entities['preferred_date'] = 'tomorrow'
        elif 'today' in normalized or 'आज' in normalized:
            entities['preferred_date'] = 'today'
        
        return entities
