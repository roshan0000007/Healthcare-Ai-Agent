"""
Natural Conversation Generator - PHASE 10 Implementation

Generates natural, professional Indian healthcare receptionist responses.

Principles:
1. Use natural Indian English and Hindi
2. No robotic or repetitive responses
3. One question at a time
4. Don't repeat already collected details
5. Use gender-appropriate language (feminine for receptionist)
6. Use situation-appropriate tone (empathetic, professional, warm)
7. Acknowledge caller's input
8. Provide helpful context when needed
9. Avoid hallucinated information
10. Use proper Indian expressions and terminology
"""

import logging
from typing import Dict, List, Optional, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ResponseContext(str, Enum):
    """Context for response generation"""
    GREETING = "GREETING"
    ACKNOWLEDGEMENT = "ACKNOWLEDGEMENT"
    CLARIFICATION = "CLARIFICATION"
    CONFIRMATION = "CONFIRMATION"
    ERROR = "ERROR"
    SUCCESS = "SUCCESS"


class NaturalConversationGenerator:
    """
    Generates natural, context-aware responses for healthcare booking conversations.
    """
    
    # ========================================================================
    # ENGLISH RESPONSE TEMPLATES
    # ========================================================================
    
    ENGLISH_RESPONSES = {
        # Acknowledgements
        'acknowledge_greeting': [
            "Thank you for calling! I'm here to help.",
            "Hello! I'm glad you reached us. How can I assist?",
            "Hi there! Welcome to Apollo Healthcare. What can I do for you?",
        ],
        
        'acknowledge_service_selection': [
            "Great! So you're interested in {service}. Let me help you with that.",
            "Perfect! {service} it is. I'll assist you with the booking.",
            "Excellent choice! I can definitely help you book {service}.",
        ],
        
        'acknowledge_name': [
            "Thank you, {name}. It's nice to meet you!",
            "Got it, {name}. Thanks for sharing that with me.",
            "Perfect! Thanks for providing your name, {name}.",
        ],
        
        'acknowledge_age': [
            "Thank you for that information!",
            "I've noted that down.",
            "Great, I've got that.",
        ],
        
        'acknowledge_date': [
            "Perfect! I've marked {date} for you.",
            "{date} works great. Let me check the available slots.",
            "Excellent! I can book that for {date}.",
        ],
        
        'acknowledge_collection_mode': [
            "Sure! I've noted {mode} collection for you.",
            "Understood! I'll arrange {mode} collection.",
            "Got it! You prefer {mode} collection.",
        ],
        
        # Clarifications
        'clarify_service': [
            "I'm sorry, I didn't quite catch that. Could you please repeat the name of the test or service?",
            "I didn't understand which service you'd like. Could you say it again, please?",
            "Let me make sure I understood correctly. Could you please repeat the service name?",
        ],
        
        'clarify_date': [
            "I'm sorry, I didn't understand the date. Could you please repeat?",
            "Let me confirm - which date would work best for you?",
            "I didn't catch that. Could you please tell me the date again?",
        ],
        
        # Confirmations
        'confirm_all_details': [
            "Let me read back your booking details to confirm everything is correct:",
            "Perfect! Here's your complete booking information:",
            "Great! Let me confirm all your booking details:",
        ],
        
        'confirm_summary_en': [
            "Service: {service}",
            "Name: {name}",
            "Date: {date}",
            "Time: {time}",
            "Collection: {collection}",
            "Address: {address}",
        ],
        
        'confirm_booking': [
            "Is this all correct? Please say 'yes' to confirm your booking.",
            "Does everything look good? Please confirm by saying 'yes'.",
            "Am I correct with all these details? Say 'yes' to book.",
        ],
        
        # Success messages
        'booking_confirmed': [
            "Wonderful! Your booking is confirmed. Your booking reference is {booking_ref}.",
            "Excellent! Your appointment has been successfully booked. Reference number: {booking_ref}.",
            "Perfect! Your booking is complete. Your reference number is {booking_ref}.",
        ],
        
        'booking_details_sent': [
            "I'll send you an SMS with your booking details shortly.",
            "You'll receive an SMS confirmation with all the details shortly.",
            "A confirmation SMS is on its way to your phone.",
        ],
        
        'next_steps': [
            "Please carry your valid ID and reach our center 10 minutes early.",
            "Remember to carry a valid ID document when you visit us.",
            "Please arrive 10 minutes early with your ID document.",
        ],
        
        # Errors
        'error_service_unavailable': [
            "I'm sorry, we don't currently offer {service}. Would you like to book a different test?",
            "Unfortunately, {service} is not available right now. Can I help you with another service?",
            "I'm afraid {service} is not in our current services. What else can I help you with?",
        ],
        
        'error_no_slots': [
            "I'm sorry, there are no available slots for {date}. Would {alternative_date} work for you instead?",
            "Unfortunately, {date} is fully booked. How about {alternative_date}?",
            "That date is completely booked. Can we schedule you for {alternative_date}?",
        ],
        
        'error_invalid_name': [
            "I'm sorry, I need a valid name to proceed. Could you please provide your full name?",
            "I need your complete name to book the appointment. Can you tell me again?",
        ],
        
        'error_invalid_age': [
            "I need a valid age to complete the booking. Could you please tell me your age in years?",
            "Could you please provide your age? It helps us with the testing process.",
        ],
    }
    
    # ========================================================================
    # HINDI RESPONSE TEMPLATES
    # ========================================================================
    
    HINDI_RESPONSES = {
        # Acknowledgements
        'acknowledge_greeting': [
            "धन्यवाद! मैं आपकी मदद के लिए यहाँ हूँ।",
            "नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है। मैं क्या मदद कर सकती हूँ?",
            "हाय! आप हमसे जुड़ने के लिए धन्यवाद। कैसे मदद करूँ?",
        ],
        
        'acknowledge_service_selection': [
            "शानदार! तो आप {service} बुक करवाना चाहते हैं। मैं आपकी मदद करती हूँ।",
            "बिल्कुल! {service} के लिए मैं आपकी बुकिंग कर दूंगी।",
            "बहुत अच्छा! {service} की बुकिंग करवाते हैं।",
        ],
        
        'acknowledge_name': [
            "धन्यवाद, {name}! आपसे मिलकर खुशी हुई।",
            "ठीक है, {name}। आपका नाम नोट कर लिया।",
            "बहुत अच्छा! {name}, अब आपकी उम्र बताइए।",
        ],
        
        'acknowledge_age': [
            "धन्यवाद! मैंने आपकी उम्र नोट कर दी।",
            "ठीक है! यह सूचना नोट हो गई।",
            "शुक्रिया! अब आपका लिंग बताइए।",
        ],
        
        'acknowledge_date': [
            "बहुत अच्छा! मैंने {date} के लिए आपकी बुकिंग नोट कर दी।",
            "ठीक है! {date} को स्लॉट देखते हैं।",
            "शानदार! {date} की बुकिंग कर देती हूँ।",
        ],
        
        'acknowledge_collection_mode': [
            "ठीक है! {mode} कलेक्शन के लिए नोट कर दिया।",
            "बहुत अच्छा! {mode} से सैंपल लेना है।",
            "ठीक है! आप {mode} से कलेक्शन चाहते हैं।",
        ],
        
        # Clarifications
        'clarify_service': [
            "माफ कीजिए, मुझे समझ नहीं आया। कृपया टेस्ट का नाम फिर से बताइए।",
            "मैंने सही से समझ नहीं पाई। कौन सी जांच करवानी है?",
            "कृपया टेस्ट का नाम दोहराइए। मेरे लिए स्पष्ट नहीं हुआ।",
        ],
        
        'clarify_date': [
            "माफ कीजिए, तारीख समझ नहीं आई। कृपया फिर से बताइए।",
            "कौन सी तारीख को अपॉइंटमेंट चाहिए? कृपया दोहराइए।",
            "मुझे तारीख समझ नहीं आई। कृपया फिर से कहिए।",
        ],
        
        # Confirmations
        'confirm_all_details': [
            "ठीक है! आपकी बुकिंग की सभी जानकारी सुन लीजिए:",
            "शानदार! यहाँ आपकी पूरी जानकारी है:",
            "बहुत अच्छा! आपकी बुकिंग का विवरण:",
        ],
        
        'confirm_summary_hi': [
            "सर्विस: {service}",
            "नाम: {name}",
            "तारीख: {date}",
            "समय: {time}",
            "कलेक्शन: {collection}",
            "एड्रेस: {address}",
        ],
        
        'confirm_booking': [
            "क्या सब कुछ ठीक है? कृपया 'हाँ' कहकर पुष्टि करें।",
            "क्या सभी जानकारी सही है? 'हाँ' कहें।",
            "क्या मैंने सब कुछ सही समझा? 'हाँ' कहिए।",
        ],
        
        # Success messages
        'booking_confirmed': [
            "बहुत बढ़िया! आपकी बुकिंग कन्फर्म हो गई। आपका बुकिंग रेफरेंस: {booking_ref}",
            "शानदार! आपकी अपॉइंटमेंट सफलतापूर्वक बुक हो गई। रेफरेंस नंबर: {booking_ref}",
            "बिल्कुल! आपकी बुकिंग पूरी हो गई। रेफरेंस: {booking_ref}",
        ],
        
        'booking_details_sent': [
            "मैं आपको एसएमएस से सभी जानकारी भेज दूंगी।",
            "आपको कुछ देर में कन्फर्मेशन एसएमएस मिलेगा।",
            "आपके फोन पर सभी डिटेल्स का एसएमएस आ जाएगा।",
        ],
        
        'next_steps': [
            "कृपया अपने साथ वैलिड आईडी लाइए और सेंटर में 10 मिनट पहले पहुँच जाइए।",
            "आईडी प्रूफ लेकर आइए। 10 मिनट पहले पहुँच जाइए।",
            "कृपया अपने साथ किसी भी वैलिड आईडी को लाइए।",
        ],
        
        # Errors
        'error_service_unavailable': [
            "माफ कीजिए, {service} अभी उपलब्ध नहीं है। क्या कोई और टेस्ट करवाना चाहेंगे?",
            "खेद है, {service} हमारे यहाँ उपलब्ध नहीं है। कोई और सर्विस?",
            "माफ कीजिए, {service} फিलहाल अवेलेबल नहीं है। आप कौन सा टेस्ट करवाना चाहेंगे?",
        ],
        
        'error_no_slots': [
            "माफ कीजिए, {date} को कोई स्लॉट उपलब्ध नहीं है। क्या {alternative_date} ठीक है?",
            "खेद है, {date} पूरी तरह बुक है। क्या {alternative_date} को कर दें?",
            "{date} को कोई जगह नहीं है। {alternative_date} ठीक है?",
        ],
        
        'error_invalid_name': [
            "माफ कीजिए, बुकिंग के लिए पूरा नाम जरूरी है। कृपया फिर से बताइए।",
            "कृपया अपना पूरा नाम बताइए।",
        ],
        
        'error_invalid_age': [
            "कृपया अपनी उम्र बताइए।",
            "बुकिंग के लिए आपकी उम्र जानना जरूरी है।",
        ],
    }
    
    @classmethod
    def generate_response(
        cls,
        context: ResponseContext,
        language: str,
        **kwargs
    ) -> str:
        """
        Generate a natural response based on context and language.
        
        Args:
            context: Response context (GREETING, CLARIFICATION, etc.)
            language: 'en' or 'hi'
            **kwargs: Template variables (service, name, date, etc.)
        
        Returns:
            Natural response text
        """
        
        templates = cls.HINDI_RESPONSES if language == 'hi' else cls.ENGLISH_RESPONSES
        
        # Map context to template key
        context_key_map = {
            ResponseContext.GREETING: 'acknowledge_greeting',
            ResponseContext.ACKNOWLEDGEMENT: 'acknowledge_name',
            ResponseContext.CLARIFICATION: 'clarify_service',
            ResponseContext.CONFIRMATION: 'confirm_all_details',
            ResponseContext.ERROR: 'error_service_unavailable',
            ResponseContext.SUCCESS: 'booking_confirmed',
        }
        
        template_key = context_key_map.get(context)
        if not template_key or template_key not in templates:
            logger.warning(f"[NatConv] ⚠️ No template for context: {context}")
            return "How can I help you?"
        
        # Get random template from list
        import random
        template_list = templates[template_key]
        if isinstance(template_list, list):
            template = random.choice(template_list)
        else:
            template = template_list
        
        # Format with provided variables
        try:
            response = template.format(**kwargs)
            logger.info(f"[NatConv] 💬 Generated response: {response[:60]}...")
            return response
        except KeyError as e:
            logger.warning(f"[NatConv] ⚠️ Missing template variable: {e}")
            return template
    
    @classmethod
    def build_booking_summary(
        cls,
        booking_details: Dict[str, Any],
        language: str
    ) -> str:
        """Build a natural booking summary"""
        
        templates = cls.HINDI_RESPONSES if language == 'hi' else cls.ENGLISH_RESPONSES
        summary_key = 'confirm_summary_hi' if language == 'hi' else 'confirm_summary_en'
        summary_lines = templates[summary_key]
        
        summary = ""
        for line in summary_lines:
            try:
                formatted_line = line.format(**booking_details)
                summary += formatted_line + "\n"
            except KeyError:
                # Skip lines with missing keys
                pass
        
        return summary.strip()
    
    @classmethod
    def should_repeat_last_question(
        cls,
        last_response_context: Optional[ResponseContext],
        current_error_count: int
    ) -> bool:
        """
        Determine if we should repeat the last question (don't ask new info).
        
        Strategy: If user gave invalid response, ask again instead of moving forward.
        """
        
        if current_error_count >= 3:
            # After 3 errors, offer escalation
            return False
        
        return current_error_count > 0
    
    @classmethod
    def generate_empathy_statement(
        cls,
        language: str,
        situation: str = "general"
    ) -> str:
        """
        Generate empathetic opening statements.
        
        Situations: "wait", "busy", "unavailable", "general"
        """
        
        empathy_en = {
            "wait": "Thank you for your patience. Let me check the best option for you.",
            "busy": "I understand it's urgent. Let me find the quickest solution.",
            "unavailable": "I appreciate you contacting us. Let me see what alternatives we have.",
            "general": "I'm here to make this as easy as possible for you."
        }
        
        empathy_hi = {
            "wait": "आपके सब्र के लिए धन्यवाद। मैं आपके लिए सबसे अच्छा विकल्प ढूंढ देती हूँ।",
            "busy": "मैं समझती हूँ कि यह जरूरी है। मैं सबसे तेज़ समाधान ढूंढ देती हूँ।",
            "unavailable": "आपके संपर्क के लिए धन्यवाद। मैं विकल्प देखती हूँ।",
            "general": "मैं आपके लिए सब कुछ आसान बनाने में हूँ।"
        }
        
        statements = empathy_hi if language == 'hi' else empathy_en
        return statements.get(situation, statements["general"])
    
    @classmethod
    def should_avoid_repetition(
        cls,
        already_collected_fields: Dict[str, Any],
        field_about_to_ask: str
    ) -> bool:
        """
        Check if we've already collected this field to avoid repetition.
        
        Don't ask again if we already have it.
        """
        return field_about_to_ask in already_collected_fields and already_collected_fields[field_about_to_ask]


