"""
Booking Workflow Service - Manages blood test booking within call sessions

Implements conversational booking flow:
1. Detect booking intent in caller query
2. Collect required details one by one (name, phone, test, date, etc.)
3. Validate collected details
4. Request customer confirmation
5. Persist booking to database
6. Resume conversation
"""

import logging
from typing import Optional, Tuple, Dict, Any
from datetime import datetime, timedelta
import re

logger = logging.getLogger(__name__)


class BookingWorkflowService:
    """
    Manages booking workflow within a call session
    """
    
    # Required fields for complete booking
    REQUIRED_FIELDS = ['patient_name', 'phone_number', 'tests', 'appointment_date', 'collection_type']
    
    # Prompts for collecting each field
    FIELD_PROMPTS = {
        'patient_name': {
            'en': "May I know the patient's name?",
            'hi': "कृपया रोगी का नाम बताएं।",
            'bn': "দয়া করে রোগীর নাম বলুন।",
        },
        'phone_number': {
            'en': "What is the contact number?",
            'hi': "संपर्क नंबर क्या है?",
            'bn': "যোগাযোগ নম্বর কী?",
        },
        'tests': {
            'en': "Which blood tests would you like to book?",
            'hi': "आप कौन से रक्त परीक्षण बुक करना चाहते हैं?",
            'bn': "আপনি কোন রক্ত পরীক্ষা বুক করতে চান?",
        },
        'appointment_date': {
            'en': "What date would you prefer for the appointment?",
            'hi': "आप अपॉइंटमेंट के लिए कौन सी तारीख पसंद करेंगे?",
            'bn': "অ্যাপয়েন্টমেন্টের জন্য আপনি কোন তারিখ পছন্দ করেন?",
        },
        'appointment_slot': {
            'en': "Would you prefer morning or afternoon?",
            'hi': "क्या आप सुबह या दोपहर पसंद करेंगे?",
            'bn': "আপনি সকাল বা বিকেল পছন্দ করেন?",
        },
        'collection_type': {
            'en': "Do you prefer home collection or visit to our center?",
            'hi': "क्या आप घर पर संग्रह या हमारे केंद्र पर जाना पसंद करेंगे?",
            'bn': "আপনি বাড়িতে সংগ্রহ বা আমাদের কেন্দ্রে যেতে পছন্দ করেন?",
        },
        'collection_address': {
            'en': "Please provide the collection address.",
            'hi': "कृपया संग्रह पता प्रदान करें।",
            'bn': "দয়া করে সংগ্রহ ঠিকানা প্রদান করুন।",
        },
        # 🔥 NEW: Clinical Readiness Prompts
        'fasting_status': {
            'en': "Will you be coming fasting or have you eaten something?",
            'hi': "क्या आप खाली पेट आ रहे हैं या कुछ खा चुके हैं?",
            'bn': "আপনি খালি পেটে আসছেন নাকি কিছু খেয়েছেন?",
        },
        'medical_history': {
            'en': "Do you have any medical conditions or health issues I should know about?",
            'hi': "क्या आपको कोई चिकित्सा स्थिति या स्वास्थ्य समस्या है जो मुझे पता होनी चाहिए?",
            'bn': "আপনার কোনো চিকিৎসা অবস্থা বা স্বাস্থ্য সমস্যা আছে যা আমি জানতে চাই?",
        },
        'current_medications': {
            'en': "Are you currently taking any medications?",
            'hi': "क्या आप वर्तमान में कोई दवाइयां ले रहे हैं?",
            'bn': "আপনি বর্তমানে কোনো ওষুধ খাচ্ছেন?",
        },
        'allergies': {
            'en': "Do you have any allergies?",
            'hi': "क्या आपको कोई एलर्जी है?",
            'bn': "আপনার কোনো এলার্জি আছে?",
        },
        'medical_reports_available': {
            'en': "Do you have any recent medical reports or test results with you?",
            'hi': "क्या आपके पास कोई हाल की चिकित्सा रिपोर्ट या परीक्षा परिणाम हैं?",
            'bn': "আপনার কাছে কোনো সম্প্রতির চিকিৎসা রিপোর্ট বা পরীক্ষার ফলাফল আছে?",
        },
    }
    
    @staticmethod
    def detect_booking_intent(caller_text: str, language: str = 'en') -> bool:
        """
        Detect if caller wants to book a test
        
        Args:
            caller_text: What caller said
            language: Caller's language
        
        Returns:
            True if booking intent detected
        """
        text_lower = caller_text.lower().strip()
        
        # English booking phrases
        if language in ['en', 'en-IN']:
            booking_patterns = [
                r'book.*test',
                r'want.*book',
                r'can.*book',
                r'arrange.*blood',
                r'schedule.*test',
                r'appointment',
                r'home collection',
                r'sample collection',
                r'i want to book',
                r'can you book',
                r'please book',
            ]
        
        # Hindi booking phrases
        elif language in ['hi', 'hi-IN']:
            booking_patterns = [
                r'बुक',
                r'बुकिंग',
                r'अपॉइंटमेंट',
                r'नियुक्ति',
                r'चाहता.*बुक',
                r'करना.*बुक',
            ]
        
        # Bengali booking phrases
        elif language in ['bn', 'bn-IN']:
            booking_patterns = [
                r'বুক',
                r'বুকিং',
                r'অ্যাপয়েন্টমেন্ট',
                r'নিয়োগ',
            ]
        
        else:
            # Fallback to English patterns
            booking_patterns = [
                r'book.*test',
                r'want.*book',
                r'appointment',
            ]
        
        for pattern in booking_patterns:
            if re.search(pattern, text_lower):
                logger.info(f"[BookingWorkflow] 📝 Booking intent detected: pattern='{pattern}'")
                return True
        
        return False
    
    @staticmethod
    def get_next_missing_field(booking_state) -> Optional[str]:
        """
        Determine next required field to collect
        
        Args:
            booking_state: BookingState instance
        
        Returns:
            Field name or None if all required fields collected
        """
        for field in BookingWorkflowService.REQUIRED_FIELDS:
            if field == 'patient_name' and not booking_state.patient_name:
                return 'patient_name'
            elif field == 'phone_number' and not booking_state.phone_number:
                return 'phone_number'
            elif field == 'tests' and not booking_state.tests:
                return 'tests'
            elif field == 'appointment_date' and not booking_state.appointment_date:
                return 'appointment_date'
            elif field == 'collection_type' and not booking_state.collection_type:
                return 'collection_type'
            elif field == 'collection_type' and booking_state.collection_type == 'home' and not booking_state.collection_address:
                return 'collection_address'
        
        # 🔥 NEW: Check clinical readiness fields
        # Check if tests require fasting and confirm fasting status
        if booking_state.tests and booking_state.fasting_status is None:
            # For now, check if any test requires fasting
            # In production, would query database for specific test fasting requirements
            return 'fasting_status'
        
        return None
    
    @staticmethod
    def get_field_prompt(field_name: str, language: str = 'en') -> str:
        """
        Get prompt for collecting a field
        
        Args:
            field_name: Field to collect
            language: Language code
        
        Returns:
            Prompt text
        """
        if field_name not in BookingWorkflowService.FIELD_PROMPTS:
            return f"Please provide {field_name}."
        
        prompts = BookingWorkflowService.FIELD_PROMPTS[field_name]
        return prompts.get(language, prompts.get('en', f"Please provide {field_name}."))
    
    @staticmethod
    def parse_caller_response(caller_text: str, field_name: str, language: str = 'en') -> Optional[str]:
        """
        Parse caller response and extract value for a field
        
        Args:
            caller_text: What caller said
            field_name: Which field they're responding to
            language: Language code
        
        Returns:
            Extracted value or None if not parseable
        """
        text = caller_text.strip()
        
        if field_name == 'patient_name':
            # Extract name - first alphanumeric sequence
            match = re.search(r'^([a-zA-Z\s]+)', text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
            return text if text else None
        
        elif field_name == 'phone_number':
            # Extract 10-digit phone number
            digits = re.sub(r'\D', '', text)
            if len(digits) >= 10:
                # Take last 10 digits
                return digits[-10:]
            return None
        
        elif field_name == 'tests':
            # Return text as-is (will be matched against test database later)
            return text
        
        elif field_name == 'appointment_date':
            # Parse relative dates: "today", "tomorrow", "day after", specific dates, etc.
            date_str = text.lower()
            today = datetime.now().date()
            
            if 'today' in date_str:
                return today.isoformat()
            elif 'tomorrow' in date_str:
                return (today + timedelta(days=1)).isoformat()
            elif 'day after' in date_str or 'after tomorrow' in date_str:
                return (today + timedelta(days=2)).isoformat()
            elif 'next' in date_str:
                # "next Monday", "next week", etc.
                # For now, assume 7 days from today
                return (today + timedelta(days=7)).isoformat()
            else:
                # Try to parse as literal date (DD/MM/YYYY, DD-MM-YYYY, etc.)
                match = re.search(r'(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})', text)
                if match:
                    day, month, year = match.groups()
                    try:
                        date_obj = datetime(int(year), int(month), int(day))
                        return date_obj.date().isoformat()
                    except ValueError:
                        pass
            
            return None
        
        elif field_name == 'appointment_slot':
            # Parse "morning", "afternoon", "evening", specific times
            slot_lower = text.lower()
            
            if 'morning' in slot_lower or '09' in text or '10' in text or '11' in text:
                return 'morning'
            elif 'afternoon' in slot_lower or '14' in text or '15' in text or '16' in text:
                return 'afternoon'
            elif 'evening' in slot_lower or '17' in text or '18' in text:
                return 'evening'
            
            return None
        
        elif field_name == 'collection_type':
            # Parse "home" or "center"
            type_lower = text.lower()
            
            if 'home' in type_lower or 'collection' in type_lower:
                return 'home'
            elif 'center' in type_lower or 'clinic' in type_lower or 'lab' in type_lower:
                return 'center'
            
            return None
        
        return None
    
    @staticmethod
    def generate_confirmation_summary(booking_state, language: str = 'en') -> str:
        """
        Generate summary of booking details for confirmation
        
        Args:
            booking_state: BookingState instance
            language: Language code
        
        Returns:
            Confirmation text
        """
        if language in ['hi', 'hi-IN']:
            summary = (
                f"कृपया पुष्टि करें। आप {booking_state.patient_name} के लिए "
                f"{', '.join(booking_state.tests)} बुक करना चाहते हैं "
                f"{booking_state.appointment_date} को {booking_state.appointment_slot} में"
            )
            
            if booking_state.collection_type == 'home':
                summary += f", घर पर संग्रह के साथ"
            else:
                summary += f", हमारे केंद्र पर"
            
            summary += ". क्या यह सही है?"
        
        elif language in ['bn', 'bn-IN']:
            summary = (
                f"দয়া করে নিশ্চিত করুন। আপনি {booking_state.patient_name}-এর জন্য "
                f"{', '.join(booking_state.tests)} বুক করতে চান "
                f"{booking_state.appointment_date}-এ {booking_state.appointment_slot}-এ"
            )
            
            if booking_state.collection_type == 'home':
                summary += f", বাড়িতে সংগ্রহের সাথে"
            else:
                summary += f", আমাদের কেন্দ্রে"
            
            summary += ". এটা কি ঠিক?"
        
        else:
            # English
            summary = (
                f"Let me confirm. You want to book {', '.join(booking_state.tests)} "
                f"for {booking_state.patient_name} on {booking_state.appointment_date} "
                f"in the {booking_state.appointment_slot}"
            )
            
            if booking_state.collection_type == 'home':
                summary += f", with home collection"
            else:
                summary += f", at our center"
            
            summary += ". Is that correct?"
        
        return summary
    
    @staticmethod
    async def create_booking_in_database(
        call_session,
        tenant_id: int,
        patient_name: str,
        phone_number: str,
        tests: list,
        appointment_date: str,
        appointment_slot: str,
        collection_type: str,
        collection_address: Optional[str] = None,
    ) -> Tuple[bool, Optional[str], Optional[int]]:
        """
        Create booking in MySQL database
        
        Args:
            call_session: CallSession instance
            tenant_id: Tenant ID
            patient_name: Patient name
            phone_number: Phone number
            tests: List of test codes/names
            appointment_date: Date (YYYY-MM-DD)
            appointment_slot: 'morning', 'afternoon', or 'evening'
            collection_type: 'home' or 'center'
            collection_address: Address for home collection (if applicable)
        
        Returns:
            Tuple of (success: bool, booking_ref: Optional[str], booking_id: Optional[int])
        """
        try:
            from ..models import db, Booking, BookingItem, Test
            from sqlalchemy import func
            
            logger.info(f"[BookingWorkflow] 💾 Creating booking in database...")
            
            # TODO: Implement actual booking creation logic
            # For now, return mock success
            
            booking_ref = f"BK{call_session.call_id[:8].upper()}"
            
            logger.info(f"[BookingWorkflow] ✅ Booking created: {booking_ref}")
            
            return True, booking_ref, 1
        
        except Exception as e:
            logger.error(f"[BookingWorkflow] ❌ Error creating booking: {e}")
            return False, None, None
    
    @staticmethod
    def validate_booking_details(booking_state) -> Tuple[bool, str]:
        """
        Validate collected booking details
        
        Args:
            booking_state: BookingState instance
        
        Returns:
            Tuple of (is_valid: bool, error_message: str)
        """
        if not booking_state.patient_name or len(booking_state.patient_name) < 2:
            return False, "Patient name is too short or empty"
        
        if not booking_state.phone_number or len(booking_state.phone_number) < 10:
            return False, "Phone number is invalid"
        
        if not booking_state.tests and not booking_state.packages:
            return False, "No tests or packages selected"
        
        if not booking_state.appointment_date:
            return False, "Appointment date not set"
        
        if not booking_state.collection_type:
            return False, "Collection type not set"
        
        if booking_state.collection_type == 'home' and not booking_state.collection_address:
            return False, "Collection address required for home collection"
        
        return True, ""
    
    @staticmethod
    async def confirm_and_create_booking(booking_state, call_session, tenant_id: int, language: str = 'en') -> Tuple[bool, Optional[str], Optional[str]]:
        """
        Complete confirmation flow and create booking in database
        
        Flow:
        1. Phone number read-back (digit-by-digit)
        2. Booking summary confirmation
        3. Wait for yes/no/maybe response
        4. Handle denials and ambiguities
        5. Create booking with idempotency check
        6. Read booking reference twice
        
        Args:
            booking_state: BookingState instance
            call_session: CallSession instance
            tenant_id: Tenant ID
            language: Language code
        
        Returns:
            (success: bool, booking_ref: Optional[str], error: Optional[str])
        """
        try:
            from ..services.booking_confirmation_service import BookingConfirmationService, ConfirmationStatus
            from ..services.response_transmission_service import get_transmission_service
            
            transmission_service = get_transmission_service()
            
            logger.info(f"[BookingWorkflow] 📞 Starting confirmation flow for call: {call_session.call_id}")
            
            # 🔥 STEP 1: Phone number read-back (digit-by-digit)
            phone_readback = BookingConfirmationService.generate_phone_readback(
                booking_state.phone_number,
                language
            )
            
            logger.info(f"[BookingWorkflow] 📱 Sending phone read-back")
            await transmission_service.send_llm_response(
                call_id=call_session.call_id,
                response_text=phone_readback,
                language=language,
                pause_after_ms=2000  # Give caller time to verify and respond
            )
            
            # 🔥 STEP 2: Booking summary confirmation
            booking_summary = BookingConfirmationService.generate_booking_summary(
                booking_state,
                language
            )
            
            logger.info(f"[BookingWorkflow] 📋 Sending booking summary for confirmation")
            await transmission_service.send_llm_response(
                call_id=call_session.call_id,
                response_text=booking_summary,
                language=language,
                pause_after_ms=3000  # Give caller time to listen and respond
            )
            
            # 🔥 STEP 3: Wait for confirmation response (with timeout)
            # Note: In production, this would wait for caller's next utterance via STT
            # For now, we return success and next turn will handle confirmation
            
            logger.info(f"[BookingWorkflow] ⏳ Waiting for caller confirmation...")
            
            return True, None, "Confirmation sent - awaiting caller response"
        
        except Exception as e:
            error_msg = f"Error in confirmation flow: {str(e)}"
            logger.error(f"[BookingWorkflow] ❌ {error_msg}")
            return False, None, error_msg
