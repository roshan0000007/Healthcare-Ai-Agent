"""
Patient Lookup Service
Instantly queries MySQL patient table when call arrives
Handles tool-backed patient lookup + one-by-one new patient registration

🔥 TOOL-BACKED: lookup_patient_by_phone() invoked immediately on StasisStart
- Existing patients: skip patient intake, proceed to booking
- New patients: enforce mandatory one-by-one intake (name → age → gender → save to DB)
"""

import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

from ..models import db, Patient, Tenant
from ..db.utils import format_phone_number, validate_phone_number

logger = logging.getLogger(__name__)

# Filler words to reject for patient_name
FILLER_WORDS = {
    'en': ['ok', 'okay', 'yes', 'no', 'hello', 'hi', 'sure', 'alright', 'yeah', 'yup', 'nope', 'nah'],
    'hi': [
        # Devanagari script
        'हाँ', 'जी', 'ठीक', 'ठीक है', 'हा', 'नहीं', 'वाह', 'सुनो', 'सुना',
        # Latin transliteration (phonetic)
        'haan', 'ji', 'theek', 'ok', 'nahi', 'ha', 'wah', 'suno', 'suna', 'yes', 'nahi',
    ],
    'bn': [
        # Bengali script
        'হ্যাঁ', 'না', 'ঠিক', 'ঠিক আছে', 'হ্যালো', 'অলরাইট',
        # Latin transliteration (phonetic)
        'hyan', 'na', 'thik', 'thik ache', 'halo', 'alright', 'yes', 'no',
    ],
}

# Gender mapping for natural language inputs
GENDER_MAPPING = {
    'en': {
        'male': 'M', 'man': 'M', 'm': 'M', 'boy': 'M', 'mister': 'M', 'mr': 'M',
        'female': 'F', 'woman': 'F', 'f': 'F', 'girl': 'F', 'miss': 'F', 'ms': 'F', 'mrs': 'F',
        'other': 'O', 'o': 'O', 'transgender': 'O', 'non-binary': 'O',
    },
    'hi': {
        # Devanagari script
        'पुरुष': 'M', 'आदमी': 'M', 'लड़का': 'M',
        'महिला': 'F', 'औरत': 'F', 'लड़की': 'F',
        'अन्य': 'O',
        # Latin transliteration (phonetic)
        'purush': 'M', 'mard': 'M', 'ladka': 'M',
        'mahila': 'F', 'aurat': 'F', 'ladki': 'F',
        'anya': 'O',
    },
    'bn': {
        # Bengali script
        'পুরুষ': 'M', 'মানুষ': 'M', 'ছেলে': 'M',
        'নারী': 'F', 'মহিলা': 'F', 'মেয়ে': 'F',
        'অন্যান্য': 'O',
        # Latin transliteration (phonetic)
        'purush': 'M', 'manush': 'M', 'chele': 'M',
        'nari': 'F', 'mohila': 'F', 'meye': 'F',
        'onnanno': 'O',
    },
}


class PatientLookupResult:
    """Result of patient lookup"""
    
    def __init__(self, 
                 found: bool,
                 patient_id: Optional[int] = None,
                 uhid: Optional[str] = None,
                 name: Optional[str] = None,
                 phone: Optional[str] = None,
                 age: Optional[int] = None,
                 gender: Optional[str] = None,
                 error: Optional[str] = None):
        self.found = found
        self.patient_id = patient_id
        self.uhid = uhid  # 🔥 NEW: Include UHID in result
        self.name = name
        self.phone = phone
        self.age = age
        self.gender = gender  # M/F/O only
        self.error = error
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'found': self.found,
            'patient_id': self.patient_id,
            'uhid': self.uhid,
            'name': self.name,
            'phone': self.phone,
            'age': self.age,
            'gender': self.gender,
            'error': self.error,
        }


