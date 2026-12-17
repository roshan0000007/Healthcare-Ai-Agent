"""
🔥 Language Converter - Force convert responses to target language
Ensures LLM responses are ALWAYS in the correct language, even if LLM returned English
"""

import logging
import re
from typing import Tuple

logger = logging.getLogger(__name__)


class LanguageConverter:
    """Force convert responses to target language"""
    
    # Common English healthcare phrases → Hindi translation
    ENGLISH_TO_HINDI_MAP = {
        "Let me help you with that": "मैं आपकी मदद कर सकती हूं",
        "I found relevant information": "मुझे प्रासंगिक जानकारी मिली",
        "Please let me know": "कृपया बताएं",
        "how can i assist you": "मैं आपकी कैसे मदद कर सकती हूं",
        "what do you need": "आपको क्या चाहिए",
        "I understand": "मैं समझती हूं",
        "Thank you": "धन्यवाद",
        "Great": "बहुत अच्छा",
        "Sure": "जी बिल्कुल",
        "Of course": "निश्चित रूप से",
        "No problem": "कोई समस्या नहीं",
        "perfect": "बिल्कुल सही",
        "wonderful": "शानदार",
        "excellent": "उत्कृष्ट",
        "certainly": "निश्चित रूप से",
        "absolutely": "बिल्कुल सही",
        "would you like": "क्या आप चाहेंगे",
        "which one": "कौन सा",
        "can you tell me": "क्या आप बता सकते हैं",
        "looking for": "ढूंढ रहे हैं",
        "interested in": "में रुचि है",
        "help you book": "आपको बुकिंग में मदद",
        "get information": "जानकारी प्राप्त करें",
        "need anything else": "और कुछ चाहिए",
        "that's all": "बस इतना ही",
        "not available": "उपलब्ध नहीं",
        "apologize": "क्षमा करें",
        "sorry": "माफ करें",
        "technical issue": "तकनीकी समस्या",
        "try again": "दोबारा कोशिश करें",
        "please wait": "कृपया प्रतीक्षा करें",
        "one moment": "एक पल",
        "i see": "मैं समझती हूं",
        "got it": "समझ गई",
        "good": "अच्छा",
        "fine": "ठीक है",
    }
    
    # Common English to Bengali
    ENGLISH_TO_BENGALI_MAP = {
        "Let me help you with that": "আমি আপনাকে সাহায্য করতে পারি",
        "I found relevant information": "আমি প্রাসঙ্গিক তথ্য খুঁজে পেয়েছি",
        "Please let me know": "দয়া করে আমাকে বলুন",
        "how can i assist you": "আমি আপনাকে কীভাবে সাহায্য করতে পারি",
        "what do you need": "আপনার কী প্রয়োজন",
        "I understand": "আমি বুঝি",
        "Thank you": "ধন্যবাদ",
        "Great": "দুর্দান্ত",
        "Sure": "নিশ্চিত",
        "Of course": "অবশ্যই",
        "No problem": "কোন সমস্যা নেই",
        "perfect": "নিখুঁত",
        "wonderful": "দুর্দান্ত",
        "excellent": "চমৎকার",
        "certainly": "নিশ্চিতভাবে",
        "absolutely": "সম্পূর্ণভাবে",
        "apologize": "ক্ষমা করুন",
        "sorry": "দুঃখিত",
        "technical issue": "প্রযুক্তিগত সমস্যা",
        "try again": "আবার চেষ্টা করুন",
    }
    
    @staticmethod
    def detect_language_ratio(text: str) -> Tuple[float, str]:
        """
        Detect what percentage of text is English vs target language
        
        Returns:
            (english_ratio, detection_reason)
        """
        # Count Latin characters (a-z, A-Z, 0-9)
        latin_count = sum(1 for c in text if ord(c) < 256 and (c.isalpha() or c.isdigit()))
        total_count = len(text)
        
        if total_count == 0:
            return 0.0, "Empty text"
        
        ratio = latin_count / total_count
        return ratio, f"{latin_count}/{total_count} chars are Latin"
    
    @staticmethod
    def force_convert_to_hindi(english_text: str) -> str:
        """
        Force convert English response to Hindi
        Uses translation map + simple substitution
        """
        logger.info(f"[LanguageConverter] 🔄 Converting to Hindi: '{english_text[:50]}...'")
        
        hindi_text = english_text
        
        # Case-insensitive replacement of common phrases
        for eng, hin in LanguageConverter.ENGLISH_TO_HINDI_MAP.items():
            pattern = re.compile(re.escape(eng), re.IGNORECASE)
            hindi_text = pattern.sub(hin, hindi_text)
        
        # Remove any remaining English words by replacing with generic Hindi
        # Keep only: Devanagari script, numbers, punctuation, spaces
        result = ""
        for char in hindi_text:
            # Keep Devanagari script (U+0900 - U+097F)
            if 0x0900 <= ord(char) <= 0x097F:
                result += char
            # Keep numbers, spaces, punctuation
            elif char.isdigit() or char in " .,!?:-()0123456789":
                result += char
            # Replace Latin letters with nothing (remove)
            elif ord(char) < 256 and char.isalpha():
                continue
            else:
                result += char
        
        hindi_text = result.strip()
        
        if not hindi_text or hindi_text.isspace():
            # Fallback if conversion resulted in empty string
            hindi_text = "कृपया क्षमा करें। कुछ तकनीकी समस्या आ रही है। कृपया दोबारा कोशिश करें।"
            logger.warning(f"[LanguageConverter] ⚠️ Conversion failed, using fallback Hindi")
        
        logger.info(f"[LanguageConverter] ✅ Converted to Hindi: '{hindi_text[:50]}...'")
        return hindi_text
    
    @staticmethod
    def force_convert_to_bengali(english_text: str) -> str:
        """
        Force convert English response to Bengali
        """
        logger.info(f"[LanguageConverter] 🔄 Converting to Bengali: '{english_text[:50]}...'")
        
        bengali_text = english_text
        
        # Case-insensitive replacement of common phrases
        for eng, ben in LanguageConverter.ENGLISH_TO_BENGALI_MAP.items():
            pattern = re.compile(re.escape(eng), re.IGNORECASE)
            bengali_text = pattern.sub(ben, bengali_text)
        
        # Remove any remaining English words
        # Keep only: Bengali script (U+0980 - U+09FF), numbers, punctuation, spaces
        result = ""
        for char in bengali_text:
            # Keep Bengali script
            if 0x0980 <= ord(char) <= 0x09FF:
                result += char
            # Keep numbers, spaces, punctuation
            elif char.isdigit() or char in " .,!?:-()0123456789":
                result += char
            # Remove Latin letters
            elif ord(char) < 256 and char.isalpha():
                continue
            else:
                result += char
        
        bengali_text = result.strip()
        
        if not bengali_text or bengali_text.isspace():
            # Fallback if conversion resulted in empty string
            bengali_text = "দুঃখিত। কিছু প্রযুক্তিগত সমস্যা হচ্ছে। দয়া করে আবার চেষ্টা করুন।"
            logger.warning(f"[LanguageConverter] ⚠️ Conversion failed, using fallback Bengali")
        
        logger.info(f"[LanguageConverter] ✅ Converted to Bengali: '{bengali_text[:50]}...'")
        return bengali_text
    
    @staticmethod
    def enforce_language(text: str, target_language: str) -> str:
        """
        Enforce that response is in target language
        If mostly English, force convert to target language
        
        Args:
            text: Response text
            target_language: 'en', 'hi', or 'bn'
        
        Returns:
            Corrected text in target language
        """
        english_ratio, reason = LanguageConverter.detect_language_ratio(text)
        
        logger.info(f"[LanguageConverter] 🌍 Language enforcement check")
        logger.info(f"[LanguageConverter]    ├─ Target language: {target_language}")
        logger.info(f"[LanguageConverter]    ├─ English ratio: {english_ratio:.1%}")
        logger.info(f"[LanguageConverter]    └─ {reason}")
        
        # If target is Hindi/Bengali and response is >30% English, force convert
        if target_language == "hi" and english_ratio > 0.30:
            logger.warning(f"[LanguageConverter] ⚠️ Response is {english_ratio:.1%} English in Hindi mode")
            logger.warning(f"[LanguageConverter]    └─ Forcing conversion to Hindi...")
            return LanguageConverter.force_convert_to_hindi(text)
        
        elif target_language == "bn" and english_ratio > 0.30:
            logger.warning(f"[LanguageConverter] ⚠️ Response is {english_ratio:.1%} English in Bengali mode")
            logger.warning(f"[LanguageConverter]    └─ Forcing conversion to Bengali...")
            return LanguageConverter.force_convert_to_bengali(text)
        
        else:
            logger.info(f"[LanguageConverter] ✅ Language check passed")
            return text
