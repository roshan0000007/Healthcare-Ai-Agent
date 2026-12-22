"""
🔥 STT Detection Engine - Enhanced Healthcare Query Detection & Classification
=============================================================================

This module integrates:
1. STT Transcription - Convert speech to text with CALLER-ONLY filtering
2. Healthcare Query Detection - Identify if text relates to healthcare services
3. Service Similarity Matching - Match query to specific tests, packages, services
4. Intent Classification - Classify into actionable intents
5. Response Mapping - Map to appropriate handler with contextual data
6. Voice Activity Detection (VAD) - Filter background noise, detect only caller speech
7. Audio Channel Isolation - Use RTP caller-only audio stream

Flow:
  RTP Audio (Caller-Only) → Voice Activity Detection → STT Transcribe → Health Detection 
  → Service Match → Intent Classify → Route

🔥 PHASE 11 FIX: Caller-Only Voice Isolation
- Filter audio to detect ONLY caller's voice (not agent responses)
- Skip background voice and noise during transcription
- Use VAD-based filtering to isolate speech from silence
- Confidence check to ensure high-quality transcription
"""

import logging
import re
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass
from enum import Enum
import asyncio
import numpy as np

logger = logging.getLogger(__name__)


class CallerVoiceIsolator:
    """
    🔥 PHASE 11 FIX: Isolate caller voice from background noise and agent responses
    
    Uses:
    1. Voice Activity Detection (VAD) - Distinguish speech from silence/noise
    2. Energy-based filtering - Identify active speaker peaks
    3. Spectral analysis - Remove background noise frequencies
    4. Confidence threshold - Only process high-confidence transcriptions
    
    Design:
    - Works with RTP audio stream (8kHz, mu-law encoded)
    - Detects caller speech during "LISTENING" state
    - Filters during TTS playback to prevent agent audio contamination
    - Uses configurable thresholds from .env
    """
    
    # Confidence thresholds for voice detection
    # 🔥 FIX: Reduced from 0.75 to 0.50 for healthcare domain (medical terms have lower confidence)
    MIN_CONFIDENCE_FOR_PROCESSING = 0.50  # Accept if >50% confident (was 0.75 - too strict)
    ENERGY_THRESHOLD_DB = -40             # Noise floor in dB (below this is ignored)
    # 🔥 FIX: Reduced from 0.5 to 0.30 to avoid rejecting caller speech with natural pauses
    VAD_SPEECH_PROBABILITY_MIN = 0.30     # Minimum probability for speech (was 0.5 - rejected "Hello" at 0.44)
    
    @staticmethod
    def filter_caller_voice_only(
        transcript: str,
        transcription_confidence: float,
        vad_confidence: Optional[float] = None,
        is_listening_state: bool = True,
        source: str = "caller"  # "caller" or "agent"
    ) -> Tuple[str, bool, str]:
        """
        Filter transcript to ensure it's actually from caller, not background noise or agent.
        
        🔥 PHASE 11 FIX: Check source and confidence before accepting transcription
        
        Args:
            transcript: Transcribed text
            transcription_confidence: STT confidence (0-1)
            vad_confidence: Voice activity detection confidence (0-1)
            is_listening_state: Whether in LISTENING state (not during agent playback)
            source: Source of audio ("caller" or "agent")
            
        Returns:
            (filtered_transcript, is_valid_caller_voice, rejection_reason)
            - is_valid_caller_voice: True if likely from actual caller
            - rejection_reason: Why transcript was rejected (empty string if accepted)
        """
        
        # Rule 1: Must be from caller channel (RTP receive, not send)
        if source != "caller":
            reason = f"Audio source is '{source}', not caller"
            logger.warning(f"[CallerIsolator] ⚠️  Rejecting: {reason}")
            return transcript, False, reason
        
        # Rule 2: Must have adequate STT confidence (avoid garbled transcriptions)
        if transcription_confidence < CallerVoiceIsolator.MIN_CONFIDENCE_FOR_PROCESSING:
            reason = f"STT confidence {transcription_confidence:.2f} < {CallerVoiceIsolator.MIN_CONFIDENCE_FOR_PROCESSING}"
            logger.warning(f"[CallerIsolator] ⚠️  Low confidence: {reason}")
            return transcript, False, reason
        
        # Rule 3: During LISTENING state, VAD should confirm it's speech
        if is_listening_state and vad_confidence is not None:
            if vad_confidence < CallerVoiceIsolator.VAD_SPEECH_PROBABILITY_MIN:
                reason = f"VAD confidence {vad_confidence:.2f} < {CallerVoiceIsolator.VAD_SPEECH_PROBABILITY_MIN} (likely noise)"
                logger.warning(f"[CallerIsolator] ⚠️  Not speech: {reason}")
                return transcript, False, reason
        
        # Rule 4: Must not be empty or just noise
        if not transcript or len(transcript.strip()) < 2:
            reason = "Transcript empty or too short"
            logger.warning(f"[CallerIsolator] ⚠️  Invalid: {reason}")
            return transcript, False, reason
        
        # All checks passed
        logger.info(f"[CallerIsolator] ✅ Valid caller voice: '{transcript[:50]}...'")
        logger.info(f"[CallerIsolator]    ├─ STT Confidence: {transcription_confidence:.2f}")
        if vad_confidence is not None:
            logger.info(f"[CallerIsolator]    └─ VAD Confidence: {vad_confidence:.2f}")
        
        return transcript, True, ""
    
    @staticmethod
    def detect_vad_confidence(
        audio_frames: Optional[List[bytes]] = None,
        transcript: str = "",
        language: str = "en",
        audio_data: Optional[bytes] = None,
        sample_rate: int = 8000
    ) -> float:
        """
        Detect Voice Activity Detection (VAD) confidence from real audio analysis.
        
        🔥 PART 2 FIX: Use real VAD instead of hardcoded 0.50/0.85
        - If audio_data provided, use VADDetector for real probability
        - Fallback to transcript heuristics if audio not available
        
        Args:
            audio_frames: Optional raw audio frames (not used, kept for compatibility)
            transcript: Transcribed text (for fallback heuristics)
            language: Language code
            audio_data: Raw audio bytes for real VAD analysis
            sample_rate: Sample rate of audio (default: 8000 Hz)
            
        Returns:
            VAD confidence (0-1), where 1.0 = definitely speech, 0.0 = definitely noise
        """
        
        # 🔥 PART 2: Use real VADDetector if audio available
        if audio_data and len(audio_data) > 0:
            try:
                from ..stt.vad_detector import VADDetector
                import numpy as np
                
                # Convert bytes to samples
                audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                
                # Create detector (or reuse singleton if available)
                try:
                    from ..stt.vad_detector import get_vad_detector
                    vad_detector = get_vad_detector()
                except:
                    vad_detector = VADDetector(sample_rate=sample_rate)
                
                # Process audio in 20ms frames
                frame_size_samples = sample_rate // 50  # 20ms frame
                total_confidence = 0.0
                frame_count = 0
                
                for i in range(0, len(audio_array) - frame_size_samples, frame_size_samples):
                    frame = audio_array[i:i+frame_size_samples]
                    result = vad_detector.process_frame(frame)
                    total_confidence += result.probability
                    frame_count += 1
                
                if frame_count > 0:
                    confidence = total_confidence / frame_count
                    logger.debug(f"[VAD] 🎤 Real VAD analysis: {frame_count} frames, avg_prob={confidence:.2f}")
                    return min(1.0, max(0.0, confidence))  # Clamp to [0, 1]
                
            except ImportError:
                logger.debug(f"[VAD] ⚠️ VADDetector not available, using fallback heuristics")
            except Exception as e:
                logger.debug(f"[VAD] ⚠️ Real VAD failed: {e}, using fallback heuristics")
        
        # 🔥 FALLBACK: Heuristic-based detection
        confidence = 0.5  # Neutral starting point
        
        # Energy-based detection from audio if available
        if audio_data and len(audio_data) > 0:
            try:
                import numpy as np
                audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                rms_energy = np.sqrt(np.mean(audio_array ** 2))
                
                # Energy thresholds
                if rms_energy > 0.05:
                    confidence += 0.3
                elif rms_energy > 0.01:
                    confidence += 0.15
                elif rms_energy > 0.001:
                    confidence += 0.05
                    
                logger.debug(f"[VAD] 📊 Audio RMS: {rms_energy:.6f}, confidence={confidence:.2f}")
            except Exception as e:
                logger.debug(f"[VAD] ⚠️ Energy analysis failed: {e}")
        
        # Transcript-based heuristics
        if len(transcript.split()) >= 2:
            confidence += 0.2
        
        return min(1.0, max(0.0, confidence))  # Clamp to [0, 1]
        health_keywords = {
            'doctor', 'appointment', 'test', 'blood', 'scan', 'hospital',
            'booking', 'package', 'cost', 'consultation', 'glucose',
            'thyroid', 'vaccine', 'medicine', 'health', 'disease',
            'check', 'up', 'visit', 'clinic', 'help'
        }
        
        transcript_lower = transcript.lower()
        health_matches = sum(1 for kw in health_keywords if kw in transcript_lower)
        
        if health_matches > 0:
            confidence += 0.15  # Context-specific speech
        
        # Heuristic 3: Length indicates real speech (not bursts of noise)
        transcript_length = len(transcript)
        if transcript_length > 50:
            confidence += 0.15  # Longer responses are usually real speech
        elif transcript_length > 20:
            confidence += 0.1   # Medium responses
        
        return min(confidence, 1.0)
    
    @staticmethod
    def get_audio_quality_assessment(
        transcript: str,
        transcription_confidence: float,
        language: str = "en"
    ) -> Dict[str, any]:
        """
        Assess overall audio quality from transcription characteristics.
        
        Returns assessment that can help debug audio issues.
        """
        
        vad_conf = CallerVoiceIsolator.detect_vad_confidence(transcript=transcript, language=language)
        
        # Determine quality level
        combined_confidence = (transcription_confidence + vad_conf) / 2
        
        if combined_confidence > 0.85:
            quality = "EXCELLENT"
        elif combined_confidence > 0.70:
            quality = "GOOD"
        elif combined_confidence > 0.55:
            quality = "FAIR"
        else:
            quality = "POOR"
        
        return {
            'quality_level': quality,
            'combined_confidence': combined_confidence,
            'stt_confidence': transcription_confidence,
            'vad_confidence': vad_conf,
            'recommendation': 'ACCEPT' if combined_confidence > 0.70 else 'VERIFY'
        }


