"""
Natural Speech Patterns for Female Conversational AI
Adds natural Hindi/Bengali conversational phrases to make responses sound human-like
Female-specific expressions: "sakti hu", "karti hu", "bata sakti hu", "kar sakti hu", etc.
"""

import logging
import random
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class NaturalSpeechPatterns:
    """Natural conversational patterns for different languages"""
    
    # English natural phrases (female conversational)
    ENGLISH_PHRASES = {
        "can_help": [
            "I can help you with that",
            "I'm able to help you",
            "I can definitely help",
            "I can assist you with that",
            "I'm able to assist",
        ],
        "let_me": [
            "Let me help you",
            "Let me find that for you",
            "Let me check that",
            "Let me look into that",
            "Let me get that information",
        ],
        "would_be": [
            "That would be great",
            "That would be perfect",
            "That would work well",
            "That would be helpful",
        ],
        "perfect": [
            "Perfect! I can help you",
            "Great! Let me assist you",
            "Wonderful! I'm here to help",
            "Excellent! I can do that",
        ],
    }
    
    # Hindi natural phrases (female conversational) 🔥 MAIN
    # 🔥 ALL PHRASES USE PROPER FEMALE GRAMMATICAL FORMS
    HINDI_PHRASES = {
        "can_help": [
            "मैं आपकी मदद कर सकती हूँ",           # Main aapki madad kar sakti hoon (I can help)
            "मैं आपको सहायता दे सकती हूँ",         # Main aapko sahayata de sakti hoon (I can assist)
            "मैं यह कर सकती हूँ",                 # Main yah kar sakti hoon (I can do this)
            "मैं आपके लिए कर सकती हूँ",           # Main aapke liye kar sakti hoon (I can do for you)
            "मैं आपकी सेवा कर सकती हूँ",           # Main aapki seva kar sakti hoon (I can serve you)
            "मैं आपकी समस्या हल कर सकती हूँ",      # Main aapki samasya hal kar sakti hoon
            "मैं आपको जवाब दे सकती हूँ",           # Main aapko jawab de sakti hoon
        ],
        "let_me": [
            "मैं आपको ढूंढ दूँ",                   # Main aapko dhundh doon (Let me find for you)
            "मैं यह जानकारी दे दूँ",              # Main yah jaankari de doon (Let me give info)
            "मैं चेक कर लूँ",                     # Main check kar loon (Let me check)
            "मैं देख लूँ",                       # Main dekh loon (Let me see)
            "मैं यह पता कर दूँ",                  # Main yah pata kar doon (Let me find out)
            "मैं आपको बता दूँ",                   # Main aapko bata doon (Let me tell you)
            "मैं सुन लूँ",                        # Main sun loon (Let me listen)
            "मैं समझ लूँ",                       # Main samjh loon (Let me understand)
        ],
        "would_be": [
            "यह बहुत अच्छा होगा",                # Yah bahut achcha hoga (That would be great)
            "यह परफेक्ट होगा",                   # Yah perfect hoga (That would be perfect)
            "यह काम करेगा",                      # Yah kaam karega (That would work)
            "यह ठीक होगा",                       # Yah theek hoga (That would be fine)
            "यह सही है",                        # Yah sahi hai (That's right)
        ],
        "perfect": [
            "बिल्कुल! मैं आपकी मदद कर सकती हूँ",  # Bilkul! Main aapki madad kar sakti hoon
            "शानदार! मैं आपके लिए यह कर सकती हूँ", # Shandar! Main aapke liye yah kar sakti hoon
            "बहुत अच्छा! मैं यह कर दूँ",           # Bahut achcha! Main yah kar doon
            "निश्चित है! मैं आपकी सेवा करूँ",       # Nischit hai! Main aapki seva karun
            "हाँ! मैं आपको बता दूँ",               # Haan! Main aapko bata doon
            "जरूर! मैं आपको मदद दे सकती हूँ",      # Zaroor! Main aapko madad de sakti hoon
        ],
        "telling_you": [
            "बता दूँ",                           # Bata doon
            "बता करती हूँ",                       # Bata karti hoon (am telling)
            "बताती हूँ",                         # Baati hoon (telling)
            "कह दूँ",                            # Kah doon
            "समझा दूँ",                         # Samjha doon
            "बता सकती हूँ",                       # Bata sakti hoon (can tell)
        ],
        "finding_you": [
            "ढूंढ दूँ",                           # Dhundh doon
            "खोज करती हूँ",                       # Khoj karti hoon (am searching)
            "चेक करती हूँ",                       # Check karti hoon (am checking)
            "देख लूँ",                           # Dekh loon
            "पता कर दूँ",                        # Pata kar doon
            "खोज सकती हूँ",                       # Khoj sakti hoon (can search)
        ],
        "giving_you": [
            "दे दूँ",                            # De doon
            "दे करती हूँ",                        # De karti hoon (am giving)
            "देती हूँ",                          # Deti hoon (giving)
            "प्रदान करूँ",                        # Pradan karun
            "दे सकती हूँ",                        # De sakti hoon (can give)
            "दिखा दूँ",                          # Dikha doon
        ],
        "booking_response": [
            "मैं आपके लिए बुकिंग कर दूँ",          # Main aapke liye booking kar doon
            "मैं यह अपॉइंटमेंट बुक कर सकती हूँ",   # Main yah appointment book kar sakti hoon
            "मैं आपकी स्लॉट सुरक्षित कर दूँ",       # Main aapki slot surakshit kar doon
            "मैं आपकी डेट बुक कर सकती हूँ",         # Main aapki date book kar sakti hoon
            "मैं कन्फर्मेशन दे दूँ",                # Main confirmation de doon
        ],
        "test_info": [
            "मैं आपको इस टेस्ट के बारे में बता दूँ", # Main aapko is test ke baare mein bata doon
            "मैं यह जानकारी आपको दे दूँ",           # Main yah jaankari aapko de doon
            "यह टेस्ट क्या है, मैं बता करती हूँ",    # Yah test kya hai, main bata karti hoon
            "मैं यह विस्तार से बता दूँ",            # Main yah vistar se bata doon
            "मैं आपको सभी जानकारी दे सकती हूँ",      # Main aapko sabhi jaankari de sakti hoon
        ],
        "package_info": [
            "हमारे पास यह पैकेज है, मैं बता दूँ",    # Hamare paas yah package hai, main bata doon
            "मैं आपको सही पैकेज दिखा दूँ",          # Main aapko sahi package dikha doon
            "कौन सा पैकेज चाहिए, मैं सुझा दूँ",      # Kaun sa package chahiye, main sujha doon
            "मैं आपको सभी पैकेज बता दूँ",           # Main aapko sabhi package bata doon
            "मैं सही विकल्प दिखा सकती हूँ",         # Main sahi vikalp dikha sakti hoon
        ],
    }
    
    # Bengali natural phrases (female conversational)
    BENGALI_PHRASES = {
        "can_help": [
            "আমি আপনাকে সাহায্য করতে পারি",         # Ami aapnake sahajyo karte pari
            "আমি এটি করতে পারি",                  # Ami eti korte pari
            "আমি সেবা দিতে পারি",                 # Ami seva dite pari
        ],
        "let_me": [
            "আমি খুঁজে বের করি",                  # Ami khuje ber kori
            "আমি বলি",                           # Ami boli
            "আমি দেখি",                          # Ami dekhi
            "আমি চেক করি",                       # Ami check kori
        ],
        "would_be": [
            "এটি ভালো হবে",                     # Eti valo hobe
            "এটি নিখুঁত হবে",                    # Eti nikhut hobe
            "এটি কাজ করবে",                     # Eti kaj korbe
        ],
        "perfect": [
            "নিখুঁত! আমি সাহায্য করতে পারি",      # Nikhut! Ami sahajyo korte pari
            "দুর্দান্ত! আমি এটি করি",              # Durdant! Ami eti kori
            "চমৎকার! আমি করতে পারি",             # Chomtkar! Ami korte pari
        ],
    }
    
    @staticmethod
    def get_conversational_intro(language: str, response_type: str = "general") -> str:
        """
        Get natural female conversational intro phrase
        
        Args:
            language: Language code (en, hi, bn)
            response_type: Type of response (can_help, let_me, booking_response, etc.)
            
        Returns:
            Natural conversational phrase
        """
        try:
            if language.lower() == "hi":
                phrase_dict = NaturalSpeechPatterns.HINDI_PHRASES
            elif language.lower() == "bn":
                phrase_dict = NaturalSpeechPatterns.BENGALI_PHRASES
            else:  # Default English
                phrase_dict = NaturalSpeechPatterns.ENGLISH_PHRASES
            
            # Get phrases for this response type
            phrases = phrase_dict.get(response_type, phrase_dict.get("can_help"))
            
            # Select random phrase for variety
            selected_phrase = random.choice(phrases)
            
            logger.debug(f"[NaturalSpeech] 🎤 Selected phrase ({language}/{response_type}): {selected_phrase}")
            return selected_phrase
            
        except Exception as e:
            logger.error(f"[NaturalSpeech] Error selecting phrase: {e}")
            return "Let me help you" if language != "hi" else "मैं आपकी मदद कर सकती हूँ"
    
    @staticmethod
    def enhance_response_with_natural_flow(
        response: str,
        language: str,
        response_type: str = "general",
        skip_for_greeting: bool = False
    ) -> str:
        """
        🔥 NEW: Enhance response with natural female conversational flow
        
        🔥 PHASE 3 FIX: Skip enhancement for greetings to preserve natural greeting tone
        
        Takes clinical response and adds natural speech patterns
        
        Args:
            response: Original response text
            language: Language code
            response_type: Type of response (booking, test_info, etc.)
            skip_for_greeting: If True, skip enhancement for greetings (PHASE 3 FIX)
            
        Returns:
            Enhanced response with natural flow (or unchanged if greeting)
        """
        try:
            # 🔥 PHASE 3 FIX: If this is a greeting response, skip modification
            if skip_for_greeting and response_type in ["greeting", "acknowledgement"]:
                logger.info(f"[NaturalSpeech] 🎉 Skipping enhancement for {response_type} - preserving original")
                return response
            
            # Get natural intro phrase
            intro = NaturalSpeechPatterns.get_conversational_intro(language, response_type)
            
            # Combine intro with response for natural flow
            enhanced = f"{intro}. {response}"
            
            logger.info(f"[NaturalSpeech] ✅ Response enhanced with natural flow")
            logger.debug(f"[NaturalSpeech]    Original: {response[:60]}...")
            logger.debug(f"[NaturalSpeech]    Enhanced: {enhanced[:60]}...")
            
            return enhanced
            
        except Exception as e:
            logger.error(f"[NaturalSpeech] Error enhancing response: {e}")
            return response
    
    @staticmethod
    def add_natural_connectors(text: str, language: str, skip_for_greeting: bool = False) -> str:
        """
        Add natural connecting words to make response flow better
        
        🔥 PHASE 3 FIX: Skip for greetings to preserve natural tone
        
        Hindi examples:
        - "तो" (so) → "तो आप..." (So you...)
        - "देखिए" (see) → "देखिए, हमारे पास..." (See, we have...)
        - "अब" (now) → "अब आप..." (Now you...)
        - "बस" (just) → "बस आप..." (Just you...)
        
        Args:
            text: Response text
            language: Language code
            skip_for_greeting: If True, skip connector addition for greetings (PHASE 3 FIX)
            
        Returns:
            Text with natural connectors (or unchanged if greeting)
        """
        try:
            # 🔥 PHASE 3 FIX: Skip if this is a greeting/acknowledgement
            if skip_for_greeting:
                logger.info(f"[NaturalSpeech] 🎉 Skipping connectors for greeting - preserving natural tone")
                return text
            
            if language.lower() == "hi":
                # Hindi connectors
                connectors = {
                    # Starting phrases
                    "हमारे पास": "देखिए, हमारे पास",           # देखिए = see
                    "आप": "तो आप",                           # तो = so
                    "यह": "अब यह",                           # अब = now
                    "आपको": "बस आपको",                      # बस = just
                    "मैं": "मैं तो",                          # Double emphasis
                    "हम": "हम तो",
                }
                
                for original, enhanced in connectors.items():
                    if text.startswith(original):
                        text = text.replace(original, enhanced, 1)
                        logger.debug(f"[NaturalSpeech] Added connector: '{original}' → '{enhanced}'")
                        break
            
            elif language.lower() == "bn":
                # Bengali connectors
                connectors = {
                    "আমাদের": "দেখুন, আমাদের",
                    "আপনি": "তাহলে আপনি",
                    "এটি": "এখন এটি",
                }
                
                for original, enhanced in connectors.items():
                    if text.startswith(original):
                        text = text.replace(original, enhanced, 1)
                        break
            
            return text
            
        except Exception as e:
            logger.error(f"[NaturalSpeech] Error adding connectors: {e}")
            return text
    
    @staticmethod
    def make_female_conversational(response: str, language: str, skip_for_greeting: bool = False) -> str:
        """
        🔥 MAIN: Convert clinical response to natural female conversational style
        
        🔥 PHASE 3 FIX: Skip modification for greetings/acknowledgements to preserve natural tone
        
        Process:
        1. If greeting/acknowledgement, return unchanged (PHASE 3 FIX)
        2. Identify response type (booking, test_info, etc.)
        3. Add natural intro phrase
        4. Add natural connectors
        5. Adjust tone for female conversational
        
        Args:
            response: Original response
            language: Language code
            skip_for_greeting: If True, skip processing for greetings (PHASE 3 FIX)
            
        Returns:
            Natural conversational response (or unchanged if greeting)
        """
        try:
            # 🔥 PHASE 3 FIX: Detect if this is a greeting/acknowledgement response
            greeting_keywords = ["welcome", "hello", "hi", "greeting", "thanks", "thank you", "acknowledged"]
            hindi_greeting_keywords = ["नमस्ते", "स्वागत", "धन्यवाद", "समझ"]
            bengali_greeting_keywords = ["স্বাগতম", "ধন্যবাদ", "নমস্কার"]
            
            is_greeting_response = (
                skip_for_greeting and (
                    any(kw in response.lower() for kw in greeting_keywords) or
                    any(kw in response for kw in hindi_greeting_keywords + bengali_greeting_keywords)
                )
            )
            
            if is_greeting_response:
                logger.info(f"[NaturalSpeech] 🎉 Greeting/acknowledgement detected - skipping processing to preserve natural tone")
                return response
            
            # 🔥 NEW FIX: Convert masculine Hindi forms to feminine (consistency for female voice)
            if language.lower() == "hi":
                response = convert_masculine_to_feminine_hindi(response)
                logger.info(f"[NaturalSpeech] 🎀 Applied feminine Hindi form conversion")
            
            # Detect response type from content
            response_type = "general"
            
            if any(word in response.lower() for word in ["book", "appointment", "slot", "confirm"]):
                response_type = "booking_response"
            elif any(word in response.lower() for word in ["test", "scan", "xray", "blood"]):
                response_type = "test_info"
            elif any(word in response.lower() for word in ["package", "checkup", "wellness"]):
                response_type = "package_info"
            elif any(word in response.lower() for word in ["find", "check", "search"]):
                response_type = "finding_you"
            elif any(word in response.lower() for word in ["tell", "explain", "describe"]):
                response_type = "telling_you"
            
            # Enhance with natural flow
            enhanced = NaturalSpeechPatterns.enhance_response_with_natural_flow(
                response, 
                language, 
                response_type,
                skip_for_greeting=skip_for_greeting
            )
            
            # Add natural connectors
            enhanced = NaturalSpeechPatterns.add_natural_connectors(
                enhanced, 
                language,
                skip_for_greeting=skip_for_greeting
            )
            
            logger.info(f"[NaturalSpeech] ✅ Response converted to natural female conversational style")
            logger.info(f"[NaturalSpeech]    Type: {response_type}, Language: {language}")
            if language.lower() == "hi":
                logger.info(f"[NaturalSpeech]    Gender: FEMALE (all Hindi feminine forms applied)")
            
            return enhanced
            
        except Exception as e:
            logger.error(f"[NaturalSpeech] Error making response conversational: {e}")
            return response


