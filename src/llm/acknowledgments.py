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
    
    # Acknowledgments in English
    ACKNOWLEDGMENTS_EN = {
        AcknowledgmentType.BOOKING: [
            "Great! Let me help you book.",
            "Perfect! I'll assist with your booking.",
            "Wonderful! Let's get you scheduled.",
            "Excellent! I can help with that appointment.",
        ],
        AcknowledgmentType.TEST_INQUIRY: [
            "Of course! Let me give you the details.",
            "Absolutely! Here's the information you need.",
            "Sure! Let me explain about this test.",
            "Definitely! Let me share that information.",
        ],
        AcknowledgmentType.HEALTH_CHECKUP: [
            "Great! Let me find the perfect package for you.",
            "Wonderful! I have some excellent checkup options.",
            "Perfect! Let me recommend the right package.",
            "Excellent! I can suggest some great wellness packages.",
        ],
        AcknowledgmentType.PREPARATION: [
            "Great question! Here's how to prepare.",
            "Absolutely! Let me give you all the preparation details.",
            "Perfect! Here's everything you need to know.",
            "Sure! Let me explain the preparation steps.",
        ],
        AcknowledgmentType.HOME_COLLECTION: [
            "Great! Let me check our home collection service.",
            "Perfect! We do offer home collection.",
            "Wonderful! I can help arrange home collection.",
            "Absolutely! Home collection is available.",
        ],
        AcknowledgmentType.AVAILABILITY: [
            "Let me check the available slots for you.",
            "Sure! Let me see what's available.",
            "Perfect! Let me find available times.",
            "Absolutely! Let me check our availability.",
        ],
        AcknowledgmentType.PRICING: [
            "Of course! Let me give you the pricing details.",
            "Sure! Here's the pricing information.",
            "Absolutely! Let me share our pricing.",
            "Perfect! Here are our rates.",
        ],
        AcknowledgmentType.GENERAL: [
            "I understand. Let me help you with that.",
            "Sure! I can assist with that.",
            "Absolutely! I'll help you.",
            "Of course! Let me help.",
        ],
        AcknowledgmentType.CLARIFICATION: [
            "I'm sorry, I didn't quite catch that. Let me clarify.",
            "Could you help me understand better?",
            "I want to make sure I understand correctly.",
            "Let me make sure I understand what you need.",
        ],
        AcknowledgmentType.ERROR: [
            "I apologize for the confusion. Let me try again.",
            "I'm having a moment. Could you rephrase that?",
            "Let me process that differently.",
            "Let me start fresh with that.",
        ],
    }
    
    # Acknowledgments in Hindi
    ACKNOWLEDGMENTS_HI = {
        AcknowledgmentType.BOOKING: [
            "बहुत अच्छा! मैं आपके अपॉइंटमेंट में मदद करूंगा।",
            "शानदार! आपकी बुकिंग में मेरी सहायता लें।",
            "बढ़िया! मैं आपको शेड्यूल करने में मदद करूंगा।",
            "शानदार! अपॉइंटमेंट के लिए मैं यहां हूं।",
        ],
        AcknowledgmentType.TEST_INQUIRY: [
            "बिल्कुल! मैं विस्तार से बताता हूं।",
            "हां! यहाँ सभी जानकारी है।",
            "निश्चित! मैं इस टेस्ट के बारे में समझाता हूं।",
            "बिल्कुल! आपको सभी विवरण दूंगा।",
        ],
        AcknowledgmentType.HEALTH_CHECKUP: [
            "शानदार! आपके लिए सही पैकेज खोजता हूं।",
            "बहुत अच्छा! मेरे पास कुछ शानदार विकल्प हैं।",
            "बढ़िया! मैं सही पैकेज सुझाता हूं।",
            "शानदार! कुछ उत्तम पैकेज मेरे पास हैं।",
        ],
        AcknowledgmentType.PREPARATION: [
            "अच्छा सवाल! यह रही तैयारी की जानकारी।",
            "बिल्कुल! सभी विवरण मैं बताता हूं।",
            "बढ़िया! आपको सब कुछ समझाता हूं।",
            "निश्चित! तैयारी के स्टेप्स बताता हूं।",
        ],
        AcknowledgmentType.HOME_COLLECTION: [
            "बहुत अच्छा! होम कलेक्शन के बारे में बताता हूं।",
            "शानदार! हाँ, होम कलेक्शन मिलता है।",
            "बढ़िया! होम कलेक्शन के लिए मदद करूंगा।",
            "निश्चित! होम कलेक्शन उपलब्ध है।",
        ],
        AcknowledgmentType.AVAILABILITY: [
            "आपके लिए उपलब्ध स्लॉट देखता हूं।",
            "चलिए, क्या उपलब्ध है देखते हैं।",
            "शानदार! उपलब्ध समय खोजता हूं।",
            "बिल्कुल! उपलब्धता चेक करता हूं।",
        ],
        AcknowledgmentType.PRICING: [
            "बिल्कुल! कीमत की जानकारी देता हूं।",
            "चलिए, मूल्य विवरण बताता हूं।",
            "शानदार! हमारी कीमतें बताता हूं।",
            "बढ़िया! दरें यहाँ हैं।",
        ],
        AcknowledgmentType.GENERAL: [
            "मैं समझता हूं। आपकी मदद करता हूं।",
            "चलिए, इसमें मदद करता हूं।",
            "बिल्कुल! मैं यहां हूं।",
            "निश्चित! मदद करूंगा।",
        ],
        AcknowledgmentType.CLARIFICATION: [
            "क्षमा करें, समझ में नहीं आया। और बताइए।",
            "क्या आप और विस्तार से समझा सकते हैं?",
            "मैं सुनिश्चित करना चाहता हूं कि मैं सही समझ रहा हूं।",
            "मुझे समझाइए कि आपको क्या चाहिए।",
        ],
        AcknowledgmentType.ERROR: [
            "क्षमा करें, कुछ समस्या हुई। फिर से कोशिश करता हूं।",
            "मुझे एक पल का मुद्दा है। फिर से बताइए?",
            "मैं इसे अलग तरीके से समझता हूं।",
            "शुरुआत से फिर से करते हैं।",
        ],
    }
    
    # Acknowledgments in Bengali
    ACKNOWLEDGMENTS_BN = {
        AcknowledgmentType.BOOKING: [
            "দুর্দান্ত! আমি আপনার অ্যাপয়েন্টমেন্টে সাহায্য করব।",
            "নিখুঁত! আপনার বুকিংয়ে আমার সহায়তা নিন।",
            "চমৎকার! আমি আপনাকে সময়সূচী করতে সাহায্য করব।",
            "দুর্দান্ত! অ্যাপয়েন্টমেন্টের জন্য আমি এখানে।",
        ],
        AcknowledgmentType.TEST_INQUIRY: [
            "নিশ্চিত! আমি বিস্তারিত বলব।",
            "হ্যাঁ! এখানে সমস্ত তথ্য রয়েছে।",
            "অবশ্যই! আমি এই পরীক্ষা সম্পর্কে ব্যাখ্যা করি।",
            "নিশ্চিত! আপনাকে সমস্ত বিবরণ দেব।",
        ],
        AcknowledgmentType.HEALTH_CHECKUP: [
            "দুর্দান্ত! আপনার জন্য সঠিক প্যাকেজ খুঁজে বের করি।",
            "চমৎকার! আমার কাছে কিছু দুর্দান্ত বিকল্প রয়েছে।",
            "নিখুঁত! আমি সঠিক প্যাকেজ সুপারিশ করি।",
            "দুর্দান্ত! আমার কাছে কিছু চমৎকার প্যাকেজ রয়েছে।",
        ],
        AcknowledgmentType.PREPARATION: [
            "ভালো প্রশ্ন! এখানে প্রস্তুতির তথ্য রয়েছে।",
            "নিশ্চিত! সমস্ত বিবরণ আমি বলব।",
            "চমৎকার! আমি সবকিছু ব্যাখ্যা করি।",
            "অবশ্যই! প্রস্তুতির ধাপগুলি বলি।",
        ],
        AcknowledgmentType.HOME_COLLECTION: [
            "চমৎকার! হোম কালেকশন সম্পর্কে বলব।",
            "দুর্দান্ত! হ্যাঁ, হোম কালেকশন পাওয়া যায়।",
            "নিখুঁত! হোম কালেকশনে সাহায্য করব।",
            "নিশ্চিত! হোম কালেকশন উপলব্ধ।",
        ],
        AcknowledgmentType.AVAILABILITY: [
            "আপনার জন্য উপলব্ধ সময় দেখি।",
            "চলুন, কী উপলব্ধ তা দেখি।",
            "দুর্দান্ত! উপলব্ধ সময় খুঁজি।",
            "নিশ্চিত! উপলব্ধতা পরীক্ষা করি।",
        ],
        AcknowledgmentType.PRICING: [
            "নিশ্চিত! মূল্যের তথ্য দেব।",
            "চলুন, মূল্য বিবরণ বলি।",
            "দুর্দান্ত! আমাদের মূল্য বলব।",
            "চমৎকার! এখানে হার রয়েছে।",
        ],
        AcknowledgmentType.GENERAL: [
            "আমি বুঝি। আপনাকে সাহায্য করব।",
            "চলুন, এতে সাহায্য করি।",
            "নিশ্চিত! আমি এখানে আছি।",
            "অবশ্যই! সাহায্য করব।",
        ],
        AcknowledgmentType.CLARIFICATION: [
            "ক্ষমা করুন, বুঝতে পারিনি। আরও বলুন।",
            "আপনি আরও বিস্তারিত ব্যাখ্যা করতে পারেন?",
            "আমি নিশ্চিত করতে চাই যে আমি সঠিকভাবে বুঝছি।",
            "আমাকে বলুন আপনার কী প্রয়োজন।",
        ],
        AcknowledgmentType.ERROR: [
            "ক্ষমা করুন, কিছু সমস্যা হয়েছে। আবার চেষ্টা করি।",
            "আমার একটি মুহূর্তের সমস্যা আছে। আবার বলুন?",
            "আমি এটি ভিন্নভাবে বুঝি।",
            "শুরু থেকে আবার করি।",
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
