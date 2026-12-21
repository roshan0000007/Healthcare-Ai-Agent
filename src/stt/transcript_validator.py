"""
Transcript Validator - FIX 4
Filters bad transcripts and handles retry logic before LLM processing.

Rejects:
1. Utterances < 600ms of actual speech (too short, likely background noise)
2. Transcripts with no meaningful tokens (single words like "Sorry", "Potato")
3. Low confidence transcripts without valid keywords

Implements retry logic:
- Ask for repetition (once per turn, in session language)
- After 2 consecutive rejections, pass to LLM with low_confidence flag
"""

import logging
import re
from typing import Tuple, Optional, Dict, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class TranscriptValidationResult:
    """Result of transcript validation"""
    is_valid: bool                      # True if transcript passes validation
    reason: str                         # Why accepted or rejected
    rejection_type: Optional[str]       # Type of rejection: 'too_short', 'no_tokens', 'low_confidence'
    should_retry: bool                  # True if should ask caller to repeat
    should_pass_to_llm: bool           # True if should pass despite validation failure
    low_confidence_flag: bool           # True if should mark as low confidence for LLM


class TranscriptValidator:
    """
    Validates transcripts and manages retry logic.
    
    Per-call state tracking:
    - consecutive_rejections: Counter for rejections in this turn
    - rejection_reasons: History of why rejected
    - last_transcript: Last attempted transcript
    """
    
    # Minimum speech duration in milliseconds
    # FIX: Reduced from 600ms to 300ms to accept single-word responses
    # 600ms was rejecting 2-3 second responses that had pauses (VAD counted only 400ms of actual speech)
    # 300ms catches: "Yes", "No", names, etc. while still filtering noise
    MIN_SPEECH_DURATION_MS = 300  # Reduced from 600
    
    # Keywords that indicate valid speech (from catalog/FAQ)
    VALID_SPEECH_KEYWORDS = {
        'en': [
            'test', 'blood', 'appointment', 'book', 'package', 'health',
            'check', 'doctor', 'clinic', 'usg', 'scan', 'xray', 'report',
            'cost', 'price', 'fee', 'timing', 'time', 'date', 'available',
            'collection', 'home', 'center', 'fasting', 'prepare', 'ready'
        ],
        'hi': [
            'टेस्ट', 'खून', 'अपॉइंटमेंट', 'बुक', 'पैकेज', 'स्वास्थ्य',
            'चेक', 'डॉक्टर', 'क्लिनिक', 'सोनोग्राफी', 'स्कैन', 'एक्सरे',
            'रिपोर्ट', 'कीमत', 'खर्च', 'समय', 'तारीख', 'उपलब्ध',
            'कलेक्शन', 'घर', 'सेंटर', 'खाली', 'तैयार', 'करना'
        ],
        'bn': [
            'পরীক্ষা', 'রক্ত', 'অ্যাপয়েন্টমেন্ট', 'বুক', 'প্যাকেজ', 'স্বাস্থ্য',
            'চেক', 'ডাক্তার', 'ক্লিনিক', 'সোনোগ্রাফি', 'স্ক্যান', 'এক্স-রে',
            'রিপোর্ট', 'খরচ', 'সময়', 'তারিখ', 'উপলব্ধ',
            'সংগ্রহ', 'বাড়ি', 'কেন্দ্র', 'ফাস্টিং', 'প্রস্তুত'
        ]
    }
    
    # Single-word utterances that are likely noise/artifacts
    NOISE_ARTIFACTS = {
        'en': ['sorry', 'yes', 'no', 'ok', 'okay', 'hello', 'hi', 'hey', 'what', 'huh', 'pardon'],
        'hi': ['हाँ', 'नहीं', 'ठीक', 'क्या', 'सुनो', 'क्षमा', 'नमस्ते'],
        'bn': ['হ্যাঁ', 'না', 'ঠিক', 'কি', 'শোন', 'ক্ষমা', 'নমস্কার']
    }
    
    def __init__(self):
        """Initialize validator with state tracking"""
        self.consecutive_rejections = 0
        self.rejection_reasons: List[str] = []
        self.last_transcript = ""
        
        logger.info("[ConvOrch] 🔍 Transcript validator initialized")
    
    def validate_transcript(
        self,
        transcript: str,
        stt_confidence: float,
        speech_duration_ms: float,
        language: str = 'en',
        conversation_history: Optional[List[Dict]] = None,
    ) -> TranscriptValidationResult:
        """
        Validate transcript and determine if it should be processed or rejected.
        
        Args:
            transcript: Transcribed text
            stt_confidence: STT confidence (0.0-1.0)
            speech_duration_ms: Duration of actual speech (not total utterance time)
            language: Language code (en, hi, bn)
            conversation_history: Previous turns in conversation
            
        Returns:
            TranscriptValidationResult with validation decision
        """
        logger.info(f"[ConvOrch] FILTER 📋 Validating transcript")
        logger.info(f"[ConvOrch] FILTER    ├─ Text: '{transcript[:60]}...'")
        logger.info(f"[ConvOrch] FILTER    ├─ Confidence: {stt_confidence:.2f}")
        logger.info(f"[ConvOrch] FILTER    ├─ Speech duration: {speech_duration_ms:.0f}ms")
        logger.info(f"[ConvOrch] FILTER    └─ Consecutive rejections: {self.consecutive_rejections}")
        
        self.last_transcript = transcript
        
        # Check 1: Utterance too short
        if speech_duration_ms < self.MIN_SPEECH_DURATION_MS:
            reason = f"Speech duration {speech_duration_ms:.0f}ms < {self.MIN_SPEECH_DURATION_MS}ms"
            logger.warning(f"[ConvOrch] FILTER ❌ {reason}")
            
            self.consecutive_rejections += 1
            self.rejection_reasons.append('too_short')
            
            return TranscriptValidationResult(
                is_valid=False,
                reason=reason,
                rejection_type='too_short',
                should_retry=True,
                should_pass_to_llm=self.consecutive_rejections >= 2,
                low_confidence_flag=self.consecutive_rejections >= 2
            )
        
        # Check 2: Meaningful tokens
        tokens = self._extract_meaningful_tokens(transcript, language)
        
        if len(tokens) < 2:
            reason = f"No meaningful tokens (got {len(tokens)} token(s): {tokens})"
            logger.warning(f"[ConvOrch] FILTER ❌ {reason}")
            
            self.consecutive_rejections += 1
            self.rejection_reasons.append('no_meaningful_tokens')
            
            return TranscriptValidationResult(
                is_valid=False,
                reason=reason,
                rejection_type='no_meaningful_tokens',
                should_retry=True,
                should_pass_to_llm=self.consecutive_rejections >= 2,
                low_confidence_flag=self.consecutive_rejections >= 2
            )
        
        # Check 3: If confidence is low, check for keywords
        if stt_confidence < 0.7:
            has_valid_keyword = self._has_valid_keyword(transcript, language)
            
            if not has_valid_keyword:
                reason = f"Low confidence {stt_confidence:.2f} and no valid keywords found"
                logger.warning(f"[ConvOrch] FILTER ⚠️ {reason}")
                
                self.consecutive_rejections += 1
                self.rejection_reasons.append('low_confidence')
                
                return TranscriptValidationResult(
                    is_valid=False,
                    reason=reason,
                    rejection_type='low_confidence',
                    should_retry=True,
                    should_pass_to_llm=self.consecutive_rejections >= 2,
                    low_confidence_flag=self.consecutive_rejections >= 2
                )
        
        # Transcript passed all checks
        logger.info(f"[ConvOrch] FILTER ✅ Accepted: {len(tokens)} meaningful tokens")
        
        # Reset rejection counter on successful transcript
        self.consecutive_rejections = 0
        self.rejection_reasons.clear()
        
        return TranscriptValidationResult(
            is_valid=True,
            reason="Passed all validation checks",
            rejection_type=None,
            should_retry=False,
            should_pass_to_llm=True,
            low_confidence_flag=False
        )
    
    def _extract_meaningful_tokens(self, transcript: str, language: str) -> List[str]:
        """
        Extract meaningful tokens from transcript, filtering out noise.
        
        Args:
            transcript: Text to tokenize
            language: Language code
            
        Returns:
            List of meaningful tokens
        """
        # Remove punctuation and extra whitespace
        text = re.sub(r'[^\w\s]', '', transcript.lower())
        tokens = text.split()
        
        # Filter out noise artifacts and very short tokens
        noise_list = self.NOISE_ARTIFACTS.get(language, self.NOISE_ARTIFACTS['en'])
        meaningful = [
            t for t in tokens 
            if len(t) > 1 and t not in noise_list
        ]
        
        return meaningful
    
    def _has_valid_keyword(self, transcript: str, language: str) -> bool:
        """
        Check if transcript contains known valid keywords from catalog.
        
        Args:
            transcript: Text to check
            language: Language code
            
        Returns:
            True if any valid keyword found
        """
        keywords = self.VALID_SPEECH_KEYWORDS.get(language, self.VALID_SPEECH_KEYWORDS['en'])
        text_lower = transcript.lower()
        
        for keyword in keywords:
            if keyword.lower() in text_lower:
                logger.debug(f"[ConvOrch] FILTER    Found valid keyword: '{keyword}'")
                return True
        
        return False
    
    def get_repeat_prompt(self, language: str = 'en') -> str:
        """
        Get localized repeat prompt for rejected transcript.
        
        Args:
            language: Language code
            
        Returns:
            Prompt text for caller
        """
        prompts = {
            'en': "Sorry, could you please repeat that?",
            'hi': "क्षमा करें, क्या आप एक बार फिर से बोल सकते हैं?",
            'bn': "দুঃখিত, আপনি কি আর একবার বলবেন?"
        }
        
        return prompts.get(language, prompts['en'])
    
    def reset(self):
        """Reset state between utterances"""
        self.consecutive_rejections = 0
        self.rejection_reasons.clear()
        self.last_transcript = ""
        logger.debug(f"[ConvOrch] FILTER Reset: rejection counter zeroed")