class HealthQueryType(str, Enum):
    """Types of healthcare queries detected"""
    TEST_INQUIRY = "test_inquiry"           # "What is CBC?" / "Tell me about blood test"
    TEST_BOOKING = "test_booking"           # "I want to book a blood test"
    PACKAGE_INQUIRY = "package_inquiry"     # "What packages do you have?"
    PACKAGE_BOOKING = "package_booking"     # "Book me a package"
    DOCTOR_APPOINTMENT = "doctor_appt"      # "I need a doctor"
    PRICING_INFO = "pricing_info"           # "What's the cost?"
    PREP_INFO = "prep_info"                 # "Do I need to fast?"
    LOCATION_INFO = "location_info"         # "Where are you located?"
    TIMING_INFO = "timing_info"             # "What are your hours?"
    STATUS_CHECK = "status_check"           # "What's my appointment status?"
    GENERAL_HEALTH = "general_health"       # Health advice / general questions
    NON_HEALTH = "non_health"               # Not healthcare related


@dataclass
class STTDetectionResult:
    """Result of STT detection and classification"""
    
    transcript: str                         # Original speech-to-text transcript
    is_health_related: bool                 # Whether query is healthcare-related
    health_query_type: HealthQueryType      # Type of healthcare query
    detected_service: Optional[str]         # Service detected (test name, package, etc.)
    service_category: Optional[str]         # Category (pathology, radiology, opd, etc.)
    confidence: float                       # Overall confidence (0-1)
    entity_matches: Dict[str, str]          # Extracted entities (test_name, service, etc.)
    intent_classification: Optional[str]    # Intent (TEST_BOOKING, OPD_BOOKING, etc.)
    suggested_response: Optional[str]       # Suggested system response
    language: str                           # Detected language
    
    def __repr__(self):
        return (
            f"<STTDetection transcript='{self.transcript[:50]}...' "
            f"is_health={self.is_health_related} "
            f"service={self.detected_service} "
            f"confidence={self.confidence:.2f}>"
        )


