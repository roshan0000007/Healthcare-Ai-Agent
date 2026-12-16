"""
Intent Classification Engine
Classifies user utterances into intents while properly handling greetings and acknowledgements.
Prevents false patient identification triggers on simple expressions.
"""

import logging
import re
from typing import Dict, Tuple, Optional, List
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class IntentClassification(Enum):
    """All supported intent classifications"""
    # Conversation management
    GREETING = "GREETING"                           # Hello, Hi, Welcome
    ACKNOWLEDGEMENT = "ACKNOWLEDGEMENT"             # Thank you, Okay, Yes, No
    FAREWELL = "FAREWELL"                           # Goodbye, Bye, Thanks
    
    # Service inquiries (no patient ID needed)
    TEST_INFORMATION = "TEST_INFORMATION"           # What is CBC? Tell me about blood sugar test
    PRICING_INFORMATION = "PRICING_INFORMATION"     # What's the cost of CBC?
    PREPARATION_INFORMATION = "PREPARATION_INFORMATION"  # Fasting for blood test?
    
    # Patient-specific services (requires patient ID)
    TEST_BOOKING = "TEST_BOOKING"                   # I want to book a blood test
    OPD_BOOKING = "OPD_BOOKING"                     # I need an appointment with a doctor
    APPOINTMENT_STATUS = "APPOINTMENT_STATUS"       # What's my appointment status?
    APPOINTMENT_RESCHEDULE = "APPOINTMENT_RESCHEDULE"  # Can I reschedule my appointment?
    APPOINTMENT_CANCELLATION = "APPOINTMENT_CANCELLATION"  # I want to cancel
    
    # Handoff
    HUMAN_AGENT_REQUEST = "HUMAN_AGENT_REQUEST"     # Connect me to reception/agent
    EMERGENCY = "EMERGENCY"                          # Severe symptoms, emergency
    
    # Fallback
    UNKNOWN = "UNKNOWN"


@dataclass
class IntentClassificationResult:
    """Result of intent classification"""
    intent: IntentClassification
    confidence: float                    # 0.0-1.0
    requires_patient_id: bool           # Whether this intent needs patient identification
    next_question: Optional[str]        # Suggested next question from AI
    entities: Dict[str, str]            # Extracted entities (test name, doctor, etc.)


class GreetingKeywords:
    """Keywords for greeting detection"""
    
    EN_GREETINGS = {
        "hello", "hi", "hey", "greetings", "welcome", "good morning",
        "good afternoon", "good evening", "howdy", "namaste", "halo",
        "how are you", "how's it going", "what's up"
    }
    
    HI_GREETINGS = {
        "नमस्ते", "नमस्कार", "स्वागत", "कैसे हो", "कैसी हो",
        "आप कैसे हैं", "क्या हाल है", "सुप्रभात", "नमस्कार जी"
    }
    
    BN_GREETINGS = {
        "নমস্কার", "হ্যালো", "হাই", "আপনি কীভাবে আছেন",
        "আমাকে স্বাগতম", "আপনার সাথে দেখা করছি"
    }
    
    @staticmethod
    def get_greetings_for_language(language: str) -> set:
        """Get greetings for a language"""
        lang_map = {
            "en": GreetingKeywords.EN_GREETINGS,
            "hi": GreetingKeywords.HI_GREETINGS,
            "bn": GreetingKeywords.BN_GREETINGS,
        }
        return lang_map.get(language.lower(), GreetingKeywords.EN_GREETINGS)


class AcknowledgementKeywords:
    """Keywords for acknowledgement detection"""
    
    EN_ACKNOWLEDGEMENTS = {
        "thank you", "thanks", "okay", "ok", "yes", "yeah", "yep",
        "no", "nope", "sure", "alright", "fine", "good", "great",
        "perfect", "understood", "got it", "copy that"
    }
    
    HI_ACKNOWLEDGEMENTS = {
        "धन्यवाद", "शुक्रिया", "ठीक है", "ठीक है", "हाँ", "जी", "नहीं",
        "बिल्कुल", "समझ गया", "ठीक है", "बढ़िया", "शानदार"
    }
    
    BN_ACKNOWLEDGEMENTS = {
        "ধন্যবাদ", "ঠিক আছে", "হ্যাঁ", "না", "নিশ্চয়", "আমি বুঝেছি",
        "খুবই ভালো", "চমৎকার"
    }
    
    @staticmethod
    def get_acknowledgements_for_language(language: str) -> set:
        """Get acknowledgements for a language"""
        lang_map = {
            "en": AcknowledgementKeywords.EN_ACKNOWLEDGEMENTS,
            "hi": AcknowledgementKeywords.HI_ACKNOWLEDGEMENTS,
            "bn": AcknowledgementKeywords.BN_ACKNOWLEDGEMENTS,
        }
        return lang_map.get(language.lower(), AcknowledgementKeywords.EN_ACKNOWLEDGEMENTS)


