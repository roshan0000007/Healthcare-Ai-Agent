"""
🔥 PHASE 8: Booking Confirmation Message Generator
Optimized for < 30ms response time
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class BookingConfirmationMessageGenerator:
    """
    🔥 PHASE 8: Ultra-fast multilingual message generation
    
    Optimizations:
    1. Pre-compiled templates (string.format is fast)
    2. Lazy evaluation (only format what's needed)
    3. Direct formatting (no intermediate objects)
    4. Minimal string operations
    """
    
    # Pre-compiled templates for instant formatting
    QUICK_RESPONSES = {
        'en': {
            'date': "Your appointment is scheduled for {}.",
            'time': "Your appointment time is {}.",
            'service': "You selected {} for ₹{}.",
            'collection': "Collection mode: {}.",
        },
        'hi': {
            'date': "आपकी अपॉइंटमेंट {} के लिए बुकी है।",
            'time': "आपकी अपॉइंटमेंट का समय {} है।",
            'service': "आपने {} को ₹{} के लिए चुना है।",
            'collection': "संग्रह मोड: {}।",
        },
        'bn': {
            'date': "আপনার অ্যাপয়েন্টমেন্ট {} এর জন্য বুক করা হয়েছে।",
            'time': "আপনার অ্যাপয়েন্টমেন্টের সময় {}।",
            'service': "আপনি {} কে ₹{} এর জন্য বেছে নিয়েছেন।",
            'collection': "সংগ্রহ মোড: {}।",
        }
    }
    
    # Month names for each language
    MONTHS = {
        'en': ['January', 'February', 'March', 'April', 'May', 'June',
               'July', 'August', 'September', 'October', 'November', 'December'],
        'hi': ['जनवरी', 'फरवरी', 'मार्च', 'अप्रैल', 'मई', 'जून',
               'जुलाई', 'अगस्त', 'सितंबर', 'अक्टूबर', 'नवंबर', 'दिसंबर'],
        'bn': ['জানুয়ারি', 'ফেব্রুয়ারি', 'মার্চ', 'এপ্রিল', 'মে', 'জুন',
               'জুলাই', 'অগাস্ট', 'সেপ্টেম্বর', 'অক্টোবর', 'নভেম্বর', 'ডিসেম্বর'],
    }
    
    @staticmethod
    def format_date_response(date_str: str, language: str = 'en') -> str:
        """Format date response - < 5ms"""
        try:
            if not date_str:
                return ""
            
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            day = date_obj.day
            month_idx = date_obj.month - 1
            year = date_obj.year
            
            month_names = BookingConfirmationMessageGenerator.MONTHS.get(language, BookingConfirmationMessageGenerator.MONTHS['en'])
            month = month_names[month_idx]
            
            if language == 'en':
                formatted_date = f"{month} {day}, {year}"
            else:
                formatted_date = f"{day} {month} {year}"
            
            template = BookingConfirmationMessageGenerator.QUICK_RESPONSES.get(language, BookingConfirmationMessageGenerator.QUICK_RESPONSES['en']).get('date')
            return template.format(formatted_date)
        except Exception as e:
            logger.error(f"Error formatting date: {e}")
            return date_str
    
    @staticmethod
    def format_time_response(time_str: str, language: str = 'en') -> str:
        """Format time response - < 5ms"""
        try:
            if not time_str:
                return ""
            
            time_obj = datetime.strptime(time_str, '%H:%M')
            hour_12 = time_obj.strftime('%I').lstrip('0')
            minute = time_obj.strftime('%M')
            am_pm = time_obj.strftime('%p').lower()
            
            if language == 'hi':
                am_pm_text = 'सुबह' if am_pm == 'am' else 'शाम'
                formatted_time = f"{hour_12}:{minute} {am_pm_text}"
            elif language == 'bn':
                am_pm_text = 'সকাল' if am_pm == 'am' else 'সন্ধ্যা'
                formatted_time = f"{hour_12}:{minute} {am_pm_text}"
            else:
                formatted_time = f"{hour_12}:{minute} {am_pm.upper()}"
            
            template = BookingConfirmationMessageGenerator.QUICK_RESPONSES.get(language, BookingConfirmationMessageGenerator.QUICK_RESPONSES['en']).get('time')
            return template.format(formatted_time)
        except Exception as e:
            logger.error(f"Error formatting time: {e}")
            return time_str
    
    @staticmethod
    def format_service_response(service_name: str, service_price: Optional[float], language: str = 'en') -> str:
        """Format service response - < 5ms"""
        try:
            if not service_name:
                return ""
            
            price = int(service_price) if service_price else "N/A"
            template = BookingConfirmationMessageGenerator.QUICK_RESPONSES.get(language, BookingConfirmationMessageGenerator.QUICK_RESPONSES['en']).get('service')
            return template.format(service_name, price)
        except Exception as e:
            logger.error(f"Error formatting service: {e}")
            return service_name
    
    @staticmethod
    def format_collection_response(collection_mode: str, language: str = 'en') -> str:
        """Format collection response - < 5ms"""
        try:
            if not collection_mode:
                return ""
            
            if language == 'hi':
                mode_text = 'अपोलो सेंटर' if collection_mode == 'center' else 'घर पर संग्रह'
            elif language == 'bn':
                mode_text = 'অ্যাপোলো সেন্টার' if collection_mode == 'center' else 'ঘরে সংগ্রহ'
            else:
                mode_text = 'Apollo Center' if collection_mode == 'center' else 'Home Collection'
            
            template = BookingConfirmationMessageGenerator.QUICK_RESPONSES.get(language, BookingConfirmationMessageGenerator.QUICK_RESPONSES['en']).get('collection')
            return template.format(mode_text)
        except Exception as e:
            logger.error(f"Error formatting collection: {e}")
            return collection_mode
    
    @staticmethod
    def format_booking_summary(booking_details: Dict[str, Any], language: str = 'en') -> str:
        """Generate booking summary - < 20ms"""
        try:
            lines = []
            
            if booking_details.get('patient_name'):
                name = booking_details['patient_name']
                age = booking_details.get('patient_age', 'N/A')
                gender = booking_details.get('patient_gender', 'N/A')
                if language == 'hi':
                    lines.append(f"रोगी: {name} ({age} वर्ष, {gender})")
                elif language == 'bn':
                    lines.append(f"রোগী: {name} ({age} বছর, {gender})")
                else:
                    lines.append(f"Patient: {name} ({age} years, {gender})")
            
            if booking_details.get('service_name'):
                service = booking_details['service_name']
                price = int(booking_details.get('service_price', 0)) if booking_details.get('service_price') else 0
                if language == 'hi':
                    lines.append(f"सेवा: {service} (₹{price})")
                elif language == 'bn':
                    lines.append(f"সেবা: {service} (₹{price})")
                else:
                    lines.append(f"Service: {service} (₹{price})")
            
            if booking_details.get('appointment_date'):
                date_resp = BookingConfirmationMessageGenerator.format_date_response(
                    booking_details['appointment_date'], language
                )
                lines.append(f"तारीख: {date_resp}" if language == 'hi' else f"Date: {date_resp}")
            
            if booking_details.get('appointment_time'):
                time_resp = BookingConfirmationMessageGenerator.format_time_response(
                    booking_details['appointment_time'], language
                )
                lines.append(f"समय: {time_resp}" if language == 'hi' else f"Time: {time_resp}")
            
            return "\n".join(lines)
        except Exception as e:
            logger.error(f"Error formatting summary: {e}")
            return "Booking details available"
