"""
Aggressive Response Processor
Makes responses sound like a real, fast, natural healthcare agent
Removes filler, adds urgency, optimizes for natural speech flow
"""

import logging
import re
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class AggressiveResponseProcessor:
    """Process responses for aggressive, natural, fast delivery"""
    
    # Filler words and phrases to remove (make response snappy)
    FILLER_PATTERNS = {
        r'\bLet me\s+': '',                    # "Let me check" → "Checking"
        r'\bLet me\s+do': 'Doing',
        r'\bI can help you\s+with\s+': '',
        r'\bI am\s+able to\s+': '',
        r'\bI will\s+': '',
        r'\bYou can\s+': '',
        r'\bSo\s+': '',
        r'\bthen\s+': '',
        r'\bactually,?\s+': '',
        r'\bbasically,?\s+': '',
        r'\bjust\s+': '',
        r'\byou know,?\s+': '',
        r'\bumm?,?\s+': '',
        r'\bwell,?\s+': '',
        r'\bokay,?\s+': '',
        r'\bso,?\s+': '',
    }
    
    # Hindi filler patterns
    HINDI_FILLER_PATTERNS = {
        r'\bमैं आपको\s+': '',                   # Remove redundant "I you"
        r'\bमैं आपके लिए\s+': '',              # Shorten indirect pronouns
        r'\bआप\s+': '',                        # Remove redundant pronouns
        r'\bतो\s+': '',                        # Remove connecting "so"
        r'\bअब\s+': '',                        # Remove "now"
        r'\bबस\s+': '',                        # Remove "just"
        r'\bदेखिए,?\s+': '',                   # Remove "see"
    }
    
    # Response compression (make sentences shorter, punchier)
    COMPRESSION_PATTERNS = {
        # Long patterns → Short patterns
        'available': 'available',
        'would be great': 'great',
        'would work': 'works',
        'is perfect': 'perfect',
        'is excellent': 'excellent',
        'thank you for': 'thanks for',
        'can help you': 'help you',
        'let me get': 'getting',
        'do you want': 'want',
        'would you like': 'want',
    }
    
    # Aggressive tone markers (add urgency)
    AGGRESSIVE_MARKERS = {
        'available': 'available NOW',
        'ready': 'ready RIGHT NOW',
        'confirmed': 'CONFIRMED',
        'done': 'DONE',
        'perfect': 'PERFECT',
        'great': 'PERFECT',
    }
    
    # Response type to aggressive style (balanced for readability)
    RESPONSE_STYLES = {
        'booking_response': {
            'prefix': '',                          # No intro for speed
            'suffix': '',                          # Keep natural ending
            'compression': 0.8,                    # 80% kept (20% reduction)
            'aggressive_level': 'medium',          # Balanced aggression
        },
        'test_info': {
            'prefix': '',
            'suffix': '',
            'compression': 0.85,                   # 85% kept (15% reduction)
            'aggressive_level': 'medium',
        },
        'package_info': {
            'prefix': '',
            'suffix': '',
            'compression': 0.85,                   # Keep more for clarity
            'aggressive_level': 'low',
        },
        'finding_you': {
            'prefix': '',
            'suffix': '',
            'compression': 0.8,
            'aggressive_level': 'medium',
        },
        'telling_you': {
            'prefix': '',
            'suffix': '',
            'compression': 0.85,
            'aggressive_level': 'medium',
        },
    }
    
    @staticmethod
    def remove_filler_words(text: str, language: str = 'en') -> str:
        """Remove filler words to make response punchier
        
        Before: "Let me help you with that. I can check our availability..."
        After:  "Checking our availability..."
        
        Args:
            text: Response text
            language: Language (en, hi, bn)
            
        Returns:
            Cleaned text without fillers
        """
        try:
            original_length = len(text)
            
            # Choose filler patterns based on language
            fillers = AggressiveResponseProcessor.HINDI_FILLER_PATTERNS if language == 'hi' else AggressiveResponseProcessor.FILLER_PATTERNS
            
            # Remove fillers
            for pattern, replacement in fillers.items():
                text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
            
            # Clean up multiple spaces
            text = re.sub(r'\s+', ' ', text).strip()
            
            removed = original_length - len(text)
            logger.debug(f"[AggressiveResponse] 🗑️ Removed filler: {removed} chars ({100*removed/original_length:.1f}%)")
            
            return text
            
        except Exception as e:
            logger.error(f"[AggressiveResponse] Error removing fillers: {e}")
            return text
    
    @staticmethod
    def compress_response(text: str, compression_ratio: float = 0.75) -> str:
        """Compress response text by removing redundancy
        
        Before: "Blood test is available. The cost is 300 rupees. 
                 It will take 10 minutes."
        After:  "Blood test—₹300, 10 mins."
        
        Args:
            text: Response text
            compression_ratio: 0.0-1.0 (1.0 = no compression, 0.5 = 50% compression)
            
        Returns:
            Compressed text
        """
        try:
            if compression_ratio >= 1.0:
                return text
            
            # Don't compress too aggressively
            if compression_ratio < 0.5:
                compression_ratio = 0.5
            
            original_length = len(text)
            
            # Split into sentences
            sentences = re.split(r'[.!?]+', text)
            sentences = [s.strip() for s in sentences if s.strip()]
            
            if len(sentences) <= 1:
                return text
            
            # Keep main info, remove elaboration
            target_sentence_count = max(2, int(len(sentences) * compression_ratio))  # Keep at least 2 sentences
            
            # Prioritize sentences with key info
            importance_scores = []
            important_keywords = ['available', 'cost', 'time', 'confirm', 'book', 'slot', 'test', 'appointment', '₹', 'rupees', 'mins', 'minutes', 'hours']
            
            for i, sent in enumerate(sentences):
                score = sum(1 for kw in important_keywords if kw.lower() in sent.lower())
                importance_scores.append((i, score, sent))
            
            # Sort by importance and position
            importance_scores.sort(key=lambda x: (-x[1], x[0]))
            
            # Keep top sentences in original order
            kept_indices = sorted([x[0] for x in importance_scores[:target_sentence_count]])
            compressed = '. '.join([sentences[i] for i in kept_indices if i < len(sentences)])
            
            removed = original_length - len(compressed)
            logger.debug(f"[AggressiveResponse] 📉 Compressed: {removed} chars ({100*removed/original_length:.1f}%)")
            
            return f"{compressed}." if compressed and not compressed.endswith('.') else compressed
            
        except Exception as e:
            logger.error(f"[AggressiveResponse] Error compressing response: {e}")
            return text
    
    @staticmethod
    def add_aggressive_tone(text: str, aggressive_level: str = 'medium') -> str:
        """Add aggressive, confident tone to response
        
        Before: "Great! I can book it for you."
        After:  "PERFECT! Booking confirmed!"
        
        Args:
            text: Response text
            aggressive_level: 'low', 'medium', 'high'
            
        Returns:
            Text with aggressive tone
        """
        try:
            if aggressive_level == 'low':
                # Minimal changes
                markers = {kv[0]: kv[1] for kv in list(AggressiveResponseProcessor.AGGRESSIVE_MARKERS.items())[:2]}
            elif aggressive_level == 'high':
                # Full aggressive transformation
                markers = AggressiveResponseProcessor.AGGRESSIVE_MARKERS
            else:  # medium
                # Selective aggressive markers
                markers = {kv[0]: kv[1] for kv in list(AggressiveResponseProcessor.AGGRESSIVE_MARKERS.items())[:3]}
            
            # Apply aggressive markers
            for original, aggressive in markers.items():
                # Case-insensitive replacement
                pattern = r'\b' + re.escape(original) + r'\b'
                text = re.sub(pattern, aggressive, text, flags=re.IGNORECASE)
            
            logger.debug(f"[AggressiveResponse] 💪 Applied {aggressive_level} aggressive tone")
            return text
            
        except Exception as e:
            logger.error(f"[AggressiveResponse] Error adding aggressive tone: {e}")
            return text
    
    @staticmethod
    def create_ssml_fast_speech(text: str, language: str = 'en', rate: float = 1.3) -> str:
        """Create SSML markup for faster, more natural speech
        
        Args:
            text: Response text
            language: Language code (en, hi, bn)
            rate: Speaking rate (1.0 = normal, 1.3 = 30% faster)
            
        Returns:
            SSML-formatted text
        """
        try:
            # 🔥 SSML for fast, natural speech with emphasis
            lang_tag = 'en-US' if language == 'en' else 'hi-IN' if language == 'hi' else 'bn-IN'
            
            # Wrap with SSML speech tag
            ssml = f'<speak>\n'
            ssml += f'<amazon:domain name="conversational">\n'
            ssml += f'<prosody rate="{rate:.2f}" pitch="+15%">\n'
            
            # Split by important markers and add emphasis
            important_patterns = [
                (r'(available|confirmed|perfect|great|done)', r'<emphasis level="strong">\1</emphasis>'),
                (r'(₹\d+|[0-9]+)', r'<sub alias="\1">\1</sub>'),  # Read numbers clearly
            ]
            
            for pattern, replacement in important_patterns:
                text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
            
            ssml += text
            ssml += '\n</prosody>\n'
            ssml += '</amazon:domain>\n'
            ssml += '</speak>'
            
            logger.debug(f"[AggressiveResponse] 🎙️ Created SSML for fast speech (rate: {rate})")
            return ssml
            
        except Exception as e:
            logger.error(f"[AggressiveResponse] Error creating SSML: {e}")
            return text
    
    @staticmethod
    def make_response_aggressive(
        response: str,
        language: str = 'en',
        response_type: str = 'general',
        enable_ssml: bool = True,
        speaking_rate: float = 1.3,
        skip_aggressive_processing: bool = False,
        is_validation_error: bool = False
    ) -> tuple:
        """
        🔥 MAIN: Make response aggressive, fast, natural like real agent
        
        🔥 PHASE 11 FIX: Skip aggressive processing for validation errors
        🔥 PHASE 4 FIX: Skip aggressive processing for greetings/acknowledgements
        
        Process:
        1. If validation error, return unchanged with normal TTS params
        2. If greeting/acknowledgement, return unchanged with normal TTS params
        3. Remove filler words
        4. Compress redundancy
        5. Add aggressive tone
        6. Create SSML for fast delivery (for TTS only, not for display)
        
        Args:
            response: Original response
            language: Language code
            response_type: Type of response (booking, test, greeting, etc.)
            enable_ssml: Use SSML markup
            speaking_rate: Speech rate multiplier (1.3 = 30% faster)
            skip_aggressive_processing: If True, skip aggressive processing
            is_validation_error: If True, skip aggressive processing for validation errors
            
        Returns:
            (processed_response_text, tts_parameters)
            NOTE: processed_response_text is the CLEAN text (without SSML tags) for display
                  tts_parameters contains SSML info for TTS synthesis
        """
        try:
            original = response
            
            # 🔥 PHASE 11 FIX: Skip aggressive processing for validation errors
            if is_validation_error or "didn't quite catch" in response.lower():
                logger.info(f"[AggressiveResponse] 🎙️ Skipping aggressive for validation error")
                logger.info(f"[AggressiveResponse]    Response: {response}")
                
                tts_params = {
                    'speaking_rate': 1.0,                       # Normal speed for clarity
                    'pitch': 0.0,                               # Natural pitch
                    'volume': 1.0,                              # Normal volume
                    'enable_ssml': enable_ssml,
                    'language': language,
                    'response_type': response_type,
                    'compression_applied': False,
                    'validation_error_skipped': True,
                    'original_length': len(original),
                    'processed_length': len(response),
                    'ssml_text': response,
                }
                return response, tts_params
            
            # 🔥 PHASE 4 FIX: Skip aggressive processing for greetings/acknowledgements
            if skip_aggressive_processing or response_type in ['greeting', 'acknowledgement']:
                logger.info(f"[AggressiveResponse] 🎉 Skipping aggressive processing for {response_type}")
                logger.info(f"[AggressiveResponse]    Response preserved: {response[:60]}...")
                
                # Use normal, natural TTS params for greetings (NOT aggressive)
                tts_params = {
                    'speaking_rate': 1.0,                       # Normal speed for greeting (not 1.3x)
                    'pitch': 0.0 if language == 'en' else 0.0,  # Normal pitch (no boost)
                    'volume': 1.0,                              # Normal volume
                    'enable_ssml': enable_ssml,
                    'language': language,
                    'response_type': response_type,
                    'compression_applied': False,
                    'aggressive_processing_skipped': True,
                    'original_length': len(original),
                    'processed_length': len(response),
                    'ssml_text': response,  # For TTS, include SSML if needed
                }
                
                # 🔥 CRITICAL: Return clean text WITHOUT SSML tags for display/logging
                return response, tts_params
            
            # Step 1: Remove filler words
            response = AggressiveResponseProcessor.remove_filler_words(response, language)
            
            # Step 2: Compress response - only for genuinely long replies.
            # 🔥 FIX: compressing short (already concise, prompt-limited) replies dropped whole
            # sentences (e.g. 30% "reduction" removed the package price / follow-up question).
            style = AggressiveResponseProcessor.RESPONSE_STYLES.get(response_type, {})
            if len(response) > 280:
                compression = style.get('compression', 0.75)
                response = AggressiveResponseProcessor.compress_response(response, compression)
            
            # Step 3: (disabled) aggressive tone markers.
            # 🔥 FIX: rewriting "available" → "available NOW", "ready" → "ready RIGHT NOW",
            # "confirmed" → "CONFIRMED" made TTS stress odd words and lengthened the audio.
            
            # Step 4: Create SSML (store separately, don't mix with response text)
            if enable_ssml:
                ssml_response = AggressiveResponseProcessor.create_ssml_fast_speech(response, language, speaking_rate)
            else:
                ssml_response = response
            
            # TTS parameters for fast, natural delivery
            tts_params = {
                'speaking_rate': speaking_rate,              # 1.3-1.5 (faster than normal)
                'pitch': 0.1 if language == 'en' else 0.15,  # Slightly higher (more energetic)
                'volume': 1.2,                               # Louder (confident)
                'enable_ssml': enable_ssml,
                'language': language,
                'response_type': response_type,
                'compression_applied': True,
                'original_length': len(original),
                'processed_length': len(response),
                'ssml_text': ssml_response,  # Store SSML for TTS synthesis only
            }
            
            # Log transformation
            reduction = 100 * (len(original) - len(response)) / max(1, len(original))
            logger.info(f"[AggressiveResponse] ✅ Response made aggressive")
            logger.info(f"[AggressiveResponse]    Original: {original[:60]}...")
            logger.info(f"[AggressiveResponse]    Processed: {response[:60]}...")
            logger.info(f"[AggressiveResponse]    Reduction: {reduction:.1f}%")
            
            # 🔥 CRITICAL: Return clean response text (WITHOUT SSML tags) for display/logging
            return response, tts_params
            
        except Exception as e:
            logger.error(f"[AggressiveResponse] Error making response aggressive: {e}")
            # Return original with default params if error
            return response, {
                'speaking_rate': speaking_rate,
                'pitch': 0.1,
                'volume': 1.2,
            }


