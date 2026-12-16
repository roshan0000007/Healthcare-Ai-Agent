"""
Booking Confirmation Service - Handles read-back confirmation, phone verification, and edge cases

Flow:
1. Generate full booking summary
2. Read back phone number digit-by-digit
3. Read back booking summary
4. Wait for confirmation (yes/no/maybe)
5. Handle edge cases (denial, timeout, ambiguity, language switching)
6. Create booking with idempotency checks
7. Read back booking reference twice
"""

import logging
from typing import Optional, Tuple, Dict
from enum import Enum
import asyncio

logger = logging.getLogger(__name__)


class ConfirmationStatus(str, Enum):
    """Confirmation statuses"""
    CONFIRMED = "confirmed"
    DENIED = "denied"
    AMBIGUOUS = "ambiguous"
    TIMEOUT = "timeout"
    NEEDS_CLARIFICATION = "needs_clarification"


class ConfirmationResult:
    """Result of confirmation attempt"""
    
    def __init__(self, status: str, booking_ref: Optional[str] = None, booking_id: Optional[int] = None,
                 message: str = "", error: Optional[str] = None):
        self.status = status
        self.booking_ref = booking_ref
        self.booking_id = booking_id
        self.message = message
        self.error = error
    
    def __repr__(self):
        return f"<ConfirmationResult status={self.status} ref={self.booking_ref}>"


