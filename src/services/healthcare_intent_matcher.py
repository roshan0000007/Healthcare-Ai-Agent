"""
Healthcare Intent Matcher - Keyword-based Query to Intent Tag Mapping

Maps caller queries to healthcare intent tags (booking, preparation, fasting_details, etc.)
and retrieves appropriate healthcare data/FAQ responses from database.

This ensures every query gets the CORRECT healthcare data based on intent keywords,
not just generic LLM responses.
"""

import re
import logging
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class HealthcareIntentTag(Enum):
    """Healthcare intent tags matching database"""
    # Booking & Appointment
    BOOKING = "booking"
    RESCHEDULE = "reschedule"
    PATIENT_STATUS = "patient_status"
    REPEAT_CONFIRMATION = "repeat_confirmation"
    
    # Preparation & Guidance
    PREPARATION = "preparation"
    FASTING_DETAILS = "fasting_details"
    SAMPLE_VOLUME = "sample_volume"
    HOME_COLLECTION = "home_collection"
    HYGIENE = "hygiene"
    
    # Test Information
    CBC_INFO = "cbc_info"
    THYROID_INFO = "thyroid_info"
    HBA1C_INFO = "hba1c_info"
    LFT_INFO = "lft_info"
    KFT_INFO = "kft_info"
    LIPID_INFO = "lipid_info"
    THYROID_SYMPTOMS = "thyroid_symptoms"
    
    # Services & Packages
    PACKAGES = "packages"
    PACKAGES_COMPARE = "packages_compare"
    UPSELL_GUIDANCE = "upsell_guidance"
    
    # Health Categories
    FEVER_TESTS = "fever_tests"
    DIABETES_TESTS = "diabetes_tests"
    VITAMINS_INFO = "vitamins_info"
    
    # Special Cases
    ELDERLY_CARE = "elderly_care"
    CHILDREN_CARE = "children_care"
    EMERGENCY = "emergency"
    
    # Follow-up & Administrative
    REPORTS = "reports"
    PRESCRIPTION_UPLOAD = "prescription_upload"
    BILLING_RECEIPT = "billing_receipt"
    INSURANCE_INFO = "insurance_info"
    PAYMENT = "payment"
    
    # Support & Information
    LOCATION = "location"
    TIMINGS = "timings"
    LANGUAGE_SUPPORT = "language_support"
    HANDOFF = "handoff"
    
    # General
    MISSING_INFO = "missing_info"
    BOOKING_SUMMARY = "booking_summary"


@dataclass
class IntentMatch:
    """Result of intent matching"""
    intent_tag: HealthcareIntentTag
    confidence: float  # 0.0-1.0
    matched_keywords: List[str]
    should_query_database: bool
    database_query_type: str  # 'faq', 'test_info', 'package_info', 'booking', etc.
    followup_question: Optional[str] = None


