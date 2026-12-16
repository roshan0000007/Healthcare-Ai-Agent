"""
Booking Intent Router - Detect and route booking requests

This module detects when a caller wants to book a service (not just get information)
and distinguishes booking intents from information queries.

Supports multilingual intent detection (English, Hindi, Hinglish).
"""

import re
import logging
from typing import Optional, Tuple, List, Dict, Any
from enum import Enum
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class BookingIntentType(str, Enum):
    """Types of booking-related intents"""
    NEW_BOOKING = "new_booking"              # "I want to book a test"
    EXISTING_BOOKING_INFO = "booking_info"   # "Tell me about booking"
    BOOKING_STATUS = "booking_status"        # "Check my booking"
    CANCEL_BOOKING = "cancel_booking"        # "Cancel my booking"
    RESCHEDULE_BOOKING = "reschedule_booking" # "Reschedule my booking"
    NOT_BOOKING = "not_booking"              # "Tell me about tests" (info only)


@dataclass
class BookingIntentResult:
    """Result of booking intent detection"""
    intent_type: BookingIntentType
    is_booking_request: bool              # True if caller wants to BOOK
    confidence: float                     # 0-1
    language: str                         # 'en', 'hi', 'hinglish'
    keywords_matched: List[str]           # Phrases that matched
    service_hints: List[str]              # Extracted service names
    action_intent: Optional[str]          # 'book', 'info', 'cancel', 'reschedule'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict"""
        return {
            "intent_type": self.intent_type.value,
            "is_booking_request": self.is_booking_request,
            "confidence": self.confidence,
            "language": self.language,
            "keywords_matched": self.keywords_matched,
            "service_hints": self.service_hints,
            "action_intent": self.action_intent,
        }


