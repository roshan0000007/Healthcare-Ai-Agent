"""
Acknowledgment System
Generates context-aware acknowledgments in multiple languages
Based on response flow type (booking, test inquiry, health checkup, etc.)
"""

import logging
from typing import Optional, Dict
from enum import Enum

logger = logging.getLogger(__name__)


class AcknowledgmentType(Enum):
    """Types of acknowledgments based on response flow"""
    BOOKING = "booking"  # For booking-related responses
    TEST_INQUIRY = "test_inquiry"  # For test information queries
    HEALTH_CHECKUP = "health_checkup"  # For health checkup inquiries
    PREPARATION = "preparation"  # For preparation/FAQ inquiries
    HOME_COLLECTION = "home_collection"  # For home collection queries
    AVAILABILITY = "availability"  # For slot availability checks
    PRICING = "pricing"  # For pricing information
    GENERAL = "general"  # For general inquiries
    CLARIFICATION = "clarification"  # When clarifying unclear input
    ERROR = "error"  # For error/fallback scenarios


class AcknowledgmentGenerator:
    """Generates contextual acknowledgments based on language and flow type"""
    
    # Acknowledgments in English (SHORT FEMALE-CENTRIC)
    ACKNOWLEDGMENTS_EN = {
        AcknowledgmentType.BOOKING: [
            "Great! Let me help.",
            "Perfect! I'll assist.",
            "Let's book that for you.",
            "I can help with that.",
        ],
        AcknowledgmentType.TEST_INQUIRY: [
            "Sure! Here are the details.",
            "Let me tell you about it.",
            "I have that information.",
            "Let me share that with you.",
        ],
        AcknowledgmentType.HEALTH_CHECKUP: [
            "Perfect! I have packages for you.",
            "Great! Here are the options.",
            "Let me find the right one.",
            "I have excellent packages.",
        ],
        AcknowledgmentType.PREPARATION: [
            "Here's how to prepare.",
            "Let me tell you the steps.",
            "Here's what you need to know.",
            "Here's the preparation information.",
        ],
        AcknowledgmentType.HOME_COLLECTION: [
            "Yes, we offer home collection.",
            "I can arrange that for you.",
            "Home collection is available.",
            "Let me help with that.",
        ],
        AcknowledgmentType.AVAILABILITY: [
            "Let me check the slots.",
            "Here are the available times.",
            "Let me find what's open.",
            "I'll check availability.",
        ],
        AcknowledgmentType.PRICING: [
            "Here's the pricing.",
            "Let me tell you the rates.",
            "Here are our prices.",
            "Here's the cost information.",
        ],
        AcknowledgmentType.GENERAL: [
            "I understand. Let me help.",
            "I can assist with that.",
            "I'll help you.",
            "Let me help.",
        ],
        AcknowledgmentType.CLARIFICATION: [
            "Could you tell me more?",
            "Can you explain that?",
            "Help me understand.",
            "Tell me more please.",
        ],
        AcknowledgmentType.ERROR: [
            "Let me try again.",
            "Could you repeat that?",
            "Let me understand better.",
            "Could you say that again?",
        ],
    }
    
    # Acknowledgments in Hindi (SHORT FEMALE-CENTRIC - ALL FEMININE FORMS)
    ACKNOWLEDGMENTS_HI = {
        AcknowledgmentType.BOOKING: [
            "बढ़िया! मैं आपको बुक करने में मदद करूंगी।",
            "शानदार! आपकी बुकिंग कर देता हूंगी।",
            "चलिये, आपका अपॉइंटमेंट लगा देता हूंगी।",
            "ठीक है! मैं आपको सहायता दूंगी।",
        ],
        AcknowledgmentType.TEST_INQUIRY: [
            "बिल्कुल! यहाँ जानकारी है।",
            "मैं आपको बता देता हूंगी।",
            "मेरे पास यह जानकारी है।",
            "मैं आपको बताऊंगी।",
        ],
        AcknowledgmentType.HEALTH_CHECKUP: [
            "बढ़िया! मेरे पास पैकेज हैं।",
            "शानदार! विकल्प देखो।",
            "मैं सही पैकेज खोज देता हूंगी।",
            "मेरे पास अच्छे पैकेज हैं।",
        ],
        AcknowledgmentType.PREPARATION: [
            "यह है तैयारी की जानकारी।",
            "मैं स्टेप्स बता देता हूंगी।",
            "यहाँ सब कुछ है।",
            "मैं सभी जानकारी बताऊंगी।",
        ],
        AcknowledgmentType.HOME_COLLECTION: [
            "हाँ, होम कलेक्शन है।",
            "मैं इसे आरेंज कर दूंगी।",
            "होम कलेक्शन उपलब्ध है।",
            "मैं आपको मदद करूंगी।",
        ],
        AcknowledgmentType.AVAILABILITY: [
            "मैं स्लॉट देख लेता हूंगी।",
            "यहाँ समय हैं।",
            "मैं खाली समय ढूंढ दूंगी।",
            "मैं चेक कर लूंगी।",
        ],
        AcknowledgmentType.PRICING: [
            "यहाँ कीमत है।",
            "मैं दरें बता दूंगी।",
            "यहाँ दाम हैं।",
            "कीमत की जानकारी।",
        ],
        AcknowledgmentType.GENERAL: [
            "मैं समझती हूंगी। आपको मदद करूंगी।",
            "मैं आपकी मदद करूंगी।",
            "मैं यहां हूंगी।",
            "मैं आपको सहायता दूंगी।",
        ],
        AcknowledgmentType.CLARIFICATION: [
            "क्या आप और बता सकते हैं?",
            "क्या आप समझा सकते हैं?",
            "मुझे समझने में मदद करो।",
            "कृपया फिर से बताएं।",
        ],
        AcknowledgmentType.ERROR: [
            "मैं फिर से कोशिश करूंगी।",
            "कृपया दोहराएं।",
            "मैं बेहतर समझने की कोशिश करूंगी।",
            "कृपया फिर से कहें।",
        ],
    }
    
    # Acknowledgments in Bengali (SHORT FEMALE-CENTRIC - ALL FEMININE FORMS)
    ACKNOWLEDGMENTS_BN = {
        AcknowledgmentType.BOOKING: [
            "চমৎকার! আমি বুক করে দেব।",
            "দুর্দান্ত! আমি তোমাকে সাহায্য করব।",
            "নিখুঁত! অ্যাপয়েন্টমেন্ট দিয়ে দেব।",
            "শানদার! আমি এখানে আছি।",
        ],
        AcknowledgmentType.TEST_INQUIRY: [
            "নিশ্চিত! এখানে তথ্য আছে।",
            "আমি বলে দেব।",
            "এই তথ্য আছে।",
            "আমি বলব।",
        ],
        AcknowledgmentType.HEALTH_CHECKUP: [
            "দুর্দান্ত! প্যাকেজ আছে।",
            "চমৎকার! বিকল্প দেখো।",
            "আমি সঠিক খুঁজে দেব।",
            "ভালো প্যাকেজ আছে।",
        ],
        AcknowledgmentType.PREPARATION: [
            "এটি প্রস্তুতির তথ্য।",
            "আমি ধাপ বলব।",
            "এখানে সব কিছু আছে।",
            "আমি সব বলব।",
        ],
        AcknowledgmentType.HOME_COLLECTION: [
            "হ্যাঁ, হোম কালেকশন আছে।",
            "আমি ব্যবস্থা করব।",
            "হোম কালেকশন পাওয়া যায়।",
            "আমি সাহায্য করব।",
        ],
        AcknowledgmentType.AVAILABILITY: [
            "আমি সময় দেখে দেব।",
            "এখানে সময় আছে।",
            "আমি খালি সময় খুঁজে দেব।",
            "আমি চেক করব।",
        ],
        AcknowledgmentType.PRICING: [
            "এখানে দাম আছে।",
            "আমি দর বলব।",
            "এখানে মূল্য আছে।",
            "মূল্যের তথ্য।",
        ],
        AcknowledgmentType.GENERAL: [
            "আমি বুঝি। সাহায্য করব।",
            "আমি সাহায্য করব।",
            "আমি এখানে আছি।",
            "আমি তোমাকে সহায়তা দেব।",
        ],
        AcknowledgmentType.CLARIFICATION: [
            "আরও বলতে পারো?",
            "ব্যাখ্যা করতে পারো?",
            "আমাকে বুঝতে সাহায্য করো।",
            "দয়া করে আবার বলো।",
        ],
        AcknowledgmentType.ERROR: [
            "আমি আবার চেষ্টা করব।",
            "দয়া করে দোহরাও।",
            "আমি ভালোভাবে বুঝতে চেষ্টা করব।",
            "দয়া করে আবার বলো।",
        ],
    }
    
    @staticmethod
    def get_acknowledgment(
        language: str,
        acknowledgment_type: AcknowledgmentType = AcknowledgmentType.GENERAL,
        index: Optional[int] = None,
    ) -> str:
        """
        Get an acknowledgment for the given language and type
        
        Args:
            language: Language code (en, hi, bn)
            acknowledgment_type: Type of acknowledgment
            index: Optional index to cycle through acknowledgments (for variety)
        
        Returns:
            Acknowledgment string
        """
        try:
            # Get the right language dictionary
            if language.lower() == "hi":
                ack_dict = AcknowledgmentGenerator.ACKNOWLEDGMENTS_HI
            elif language.lower() == "bn":
                ack_dict = AcknowledgmentGenerator.ACKNOWLEDGMENTS_BN
            else:  # Default to English
                ack_dict = AcknowledgmentGenerator.ACKNOWLEDGMENTS_EN
            
            # Get acknowledgments for this type
            acks = ack_dict.get(acknowledgment_type, ack_dict[AcknowledgmentType.GENERAL])
            
            # Select one (cycle if index provided)
            if index is not None:
                selected_ack = acks[index % len(acks)]
            else:
                selected_ack = acks[0]
            
            logger.debug(f"[AcknowledgmentGenerator] 🎤 Generated acknowledgment: {selected_ack}")
            return selected_ack
        
        except Exception as e:
            logger.error(f"[AcknowledgmentGenerator] Error generating acknowledgment: {e}")
            # Fallback
            return "Let me help you with that." if language.lower() == "en" else "मैं आपकी मदद करूंगा।"
    
    @staticmethod
    def prepend_acknowledgment(
        response: str,
        language: str,
        acknowledgment_type: AcknowledgmentType = AcknowledgmentType.GENERAL,
    ) -> str:
        """
        Prepend acknowledgment to response
        
        Args:
            response: Original response text
            language: Language code
            acknowledgment_type: Type of acknowledgment
        
        Returns:
            Response with acknowledgment prepended
        """
        acknowledgment = AcknowledgmentGenerator.get_acknowledgment(language, acknowledgment_type)
        return f"{acknowledgment} {response}"


# Map workflow types to acknowledgment types
WORKFLOW_TO_ACKNOWLEDGMENT = {
    "booking_workflow": AcknowledgmentType.BOOKING,
    "test_inquiry_workflow": AcknowledgmentType.TEST_INQUIRY,
    "health_checkup_workflow": AcknowledgmentType.HEALTH_CHECKUP,
    "preparation_workflow": AcknowledgmentType.PREPARATION,
    "home_collection_workflow": AcknowledgmentType.HOME_COLLECTION,
    "availability_workflow": AcknowledgmentType.AVAILABILITY,
    "general_llm_conversation": AcknowledgmentType.GENERAL,
}


def get_acknowledgment_for_workflow(workflow_type: str, language: str) -> str:
    """Get acknowledgment based on workflow type"""
    ack_type = WORKFLOW_TO_ACKNOWLEDGMENT.get(workflow_type, AcknowledgmentType.GENERAL)
    return AcknowledgmentGenerator.get_acknowledgment(language, ack_type)