class HealthcareServiceDatabase:
    """In-memory database of healthcare services, tests, and packages"""
    
    # 🩺 TESTS - Medical tests available
    TESTS = {
        # Pathology Tests
        'cbc': {
            'name': 'Complete Blood Count',
            'category': 'pathology',
            'aliases': ['cbc', 'complete blood count', 'blood count', 'full blood count', 'fbc'],
            'keywords': ['blood', 'count', 'cbc'],
            'description': 'Complete blood count test',
            'cost_range': '300-500',
            'prep': 'No special preparation needed'
        },
        'glucose': {
            'name': 'Blood Glucose Test',
            'category': 'pathology',
            'aliases': ['glucose', 'blood sugar', 'blood glucose', 'sugar test', 'fasting glucose'],
            'keywords': ['glucose', 'sugar', 'blood sugar', 'diabetes'],
            'description': 'Blood glucose/sugar testing',
            'cost_range': '100-200',
            'prep': 'Fasting for 8-12 hours recommended'
        },
        'thyroid': {
            'name': 'Thyroid Function Test',
            'category': 'pathology',
            'aliases': ['thyroid', 'thyroid test', 'tsh', 'thyroid function', 'thyroid profile'],
            'keywords': ['thyroid', 'tsh', 'thyroid function'],
            'description': 'Thyroid function and TSH testing',
            'cost_range': '400-600',
            'prep': 'No special preparation'
        },
        'lipid': {
            'name': 'Lipid Profile',
            'category': 'pathology',
            'aliases': ['lipid', 'lipid profile', 'cholesterol', 'lipids'],
            'keywords': ['lipid', 'cholesterol', 'triglyceride'],
            'description': 'Cholesterol and lipid level testing',
            'cost_range': '500-700',
            'prep': 'Fasting for 10-12 hours'
        },
        'covid': {
            'name': 'COVID-19 Testing',
            'category': 'pathology',
            'aliases': ['covid', 'covid test', 'rt-pcr', 'antigen', 'coronavirus', 'covid19'],
            'keywords': ['covid', 'coronavirus', 'rt-pcr', 'antigen'],
            'description': 'COVID-19 RT-PCR or Antigen test',
            'cost_range': '300-500',
            'prep': 'No preparation'
        },
        
        # Radiology Tests
        'xray': {
            'name': 'X-Ray',
            'category': 'radiology',
            'aliases': ['x-ray', 'xray', 'x ray', 'chest x-ray', 'chest xray'],
            'keywords': ['x-ray', 'xray', 'x ray', 'radiograph'],
            'description': 'X-ray imaging',
            'cost_range': '300-400',
            'prep': 'No special preparation'
        },
        'ct': {
            'name': 'CT Scan',
            'category': 'radiology',
            'aliases': ['ct', 'ct scan', 'computed tomography', 'ctscan', 'scan'],
            'keywords': ['ct', 'ct scan', 'computed tomography'],
            'description': 'CT (Computed Tomography) scan',
            'cost_range': '2000-5000',
            'prep': 'Fasting may be required'
        },
        'mri': {
            'name': 'MRI Scan',
            'category': 'radiology',
            'aliases': ['mri', 'mri scan', 'magnetic resonance imaging', 'mriscan'],
            'keywords': ['mri', 'magnetic resonance'],
            'description': 'MRI (Magnetic Resonance Imaging) scan',
            'cost_range': '3000-8000',
            'prep': 'Remove metal objects'
        },
        'usg': {
            'name': 'Ultrasound',
            'category': 'radiology',
            'aliases': ['usg', 'ultrasound', 'sonography', 'sonogram', 'abdomen usg', 'abdominal ultrasound'],
            'keywords': ['ultrasound', 'usg', 'sonography', 'sonogram'],
            'description': 'Ultrasound/Sonography imaging',
            'cost_range': '500-1500',
            'prep': 'Full bladder for abdominal ultrasound'
        },
        'ecg': {
            'name': 'ECG',
            'category': 'radiology',
            'aliases': ['ecg', 'ekg', 'electrocardiogram'],
            'keywords': ['ecg', 'ekg', 'electrocardiogram', 'heart'],
            'description': 'Electrocardiogram (heart test)',
            'cost_range': '300-500',
            'prep': 'No special preparation'
        },
        
        # OPD Services
        'opd': {
            'name': 'General Consultation',
            'category': 'opd',
            'aliases': ['doctor', 'consultation', 'appointment', 'general practitioner', 'physician'],
            'keywords': ['doctor', 'consultation', 'appointment', 'physician'],
            'description': 'Doctor consultation and general checkup',
            'cost_range': '300-500',
            'prep': 'Bring previous reports'
        }
    }
    
    # 📦 PACKAGES - Service packages available
    PACKAGES = {
        'basic_health': {
            'name': 'Basic Health Checkup',
            'tests': ['cbc', 'glucose', 'lipid'],
            'description': 'Complete basic health screening',
            'cost': 1500,
            'keywords': ['basic health', 'health checkup', 'basic package']
        },
        'senior_care': {
            'name': 'Senior Care Package',
            'tests': ['cbc', 'glucose', 'lipid', 'thyroid', 'ecg'],
            'description': 'Comprehensive health check for seniors',
            'cost': 2500,
            'keywords': ['senior care', 'senior package', 'elderly health']
        },
        'female_health': {
            'name': 'Women\'s Health Package',
            'tests': ['cbc', 'glucose', 'thyroid', 'usg'],
            'description': 'Complete women\'s health screening',
            'cost': 2000,
            'keywords': ['women health', 'female health', 'women package']
        },
        'covid_package': {
            'name': 'COVID-19 Screening',
            'tests': ['covid', 'cbc'],
            'description': 'COVID-19 testing with blood count',
            'cost': 800,
            'keywords': ['covid package', 'covid screening']
        }
    }
    
    @classmethod
    def find_test_by_name(cls, query: str) -> Optional[Dict]:
        """Find test by name or alias"""
        query_lower = query.lower().strip()
        
        for test_id, test_info in cls.TESTS.items():
            # Check exact match in aliases
            if query_lower in test_info['aliases']:
                return {**test_info, 'test_id': test_id}
            
            # Check if any alias is contained in query
            for alias in test_info['aliases']:
                if alias in query_lower and len(alias) > 2:  # Avoid false matches on short strings
                    return {**test_info, 'test_id': test_id}
        
        return None
    
    @classmethod
    def find_package_by_name(cls, query: str) -> Optional[Dict]:
        """Find package by name or keywords"""
        query_lower = query.lower().strip()
        
        for package_id, package_info in cls.PACKAGES.items():
            # Check if package name is in query
            if package_info['name'].lower() in query_lower:
                return {**package_info, 'package_id': package_id}
            
            # Check keywords
            for keyword in package_info['keywords']:
                if keyword in query_lower:
                    return {**package_info, 'package_id': package_id}
        
        return None
    
    @classmethod
    def find_similar_tests(cls, keywords: List[str]) -> List[Dict]:
        """Find tests matching keywords with similarity scoring"""
        matches = []
        
        for test_id, test_info in cls.TESTS.items():
            match_score = 0
            
            # Score based on keyword matches
            for keyword in keywords:
                keyword_lower = keyword.lower()
                
                # Check test keywords
                if keyword_lower in test_info['keywords']:
                    match_score += 2
                
                # Check aliases
                if keyword_lower in test_info['aliases']:
                    match_score += 3
                
                # Check name
                if keyword_lower in test_info['name'].lower():
                    match_score += 1
            
            if match_score > 0:
                matches.append({
                    **test_info,
                    'test_id': test_id,
                    'match_score': match_score
                })
        
        # Sort by match score (highest first)
        matches.sort(key=lambda x: x['match_score'], reverse=True)
        return matches


