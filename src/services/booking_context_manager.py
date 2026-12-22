"""
Booking Context Manager
Manages integration of booking state machine context with LLM responses
Provides structured prompts for natural, one-turn-at-a-time questioning
"""

import logging
import json
from typing import Optional, Dict, Any, Tuple

from .booking_state_manager import BookingStateManager, BookingPhase

logger = logging.getLogger(__name__)


class BookingContextManager:
    """
    Manages booking workflow context for LLM integration
    
    Provides:
    - Current booking phase context
    - Next field to collect with natural prompt
    - Validation rules for responses
    - Context injection into LLM system prompt
    """
    
    @staticmethod
    def build_booking_system_prompt(
        base_system_prompt: str,
        booking_manager: BookingStateManager,
        language: str = 'en',
    ) -> str:
        """
        Build enhanced system prompt with booking context
        
        Args:
            base_system_prompt: Base system prompt from ConversationManager
            booking_manager: BookingStateManager instance
            language: Language (en/hi/bn)
        
        Returns:
            Enhanced system prompt with booking context
        """
        
        state = booking_manager.state
        next_question = booking_manager.get_next_question()
        
        booking_context = ""
        
        # Add phase context
        if state.phase == BookingPhase.GREETING:
            booking_context = """
🎯 BOOKING WORKFLOW: GREETING PHASE
You are starting a booking workflow. The customer wants to book a test or appointment.

NEXT ACTION: Warmly greet the customer and transition to asking for patient details or confirming existing patient.
TONE: Warm, professional, helpful.
"""
        
        elif state.phase == BookingPhase.PATIENT_LOOKUP:
            if state.is_new_patient:
                booking_context = """
🎯 BOOKING WORKFLOW: NEW PATIENT REGISTRATION
The customer is a new patient who needs to be registered.

NEXT STEP: Ask for the NEXT MISSING DETAIL from their profile (not all at once).
ONE QUESTION PER TURN - Ask for one field, listen to their answer, move to next field.

CURRENT FIELD TO COLLECT: {next_field}
PROMPT: {next_prompt}

RULES:
- Ask ONLY the specified field, nothing more
- Wait for their response before asking next question
- Acknowledge their answer naturally: "Great, thanks for that"
- Do NOT ask multiple questions at once
- Do NOT ask for fields already collected
""".format(
                    next_field=next_question['field'] if next_question else 'None',
                    next_prompt=next_question['prompt'] if next_question else 'All details collected'
                )
            else:
                greeting = f"Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. We have your profile on file."
                booking_context = f"""
🎯 BOOKING WORKFLOW: EXISTING PATIENT
{greeting}

NEXT STEP: Transition directly to asking about which test/package they want to book.
TONE: Professional, acknowledge them, then proceed to service selection.
"""
        
        elif state.phase == BookingPhase.SERVICE_SELECTION:
            # 🔥 PHASE 12 FIX: SERVICE_SELECTION is ALWAYS first
            # Whether existing patient or new patient
            if state.is_new_patient:
                booking_context = """
🎯 BOOKING WORKFLOW: NEW PATIENT - SERVICE SELECTION
The patient is new and we need to collect their details.

NEXT STEP: First, ask which test or health package they want to book.
TONE: Warm, helpful, patient.

PROMPT SUGGESTIONS:
- "Which test or health package would you like to book?"
- "What service are you looking for today?"
- "Are you interested in a blood test, imaging scan, or one of our wellness packages?"

After they choose, you will then collect their name, age, and gender.
"""
            else:
                booking_context = f"""
🎯 BOOKING WORKFLOW: EXISTING PATIENT - SERVICE SELECTION  
Patient: {state.patient_name} (Age: {state.patient_age}, Gender: {state.patient_gender})

NEXT STEP: Ask which test or health package they want to book.
TONE: Warm, acknowledge them by name, then ask about the service.

After they choose, proceed directly to date/time selection (skip patient details).
"""
        
        elif state.phase == BookingPhase.DATE_SELECTION:
            current_service = state.selected_service_name or "selected service"
            booking_context = f"""
🎯 BOOKING WORKFLOW: DATE SELECTION
Service selected: {current_service} (Price: ₹{state.selected_service_price})

NEXT STEP: Ask when they'd like to schedule (today, tomorrow, specific date).
TONE: Natural, conversational. E.g., "When would you prefer to come in?"

After they choose a date, you will query available time slots for that date.
"""
        
        elif state.phase == BookingPhase.TIME_SELECTION:
            booking_context = f"""
🎯 BOOKING WORKFLOW: TIME SELECTION
Date selected: {state.preferred_date}

NEXT STEP: Show available time slots and ask which one they prefer.
TONE: Professional, helpful. Present 2-3 options naturally.

Format: "We have slots available at 9 AM, 10:30 AM, or 2 PM. Which works best for you?"
"""
        
        elif state.phase == BookingPhase.COLLECTION_MODE:
            booking_context = """
🎯 BOOKING WORKFLOW: COLLECTION MODE
Date and time selected.

NEXT STEP: Ask if they prefer home collection or visiting our center.
TONE: Helpful, explain both options naturally.

If they choose home, you'll ask for their address and PIN code.
If they choose center, you'll move to confirmation.
"""
        
        elif state.phase == BookingPhase.ADDRESS_COLLECTION:
            booking_context = """
🎯 BOOKING WORKFLOW: ADDRESS COLLECTION
Home collection selected.

NEXT STEP: Ask for their collection address and PIN code.
ONE QUESTION AT A TIME.
1. First ask: "Could you provide your collection address?"
2. After they respond, ask: "What's your PIN code?"

Do NOT ask both at once.
"""
        
        elif state.phase == BookingPhase.CONFIRMATION:
            booking_context = f"""
🎯 BOOKING WORKFLOW: CONFIRMATION
All details collected. Ready for booking confirmation.

BOOKING DETAILS:
- Patient: {state.patient_name}
- Service: {state.selected_service_name} (₹{state.selected_service_price})
- Date: {state.preferred_date}
- Time: {state.preferred_time}
- Collection: {state.collection_mode.upper()}
{f'- Address: {state.collection_address}' if state.collection_mode == 'home' else ''}

NEXT STEP: Review the details naturally, ask for confirmation, then process booking.
TONE: Professional, warm. E.g., "Let me confirm your booking details..."
"""
        
        # Combine prompts
        enhanced_prompt = base_system_prompt + "\n" + booking_context
        
        return enhanced_prompt
    
    @staticmethod
    @staticmethod
    def normalize_localized_text(text: str, language: str) -> Dict[str, Any]:
        """
        Convert localized numerals and time/date expressions to canonical values.
        
        🔥 Language-aware normalization supporting Hindi, Bengali, English, and Hinglish.
        
        Args:
            text: Localized text (e.g., "सुबह दस बजे" or "शाम 6:30")
            language: Language code ('en', 'hi', 'bn')
            
        Returns:
            Dict with:
            - 'canonical_number': Normalized number (int or None)
            - 'canonical_time': Normalized time HH:MM (str or None)
            - 'canonical_date': Normalized date YYYY-MM-DD (str or None)
            - 'raw_localized_text': Original text for audit
            - 'period': Time period (AM/PM for time)
            - 'time_24h': 24-hour format time
        """
        import re
        from datetime import datetime, timedelta
        
        result = {
            'canonical_number': None,
            'canonical_time': None,
            'canonical_date': None,
            'raw_localized_text': text,
            'period': None,
            'time_24h': None,
            'extraction_method': None,
        }
        
        logger.info(f"[Normalize] Processing '{text}' in language: {language}")
        
        try:
            text_lower = text.lower().strip()
            
            # ========== HINDI DEVANAGARI NUMERALS & TEXT ==========
            if language == 'hi':
                # Hindi digit mapping (Devanagari)
                hindi_digits = {
                    '०': '0', '१': '1', '२': '2', '३': '3', '४': '4',
                    '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'
                }
                
                # Hindi number words
                hindi_numbers = {
                    'शून्य': 0, 'एक': 1, 'दो': 2, 'तीन': 3, 'चार': 4,
                    'पाँच': 5, 'पांच': 5, 'छः': 6, 'छ': 6, 'सात': 7,
                    'आठ': 8, 'नौ': 9, 'दस': 10, 'ग्यारह': 11, 'बारह': 12,
                    'तेरह': 13, 'चौदह': 14, 'पन्द्रह': 15, 'सोलह': 16,
                    'सत्रह': 17, 'अठारह': 18, 'उन्नीस': 19, 'बीस': 20,
                    'बाइस': 22, 'तीस': 30, 'चालीस': 40, 'पचास': 50,
                    'साठ': 60, 'सत्तर': 70, 'अस्सी': 80, 'नब्बे': 90,
                    'सौ': 100, 'हज़ार': 1000,
                }
                
                # Convert Devanagari digits to ASCII
                normalized = text
                for hindi_digit, ascii_digit in hindi_digits.items():
                    normalized = normalized.replace(hindi_digit, ascii_digit)
                
                # Try to extract numbers
                number_match = re.search(r'\d+', normalized)
                if number_match:
                    result['canonical_number'] = int(number_match.group())
                    result['extraction_method'] = 'hindi_digit_conversion'
                    logger.info(f"[Normalize] ✅ Extracted Hindi digit: {result['canonical_number']}")
                
                # Try to extract number words
                for word, num in hindi_numbers.items():
                    if word.lower() in text_lower:
                        result['canonical_number'] = num
                        result['extraction_method'] = 'hindi_word'
                        logger.info(f"[Normalize] ✅ Extracted Hindi number word '{word}': {num}")
                        break
                
                # Time extraction for Hindi
                # Patterns: "सुबह दस बजे", "दोपहर 3 बजे", "शाम 6:30 बजे", "रात 11 बजे"
                time_period_map = {
                    'रात': (None, 'night'),
                    'आधी रात': (None, 'midnight'),
                    'सुबह': (0, 'AM'),
                    'दोपहर': (12, 'PM'),
                    'शाम': (17, 'PM'),
                    'संध्या': (18, 'evening'),
                    'मध्यरात्रि': (None, 'midnight'),
                }
                
                for period_word, (hour_offset, period_name) in time_period_map.items():
                    if period_word in text_lower:
                        result['period'] = period_name
                        
                        # Try to extract time with this period
                        time_match = re.search(r'(\d{1,2}):?(\d{2})?', normalized)
                        if time_match:
                            hour = int(time_match.group(1))
                            minute = int(time_match.group(2) or 0)
                            
                            # Adjust for AM/PM
                            if hour_offset is not None:
                                if hour < 12 and hour_offset == 12:
                                    hour += 12
                            
                            result['canonical_time'] = f"{hour:02d}:{minute:02d}"
                            result['time_24h'] = f"{hour:02d}:{minute:02d}"
                            result['extraction_method'] = 'hindi_time_period'
                            logger.info(f"[Normalize] ✅ Extracted Hindi time: {result['canonical_time']} ({result['period']})")
                            break
            
            # ========== BENGALI NUMERALS & TEXT ==========
            elif language == 'bn':
                # Bengali digit mapping
                bengali_digits = {
                    '০': '0', '১': '1', '२': '2', '३': '3', '४': '4',
                    '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'
                }
                
                # Convert Bengali digits to ASCII
                normalized = text
                for bengali_digit, ascii_digit in bengali_digits.items():
                    normalized = normalized.replace(bengali_digit, ascii_digit)
                
                # Extract numbers
                number_match = re.search(r'\d+', normalized)
                if number_match:
                    result['canonical_number'] = int(number_match.group())
                    result['extraction_method'] = 'bengali_digit'
                    logger.info(f"[Normalize] ✅ Extracted Bengali digit: {result['canonical_number']}")
            
            # ========== ENGLISH & HINGLISH ==========
            # 🔥 NEW: English number word mapping (for age, dates, times)
            english_numbers = {
                'zero': 0, 'oh': 0, 'o': 0,
                'one': 1, 'first': 1,
                'two': 2, 'second': 2,
                'three': 3, 'third': 3,
                'four': 4, 'fourth': 4,
                'five': 5, 'fifth': 5,
                'six': 6, 'sixth': 6,
                'seven': 7, 'seventh': 7,
                'eight': 8, 'eighth': 8,
                'nine': 9, 'ninth': 9,
                'ten': 10, 'tenth': 10,
                'eleven': 11,
                'twelve': 12,
                'thirteen': 13,
                'fourteen': 14,
                'fifteen': 15,
                'sixteen': 16,
                'seventeen': 17,
                'eighteen': 18,
                'nineteen': 19,
                'twenty': 20,
                'thirty': 30,
                'forty': 40,
                'fifty': 50,
                'sixty': 60,
                'seventy': 70,
                'eighty': 80,
                'ninety': 90,
                'hundred': 100,
            }
            
            # Try to match English number words (like "Twenty Two", "Thirty Five")
            if not result['canonical_number']:
                # Split text into words and try to match patterns like "Twenty Two"
                words = text_lower.split()
                total_number = None
                
                # Try two-word combinations like "twenty two" or "thirty five"
                if len(words) >= 2:
                    for i in range(len(words) - 1):
                        first_word = words[i].strip('.,!?')
                        second_word = words[i + 1].strip('.,!?')
                        
                        if first_word in english_numbers and second_word in english_numbers:
                            first_val = english_numbers[first_word]
                            second_val = english_numbers[second_word]
                            
                            # Pattern: "twenty two" = 20 + 2 = 22
                            if first_val >= 20 and second_val < 10:
                                total_number = first_val + second_val
                                logger.info(f"[Normalize] ✅ Extracted English compound number: '{first_word} {second_word}' = {total_number}")
                                result['canonical_number'] = total_number
                                result['extraction_method'] = 'english_compound_word'
                                break
                            # Pattern: "one hundred" = 100
                            elif first_val < 20 and second_val == 100:
                                total_number = first_val * second_val
                                logger.info(f"[Normalize] ✅ Extracted English compound number: '{first_word} {second_word}' = {total_number}")
                                result['canonical_number'] = total_number
                                result['extraction_method'] = 'english_compound_word'
                                break
                
                # Try single word numbers like "twenty", "five", etc.
                if not result['canonical_number']:
                    for word in words:
                        clean_word = word.strip('.,!?()').lower()
                        if clean_word in english_numbers:
                            result['canonical_number'] = english_numbers[clean_word]
                            result['extraction_method'] = 'english_single_word'
                            logger.info(f"[Normalize] ✅ Extracted English number word: '{clean_word}' = {result['canonical_number']}")
                            break
            
            # Extract ASCII digits if no English words matched
            if not result['canonical_number']:
                number_match = re.search(r'\d+', text)
                if number_match:
                    result['canonical_number'] = int(number_match.group())
                    result['extraction_method'] = 'ascii_digit'
                    logger.info(f"[Normalize] ✅ Extracted ASCII digit: {result['canonical_number']}")
            
            # Extract times (HH:MM or H:MM or HHmm)
            if not result['canonical_time']:
                time_match = re.search(r'(\d{1,2}):?(\d{2})?', text)
                if time_match:
                    hour = int(time_match.group(1))
                    minute = int(time_match.group(2) or 0)
                    
                    # Check for AM/PM/morning/evening/noon indicators
                    has_pm = any(phrase in text_lower for phrase in ['pm', 'p.m.', 'afternoon', 'evening', 'night'])
                    has_am = any(phrase in text_lower for phrase in ['am', 'a.m.', 'morning', 'सुबह', 'সকাল'])
                    
                    # Adjust if PM indicated and hour < 12
                    if has_pm and hour < 12:
                        hour += 12
                    
                    result['canonical_time'] = f"{hour:02d}:{minute:02d}"
                    result['time_24h'] = f"{hour:02d}:{minute:02d}"
                    result['period'] = 'PM' if has_pm else ('AM' if has_am else None)
                    result['extraction_method'] = 'ascii_time'
                    logger.info(f"[Normalize] ✅ Extracted time: {result['canonical_time']} ({result['period']})")
            
            # Extract dates (YYYY-MM-DD format or relative like "today", "tomorrow", "कल")
            date_patterns = {
                'today': 0,
                'कल': 0,
                'আজ': 0,
                'tomorrow': 1,
                'कल': 1,
                'আগামীকাল': 1,
                'day after tomorrow': 2,
                'परसों': 2,
                'পরের দিন': 2,
            }
            
            for date_phrase, day_offset in date_patterns.items():
                if date_phrase.lower() in text_lower:
                    target_date = datetime.now() + timedelta(days=day_offset)
                    result['canonical_date'] = target_date.strftime('%Y-%m-%d')
                    result['extraction_method'] = 'relative_date'
                    logger.info(f"[Normalize] ✅ Extracted relative date: {result['canonical_date']} ({date_phrase})")
                    break
            
            logger.info(f"[Normalize] ✅ Normalization complete: {result}")
            return result
            
        except Exception as e:
            logger.error(f"[Normalize] ❌ Error normalizing text: {e}")
            return result
    
    # ------------------------------------------------------------------
    # Bookable service categories that are NOT a single test/package row
    # (doctor/OPD consultation, ultrasound, radiology scans).
    # Keys match HEALTHCARE_SERVICES service_id in vector_db.py so vector
    # suggestions can be resolved back to a bookable service.
    # Booked with type='service' and id=<category key>; the DB booking row
    # stores the service name (no BookingItem), visit is always at center.
    # ------------------------------------------------------------------
    SERVICE_CATEGORIES = {
        'doctor_appointment': {
            'name': {'en': 'Doctor OPD Appointment', 'hi': 'डॉक्टर ओपीडी अपॉइंटमेंट',
                     'bn': 'ডাক্তার ওপিডি অ্যাপয়েন্টমেন্ট'},
            'keywords': [
                'doctor', 'opd', 'o.p.d', 'o p d', 'consultation', 'consult', 'physician',
                'specialist', 'outpatient', 'out patient', 'daktar', 'doctor se milna',
                'cardiologist', 'pediatrician', 'gynecologist', 'orthopedic', 'dermatologist',
                'डॉक्टर', 'डाक्टर', 'डॉक्टर', 'डॉ.', 'ओपीडी', 'ओ पी डी', 'ओपीडि', 'परामर्श',
                'विशेषज्ञ', 'कंसल्टेशन', 'कंसल्ट', 'स्पेशलिस्ट', 'फिजिशियन', 'पर्ची',
                'ডাক্তার', 'ডক্টর', 'ওপিডি', 'পরামর্শ', 'বিশেষজ্ঞ',
            ],
            'strong': True,   # checked before test/package matching
        },
        'ultrasound_usg': {
            'name': {'en': 'Ultrasound (USG)', 'hi': 'अल्ट्रासाउंड (यूएसजी)',
                     'bn': 'আল্ট্রাসাউন্ড (ইউএসজি)'},
            'keywords': [
                'ultrasound', 'ultra sound', 'usg', 'sonography', 'sonografi', 'doppler',
                'अल्ट्रासाउंड', 'अल्ट्रा साउंड', 'यूएसजी', 'सोनोग्राफी', 'डॉप्लर',
                'আল্ট্রাসাউন্ড', 'ইউএসজি', 'সোনোগ্রাফি',
            ],
            'strong': False,
        },
        'radiology_scan': {
            'name': {'en': 'Radiology Scan (X-ray, CT, MRI)',
                     'hi': 'रेडियोलॉजी स्कैन (एक्स-रे, सीटी, एमआरआई)',
                     'bn': 'রেডিওলজি স্ক্যান (এক্স-রে, সিটি, এমআরআই)'},
            'keywords': [
                'radiology', 'x-ray', 'xray', 'x ray', 'ct scan', 'mri', 'scan', 'imaging',
                'रेडियोलॉजी', 'एक्सरे', 'एक्स-रे', 'एक्स रे', 'सीटी', 'एमआरआई', 'स्कैन',
                'রেডিওলজি', 'এক্স-রে', 'এক্সরে', 'সিটি', 'এমআরআই', 'স্ক্যান',
            ],
            'strong': False,
        },
    }
    
    # Words that mean the caller is asking for a lab test / package, so an
    # OPD word ("doctor ne bola") must not override the test match.
    _TEST_HINT_WORDS = (
        'test', 'janch', 'checkup', 'package', 'blood', 'sugar', 'thyroid', 'cbc',
        'टेस्ट', 'जांच', 'जाँच', 'चेकअप', 'पैकेज', 'ब्लड', 'रक्त', 'शुगर', 'थायराइड',
        'টেস্ট', 'পরীক্ষা', 'প্যাকেজ', 'রক্ত',
    )
    
    @staticmethod
    def service_category_value(category_key: str, language: str = 'en') -> Optional[Dict[str, Any]]:
        """Build a selected_service value for a non-test service category."""
        cat = BookingContextManager.SERVICE_CATEGORIES.get(category_key)
        if not cat:
            return None
        names = cat['name']
        return {
            'type': 'service',
            'id': category_key,
            'name': names.get(language) or names['en'],
            'price': None,
        }
    
    @staticmethod
    def match_service_category(text: str, language: str = 'en',
                               strong_only: bool = False) -> Optional[Dict[str, Any]]:
        """
        Match caller text to a bookable service category (doctor/OPD, USG, radiology).
        
        Args:
            text: Caller utterance
            language: en/hi/bn
            strong_only: Only check categories that should win over test matching
                         (doctor/OPD) and skip if the caller also mentions a test.
        """
        if not text:
            return None
        import re
        lowered = text.lower()
        # Pad with spaces and strip punctuation (keep Devanagari/Bengali) for word matching
        padded = ' ' + re.sub(r"[^\w\s\.\-\u0900-\u097F\u0980-\u09FF]", ' ', lowered) + ' '
        
        mentions_test = any(w in lowered for w in BookingContextManager._TEST_HINT_WORDS)
        
        for key, cat in BookingContextManager.SERVICE_CATEGORIES.items():
            if strong_only and not cat.get('strong'):
                continue
            # "डॉक्टर ने थायराइड टेस्ट बोला है" is a test request, not a doctor visit
            if cat.get('strong') and mentions_test:
                continue
            for kw in cat['keywords']:
                kw_l = kw.lower()
                # Short Latin keywords (opd, usg, mri, ct) must match as whole words
                if kw_l.isascii() and len(kw_l) <= 4:
                    if re.search(rf"(?<![a-z]){re.escape(kw_l)}(?![a-z])", padded):
                        return BookingContextManager.service_category_value(key, language)
                elif kw_l in padded:
                    return BookingContextManager.service_category_value(key, language)
        return None
    
    @staticmethod
    def build_service_options(suggestions: list, booking_manager: BookingStateManager,
                              language: str = 'en', limit: int = 3) -> list:
        """
        Convert vector DB service suggestions into bookable options and remember
        them on the booking state so the caller can answer "first" / "पहला" / "2".
        
        Non-bookable categories (general info, IPD admission) are dropped.
        Each option: {'name': spoken name, 'value': selected_service value or None,
                      'category': key}
        """
        options = []
        seen = set()
        for sug in suggestions or []:
            key = sug.get('service_id')
            if key in seen:
                continue
            if key in BookingContextManager.SERVICE_CATEGORIES:
                value = BookingContextManager.service_category_value(key, language)
                options.append({'name': value['name'], 'value': value, 'category': key})
            elif key == 'pathology_lab':
                name = {'en': 'Blood and Lab Tests', 'hi': 'ब्लड और लैब टेस्ट',
                        'bn': 'রক্ত ও ল্যাব পরীক্ষা'}.get(language, 'Blood and Lab Tests')
                options.append({'name': name, 'value': None, 'category': key})
            else:
                continue
            seen.add(key)
            if len(options) >= limit:
                break
        booking_manager.state.offered_service_options = options
        return options
    
    @staticmethod
    def _select_offered_option(caller_response: str, booking_manager: BookingStateManager) -> Optional[Dict[str, Any]]:
        """Resolve an ordinal/number answer ("first", "पहला", "2") against the offered options."""
        options = getattr(booking_manager.state, 'offered_service_options', None) or []
        if not options:
            return None
        import re
        text = caller_response.lower()
        padded = ' ' + re.sub(r"[^\w\s\u0900-\u097F\u0980-\u09FF]", ' ', text) + ' '
        ordinals = [
            (0, ['first', '1st', 'pehla', 'pahla', 'pehli', 'पहला', 'पहली', 'पहले', 'प्रथम', 'প্রথম']),
            (1, ['second', '2nd', 'dusra', 'doosra', 'dusri', 'दूसरा', 'दूसरी', 'दूसरे', 'दुसरा', 'দ্বিতীয়']),
            (2, ['third', '3rd', 'teesra', 'tisra', 'तीसरा', 'तीसरी', 'तीसरे', 'তৃতীয়']),
        ]
        # Bare numbers ("2", "दो", "one") only count as a choice in a short reply that
        # doesn't name a test ("एक ब्लड टेस्ट" must not pick option 1)
        short_plain_reply = (len(padded.split()) <= 4
                             and not any(w in text for w in BookingContextManager._TEST_HINT_WORDS))
        if short_plain_reply:
            ordinals[0][1].extend(['one', 'ek', 'एक', 'এক'])
            ordinals[1][1].extend(['two', 'do', 'दो', 'দুই'])
            ordinals[2][1].extend(['three', 'teen', 'तीन', 'তিন'])
        index = None
        digit = re.search(r'(?<!\d)([1-9])(?!\d)', text) if short_plain_reply else None
        if digit:
            index = int(digit.group(1)) - 1
        else:
            # Earliest ordinal word wins ("second one" → second, not "one")
            best_pos = None
            for idx, words in ordinals:
                for w in words:
                    pos = padded.find(f" {w} ")
                    if pos != -1 and (best_pos is None or pos < best_pos):
                        best_pos, index = pos, idx
        if index is None or not (0 <= index < len(options)):
            return None
        return options[index]
    
    @staticmethod
    def extract_field_from_response(
        booking_manager: BookingStateManager,
        caller_response: str,
        language: str = 'en',
        dedup_guard=None,  # ResponseDeduplicationGuard instance (optional)
    ) -> Optional[Any]:
        """
        Extract the specific field value from caller's response
        
        🔥 NEW: Integrated with ResponseDeduplicationGuard to prevent repetition.
        
        Args:
            booking_manager: BookingStateManager instance
            caller_response: Caller's transcribed response
            language: Language (en/hi/bn)
            dedup_guard: Optional ResponseDeduplicationGuard for tracking repetitions
        
        Returns:
            Extracted value, or None if extraction failed
        """
        from ..app import app
        
        # 🔥 CRITICAL: Wrap with Flask app context for all database operations
        with app.app_context():
            try:
                next_field = booking_manager.get_next_field_to_collect()
                if not next_field:
                    return None
                
                caller_lower = caller_response.lower().strip()
                
                logger.info(f"[BookingExtract] Extracting field '{next_field}' from: '{caller_response}'")
                
                # Field-specific extraction logic
                if next_field == 'patient_name':
                    # 🔥 PHASE 7 FIX: Accept Indian language names with Devanagari punctuation
                    # Strip punctuation first, then validate
                    
                    import re
                    
                    # Name only, Latin script: "कि मेरा नाम अजय" → "Ajay", "My name is Uday" → "Uday"
                    from .patient_lookup_service import clean_patient_name
                    clean_name = clean_patient_name(caller_response, language)
                    if clean_name:
                        logger.info(f"[BookingExtract] ✅ Extracted name: '{clean_name}' (from: '{caller_response}')")
                        return clean_name
                    
                    name = caller_response.strip()
                    
                    # 🔥 CRITICAL: Strip Devanagari punctuation (।, ॥, etc.)
                    # Remove trailing punctuation marks (dots, commas, danda, double danda)
                    name = re.sub(r'[।॥।।॥\.\,\!\?]+$', '', name)
                    name = name.strip()
                    
                    logger.info(f"[BookingExtract] Cleaned name: '{name}' (from: '{caller_response}')")
                    
                    # Check length
                    if len(name) < 2:
                        logger.warning(f"[BookingExtract] ❌ Name too short: '{name}'")
                        return None
                    
                    if len(name) > 100:
                        logger.warning(f"[BookingExtract] ❌ Name too long: '{name}'")
                        return None
                    
                    # Reject if contains numbers (names like "123abc" are invalid)
                    if any(char.isdigit() for char in name):
                        logger.warning(f"[BookingExtract] ❌ Name contains numbers: '{name}'")
                        return None
                    
                    # Reject if contains special characters except space, hyphen, apostrophe
                    # Accept Devanagari (U+0900-U+097F), Bengali (U+0980-U+09FF), and other Indic scripts
                    invalid_chars = re.findall(r'[^a-zA-Z\s\-\'\u0900-\u097F\u0980-\u09FF\u0A00-\u0A7F\u0A80-\u0AFF\u0B00-\u0B7F\u0B80-\u0BFF\u0C00-\u0C7F\u0C80-\u0CFF\u0D00-\u0D7F]', name)
                    if invalid_chars:
                        logger.warning(f"[BookingExtract] ❌ Name contains invalid characters: {set(invalid_chars)}")
                        return None
                
                    # Reject common sentence patterns (verb phrases, questions, statements)
                    sentence_indicators = [
                        'my name is',
                        'name is',
                        'called',
                        'phone',
                        'book',
                        'appointment',
                        'test',
                        'thank',
                        'please',
                        'hello',
                        'yes',
                        'no',
                        'want',
                        'need',
                        'can',
                        'could',
                        'would',
                        'like',
                        'is',
                        'am',
                        'are',
                    ]
                    name_lower = name.lower()
                    if any(phrase in name_lower for phrase in sentence_indicators):
                        logger.warning(f"[BookingExtract] ❌ Name looks like a sentence: '{name}'")
                        return None
                    
                    # Must have at least 2 words or be a known single name
                    word_count = len(name.split())
                    if word_count < 2 and len(name) < 4:
                        # Single short name (less than 4 chars) is probably not valid
                        # Examples: "Jo", "Al" - probably abbreviations
                        logger.warning(f"[BookingExtract] ❌ Name too short and no second name: '{name}'")
                        return None
                    
                    # Reject if too many words (more than 4 is unusual for a name)
                    if word_count > 4:
                        logger.warning(f"[BookingExtract] ❌ Name has too many words ({word_count}): '{name}'")
                        return None
                    
                    logger.info(f"[BookingExtract] ✅ Extracted name: {name}")
                    return name
            
                elif next_field == 'patient_age':
                    # 🔥 NEW: Use language-aware normalization first
                    normalized = BookingContextManager.normalize_localized_text(
                        caller_response, language
                    )
                    
                    if normalized['canonical_number']:
                        age = normalized['canonical_number']
                        if 1 <= age <= 120:
                            logger.info(f"[BookingExtract] Extracted age (via normalization): {age}")
                            return age
                    
                    # Fallback: Extract using regex
                    import re
                    age_match = re.search(r'\d+', caller_response)
                    if age_match:
                        age = int(age_match.group())
                        if 1 <= age <= 120:
                            logger.info(f"[BookingExtract] Extracted age (fallback regex): {age}")
                            return age
            
                elif next_field == 'patient_gender':
                    # 🔥 FIX: Intelligent gender detection with fuzzy matching for typos/variations
                    # Support multiple keyword variations including common speech recognition errors
                    
                    import re
                    from difflib import SequenceMatcher
                    
                    caller_lower = caller_response.lower().strip()
                    
                    # Male keywords (English, Hindi, Bengali)
                    male_keywords = {
                        # English
                        'male', 'man', 'boy', 'masculine',
                        # Common typos/variations
                        'mail', 'mal', 'males', 'm',
                        # Hindi
                        'पुरुष', 'मर्द', 'लड़का', 'आदमी', 'आदमी', 'पुरुष',
                        # Bengali
                        'পুরুষ', 'ছেলে', 'মানুষ',
                        # Hinglish/romanized
                        'purush', 'mard', 'ladka', 'aadmi',
                    }
                    
                    # Female keywords (English, Hindi, Bengali)
                    female_keywords = {
                        # English
                        'female', 'woman', 'girl', 'feminine', 'lady',
                        # Common typos/variations
                        'femail', 'femaile', 'womam', 'woman', 'girle', 'f',
                        # Hindi
                        'महिला', 'औरत', 'लड़की', 'स्त्री', 'बहू',
                        # Bengali
                        'মহিলা', 'মেয়ে', 'নারী', 'বউ',
                        # Hinglish/romanized
                        'mahila', 'aurat', 'ladki', 'stri',
                    }
                    
                    # Other keywords (Other gender)
                    other_keywords = {
                        # English
                        'other', 'transgender', 'trans', 'nb', 'non-binary',
                        # Variations
                        'othr', 'othre', 'o',
                        # Hindi
                        'अन्य', 'ट्रांसजेंडर',
                        # Bengali
                        'অন্য', 'ট্রান্সজেন্ডার',
                    }
                    
                    # Strategy 1: Exact match (fastest)
                    if caller_lower in male_keywords:
                        logger.info(f"[BookingExtract] Extracted gender: M (exact match for 'male')")
                        return 'M'
                    elif caller_lower in female_keywords:
                        logger.info(f"[BookingExtract] Extracted gender: F (exact match for 'female')")
                        return 'F'
                    elif caller_lower in other_keywords:
                        logger.info(f"[BookingExtract] Extracted gender: O (exact match for 'other')")
                        return 'O'
                    
                    # Strategy 2: Substring/contains match
                    # Sort by length (descending) to prioritize longer matches
                    sorted_male = sorted(male_keywords, key=len, reverse=True)
                    for keyword in sorted_male:
                        if keyword in caller_lower and len(keyword) > 1:  # Avoid matching single 'm'
                            logger.info(f"[BookingExtract] Extracted gender: M (substring match for '{keyword}')")
                            return 'M'
                    
                    sorted_female = sorted(female_keywords, key=len, reverse=True)
                    for keyword in sorted_female:
                        if keyword in caller_lower and len(keyword) > 1:  # Avoid matching single 'f'
                            logger.info(f"[BookingExtract] Extracted gender: F (substring match for '{keyword}')")
                            return 'F'
                    
                    sorted_other = sorted(other_keywords, key=len, reverse=True)
                    for keyword in sorted_other:
                        if keyword in caller_lower and len(keyword) > 1:
                            logger.info(f"[BookingExtract] Extracted gender: O (substring match for '{keyword}')")
                            return 'O'
                    
                    # Strategy 3: Fuzzy match for typos (e.g., "mail" -> "male")
                    # 🔥 IMPROVED: Only check first 2 words to avoid false positives like "female person" matching "person" to "male"
                    # 🔥 IMPROVED: Limit fuzzy match to words with length 2-10 chars
                    words = caller_lower.split()[:2]  # Only check first 2 words
                    
                    for word in words:
                        # Only match words with 2-10 chars (excludes single letters and very long words)
                        if 2 <= len(word) <= 10:
                            # Check similarity to male keywords (prioritize core keywords)
                            for male_kw in ['male', 'man', 'mail', 'mal', 'boy']:
                                similarity = SequenceMatcher(None, word, male_kw).ratio()
                                if similarity >= 0.75:  # 75% similarity threshold
                                    logger.info(f"[BookingExtract] Extracted gender: M (fuzzy match: '{word}' ~= '{male_kw}', {similarity*100:.0f}% similar)")
                                    return 'M'
                            
                            # Check similarity to female keywords (prioritize core keywords)
                            for female_kw in ['female', 'woman', 'girl', 'lady', 'femail', 'femaile']:
                                similarity = SequenceMatcher(None, word, female_kw).ratio()
                                if similarity >= 0.75:  # 75% similarity threshold
                                    logger.info(f"[BookingExtract] Extracted gender: F (fuzzy match: '{word}' ~= '{female_kw}', {similarity*100:.0f}% similar)")
                                    return 'F'
                    
                    # Strategy 4: Single letter abbreviations
                    if 'm' in caller_lower and len(caller_response) <= 2:
                        logger.info(f"[BookingExtract] Extracted gender: M (single letter 'm')")
                        return 'M'
                    elif 'f' in caller_lower and len(caller_response) <= 2:
                        logger.info(f"[BookingExtract] Extracted gender: F (single letter 'f')")
                        return 'F'
                    
                    # Fallback: Default to Other if nothing matches
                    logger.info(f"[BookingExtract] ❌ Could not determine gender from: '{caller_response}' - defaulting to O (other)")
                    return 'O'
            
                elif next_field == 'selected_service':
                    # 🔥 PHASE 17: Enhanced service extraction with keyword capture and Vector DB/LLM responses
                    from .test_package_matching_service import TestPackageMatchingService
                    logger.info(f"[BookingExtract] 🔍 Service extraction for: '{caller_response}'")
                    
                    def _accept_category(value: Dict[str, Any], how: str) -> Dict[str, Any]:
                        logger.info(f"[BookingExtract] ✅ Service category matched ({how}): {value['id']} = {value['name']}")
                        booking_manager.state.selected_service_name = value['name']
                        booking_manager.state.offered_service_options = []
                        booking_manager.state.requested_items.append({
                            'type': value['type'], 'id': value['id'], 'name': value['name'],
                            'price': value['price'], 'confidence': 0.9, 'matched': True,
                        })
                        return value
                    
                    # Strategy 0a: Caller picked one of the options we just offered ("पहला", "2", "first")
                    offered = BookingContextManager._select_offered_option(caller_response, booking_manager)
                    if offered:
                        logger.info(f"[BookingExtract] 🔢 Caller selected offered option: {offered['name']}")
                        if offered.get('value'):
                            return _accept_category(dict(offered['value']), 'offered option')
                        # Generic "blood / lab tests" option → ask which specific test
                        booking_manager.state.offered_service_options = []
                        return {
                            'type': 'KEYWORD_CAPTURED',
                            'keyword_type': 'test',
                            'service_name': 'generic_test',
                            'original_input': caller_response,
                            'language': language,
                            'requires_vector_db_response': True,
                        }
                    
                    # Strategy 0b: Doctor / OPD consultation (not a lab test) - checked before
                    # test matching so "डॉक्टर ओपीडी अपॉइंटमेंट" is not lost to fuzzy test scores
                    category_value = BookingContextManager.match_service_category(
                        caller_response, language, strong_only=True
                    )
                    if category_value:
                        return _accept_category(category_value, 'doctor/OPD keyword')
                    
                    # Strategy 1: Try direct service matching (alias, keyword, vector)
                    service_match = TestPackageMatchingService.match_service(
                        caller_response, booking_manager.state.tenant_id, language
                    )
                    
                    if service_match:
                        logger.info(f"[BookingExtract] ✅ Service matched: {service_match.service_type}/{service_match.service_id} = {service_match.name}")
                        # Capture service details in state for reference
                        booking_manager.state.selected_service_name = service_match.name
                        booking_manager.state.offered_service_options = []
                        
                        # 🔥 FIX #7: Append to requested_items instead of overwriting
                        booking_item = {
                            'type': service_match.service_type,
                            'id': service_match.service_id,
                            'name': service_match.name,
                            'price': service_match.price,
                            'confidence': service_match.confidence,
                            'matched': True,  # Explicitly matched
                        }
                        booking_manager.state.requested_items.append(booking_item)
                        logger.info(f"[BookingExtract] ✅ Added to requested_items: {service_match.name} (total: {len(booking_manager.state.requested_items)})")
                        
                        return {
                            'type': service_match.service_type,
                            'id': service_match.service_id,
                            'name': service_match.name,
                            'price': service_match.price,
                        }
                    
                    # Strategy 2: Other bookable service categories (ultrasound, X-ray/CT/MRI, and
                    # doctor/OPD when a test word was also present but no test matched).
                    # Selection from offered options is handled by Strategy 0a above using the
                    # options actually spoken to the caller (the old code re-searched the vector
                    # DB with "1"/"first" and returned id=0, which never advanced the booking).
                    category_value = BookingContextManager.match_service_category(caller_response, language)
                    if category_value:
                        return _accept_category(category_value, 'service category keyword')
                    
                    # Strategy 3: Check for keyword-based test/package/repeat capture even if service_id is None
                    # 🔥 NEW: Capture keywords and prepare Vector DB/LLM response
                    logger.info(f"[BookingExtract] 🔎 Checking for keywords (even without service match)...")
                    
                    # Comprehensive multilingual keywords
                    keyword_patterns = {
                        'en': {
                            'test': ['test', 'tests', 'blood', 'check', 'examine'],
                            'package': ['package', 'packages', 'pkg', 'checkup', 'prohealth', 'full body', 'apollo'],
                            'specific_test': ['sugar', 'cbc', 'hba1c', 'thyroid', 'tsh', 'lipid', 'lft', 'kft', 'vitamin', 'urine', 'dengue', 'malaria', 'widal', 'ecg', 'ekg'],
                            'repeat': ['again', 'repeat', 'that', 'same'],
                        },
                        'hi': {
                            'test': ['टेस्ट', 'जांच', 'परीक्षा', 'रक्त', 'ब्लड'],
                            'package': ['पैकेज', 'पैकेजेस', 'चेकअप', 'हेल्थ', 'स्वास्थ्य'],
                            'specific_test': ['शुगर', 'सीबीसी', 'एचबीए1सी', 'थायराइड', 'टीएसएच', 'लिपिड', 'यकृत', 'किडनी', 'विटामिन', 'पेशाब', 'डेंगू', 'मलेरिया', 'विडाल', 'ईसीजी'],
                            'repeat': ['फिर', 'दोबारा', 'फिरसे', 'वही', 'पहले'],
                        },
                        'bn': {
                            'test': ['টেস्ট', 'পরীক্षা', 'রক্ত', 'রক্তপরীক্ষা'],
                            'package': ['প্যাকেজ', 'চেকআপ', 'স্বাস্থ্য'],
                            'specific_test': ['সিবিসি', 'এইচবিএ1সি', 'থাইরয়েড', 'টিএসএইচ', 'লিপিড', 'যকৃত', 'কিডনি', 'ভিটামিন', 'প্রস্রাব', 'ডেঙ্গু', 'ম্যালেরিয়া', 'ইসিজি'],
                            'repeat': ['আবার', 'পুনরায়', 'সেই'],
                        }
                    }
                    
                    caller_lower = caller_response.lower().strip()
                    keywords = keyword_patterns.get(language, keyword_patterns['en'])
                    
                    captured_service_name = None
                    captured_keyword_type = None
                    
                    # Check which keywords match
                    if any(kw in caller_lower for kw in keywords.get('repeat', [])):
                        logger.info(f"[BookingExtract] 🔁 REPEAT/CLARIFY intent detected - will return context from Vector DB")
                        captured_keyword_type = 'repeat'
                        captured_service_name = "clarification_requested"
                        
                    elif any(kw in caller_lower for kw in keywords.get('specific_test', [])):
                        logger.info(f"[BookingExtract] 💉 SPECIFIC TEST keyword detected")
                        # Find which specific test
                        for test_kw in keywords.get('specific_test', []):
                            if test_kw in caller_lower:
                                captured_service_name = test_kw
                                captured_keyword_type = 'specific_test'
                                logger.info(f"[BookingExtract]    ├─ Test keyword: '{test_kw}'")
                                break
                    
                    elif any(kw in caller_lower for kw in keywords.get('package', [])):
                        logger.info(f"[BookingExtract] 📦 PACKAGE keyword detected")
                        for pkg_kw in keywords.get('package', []):
                            if pkg_kw in caller_lower:
                                captured_service_name = pkg_kw
                                captured_keyword_type = 'package'
                                logger.info(f"[BookingExtract]    ├─ Package keyword: '{pkg_kw}'")
                                break
                    
                    elif any(kw in caller_lower for kw in keywords.get('test', [])):
                        logger.info(f"[BookingExtract] 🧪 GENERIC TEST keyword detected")
                        captured_keyword_type = 'test'
                        captured_service_name = "generic_test"
                    
                    # If keyword captured, return marker to trigger Vector DB/LLM response
                    if captured_keyword_type:
                        logger.info(f"[BookingExtract] ✅ Keyword captured: type='{captured_keyword_type}', name='{captured_service_name}'")
                        
                        # Persist captured service details in booking state (even if service_id is None)
                        booking_manager.state.selected_service_name = captured_service_name
                        booking_manager.state.selected_service_type = captured_keyword_type
                        
                        # 🔥 FIX #7: Add to requested_items even if unmatched (preserve for final booking)
                        booking_item = {
                            'type': captured_keyword_type,
                            'id': None,  # Unmatched item
                            'name': captured_service_name,
                            'price': None,
                            'confidence': 0.5,  # Lower confidence for unmatched
                            'matched': False,  # Not explicitly matched
                        }
                        booking_manager.state.requested_items.append(booking_item)
                        logger.info(f"[BookingExtract] ⚠️  Added UNMATCHED item to requested_items: {captured_service_name} (total: {len(booking_manager.state.requested_items)})")
                        
                        # Return marker to trigger Vector DB/LLM response
                        return {
                            'type': 'KEYWORD_CAPTURED',
                            'keyword_type': captured_keyword_type,
                            'service_name': captured_service_name,
                            'original_input': caller_response,
                            'language': language,
                            'requires_vector_db_response': True,  # Signal to get Vector DB context
                        }
                    
                    # Strategy 4: Check for booking intent keywords
                    booking_keywords = {
                        'en': ['book', 'appointment', 'schedule', 'test', 'check', 'want', 'need'],
                        'hi': ['बुक', 'अपॉइंटमेंट', 'टेस्ट', 'चाहते', 'चाहती', 'करना', 'है', 'करनी', 'करना', 'चाह'],
                        'bn': ['বুক', 'অ্যাপয়েন্টমেন্ট', 'পরীক্ষা', 'চান', 'প্রয়োজন']
                    }
                    
                    keywords = booking_keywords.get(language, booking_keywords['en'])
                    caller_lower = caller_response.lower()
                    
                    # 🔥 If booking intent confirmed, return special marker to get suggestions
                    if any(kw.lower() in caller_lower for kw in keywords):
                        logger.info(f"[BookingExtract]    ✅ Booking intent confirmed - will get service suggestions")
                        # Return a special marker that tells the orchestrator to provide suggestions
                        return {
                            'type': 'SUGGESTIONS_NEEDED',
                            'reason': 'service_not_recognized_but_intent_confirmed',
                            'original_input': caller_response,
                        }
                    
                    # No booking intent and no service match - uncertain response
                    logger.warning(f"[BookingExtract]    Caller may need service suggestions")
                    return None
            
                elif next_field == 'preferred_date':
                    # Parse date expression
                    from .slot_query_service import SlotQueryService
                    
                    parsed_date = SlotQueryService.parse_date_expression(
                        caller_response, language
                    )
                    
                    if parsed_date:
                        logger.info(f"[BookingExtract] Extracted date: {parsed_date}")
                        return parsed_date
            
                elif next_field == 'preferred_time':
                    # 🔥 PHASE 15 FIX: Smart timing extraction with AM/PM auto-fill
                    # If caller says "10 am", extract and also offer auto-filled time range
                    # If only "AM" or "PM" detected, auto-fill to common business hours
                    
                    import re
                    
                    caller_lower = caller_response.lower().strip()
                    
                    # 🔥 NEW: Use language-aware normalization first
                    normalized = BookingContextManager.normalize_localized_text(
                        caller_response, language
                    )
                    
                    # 🔥 FIX: spoken Hindi/Hinglish times ("चार बजे", "पांच बजे", "साढ़े चार",
                    # "शाम पांच बजे", "char baje") had no digits → no time was extracted and the
                    # slot was never saved. Parse number words + period words first.
                    spoken_time = BookingContextManager.parse_spoken_time(caller_response)
                    if spoken_time:
                        logger.info(f"[BookingExtract] ✅ Extracted spoken time: {spoken_time} (from: '{caller_response}')")
                        return spoken_time
                    
                    if normalized['canonical_time']:
                        logger.info(f"[BookingExtract] Extracted time (via normalization): {normalized['canonical_time']}")
                        return normalized['canonical_time']
                    
                    # 🔥 PHASE 15: Check for AM/PM period detection
                    is_am = any(word in caller_lower for word in ['am', 'morning', 'सुबह', 'সকাল', 'morning'])
                    is_pm = any(word in caller_lower for word in ['pm', 'afternoon', 'evening', 'शाम', 'সন্ধ্যা', 'दोपहर'])
                    
                    # Strategy 1: Extract specific time HH:MM
                    time_match = re.search(r'(\d{1,2}):?(\d{2})?', caller_response)
                    if time_match:
                        hour = int(time_match.group(1))
                        minute = int(time_match.group(2) or 0)
                        
                        # Handle AM/PM conversion
                        if is_pm and hour < 12:
                            hour += 12
                        elif is_am and hour == 12:
                            hour = 0
                        
                        if 0 <= hour <= 23 and 0 <= minute <= 59:
                            time_str = f"{hour:02d}:{minute:02d}"
                            logger.info(f"[BookingExtract] ✅ Extracted time: {time_str} (from: '{caller_response}')")
                            return time_str
                    
                    # 🔥 PHASE 15: If only AM/PM detected without specific time, auto-fill to range
                    if is_am and not time_match:
                        # AM detected but no specific time → auto-fill to 9:00-11:59 AM range
                        # Pick middle of range (10:00 AM) as default
                        logger.info(f"[BookingExtract] 🌅 AM period detected without specific time")
                        logger.info(f"[BookingExtract]    Auto-filling to 10:00 AM (range: 9:00 AM - 11:59 AM)")
                        return "10:00"  # 10:00 AM in 24-hour format
                    
                    if is_pm and not time_match:
                        # PM detected but no specific time → auto-fill to 12:00-6:30 PM range
                        # Pick middle of range (3:00 PM / 15:00) as default
                        logger.info(f"[BookingExtract] 🌆 PM/afternoon period detected without specific time")
                        logger.info(f"[BookingExtract]    Auto-filling to 15:00 (3:00 PM) (range: 12:00 PM - 6:30 PM)")
                        return "15:00"  # 3:00 PM in 24-hour format
                    
                    logger.warning(f"[BookingExtract] ❌ Could not extract time from: '{caller_response}'")
                    return None
            
                elif next_field == 'collection_mode':
                    # Match home or center
                    if any(word in caller_lower for word in ['home', 'घर', 'বাড়ি']):
                        logger.info(f"[BookingExtract] Extracted collection_mode: home")
                        return 'home'
                    else:
                        logger.info(f"[BookingExtract] Extracted collection_mode: center")
                        return 'center'
                
                elif next_field == 'collection_address':
                    # Use full response as address
                    address = caller_response.strip()
                    if len(address) > 5:
                        logger.info(f"[BookingExtract] Extracted address: {address[:50]}...")
                        return address
                
                elif next_field == 'collection_pin':
                    # Extract 6-digit PIN from digits OR spoken number words
                    # ("टू टू टू थ्री ज़ीरो टू", "दो दो दो तीन शून्य दो", "२२२३०२", "double two ...")
                    pin = BookingContextManager.parse_spoken_pin(caller_response)
                    if pin:
                        logger.info(f"[BookingExtract] Extracted PIN: {pin} (from '{caller_response}')")
                        return pin
                
                logger.warning(f"[BookingExtract] Could not extract {next_field} from: {caller_response}")
                return None
            
            except Exception as e:
                logger.error(f"[BookingExtract] Error extracting field: {e}")
                return None
    
    # Spoken digit words → digit (English, English-in-Devanagari as STT writes it, Hindi, Bengali).
    # Nukta (़) is stripped before lookup, so ज़ीरो/जीरो and फ़ाइव/फाइव both match.
    _SPOKEN_DIGITS = {
        # English
        'zero': '0', 'oh': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5',
        'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
        # English words in Devanagari (Sarvam/Google STT output)
        'जीरो': '0', 'जिरो': '0', 'ज़ीरो': '0', 'झीरो': '0', 'वन': '1', 'वान': '1', 'टू': '2', 'टु': '2',
        'थ्री': '3', 'थ्रि': '3', 'फोर': '4', 'फॉर': '4', 'फ़ोर': '4', 'फाइव': '5', 'फाईव': '5', 'फ़ाइव': '5',
        'सिक्स': '6', 'सिक्श': '6', 'सेवन': '7', 'सेवेन': '7', 'एट': '8', 'एइट': '8', 'ऐट': '8', 'एईट': '8',
        'नाइन': '9', 'नाईन': '9', 'नायन': '9',
        # Hindi
        'शून्य': '0', 'शुन्य': '0', 'सुन्न': '0', 'सून्य': '0', 'एक': '1', 'दो': '2', 'तीन': '3', 'चार': '4',
        'पांच': '5', 'पाँच': '5', 'पंच': '5', 'छह': '6', 'छः': '6', 'छै': '6', 'छे': '6', 'छ': '6',
        'सात': '7', 'आठ': '8', 'नौ': '9',
        # Romanized Hindi
        'shunya': '0', 'ek': '1', 'do': '2', 'teen': '3', 'char': '4', 'paanch': '5', 'panch': '5',
        'chhe': '6', 'chhah': '6', 'saat': '7', 'aath': '8', 'nau': '9',
        # Bengali
        'শূন্য': '0', 'এক': '1', 'দুই': '2', 'তিন': '3', 'চার': '4', 'পাঁচ': '5', 'ছয়': '6', 'ছয়': '6',
        'সাত': '7', 'আট': '8', 'নয়': '9', 'নয়': '9',
        'জিরো': '0', 'ওয়ান': '1', 'টু': '2', 'থ্রি': '3', 'ফোর': '4', 'ফাইভ': '5', 'সিক্স': '6',
        'সেভেন': '7', 'এইট': '8', 'নাইন': '9',
    }
    _REPEAT_WORDS = {
        'double': 2, 'triple': 3, 'डबल': 2, 'ट्रिपल': 3, 'ডাবল': 2, 'ট্রিপল': 3,
    }
    
    @staticmethod
    def spoken_to_digits(text: str) -> str:
        """Convert a spoken number sequence to a digit string (unknown words are ignored)."""
        import re
        if not text:
            return ''
        # Native digits → ASCII
        trans = str.maketrans('०१२३४५६७८९০১২৩৪৫৬৭৮৯', '01234567890123456789')
        norm = text.translate(trans).lower().replace('\u093c', '')  # strip Devanagari nukta
        norm = re.sub(r"[^\w\s\u0900-\u097F\u0980-\u09FF]", ' ', norm)
        lookup = {k.replace('\u093c', ''): v for k, v in BookingContextManager._SPOKEN_DIGITS.items()}
        repeat = {k.replace('\u093c', ''): v for k, v in BookingContextManager._REPEAT_WORDS.items()}
        
        digits = ''
        pending_repeat = 1
        for token in norm.split():
            if token.isdigit():
                digits += token[0] * (pending_repeat - 1) + token
                pending_repeat = 1
            elif token in repeat:
                pending_repeat = repeat[token]
            elif token in lookup:
                digits += lookup[token] * pending_repeat
                pending_repeat = 1
            else:
                # Mixed token like "2टू" or a filler word ("पिन", "कोड", "है") → digits only
                inner = re.sub(r'\D', '', token)
                if inner:
                    digits += inner
                    pending_repeat = 1
        return digits
    
    # Hour words 1-12 (Hindi, Romanized Hindi, English, English-in-Devanagari, Bengali). Nukta-free keys.
    _HOUR_WORDS = {
        'एक': 1, 'दो': 2, 'तीन': 3, 'चार': 4, 'पांच': 5, 'पाँच': 5, 'पंच': 5, 'पाच': 5, 'छह': 6, 'छः': 6,
        'छे': 6, 'छै': 6, 'छ': 6, 'सात': 7, 'आठ': 8, 'नौ': 9, 'दस': 10, 'ग्यारह': 11, 'ग्यारा': 11,
        'बारह': 12, 'बारा': 12,
        'ek': 1, 'do': 2, 'teen': 3, 'tin': 3, 'char': 4, 'chaar': 4, 'paanch': 5, 'panch': 5, 'pach': 5,
        'paach': 5, 'chhe': 6, 'che': 6, 'chhah': 6, 'cheh': 6, 'saat': 7, 'sat': 7, 'aath': 8, 'ath': 8,
        'nau': 9, 'das': 10, 'dus': 10, 'gyarah': 11, 'gyara': 11, 'barah': 12, 'bara': 12,
        'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8,
        'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12,
        'वन': 1, 'टू': 2, 'थ्री': 3, 'फोर': 4, 'फॉर': 4, 'फाइव': 5, 'फाईव': 5, 'सिक्स': 6, 'सेवन': 7,
        'एट': 8, 'नाइन': 9, 'नाईन': 9, 'टेन': 10, 'इलेवन': 11, 'ट्वेल्व': 12, 'ट्वेल्भ': 12,
        'এক': 1, 'দুই': 2, 'তিন': 3, 'চার': 4, 'পাঁচ': 5, 'ছয়': 6, 'সাত': 7, 'আট': 8, 'নয়': 9,
        'দশ': 10, 'এগারো': 11, 'বারো': 12,
    }
    _MINUTE_WORDS = {
        'पंद्रह': 15, 'पन्द्रह': 15, 'बीस': 20, 'पच्चीस': 25, 'तीस': 30, 'पैंतीस': 35, 'चालीस': 40,
        'पैंतालीस': 45, 'पचास': 50, 'पचपन': 55,
        'pandrah': 15, 'bees': 20, 'tees': 30, 'chalis': 40, 'paintalis': 45, 'pachas': 50,
        'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50,
        'थर्टी': 30, 'फिफ्टीन': 15, 'फोर्टी': 40, 'फिफ्टी': 50,
    }
    # Fraction prefixes: साढ़े 4 = 4:30, सवा 4 = 4:15, पौने 5 = 4:45
    _HALF_WORDS = ('साढे', 'साड़े', 'साडे', 'sadhe', 'saadhe', 'sade', 'saade', 'साढ़े', 'half past')
    _QUARTER_PAST_WORDS = ('सवा', 'sawa', 'sava', 'quarter past')
    _QUARTER_TO_WORDS = ('पौने', 'पोने', 'paune', 'pone', 'quarter to')
    _TIME_MARKERS = ('बजे', 'बज', 'बजकर', 'बजेके', 'baje', 'bje', 'baj', 'bajkar', "o'clock", 'oclock',
                     'clock', 'टाइम', 'বাজে')
    
    # 24-hour spoken hours ("sixteen", "twenty one", "सोलह बजे", "solah baje")
    _EN_HOURS_24 = {
        'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7,
        'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11, 'twelve': 12, 'thirteen': 13,
        'fourteen': 14, 'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18,
        'nineteen': 19, 'twenty': 20,
    }
    _EN_UNITS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7,
                 'eight': 8, 'nine': 9}
    _EN_MINUTE_TENS = {'ten': 10, 'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14,
                       'fifteen': 15, 'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19,
                       'twenty': 20, 'thirty': 30, 'forty': 40, 'fourty': 40, 'fifty': 50}
    _HI_HOURS_24 = {
        'तेरह': 13, 'चौदह': 14, 'पंद्रह': 15, 'पन्द्रह': 15, 'सोलह': 16, 'सत्रह': 17, 'अठारह': 18,
        'उन्नीस': 19, 'बीस': 20, 'इक्कीस': 21, 'बाईस': 22, 'बाइस': 22, 'तेईस': 23, 'तेइस': 23,
        'terah': 13, 'tera': 13, 'chaudah': 14, 'chauda': 14, 'pandrah': 15, 'pandra': 15,
        'solah': 16, 'sola': 16, 'satrah': 17, 'satra': 17, 'atharah': 18, 'athara': 18,
        'unnis': 19, 'bees': 20, 'ikkis': 21, 'bais': 22, 'teis': 23,
    }
    
    @staticmethod
    def _parse_24h_time(padded: str) -> Optional[str]:
        """
        24-hour forms the 12-hour parser misses. Returns HH:MM or None (caller falls back).
        
        "1600" / "16" / "at 16" / "16 30" → 16:00 / 16:30
        "sixteen" / "sixteen hundred (hours)" / "sixteen thirty" → 16:00 / 16:30
        "twenty one" → 21:00, "nine hundred hours" → 09:00
        "सोलह बजे" / "solah baje" → 16:00
        Only the FIRST number in the sentence is considered, so "four fifteen" (4:15) and
        "चार बजकर बीस" (4:20) are left to the 12-hour parser.
        """
        import re
        B = BookingContextManager
        s = padded.replace('-', ' ')
        
        # Military "1600" / "0930" (4 digits, valid HH:MM)
        m = re.search(r'(?<![\d:])([01]\d|2[0-3])([0-5]\d)(?![\d:])', s)
        if m:
            return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}"
        
        tokens = s.split()
        markers = tuple(mk.replace('\u093c', '') for mk in B._TIME_MARKERS)
        hindi_12 = {k.replace('\u093c', '') for k in B._HOUR_WORDS}
        
        def en_minutes(rest):
            if not rest:
                return 0
            w = rest[0]
            if w.isdigit():
                return int(w) if len(w) == 2 and int(w) < 60 else 0
            if w in ('o', 'oh') and len(rest) > 1 and rest[1] in B._EN_UNITS:
                return B._EN_UNITS[rest[1]]
            if w in B._EN_MINUTE_TENS:
                value = B._EN_MINUTE_TENS[w]
                if value in (20, 30, 40, 50) and len(rest) > 1 and rest[1] in B._EN_UNITS:
                    value += B._EN_UNITS[rest[1]]
                return value
            return 0  # "hundred", "hours", "pm", nothing
        
        for i, tok in enumerate(tokens):
            rest = tokens[i + 1:]
            if tok[:1].isdigit() and not tok.isdigit():
                return None  # "16:00", "4pm" → handled by the regular parser
            if tok.isdigit():
                hour = int(tok)
                if 13 <= hour <= 23:
                    return f"{hour:02d}:{en_minutes(rest):02d}"
                return None  # 0-12 → normal 12-hour parsing
            if tok in B._EN_HOURS_24:
                hour = B._EN_HOURS_24[tok]
                if hour == 20 and rest and rest[0] in B._EN_UNITS and B._EN_UNITS[rest[0]] <= 3:
                    hour += B._EN_UNITS[rest[0]]  # "twenty one" → 21
                    rest = rest[1:]
                if 13 <= hour <= 23:
                    return f"{hour:02d}:{en_minutes(rest):02d}"
                if rest and rest[0] == 'hundred':
                    return f"{hour:02d}:00"  # "nine hundred hours" → 09:00
                return None
            if tok in B._HI_HOURS_24:
                # Hindi 15/20 are also minute words → only an hour when followed by बजे/baje
                if rest and rest[0].startswith(markers):
                    minute = 0
                    if len(rest) > 1:
                        nxt = rest[1]
                        minute = int(nxt) if nxt.isdigit() and int(nxt) < 60 else \
                            {k.replace('\u093c', ''): v for k, v in B._MINUTE_WORDS.items()}.get(nxt, 0)
                    return f"{B._HI_HOURS_24[tok]:02d}:{minute:02d}"
                return None
            if tok in hindi_12:
                return None  # 12-hour Hindi/Bengali word ("चार") → normal parsing
        return None
    
    @staticmethod
    def format_times_for_speech(text: str, language: str = 'en') -> str:
        """
        Rewrite clock times in a reply so TTS speaks them naturally.
        
        en: "16:00" / "16:00 pm" / "16:00 hours" / "1600 hours" / "sixteen hundred hours" → "4 PM",
            "09:30" → "9:30 AM", "12:00" → "12 PM"
        hi: "16:00" → "शाम 4 बजे", "10:30" → "सुबह 10 बजकर 30 मिनट"
        bn: "16:00" → "বিকেল 4টা"
        """
        import re
        if not text:
            return text
        B = BookingContextManager
        
        def spoken(hour: int, minute: int) -> str:
            h12 = hour % 12 or 12
            if language == 'hi':
                if 4 <= hour < 12:
                    period = 'सुबह'
                elif 12 <= hour < 16:
                    period = 'दोपहर'
                elif 16 <= hour < 20:
                    period = 'शाम'
                else:
                    period = 'रात'
                return f"{period} {h12} बजे" if not minute else f"{period} {h12} बजकर {minute} मिनट"
            if language == 'bn':
                if 4 <= hour < 12:
                    period = 'সকাল'
                elif 12 <= hour < 16:
                    period = 'দুপুর'
                elif 16 <= hour < 18:
                    period = 'বিকেল'
                elif 18 <= hour < 20:
                    period = 'সন্ধ্যা'
                else:
                    period = 'রাত'
                return f"{period} {h12}টা" if not minute else f"{period} {h12}টা {minute} মিনিট"
            ampm = 'AM' if hour < 12 else 'PM'
            return f"{h12} {ampm}" if not minute else f"{h12}:{minute:02d} {ampm}"
        
        def apply_suffix(hour: int, suffix: str) -> int:
            suffix = re.sub(r'[\s.]', '', (suffix or '').lower())
            if suffix == 'pm' and hour < 12:
                return hour + 12
            if suffix == 'am' and hour == 12:
                return 0
            return hour  # 24-hour value wins over a wrong "pm" ("16:00 pm")
        
        suffix_re = r'(?:\s*(a\.?\s?m\.?|p\.?\s?m\.?|hours|hrs|hr|o\'?clock|baje|बजे|বাজে|টা)(?![a-z]))?'
        
        # "16:00", "16:00 pm", "09:30:00", "16:00 hours", "16:00 बजे"
        def repl_clock(m):
            hour, minute = int(m.group(1)), int(m.group(2))
            out = spoken(apply_suffix(hour, m.group(3)), minute)
            # "...at 16:00 pm." → keep the sentence-ending full stop eaten by "p.m."
            after = m.string[m.end():m.end() + 2]
            if m.group(0).endswith('.') and (not after.strip() or after.strip()[:1].isupper()):
                out += '.'
            return out
        text = re.sub(r'(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?!\d)' + suffix_re,
                      repl_clock, text, flags=re.IGNORECASE)
        
        # "1600 hours" / "0930 hrs"
        text = re.sub(r'(?<![\d:])([01]\d|2[0-3])([0-5]\d)\s*(?:hours|hrs)\b',
                      lambda m: spoken(int(m.group(1)), int(m.group(2))), text, flags=re.IGNORECASE)
        
        # "sixteen hundred (hours)", "twenty one hundred hours", "sixteen thirty hours"
        hour_words = sorted(B._EN_HOURS_24, key=len, reverse=True)
        hour_alt = r'(twenty[\s-](?:one|two|three)|' + '|'.join(hour_words) + r')'
        minute_alt = r'(fifteen|thirty|forty[\s-]five|fourty[\s-]five|forty|fifty)'
        
        def word_hour(w):
            w = w.lower().replace('-', ' ')
            if w.startswith('twenty '):
                return 20 + B._EN_UNITS[w.split()[1]]
            return B._EN_HOURS_24[w]
        
        def word_minute(w):
            parts = w.lower().replace('-', ' ').split()
            return B._EN_MINUTE_TENS[parts[0]] + (B._EN_UNITS[parts[1]] if len(parts) > 1 else 0)
        
        text = re.sub(r'\b' + hour_alt + r'\s+hundred(?:\s+hours)?\b',
                      lambda m: spoken(word_hour(m.group(1)), 0), text, flags=re.IGNORECASE)
        text = re.sub(r'\b' + hour_alt + r'\s+' + minute_alt + r'\s+hours\b',
                      lambda m: spoken(word_hour(m.group(1)), word_minute(m.group(2))), text,
                      flags=re.IGNORECASE)
        return text
    
    @staticmethod
    def parse_spoken_time(text: str) -> Optional[str]:
        """
        Parse a spoken appointment time to HH:MM (24h).
        
        Handles "चार बजे" → 16:00, "सुबह दस बजे" → 10:00, "शाम पांच बजे" → 17:00,
        "साढ़े चार" → 16:30, "सवा ग्यारह" → 11:15, "पौने पांच" → 16:45, "डेढ़ बजे" → 13:30,
        "ढाई बजे" → 14:30, "4:30", "४ बजे", "char baje", "five pm", "चार बजकर तीस मिनट" → 16:30.
        
        Without sahayak words (सुबह/शाम/am/pm), hours 1-6 are taken as afternoon/evening
        (clinic hours), 7-11 as morning, 12 as noon.
        """
        import re
        if not text:
            return None
        trans = str.maketrans('०१२३४५६७८९০১২৩৪৫৬৭৮৯', '01234567890123456789')
        t = text.translate(trans).lower().replace('\u093c', '')  # strip nukta (ढ़ → ढ)
        t = re.sub(r"[,!?।\"]", ' ', t)
        t = re.sub(r'(\d)\s*[.:]\s*(\d{2})', r'\1:\2', t)  # "4.30" / "4 : 30" → 4:30
        t = re.sub(r'\b([ap])\s?\.\s?m\b\.?', r' \1m ', t)  # "a.m." / "p. m." → am / pm
        t = re.sub(r'\.(?!\d)', ' ', t)  # STT full stops ("Sixteen.", "Four.")
        padded = ' ' + re.sub(r'\s+', ' ', t).strip() + ' '
        
        # 24-hour answers first: "sixteen" → 16:00, "twenty one" → 21:00, "1600" → 16:00
        h24 = BookingContextManager._parse_24h_time(padded)
        if h24:
            return h24
        
        def has(words):
            return any(f" {w.replace(chr(0x93c), '')} " in padded or
                       (not w.isascii() and w.replace(chr(0x93c), '') in padded) for w in words)
        
        period = None
        if has(('सुबह', 'सवेरे', 'subah', 'subha', 'morning', 'am', 'a.m.', 'सकाल', 'সকাল')):
            period = 'am'
        elif has(('दोपहर', 'dopahar', 'dophar', 'afternoon', 'noon', 'দুপুর')):
            period = 'noon'
        elif has(('शाम', 'shaam', 'sham', 'evening', 'संध्या', 'pm', 'p.m.', 'সন্ধ্যা', 'বিকেল')):
            period = 'pm'
        elif has(('रात', 'raat', 'rat', 'night', 'রাত')):
            period = 'night'
        
        hour = minute = None
        tokens = padded.split()
        hour_words = {k.replace('\u093c', ''): v for k, v in BookingContextManager._HOUR_WORDS.items()}
        minute_words = {k.replace('\u093c', ''): v for k, v in BookingContextManager._MINUTE_WORDS.items()}
        markers = BookingContextManager._TIME_MARKERS
        
        # 1) explicit digits "4:30" / "16:00" / "4"
        m = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?!\d)', padded)
        if m:
            hour, minute = int(m.group(1)), int(m.group(2))
        else:
            # Hour = number (digit or word) right before a marker (बजे/baje), else the first number
            def as_hour(tok):
                if tok.isdigit():
                    return int(tok)
                return hour_words.get(tok)
            for i, tok in enumerate(tokens):
                if any(tok.startswith(mk.replace(chr(0x93c), '')) for mk in markers) and i > 0:
                    h = as_hour(tokens[i - 1])
                    if h is not None:
                        hour = h
                        # minutes after "बजकर": "बजकर तीस (मिनट)" / "bajkar 30"
                        if i + 1 < len(tokens):
                            nxt = tokens[i + 1]
                            minute = int(nxt) if nxt.isdigit() else minute_words.get(nxt)
                        break
            if hour is None:
                for i, tok in enumerate(tokens):
                    h = as_hour(tok)
                    if h is not None and 1 <= h <= 12:
                        hour = h
                        # "चार तीस" (4 30)
                        if i + 1 < len(tokens):
                            nxt = tokens[i + 1]
                            mm = int(nxt) if nxt.isdigit() and len(nxt) == 2 else minute_words.get(nxt)
                            if mm is not None:
                                minute = mm
                        break
            # डेढ़ (1:30) / ढाई (2:30) need no number word
            if hour is None and has(('डेढ', 'डेढ़', 'dedh', 'derh')):
                hour, minute = 1, 30
            elif hour is None and has(('ढाई', 'dhai', 'dhaai')):
                hour, minute = 2, 30
            if hour is not None and minute is None:
                if has(BookingContextManager._HALF_WORDS):
                    minute = 30
                elif has(BookingContextManager._QUARTER_PAST_WORDS):
                    minute = 15
                elif has(BookingContextManager._QUARTER_TO_WORDS):
                    hour, minute = (hour - 1) or 12, 45
        
        if hour is None or not (0 <= hour <= 23):
            return None
        minute = minute or 0
        if not (0 <= minute <= 59):
            minute = 0
        
        # 12h → 24h
        if hour <= 12:
            if period == 'am':
                hour = 0 if hour == 12 else hour
            elif period == 'noon':
                hour = hour if hour == 12 else (hour + 12 if hour <= 6 else hour)
            elif period in ('pm', 'night'):
                hour = hour if hour == 12 else hour + 12
            else:
                # No period word: clinic hours → 1-6 = afternoon/evening, 7-11 = morning, 12 = noon
                if 1 <= hour <= 6:
                    hour += 12
        return f"{hour:02d}:{minute:02d}"
    
    @staticmethod
    def parse_spoken_pin(text: str) -> Optional[str]:
        """Return a valid 6-digit Indian PIN (first digit 1-9) from digits or spoken words."""
        import re
        if not text:
            return None
        direct = re.search(r'(?<!\d)[1-9]\d{5}(?!\d)', text)
        if direct:
            return direct.group()
        digits = BookingContextManager.spoken_to_digits(text)
        if len(digits) == 6 and digits[0] != '0':
            return digits
        return None
    
    @staticmethod
    def validate_field_value(field_name: str, value: Any) -> Tuple[bool, Optional[str]]:
        """
        Validate extracted field value
        
        Args:
            field_name: Field name
            value: Extracted value
        
        Returns:
            Tuple: (is_valid, error_message)
        """
        
        try:
            if field_name == 'patient_name':
                # 🔥 PHASE 7 FIX: Accept Indian language names with Devanagari punctuation
                if not isinstance(value, str):
                    return False, "Name must be a string"
                
                import re
                
                # Strip Devanagari punctuation marks (।, ॥, etc.) and trailing noise
                cleaned_name = value.strip()
                # Remove Devanagari punctuation: । (danda), ॥ (double danda), etc.
                cleaned_name = re.sub(r'[।॥।।॥\.\,\!\?]+$', '', cleaned_name)  # Remove trailing punctuation
                cleaned_name = cleaned_name.strip()
                
                if len(cleaned_name) < 2:
                    return False, "Name must be at least 2 characters"
                
                if len(cleaned_name) > 100:
                    return False, "Name is too long (max 100 characters)"
                
                # Accept names with:
                # - All Unicode letters (Latin, Devanagari, Bengali, etc.)
                # - Devanagari/Indic combining marks (diacritics, vowel marks)
                # - Spaces, hyphens, apostrophes
                # Count invalid characters (anything that's NOT a letter, space, hyphen, apostrophe, or Indic combining mark)
                invalid_char_count = sum(1 for c in cleaned_name 
                                        if not (c.isalpha() or c.isspace() or c in "-'" or 
                                               # Indic combining marks (0x0900-0x0954 for Devanagari, etc.)
                                               '\u0900' <= c <= '\u0954' or  # Devanagari combining marks
                                               '\u0980' <= c <= '\u09FE' or  # Bengali combining marks
                                               '\u0A00' <= c <= '\u0A7E' or  # Gujarati
                                               '\u0A80' <= c <= '\u0AFF' or  # Punjabi
                                               '\u0B00' <= c <= '\u0B7E' or  # Tamil
                                               '\u0B80' <= c <= '\u0BFF' or  # Telugu
                                               '\u0C00' <= c <= '\u0C7E' or  # Kannada
                                               '\u0C80' <= c <= '\u0CFF' or  # Malayalam
                                               '\u0D00' <= c <= '\u0D7E'))    # Odia
                
                # Allow if less than 20% are invalid chars (i.e., 80%+ are valid)
                if len(cleaned_name) > 0 and invalid_char_count > len(cleaned_name) * 0.2:
                    return False, f"Name contains too many special characters: {cleaned_name}"
                
                # Reject common sentence starters (English only)
                sentence_starts = ['my ', 'name ', 'called ', 'book', 'want', 'need', 'hello', 'yes', 'no', 'phone']
                if any(cleaned_name.lower().startswith(s) for s in sentence_starts):
                    return False, "Invalid name format - appears to be a sentence"
                
                logger.info(f"[BookingValidate] ✅ Patient name accepted: {cleaned_name} (cleaned from: {value})")
                return True, None
            
            elif field_name == 'patient_age':
                if isinstance(value, int) and 1 <= value <= 120:
                    return True, None
                return False, "Age must be between 1 and 120"
            
            elif field_name == 'patient_gender':
                if value in ['M', 'F', 'O']:
                    return True, None
                return False, "Gender must be M, F, or O"
            
            elif field_name == 'selected_service':
                if isinstance(value, dict) and all(k in value for k in ['type', 'id', 'name', 'price']):
                    return True, None
                return False, "Invalid service selection"
            
            elif field_name == 'preferred_date':
                # Should be YYYY-MM-DD format
                import re
                if re.match(r'\d{4}-\d{2}-\d{2}', str(value)):
                    return True, None
                return False, "Invalid date format"
            
            elif field_name == 'preferred_time':
                # Should be HH:MM format
                import re
                if re.match(r'\d{2}:\d{2}', str(value)):
                    return True, None
                return False, "Invalid time format"
            
            elif field_name == 'collection_mode':
                if value in ['home', 'center']:
                    return True, None
                return False, "Collection mode must be 'home' or 'center'"
            
            elif field_name == 'collection_address':
                if value == 'N/A':  # auto-filled after 3 failed attempts
                    return True, None
                if isinstance(value, str) and len(value) > 5:
                    return True, None
                return False, "Address must be at least 6 characters"
            
            elif field_name == 'collection_pin':
                if value == 'N/A':  # auto-filled after 3 failed attempts
                    return True, None
                if isinstance(value, str) and len(value) == 6 and value.isdigit():
                    return True, None
                return False, "PIN must be 6 digits"
            
            return True, None
        
        except Exception as e:
            logger.error(f"[BookingValidate] Error validating field: {e}")
            return False, f"Validation error: {str(e)}"
    
    @staticmethod
    def get_service_suggestion_response(
        booking_manager: BookingStateManager,
        language: str = 'en'
    ) -> str:
        """
        Generate response with service suggestions when extraction fails
        
        🔥 PHASE 2 FIX: When caller says "Book my appointment" (no service name),
        suggest available services to help them complete their request
        
        🔥 WRAPPED WITH FLASK APP CONTEXT: Prevents "Working outside application context" errors
        
        Args:
            booking_manager: BookingStateManager instance
            language: Language (en/hi/bn)
        
        Returns:
            Response text with service suggestions
        """
        from ..app import app
        
        # 🔥 CRITICAL: Wrap with Flask app context for database queries
        with app.app_context():
            try:
                services = []
                
                try:
                    from ..models import db, Test, Package
                    
                    # 🔥 FIX #2: Improved database query - get more tests and sort deterministically
                    popular_tests = db.session.query(Test).filter(
                        Test.tenant_id == booking_manager.state.tenant_id,
                        Test.active == True
                    ).order_by(
                        Test.name_en.asc()  # Deterministic order
                    ).limit(4).all()  # Get 4 tests for variety
                    
                    for test in popular_tests:
                        # Use multilingual name if available
                        name = test.name_en if language == 'en' else (
                            test.name_hi if language == 'hi' else test.name_bn
                        )
                        if name:
                            services.append(name)
                    
                    # Also get packages - sort deterministically
                    popular_packages = db.session.query(Package).filter(
                        Package.tenant_id == booking_manager.state.tenant_id,
                        Package.active == True
                    ).order_by(
                        Package.name.asc()  # Deterministic order
                    ).limit(3).all()  # Get 3 packages for variety
                    
                    for pkg in popular_packages:
                        services.append(pkg.name)
                
                except Exception as db_error:
                    logger.warning(f"[BookingContextManager] ⚠️  Database query failed: {db_error}")
                    # Use hardcoded fallback
                    services = []
                
                # Fallback suggestions if database didn't provide any
                if not services:
                    if language == 'hi':
                        services = ['ब्लड शुगर', 'सीटी स्कैन', 'अल्ट्रासाउंड', 'सीनियर केयर पैकेज']
                    elif language == 'bn':
                        services = ['রক্ত পরীক্ষা', 'সিটি স্কেন', 'আল্ট্রাসাউন্ড', 'সিনিয়র কেয়ার প্যাকেজ']
                    else:
                        services = ['Blood Test', 'CT Scan', 'Ultrasound', 'Senior Care Package']
                
                # Format response based on language
                if language == 'hi':
                    if services:
                        service_list = ', '.join(services[:3])
                        return f"हमारे पास कई टेस्ट और पैकेज उपलब्ध हैं जैसे {service_list}, और भी बहुत कुछ। आप कौन सा बुक करना चाहते हैं?"
                    else:
                        return "कौन सा टेस्ट या स्वास्थ्य पैकेज आप बुक करना चाहते हैं? कृपया नाम बताएं।"
                
                elif language == 'bn':
                    if services:
                        service_list = ', '.join(services[:3])
                        return f"আমরা অনেক পরীক্ষা এবং প্যাকেজ অফার করি যেমন {service_list}, এবং আরও অনেক কিছু। আপনি কোনটি বুক করতে চান?"
                    else:
                        return "আপনি কোন পরীক্ষা বা স্বাস্থ্য প্যাকেজ বুক করতে চান? দয়া করে নাম বলুন।"
                
                else:  # English
                    if services:
                        service_list = ', '.join(services[:3])
                        return f"We offer several tests and packages including {service_list}, and more. Which one would you like to book?"
                    else:
                        return "Which test or health package would you like to book? Please tell me the name."
            
            except Exception as e:
                logger.error(f"[BookingContextManager] Error generating service suggestions: {e}")
                if language == 'hi':
                    return "कौन सा टेस्ट या पैकेज बुक करना चाहते हैं?"
                elif language == 'bn':
                    return "আপনি কোন পরীक्षा বা प্যাকেज बুক করতে চান?"
                else:
                    return "Which test or health package would you like to book?"

from typing import Tuple


def get_booking_context_manager() -> BookingContextManager:
    """Get singleton instance"""
    return BookingContextManager()
