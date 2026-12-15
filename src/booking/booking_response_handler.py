"""
Booking Response Handler - Integration with TTS and voice pipeline

Handles:
- Generating appropriate responses for each booking stage
- Coordinating with TTS service
- RTP audio transmission
- Response lifecycle tracking
- Language-specific formatting
"""

import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

from .booking_models import (
    BookingPhase,
    BookingField,
    BookingSession,
    SlotInfo,
)
from .booking_constants import FIELD_PROMPTS
from .service_catalog_service import ServiceCatalogService
from .slot_availability_service import SlotAvailabilityService

logger = logging.getLogger(__name__)


class BookingResponseHandler:
    """Generates and handles booking workflow responses"""
    
    @staticmethod
    def generate_field_prompt(
        booking_session: BookingSession,
        field: BookingField,
        retry: bool = False,
        error_message: Optional[str] = None,
    ) -> str:
        """
        Generate prompt for collecting a specific field
        
        Args:
            booking_session: Current booking session
            field: BookingField to collect
            retry: True if this is a retry after validation failure
            error_message: Validation error message if retry
        
        Returns:
            Prompt text in appropriate language
        """
        booking_state = booking_session.booking_state
        language = booking_state.language
        
        # Get base prompt
        prompts = FIELD_PROMPTS.get(field, {})
        prompt = prompts.get(language, prompts.get("en", ""))
        
        # Add context for retry
        if retry and error_message:
            if language == "hi":
                prompt = f"मुझे समझ नहीं आया ({error_message}). {prompt}"
            elif language == "bn":
                prompt = f"আমি বুঝতে পারিনি ({error_message}). {prompt}"
            else:
                prompt = f"I didn't understand ({error_message}). {prompt}"
        
        logger.info(f"[BookingResponseHandler] Generated prompt for {field.value}: {prompt[:60]}")
        return prompt
    
    @staticmethod
    def generate_service_selection_response(
        booking_session: BookingSession,
        service_hints: list = None,
    ) -> str:
        """
        Generate response for service selection with suggestions
        
        Args:
            booking_session: Current booking session
            service_hints: Extracted service hints (optional)
        
        Returns:
            Response text with service suggestions
        """
        booking_state = booking_session.booking_state
        language = booking_state.language
        
        if language == "hi":
            response = "हमारे पास कई प्रकार के टेस्ट और पैकेज हैं:\n"
            response += "• कंप्लीट ब्लड काउंट (CBC)\n"
            response += "• थायराइड प्रोफाइल\n"
            response += "• लिपिड प्रोफाइल\n"
            response += "• डायबिटीज पैनल\n"
            response += "• हेल्थ चेकअप पैकेज\n"
            response += "कृपया अपना पसंदीदा टेस्ट या पैकेज चुनें।"
        elif language == "bn":
            response = "আমাদের কাছে বিভিন্ন ধরনের পরীক্ষা এবং প্যাকেজ রয়েছে:\n"
            response += "• সম্পূর্ণ রক্ত পরিসংখ্যান (CBC)\n"
            response += "• থাইরয়েড প্রোফাইল\n"
            response += "• লিপিড প্রোফাইল\n"
            response += "• ডায়াবেটিস প্যানেল\n"
            response += "• স্বাস্থ্য চেকআপ প্যাকেজ\n"
            response += "দয়া করে আপনার পছন্দের পরীক্ষা বা প্যাকেজ নির্বাচন করুন।"
        else:
            response = "We offer many tests and health packages including:\n"
            response += "• Complete Blood Count (CBC)\n"
            response += "• Thyroid Profile\n"
            response += "• Lipid Profile\n"
            response += "• Diabetes Panel\n"
            response += "• Health Checkup Packages\n"
            response += "Please let me know which test or package you'd like to book."
        
        logger.info(f"[BookingResponseHandler] Generated service selection response")
        return response
    
    @staticmethod
    def generate_slot_selection_response(
        booking_session: BookingSession,
        tenant_id: int,
    ) -> Tuple[str, list]:
        """
        Generate response for slot selection with available slots
        
        Args:
            booking_session: Current booking session
            tenant_id: Tenant ID
        
        Returns:
            Tuple of (response_text, available_slots_list)
        """
        booking_state = booking_session.booking_state
        language = booking_state.language
        
        if not booking_state.booking_date:
            if language == "hi":
                return "पहले तारीख चुनें।", []
            else:
                return "Please select a date first.", []
        
        # Get available slots for selected date
        success, slots, error = SlotAvailabilityService.get_available_slots(
            tenant_id=tenant_id,
            booking_date=booking_state.booking_date,
            collection_type=booking_state.collection_mode or "center",
        )
        
        if not success or not slots:
            if language == "hi":
                return f"चुनी गई तारीख पर कोई स्लॉट उपलब्ध नहीं है। कृपया दूसरी तारीख चुनें।", []
            else:
                return f"No slots available for the selected date. Please choose another date.", []
        
        # Build slot list response
        if language == "hi":
            response = f"यहां {booking_state.booking_date.strftime('%d-%m-%Y')} के लिए उपलब्ध स्लॉट हैं:\n"
        elif language == "bn":
            response = f"এখানে {booking_state.booking_date.strftime('%d-%m-%Y')} এর জন্য উপলব্ধ স্লট রয়েছে:\n"
        else:
            response = f"Available slots for {booking_state.booking_date.strftime('%m-%d-%Y')}:\n"
        
        for i, slot in enumerate(slots, 1):
            time_str = slot.time.strftime("%I:%M %p")  # 09:00 AM format
            response += f"{i}. {time_str}\n"
        
        if language == "hi":
            response += "कृपया अपना पसंदीदा समय चुनें (1 से {}) में से।".format(len(slots))
        elif language == "bn":
            response += "দয়া করে আপনার পছন্দের সময় নির্বাচন করুন (1 থেকে {} পর্যন্ত)।".format(len(slots))
        else:
            response += "Please choose your preferred time slot (1 to {}).".format(len(slots))
        
        return response, slots
    
    @staticmethod
    def generate_confirmation_response(
        booking_session: BookingSession,
    ) -> str:
        """
        Generate booking confirmation response
        
        Args:
            booking_session: Current booking session
        
        Returns:
            Confirmation message text
        """
        booking_state = booking_session.booking_state
        language = booking_state.language
        
        lines = []
        
        if language == "hi":
            lines.append("आपकी बुकिंग की पुष्टि:")
            if booking_state.patient.name:
                lines.append(f"• नाम: {booking_state.patient.name}")
            if booking_state.service_name:
                lines.append(f"• सेवा: {booking_state.service_name}")
            if booking_state.booking_date:
                lines.append(f"• तारीख: {booking_state.booking_date.strftime('%d-%m-%Y')}")
            if booking_state.selected_slot:
                lines.append(f"• समय: {booking_state.selected_slot.time.strftime('%H:%M')}")
            if booking_state.collection_mode:
                mode = "घर" if booking_state.collection_mode == "home" else "सेंटर"
                lines.append(f"• कलेक्शन: {mode}")
            lines.append("\nक्या यह सही है? हाँ कहें या बदलाव के लिए कहें।")
        
        elif language == "bn":
            lines.append("আপনার বুকিং নিশ্চিতকরণ:")
            if booking_state.patient.name:
                lines.append(f"• নাম: {booking_state.patient.name}")
            if booking_state.service_name:
                lines.append(f"• সেবা: {booking_state.service_name}")
            if booking_state.booking_date:
                lines.append(f"• তারিখ: {booking_state.booking_date.strftime('%d-%m-%Y')}")
            if booking_state.selected_slot:
                lines.append(f"• সময়: {booking_state.selected_slot.time.strftime('%H:%M')}")
            if booking_state.collection_mode:
                mode = "বাড়ি" if booking_state.collection_mode == "home" else "কেন্দ্র"
                lines.append(f"• সংগ্রহ: {mode}")
            lines.append("\nক্या এটি সঠিক? হ্যাঁ বলুন বা পরিবর্তনের জন্য বলুন।")
        
        else:
            lines.append("Your booking confirmation:")
            if booking_state.patient.name:
                lines.append(f"• Name: {booking_state.patient.name}")
            if booking_state.service_name:
                lines.append(f"• Service: {booking_state.service_name}")
            if booking_state.booking_date:
                lines.append(f"• Date: {booking_state.booking_date.strftime('%m-%d-%Y')}")
            if booking_state.selected_slot:
                lines.append(f"• Time: {booking_state.selected_slot.time.strftime('%H:%M')}")
            if booking_state.collection_mode:
                mode = "Home" if booking_state.collection_mode == "home" else "Collection Center"
                lines.append(f"• Collection: {mode}")
            lines.append("\nIs this correct? Say yes to confirm or tell me what to change.")
        
        return "\n".join(lines)
    
    @staticmethod
    def generate_success_response(
        booking_reference: str,
        booking_session: BookingSession,
    ) -> str:
        """
        Generate success response after booking is saved
        
        Args:
            booking_reference: Generated booking reference code
            booking_session: Completed booking session
        
        Returns:
            Success message text
        """
        booking_state = booking_session.booking_state
        language = booking_state.language
        
        if language == "hi":
            response = f"बहुत बढ़िया! आपकी बुकिंग सफलतापूर्वक पूरी हो गई।\n"
            response += f"आपका संदर्भ नंबर है: {booking_reference}\n"
            response += f"कृपया इस नंबर को अपने साथ रखें।\n"
            response += f"धन्यवाद!"
        
        elif language == "bn":
            response = f"চমৎকার! আপনার বুকিং সফলভাবে সম্পন্ন হয়েছে।\n"
            response += f"আপনার রেফারেন্স নম্বর: {booking_reference}\n"
            response += f"দয়া করে এই নম্বরটি সংরক্ষণ করুন।\n"
            response += f"ধন্যবাদ!"
        
        else:
            response = f"Perfect! Your booking has been confirmed successfully.\n"
            response += f"Your booking reference is: {booking_reference}\n"
            response += f"Please keep this number for your records.\n"
            response += f"Thank you!"
        
        logger.info(f"[BookingResponseHandler] Generated success response: {booking_reference}")
        return response
    
    @staticmethod
    def generate_error_response(
        error_message: str,
        booking_session: BookingSession,
    ) -> str:
        """
        Generate error/recovery response
        
        Args:
            error_message: Error description
            booking_session: Current booking session
        
        Returns:
            User-friendly error message
        """
        language = booking_session.booking_state.language
        
        if language == "hi":
            response = f"क्षमा करें, कुछ समस्या हुई: {error_message}\n"
            response += "कृपया बाद में पुनः प्रयास करें या सहायता के लिए कॉल करें।"
        
        elif language == "bn":
            response = f"দুঃখিত, একটি সমস্যা হয়েছে: {error_message}\n"
            response += "দয়া করে পরে আবার চেষ্টা করুন বা সহায়তার জন্য কল করুন।"
        
        else:
            response = f"I'm sorry, something went wrong: {error_message}\n"
            response += "Please try again later or call support for assistance."
        
        logger.warning(f"[BookingResponseHandler] Generated error response: {error_message}")
        return response
    
    @staticmethod
    def format_response_for_tts(
        text: str,
        language: str,
    ) -> str:
        """
        Format response text for optimal TTS synthesis
        
        Args:
            text: Response text
            language: Language code
        
        Returns:
            Formatted text suitable for TTS
        """
        # Remove special characters that might confuse TTS
        text = text.replace("•", "")
        text = text.replace("→", "")
        text = text.replace("✅", "")
        text = text.replace("❌", "")
        text = text.replace("⚠️", "")
        
        # Replace common abbreviations
        if language == "en":
            text = text.replace("CBC", "Complete Blood Count")
            text = text.replace("AM", "in the morning")
            text = text.replace("PM", "in the afternoon")
        
        # Clean up multiple newlines
        while "\n\n\n" in text:
            text = text.replace("\n\n\n", "\n\n")
        
        return text.strip()
    
    @staticmethod
    def should_wait_for_response(booking_phase: BookingPhase) -> bool:
        """
        Determine if we should wait for caller response after prompt
        
        Args:
            booking_phase: Current booking phase
        
        Returns:
            True if we should listen for response
        """
        # Phases that require caller input
        input_phases = {
            BookingPhase.SERVICE_SELECTION,
            BookingPhase.PATIENT_DEMOGRAPHICS,
            BookingPhase.COLLECTION_MODE,
            BookingPhase.COLLECTION_ADDRESS,
            BookingPhase.DATE_SELECTION,
            BookingPhase.SLOT_SELECTION,
            BookingPhase.REVIEW_AND_CONFIRM,
        }
        
        return booking_phase in input_phases


def get_booking_response_handler() -> type:
    """Get booking response handler class"""
    return BookingResponseHandler