class TranscriptFilterChain:
    """
    Chain of validators for comprehensive transcript filtering.
    Can be extended with additional validators.
    """
    
    def __init__(self):
        self.validator = TranscriptValidator()
    
    async def validate_before_llm(
        self,
        transcript: str,
        stt_confidence: float,
        speech_duration_ms: float,
        language: str = 'en',
        call_id: Optional[str] = None,
    ) -> Tuple[bool, str, bool]:
        """
        Validate transcript before sending to LLM.
        
        Args:
            transcript: Transcribed text
            stt_confidence: STT confidence
            speech_duration_ms: Duration of speech
            language: Language code
            call_id: Optional call ID for logging
            
        Returns:
            (should_send_to_llm, response_text, is_low_confidence)
            - should_send_to_llm: True if should proceed to LLM
            - response_text: Prompt to play (or empty string)
            - is_low_confidence: Flag for LLM
        """
        result = self.validator.validate_transcript(
            transcript=transcript,
            stt_confidence=stt_confidence,
            speech_duration_ms=speech_duration_ms,
            language=language
        )
        
        if result.is_valid:
            # Transcript is valid, send to LLM
            logger.info(f"[ConvOrch] FILTER ✅ Ready for LLM processing")
            return True, "", False
        
        if result.should_pass_to_llm:
            # Too many rejections, force through to LLM
            logger.warning(f"[ConvOrch] FILTER ⚠️ Forcing to LLM after {self.validator.consecutive_rejections} rejections")
            logger.warning(f"[ConvOrch] FILTER    Reasons: {', '.join(self.validator.rejection_reasons)}")
            return True, "", True
        
        if result.should_retry:
            # Ask for repetition
            repeat_prompt = self.validator.get_repeat_prompt(language)
            logger.info(f"[ConvOrch] FILTER 🔄 Asking for repetition: '{repeat_prompt}'")
            return False, repeat_prompt, False
        
        # Shouldn't reach here
        logger.error(f"[ConvOrch] FILTER ❌ Unexpected validation result")
        return False, self.validator.get_repeat_prompt(language), False