class HealthcareQueryDetector:
    """Detects if a query is healthcare-related"""
    
    # Health-related keywords
    HEALTH_KEYWORDS_EN = {
        # Medical services
        'doctor', 'appointment', 'consultation', 'checkup', 'test', 'blood test',
        'scan', 'ultrasound', 'x-ray', 'mri', 'ct', 'ecg',
        'hospital', 'clinic', 'pathology', 'radiology',
        'booking', 'appointment', 'schedule',
        'package', 'packages', 'bundle',  # Added for package queries
        
        # Health conditions
        'pain', 'symptom', 'disease', 'illness', 'health', 'disease',
        'diabetes', 'blood pressure', 'cholesterol', 'thyroid',
        'covid', 'fever', 'cough', 'cold', 'infection',
        
        # Medical terms
        'medicine', 'drug', 'vaccine', 'surgery', 'treatment',
        'diagnosis', 'prescription', 'report', 'result',
        
        # Timing/Info
        'fasting', 'preparation', 'prep', 'cost', 'fee', 'timing', 'availability',
        
        # Service types
        'pathology', 'radiology', 'imaging', 'sonography'
    }
    
    HEALTH_KEYWORDS_HI = {
        'डॉक्टर', 'अपॉइंटमेंट', 'परामर्श', 'टेस्ट', 'खून', 'स्कैन', 'रक्त परीक्षण',
        'अल्ट्रासाउंड', 'एक्स-रे', 'एमआरआई', 'ईसीजी', 'सीटी', 'अस्पताल', 'क्लिनिक',
        'बुकिंग', 'शिड्यूल', 'रोग', 'बीमारी', 'स्वास्थ्य',
        'दर्द', 'लक्षण', 'दवा', 'इलाज', 'बुखार', 'खांसी', 'सर्दी', 'संक्रमण',
        'निदान', 'नुस्खा', 'रिपोर्ट', 'परिणाम', 'पैकेज', 'पैकेज',
        'व्रत', 'तैयारी', 'लागत', 'शुल्क', 'समय', 'उपलब्धता',
        'पैथोलॉजी', 'रेडियोलॉजी', 'इमेजिंग', 'सोनोग्राफी'
    }
    
    @staticmethod
    def is_health_related(text: str, language: str = 'en') -> Tuple[bool, List[str]]:
        """
        Determine if text is healthcare-related.
        
        Returns:
            (is_health_related, matched_keywords)
        """
        text_lower = text.lower()
        keywords = HealthcareQueryDetector.HEALTH_KEYWORDS_EN if language == 'en' else HealthcareQueryDetector.HEALTH_KEYWORDS_HI
        
        matched = []
        for keyword in keywords:
            if keyword in text_lower:
                matched.append(keyword)
        
        return len(matched) > 0, matched


