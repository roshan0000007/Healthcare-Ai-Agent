"""
Language Detection Service - Automatically detects and locks caller's language preference

Flow:
1. DTMF-based selection (priority) - caller presses language key
2. Auto-detection from first utterance - analyze caller's first text
3. Language locking - after 2 consistent inputs in same language, lock the language
4. Language switching - allow explicit switches (e.g., "switch to Hindi")
"""

import logging
from typing import Optional, Tuple
from enum import Enum

logger = logging.getLogger(__name__)


class Language(str, Enum):
    """Supported languages"""
    ENGLISH = "en"
    HINDI = "hi"
    BENGALI = "bn"


class LanguageDetectionResult:
    """Result of language detection"""
    
    def __init__(self, language: str, confidence: float = 0.0, detection_method: str = ""):
        self.language = language
        self.confidence = confidence  # 0-1 scale
        self.detection_method = detection_method  # 'dtmf', 'semantic', 'pattern', 'keyword'
    
    def __repr__(self):
        return f"<LanguageDetectionResult language={self.language} confidence={self.confidence:.2f} method={self.detection_method}>"


class LanguageDetectionService:
    """
    Detects and manages caller language preference
    
    Features:
    - DTMF-based language selection (highest priority)
    - Semantic analysis of first utterance
    - Pattern matching for common phrases in each language
    - Automatic language locking after consistency check
    - Explicit language switch detection
    """
    
    # Hindi indicators - common patterns, keywords, scripts
    HINDI_PATTERNS = {
        'keywords': [
            'नमस्ते', 'धन्यवाद', 'कृपया', 'आपका', 'मेरा', 'हाँ', 'नहीं',
            'कल', 'आज', 'परसों', 'तारीख', 'समय', 'टेस्ट', 'खून', 'अपॉइंटमेंट',
            'बुकिंग', 'संग्रह', 'घर', 'केंद्र', 'दोपहर', 'सुबह', 'शाम',
            'खाना', 'पानी', 'दवाई', 'डॉक्टर', 'रोगी', 'स्वास्थ्य', 'चेकअप'
        ],
        'script': 'devanagari',  # Devanagari script detection
        'common_phrases': [
            'मुझे बुक करना है',
            'टेस्ट बुक करना चाहता हूँ',
            'मेरा नाम है',
            'मेरा नंबर है',
            'कृपया बताइए',
            'धन्यवाद',
            'ठीक है',
        ],
        'romanized': [
            'namaste', 'shukriya', 'haan', 'nahi', 'kal', 'aaj', 'parso',
            'booking', 'test', 'appointment', 'sangrah', 'ghar', 'kendra'
        ]
    }
    
    # Bengali indicators
    BENGALI_PATTERNS = {
        'keywords': [
            'স্বাগতম', 'ধন্যবাদ', 'দয়া', 'আপনার', 'আমার', 'হ্যাঁ', 'না',
            'আগামীকাল', 'আজ', 'সময়', 'পরীক্ষা', 'রক্ত', 'নিয়োগ',
            'বুকিং', 'সংগ্রহ', 'বাড়ি', 'কেন্দ্র', 'সকাল', 'বিকেল',
            'খাবার', 'পানি', 'ওষুধ', 'ডাক্তার', 'রোগী', 'স্বাস্থ্য'
        ],
        'script': 'bengali',
        'common_phrases': [
            'আমি বুক করতে চাই',
            'পরীক্ষা বুক করতে চাই',
            'আমার নাম',
            'আমার নম্বর',
            'দয়া করে বলুন',
            'ধন্যবাদ',
            'ঠিক আছে',
        ],
        'romanized': [
            'swagotom', 'shukriya', 'hae', 'na', 'kal', 'aaj', 'somoy',
            'pariksha', 'booking', 'appointment', 'sangrah', 'bari', 'kendro'
        ]
    }
    
    # English indicators
    ENGLISH_PATTERNS = {
        'keywords': [
            'hello', 'thank', 'please', 'your', 'my', 'yes', 'no',
            'book', 'test', 'appointment', 'collection', 'home', 'center',
            'morning', 'afternoon', 'evening', 'today', 'tomorrow',
            'blood', 'sample', 'doctor', 'patient', 'health', 'checkup',
            'name', 'number', 'date', 'time', 'fasting', 'report'
        ],
        'common_phrases': [
            'i want to book',
            'i need to book',
            'my name is',
            'my mobile number is',
            'please help me',
            'thank you',
            'yes', 'no', 'okay'
        ]
    }
    
    # Language switch detection patterns
    LANGUAGE_SWITCH_PATTERNS = {
        'to_hindi': [
            'hindi में', 'hindi me', 'हिंदी में', 'हिंदी मे',
            'switch to hindi', 'बदल दो हिंदी में', 'हिंदी में बोल',
            'hinglish'
        ],
        'to_bengali': [
            'bengali में', 'bengali te', 'বাঙ্গালিতে', 'বাঙালিতে',
            'switch to bengali', 'বাংলায় বলুন', 'বাংলায় কথা বল'
        ],
        'to_english': [
            'english में', 'english me', 'इंग्लिश में', 'ইংরেজিতে',
            'switch to english', 'speak in english', 'english में बोल'
        ]
    }
    
    @staticmethod
    def detect_from_dtmf(dtmf_input: str) -> Optional[LanguageDetectionResult]:
        """
        Detect language from DTMF (Dual-Tone Multi-Frequency) input
        
        DTMF codes:
        1 = English
        2 = Hindi
        3 = Bengali
        
        Args:
            dtmf_input: DTMF digit pressed
        
        Returns:
            LanguageDetectionResult or None if invalid
        """
        try:
            dtmf_to_lang = {
                '1': Language.ENGLISH,
                '2': Language.HINDI,
                '3': Language.BENGALI,
            }
            
            if dtmf_input in dtmf_to_lang:
                lang = dtmf_to_lang[dtmf_input]
                logger.info(f"[LangDetection] 🔘 DTMF language selected: {lang} (key: {dtmf_input})")
                return LanguageDetectionResult(
                    language=lang,
                    confidence=1.0,  # DTMF is 100% confident
                    detection_method='dtmf'
                )
            
            logger.warning(f"[LangDetection] ⚠️ Invalid DTMF input: {dtmf_input}")
            return None
        
        except Exception as e:
            logger.error(f"[LangDetection] ❌ Error in DTMF detection: {e}")
            return None
    
    @staticmethod
    def detect_from_text(text: str) -> LanguageDetectionResult:
        """
        Detect language from caller's text using pattern matching and keyword analysis
        
        Args:
            text: Caller's transcribed text
        
        Returns:
            LanguageDetectionResult with detected language and confidence
        """
        try:
            if not text or len(text.strip()) == 0:
                logger.warning("[LangDetection] ⚠️ Empty text, cannot detect language")
                return LanguageDetectionResult(
                    language=Language.ENGLISH,
                    confidence=0.0,
                    detection_method='default'
                )
            
            text_lower = text.lower().strip()
            
            # Calculate scores for each language
            scores = {
                Language.ENGLISH: 0.0,
                Language.HINDI: 0.0,
                Language.BENGALI: 0.0,
            }
            
            # 1. Keyword matching
            for keyword in LanguageDetectionService.HINDI_PATTERNS['keywords']:
                if keyword in text:
                    scores[Language.HINDI] += 1.0
            
            for keyword in LanguageDetectionService.HINDI_PATTERNS['romanized']:
                if keyword in text_lower:
                    scores[Language.HINDI] += 0.5  # Lower weight for romanized
            
            for keyword in LanguageDetectionService.BENGALI_PATTERNS['keywords']:
                if keyword in text:
                    scores[Language.BENGALI] += 1.0
            
            for keyword in LanguageDetectionService.BENGALI_PATTERNS['romanized']:
                if keyword in text_lower:
                    scores[Language.BENGALI] += 0.5
            
            for keyword in LanguageDetectionService.ENGLISH_PATTERNS['keywords']:
                if keyword in text_lower:
                    scores[Language.ENGLISH] += 0.3  # Lower weight for English (more generic)
            
            # 2. Script detection
            if LanguageDetectionService._has_devanagari(text):
                scores[Language.HINDI] += 2.0
            
            if LanguageDetectionService._has_bengali_script(text):
                scores[Language.BENGALI] += 2.0
            
            # 3. Common phrase matching
            for phrase in LanguageDetectionService.HINDI_PATTERNS['common_phrases']:
                if phrase in text:
                    scores[Language.HINDI] += 2.0
            
            for phrase in LanguageDetectionService.ENGLISH_PATTERNS['common_phrases']:
                if phrase in text_lower:
                    scores[Language.ENGLISH] += 1.0
            
            # 4. Character analysis for English
            english_chars = sum(1 for c in text if ord(c) < 128 and c.isalpha())
            total_chars = sum(1 for c in text if c.isalpha())
            
            if total_chars > 0:
                english_ratio = english_chars / total_chars
                if english_ratio > 0.9:
                    scores[Language.ENGLISH] += 1.0  # Likely English
            
            # Determine winner
            detected_lang = max(scores, key=scores.get)
            max_score = scores[detected_lang]
            
            # Calculate confidence (normalized)
            total_score = sum(scores.values())
            if total_score > 0:
                confidence = max_score / total_score
            else:
                confidence = 0.0
            
            logger.info(f"[LangDetection] 📊 Text analysis: '{text[:50]}...'")
            logger.info(f"[LangDetection]    ├─ Scores: EN={scores[Language.ENGLISH]:.1f}, HI={scores[Language.HINDI]:.1f}, BN={scores[Language.BENGALI]:.1f}")
            logger.info(f"[LangDetection]    └─ Detected: {detected_lang} (confidence: {confidence:.2f})")
            
            return LanguageDetectionResult(
                language=detected_lang,
                confidence=confidence,
                detection_method='semantic'
            )
        
        except Exception as e:
            logger.error(f"[LangDetection] ❌ Error detecting language: {e}")
            return LanguageDetectionResult(
                language=Language.ENGLISH,
                confidence=0.0,
                detection_method='error'
            )
    
    @staticmethod
    def detect_language_switch(text: str) -> Optional[str]:
        """
        Detect if caller is explicitly switching languages
        
        Args:
            text: Caller's text
        
        Returns:
            Language code if switching detected, None otherwise
        """
        try:
            text_lower = text.lower()
            
            for switch_text in LanguageDetectionService.LANGUAGE_SWITCH_PATTERNS['to_hindi']:
                if switch_text in text_lower:
                    logger.info(f"[LangDetection] 🔄 Language switch detected: → Hindi (pattern: '{switch_text}')")
                    return Language.HINDI
            
            for switch_text in LanguageDetectionService.LANGUAGE_SWITCH_PATTERNS['to_bengali']:
                if switch_text in text_lower:
                    logger.info(f"[LangDetection] 🔄 Language switch detected: → Bengali (pattern: '{switch_text}')")
                    return Language.BENGALI
            
            for switch_text in LanguageDetectionService.LANGUAGE_SWITCH_PATTERNS['to_english']:
                if switch_text in text_lower:
                    logger.info(f"[LangDetection] 🔄 Language switch detected: → English (pattern: '{switch_text}')")
                    return Language.ENGLISH
            
            return None
        
        except Exception as e:
            logger.error(f"[LangDetection] ❌ Error detecting language switch: {e}")
            return None
    
    @staticmethod
    def update_language_preference(session, detected_lang: str, confidence: float) -> str:
        """
        Update session's language preference using locking mechanism
        
        Rules:
        1. If DTMF-locked: ignore detection (always use DTMF language)
        2. If not locked: use detection if confidence > 0.7
        3. After 2 consistent detections: lock the language
        
        Args:
            session: CallSession instance
            detected_lang: Detected language code
            confidence: Detection confidence (0-1)
        
        Returns:
            Final language to use for this turn
        """
        try:
            # 1. Check if already DTMF-locked
            if session.language_locked:
                logger.info(f"[LangDetection] 🔒 Language DTMF-locked: {session.language_locked}")
                session.preferred_language = session.language_locked
                return session.language_locked
            
            # 2. Check explicit language switch request
            switch_lang = LanguageDetectionService.detect_language_switch("")  # Can be enhanced
            if switch_lang:
                logger.info(f"[LangDetection] 🔄 Language switch applied: {session.preferred_language} → {switch_lang}")
                session.preferred_language = switch_lang
                session.language_detected = switch_lang
                session.language_detection_confidence = 1.0
                session.language_detection_turns = 1
                return switch_lang
            
            # 3. Update detection tracking
            if not session.language_detected:
                # First detection
                session.language_detected = detected_lang
                session.language_detection_confidence = confidence
                session.language_detection_turns = 1
                session.preferred_language = detected_lang if confidence > 0.5 else Language.ENGLISH
                
                logger.info(f"[LangDetection] 🎯 First detection: {detected_lang} (conf: {confidence:.2f})")
            
            elif session.language_detected == detected_lang:
                # Consistent detection
                session.language_detection_turns += 1
                session.language_detection_confidence = max(session.language_detection_confidence, confidence)
                
                # Lock after 2 consistent detections
                if session.language_detection_turns >= 2 and session.language_detection_confidence > 0.6:
                    session.language_locked = detected_lang
                    logger.info(f"[LangDetection] 🔒 Language LOCKED after {session.language_detection_turns} turns: {detected_lang}")
                
                session.preferred_language = detected_lang
            
            else:
                # Conflicting detection - keep current if confidence is low
                if confidence > 0.8:
                    logger.info(f"[LangDetection] 🔄 Language changed: {session.language_detected} → {detected_lang}")
                    session.language_detected = detected_lang
                    session.language_detection_turns = 1
                    session.language_detection_confidence = confidence
                    session.preferred_language = detected_lang
                else:
                    logger.info(f"[LangDetection] ⚠️ Conflicting detection (low confidence), keeping: {session.preferred_language}")
            
            return session.preferred_language or Language.ENGLISH
        
        except Exception as e:
            logger.error(f"[LangDetection] ❌ Error updating language preference: {e}")
            return session.preferred_language or Language.ENGLISH
    
    @staticmethod
    def _has_devanagari(text: str) -> bool:
        """Check if text contains Devanagari script (Hindi)"""
        devanagari_range = range(0x0900, 0x097F)
        return any(ord(c) in devanagari_range for c in text)
    
    @staticmethod
    def _has_bengali_script(text: str) -> bool:
        """Check if text contains Bengali script"""
        bengali_range = range(0x0980, 0x09FF)
        return any(ord(c) in bengali_range for c in text)


def get_language_detection_service() -> LanguageDetectionService:
    """Get singleton instance"""
    return LanguageDetectionService()
