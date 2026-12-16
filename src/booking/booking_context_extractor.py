"""
Field-specific context extraction for booking workflow

This module extracts individual fields (dates, times, services, demographics)
from caller responses using language-aware patterns and NLP.
"""

import re
from typing import Optional, List, Tuple
from datetime import datetime, date, timedelta
import logging

from .booking_models import (
    BookingField,
    FieldExtractionResult,
)
from .booking_constants import (
    RELATIVE_DATE_PATTERNS,
    TIME_SLOT_PATTERNS,
    GENDER_VALUES,
    COLLECTION_MODES,
    VALIDATION_RULES,
)

logger = logging.getLogger(__name__)


class BookingContextExtractor:
    """Extracts booking-specific fields from caller text"""
    
    # ================================================================
    # SERVICE EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_service(
        caller_text: str,
        language: str = "en",
        tenant_id: int = 1,
    ) -> FieldExtractionResult:
        """
        Extract service (test/package) name from caller text
        
        Args:
            caller_text: What caller said
            language: Language code (en, hi, etc.)
            tenant_id: Tenant ID for database lookup
        
        Returns:
            FieldExtractionResult with service info
        """
        logger.info(f"[BookingExtractor] Extracting SERVICE from: {caller_text[:50]}")
        
        # TODO: Import and use service_catalog_service to match against database
        # For now, return placeholder
        
        result = FieldExtractionResult(
            field=BookingField.SERVICE,
            value=caller_text.strip(),
            confidence=0.5,  # Low confidence until DB matching
            raw_text=caller_text,
        )
        
        logger.info(f"[BookingExtractor] SERVICE extraction: {result.value}")
        return result
    
    # ================================================================
    # PATIENT NAME EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_patient_name(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract patient name from caller text
        
        Args:
            caller_text: What caller said (e.g., "My name is Rajesh Kumar")
            language: Language code
        
        Returns:
            FieldExtractionResult with name
        """
        logger.info(f"[BookingExtractor] Extracting PATIENT_NAME from: {caller_text}")
        
        # Clean up common prefixes
        text = caller_text.strip()
        
        # Remove common prefixes (English)
        prefixes_en = ["my name is", "i am", "i'm", "call me", "my", "name"]
        for prefix in prefixes_en:
            if text.lower().startswith(prefix):
                text = text[len(prefix):].strip()
        
        # Remove common prefixes (Hindi)
        prefixes_hi = ["मेरा नाम है", "मैं हूँ", "मैं हूं", "बुलाइए", "नाम"]
        for prefix in prefixes_hi:
            if text.lower().startswith(prefix.lower()):
                text = text[len(prefix):].strip()
        
        # Validate name
        name = text.strip()
        if not name or len(name) < 2 or len(name) > 100:
            return FieldExtractionResult(
                field=BookingField.PATIENT_NAME,
                value=None,
                confidence=0.0,
                validation_error=f"Name must be 2-100 characters (got {len(name)})",
                raw_text=caller_text,
            )
        
        # Check if name contains only letters and spaces (basic validation)
        if not re.match(r"^[a-zA-Z\s\u0900-\u097F\u0980-\u009F]*$", name):
            return FieldExtractionResult(
                field=BookingField.PATIENT_NAME,
                value=None,
                confidence=0.3,
                validation_error="Name contains invalid characters",
                raw_text=caller_text,
            )
        
        return FieldExtractionResult(
            field=BookingField.PATIENT_NAME,
            value=name,
            confidence=0.9,
            raw_text=caller_text,
        )
    
    # ================================================================
    # AGE EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_patient_age(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract patient age from caller text
        
        Args:
            caller_text: What caller said (e.g., "I'm 35 years old")
            language: Language code
        
        Returns:
            FieldExtractionResult with age
        """
        logger.info(f"[BookingExtractor] Extracting PATIENT_AGE from: {caller_text}")
        
        # Extract numbers
        numbers = re.findall(r'\d+', caller_text)
        
        if not numbers:
            return FieldExtractionResult(
                field=BookingField.PATIENT_AGE,
                value=None,
                confidence=0.0,
                validation_error="No age number found in response",
                raw_text=caller_text,
            )
        
        # Take first number (most likely the age)
        age = int(numbers[0])
        
        # Validate age
        if age < 0 or age > 120:
            return FieldExtractionResult(
                field=BookingField.PATIENT_AGE,
                value=None,
                confidence=0.0,
                validation_error=f"Age must be 0-120 (got {age})",
                raw_text=caller_text,
            )
        
        return FieldExtractionResult(
            field=BookingField.PATIENT_AGE,
            value=age,
            confidence=0.95,
            raw_text=caller_text,
        )
    
    # ================================================================
    # GENDER EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_patient_gender(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract patient gender from caller text
        
        Args:
            caller_text: What caller said (e.g., "I'm male")
            language: Language code
        
        Returns:
            FieldExtractionResult with gender (M/F/O)
        """
        logger.info(f"[BookingExtractor] Extracting PATIENT_GENDER from: {caller_text}")
        
        text_lower = caller_text.lower()
        
        # English patterns
        male_patterns = ["male", "man", "boy", "sir", "mister", "mr"]
        female_patterns = ["female", "woman", "girl", "madam", "ms", "mrs", "miss"]
        other_patterns = ["other", "prefer not"]
        
        # Hindi patterns
        if language in ["hi", "hinglish"]:
            male_patterns.extend(["पुरुष", "आदमी", "लड़का"])
            female_patterns.extend(["महिला", "औरत", "लड़की"])
            other_patterns.extend(["अन्य"])
        
        # Match patterns
        for pattern in male_patterns:
            if pattern in text_lower:
                return FieldExtractionResult(
                    field=BookingField.PATIENT_GENDER,
                    value="M",
                    confidence=0.95,
                    raw_text=caller_text,
                )
        
        for pattern in female_patterns:
            if pattern in text_lower:
                return FieldExtractionResult(
                    field=BookingField.PATIENT_GENDER,
                    value="F",
                    confidence=0.95,
                    raw_text=caller_text,
                )
        
        for pattern in other_patterns:
            if pattern in text_lower:
                return FieldExtractionResult(
                    field=BookingField.PATIENT_GENDER,
                    value="O",
                    confidence=0.95,
                    raw_text=caller_text,
                )
        
        return FieldExtractionResult(
            field=BookingField.PATIENT_GENDER,
            value=None,
            confidence=0.0,
            validation_error="Could not determine gender from response",
            raw_text=caller_text,
        )
    
    # ================================================================
    # COLLECTION MODE EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_collection_mode(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract collection mode (center or home)
        
        Args:
            caller_text: What caller said
            language: Language code
        
        Returns:
            FieldExtractionResult with mode (center/home)
        """
        logger.info(f"[BookingExtractor] Extracting COLLECTION_MODE from: {caller_text}")
        
        text_lower = caller_text.lower()
        
        # Center patterns
        center_patterns = ["center", "clinic", "lab", "hospital", "office", "premises"]
        if language in ["hi", "hinglish"]:
            center_patterns.extend(["सेंटर", "क्लिनिक", "लैब"])
        
        # Home patterns
        home_patterns = ["home", "house", "address", "doorstep", "deliver"]
        if language in ["hi", "hinglish"]:
            home_patterns.extend(["घर", "घर पर", "पता", "दरवाज़ा"])
        
        # Match patterns
        for pattern in center_patterns:
            if pattern in text_lower:
                return FieldExtractionResult(
                    field=BookingField.COLLECTION_MODE,
                    value="center",
                    confidence=0.95,
                    raw_text=caller_text,
                )
        
        for pattern in home_patterns:
            if pattern in text_lower:
                return FieldExtractionResult(
                    field=BookingField.COLLECTION_MODE,
                    value="home",
                    confidence=0.95,
                    raw_text=caller_text,
                )
        
        return FieldExtractionResult(
            field=BookingField.COLLECTION_MODE,
            value=None,
            confidence=0.0,
            validation_error="Could not determine collection mode",
            raw_text=caller_text,
        )
    
    # ================================================================
    # ADDRESS EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_collection_address(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract home collection address
        
        Args:
            caller_text: What caller said
            language: Language code
        
        Returns:
            FieldExtractionResult with address
        """
        logger.info(f"[BookingExtractor] Extracting COLLECTION_ADDRESS from: {caller_text}")
        
        # Clean up and validate address
        address = caller_text.strip()
        
        if len(address) < 10 or len(address) > 500:
            return FieldExtractionResult(
                field=BookingField.COLLECTION_ADDRESS,
                value=None,
                confidence=0.0,
                validation_error="Address too short or too long",
                raw_text=caller_text,
            )
        
        return FieldExtractionResult(
            field=BookingField.COLLECTION_ADDRESS,
            value=address,
            confidence=0.8,
            raw_text=caller_text,
        )
    
    # ================================================================
    # PIN CODE EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_collection_pin(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract PIN code from caller text
        
        Args:
            caller_text: What caller said
            language: Language code
        
        Returns:
            FieldExtractionResult with PIN code
        """
        logger.info(f"[BookingExtractor] Extracting COLLECTION_PIN from: {caller_text}")
        
        # Extract numbers
        numbers = re.findall(r'\d{4,10}', caller_text)
        
        if not numbers:
            return FieldExtractionResult(
                field=BookingField.COLLECTION_PIN,
                value=None,
                confidence=0.0,
                validation_error="No PIN code found",
                raw_text=caller_text,
            )
        
        # Take first number sequence that looks like a PIN
        pin = numbers[0]
        
        # Validate PIN length
        if len(pin) < 4 or len(pin) > 10:
            return FieldExtractionResult(
                field=BookingField.COLLECTION_PIN,
                value=None,
                confidence=0.0,
                validation_error=f"PIN must be 4-10 digits (got {len(pin)})",
                raw_text=caller_text,
            )
        
        return FieldExtractionResult(
            field=BookingField.COLLECTION_PIN,
            value=pin,
            confidence=0.9,
            raw_text=caller_text,
        )
    
    # ================================================================
    # DATE EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_booking_date(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract booking date from caller text
        
        Handles relative dates (कल, परसों) and absolute dates
        
        Args:
            caller_text: What caller said
            language: Language code
        
        Returns:
            FieldExtractionResult with date (YYYY-MM-DD)
        """
        logger.info(f"[BookingExtractor] Extracting BOOKING_DATE from: {caller_text}")
        
        text_lower = caller_text.lower()
        today = date.today()
        
        # Check relative date patterns
        patterns = RELATIVE_DATE_PATTERNS.get(language, {})
        for phrase, days_offset in patterns.items():
            if phrase.lower() in text_lower:
                booking_date = today + timedelta(days=days_offset)
                
                # Validate (not in past, not too far ahead)
                if booking_date >= today and (booking_date - today).days <= 90:
                    return FieldExtractionResult(
                        field=BookingField.BOOKING_DATE,
                        value=booking_date,
                        confidence=0.95,
                        raw_text=caller_text,
                    )
        
        # Try to extract explicit date (DD/MM/YYYY or DD-MM-YYYY)
        date_patterns = [
            r'(\d{1,2})[/-](\d{1,2})[/-](\d{4})',  # DD/MM/YYYY
            r'(\d{1,2})[/-](\d{1,2})',              # DD/MM (assume current month)
        ]
        
        for pattern in date_patterns:
            match = re.search(pattern, caller_text)
            if match:
                try:
                    if len(match.groups()) == 3:
                        day, month, year = match.groups()
                        booking_date = date(int(year), int(month), int(day))
                    else:
                        day, month = match.groups()
                        booking_date = date(today.year, int(month), int(day))
                    
                    # Validate
                    if booking_date >= today and (booking_date - today).days <= 90:
                        return FieldExtractionResult(
                            field=BookingField.BOOKING_DATE,
                            value=booking_date,
                            confidence=0.9,
                            raw_text=caller_text,
                        )
                except ValueError:
                    pass
        
        return FieldExtractionResult(
            field=BookingField.BOOKING_DATE,
            value=None,
            confidence=0.0,
            validation_error="Could not parse date from response",
            raw_text=caller_text,
        )
    
    # ================================================================
    # TIME EXTRACTION
    # ================================================================
    
    @staticmethod
    def extract_booking_time(caller_text: str, language: str = "en") -> FieldExtractionResult:
        """
        Extract booking time from caller text
        
        Handles time slots (morning, afternoon, evening) and specific times
        
        Args:
            caller_text: What caller said
            language: Language code
        
        Returns:
            FieldExtractionResult with time (HH:MM)
        """
        logger.info(f"[BookingExtractor] Extracting BOOKING_TIME from: {caller_text}")
        
        text_lower = caller_text.lower()
        
        # Check time slot patterns
        patterns = TIME_SLOT_PATTERNS.get(language, {})
        for phrase, time_range in patterns.items():
            if phrase.lower() in text_lower:
                # Return middle of time range
                middle_hour = (time_range["start"] + time_range["end"]) // 2
                time_str = f"{middle_hour:02d}:00"
                
                return FieldExtractionResult(
                    field=BookingField.BOOKING_TIME,
                    value=time_str,
                    confidence=0.8,
                    raw_text=caller_text,
                )
        
        # Try to extract explicit time (HH:MM or H:MM)
        time_pattern = r'(\d{1,2}):(\d{2})'
        match = re.search(time_pattern, caller_text)
        if match:
            hour, minute = match.groups()
            hour = int(hour)
            minute = int(minute)
            
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                time_str = f"{hour:02d}:{minute:02d}"
                return FieldExtractionResult(
                    field=BookingField.BOOKING_TIME,
                    value=time_str,
                    confidence=0.95,
                    raw_text=caller_text,
                )
        
        return FieldExtractionResult(
            field=BookingField.BOOKING_TIME,
            value=None,
            confidence=0.0,
            validation_error="Could not parse time from response",
            raw_text=caller_text,
        )


# ================================================================
# FACTORY FUNCTION
# ================================================================

def get_field_extractor(field: BookingField) -> callable:
    """Get the extraction function for a specific field"""
    extractors = {
        BookingField.SERVICE: BookingContextExtractor.extract_service,
        BookingField.PATIENT_NAME: BookingContextExtractor.extract_patient_name,
        BookingField.PATIENT_AGE: BookingContextExtractor.extract_patient_age,
        BookingField.PATIENT_GENDER: BookingContextExtractor.extract_patient_gender,
        BookingField.COLLECTION_MODE: BookingContextExtractor.extract_collection_mode,
        BookingField.COLLECTION_ADDRESS: BookingContextExtractor.extract_collection_address,
        BookingField.COLLECTION_PIN: BookingContextExtractor.extract_collection_pin,
        BookingField.BOOKING_DATE: BookingContextExtractor.extract_booking_date,
        BookingField.BOOKING_TIME: BookingContextExtractor.extract_booking_time,
    }
    
    return extractors.get(field)