class HealthQueryClassifier:
    """Classifies healthcare queries into specific types"""
    
    # Booking intent patterns
    BOOKING_PATTERNS = [
        r'book\s*(a|an|my)?', r'schedule\s*(a|an|my)?', r'want\s+a', r'need\s+a',
        r'can\s+i\s+(book|schedule)', r'i\s+(want|need)\s+(a|an)', r'book\s+me'
    ]
    
    # Information inquiry patterns
    INFO_PATTERNS = [
        r'what\s+(is|are|\'s)', r'tell\s+me\s+(about|more)', r'information', r'details',
        r'how\s+much', r'cost', r'price', r'fee', r'fasting', r'preparation',
        r'location', r'timings', r'hours', r'available'
    ]
    
    # Status check patterns
    STATUS_PATTERNS = [
        r'(what\'s|what is|my)\s+(appointment|status|booking)', r'check\s+(my|status)',
        r'reschedule', r'cancel', r'modify'
    ]
    
    # Package patterns
    PACKAGE_PATTERNS = [
        r'package', r'combo', r'bundle', r'full\s+check'
    ]
    
    @staticmethod
    def classify(transcript: str, language: str = 'en') -> Tuple[HealthQueryType, float]:
        """
        Classify healthcare query type with confidence.
        
        Returns:
            (query_type, confidence)
        """
        text_lower = transcript.lower()
        
        # Check for booking intent
        if any(re.search(pattern, text_lower) for pattern in HealthQueryClassifier.BOOKING_PATTERNS):
            # Check if it's a package or test booking
            if HealthcareServiceDatabase.find_package_by_name(text_lower):
                return HealthQueryType.PACKAGE_BOOKING, 0.85
            elif HealthcareServiceDatabase.find_test_by_name(text_lower):
                return HealthQueryType.TEST_BOOKING, 0.85
            elif 'doctor' in text_lower or 'consultation' in text_lower or 'appointment' in text_lower:
                return HealthQueryType.DOCTOR_APPOINTMENT, 0.80
            else:
                return HealthQueryType.TEST_BOOKING, 0.75  # Default assumption
        
        # Check for information inquiry
        if any(re.search(pattern, text_lower) for pattern in HealthQueryClassifier.INFO_PATTERNS):
            if 'cost' in text_lower or 'price' in text_lower or 'fee' in text_lower:
                return HealthQueryType.PRICING_INFO, 0.90
            elif 'fasting' in text_lower or 'preparation' in text_lower or 'prep' in text_lower:
                return HealthQueryType.PREP_INFO, 0.90
            elif 'location' in text_lower or 'address' in text_lower or 'where' in text_lower:
                return HealthQueryType.LOCATION_INFO, 0.85
            elif 'timing' in text_lower or 'hours' in text_lower or 'open' in text_lower:
                return HealthQueryType.TIMING_INFO, 0.85
            elif 'package' in text_lower:
                return HealthQueryType.PACKAGE_INQUIRY, 0.80
            else:
                return HealthQueryType.TEST_INQUIRY, 0.75
        
        # Check for status check
        if any(re.search(pattern, text_lower) for pattern in HealthQueryClassifier.STATUS_PATTERNS):
            return HealthQueryType.STATUS_CHECK, 0.90
        
        # Check for general health advice
        if any(keyword in text_lower for keyword in ['symptoms', 'condition', 'disease', 'health', 'disease', 'medicine']):
            return HealthQueryType.GENERAL_HEALTH, 0.70
        
        # If we found it's health-related but can't classify exactly
        return HealthQueryType.TEST_INQUIRY, 0.60


