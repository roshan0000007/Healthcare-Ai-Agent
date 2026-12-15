"""
Constants and field definitions for booking workflow

Defines field order, prompts, extractors, and configuration.
"""

from typing import Dict, Any, List
from .booking_models import BookingField, BookingPhase


# ============================================================
# FIELD COLLECTION ORDER
# ============================================================

BOOKING_FIELDS_ORDER = {
    "new_patient": [
        BookingField.SERVICE,
        BookingField.PATIENT_NAME,
        BookingField.PATIENT_AGE,
        BookingField.PATIENT_GENDER,
        BookingField.COLLECTION_MODE,
        BookingField.BOOKING_DATE,
        BookingField.BOOKING_TIME,
    ],
    "existing_patient": [
        BookingField.SERVICE,
        BookingField.COLLECTION_MODE,
        BookingField.BOOKING_DATE,
        BookingField.BOOKING_TIME,
    ],
}


# ============================================================
# PROMPTS FOR FIELD COLLECTION
# ============================================================

FIELD_PROMPTS: Dict[BookingField, Dict[str, str]] = {
    BookingField.SERVICE: {
        "en": "Which test or health package would you like to book?",
        "hi": "आप कौन सा टेस्ट या हेल्थ पैकेज बुक करना चाहते हैं?",
        "bn": "আপনি কোন পরীক্ষা বা স্বাস্থ্য প্যাকেজ বুক করতে চান?",
    },
    BookingField.PATIENT_NAME: {
        "en": "What is your name?",
        "hi": "आपका नाम क्या है?",
        "bn": "আপনার নাম কী?",
    },
    BookingField.PATIENT_AGE: {
        "en": "How old are you?",
        "hi": "आप कितने साल के हैं?",
        "bn": "আপনি কতবছর বয়সী?",
    },
    BookingField.PATIENT_GENDER: {
        "en": "Are you male, female, or other?",
        "hi": "क्या आप पुरुष, महिला या अन्य हैं?",
        "bn": "আপনি পুরুষ, মহিলা নাকি অন্যান্য?",
    },
    BookingField.COLLECTION_MODE: {
        "en": "Would you prefer collection at our center or at your home?",
        "hi": "क्या आप हमारे सेंटर पर या अपने घर पर कलेक्शन पसंद करेंगे?",
        "bn": "আপনি আমাদের কেন্দ্রে নাকি আপনার বাড়িতে সংগ্রহ করতে পছন্দ করেন?",
    },
    BookingField.COLLECTION_ADDRESS: {
        "en": "Please provide your complete address for home collection.",
        "hi": "कृपया होम कलेक्शन के लिए अपना पूरा पता दें।",
        "bn": "দয়া করে বাড়ি সংগ্রহের জন্য আপনার সম্পূর্ণ ঠিকানা প্রদান করুন।",
    },
    BookingField.COLLECTION_PIN: {
        "en": "What is your PIN code?",
        "hi": "आपका पिन कोड क्या है?",
        "bn": "আপনার পিন কোড কী?",
    },
    BookingField.BOOKING_DATE: {
        "en": "Which date would you prefer? For example: tomorrow, day after tomorrow, or a specific date?",
        "hi": "आप कौन सी तारीख पसंद करेंगे? उदाहरण के लिए: कल, परसों, या कोई विशेष तारीख?",
        "bn": "আপনি কোন তারিখ পছন্দ করবেন? উদাহরণস্বরূপ: আগামীকাল, পরের দিন, বা একটি নির্দিষ্ট তারিখ?",
    },
    BookingField.BOOKING_TIME: {
        "en": "What time would you prefer? Morning, afternoon, or evening?",
        "hi": "आप कौन सा समय पसंद करेंगे? सुबह, दोपहर, या शाम?",
        "bn": "আপনি কোন সময় পছন্দ করবেন? সকাল, দুপুর, বা সন্ধ্যা?",
    },
}


# ============================================================
# PHASE TRANSITIONS
# ============================================================

BOOKING_PHASES: Dict[BookingPhase, Dict[str, Any]] = {
    BookingPhase.GREETING: {
        "description": "Initial greeting",
        "next_phase": BookingPhase.SERVICE_SELECTION,
    },
    BookingPhase.SERVICE_SELECTION: {
        "description": "User provides service (test/package)",
        "next_phase": BookingPhase.PATIENT_IDENTIFICATION,
        "field": BookingField.SERVICE,
    },
    BookingPhase.PATIENT_IDENTIFICATION: {
        "description": "Check if existing patient",
        "next_phase": BookingPhase.COLLECTION_MODE,  # Skip demographics if existing
    },
    BookingPhase.PATIENT_DEMOGRAPHICS: {
        "description": "Collect name, age, gender (new patients only)",
        "next_phase": BookingPhase.COLLECTION_MODE,
        "fields": [BookingField.PATIENT_NAME, BookingField.PATIENT_AGE, BookingField.PATIENT_GENDER],
    },
    BookingPhase.COLLECTION_MODE: {
        "description": "At center or home?",
        "next_phase": BookingPhase.DATE_SELECTION,
        "field": BookingField.COLLECTION_MODE,
    },
    BookingPhase.COLLECTION_ADDRESS: {
        "description": "Collect home delivery address (if home mode)",
        "next_phase": BookingPhase.DATE_SELECTION,
        "fields": [BookingField.COLLECTION_ADDRESS, BookingField.COLLECTION_PIN],
    },
    BookingPhase.DATE_SELECTION: {
        "description": "Which date?",
        "next_phase": BookingPhase.SLOT_SELECTION,
        "field": BookingField.BOOKING_DATE,
    },
    BookingPhase.SLOT_SELECTION: {
        "description": "Which time slot?",
        "next_phase": BookingPhase.REVIEW_AND_CONFIRM,
        "field": BookingField.BOOKING_TIME,
    },
    BookingPhase.REVIEW_AND_CONFIRM: {
        "description": "Confirm all details",
        "next_phase": BookingPhase.BOOKING_COMPLETE,
    },
    BookingPhase.BOOKING_COMPLETE: {
        "description": "Booking saved to database",
        "next_phase": None,
    },
    BookingPhase.BOOKING_FAILED: {
        "description": "Error occurred",
        "next_phase": None,
    },
}