# Examples of transformations

"""
ENGLISH EXAMPLE:
================
Before (Clinical): 
"We have CT scan available for 2500 rupees. The booking is confirmed."

After (Natural Female):
"I can help you with that. We have CT scan available for 2500 rupees. 
 The booking is confirmed for you."

HINDI EXAMPLE:
==============
Before (Clinical):
"हमारे पास सीटी स्कैन है। ₹2500 में उपलब्ध है। बुकिंग की जा सकती है।"

After (Natural Female):
"मैं आपके लिए बुकिंग कर दूँ। हमारे पास सीटी स्कैन है। ₹2500 में उपलब्ध है। 
 तो आपकी बुकिंग कन्फर्म हो गई।"

Translation:
"I can do the booking for you. We have CT scan. Available for ₹2500.
 So your booking is confirmed."

BENGALI EXAMPLE:
================
Before (Clinical):
"আমাদের কাছে CT স্কেন আছে। ৳২৫০০ এ পাওয়া যাবে।"

After (Natural Female):
"আমি আপনাকে সাহায্য করতে পারি। আমাদের কাছে CT স্কেন আছে। 
 ৳২৫০০ এ পাওয়া যাবে।"

Translation:
"I can help you. We have CT scan. Available for ৳2500."
"""


def get_natural_speech_patterns() -> NaturalSpeechPatterns:
    """Get singleton instance"""
    return NaturalSpeechPatterns()


