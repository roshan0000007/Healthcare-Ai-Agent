"""
Deterministic Greeting & Acknowledgement Detector
Classifies caller input as GREETING, ACKNOWLEDGEMENT, or other intents BEFORE semantic search
Prevents misclassification (e.g., "Hello" as "list_packages")

🔥 KEY DESIGN:
- Runs BEFORE semantic search and LLM tool selection
- Uses keyword matching + language-specific patterns
- Returns early if greeting/acknowledgement detected
- Prevents backend tool calls for simple greetings
- Supports: English, Hindi, Bengali
"""

import logging
import re
from typing import Optional, Dict
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class IntentClassification(str, Enum):
    """Intent classification types"""
    GREETING = "GREETING"
    ACKNOWLEDGEMENT = "ACKNOWLEDGEMENT"
    CONTEXTUAL_RESPONSE = "CONTEXTUAL_RESPONSE"  # Yes/No/Maybe during booking
    HEALTHCARE_QUERY = "HEALTHCARE_QUERY"
    BOOKING_REQUEST = "BOOKING_REQUEST"
    UNKNOWN = "UNKNOWN"


@dataclass
class GreetingDetectionResult:
    """Result from greeting detection"""
    intent: IntentClassification
    confidence: float  # 0.0-1.0
    matched_keyword: Optional[str] = None
    language: str = "en"
    requires_patient_id: bool = False  # Greetings never require patient ID
    requires_booking_tools: bool = False  # Greetings never require booking tools
    skip_semantic_search: bool = False  # Bypass semantic tool selection for greetings
    
    def __post_init__(self):
        """Validate result"""
        if self.intent in [IntentClassification.GREETING, IntentClassification.ACKNOWLEDGEMENT]:
            self.requires_patient_id = False
            self.requires_booking_tools = False
            self.skip_semantic_search = True
            if self.confidence < 0.8:
                self.confidence = 0.8  # Min confidence for deterministic greeting
        
        # Contextual responses need context awareness
        if self.intent == IntentClassification.CONTEXTUAL_RESPONSE:
            self.skip_semantic_search = True