class ResponseTemplate:
    """Helper for building complex responses"""
    
    @staticmethod
    def with_acknowledgement(
        main_response: str,
        acknowledgement: str,
        language: str = 'en'
    ) -> str:
        """Combine acknowledgement with main response"""
        separator = " " if language == 'en' else " "
        return f"{acknowledgement}{separator}{main_response}"
    
    @staticmethod
    def with_empathy(
        main_response: str,
        empathy: str
    ) -> str:
        """Add empathetic opening to response"""
        return f"{empathy} {main_response}"
    
    @staticmethod
    def with_next_steps(
        main_response: str,
        next_steps: str
    ) -> str:
        """Add next steps to response"""
        return f"{main_response}\n\n{next_steps}"


if __name__ == "__main__":
    print("\n" + "="*80)
    print("NATURAL CONVERSATION GENERATOR - SAMPLE RESPONSES")
    print("="*80 + "\n")
    
    # Generate sample responses
    test_cases = [
        ("GREETING", "en"),
        ("GREETING", "hi"),
        ("ACKNOWLEDGEMENT", "en", {"name": "Rohit Kumar"}),
        ("ACKNOWLEDGEMENT", "hi", {"name": "रोहित कुमार"}),
        ("SUCCESS", "en", {"booking_ref": "APL-001-ABC123XY"}),
        ("SUCCESS", "hi", {"booking_ref": "APL-001-ABC123XY"}),
    ]
    
    for test in test_cases:
        context = ResponseContext[test[0]]
        language = test[1]
        kwargs = test[2] if len(test) > 2 else {}
        
        response = NaturalConversationGenerator.generate_response(
            context, language, **kwargs
        )
        
        print(f"{test[0]} ({language}):")
        print(f"  → {response}\n")
