"""
Early Intent Classifier - Classify queries BEFORE LLM processing

Performs fast, deterministic classification to route queries efficiently:
- Greeting/small-talk queries → Use LLM (quick response)
- Healthcare queries → Load Vector DB context, then LLM
- Booking queries → Routing to booking workflow
- FAQ queries → Direct vector DB lookup

This classifier runs BEFORE expensive LLM calls to prevent wasted API usage.
"""

import logging
import re
from enum import Enum
from typing import Optional, Tuple, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class EarlyIntentType(str, Enum):
    """Early detected intent types"""
    GREETING = "greeting"
    ACKNOWLEDGEMENT = "acknowledgement"
    HEALTHCARE_QUERY = "healthcare_query"
    BOOKING_REQUEST = "booking_request"
    PRICING_INQUIRY = "pricing_inquiry"
    PREPARATION_INQUIRY = "preparation_inquiry"
    AVAILABILITY_CHECK = "availability_check"
    GENERAL_CHAT = "general_chat"
    UNCLEAR = "unclear"


@dataclass
class EarlyClassificationResult:
    """Result of early intent classification"""
    intent: EarlyIntentType
    confidence: float  # 0.0 to 1.0
    matched_keywords: list = None
    matched_pattern: Optional[str] = None
    detected_service: Optional[str] = None  # e.g., 'pathology', 'doctor', 'usg'
    suggested_handler: str = "llm"  # Where to route: 'llm', 'booking', 'vector_db', etc.
    reason: str = ""  # Why this classification


