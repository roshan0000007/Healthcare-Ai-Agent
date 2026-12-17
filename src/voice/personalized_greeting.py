"""
Personalized Greeting Generator
Generates personalized greetings with patient name when available
Supports multilingual greetings (English, Hindi, Bengali)

🔥 PHASE 3: Personalized Greeting Generation
- Generate greeting with patient name when patient found
- Generate generic greeting when patient not found
- Support multilingual templates (en/hi/bn)
- Ensure proper grammar and natural tone
- Use configured greeting templates from config
"""

import logging
from typing import Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class GreetingType(str, Enum):
    """Types of greetings"""
    PERSONALIZED = "personalized"  # With patient name
    GENERIC = "generic"            # Without patient name
    NEW_PATIENT = "new_patient"   # For new patient (not in database)


@dataclass
class PersonalizedGreetingConfig:
    """Configuration for personalized greetings by language"""
    
    # English greetings
    # 🔥 UPDATED: Apollo Clinic standard greeting with Sandeep Dosi
    EN_PERSONALIZED = "Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?"
    EN_GENERIC = "Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?"
    
    # Hindi greetings (Apollo Clinic standard)
    HI_PERSONALIZED = "अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?"
    HI_GENERIC = "अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?"
    
    # Bengali greetings (Apollo Clinic standard)
    BN_PERSONALIZED = "নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?"
    BN_GENERIC = "নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?"


class PersonalizedGreetingGenerator:
    """Generates personalized greetings based on patient info and language"""
    
    def __init__(self):
        """Initialize greeting generator"""
        self.config = PersonalizedGreetingConfig()
        logger.info(f"[PersonalizedGreeting] ✅ PersonalizedGreetingGenerator initialized")
    
    def generate_greeting(
        self,
        language: str = "en",
        patient_name: Optional[str] = None,
        patient_age: Optional[int] = None,
        patient_gender: Optional[str] = None,
        is_existing_patient: bool = False
    ) -> str:
        """
        Generate personalized greeting based on patient info and language
        
        Args:
            language: Language code ('en', 'hi', 'bn')
            patient_name: Patient's name (if known)
            patient_age: Patient's age (optional)
            patient_gender: Patient's gender (optional, unused for greeting)
            is_existing_patient: Whether patient is existing (found in database)
        
        Returns:
            Generated greeting text ready for TTS
        """
        try:
            # Normalize language
            lang = language.lower() if language else "en"
            if lang not in ["en", "hi", "bn"]:
                logger.warning(f"[PersonalizedGreeting] ⚠️  Unknown language: {language}, defaulting to English")
                lang = "en"
            
            # Determine greeting type
            if patient_name and is_existing_patient:
                greeting_type = GreetingType.PERSONALIZED
                greeting_text = self._get_personalized_greeting_template(lang, patient_name)
            else:
                greeting_type = GreetingType.GENERIC
                greeting_text = self._get_generic_greeting_template(lang)
            
            logger.info(f"[PersonalizedGreeting] ✅ Greeting generated")
            logger.info(f"[PersonalizedGreeting]    ├─ Type: {greeting_type.value}")
            logger.info(f"[PersonalizedGreeting]    ├─ Language: {lang}")
            logger.info(f"[PersonalizedGreeting]    ├─ Patient name: {patient_name or '(not provided)'}")
            logger.info(f"[PersonalizedGreeting]    └─ Text length: {len(greeting_text)} chars")
            
            return greeting_text
        
        except Exception as e:
            logger.error(f"[PersonalizedGreeting] ❌ Error generating greeting: {e}", exc_info=True)
            # Fallback to generic English greeting
            return self.config.EN_GENERIC
    
    def _get_personalized_greeting_template(self, language: str, patient_name: str) -> str:
        """Get personalized greeting template with patient name"""
        try:
            if language == "en":
                template = self.config.EN_PERSONALIZED
            elif language == "hi":
                template = self.config.HI_PERSONALIZED
            elif language == "bn":
                template = self.config.BN_PERSONALIZED
            else:
                template = self.config.EN_PERSONALIZED
            
            # Format template with patient name
            greeting = template.format(patient_name=patient_name)
            
            logger.debug(f"[PersonalizedGreeting] 🎯 Personalized greeting ({language}): {greeting[:80]}...")
            return greeting
        
        except Exception as e:
            logger.error(f"[PersonalizedGreeting] ❌ Error formatting personalized greeting: {e}")
            return self._get_generic_greeting_template(language)
    
    def _get_generic_greeting_template(self, language: str) -> str:
        """Get generic greeting template without patient name"""
        try:
            if language == "en":
                greeting = self.config.EN_GENERIC
            elif language == "hi":
                greeting = self.config.HI_GENERIC
            elif language == "bn":
                greeting = self.config.BN_GENERIC
            else:
                greeting = self.config.EN_GENERIC
            
            logger.debug(f"[PersonalizedGreeting] 🎯 Generic greeting ({language}): {greeting[:80]}...")
            return greeting
        
        except Exception as e:
            logger.error(f"[PersonalizedGreeting] ❌ Error getting generic greeting: {e}")
            return self.config.EN_GENERIC
    
    def get_post_greeting_prompt(self, language: str = "en") -> str:
        """
        Get post-greeting prompt to continue conversation
        
        This is played after the initial greeting to encourage caller input
        
        Args:
            language: Language code
        
        Returns:
            Post-greeting prompt text
        """
        prompts = {
            "en": "Please tell me what brings you today, or press 1 for information about our packages.",
            "hi": "कृपया बताइए कि आज आप किस लिए आए हैं, या पैकेज की जानकारी के लिए 1 दबाएँ।",
            "bn": "দয়া করে বলুন আজ আপনি কেন এসেছেন, অথবা আমাদের প্যাকেজ সম্পর্কে তথ্যের জন্য 1 টিপুন।"
        }
        
        lang = language.lower() if language in ["en", "hi", "bn"] else "en"
        return prompts.get(lang, prompts["en"])
    
    def get_listening_prompt(self, language: str = "en") -> str:
        """
        Get prompt to indicate system is listening
        
        Args:
            language: Language code
        
        Returns:
            Listening prompt text
        """
        prompts = {
            "en": "I'm listening. Please go ahead.",
            "hi": "मैं सुन रही हूँ। कृपया आगे बढ़ें।",
            "bn": "আমি শুনছি। দয়া করে এগিয়ে যান।"
        }
        
        lang = language.lower() if language in ["en", "hi", "bn"] else "en"
        return prompts.get(lang, prompts["en"])


# Global instance
_greeting_generator: Optional[PersonalizedGreetingGenerator] = None


def get_or_create_greeting_generator() -> PersonalizedGreetingGenerator:
    """Get or create global greeting generator instance"""
    global _greeting_generator
    if _greeting_generator is None:
        _greeting_generator = PersonalizedGreetingGenerator()
    return _greeting_generator


def generate_personalized_greeting(
    language: str = "en",
    patient_name: Optional[str] = None,
    patient_age: Optional[int] = None,
    is_existing_patient: bool = False
) -> str:
    """
    Convenience function to generate personalized greeting
    
    Args:
        language: Language code
        patient_name: Patient name (optional)
        patient_age: Patient age (optional)
        is_existing_patient: Whether patient is existing
    
    Returns:
        Generated greeting text
    """
    generator = get_or_create_greeting_generator()
    return generator.generate_greeting(
        language=language,
        patient_name=patient_name,
        patient_age=patient_age,
        is_existing_patient=is_existing_patient
    )