class HealthcareIntentMatcher:
    """
    Maps healthcare queries to intent tags and retrieves appropriate data.
    
    Flow:
    1. Extract keywords from caller query
    2. Match to intent tags using multilingual keyword database
    3. Determine which database/FAQ to query
    4. Return structured response with healthcare data
    """
    
    # Keyword mapping for each intent tag (multilingual: EN, HI, BN)
    INTENT_KEYWORDS = {
        HealthcareIntentTag.BOOKING: {
            'en': ['book', 'booking', 'appointment', 'schedule', 'slot', 'time', 'when'],
            'hi': ['बुक', 'अपॉइंटमेंट', 'स्लॉट', 'समय', 'कब'],
            'bn': ['বুক', 'অ্যাপয়েন্টমেন্ট', 'সময়', 'কখন'],
        },
        HealthcareIntentTag.PREPARATION: {
            'en': ['prepare', 'preparation', 'ready', 'before', 'prior', 'instructions', 'beforehand'],
            'hi': ['तैयारी', 'तयारी', 'पहले', 'निर्देश', 'सूचना'],
            'bn': ['প্রস্তুতি', 'আগে', 'নির্দেশ'],
        },
        HealthcareIntentTag.FASTING_DETAILS: {
            'en': ['fast', 'fasting', 'eat', 'drink', 'food', 'water', 'empty', 'stomach'],
            'hi': ['उपवास', 'खाना', 'पानी', 'खाली पेट'],
            'bn': ['উপবাস', 'খাবার', 'পানি', 'খালি পেট'],
        },
        HealthcareIntentTag.HOME_COLLECTION: {
            'en': ['home', 'collection', 'visit', 'sample', 'pick', 'come', 'visit home'],
            'hi': ['घर', 'नमूना', 'आएगा', 'आना', 'संग्रह'],
            'bn': ['বাড়ি', 'নমুনা', 'আসবে', 'সংগ্রহ'],
        },
        HealthcareIntentTag.SAMPLE_VOLUME: {
            'en': ['sample', 'volume', 'amount', 'how much', 'quantity', 'ml', 'tube'],
            'hi': ['नमूना', 'मात्रा', 'कितना', 'ट्यूब'],
            'bn': ['নমুনা', 'পরিমাণ', 'কত', 'টিউব'],
        },
        HealthcareIntentTag.HYGIENE: {
            'en': ['hygiene', 'clean', 'wash', 'hands', 'sanitize', 'covid', 'safety'],
            'hi': ['स्वच्छता', 'साफ', 'हाथ', 'कोविड', 'सुरक्षा'],
            'bn': ['স্বাস্থ্যবিধি', 'পরিষ্কার', 'হাত', 'নিরাপত্তা'],
        },
        HealthcareIntentTag.CBC_INFO: {
            'en': ['cbc', 'blood', 'count', 'hemoglobin', 'wbc', 'rbc', 'platelet'],
            'hi': ['सीबीसी', 'खून', 'गिनती', 'हीमोग्लोबिन'],
            'bn': ['সিবিসি', 'রক্ত', 'গণনা', 'হিমোগ্লোবিন'],
        },
        HealthcareIntentTag.THYROID_INFO: {
            'en': ['thyroid', 'tsh', 't3', 't4', 'hormone', 'metabolism'],
            'hi': ['थायराइड', 'ग्रंथि', 'हार्मोन'],
            'bn': ['থাইরয়েড', 'গ্রন্থি', 'হরমোন'],
        },
        HealthcareIntentTag.THYROID_SYMPTOMS: {
            'en': ['thyroid', 'symptoms', 'weight', 'fatigue', 'hair', 'mood'],
            'hi': ['थायराइड', 'लक्षण', 'वजन', 'थकान'],
            'bn': ['থাইরয়েড', 'লক্ষণ', 'ওজন', 'ক্লান্তি'],
        },
        HealthcareIntentTag.HBA1C_INFO: {
            'en': ['hba1c', 'diabetes', 'blood sugar', 'glucose', 'sugar test'],
            'hi': ['डायबिटीज', 'शर्करा', 'ग्लूकोज', 'चीनी'],
            'bn': ['ডায়াবেটিস', 'চিনি', 'গ্লুকোজ'],
        },
        HealthcareIntentTag.DIABETES_TESTS: {
            'en': ['diabetes', 'blood sugar', 'glucose', 'fasting sugar', 'random sugar'],
            'hi': ['डायबिटीज', 'शर्करा', 'ग्लूकोज'],
            'bn': ['ডায়াবেটিস', 'চিনি'],
        },
        HealthcareIntentTag.LFT_INFO: {
            'en': ['lft', 'liver', 'function', 'bilirubin', 'ast', 'alt', 'sgot', 'sgpt'],
            'hi': ['लीवर', 'यकृत', 'बिलीरुबिन'],
            'bn': ['যকৃৎ', 'বিলিরুবিন'],
        },
        HealthcareIntentTag.KFT_INFO: {
            'en': ['kft', 'kidney', 'creatinine', 'urea', 'function'],
            'hi': ['किडनी', 'क्रिएटिनिन', 'यूरिया'],
            'bn': ['কিডনি', 'ক্রিয়েটিনিন', 'ইউরিয়া'],
        },
        HealthcareIntentTag.LIPID_INFO: {
            'en': ['lipid', 'cholesterol', 'triglyceride', 'ldl', 'hdl', 'fat'],
            'hi': ['कोलेस्ट्रॉल', 'वसा', 'ट्राइग्लिसराइड'],
            'bn': ['কোলেস্টেরল', 'ট্রাইগ্লিসারাইড', 'চর্বি'],
        },
        HealthcareIntentTag.FEVER_TESTS: {
            'en': ['fever', 'temperature', 'covid', 'malaria', 'dengue', 'covid test'],
            'hi': ['बुखार', 'तापमान', 'कोविड', 'मलेरिया', 'डेंगू'],
            'bn': ['জ্বর', 'তাপমাত্রা', 'কোভিড', 'ডেঙ্গি'],
        },
        HealthcareIntentTag.VITAMINS_INFO: {
            'en': ['vitamin', 'deficiency', 'b12', 'iron', 'calcium', 'vitamin d'],
            'hi': ['विटामिन', 'कमी', 'बी12', 'लोहा', 'कैल्शियम'],
            'bn': ['ভিটামিন', 'ঘাটতি', 'বি12', 'লোহা', 'ক্যালসিয়াম'],
        },
        HealthcareIntentTag.PACKAGES: {
            'en': ['package', 'combo', 'bundle', 'offer', 'health check', 'full body'],
            'hi': ['पैकेज', 'कॉम्बो', 'बंडल', 'स्वास्थ्य जांच'],
            'bn': ['প্যাকেজ', 'বান্ডেল', 'স্বাস্থ্য পরীক্ষা'],
        },
        HealthcareIntentTag.PACKAGES_COMPARE: {
            'en': ['compare', 'difference', 'which', 'better', 'package', 'difference between'],
            'hi': ['तुलना', 'अंतर', 'कौन सा', 'बेहतर', 'पैकेज'],
            'bn': ['তুলনা', 'পার্থক্য', 'কোনটি', 'প্যাকেজ'],
        },
        HealthcareIntentTag.REPORTS: {
            'en': ['report', 'result', 'when', 'available', 'download', 'get', 'receive'],
            'hi': ['रिपोर्ट', 'परिणाम', 'कब', 'उपलब्ध', 'डाउनलोड'],
            'bn': ['রিপোর্ট', 'ফলাফল', 'কখন', 'উপলব্ধ', 'ডাউনলোড'],
        },
        HealthcareIntentTag.RESCHEDULE: {
            'en': ['reschedule', 'change', 'reschedule', 'different time', 'another day'],
            'hi': ['पुनर्निर्धारित', 'बदलना', 'दूसरा समय', 'दूसरा दिन'],
            'bn': ['পুনর্নির্ধারণ', 'পরিবর্তন', 'অন্য সময়', 'অন্য দিন'],
        },
        HealthcareIntentTag.EMERGENCY: {
            'en': ['emergency', 'urgent', 'asap', 'immediately', 'help', 'now', 'critical'],
            'hi': ['आपातकाल', 'तत्काल', 'अभी', 'सहायता', 'गंभीर'],
            'bn': ['জরুরি', 'তাৎক্ষণিক', 'এখনই', 'সাহায্য', 'গুরুতর'],
        },
        HealthcareIntentTag.ELDERLY_CARE: {
            'en': ['elderly', 'senior', 'old', 'aged', 'senior citizen', 'grandfather', 'grandmother'],
            'hi': ['बुजुर्ग', 'वरिष्ठ', 'बुढ़ा', 'आयु वर्ग'],
            'bn': ['বয়স্ক', 'সিনিয়র', 'বয়স্ক নাগরিক'],
        },
        HealthcareIntentTag.CHILDREN_CARE: {
            'en': ['children', 'child', 'baby', 'infant', 'kid', 'young'],
            'hi': ['बच्चा', 'शिशु', 'बालक', 'युवा'],
            'bn': ['শিশু', 'বাচ্চা', 'শিশুরা', 'ছোট'],
        },
        HealthcareIntentTag.LOCATION: {
            'en': ['location', 'center', 'branch', 'address', 'where', 'place', 'city'],
            'hi': ['स्थान', 'केंद्र', 'शाखा', 'पता', 'कहां', 'शहर'],
            'bn': ['অবস্থান', 'কেন্দ্র', 'শাখা', 'ঠিকানা', 'কোথায়'],
        },
        HealthcareIntentTag.TIMINGS: {
            'en': ['timing', 'hours', 'open', 'closes', 'available', 'working hours'],
            'hi': ['समय', 'घंटे', 'खुलना', 'बंद', 'उपलब्ध', 'कार्य समय'],
            'bn': ['সময়', 'ঘণ্টা', 'খোলা', 'বন্ধ', 'কাজের সময়'],
        },
    }
    
    # Generic words that appear in many intents / everyday speech → weak evidence only
    WEAK_KEYWORDS = {
        'when', 'time', 'which', 'better', 'get', 'receive', 'available', 'now', 'help', 'come',
        'visit', 'old', 'young', 'function', 'fat', 'change', 'before', 'prior', 'ready', 'eat',
        'drink', 'food', 'water', 'empty', 'amount', 'how much', 'open', 'place', 'where', 'city',
        'safety', 'offer', 'count', 'hair', 'mood', 'weight', 'hormone', 'sample', 'pick', 'home',
        'clean', 'hands', 'kid', 'difference', 'compare', 'result',
        'कब', 'समय', 'पहले', 'कितना', 'उपलब्ध', 'अभी', 'सहायता', 'आना', 'पानी', 'खाना', 'कमी',
        'কখন', 'সময়', 'আগে', 'কত', 'উপলব্ধ', 'এখনই', 'সাহায্য', 'পানি', 'খাবার',
    }
    
    @staticmethod
    def match_intent(query: str, language: str = 'en', active_state: Optional[str] = None, min_confidence_threshold: float = 0.45) -> IntentMatch:
        """
        Match healthcare query to intent tag based on keywords.
        
        🔥 ENHANCED: State-aware confidence gating
        - When booking slot-filling is active (active_state='date_selection', etc.),
          enforce higher confidence threshold (min 0.45) to prevent weak keywords
          from overriding the active slot collection
        - Example: During date_selection, weak "home_collection" match (0.20) is rejected
          because low confidence and doesn't match active state
        
        Args:
            query: Caller's question/statement
            language: Language code (en/hi/bn)
            active_state: Current booking state (e.g., 'date_selection', 'service_selection')
                         If set, weak intent matches are suppressed
            min_confidence_threshold: Minimum confidence for intent acceptance (default 0.45)
                                     Increased during active booking to prevent spurious matches
        
        Returns:
            IntentMatch with intent tag, confidence, and action to take
        """
        logger.info(f"[IntentMatcher] 🔍 Matching intent for query: '{query[:60]}...'")
        logger.info(f"[IntentMatcher]    Language: {language}")
        if active_state:
            logger.info(f"[IntentMatcher]    Active state: {active_state} (threshold: {min_confidence_threshold:.2f})")
        
        query_lower = query.lower()
        matched_intents = []
        
        try:
            # Check each intent tag
            for intent_tag, keywords_by_lang in HealthcareIntentMatcher.INTENT_KEYWORDS.items():
                if language not in keywords_by_lang:
                    language = 'en'  # Fallback to English
                
                keywords = keywords_by_lang[language]
                
                # Count matching keywords
                matched_keywords = []
                for keyword in keywords:
                    if language == 'en':
                        # For English, use word boundaries
                        pattern = r'\b' + re.escape(keyword) + r'\b'
                        if re.search(pattern, query_lower, re.IGNORECASE):
                            matched_keywords.append(keyword)
                    else:
                        # For Hindi/Bengali, simple substring match
                        if keyword in query:
                            matched_keywords.append(keyword)
                
                # Calculate confidence
                # 🔥 FIX: the old ratio (matched / list length) gave "Tell me your package" 1/6 = 0.17
                # → MISSING_INFO, although "package" is an unambiguous keyword. Score by keyword
                # strength instead: a specific keyword is strong evidence (0.55 alone, above the
                # 0.45 gate); generic words ("when", "time", "which", "get") are weak (0.15) and
                # cannot reach the gate on their own.
                if matched_keywords:
                    score = sum(
                        0.15 if kw in HealthcareIntentMatcher.WEAK_KEYWORDS else 0.55
                        for kw in matched_keywords
                    )
                    ratio = len(matched_keywords) / max(1, len(keywords))
                    confidence = min(1.0, max(score, ratio))
                    matched_intents.append((intent_tag, confidence, matched_keywords))
            
            # Sort by confidence (highest first)
            matched_intents.sort(key=lambda x: x[1], reverse=True)
            
            if matched_intents:
                intent_tag, confidence, matched_keywords = matched_intents[0]
                
                # 🔥 CRITICAL: Apply confidence gating
                if confidence < min_confidence_threshold:
                    logger.warning(f"[IntentMatcher] ⚠️ Intent confidence too low: {confidence:.2f} < {min_confidence_threshold:.2f}")
                    if active_state:
                        logger.warning(f"[IntentMatcher]    During active state '{active_state}', rejecting weak match to prevent override")
                    
                    # Return MISSING_INFO instead of weak match
                    return IntentMatch(
                        intent_tag=HealthcareIntentTag.MISSING_INFO,
                        confidence=confidence,
                        matched_keywords=matched_keywords,
                        should_query_database=False,
                        database_query_type="general",
                    )
                
                logger.info(f"[IntentMatcher] ✅ Matched intent: {intent_tag.value}")
                logger.info(f"[IntentMatcher]    Confidence: {confidence:.2f}")
                logger.info(f"[IntentMatcher]    Keywords: {matched_keywords}")
                
                # Determine database query type
                database_query_type = HealthcareIntentMatcher._get_database_query_type(intent_tag)
                
                return IntentMatch(
                    intent_tag=intent_tag,
                    confidence=confidence,
                    matched_keywords=matched_keywords,
                    should_query_database=True,
                    database_query_type=database_query_type,
                )
            else:
                logger.info(f"[IntentMatcher] ❌ No intent matched")
                return IntentMatch(
                    intent_tag=HealthcareIntentTag.MISSING_INFO,
                    confidence=0.0,
                    matched_keywords=[],
                    should_query_database=False,
                    database_query_type="general",
                )
        
        except Exception as e:
            logger.error(f"[IntentMatcher] Error matching intent: {e}")
            return IntentMatch(
                intent_tag=HealthcareIntentTag.MISSING_INFO,
                confidence=0.0,
                matched_keywords=[],
                should_query_database=False,
                database_query_type="general",
            )
    
    @staticmethod
    def _get_database_query_type(intent_tag: HealthcareIntentTag) -> str:
        """Determine which database/FAQ to query based on intent tag"""
        
        test_info_intents = {
            'cbc_info', 'thyroid_info', 'hba1c_info', 'lft_info', 'kft_info',
            'lipid_info', 'thyroid_symptoms', 'fever_tests', 'diabetes_tests', 'vitamins_info'
        }
        
        preparation_intents = {
            'preparation', 'fasting_details', 'sample_volume', 'home_collection', 'hygiene'
        }
        
        booking_intents = {
            'booking', 'reschedule', 'patient_status', 'repeat_confirmation', 'booking_summary'
        }
        
        package_intents = {
            'packages', 'packages_compare', 'upsell_guidance'
        }
        
        admin_intents = {
            'reports', 'prescription_upload', 'billing_receipt', 'insurance_info', 'payment'
        }
        
        support_intents = {
            'location', 'timings', 'language_support', 'handoff', 'emergency'
        }
        
        care_intents = {
            'elderly_care', 'children_care'
        }
        
        intent_name = intent_tag.value
        
        if intent_name in test_info_intents:
            return 'test_faq'
        elif intent_name in preparation_intents:
            return 'preparation_faq'
        elif intent_name in booking_intents:
            return 'booking'
        elif intent_name in package_intents:
            return 'packages'
        elif intent_name in admin_intents:
            return 'admin'
        elif intent_name in support_intents:
            return 'support'
        elif intent_name in care_intents:
            return f'{intent_name}_faq'
        else:
            return 'general'