class EarlyIntentClassifier:
    """
    Fast, deterministic intent classification BEFORE LLM
    
    Uses keyword and pattern matching to classify queries without calling LLM.
    Significantly reduces API costs and improves latency for simple queries.
    """
    
    # Multilingual keyword sets for greeting detection
    GREETING_KEYWORDS = {
        'en': ['hello', 'hi', 'hey', 'greetings', 'howdy', 'good morning', 'good afternoon', 
               'good evening', 'good night', 'how are you', 'how are you doing', 'how is it going',
               'whats up', 'sup', 'yo', 'namaste'],
        'hi': ['नमस्ते', 'हेलो', 'हाय', 'नमस्कार', 'सलाम', 'आप कैसे हैं', 'कैसे हो', 'क्या हाल है'],
        'bn': ['নমস্কার', 'হ্যালো', 'হাই', 'আপনি কেমন আছেন', 'কী খবর', 'সালাম', 'আলিকুম'],
    }
    
    # Acknowledgement keywords
    ACKNOWLEDGEMENT_KEYWORDS = {
        'en': ['okay', 'ok', 'alright', 'sure', 'yes', 'yup', 'yeah', 'got it', 'understood',
               'uh huh', 'right', 'fine', 'sounds good', 'perfect', 'thanks', 'thank you'],
        'hi': ['ठीक है', 'ठीक है', 'हाँ', 'जी', 'समझ गया', 'ठीक है भाई', 'सही है', 'धन्यवाद'],
        'bn': ['ঠিক আছে', 'হ্যাঁ', 'বুঝেছি', 'ধন্যবাদ', 'সঠিক', 'নিশ্চিত', 'সুন্দর'],
    }
    
    # Healthcare query keywords by service type
    HEALTHCARE_KEYWORDS = {
        'pathology': {
            'en': ['blood test', 'blood', 'test', 'sample', 'fasting', 'results', 'lab', 'pathology',
                   'glucose', 'thyroid', 'covid', 'report', 'haemoglobin', 'wbc', 'platelets'],
            'hi': ['रक्त परीक्षण', 'खून टेस्ट', 'नमूना', 'उपवास', 'रिपोर्ट', 'लैब', 'ग्लूकोज', 'थायरॉयड'],
            'bn': ['রক্ত পরীক্ষা', 'পরীক্ষা', 'নমুনা', 'উপবাস', 'প্রতিবেদন', 'ল্যাব', 'গ্লুকোজ'],
        },
        'doctor': {
            'en': ['doctor', 'appointment', 'consultation', 'physician', 'specialist', 'visit',
                   'diagnose', 'check up', 'examination', 'clinic', 'hospital'],
            'hi': ['डॉक्टर', 'अपॉइंटमेंट', 'परामर्श', 'विशेषज्ञ', 'मिलना', 'चेक अप', 'क्लिनिक'],
            'bn': ['ডাক্তার', 'অ্যাপয়েন্টমেন্ট', 'পরামর্শ', 'বিশেষজ্ঞ', 'চেক আপ', 'ক্লিনিক'],
        },
        'usg': {
            'en': ['ultrasound', 'usg', 'scan', 'sonography', 'pregnancy', 'imaging', 'echo'],
            'hi': ['अल्ट्रासाउंड', 'यूएसजी', 'स्कैन', 'सोनोग्राफी', 'गर्भावस्था', 'इमेजिंग'],
            'bn': ['আল্ট্রাসাউন্ড', 'ইউএসজি', 'স্ক্যান', 'সোনোগ্রাফি', 'গর্ভাবস্থা'],
        },
        'xray': {
            'en': ['x-ray', 'xray', 'chest', 'bone', 'fracture', 'radiation'],
            'hi': ['एक्स-रे', 'छाती', 'हड्डी', 'फ्रैक्चर'],
            'bn': ['এক্স-রে', 'বুক', 'হাড়'],
        },
    }
    
    # Booking intent keywords
    BOOKING_KEYWORDS = {
        'en': ['book', 'booking', 'schedule', 'appointment', 'want to', 'like to', 'need to',
               'can i', 'can you', 'when', 'available', 'slot', 'date', 'time'],
        'hi': ['बुक', 'बुकिंग', 'शेड्यूल', 'अपॉइंटमेंट', 'चाहता हूं', 'करना चाहता हूं', 'कब', 'उपलब्ध'],
        'bn': ['বুক', 'বুকিং', 'সময়', 'অ্যাপয়েন্টমেন্ট', 'চাই', 'কখন', 'পাওয়া যায়'],
    }
    
    # Pricing/cost keywords
    PRICING_KEYWORDS = {
        'en': ['price', 'cost', 'charge', 'fee', 'rate', 'expensive', 'cheap', 'affordable',
               'how much', 'rupee', '₹', 'money', 'discount'],
        'hi': ['कीमत', 'लागत', 'खर्च', 'दर', 'महंगा', 'सस्ता', 'कितना', 'रुपया'],
        'bn': ['দাম', 'খরচ', 'চার্জ', 'ফি', 'টাকা', 'কত', 'ছাড়'],
    }
    
    # Preparation/timing keywords
    PREPARATION_KEYWORDS = {
        'en': ['preparation', 'prepare', 'fasting', 'fast', 'eat', 'drink', 'before',
               'procedure', 'timeline', 'tat', 'results', 'how long', 'duration'],
        'hi': ['तैयारी', 'तैयार', 'उपवास', 'भोजन', 'पीना', 'प्रक्रिया', 'कितना समय'],
        'bn': ['প্রস্তুতি', 'উপবাস', 'খাবার', 'পানীয়', 'সময়', 'ফলাফল'],
    }
    
    @staticmethod
    def classify(query: str, language: str = 'en') -> EarlyClassificationResult:
        """
        Classify query using fast pattern matching
        
        Args:
            query: Customer query text
            language: Language code ('en', 'hi', 'bn')
            
        Returns:
            EarlyClassificationResult with detected intent
        """
        query_lower = query.lower().strip()
        
        # 🔥 Layer 1: Greeting detection (highest priority)
        greeting_result = EarlyIntentClassifier._check_greeting(query_lower, language)
        if greeting_result:
            return greeting_result
        
        # 🔥 Layer 2: Acknowledgement detection
        ack_result = EarlyIntentClassifier._check_acknowledgement(query_lower, language)
        if ack_result:
            return ack_result
        
        # 🔥 Layer 3: Booking detection (high priority - routing intensive)
        booking_result = EarlyIntentClassifier._check_booking_intent(query_lower, language)
        if booking_result:
            return booking_result
        
        # 🔥 Layer 4: Healthcare service detection (medium priority)
        healthcare_result = EarlyIntentClassifier._check_healthcare_query(query_lower, language)
        if healthcare_result:
            return healthcare_result
        
        # 🔥 Layer 5: Pricing inquiry (medium priority)
        pricing_result = EarlyIntentClassifier._check_pricing_inquiry(query_lower, language)
        if pricing_result:
            return pricing_result
        
        # 🔥 Layer 6: Preparation inquiry (medium priority)
        prep_result = EarlyIntentClassifier._check_preparation_inquiry(query_lower, language)
        if prep_result:
            return prep_result
        
        # Default: unclear - will use LLM
        return EarlyClassificationResult(
            intent=EarlyIntentType.UNCLEAR,
            confidence=0.0,
            suggested_handler="llm",
            reason="No clear pattern matched, routing to general LLM"
        )
    
    @staticmethod
    def _check_greeting(query: str, language: str) -> Optional[EarlyClassificationResult]:
        """Check if query is a greeting"""
        keywords = EarlyIntentClassifier.GREETING_KEYWORDS.get(language, {})
        matched = [kw for kw in keywords if kw in query]
        
        if matched:
            logger.info(f"[EarlyClassifier] 👋 Greeting detected: {matched}")
            return EarlyClassificationResult(
                intent=EarlyIntentType.GREETING,
                confidence=0.95,
                matched_keywords=matched,
                suggested_handler="llm",
                reason=f"Matched greeting keywords: {', '.join(matched[:3])}"
            )
        return None
    
    @staticmethod
    def _check_acknowledgement(query: str, language: str) -> Optional[EarlyClassificationResult]:
        """Check if query is an acknowledgement"""
        keywords = EarlyIntentClassifier.ACKNOWLEDGEMENT_KEYWORDS.get(language, {})
        matched = [kw for kw in keywords if kw in query]
        
        if matched and len(query.split()) <= 3:  # Short responses only
            logger.info(f"[EarlyClassifier] ✅ Acknowledgement detected: {matched}")
            return EarlyClassificationResult(
                intent=EarlyIntentType.ACKNOWLEDGEMENT,
                confidence=0.90,
                matched_keywords=matched,
                suggested_handler="llm",
                reason=f"Matched acknowledgement keywords: {', '.join(matched[:2])}"
            )
        return None
    
    @staticmethod
    def _check_booking_intent(query: str, language: str) -> Optional[EarlyClassificationResult]:
        """Check if query contains booking intent"""
        keywords = EarlyIntentClassifier.BOOKING_KEYWORDS.get(language, [])
        matched = [kw for kw in keywords if kw in query]
        
        if len(matched) >= 2:  # Need at least 2 booking keywords
            logger.info(f"[EarlyClassifier] 📅 Booking intent detected: {matched}")
            return EarlyClassificationResult(
                intent=EarlyIntentType.BOOKING_REQUEST,
                confidence=0.85,
                matched_keywords=matched,
                suggested_handler="booking_workflow",
                reason=f"Multiple booking keywords found: {', '.join(matched[:3])}"
            )
        elif len(matched) == 1 and matched[0] in ['book', 'booking', 'schedule', 'appointment']:
            # Single strong booking keyword
            logger.info(f"[EarlyClassifier] 📅 Booking intent detected: {matched}")
            return EarlyClassificationResult(
                intent=EarlyIntentType.BOOKING_REQUEST,
                confidence=0.80,
                matched_keywords=matched,
                suggested_handler="booking_workflow",
                reason=f"Strong booking keyword found: {matched[0]}"
            )
        return None
    
    @staticmethod
    def _check_healthcare_query(query: str, language: str) -> Optional[EarlyClassificationResult]:
        """Check if query is about healthcare services"""
        all_keywords = EarlyIntentClassifier.HEALTHCARE_KEYWORDS
        
        for service, keywords_dict in all_keywords.items():
            keywords = keywords_dict.get(language, [])
            matched = [kw for kw in keywords if kw in query]
            
            if matched:
                logger.info(f"[EarlyClassifier] 🏥 Healthcare query detected ({service}): {matched}")
                return EarlyClassificationResult(
                    intent=EarlyIntentType.HEALTHCARE_QUERY,
                    confidence=0.80 + (0.1 * len(matched)),  # Higher confidence with more matches
                    matched_keywords=matched,
                    detected_service=service,
                    suggested_handler="vector_db_then_llm",
                    reason=f"Healthcare service ({service}) detected with keywords: {', '.join(matched[:3])}"
                )
        
        return None
    
    @staticmethod
    def _check_pricing_inquiry(query: str, language: str) -> Optional[EarlyClassificationResult]:
        """Check if query is about pricing"""
        keywords = EarlyIntentClassifier.PRICING_KEYWORDS.get(language, [])
        matched = [kw for kw in keywords if kw in query]
        
        if matched:
            logger.info(f"[EarlyClassifier] 💰 Pricing inquiry detected: {matched}")
            return EarlyClassificationResult(
                intent=EarlyIntentType.PRICING_INQUIRY,
                confidence=0.85,
                matched_keywords=matched,
                suggested_handler="vector_db_then_llm",
                reason=f"Pricing-related keywords found: {', '.join(matched[:3])}"
            )
        return None
    
    @staticmethod
    def _check_preparation_inquiry(query: str, language: str) -> Optional[EarlyClassificationResult]:
        """Check if query is about preparation/procedure timing"""
        keywords = EarlyIntentClassifier.PREPARATION_KEYWORDS.get(language, [])
        matched = [kw for kw in keywords if kw in query]
        
        if matched:
            logger.info(f"[EarlyClassifier] 📋 Preparation inquiry detected: {matched}")
            return EarlyClassificationResult(
                intent=EarlyIntentType.PREPARATION_INQUIRY,
                confidence=0.80,
                matched_keywords=matched,
                suggested_handler="vector_db_then_llm",
                reason=f"Preparation-related keywords found: {', '.join(matched[:3])}"
            )
        return None
    
    @staticmethod
    def should_use_vector_db(result: EarlyClassificationResult) -> bool:
        """Check if Vector DB context should be loaded before LLM"""
        return result.suggested_handler in ["vector_db_then_llm", "booking_workflow"]
    
    @staticmethod
    def should_use_llm_only(result: EarlyClassificationResult) -> bool:
        """Check if LLM-only response is appropriate"""
        return result.suggested_handler == "llm"