class PatientLookupService:
    """
    Service for patient lookup and registration
    
    Features:
    - 🔥 TOOL-BACKED: Instant lookup by phone number (E164 format) on StasisStart
    - Existing patients: found=True, returns full details including UHID
    - New patients: found=False, triggers mandatory one-by-one intake
    - New patient registration with UHID generation (APL<seq> format)
    - Gender/Age normalization from natural language input
    - Filler word rejection for patient names
    """
    
    @staticmethod
    def lookup_by_phone(caller_number: str, tenant_id: Optional[int] = None) -> PatientLookupResult:
        """
        🔥 TOOL-BACKED: Lookup existing patient by phone number
        
        🔥 MANDATORY: Called immediately on StasisStart after greeting completion
        🔥 PHASE 5 FIX: Wrapped with Flask app context to ensure database queries work
        
        Args:
            caller_number: Caller's phone number (preferably E164 format like +919876543210)
            tenant_id: Optional tenant ID for multi-tenant isolation
        
        Returns:
            PatientLookupResult with patient details if found (including UHID)
            - If existing patient: found=True, patient_id, uhid, name, age, gender populated
            - If new patient: found=False, error=None (this is expected for new patients)
        """
        try:
            from ..app import app
            
            # 🔥 CRITICAL: Wrap database query with Flask app context
            with app.app_context():
                # Validate and normalize phone number
                if not validate_phone_number(caller_number):
                    logger.warning(f"[PatientLookup] Invalid phone format: {caller_number}")
                    return PatientLookupResult(found=False, error="Invalid phone number format")
                
                # Normalize to E164
                normalized_phone = format_phone_number(caller_number)
                
                logger.info(f"[PatientLookup] 🔍 TOOL: lookup_patient_by_phone()")
                logger.info(f"[PatientLookup]    ├─ Input: {caller_number}")
                logger.info(f"[PatientLookup]    ├─ Normalized: {normalized_phone}")
                logger.info(f"[PatientLookup]    └─ Tenant: {tenant_id or 'default'}")
                
                # Query patient table by phone number
                query = Patient.query.filter_by(mobile_e164=normalized_phone)
                
                # If tenant_id provided, also filter by tenant
                if tenant_id:
                    query = query.filter_by(tenant_id=tenant_id)
                
                patient = query.first()
                
                if not patient:
                    logger.info(f"[PatientLookup] ℹ️  Patient NOT FOUND: {normalized_phone}")
                    logger.info(f"[PatientLookup]    → Status: NEW PATIENT (will trigger one-by-one intake)")
                    return PatientLookupResult(found=False)
                
                # Patient found - return ALL details including UHID
                logger.info(f"[PatientLookup] ✅ EXISTING PATIENT FOUND")
                logger.info(f"[PatientLookup]    ├─ ID: {patient.id}")
                logger.info(f"[PatientLookup]    ├─ UHID: {patient.uhid}")
                logger.info(f"[PatientLookup]    ├─ Name: {patient.name}")
                logger.info(f"[PatientLookup]    ├─ Age: {patient.age}")
                logger.info(f"[PatientLookup]    ├─ Gender: {patient.gender}")
                logger.info(f"[PatientLookup]    └─ Status: SKIP patient intake, proceed to booking")
                
                return PatientLookupResult(
                    found=True,
                    patient_id=patient.id,
                    uhid=patient.uhid,
                    name=patient.name,
                    phone=patient.mobile_e164,
                    age=patient.age,
                    gender=patient.gender,
                )
        
        except Exception as e:
            logger.error(f"[PatientLookup] ❌ Error: {e}")
            return PatientLookupResult(found=False, error=f"Lookup error: {str(e)}")
    
    @staticmethod
    def lookup_by_id(patient_id: int) -> PatientLookupResult:
        """
        Lookup patient by ID
        
        Args:
            patient_id: Patient ID
        
        Returns:
            PatientLookupResult with patient details
        """
        try:
            from ..app import app
            
            with app.app_context():
                logger.info(f"[PatientLookup] Looking up patient by ID: {patient_id}")
                
                patient = Patient.query.get(patient_id)
                
                if not patient:
                    logger.warning(f"[PatientLookup] Patient not found: {patient_id}")
                    return PatientLookupResult(found=False, error="Patient not found")
                
                logger.info(f"[PatientLookup] ✅ Patient found: {patient.name}")
                
                return PatientLookupResult(
                    found=True,
                    patient_id=patient.id,
                    uhid=patient.uhid,
                    name=patient.name,
                    phone=patient.mobile_e164,
                    age=patient.age,
                    gender=patient.gender,
                )
        
        except Exception as e:
            logger.error(f"[PatientLookup] Error: {e}")
            return PatientLookupResult(found=False, error=f"Lookup error: {str(e)}")
    
    @staticmethod
    def create_new_patient(
        tenant_id: int,
        caller_number: str,
        name: str,
        age: Optional[int] = None,
        gender: Optional[str] = None,
    ) -> Tuple[bool, Optional[int], Optional[str], Optional[str]]:
        """
        🔥 MANDATORY: Create new patient record after one-by-one intake
        
        Called AFTER one-by-one collection of name, age, gender completes
        Only saves valid Patient ORM columns (name, age, gender) - NO email/address/pin_code
        Generates UHID in format APL<seq> with zero-padded sequence number
        
        Args:
            tenant_id: Tenant ID
            caller_number: Caller's phone number
            name: Patient name (must NOT be filler like 'ok', 'yes', 'hello')
            age: Patient age (optional, validated as int)
            gender: Patient gender M/F/O (optional, normalized)
        
        Returns:
            Tuple: (success, patient_id, uhid, error_message)
        """
        try:
            from ..app import app
            
            with app.app_context():
                # 🔥 FIX: Handle None phone gracefully
                if not caller_number or caller_number is None:
                    error = "Caller phone number is missing (None) - cannot create patient without caller phone"
                    logger.error(f"[PatientRegistration] ❌ {error}")
                    return False, None, None, error
                
                # 🔥 FIX: Keep original caller_number, do NOT use placeholder
                caller_number_original = str(caller_number).strip()
                
                # Validate and normalize phone
                if not validate_phone_number(caller_number_original):
                    # 🔥 FIX: Return error instead of using placeholder
                    error = f"Invalid phone format: {caller_number_original}. Must be E.164 format (e.g., +919876543210)"
                    logger.error(f"[PatientRegistration] ❌ {error}")
                    return False, None, None, error
                
                normalized_phone = format_phone_number(caller_number_original)
                
                # 🔥 LOG: Confirm we're using the actual caller number, not placeholder
                logger.info(f"[PatientRegistration] ✅ Using actual caller phone: {normalized_phone} (original: {caller_number_original})")
                
                # 🔥 FIX: Reject filler words for patient name
                name_lower = name.lower().strip()
                for lang_fillers in FILLER_WORDS.values():
                    if name_lower in lang_fillers:
                        error = f"Invalid patient name: '{name}' is a filler word"
                        logger.warning(f"[PatientRegistration] ⚠️  {error}")
                        return False, None, None, error
                
                # Validate name is not empty
                if not name or len(name.strip()) < 2:
                    error = "Patient name too short (minimum 2 characters)"
                    logger.error(f"[PatientRegistration] ❌ {error}")
                    return False, None, None, error
                
                # Check if patient already exists
                existing = Patient.query.filter_by(
                    mobile_e164=normalized_phone,
                    tenant_id=tenant_id
                ).first()
                
                if existing:
                    logger.warning(f"[PatientRegistration] ⚠️  Patient already exists: {normalized_phone}")
                    return True, existing.id, existing.uhid, "Patient already registered"
                
                logger.info(f"[PatientRegistration] 🆕 CREATING NEW PATIENT")
                logger.info(f"[PatientRegistration]    ├─ Phone: {normalized_phone}")
                logger.info(f"[PatientRegistration]    ├─ Name: {name}")
                logger.info(f"[PatientRegistration]    ├─ Age: {age or 'N/A'}")
                logger.info(f"[PatientRegistration]    ├─ Gender: {gender or 'O (Other)'}")
                logger.info(f"[PatientRegistration]    └─ Tenant: {tenant_id}")
                
                # 🔥 GENERATE UHID: APL<seq> format with zero-padded sequence
                try:
                    last_patient = Patient.query.filter_by(tenant_id=tenant_id).order_by(
                        Patient.id.desc()
                    ).first()
                    
                    if last_patient and last_patient.uhid:
                        try:
                            seq_str = last_patient.uhid.replace('APL', '')
                            if seq_str.isdigit():
                                next_seq = int(seq_str) + 1
                            else:
                                next_seq = 1
                        except:
                            next_seq = 1
                    else:
                        next_seq = 1
                except:
                    next_seq = 1
                
                # Format UHID: APL + 4-digit zero-padded sequence
                uhid = f"APL{next_seq:04d}"
                
                logger.info(f"[PatientRegistration]    Generated UHID: {uhid}")
                
                # Create new patient record with ONLY valid ORM columns
                patient = Patient(
                    tenant_id=tenant_id,
                    uhid=uhid,
                    name=name.strip(),
                    mobile_e164=normalized_phone,
                    age=age if age and isinstance(age, int) and 0 < age < 150 else 0,
                    gender=gender if gender in ['M', 'F', 'O'] else 'O',
                    created_at=datetime.utcnow(),
                )
                
                db.session.add(patient)
                db.session.commit()
                
                logger.info(f"[PatientRegistration] ✅ PATIENT CREATED")
                logger.info(f"[PatientRegistration]    ├─ ID: {patient.id}")
                logger.info(f"[PatientRegistration]    ├─ UHID: {patient.uhid}")
                logger.info(f"[PatientRegistration]    ├─ Name: {patient.name}")
                logger.info(f"[PatientRegistration]    ├─ Phone: {patient.mobile_e164}")
                logger.info(f"[PatientRegistration]    ├─ Age: {patient.age}")
                logger.info(f"[PatientRegistration]    ├─ Gender: {patient.gender}")
                logger.info(f"[PatientRegistration]    └─ Status: Ready for booking flow")
                
                return True, patient.id, patient.uhid, None
        
        except Exception as e:
            try:
                db.session.rollback()
            except:
                pass
            error = f"Error creating patient: {str(e)}"
            logger.error(f"[PatientRegistration] ❌ {error}")
            return False, None, None, error
    
    @staticmethod
    def normalize_gender(gender_input: str, language: str = 'en') -> str:
        """
        Normalize gender input from natural language to M/F/O
        
        Args:
            gender_input: User's natural language input (e.g., "male", "पुरुष")
            language: Language code (en/hi/bn)
        
        Returns:
            Normalized gender: M, F, or O
        """
        gender_lower = gender_input.lower().strip()
        
        # 🔥 FIX: Empty input should return 'O'
        if not gender_lower:
            logger.warning(f"[GenderNormalize] ⚠️  Empty gender input - defaulting to 'O'")
            return 'O'
        
        mapping = GENDER_MAPPING.get(language, GENDER_MAPPING['en'])
        
        if gender_lower in mapping:
            return mapping[gender_lower]
        
        if gender_lower in GENDER_MAPPING['en']:
            return GENDER_MAPPING['en'][gender_lower]
        
        for key, value in mapping.items():
            if key in gender_lower or gender_lower in key:
                return value
        
        logger.warning(f"[GenderNormalize] ⚠️  Could not normalize: '{gender_input}' - defaulting to 'O'")
        return 'O'
    
    @staticmethod
    def _is_filler_word(text: str, language: str = 'en') -> bool:
        """
        Check if input is a filler word (ok, yes, hello, etc.)
        
        Args:
            text: Input text to check
            language: Language code (en/hi/bn)
        
        Returns:
            True if text matches filler words, False otherwise
        """
        text_lower = text.lower().strip()
        
        # Get filler words for language
        fillers = FILLER_WORDS.get(language, FILLER_WORDS.get('en', []))
        
        return text_lower in fillers
    
    @staticmethod
    def validate_age(age_input: str) -> Optional[int]:
        """
        Validate and parse age input
        
        Args:
            age_input: User input (e.g., "25", "twenty five")
        
        Returns:
            Validated age as int (1-150), or None if invalid
        """
        try:
            # First try direct integer parsing
            age = int(age_input.strip())
            if 1 <= age <= 150:
                logger.info(f"[AgeValidate] ✅ Parsed numeric age: {age}")
                return age
            else:
                logger.warning(f"[AgeValidate] ⚠️  Age out of range: {age}")
                return None
        except ValueError:
            # Try word-based age parsing
            age_words = {
                'zero': 0, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
                'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
                'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15,
                'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19, 'twenty': 20,
                'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60, 'seventy': 70,
                'eighty': 80, 'ninety': 90,
            }
            
            age_lower = age_input.lower().strip()
            logger.info(f"[AgeValidate] 🔄 Parsing word-based age: '{age_lower}'")
            
            if age_lower in age_words:
                age = age_words[age_lower]
                if 1 <= age <= 150:
                    logger.info(f"[AgeValidate] ✅ Parsed word age: {age_lower} → {age}")
                    return age
            
            logger.warning(f"[AgeValidate] ⚠️  Could not parse age: '{age_input}' (not numeric, not in word dict)")
            return None


def get_patient_lookup_service() -> PatientLookupService:
    """Get singleton instance of PatientLookupService"""
    return PatientLookupService()