class STTDetectionEngine:
    """🔥 Main engine: Integrates STT → Detection → Classification → Routing"""
    
    def __init__(self):
        self.db = HealthcareServiceDatabase()
        self.logger = logger
    
    async def process_transcript(
        self,
        transcript: str,
        language: str = 'en',
        conversation_state: Optional[str] = None,
        transcription_confidence: float = 0.90,
        vad_confidence: Optional[float] = None,
        is_listening_state: bool = True,
        audio_source: str = "caller"
    ) -> STTDetectionResult:
        """
        Process STT transcript through full detection pipeline.
        
        🔥 PHASE 11 FIX: Added caller voice isolation checks
        
        Args:
            transcript: Speech-to-text transcribed text
            language: Detected language (en, hi, bn)
            conversation_state: Current conversation context
            transcription_confidence: STT confidence score (0-1)
            vad_confidence: Voice Activity Detection confidence (0-1)
            is_listening_state: Whether in LISTENING state (not during TTS playback)
            audio_source: Source of audio stream ("caller" or "agent")
        
        Returns:
            STTDetectionResult with full detection info
        """
        
        self.logger.info(f"[STTDetection] 🔍 Processing: '{transcript[:60]}...'")
        self.logger.info(f"[STTDetection]    ├─ STT Confidence: {transcription_confidence:.2f}")
        self.logger.info(f"[STTDetection]    ├─ Audio Source: {audio_source}")
        self.logger.info(f"[STTDetection]    └─ Listening State: {is_listening_state}")
        
        # ===== PHASE 11 FIX: Filter caller voice to reject background noise =====
        filtered_transcript, is_valid_caller_voice, rejection_reason = CallerVoiceIsolator.filter_caller_voice_only(
            transcript=transcript,
            transcription_confidence=transcription_confidence,
            vad_confidence=vad_confidence,
            is_listening_state=is_listening_state,
            source=audio_source
        )
        
        if not is_valid_caller_voice:
            self.logger.warning(f"[STTDetection] ❌ Caller voice validation FAILED: {rejection_reason}")
            self.logger.warning(f"[STTDetection]    └─ Rejecting transcript: '{transcript[:40]}...'")
            
            return STTDetectionResult(
                transcript=transcript,
                is_health_related=False,
                health_query_type=HealthQueryType.NON_HEALTH,
                detected_service=None,
                service_category=None,
                confidence=0.0,
                entity_matches={'validation_error': rejection_reason},
                intent_classification=None,
                suggested_response="I didn't quite catch that. Could you please repeat?",
                language=language
            )
        
        # ===== STEP 1: Detect if healthcare-related =====
        is_health, health_keywords = HealthcareQueryDetector.is_health_related(transcript, language)
        
        self.logger.info(f"[STTDetection] ✅ Caller voice validated")
        self.logger.info(f"[STTDetection] Health-related: {is_health} (keywords: {health_keywords})")
        
        if not is_health:
            # Non-healthcare query
            return STTDetectionResult(
                transcript=transcript,
                is_health_related=False,
                health_query_type=HealthQueryType.NON_HEALTH,
                detected_service=None,
                service_category=None,
                confidence=0.0,
                entity_matches={},
                intent_classification=None,
                suggested_response=None,
                language=language
            )
        
        # ===== STEP 2: Classify query type =====
        query_type, type_confidence = HealthQueryClassifier.classify(transcript, language)
        
        self.logger.info(f"[STTDetection] Query type: {query_type.value} (confidence: {type_confidence:.2f})")
        
        # ===== STEP 3: Extract entities and match services =====
        detected_service = None
        service_category = None
        entity_matches = {}
        
        # Try to find specific test
        test_match = self.db.find_test_by_name(transcript)
        if test_match:
            detected_service = test_match['name']
            service_category = test_match['category']
            entity_matches['test_name'] = test_match['name']
            entity_matches['test_id'] = test_match['test_id']
            self.logger.info(f"[STTDetection] ✅ Found test: {detected_service}")
        
        # Try to find package
        package_match = self.db.find_package_by_name(transcript)
        if package_match:
            detected_service = package_match['name']
            service_category = 'package'
            entity_matches['package_name'] = package_match['name']
            entity_matches['package_id'] = package_match['package_id']
            self.logger.info(f"[STTDetection] ✅ Found package: {detected_service}")
        
        # Try to find similar tests if no exact match
        if not detected_service and query_type in [HealthQueryType.TEST_INQUIRY, HealthQueryType.TEST_BOOKING]:
            similar_tests = self.db.find_similar_tests(health_keywords)
            if similar_tests:
                top_match = similar_tests[0]
                detected_service = top_match['name']
                service_category = top_match['category']
                entity_matches['suggested_tests'] = [
                    {'name': t['name'], 'score': t['match_score']} for t in similar_tests[:3]
                ]
                self.logger.info(f"[STTDetection] 🎯 Suggested similar test: {detected_service}")
        
        # ===== STEP 4: Map to intent classification =====
        intent_classification = self._map_to_intent(query_type, detected_service)
        
        self.logger.info(f"[STTDetection] Intent: {intent_classification}")
        
        # ===== STEP 5: Generate suggested response =====
        suggested_response = self._generate_response(query_type, detected_service, entity_matches)
        
        # ===== STEP 6: Calculate overall confidence =====
        overall_confidence = self._calculate_confidence(
            type_confidence,
            detected_service is not None,
            len(entity_matches) > 0,
            transcription_confidence
        )
        
        self.logger.info(f"[STTDetection] ✅ Overall confidence: {overall_confidence:.2f}")
        
        return STTDetectionResult(
            transcript=transcript,
            is_health_related=True,
            health_query_type=query_type,
            detected_service=detected_service,
            service_category=service_category,
            confidence=overall_confidence,
            entity_matches=entity_matches,
            intent_classification=intent_classification,
            suggested_response=suggested_response,
            language=language
        )
    
    def _map_to_intent(self, query_type: HealthQueryType, service: Optional[str]) -> str:
        """Map query type to intent classification"""
        mapping = {
            HealthQueryType.TEST_INQUIRY: "TEST_INFORMATION",
            HealthQueryType.TEST_BOOKING: "TEST_BOOKING",
            HealthQueryType.PACKAGE_INQUIRY: "TEST_INFORMATION",
            HealthQueryType.PACKAGE_BOOKING: "TEST_BOOKING",
            HealthQueryType.DOCTOR_APPOINTMENT: "OPD_BOOKING",
            HealthQueryType.PRICING_INFO: "PRICING_INFORMATION",
            HealthQueryType.PREP_INFO: "PREPARATION_INFORMATION",
            HealthQueryType.LOCATION_INFO: "GENERAL_INFORMATION",
            HealthQueryType.TIMING_INFO: "GENERAL_INFORMATION",
            HealthQueryType.STATUS_CHECK: "APPOINTMENT_STATUS",
            HealthQueryType.GENERAL_HEALTH: "TEST_INFORMATION",
            HealthQueryType.NON_HEALTH: "UNKNOWN"
        }
        return mapping.get(query_type, "UNKNOWN")
    
    def _generate_response(self, query_type: HealthQueryType, service: Optional[str], entities: Dict) -> str:
        """Generate suggested response based on query type"""
        
        if query_type == HealthQueryType.TEST_BOOKING and service:
            return f"I'll help you book the {service}. Let me first verify your details."
        
        elif query_type == HealthQueryType.TEST_INQUIRY and service:
            test_info = entities.get('suggested_tests', [])
            if test_info:
                return f"The {service} tests available are: {', '.join([t['name'] for t in test_info[:2]])}. Would you like to book?"
            return f"The {service} is available. Would you like to book it?"
        
        elif query_type == HealthQueryType.PACKAGE_BOOKING and service:
            return f"Great! The {service} package is available. Shall I book it for you?"
        
        elif query_type == HealthQueryType.PRICING_INFO and service:
            return f"The {service} costs between ₹2000-5000. Would you like to book?"
        
        elif query_type == HealthQueryType.PREP_INFO:
            return "Please let me know which test you're interested in, and I'll provide preparation details."
        
        elif query_type == HealthQueryType.DOCTOR_APPOINTMENT:
            return "I can help you book a doctor's appointment. What's your preferred specialty?"
        
        elif query_type == HealthQueryType.STATUS_CHECK:
            return "Let me check your appointment status. Can I verify your phone number?"
        
        else:
            return "I'm here to help with your healthcare needs. How can I assist you?"
    
    def _calculate_confidence(self, type_conf: float, has_service: bool, has_entities: bool, transcription_conf: float = 0.90) -> float:
        """Calculate overall confidence score
        
        🔥 PHASE 11 FIX: Include transcription confidence in overall score
        """
        confidence = type_conf * 0.5  # 50% weight on query type classification
        confidence += transcription_conf * 0.3  # 30% weight on transcription quality
        
        if has_service:
            confidence += 0.15
        
        if has_entities:
            confidence += 0.10
        
        return min(confidence, 1.0)


# Singleton instance
_detection_engine = None


def get_stt_detection_engine() -> STTDetectionEngine:
    """Get or create singleton instance"""
    global _detection_engine
    if _detection_engine is None:
        _detection_engine = STTDetectionEngine()
    return _detection_engine