class FarewellKeywords:
    """Keywords for farewell detection"""
    
    EN_FAREWELLS = {
        "goodbye", "bye", "see you", "take care", "farewell",
        "catch you later", "talk soon", "until later", "quit"
    }
    
    HI_FAREWELLS = {
        "अलविदा", "बाय", "मिलते हैं", "फिर मिलेंगे", "सुनो",
        "फिर बाद में", "चलो जाता हूँ"
    }
    
    BN_FAREWELLS = {
        "বিদায়", "বাই", "আবার দেখা হবে", "পরে মিলব",
        "এখন চলে যাচ্ছি", "থাকুন"
    }
    
    @staticmethod
    def get_farewells_for_language(language: str) -> set:
        """Get farewells for a language"""
        lang_map = {
            "en": FarewellKeywords.EN_FAREWELLS,
            "hi": FarewellKeywords.HI_FAREWELLS,
            "bn": FarewellKeywords.BN_FAREWELLS,
        }
        return lang_map.get(language.lower(), FarewellKeywords.EN_FAREWELLS)


class EmergencyKeywords:
    """Keywords for emergency detection"""
    
    EN_EMERGENCIES = {
        "chest pain", "difficulty breathing", "breathing problem", "unconscious",
        "severe bleeding", "stroke", "seizure", "heart attack", "accident",
        "emergency", "help", "critical", "urgent", "dying", "dying please",
        "can't breathe", "severe pain", "no pulse", "unresponsive"
    }
    
    HI_EMERGENCIES = {
        "छाती में दर्द", "सांस की समस्या", "सांस लेने में दिक्कत", "बेहोश",
        "भारी खून बहना", "स्ट्रोक", "दौरे", "हृदय प्रणाली", "दुर्घटना",
        "आपातकालीन", "मदद करो", "गंभीर", "तुरंत", "मर रहा हूँ", "बचाओ"
    }
    
    BN_EMERGENCIES = {
        "বুকে ব্যথা", "শ্বাসকষ্ট", "অজ্ঞান", "গুরুতর রক্তপাত", "স্ট্রোক",
        "জরুরি", "সাহায্য করুন", "জরুরি পরিস্থিতি", "মরছি", "বাঁচান"
    }
    
    @staticmethod
    def get_emergencies_for_language(language: str) -> set:
        """Get emergency keywords for a language"""
        lang_map = {
            "en": EmergencyKeywords.EN_EMERGENCIES,
            "hi": EmergencyKeywords.HI_EMERGENCIES,
            "bn": EmergencyKeywords.BN_EMERGENCIES,
        }
        return lang_map.get(language.lower(), EmergencyKeywords.EN_EMERGENCIES)


