"""
Booking Confirmation Generator
Generates natural, professional confirmation messages
Formats dates/times naturally, includes prep instructions
Multilingual support (en/hi/bn)
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

from ..models import db, Test, Package, Slot

logger = logging.getLogger(__name__)


class BookingConfirmationGenerator:
    """
    Generates natural, professional booking confirmations
    
    Features:
    - Natural date/time formatting
    - Multilingual support
    - Preparation instructions
    - Professional, warm tone
    - Zero markdown/bullets (voice-friendly)
    """
    
    @staticmethod
    def generate_confirmation(
        booking_id: int,
        booking_ref: str,
        patient_name: str,
        service_name: str,
        service_type: str,
        date_obj,  # datetime.date object
        time_str: str,  # HH:MM format
        collection_mode: str,
        collection_address: Optional[str] = None,
        total_price: Optional[float] = None,
        language: str = 'en',
        include_prep: bool = True,
    ) -> str:
        """
        Generate complete booking confirmation message
        
        Args:
            booking_id: Booking ID
            booking_ref: Booking reference code
            patient_name: Patient name
            service_name: Test or package name
            service_type: 'test' or 'package'
            date_obj: datetime.date object
            time_str: Time in HH:MM format
            collection_mode: 'center' or 'home'
            collection_address: Address (if home)
            total_price: Total price
            language: Language (en/hi/bn)
            include_prep: Include prep instructions
        
        Returns:
            Confirmation message text
        """
        
        # Format date naturally
        date_text = BookingConfirmationGenerator._format_date_naturally(date_obj, language)
        
        # Format time naturally
        time_text = BookingConfirmationGenerator._format_time_naturally(time_str, language)
        
        # Format collection location
        location_text = BookingConfirmationGenerator._format_collection_location(
            collection_mode, collection_address, language
        )
        
        # Format price
        price_text = ""
        if total_price:
            price_text = BookingConfirmationGenerator._format_price(total_price, language)
        
        # Build main confirmation
        if language == 'en':
            confirmation = f"Perfect! Your appointment is confirmed. Here are the details. "
            confirmation += f"{patient_name}, your {service_name} has been booked for {date_text} at {time_text}. "
            confirmation += f"The collection will be {location_text}. "
            if price_text:
                confirmation += f"The total amount is {price_text}. "
            confirmation += f"Your booking reference is {booking_ref}. "
        
        elif language == 'hi':
            confirmation = f"बिल्कुल! आपकी अपॉइंटमेंट की पुष्टि हो गई है। यहाँ विवरण हैं। "
            confirmation += f"{patient_name}, आपका {service_name} {date_text} को {time_text} पर बुक हो गया है। "
            confirmation += f"संग्रह {location_text} होगा। "
            if price_text:
                confirmation += f"कुल राशि {price_text} है। "
            confirmation += f"आपका बुकिंग संदर्भ {booking_ref} है। "
        
        elif language == 'bn':
            confirmation = f"নিখুঁত! আপনার অ্যাপয়েন্টমেন্ট নিশ্চিত করা হয়েছে। এখানে বিবরণ রয়েছে। "
            confirmation += f"{patient_name}, আপনার {service_name} {date_text} এ {time_text} এ বুক করা হয়েছে। "
            confirmation += f"সংগ্রহ {location_text} হবে। "
            if price_text:
                confirmation += f"মোট পরিমাণ {price_text}। "
            confirmation += f"আপনার বুকিং রেফারেন্স {booking_ref}। "
        
        else:
            confirmation = f"Your appointment is confirmed. {service_name} on {date_text} at {time_text}. "
            if price_text:
                confirmation += f"Total: {price_text}. "
            confirmation += f"Reference: {booking_ref}. "
        
        # Add prep instructions if applicable
        if include_prep and service_type == 'test':
            prep = BookingConfirmationGenerator._get_prep_instructions(
                service_name, language
            )
            if prep:
                if language == 'en':
                    confirmation += f"Before your appointment, {prep}. "
                elif language == 'hi':
                    confirmation += f"अपनी अपॉइंटमेंट से पहले, {prep}। "
                elif language == 'bn':
                    confirmation += f"আপনার অ্যাপয়েন্টমেন্টের আগে, {prep}। "
        
        # Add follow-up message
        if language == 'en':
            confirmation += "If you need to reschedule or have any questions, please call us. Thank you for choosing us."
        elif language == 'hi':
            confirmation += "यदि आपको पुनर्निधारित करने की आवश्यकता है या कोई प्रश्न है, तो कृपया हमें कॉल करें। हमको चुनने के लिए धन्यवाद।"
        elif language == 'bn':
            confirmation += "যদি আপনাকে পুনর্নির্ধারণ করতে বা কোনো প্রশ্ন থাকে, তবে দয়া করে আমাদের কল করুন। আমাদের বেছে নেওয়ার জন্য ধন্যবাদ।"
        
        return confirmation
    
    @staticmethod
    def _format_date_naturally(date_obj, language: str = 'en') -> str:
        """Format date in natural language"""
        try:
            today = datetime.now().date()
            days_ahead = (date_obj - today).days
            
            if days_ahead == 0:
                if language == 'hi':
                    return "आज"
                elif language == 'bn':
                    return "আজ"
                else:
                    return "today"
            
            elif days_ahead == 1:
                if language == 'hi':
                    return "कल"
                elif language == 'bn':
                    return "আগামীকাল"
                else:
                    return "tomorrow"
            
            elif days_ahead == 2:
                if language == 'hi':
                    return "परसों"
                elif language == 'bn':
                    return "আগামীকালের পরের দিন"
                else:
                    return "day after tomorrow"
            
            else:
                # Format as date
                day_name = date_obj.strftime('%A')
                if language == 'hi':
                    day_names = {
                        'Monday': 'सोमवार', 'Tuesday': 'मंगलवार', 'Wednesday': 'बुधवार',
                        'Thursday': 'गुरुवार', 'Friday': 'शुक्रवार', 'Saturday': 'शनिवार',
                        'Sunday': 'रविवार'
                    }
                    day_name = day_names.get(day_name, day_name)
                    date_num = date_obj.strftime('%d %B')
                    return f"{day_name}, {date_num}"
                
                elif language == 'bn':
                    day_names = {
                        'Monday': 'সোমবার', 'Tuesday': 'মঙ্গলবার', 'Wednesday': 'বুধবার',
                        'Thursday': 'বৃহস্পতিবার', 'Friday': 'শুক্রবার', 'Saturday': 'শনিবার',
                        'Sunday': 'রবিবার'
                    }
                    day_name = day_names.get(day_name, day_name)
                    date_num = date_obj.strftime('%d %B')
                    return f"{day_name}, {date_num}"
                
                else:
                    return f"{day_name}, {date_obj.strftime('%d %B')}"
        
        except Exception as e:
            logger.error(f"[ConfirmationGen] Error formatting date: {e}")
            return date_obj.isoformat()
    
    @staticmethod
    def _format_time_naturally(time_str: str, language: str = 'en') -> str:
        """Format time in natural language"""
        try:
            # Parse HH:MM
            hour, minute = map(int, time_str.split(':'))
            
            # English format
            if language == 'en':
                am_pm = 'AM' if hour < 12 else 'PM'
                display_hour = hour if hour <= 12 else hour - 12
                if display_hour == 0:
                    display_hour = 12
                
                if minute == 0:
                    return f"{display_hour} {am_pm}"
                else:
                    return f"{display_hour}:{minute:02d} {am_pm}"
            
            # Hindi format
            elif language == 'hi':
                if hour < 12:
                    period = "सुबह"
                elif hour < 17:
                    period = "दोपहर"
                else:
                    period = "शाम"
                
                display_hour = hour if hour <= 12 else hour - 12
                if display_hour == 0:
                    display_hour = 12
                
                if minute == 0:
                    return f"{display_hour} बजे {period}"
                else:
                    return f"{display_hour}:{minute:02d} {period}"
            
            # Bengali format
            elif language == 'bn':
                if hour < 12:
                    period = "সকাল"
                elif hour < 17:
                    period = "দুপুর"
                else:
                    period = "সন্ধ্যা"
                
                display_hour = hour if hour <= 12 else hour - 12
                if display_hour == 0:
                    display_hour = 12
                
                if minute == 0:
                    return f"{display_hour}টা {period}"
                else:
                    return f"{display_hour}:{minute:02d} {period}"
            
            else:
                return time_str
        
        except Exception as e:
            logger.error(f"[ConfirmationGen] Error formatting time: {e}")
            return time_str
    
    @staticmethod
    def _format_collection_location(collection_mode: str, address: Optional[str],
                                   language: str = 'en') -> str:
        """Format collection location"""
        if collection_mode == 'home':
            if language == 'hi':
                return f"आपके घर पर, {address or ''}"
            elif language == 'bn':
                return f"আপনার বাড়িতে, {address or ''}"
            else:
                return f"at your home, {address or ''}"
        else:
            if language == 'hi':
                return "हमारे केंद्र पर"
            elif language == 'bn':
                return "আমাদের কেন্দ্রে"
            else:
                return "at our center"
    
    @staticmethod
    def _format_price(price: float, language: str = 'en') -> str:
        """Format price"""
        if language == 'hi':
            return f"₹{price:.2f}"
        elif language == 'bn':
            return f"₹{price:.2f}"
        else:
            return f"₹{price:.2f}"
    
    @staticmethod
    def _get_prep_instructions(service_name: str, language: str = 'en') -> Optional[str]:
        """Get preparation instructions for a service"""
        
        service_lower = service_name.lower()
        
        # Common prep instructions
        if any(term in service_lower for term in ['blood', 'fasting', 'glucose', 'sugar']):
            if language == 'hi':
                return "कम से कम 8 घंटे खाली पेट रहें"
            elif language == 'bn':
                return "কমপক্ষে 8 ঘন্টা খালি পেটে থাকুন"
            else:
                return "please keep your stomach empty for at least 8 hours"
        
        elif any(term in service_lower for term in ['urine', 'urinalysis']):
            if language == 'hi':
                return "सुबह का पहला नमूना लाएं"
            elif language == 'bn':
                return "সকালের প্রথম নমুনা নিয়ে আসুন"
            else:
                return "bring the first morning sample"
        
        elif any(term in service_lower for term in ['imaging', 'ultrasound', 'x-ray', 'ct', 'mri']):
            if language == 'hi':
                return "कोई विशेष तैयारी नहीं है"
            elif language == 'bn':
                return "কোনো বিশেष প্রস্তুতি নেই"
            else:
                return "no special preparation is required"
        
        return None


def get_booking_confirmation_generator() -> BookingConfirmationGenerator:
    """Get singleton instance"""
    return BookingConfirmationGenerator()