class BookingIntentRouter:
    """Routes booking intents and detects booking requests"""
    
    # ================================================================
    # BOOKING ACTION PATTERNS (English)
    # ================================================================
    
    BOOKING_ACTION_PATTERNS_EN = {
        # Strong booking indicators
        "book": [
            r"\bbook\b",
            r"\bbook\s+a?\s+test\b",
            r"\bbook\s+my\s+test\b",
            r"\bbook\s+appointment\b",
            r"\bbook\s+a?\s+slot\b",
            r"\bmake\s+booking\b",
            r"\bschedule\s+a?\s+test\b",
            r"\bschedule\s+appointment\b",
            r"\bi\s+want\s+to\s+book\b",
            r"\bi\s+want\s+appointment\b",
            r"\bi\s+need\s+appointment\b",
            r"\bcan\s+i\s+book\b",
            r"\bcan\s+i\s+schedule\b",
            r"\bi\s+would\s+like\s+to\s+book\b",
        ],
        "reserve": [
            r"\breserve\b",
            r"\bmake\s+reservation\b",
        ],
        "register": [
            r"\bregister\b",
            r"\bregistration\b",
        ],
    }
    
    # ================================================================
    # BOOKING ACTION PATTERNS (Hindi)
    # ================================================================
    
    BOOKING_ACTION_PATTERNS_HI = {
        "book": [
            r"\bबुक\b",
            r"\bबुकिंग\b",
            r"\bबुक\s+करना\b",
            r"\bबुक\s+करनी\b",
            r"\bबुक\s+है\b",
            r"\bबुकिंग\s+करना\b",
            r"\bबुकिंग\s+करनी\b",
            r"\bमुझे.*बुक.*करना\b",
            r"\bमुझे.*बुकिंग.*करना\b",
            r"\bमैं\s+बुक\s+करना\s+चाहता\s+हूँ\b",
            r"\bमैं\s+बुक\s+करना\s+चाहती\s+हूँ\b",
            r"\bमैं\s+बुकिंग\s+करना\s+चाहता\s+हूँ\b",
            r"\bमैं\s+बुकिंग\s+करना\s+चाहती\s+हूँ\b",
            r"\bमुझे\s+टेस्ट\s+बुक\s+करना\b",
            r"\bमुझे\s+डेट\s+बुक\b",
            r"\bडेट\s+बुक\b",
            r"\bदिन\s+बुक\b",
            r"\bसमय\s+बुक\b",
            r"\bस्लॉट\s+बुक\b",
            r"\bमेरे\s+लिए\s+बुक\b",
        ],
        "schedule": [
            r"\bनियुक्त\b",
            r"\bसमय\s+निर्धारित\b",
            r"\bतारीख\s+तय\b",
        ],
        "register": [
            r"\bपंजीकरण\b",
            r"\bपंजीकृत\b",
        ],
    }
    
    # ================================================================
    # INFORMATION-ONLY PATTERNS (NOT booking)
    # ================================================================
    
    INFO_ONLY_PATTERNS_EN = [
        r"\btell\s+me\b",
        r"\bwhat\s+is\b",
        r"\bwhat\s+are\b",
        r"\bhow\s+much\b",
        r"\bhow\s+long\b",
        r"\bhow\s+many\b",
        r"\bwhat\s+time\b",
        r"\bwhen\b",
        r"\bwhere\b",
        r"\bwhy\b",
        r"\bdo\s+you\b",
        r"\bcan\s+you\b",
        r"\bcould\s+you\b",
        r"\binformation\b",
        r"\bdetails\b",
        r"\bopen\s+at\b",
        r"\bopen\s+from\b",
        r"\bhours\b",
        r"\bfasting\b",
        r"\bpreparation\b",
        r"\brequirements\b",
        r"\bcost\b",
        r"\bprice\b",
        r"\bfee\b",
        r"\bcoverage\b",
        r"\binsurance\b",
    ]
    
    INFO_ONLY_PATTERNS_HI = [
        r"\bमुझे\s+बताइए\b",
        r"\bमुझे\s+बताएं\b",
        r"\bबताइये\b",
        r"\bबताओ\b",
        r"\bक्या\b",
        r"\bकितना\b",
        r"\bकितने\b",
        r"\bकब\b",
        r"\bकहाँ\b",
        r"\bकेवल\b",
        r"\bजानकारी\b",
        r"\bविवरण\b",
        r"\bखुलने\s+का\s+समय\b",
        r"\bसमय\s+क्या\b",
        r"\bसमय\s+कितना\b",
        r"\bव्रत\b",
        r"\bव्रत\s+रखना\b",
        r"\bतैयारी\b",
        r"\bआवश्यकता\b",
        r"\bकीमत\b",
        r"\bदाम\b",
        r"\bफीस\b",
        r"\bबीमा\b",
    ]
    
    # ================================================================
    # CANCEL/RESCHEDULE PATTERNS
    # ================================================================
    
    CANCEL_PATTERNS = {
        "en": [
            r"\bcancel\b",
            r"\bdelete\b",
            r"\bremove\b",
            r"\bno\s+longer\b",
            r"\bdon't\s+want\b",
            r"\bdont\s+want\b",
            r"\bcan't\s+go\b",
            r"\bcant\s+go\b",
        ],
        "hi": [
            r"\bरद्द\b",
            r"\bकैंसल\b",
            r"\bमिटा\b",
            r"\bनहीं\s+जाना\b",
            r"\bनहीं\s+जाऊंगा\b",
            r"\bनहीं\s+जाऊंगी\b",
            r"\bसक्ता\s+नहीं\b",
            r"\bसकती\s+नहीं\b",
        ],
    }
    
    RESCHEDULE_PATTERNS = {
        "en": [
            r"\breschedule\b",
            r"\bchange.*date\b",
            r"\bchange.*time\b",
            r"\bchange.*slot\b",
            r"\bchange\s+appointment\b",
            r"\bmove\s+to\s+another\s+date\b",
            r"\bshift\b",
        ],
        "hi": [
            r"\bफिर\s+से\s+बुक\b",
            r"\bदूसरे\s+दिन\b",
            r"\bदूसरे\s+समय\b",
            r"\bदूसरी\s+तारीख\b",
            r"\bतारीख\s+बदल\b",
            r"\bसमय\s+बदल\b",
        ],
    }
    
    # ================================================================
    # SERVICE HINT PATTERNS
    # ================================================================
    
    SERVICE_HINT_PATTERNS = {
        "en": {
            "blood_test": ["blood test", "blood work", "blood panel", "complete blood count", "cbc"],
            "covid": ["covid", "covid-19", "corona", "corona test", "covid test"],
            "glucose": ["glucose", "sugar", "diabetes test", "blood sugar"],
            "lipid": ["lipid profile", "cholesterol", "triglycerides"],
            "thyroid": ["thyroid", "tsh", "thyroid profile"],
            "package": ["package", "checkup", "health checkup", "health package", "executive"],
        },
        "hi": {
            "blood_test": ["रक्त परीक्षण", "खून की जांच", "ब्लड टेस्ट", "कंप्लीट ब्लड काउंट"],
            "covid": ["कोविड", "कोविड-19", "कोरोना", "कोरोना टेस्ट"],
            "glucose": ["ग्लूकोज", "चीनी", "शुगर", "डायबिटीज"],
            "lipid": ["लिपिड प्रोफाइल", "कोलेस्ट्रॉल"],
            "thyroid": ["थायराइड", "टीएसएच", "थायराइड प्रोफाइल"],
            "package": ["पैकेज", "चेकअप", "स्वास्थ्य पैकेज", "एक्जीक्यूटिव"],
        },
    }
    
    # ================================================================
    # STATIC GREETINGS (not booking)
    # ================================================================
    
    GREETING_PATTERNS = {
        "en": [
            r"\bhello\b",
            r"\bhi\b",
            r"\bhey\b",
            r"\bgood\s+(morning|afternoon|evening)\b",
            r"\bhow\s+are\s+you\b",
            r"\bthank\s+you\b",
            r"\bthanks\b",
        ],
        "hi": [
            r"\bनमस्ते\b",
            r"\bहैलो\b",
            r"\bहाय\b",
            r"\bसुप्रभात\b",
            r"\bशुभ\s+प्रभात\b",
            r"\bकैसे\s+हो\b",
            r"\bधन्यवाद\b",
        ],
    }
    
    # ================================================================
    # MAIN DETECTION METHOD
    # ================================================================
    
    @classmethod
    def detect_booking_intent(
        cls,
        caller_text: str,
        language: Optional[str] = None,
    ) -> BookingIntentResult:
        """
        Detect if caller wants to book a service or just seeking information
        
        Args:
            caller_text: What the caller said
            language: Language code (en, hi, hinglish). Auto-detect if None.
        
        Returns:
            BookingIntentResult with intent classification
        """
        logger.info(f"[BookingIntentRouter] Detecting intent from: {caller_text[:60]}")
        
        # Auto-detect language if not provided
        if not language:
            language = cls._detect_language(caller_text)
        
        logger.info(f"[BookingIntentRouter] Language detected: {language}")
        
        # Normalize text for matching
        text_lower = caller_text.lower()
        
        # Check if greeting (not booking)
        if cls._is_greeting(text_lower, language):
            logger.info(f"[BookingIntentRouter] Detected: GREETING (not booking)")
            return BookingIntentResult(
                intent_type=BookingIntentType.NOT_BOOKING,
                is_booking_request=False,
                confidence=0.95,
                language=language,
                keywords_matched=["greeting"],
                service_hints=[],
                action_intent=None,
            )
        
        # Check for cancel/reschedule
        cancel_match = cls._check_cancel_intent(text_lower, language)
        if cancel_match:
            logger.info(f"[BookingIntentRouter] Detected: CANCEL/RESCHEDULE")
            return BookingIntentResult(
                intent_type=BookingIntentType.CANCEL_BOOKING if cancel_match == "cancel" else BookingIntentType.RESCHEDULE_BOOKING,
                is_booking_request=False,
                confidence=0.85,
                language=language,
                keywords_matched=[cancel_match],
                service_hints=[],
                action_intent=cancel_match,
            )
        
        # Check for information-only queries
        is_info_only = cls._is_info_only_query(text_lower, language)
        
        # Check for booking action keywords
        booking_keywords, booking_confidence = cls._find_booking_keywords(text_lower, language)
        
        # Extract service hints
        service_hints = cls._extract_service_hints(text_lower, language)
        
        # Determine final intent
        if booking_keywords and not is_info_only:
            # Strong booking intent
            logger.info(f"[BookingIntentRouter] Detected: NEW_BOOKING (keywords: {booking_keywords})")
            return BookingIntentResult(
                intent_type=BookingIntentType.NEW_BOOKING,
                is_booking_request=True,
                confidence=min(booking_confidence + 0.15, 0.99),  # Boost confidence
                language=language,
                keywords_matched=booking_keywords,
                service_hints=service_hints,
                action_intent="book",
            )
        
        elif booking_keywords and is_info_only:
            # Mixed: has booking keywords but also info-only markers
            # e.g., "Tell me how to book a test"
            logger.info(f"[BookingIntentRouter] Detected: BOOKING_INFO (mixed intent)")
            return BookingIntentResult(
                intent_type=BookingIntentType.EXISTING_BOOKING_INFO,
                is_booking_request=False,  # Not an active booking request
                confidence=booking_confidence - 0.2,
                language=language,
                keywords_matched=booking_keywords,
                service_hints=service_hints,
                action_intent="info",
            )
        
        elif service_hints and not is_info_only:
            # Has service hints but no explicit booking keywords
            # Could be implicit booking: "I need a blood test"
            logger.info(f"[BookingIntentRouter] Detected: IMPLICIT NEW_BOOKING (service hints: {service_hints})")
            return BookingIntentResult(
                intent_type=BookingIntentType.NEW_BOOKING,
                is_booking_request=True,
                confidence=0.65,  # Lower confidence for implicit
                language=language,
                keywords_matched=[],
                service_hints=service_hints,
                action_intent="book",
            )
        
        else:
            # No booking intent detected - just information seeking
            logger.info(f"[BookingIntentRouter] Detected: NOT_BOOKING (info-only)")
            return BookingIntentResult(
                intent_type=BookingIntentType.NOT_BOOKING,
                is_booking_request=False,
                confidence=0.80,
                language=language,
                keywords_matched=[],
                service_hints=service_hints,
                action_intent="info",
            )
    
    # ================================================================
    # HELPER METHODS
    # ================================================================
    
    @classmethod
    def _detect_language(cls, text: str) -> str:
        """Detect language: en, hi, or hinglish"""
        # Check for Hindi characters (Devanagari)
        hindi_char_count = sum(1 for c in text if '\u0900' <= c <= '\u097F')
        english_char_count = sum(1 for c in text if c.isalpha() and ord(c) < 128)
        
        if hindi_char_count > english_char_count * 0.5:
            return "hi"
        elif hindi_char_count > 0 and english_char_count > 0:
            return "hinglish"
        else:
            return "en"
    
    @classmethod
    def _is_greeting(cls, text: str, language: str) -> bool:
        """Check if text is just a greeting"""
        patterns = cls.GREETING_PATTERNS.get(language, [])
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE | re.UNICODE):
                return True
        return False
    
    @classmethod
    def _is_info_only_query(cls, text: str, language: str) -> bool:
        """Check if query is information-only (not booking)"""
        patterns = cls.INFO_ONLY_PATTERNS_EN if language == "en" else cls.INFO_ONLY_PATTERNS_HI
        
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE | re.UNICODE):
                return True
        
        return False
    
    @classmethod
    def _check_cancel_intent(cls, text: str, language: str) -> Optional[str]:
        """Check if cancel or reschedule intent"""
        cancel_patterns = cls.CANCEL_PATTERNS.get(language, [])
        reschedule_patterns = cls.RESCHEDULE_PATTERNS.get(language, [])
        
        for pattern in cancel_patterns:
            if re.search(pattern, text, re.IGNORECASE | re.UNICODE):
                return "cancel"
        
        for pattern in reschedule_patterns:
            if re.search(pattern, text, re.IGNORECASE | re.UNICODE):
                return "reschedule"
        
        return None
    
    @classmethod
    def _find_booking_keywords(cls, text: str, language: str) -> Tuple[List[str], float]:
        """Find booking action keywords and confidence score"""
        patterns = cls.BOOKING_ACTION_PATTERNS_EN if language == "en" else cls.BOOKING_ACTION_PATTERNS_HI
        
        matched = []
        for action, pattern_list in patterns.items():
            for pattern in pattern_list:
                if re.search(pattern, text, re.IGNORECASE | re.UNICODE):
                    matched.append(action)
                    break
        
        confidence = min(len(matched) * 0.4 + 0.5, 0.99) if matched else 0.0
        return matched, confidence
    
    @classmethod
    def _extract_service_hints(cls, text: str, language: str) -> List[str]:
        """Extract service name hints from text"""
        service_patterns = cls.SERVICE_HINT_PATTERNS.get(language, {})
        
        hints = []
        for service_type, patterns in service_patterns.items():
            for pattern in patterns:
                if pattern.lower() in text:
                    hints.append(service_type)
                    break
        
        return hints


# ================================================================
# FACTORY FUNCTION
# ================================================================

def get_booking_intent_router() -> type:
    """Get booking intent router class"""
    return BookingIntentRouter