# ============================================================
# FIELD EXTRACTORS MAPPING
# ============================================================
# Maps BookingField to extractor function name in booking_context_extractor.py

FIELD_EXTRACTORS: Dict[BookingField, str] = {
    BookingField.SERVICE: "extract_service",
    BookingField.PATIENT_NAME: "extract_patient_name",
    BookingField.PATIENT_AGE: "extract_patient_age",
    BookingField.PATIENT_GENDER: "extract_patient_gender",
    BookingField.COLLECTION_MODE: "extract_collection_mode",
    BookingField.COLLECTION_ADDRESS: "extract_collection_address",
    BookingField.COLLECTION_PIN: "extract_collection_pin",
    BookingField.BOOKING_DATE: "extract_booking_date",
    BookingField.BOOKING_TIME: "extract_booking_time",
}


# ============================================================
# COLLECTION MODE VALUES
# ============================================================

COLLECTION_MODES = {
    "center": {
        "en": "At collection center",
        "hi": "कलेक्शन सेंटर पर",
        "bn": "সংগ্রহ কেন্দ্রে",
    },
    "home": {
        "en": "At home",
        "hi": "घर पर",
        "bn": "বাড়িতে",
    },
}


# ============================================================
# GENDER VALUES
# ============================================================

GENDER_VALUES = {
    "M": {"en": "Male", "hi": "पुरुष", "bn": "পুরুষ"},
    "F": {"en": "Female", "hi": "महिला", "bn": "মহিলা"},
    "O": {"en": "Other", "hi": "अन्य", "bn": "অন্যান্য"},
}


# ============================================================
# DATE/TIME PATTERNS
# ============================================================

# Common relative date phrases
RELATIVE_DATE_PATTERNS = {
    "hi": {
        "आज": 0,           # Today
        "आज": 0,
        "कल": 1,            # Tomorrow
        "परसों": 2,         # Day after tomorrow
        "अगला": 1,         # Next (default to tomorrow)
        "अगले": 1,
    },
    "en": {
        "today": 0,
        "tomorrow": 1,
        "day after tomorrow": 2,
        "next": 1,
    },
}


# Common time slot phrases
TIME_SLOT_PATTERNS = {
    "hi": {
        "सुबह": {"start": 6, "end": 12},      # Morning
        "दोपहर": {"start": 12, "end": 17},    # Afternoon
        "शाम": {"start": 17, "end": 21},     # Evening
    },
    "en": {
        "morning": {"start": 6, "end": 12},
        "afternoon": {"start": 12, "end": 17},
        "evening": {"start": 17, "end": 21},
    },
}


# ============================================================
# VALIDATION RULES
# ============================================================

VALIDATION_RULES = {
    "patient_name": {
        "min_length": 2,
        "max_length": 100,
        "pattern": r"^[a-zA-Z\s\u0900-\u097F\u0980-\u009F]*$",  # Letters and spaces, Hindi/Bengali
    },
    "patient_age": {
        "min": 0,
        "max": 120,
    },
    "patient_gender": {
        "allowed": ["M", "F", "O"],
    },
    "collection_mode": {
        "allowed": ["center", "home"],
    },
    "collection_pin": {
        "min_length": 4,
        "max_length": 10,
        "pattern": r"^[0-9]*$",  # Digits only
    },
    "booking_date": {
        "min_days_ahead": 1,     # Must be at least tomorrow
        "max_days_ahead": 90,    # Cannot book more than 90 days ahead
    },
}


# ============================================================
# CONFIRMATION TEMPLATES
# ============================================================

CONFIRMATION_TEMPLATES = {
    "en": """
Booking Confirmation

Name: {patient_name}
Age: {patient_age}
Gender: {patient_gender}
Service: {service_name}
Date: {booking_date}
Time: {booking_time}
Collection: {collection_mode}
Reference: {booking_ref}

Total Amount: ₹{total_amount}

Your booking is confirmed. Thank you for choosing us!
    """,
    "hi": """
बुकिंग की पुष्टि

नाम: {patient_name}
आयु: {patient_age}
लिंग: {patient_gender}
सेवा: {service_name}
तारीख: {booking_date}
समय: {booking_time}
कलेक्शन: {collection_mode}
संदर्भ: {booking_ref}

कुल राशि: ₹{total_amount}

आपकी बुकिंग की पुष्टि हुई। हमें चुनने के लिए धन्यवाद!
    """,
}