class GreetingDetector:
    """Detects greetings and acknowledgements using keyword matching"""
    
    # 🔥 ENGLISH GREETINGS
    ENGLISH_GREETINGS = [
        # Simple greetings
        "hello", "hi", "hey", "hiya",
        # Time-based greetings
        "good morning", "good afternoon", "good evening", "good night",
        "morning", "afternoon", "evening",
        # Polite greetings
        "howdy", "greetings", "welcome",
        # Casual greetings
        "yo", "sup", "what's up", "whats up",
        # Long form
        "hello there", "hi there", "hey there",
    ]
    
    # 🔥 ENGLISH ACKNOWLEDGEMENTS
    ENGLISH_ACKNOWLEDGEMENTS = [
        "thank you", "thanks", "thank you very much", "thanks a lot",
        "okay", "ok", "alright", "all right", "got it",
        "yes", "yep", "yeah", "ya", "sure", "definitely",
        "no", "nope", "nah",
        "i understand", "understood", "i got it",
        "perfect", "great", "excellent", "wonderful",
        "that's good", "sounds good", "sounds great",
        "understood", "copy that",
        "you're welcome", "welcome",
    ]
    
    # 🔥 HINDI GREETINGS
    HINDI_GREETINGS = [
        # Devanagari greetings
        "नमस्ते", "नमस्कार", "राम राम",  # Namaste, Namaskar, Ram Ram
        "हलो", "हेलो",  # Halo, Helo
        "सुप्रभात", "नमस्ते सुप्रभात",  # Suprabhat (good morning)
        "शुभ सायंकाल",  # Shubh sayankaal (good evening)
        "शुभ रात्रि",  # Shubh ratri (good night)
        "कैसे हो", "कैसी हो", "आप कैसे हैं",  # How are you
        "अरे", "अरे भाई",  # Hey, Hey brother
        "देखो", "सुनो",  # Look, Listen
        # Informal Hindi
        "हिंदी में", "हिंदी में बताओ",  # In Hindi
    ]
    
    # 🔥 HINDI ACKNOWLEDGEMENTS
    HINDI_ACKNOWLEDGEMENTS = [
        "धन्यवाद", "शुक्रिया", "बहुत बहुत धन्यवाद",  # Thank you (all variants)
        "ठीक है", "ठीक हो गया", "ठीक है फिर",  # OK, Alright
        "हाँ", "जी", "जी हाँ", "सही है",  # Yes
        "नहीं", "ना", "नहीं नहीं",  # No
        "समझ गया", "समझ गई", "समझ गए",  # Got it (masculine/feminine/respectful)
        "बिल्कुल", "निश्चित है", "निश्चित रूप से",  # Definitely, Certainly
        "शानदार", "बहुत अच्छा", "परफेक्ट",  # Excellent, Very good, Perfect
        "ठीक है फिर", "चल फिर",  # Alright then
        "देखता हूँ", "देखती हूँ", "देख लूँ",  # Let me see (variants)
    ]
    
    # 🔥 BENGALI GREETINGS
    BENGALI_GREETINGS = [
        # Bengali greetings
        "নমস্কার", "আসসালামু আলাইকুম",  # Namaskar, Assalam-u-alaikum
        "হ্যালো", "হাই",  # Halo, Hi
        "শুভ সকাল", "শুভ সন্ধ্যা",  # Good morning, Good evening
        "কেমন আছো", "কেমন আছেন",  # How are you
        "অরে", "দেখো",  # Hey, Look
    ]
    
    # 🔥 BENGALI ACKNOWLEDGEMENTS
    BENGALI_ACKNOWLEDGEMENTS = [
        "ধন্যবাদ", "ধন্যবাদ অনেক",  # Thank you
        "ঠিক আছে", "ঠিক আছে তাহলে",  # OK
        "হ্যাঁ", "জি", "নিশ্চিত",  # Yes
        "না", "নাহ",  # No
        "বুঝেছি", "বুঝে গেছি",  # Got it
        "দুর্দান্ত", "খুবই ভালো",  # Excellent
    ]
    
    # Contextual responses (need conversation history to classify properly)
    CONTEXTUAL_RESPONSES = [
        "yes", "no", "yeah", "yep", "nope",
        "maybe", "perhaps", "i think so",
        "not sure", "i don't know", "i'm not sure",
        "can you repeat", "say again", "what",
        "excuse me", "sorry", "pardon",
    ]
    
    @staticmethod
    def detect(text: str, language: str = "en", conversation_history: Optional[list] = None) -> GreetingDetectionResult:
        """
        Detect if text is a greeting, acknowledgement, or other intent
        
        Args:
            text: Caller input text
            language: Language code (en, hi, bn)
            conversation_history: Previous conversation turns (optional, for context)
        
        Returns:
            GreetingDetectionResult with intent classification and confidence
        """
        if not text or not text.strip():
            return GreetingDetectionResult(
                intent=IntentClassification.UNKNOWN,
                confidence=0.0,
                language=language
            )
        
        # Normalize text
        normalized = text.strip().lower()
        
        # 🔥 ENGLISH DETECTION
        if language.lower() in ["en", "english"]:
            return GreetingDetector._detect_english(normalized)
        
        # 🔥 HINDI DETECTION
        elif language.lower() in ["hi", "hindi"]:
            return GreetingDetector._detect_hindi(normalized)
        
        # 🔥 BENGALI DETECTION
        elif language.lower() in ["bn", "bengali"]:
            return GreetingDetector._detect_bengali(normalized)
        
        # Default: unknown
        return GreetingDetectionResult(
            intent=IntentClassification.UNKNOWN,
            confidence=0.0,
            language=language
        )
    
    @staticmethod
    def _detect_english(text: str) -> GreetingDetectionResult:
        """Detect English greetings and acknowledgements"""
        
        # Check greetings
        for greeting in GreetingDetector.ENGLISH_GREETINGS:
            if GreetingDetector._match_keyword(text, greeting):
                logger.info(f"[GreetingDetector] 🎉 English GREETING detected: '{greeting}' in '{text}'")
                return GreetingDetectionResult(
                    intent=IntentClassification.GREETING,
                    confidence=0.95,
                    matched_keyword=greeting,
                    language="en"
                )
        
        # Check acknowledgements
        for ack in GreetingDetector.ENGLISH_ACKNOWLEDGEMENTS:
            if GreetingDetector._match_keyword(text, ack):
                logger.info(f"[GreetingDetector] ✅ English ACKNOWLEDGEMENT detected: '{ack}' in '{text}'")
                return GreetingDetectionResult(
                    intent=IntentClassification.ACKNOWLEDGEMENT,
                    confidence=0.90,
                    matched_keyword=ack,
                    language="en"
                )
        
        return GreetingDetectionResult(
            intent=IntentClassification.UNKNOWN,
            confidence=0.0,
            language="en"
        )
    
    @staticmethod
    def _detect_hindi(text: str) -> GreetingDetectionResult:
        """Detect Hindi greetings and acknowledgements"""
        
        # Check greetings (Devanagari script)
        for greeting in GreetingDetector.HINDI_GREETINGS:
            if GreetingDetector._match_keyword(text, greeting):
                logger.info(f"[GreetingDetector] 🎉 Hindi GREETING detected: '{greeting}' in '{text}'")
                return GreetingDetectionResult(
                    intent=IntentClassification.GREETING,
                    confidence=0.95,
                    matched_keyword=greeting,
                    language="hi"
                )
        
        # Check acknowledgements
        for ack in GreetingDetector.HINDI_ACKNOWLEDGEMENTS:
            if GreetingDetector._match_keyword(text, ack):
                logger.info(f"[GreetingDetector] ✅ Hindi ACKNOWLEDGEMENT detected: '{ack}' in '{text}'")
                return GreetingDetectionResult(
                    intent=IntentClassification.ACKNOWLEDGEMENT,
                    confidence=0.90,
                    matched_keyword=ack,
                    language="hi"
                )
        
        return GreetingDetectionResult(
            intent=IntentClassification.UNKNOWN,
            confidence=0.0,
            language="hi"
        )
    
    @staticmethod
    def _detect_bengali(text: str) -> GreetingDetectionResult:
        """Detect Bengali greetings and acknowledgements"""
        
        # Check greetings
        for greeting in GreetingDetector.BENGALI_GREETINGS:
            if GreetingDetector._match_keyword(text, greeting):
                logger.info(f"[GreetingDetector] 🎉 Bengali GREETING detected: '{greeting}' in '{text}'")
                return GreetingDetectionResult(
                    intent=IntentClassification.GREETING,
                    confidence=0.95,
                    matched_keyword=greeting,
                    language="bn"
                )
        
        # Check acknowledgements
        for ack in GreetingDetector.BENGALI_ACKNOWLEDGEMENTS:
            if GreetingDetector._match_keyword(text, ack):
                logger.info(f"[GreetingDetector] ✅ Bengali ACKNOWLEDGEMENT detected: '{ack}' in '{text}'")
                return GreetingDetectionResult(
                    intent=IntentClassification.ACKNOWLEDGEMENT,
                    confidence=0.90,
                    matched_keyword=ack,
                    language="bn"
                )
        
        return GreetingDetectionResult(
            intent=IntentClassification.UNKNOWN,
            confidence=0.0,
            language="bn"
        )
    
    @staticmethod
    def _match_keyword(text: str, keyword: str) -> bool:
        """
        Match keyword in text (whole words, case-insensitive)
        
        Args:
            text: Normalized text to search in
            keyword: Keyword to find (normalized)
        
        Returns:
            True if keyword matched as whole phrase
        """
        # For multi-word keywords
        if " " in keyword:
            return keyword in text
        
        # For single words, use word boundary matching
        pattern = rf"\b{re.escape(keyword)}\b"
        return re.search(pattern, text) is not None


def get_greeting_detector() -> type:
    """Factory function to get GreetingDetector class"""
    return GreetingDetector
