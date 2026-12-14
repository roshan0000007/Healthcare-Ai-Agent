"""
Intent Confidence Threshold Validator
Validates intent confidence scores to prevent low-confidence intents from triggering backend tools

🔥 KEY DESIGN:
- Prevents "Hello" (confidence 0.30) from being treated as "list_packages" intent
- Enforces minimum confidence threshold (0.65) for tool execution
- Provides fallback clarification for low-confidence intents
- Logs all confidence decisions for debugging

THRESHOLD RULES:
- HIGH confidence (0.75+): Execute tools normally
- MEDIUM confidence (0.65-0.75): Execute tools with caution, log decision
- LOW confidence (<0.65): Request clarification instead of executing tools
"""

import logging
from typing import Optional, Dict, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class ConfidenceLevel(str, Enum):
    """Intent confidence levels"""
    HIGH = "HIGH"           # >= 0.75
    MEDIUM = "MEDIUM"       # 0.65-0.75
    LOW = "LOW"             # < 0.65
    UNKNOWN = "UNKNOWN"     # No confidence data


@dataclass
class ConfidenceValidationResult:
    """Result from confidence validation"""
    is_valid: bool  # Whether confidence meets threshold
    confidence_level: ConfidenceLevel
    confidence_score: float  # 0.0-1.0
    intent: str
    should_execute_tools: bool  # Whether to execute backend tools
    should_request_clarification: bool  # Whether to ask for clarification
    reason: str
    fallback_action: Optional[str] = None  # What to do if confidence too low