# 🔥 NEW FUNCTION: Convert masculine Hindi to feminine forms
def convert_masculine_to_feminine_hindi(text: str) -> str:
    """
    Convert masculine Hindi verb forms to feminine equivalents
    This ensures consistent female voice even if LLM generates masculine forms
    
    Example conversions:
    - करता हूँ → करती हूँ (I do - masculine → feminine)
    - देता हूँ → देती हूँ (I give - masculine → feminine)
    - बताता हूँ → बताती हूँ (I tell - masculine → feminine)
    - कर सकता हूँ → कर सकती हूँ (I can do - masculine → feminine)
    
    Args:
        text: Hindi text potentially containing masculine forms
        
    Returns:
        Text with feminine forms
    """
    try:
        # Masculine to Feminine conversions (Hindi verbs)
        masculine_to_feminine = {
            # Present continuous: -ता हूँ → -ती हूँ
            "करता हूँ": "करती हूँ",
            "देता हूँ": "देती हूँ",
            "बताता हूँ": "बताती हूँ",
            "लेता हूँ": "लेती हूँ",
            "बैठता हूँ": "बैठती हूँ",
            "जाता हूँ": "जाती हूँ",
            "आता हूँ": "आती हूँ",
            "खाता हूँ": "खाती हूँ",
            "पीता हूँ": "पीती हूँ",
            "सोता हूँ": "सोती हूँ",
            "चलता हूँ": "चलती हूँ",
            "समझता हूँ": "समझती हूँ",
            "सुनता हूँ": "सुनती हूँ",
            "देखता हूँ": "देखती हूँ",
            "खोजता हूँ": "खोजती हूँ",
            "चेक करता हूँ": "चेक करती हूँ",
            "लगता हूँ": "लगती हूँ",
            "लिखता हूँ": "लिखती हूँ",
            "पढ़ता हूँ": "पढ़ती हूँ",
            "करता हु": "करती हु",
            "देता हु": "देती हु",
            "बताता हु": "बताती हु",
            
            # Ability forms: कर सकता हूँ → कर सकती हूँ
            "कर सकता हूँ": "कर सकती हूँ",
            "दे सकता हूँ": "दे सकती हूँ",
            "बता सकता हूँ": "बता सकती हूँ",
            "समझ सकता हूँ": "समझ सकती हूँ",
            "सुन सकता हूँ": "सुन सकती हूँ",
            "देख सकता हूँ": "देख सकती हूँ",
            "खोज सकता हूँ": "खोज सकती हूँ",
            "लिख सकता हूँ": "लिख सकती हूँ",
            "पढ़ सकता हूँ": "पढ़ सकती हूँ",
            "कर सकता हु": "कर सकती हु",
            "दे सकता हु": "दे सकती हु",
            "बता सकता हु": "बता सकती हु",
        }
        
        # Apply replacements (case-sensitive for Hindi)
        for masculine, feminine in masculine_to_feminine.items():
            text = text.replace(masculine, feminine)
        
        return text
        
    except Exception as e:
        logger.error(f"[NaturalSpeech] Error converting to feminine Hindi: {e}")
        return text