class BookingConfirmationService:
    """
    Manages booking confirmation with multi-language support and edge case handling
    """
    
    @staticmethod
    def generate_phone_readback(phone_number: str, language: str = 'en') -> str:
        """
        Generate digit-by-digit phone number read-back
        
        Args:
            phone_number: Phone number (10 or 11 digits)
            language: Language code
        
        Returns:
            Natural language phone read-back
        """
        try:
            # Extract last 10 digits if needed
            digits = ''.join(filter(str.isdigit, phone_number))
            if len(digits) > 10:
                digits = digits[-10:]
            
            if language == 'hi':
                # Hindi digit names
                digit_names = {
                    '0': 'शून्य', '1': 'एक', '2': 'दो', '3': 'तीन', '4': 'चार',
                    '5': 'पाँच', '6': 'छः', '7': 'सात', '8': 'आठ', '9': 'नौ'
                }
                digit_words = [digit_names.get(d, d) for d in digits]
                return "आपका नंबर है: " + ", ".join(digit_words) + "। क्या यह सही है?"
            
            elif language == 'bn':
                # Bengali digit names
                digit_names = {
                    '0': 'শূন্য', '1': 'এক', '2': 'দুই', '3': 'তিন', '4': 'চার',
                    '5': 'পাঁচ', '6': 'ছয়', '7': 'সাত', '8': 'আট', '9': 'নয়'
                }
                digit_words = [digit_names.get(d, d) for d in digits]
                return "আপনার নম্বর হল: " + ", ".join(digit_words) + "। এটি কি সঠিক?"
            
            else:  # English
                # Spell out number slowly
                digit_names = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine']
                digit_words = [digit_names[int(d)] for d in digits]
                return "Your phone number is: " + ", ".join(digit_words) + ". Is that correct?"
        
        except Exception as e:
            logger.error(f"[Confirmation] ❌ Error generating phone readback: {e}")
            return f"Your phone number is: {phone_number}. Is that correct?"
    
    @staticmethod
    def generate_booking_summary(booking_state, language: str = 'en') -> str:
        """
        Generate comprehensive booking summary for confirmation
        
        Args:
            booking_state: BookingState instance
            language: Language code
        
        Returns:
            Natural language booking summary
        """
        try:
            if language == 'hi':
                summary = f"कृपया पुष्टि करें। "
                
                if booking_state.patient_name:
                    summary += f"आप {booking_state.patient_name} के लिए "
                
                if booking_state.tests:
                    summary += f"{', '.join(booking_state.tests)} "
                elif booking_state.packages:
                    summary += f"{', '.join(booking_state.packages)} "
                
                summary += f"बुक करना चाहते हैं "
                
                if booking_state.appointment_date:
                    summary += f"{booking_state.appointment_date} को "
                
                if booking_state.appointment_slot:
                    summary += f"{booking_state.appointment_slot} में"
                
                if booking_state.collection_type == 'home':
                    summary += f", घर पर संग्रह के साथ"
                elif booking_state.collection_type == 'center':
                    summary += f", हमारे केंद्र पर"
                
                if booking_state.fasting_status is not None:
                    if booking_state.fasting_status:
                        summary += ", खाली पेट आएंगे"
                    else:
                        summary += ", नाश्ता कर चुके हैं"
                
                summary += "। क्या यह सही है?"
            
            elif language == 'bn':
                summary = f"দয়া করে নিশ্চিত করুন। "
                
                if booking_state.patient_name:
                    summary += f"আপনি {booking_state.patient_name}-এর জন্য "
                
                if booking_state.tests:
                    summary += f"{', '.join(booking_state.tests)} "
                elif booking_state.packages:
                    summary += f"{', '.join(booking_state.packages)} "
                
                summary += f"বুক করতে চান "
                
                if booking_state.appointment_date:
                    summary += f"{booking_state.appointment_date}-এ "
                
                if booking_state.appointment_slot:
                    summary += f"{booking_state.appointment_slot}-এ"
                
                if booking_state.collection_type == 'home':
                    summary += f", বাড়িতে সংগ্রহের সাথে"
                elif booking_state.collection_type == 'center':
                    summary += f", আমাদের কেন্দ্রে"
                
                summary += "। এটা কি ঠিক?"
            
            else:  # English
                summary = "Let me confirm. "
                
                if booking_state.patient_name:
                    summary += f"You want to book "
                
                if booking_state.tests:
                    summary += f"{', '.join(booking_state.tests)} "
                elif booking_state.packages:
                    summary += f"{', '.join(booking_state.packages)} "
                
                summary += f"for {booking_state.patient_name or 'yourself'} "
                
                if booking_state.appointment_date:
                    summary += f"on {booking_state.appointment_date} "
                
                if booking_state.appointment_slot:
                    summary += f"in the {booking_state.appointment_slot}"
                
                if booking_state.collection_type == 'home':
                    summary += ", with home collection"
                elif booking_state.collection_type == 'center':
                    summary += ", at our center"
                
                if booking_state.fasting_status is not None:
                    if booking_state.fasting_status:
                        summary += ", and you'll be fasting"
                    else:
                        summary += ", and you've already eaten"
                
                summary += ". Is that correct?"
            
            logger.info(f"[Confirmation] 📋 Generated booking summary ({language})")
            return summary
        
        except Exception as e:
            logger.error(f"[Confirmation] ❌ Error generating booking summary: {e}")
            return "Please confirm your booking details."
    
    @staticmethod
    def parse_confirmation_response(caller_input: str, language: str = 'en') -> ConfirmationStatus:
        """
        Parse caller response to confirm/deny/clarify booking
        
        Args:
            caller_input: Caller's response (e.g., "yes", "correct", "no", "not sure")
            language: Language code
        
        Returns:
            ConfirmationStatus indicating caller's intent
        """
        try:
            text = caller_input.lower().strip()
            
            # Affirmative patterns
            affirmative_patterns = {
                'en': ['yes', 'yeah', 'correct', 'right', 'ok', 'okay', 'confirm', 'book it', 'go ahead', 'proceed'],
                'hi': ['हाँ', 'जी', 'ठीक', 'सही', 'बुक करो', 'अपॉइंटमेंट बुक करो', 'हाँ ठीक है'],
                'bn': ['হ্যাঁ', 'জী', 'ঠিক', 'সঠিক', 'বুক করুন', 'এগিয়ে যান', 'নিশ্চিত']
            }
            
            # Negative patterns
            negative_patterns = {
                'en': ['no', 'not', 'cancel', 'wrong', 'incorrect', 'mistake', 'nope', 'no booking'],
                'hi': ['नहीं', 'गलत', 'गलती', 'रद्द करो', 'मत बुक करो', 'बदल दो'],
                'bn': ['না', 'ভুল', 'ভুলটি', 'বাতিল করুন', 'বুক করবেন না', 'পরিবর্তন করুন']
            }
            
            # Ambiguous patterns (maybe, not sure, need clarification)
            ambiguous_patterns = {
                'en': ['maybe', 'not sure', 'unclear', 'confused', 'wait', 'hold on', 'something wrong', 'repeat', 'can you repeat'],
                'hi': ['शायद', 'निश्चित नहीं', 'अस्पष्ट', 'भ्रमित', 'दोहराओ', 'कुछ गलत', 'रुको'],
                'bn': ['হয়তো', 'নিশ্চিত নই', 'অস্পষ্ট', 'বিভ্রান্ত', 'অপেক্ষা করুন', 'কিছু ভুল']
            }
            
            # Check patterns
            lang_key = language if language in affirmative_patterns else 'en'
            
            for pattern in affirmative_patterns[lang_key]:
                if pattern in text:
                    logger.info(f"[Confirmation] ✅ Affirmative response detected: {text}")
                    return ConfirmationStatus.CONFIRMED
            
            for pattern in negative_patterns[lang_key]:
                if pattern in text:
                    logger.info(f"[Confirmation] ❌ Negative response detected: {text}")
                    return ConfirmationStatus.DENIED
            
            for pattern in ambiguous_patterns[lang_key]:
                if pattern in text:
                    logger.info(f"[Confirmation] ❓ Ambiguous response detected: {text}")
                    return ConfirmationStatus.AMBIGUOUS
            
            # Default to ambiguous if unclear
            logger.warning(f"[Confirmation] ⚠️ Unclear confirmation response: {text}")
            return ConfirmationStatus.NEEDS_CLARIFICATION
        
        except Exception as e:
            logger.error(f"[Confirmation] ❌ Error parsing confirmation: {e}")
            return ConfirmationStatus.NEEDS_CLARIFICATION
    
    @staticmethod
    def generate_booking_reference(call_id: str, tenant_id: int) -> str:
        """
        Generate unique booking reference
        
        Args:
            call_id: Call identifier
            tenant_id: Tenant ID
        
        Returns:
            Booking reference code (e.g., BK20241215000123)
        """
        try:
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
            # Format: BK + date + tenant_id + call_id suffix
            call_suffix = call_id[-6:].upper().replace('-', '')
            booking_ref = f"BK{timestamp}{call_suffix}"
            logger.info(f"[Confirmation] 📝 Generated booking reference: {booking_ref}")
            return booking_ref
        except Exception as e:
            logger.error(f"[Confirmation] ❌ Error generating booking reference: {e}")
            return f"BK{call_id[:12].upper()}"
    
    @staticmethod
    def generate_reference_readback(booking_ref: str, language: str = 'en') -> str:
        """
        Generate read-back text for booking reference
        Read twice slowly for clarity
        
        Args:
            booking_ref: Booking reference code
            language: Language code
        
        Returns:
            Read-back text for booking reference
        """
        try:
            if language == 'hi':
                return f"आपका बुकिंग संदर्भ है: {booking_ref}। कृपया इसे नोट करें। मैं दोबारा दोहराता हूँ: {booking_ref}।"
            elif language == 'bn':
                return f"আপনার বুকিং রেফারেন্স হল: {booking_ref}। দয়া করে এটি নোট করুন। আমি আবার বলছি: {booking_ref}।"
            else:  # English
                return f"Your booking reference is: {booking_ref}. Please note this down. Let me repeat: {booking_ref}."
        except Exception as e:
            logger.error(f"[Confirmation] ❌ Error generating reference readback: {e}")
            return f"Your booking reference is: {booking_ref}"
    
    @staticmethod
    def check_idempotency(call_id: str, slot_id: int) -> Tuple[bool, Optional[int], Optional[str]]:
        """
        Check if booking already exists for this call and slot (idempotency check)
        Prevents duplicate bookings from network retransmit
        
        Args:
            call_id: Call identifier
            slot_id: Slot ID
        
        Returns:
            (is_duplicate, existing_booking_id, existing_ref)
        """
        try:
            from ..models import db, Booking, CallLog
            from ..app import app
            
            # 🔥 PHASE 7 FIX: Wrap with Flask app context for database queries
            with app.app_context():
                # Find call log
                call_log = db.session.query(CallLog).filter(CallLog.call_id == call_id).first()
                if not call_log or not call_log.booking_id:
                    return False, None, None
                
                # Find existing booking
                existing_booking = db.session.query(Booking).filter(
                    Booking.id == call_log.booking_id,
                    Booking.slot_id == slot_id
                ).first()
                
                if existing_booking:
                    logger.info(f"[Confirmation] 🔄 Duplicate booking detected: booking_id={existing_booking.id}")
                    return True, existing_booking.id, existing_booking.reference_id
                
                return False, None, None
        
        except Exception as e:
            logger.error(f"[Confirmation] ⚠️ Error checking idempotency: {e}")
            return False, None, None
    
    @staticmethod
    def handle_denial(language: str = 'en') -> str:
        """
        Generate response when caller denies booking
        
        Args:
            language: Language code
        
        Returns:
            Response text
        """
        if language == 'hi':
            return "कोई समस्या नहीं। कौन सी जानकारी बदलनी है? या क्या आप अपॉइंटमेंट रद्द करना चाहते हैं?"
        elif language == 'bn':
            return "কোনো সমস্যা নেই। কোন তথ্য পরিবর্তন করতে চান? অথবা আপনি অ্যাপয়েন্টমেন্ট বাতিল করতে চান?"
        else:  # English
            return "No problem. What would you like to change? Or would you like to cancel the appointment?"
    
    @staticmethod
    def handle_ambiguity(language: str = 'en') -> str:
        """
        Generate response when caller is ambiguous/unclear
        
        Args:
            language: Language code
        
        Returns:
            Clarification request text
        """
        if language == 'hi':
            return "क्षमा करें, क्या आप पुष्टि कर सकते हैं? क्या आप यह अपॉइंटमेंट बुक करना चाहते हैं? हाँ या नहीं कहें।"
        elif language == 'bn':
            return "ক্ষমা করুন, আপনি কি নিশ্চিত করতে পারেন? আপনি কি এই অ্যাপয়েন্টমেন্ট বুক করতে চান? হ্যাঁ বা না বলুন।"
        else:  # English
            return "I'm sorry, could you please confirm? Do you want to proceed with this appointment? Please say yes or no."
    
    @staticmethod
    def handle_timeout(language: str = 'en') -> str:
        """
        Generate response when caller times out without responding
        
        Args:
            language: Language code
        
        Returns:
            Timeout handling text
        """
        if language == 'hi':
            return "क्षमा करें, क्या आप अभी भी वहाँ हैं? कृपया पुष्टि करें कि क्या आप अपॉइंटमेंट बुक करना चाहते हैं।"
        elif language == 'bn':
            return "দুঃখিত, আপনি কি এখনও আছেন? অনুগ্রহ করে নিশ্চিত করুন যে আপনি অ্যাপয়েন্টমেন্ট বুক করতে চান।"
        else:  # English
            return "Sorry, are you still there? Please confirm if you want to proceed with the booking."
    
    @staticmethod
    def handle_language_switch_during_confirmation(new_language: str, booking_state) -> str:
        """
        Handle language switch during confirmation
        Re-send confirmation in new language
        
        Args:
            new_language: New language code
            booking_state: BookingState instance
        
        Returns:
            Confirmation summary in new language
        """
        try:
            logger.info(f"[Confirmation] 🔄 Language switched during confirmation: → {new_language}")
            # Re-generate summary in new language
            return BookingConfirmationService.generate_booking_summary(booking_state, new_language)
        except Exception as e:
            logger.error(f"[Confirmation] ❌ Error handling language switch: {e}")
            return "Please confirm your booking."


def get_booking_confirmation_service() -> BookingConfirmationService:
    """Get singleton instance"""
    return BookingConfirmationService()