def get_aggressive_processor() -> AggressiveResponseProcessor:
    """Get singleton instance"""
    return AggressiveResponseProcessor()


# Examples of transformations

"""
ENGLISH BEFORE/AFTER:
=======================
Before (Slow, Robotic):
"Perfect! I can help you with that. Let me check our availability for CT scan.
 We have slots available tomorrow at 9 AM and 2 PM. The cost is 2500 rupees.
 Would you like me to confirm one of these slots for you?"

After (Fast, Aggressive, Natural):
"CT scan—tomorrow 9 AM or 2 PM. ₹2500. Slot confirmed!"

HINDI BEFORE/AFTER:
====================
Before (Slow):
"बहुत अच्छा! मैं आपकी मदद कर सकती हूँ। आइए, मैं आपके लिए सीटी स्कैन 
 के स्लॉट देख लूँ। कल 9 बजे और 2 बजे स्लॉट उपलब्ध हैं। 
 यह 2500 रुपये में मिलेगा। क्या आप एक स्लॉट कन्फर्म करना चाहेंगे?"

After (Fast, Aggressive):
"सीटी स्कैन—कल 9 या 2 बजे। ₹2500। स्लॉट कन्फर्म!"

REDUCTION: ~70% shorter, 1.3x faster speech rate, natural agent tone
"""