async def get_healthcare_data_response(
    intent_match: IntentMatch,
    language: str = 'en',
    tenant_id: int = 1
) -> Optional[str]:
    """
    Retrieve healthcare data based on matched intent.
    
    Args:
        intent_match: Matched intent from intent matcher
        language: Language code
        tenant_id: Tenant ID
        
    Returns:
        Healthcare FAQ/data response text
    """
    # 🔥 FIX: Import db from src.models, not from src.db
    from ..models import db
    from src.models import TestFAQ, PreparationFAQ
    
    logger.info(f"[HealthcareData] 📚 Retrieving data for intent: {intent_match.intent_tag.value}")
    logger.info(f"[HealthcareData]    Database query type: {intent_match.database_query_type}")
    
    try:
        # Query appropriate database table based on intent
        if intent_match.database_query_type == 'test_faq':
            # Query test FAQ table
            faq = db.session.query(TestFAQ).filter(
                TestFAQ.intent_tag == intent_match.intent_tag.value,
                TestFAQ.language == language,
                TestFAQ.tenant_id == tenant_id
            ).first()
            
            if faq:
                logger.info(f"[HealthcareData] ✅ Found test FAQ: {faq.id}")
                return faq.answer
        
        elif intent_match.database_query_type == 'preparation_faq':
            # Query preparation FAQ table
            faq = db.session.query(PreparationFAQ).filter(
                PreparationFAQ.intent_tag == intent_match.intent_tag.value,
                PreparationFAQ.language == language,
                PreparationFAQ.tenant_id == tenant_id
            ).first()
            
            if faq:
                logger.info(f"[HealthcareData] ✅ Found preparation FAQ: {faq.id}")
                return faq.answer
        
        # Add more database queries as needed
        logger.warning(f"[HealthcareData] ⚠️  No data found for intent: {intent_match.intent_tag.value}")
        return None
    
    except Exception as e:
        logger.error(f"[HealthcareData] ❌ Error retrieving data: {e}")
        return None