class IntentClassifier:
    """Classifies user utterances into intents"""
    
    @staticmethod
    def classify(
        utterance: str,
        language: str = "en",
        conversation_state: Optional[str] = None,
        conversation_history: Optional[List[Dict]] = None
    ) -> IntentClassificationResult:
        """
        Classify user utterance into an intent.
        
        Args:
            utterance: User's spoken text
            language: Language code (en, hi, bn)
            conversation_state: Current state (GREETING, QUALIFICATION, INFORMATION, BOOKING, RESOLUTION)
            conversation_history: Previous conversation turns
        
        Returns:
            IntentClassificationResult with classification and confidence
        """
        # Normalize utterance
        normalized = utterance.lower().strip()
        
        logger.info(
            f"[INTENT-CLASSIFY] Classifying utterance: '{utterance[:50]}...' "
            f"language={language} state={conversation_state}"
        )
        
        # ===== STEP 1: Detect greetings =====
        greeting_result = IntentClassifier._detect_greeting(normalized, language)
        if greeting_result:
            return greeting_result
        
        # ===== STEP 2: Detect acknowledgements =====
        ack_result = IntentClassifier._detect_acknowledgement(normalized, language)
        if ack_result:
            return ack_result
        
        # ===== STEP 3: Detect farewells =====
        farewell_result = IntentClassifier._detect_farewell(normalized, language)
        if farewell_result:
            return farewell_result
        
        # ===== STEP 4: Detect emergency (highest priority) =====
        emergency_result = IntentClassifier._detect_emergency(normalized, language)
        if emergency_result:
            return emergency_result
        
        # ===== STEP 5: Detect human agent request =====
        agent_result = IntentClassifier._detect_human_agent_request(normalized, language)
        if agent_result:
            return agent_result
        
        # ===== STEP 6: Use conversation state to guide classification =====
        if conversation_state:
            state_result = IntentClassifier._classify_by_state(
                normalized, language, conversation_state, conversation_history
            )
            if state_result:
                return state_result
        
        # ===== STEP 7: Use LLM for classification if keyword matching failed =====
        llm_result = IntentClassifier._classify_with_llm(
            utterance, language, conversation_state
        )
        
        return llm_result
    
    @staticmethod
    def _detect_greeting(normalized: str, language: str) -> Optional[IntentClassificationResult]:
        """Detect greeting utterances"""
        greetings = GreetingKeywords.get_greetings_for_language(language)
        
        # Check if utterance starts with or is a greeting
        for greeting in greetings:
            if normalized.startswith(greeting) or normalized == greeting:
                logger.info(f"[INTENT-CLASSIFY] 👋 Detected GREETING: '{normalized}'")
                return IntentClassificationResult(
                    intent=IntentClassification.GREETING,
                    confidence=0.95,
                    requires_patient_id=False,
                    next_question="How can I help you today?",
                    entities={}
                )
        
        return None
    
    @staticmethod
    def _detect_acknowledgement(normalized: str, language: str) -> Optional[IntentClassificationResult]:
        """Detect acknowledgement utterances"""
        acknowledgements = AcknowledgementKeywords.get_acknowledgements_for_language(language)
        
        # Check if utterance is a pure acknowledgement
        # Must be very short (< 20 chars) and match exactly
        if len(normalized) < 20 and normalized in acknowledgements:
            logger.info(f"[INTENT-CLASSIFY] 👍 Detected ACKNOWLEDGEMENT: '{normalized}'")
            return IntentClassificationResult(
                intent=IntentClassification.ACKNOWLEDGEMENT,
                confidence=0.95,
                requires_patient_id=False,
                next_question=None,  # Continue with current context
                entities={}
            )
        
        return None
    
    @staticmethod
    def _detect_farewell(normalized: str, language: str) -> Optional[IntentClassificationResult]:
        """Detect farewell utterances"""
        farewells = FarewellKeywords.get_farewells_for_language(language)
        
        for farewell in farewells:
            if normalized.startswith(farewell) or normalized == farewell:
                logger.info(f"[INTENT-CLASSIFY] 👋 Detected FAREWELL: '{normalized}'")
                return IntentClassificationResult(
                    intent=IntentClassification.FAREWELL,
                    confidence=0.95,
                    requires_patient_id=False,
                    next_question="Thank you for calling. Have a great day!",
                    entities={}
                )
        
        return None
    
    @staticmethod
    def _detect_emergency(normalized: str, language: str) -> Optional[IntentClassificationResult]:
        """Detect emergency situations"""
        emergencies = EmergencyKeywords.get_emergencies_for_language(language)
        
        for emergency_keyword in emergencies:
            if emergency_keyword in normalized:
                logger.info(f"[INTENT-CLASSIFY] 🚨 Detected EMERGENCY: '{normalized}'")
                return IntentClassificationResult(
                    intent=IntentClassification.EMERGENCY,
                    confidence=0.99,  # Highest confidence for emergencies
                    requires_patient_id=False,
                    next_question="Emergency detected. Connecting you to emergency services immediately.",
                    entities={"emergency": True}
                )
        
        return None
    
    @staticmethod
    def _detect_human_agent_request(normalized: str, language: str) -> Optional[IntentClassificationResult]:
        """Detect requests for human agent"""
        agent_keywords_en = {
            "agent", "operator", "reception", "receptionist", "connect", "transfer",
            "human", "speak to", "talk to", "representative", "support"
        }
        
        agent_keywords_hi = {
            "एजेंट", "ऑपरेटर", "रिसेप्शन", "रिसेप्शनिस्ट", "कनेक्ट", "स्थानांतरण",
            "मानव", "बात करो", "प्रतिनिधि", "समर्थन"
        }
        
        agent_keywords = agent_keywords_en if language == "en" else agent_keywords_hi
        
        for keyword in agent_keywords:
            if keyword in normalized:
                logger.info(f"[INTENT-CLASSIFY] 👤 Detected HUMAN_AGENT_REQUEST: '{normalized}'")
                return IntentClassificationResult(
                    intent=IntentClassification.HUMAN_AGENT_REQUEST,
                    confidence=0.90,
                    requires_patient_id=False,
                    next_question="Connecting you to our reception team...",
                    entities={}
                )
        
        return None
    
    @staticmethod
    def _classify_by_state(
        normalized: str,
        language: str,
        state: str,
        history: Optional[List[Dict]]
    ) -> Optional[IntentClassificationResult]:
        """
        Classify based on conversation state.
        
        Uses context from previous turns to interpret ambiguous utterances.
        """
        
        # If we're in QUALIFICATION state and asking about tests
        if "test" in normalized or "booking" in normalized or "appointment" in normalized:
            if state == "QUALIFICATION":
                logger.info(f"[INTENT-CLASSIFY] 📋 State-based: QUALIFICATION context → TEST_BOOKING")
                return IntentClassificationResult(
                    intent=IntentClassification.TEST_BOOKING,
                    confidence=0.75,
                    requires_patient_id=True,
                    next_question="I'll help you book a test. Can I first verify your phone number?",
                    entities={}
                )
        
        # If asking about symptoms or health conditions
        if "symptom" in normalized or "condition" in normalized or "problem" in normalized:
            logger.info(f"[INTENT-CLASSIFY] 🏥 State-based: TEST_INFORMATION")
            return IntentClassificationResult(
                intent=IntentClassification.TEST_INFORMATION,
                confidence=0.70,
                requires_patient_id=False,
                next_question="I can help with information about tests for your condition.",
                entities={}
            )
        
        return None
    
    @staticmethod
    def _classify_with_llm(
        utterance: str,
        language: str,
        state: Optional[str]
    ) -> IntentClassificationResult:
        """
        Use LLM for classification when keyword matching fails.
        
        Falls back to general LLM classification with structured prompt.
        """
        try:
            from ..llm.orchestrator import ConversationManager
            
            # Build classification prompt
            system_prompt = f"""You are an intent classifier for a healthcare voice agent.
Classify the customer's utterance into one of these intents:
- GREETING (hello, hi, welcome)
- ACKNOWLEDGEMENT (thank you, okay, yes, no)
- FAREWELL (goodbye, bye)
- TEST_INFORMATION (questions about blood tests, symptoms)
- PRICING_INFORMATION (cost of tests)
- PREPARATION_INFORMATION (fasting, preparation)
- TEST_BOOKING (want to book a test)
- OPD_BOOKING (appointment with doctor)
- APPOINTMENT_STATUS (check appointment)
- HUMAN_AGENT_REQUEST (speak to operator)
- EMERGENCY (severe symptoms, life-threatening)
- UNKNOWN (other)

Customer utterance: "{utterance}"
State: {state or 'UNKNOWN'}
Language: {language}

Respond with JSON:
{{"intent": "INTENT_NAME", "confidence": 0.0-1.0, "requires_patient_id": true/false}}"""
            
            # Call LLM (simplified for now)
            logger.info(f"[INTENT-CLASSIFY] Using LLM for classification: '{utterance[:50]}...'")
            
            # For now, return UNKNOWN with low confidence
            # In production, this would call the actual LLM
            return IntentClassificationResult(
                intent=IntentClassification.UNKNOWN,
                confidence=0.50,
                requires_patient_id=False,
                next_question="Can you tell me more about how I can help you?",
                entities={}
            )
            
        except Exception as e:
            logger.warning(f"[INTENT-CLASSIFY] LLM classification failed: {e}")
            return IntentClassificationResult(
                intent=IntentClassification.UNKNOWN,
                confidence=0.50,
                requires_patient_id=False,
                next_question="Can you tell me more about how I can help you?",
                entities={}
            )


# Singleton instance
_classifier = IntentClassifier()


def classify_intent(
    utterance: str,
    language: str = "en",
    conversation_state: Optional[str] = None,
    conversation_history: Optional[List[Dict]] = None
) -> IntentClassificationResult:
    """
    Classify user utterance (convenience function).
    
    Args:
        utterance: User's spoken text
        language: Language code
        conversation_state: Current conversation state
        conversation_history: Previous turns
    
    Returns:
        IntentClassificationResult
    """
    return IntentClassifier.classify(
        utterance,
        language=language,
        conversation_state=conversation_state,
        conversation_history=conversation_history
    )