class IntentConfidenceValidator:
    """Validates intent confidence and decides tool execution"""
    
    # Configurable thresholds
    HIGH_CONFIDENCE_THRESHOLD = 0.75
    MEDIUM_CONFIDENCE_THRESHOLD = 0.65
    MIN_TOOL_EXECUTION_THRESHOLD = 0.65  # Must be >= this to execute tools
    
    # Intent types that require higher confidence
    HIGH_STAKES_INTENTS = [
        "book_test",
        "book_appointment",
        "patient_registration",
        "payment",
        "emergency",
    ]
    
    # Intent types that are safe with lower confidence
    LOW_STAKES_INTENTS = [
        "general_inquiry",
        "faq_inquiry",
        "pricing_inquiry",
        "facility_information",
    ]
    
    @staticmethod
    def validate(
        intent: str,
        confidence: float,
        language: str = "en",
        conversation_history: Optional[list] = None,
        is_booking_workflow: bool = False
    ) -> ConfidenceValidationResult:
        """
        Validate intent confidence and decide whether to execute tools
        
        Args:
            intent: Detected intent name
            confidence: Confidence score (0.0-1.0)
            language: Language code (en, hi, bn)
            conversation_history: Previous conversation turns (optional)
            is_booking_workflow: Whether we're in a booking workflow
        
        Returns:
            ConfidenceValidationResult with validation decision
        """
        try:
            # Determine confidence level
            if confidence >= IntentConfidenceValidator.HIGH_CONFIDENCE_THRESHOLD:
                confidence_level = ConfidenceLevel.HIGH
            elif confidence >= IntentConfidenceValidator.MEDIUM_CONFIDENCE_THRESHOLD:
                confidence_level = ConfidenceLevel.MEDIUM
            elif confidence > 0:
                confidence_level = ConfidenceLevel.LOW
            else:
                confidence_level = ConfidenceLevel.UNKNOWN
            
            # 🔥 PHASE 2 FIX: Determine if confidence is sufficient for tool execution
            is_valid = confidence >= IntentConfidenceValidator.MIN_TOOL_EXECUTION_THRESHOLD
            
            # Adjust threshold for high-stakes intents
            if intent in IntentConfidenceValidator.HIGH_STAKES_INTENTS:
                # For booking/payment, require higher confidence
                is_valid = confidence >= 0.80
                high_stakes_threshold = 0.80
            else:
                high_stakes_threshold = IntentConfidenceValidator.MIN_TOOL_EXECUTION_THRESHOLD
            
            # Decision logic
            should_execute_tools = is_valid
            should_request_clarification = not is_valid
            
            # Generate reason
            if confidence_level == ConfidenceLevel.HIGH:
                reason = f"High confidence ({confidence:.2f}) - executing tools normally"
            elif confidence_level == ConfidenceLevel.MEDIUM:
                reason = f"Medium confidence ({confidence:.2f}) - executing tools with caution"
            elif confidence_level == ConfidenceLevel.LOW:
                reason = f"Low confidence ({confidence:.2f}) - below threshold ({high_stakes_threshold:.2f}) - requesting clarification instead"
            else:
                reason = f"No confidence data - treating as unknown intent"
                should_execute_tools = False
                should_request_clarification = True
            
            # Log decision
            logger.info(f"[IntentConfValidator] 🎯 Confidence validation for intent '{intent}':")
            logger.info(f"[IntentConfValidator]    ├─ Confidence: {confidence:.2f}")
            logger.info(f"[IntentConfValidator]    ├─ Level: {confidence_level.value}")
            logger.info(f"[IntentConfValidator]    ├─ Threshold: {high_stakes_threshold:.2f}")
            logger.info(f"[IntentConfValidator]    ├─ Execute tools: {should_execute_tools}")
            logger.info(f"[IntentConfValidator]    └─ Reason: {reason}")
            
            # Determine fallback action
            fallback_action = None
            if should_request_clarification:
                fallback_action = IntentConfidenceValidator._get_clarification_action(
                    intent, language, confidence
                )
            
            return ConfidenceValidationResult(
                is_valid=is_valid,
                confidence_level=confidence_level,
                confidence_score=confidence,
                intent=intent,
                should_execute_tools=should_execute_tools,
                should_request_clarification=should_request_clarification,
                reason=reason,
                fallback_action=fallback_action
            )
        
        except Exception as e:
            logger.error(f"[IntentConfValidator] ❌ Error validating confidence: {e}")
            return ConfidenceValidationResult(
                is_valid=False,
                confidence_level=ConfidenceLevel.UNKNOWN,
                confidence_score=0.0,
                intent=intent,
                should_execute_tools=False,
                should_request_clarification=True,
                reason=f"Validation error: {str(e)}",
                fallback_action="request_clarification"
            )
    
    @staticmethod
    def _get_clarification_action(intent: str, language: str, confidence: float) -> str:
        """
        Get appropriate clarification action for low-confidence intent
        
        Args:
            intent: Detected intent
            language: Language code
            confidence: Confidence score
        
        Returns:
            Clarification message or action
        """
        clarifications = {
            "en": {
                "booking": "I'm not sure if you want to book a test or appointment. Could you please clarify?",
                "inquiry": "Could you tell me more about what you're looking for?",
                "pricing": "Are you asking about pricing for a specific test or service?",
                "general": "I didn't quite understand. Could you please repeat that?"
            },
            "hi": {
                "booking": "मुझे नहीं समझ आया कि आप टेस्ट बुक करना चाहते हैं या अपॉइंटमेंट। कृपया स्पष्ट करें।",
                "inquiry": "क्या आप कुछ विशेष के बारे में जानकारी चाहते हैं?",
                "pricing": "क्या आप किसी टेस्ट की कीमत जानना चाहते हैं?",
                "general": "कृपया अपनी बात दोहराएं।"
            },
            "bn": {
                "booking": "আমি বুঝতে পারছি না যে আপনি পরীক্ষা বা অ্যাপয়েন্টমেন্ট বুক করতে চান কি না। দয়া করে স্পষ্ট করুন।",
                "inquiry": "আপনি কী সম্পর্কে আরও জানতে চান?",
                "pricing": "আপনি কোনো পরীক্ষার মূল্য জানতে চান?",
                "general": "কৃপয়া পুনরাবৃত্তি করুন।"
            }
        }
        
        lang_map = clarifications.get(language, clarifications["en"])
        
        if "book" in intent.lower():
            return lang_map.get("booking", lang_map["general"])
        elif "inquir" in intent.lower():
            return lang_map.get("inquiry", lang_map["general"])
        elif "pric" in intent.lower():
            return lang_map.get("pricing", lang_map["general"])
        else:
            return lang_map.get("general", "Could you please repeat that?")


def get_intent_confidence_validator() -> type:
    """Factory function to get IntentConfidenceValidator class"""
    return IntentConfidenceValidator
