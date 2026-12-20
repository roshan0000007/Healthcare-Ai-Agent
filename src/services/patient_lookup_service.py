"""
Patient Lookup Service
Instantly queries MySQL patient table when booking intent detected
Handles new patient registration flow
"""

import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

from ..models import db, Patient, Tenant
from ..db.utils import format_phone_number, validate_phone_number

logger = logging.getLogger(__name__)


class PatientLookupResult:
    """Result of patient lookup"""
    
    def __init__(self, 
                 found: bool,
                 patient_id: Optional[int] = None,
                 name: Optional[str] = None,
                 phone: Optional[str] = None,
                 age: Optional[int] = None,
                 gender: Optional[str] = None,
                 email: Optional[str] = None,
                 error: Optional[str] = None):
        self.found = found
        self.patient_id = patient_id
        self.name = name
        self.phone = phone
        self.age = age
        self.gender = gender
        self.email = email
        self.error = error
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'found': self.found,
            'patient_id': self.patient_id,
            'name': self.name,
            'phone': self.phone,
            'age': self.age,
            'gender': self.gender,
            'email': self.email,
            'error': self.error,
        }


class PatientLookupService:
    """
    Service for patient lookup and registration
    
    Features:
    - Instant lookup by phone number (E164 format)
    - Graceful handling of new patients
    - Validation and normalization of phone numbers
    """
    
    @staticmethod
    def lookup_by_phone(caller_number: str, tenant_id: Optional[int] = None) -> PatientLookupResult:
        """
        Lookup existing patient by phone number
        
        🔥 PHASE 5 FIX: Wrapped with Flask app context to ensure database queries work
        
        Args:
            caller_number: Caller's phone number (preferably E164 format like +919876543210)
            tenant_id: Optional tenant ID for multi-tenant isolation
        
        Returns:
            PatientLookupResult with patient details if found
        """
        try:
            from ..app import app
            
            # 🔥 CRITICAL: Wrap database query with Flask app context
            # This ensures SQLAlchemy session is available for queries
            with app.app_context():
                # Validate and normalize phone number
                if not validate_phone_number(caller_number):
                    logger.warning(f"[PatientLookup] Invalid phone format: {caller_number}")
                    return PatientLookupResult(
                        found=False,
                        error="Invalid phone number format"
                    )
                
                # Normalize to E164
                normalized_phone = format_phone_number(caller_number)
                
                logger.info(f"[PatientLookup] Looking up patient by phone: {normalized_phone}")
                
                # Query patient table by phone number
                query = Patient.query.filter_by(mobile_e164=normalized_phone)
                
                # If tenant_id provided, also filter by tenant
                if tenant_id:
                    query = query.filter_by(tenant_id=tenant_id)
                
                patient = query.first()
                
                if not patient:
                    logger.info(f"[PatientLookup] No patient found for phone: {normalized_phone}")
                    return PatientLookupResult(found=False)
                
                # Patient found - return details
                logger.info(f"[PatientLookup] ✅ Patient found: {patient.name} (ID: {patient.id})")
                
                return PatientLookupResult(
                    found=True,
                    patient_id=patient.id,
                    name=patient.name,
                    phone=patient.mobile_e164,
                    age=patient.age,
                    gender=patient.gender,
                    email=patient.email,
                )
        
        except Exception as e:
            logger.error(f"[PatientLookup] Error looking up patient: {e}")
            return PatientLookupResult(
                found=False,
                error=f"Database error: {str(e)}"
            )
    
    @staticmethod
    def lookup_by_id(patient_id: int) -> PatientLookupResult:
        """
        Lookup patient by ID
        
        🔥 PHASE 5 FIX: Wrapped with Flask app context
        
        Args:
            patient_id: Patient ID
        
        Returns:
            PatientLookupResult with patient details
        """
        try:
            from ..app import app
            
            # 🔥 CRITICAL: Wrap database query with Flask app context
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
                    name=patient.name,
                    phone=patient.mobile_e164,
                    age=patient.age,
                    gender=patient.gender,
                    email=patient.email,
                )
        
        except Exception as e:
            logger.error(f"[PatientLookup] Error looking up patient: {e}")
            return PatientLookupResult(
                found=False,
                error=f"Database error: {str(e)}"
            )
    
    @staticmethod
    def create_new_patient(
        tenant_id: int,
        caller_number: str,
        name: str,
        age: Optional[int] = None,
        gender: Optional[str] = None,
    ) -> Tuple[bool, Optional[int], Optional[str]]:
        """
        Create new patient record in database
        
        🔥 PHASE 5 FIX: Wrapped with Flask app context
        🔥 FIXED: Removed invalid fields (email, address, pin_code, city) not in Patient model
        
        Args:
            tenant_id: Tenant ID
            caller_number: Caller's phone number
            name: Patient name
            age: Patient age (optional)
            gender: Patient gender M/F/O (optional)
        
        Returns:
            Tuple: (success, patient_id, error_message)
        """
        try:
            from ..app import app
            
            # 🔥 CRITICAL: Wrap database operations with Flask app context
            with app.app_context():
                # Validate and normalize phone
                if not validate_phone_number(caller_number):
                    error = "Invalid phone number format"
                    logger.error(f"[PatientRegistration] {error}")
                    return False, None, error
                
                normalized_phone = format_phone_number(caller_number)
                
                # Check if patient already exists
                existing = Patient.query.filter_by(
                    mobile_e164=normalized_phone,
                    tenant_id=tenant_id
                ).first()
                
                if existing:
                    logger.warning(f"[PatientRegistration] Patient already exists: {normalized_phone}")
                    return True, existing.id, "Patient already registered"
                
                # Create new patient record
                logger.info(f"[PatientRegistration] Creating new patient: {name} ({normalized_phone})")
                
                # Generate UHID (Unique Health ID)
                uhid = f"UHID{int(datetime.now().timestamp())}"
                
                patient = Patient(
                    tenant_id=tenant_id,
                    uhid=uhid,
                    name=name,
                    mobile_e164=normalized_phone,
                    age=age or 0,
                    gender=gender or 'O',  # Default to 'Other'
                    created_at=datetime.utcnow(),
                )
                
                db.session.add(patient)
                db.session.commit()
                
                logger.info(f"[PatientRegistration] ✅ Patient created: ID={patient.id}, UHID={patient.uhid}")
                
                return True, patient.id, None
        
        except Exception as e:
            try:
                db.session.rollback()
            except:
                pass
            error = f"Error creating patient: {str(e)}"
            logger.error(f"[PatientRegistration] {error}")
            return False, None, error
    
    @staticmethod
    def update_patient_details(
        patient_id: int,
        **kwargs
    ) -> Tuple[bool, Optional[str]]:
        """
        Update existing patient details
        
        Args:
            patient_id: Patient ID
            **kwargs: Fields to update (name, age, gender only - only valid Patient ORM columns)
        
        Returns:
            Tuple: (success, error_message)
        """
        try:
            patient = Patient.query.get(patient_id)
            if not patient:
                return False, "Patient not found"
            
            # 🔥 FIX: Only update fields that exist in Patient ORM model
            # Patient model columns: id, tenant_id, uhid, name, mobile_e164, age, gender, created_at
            allowed_fields = ['name', 'age', 'gender']
            
            updated_fields = []
            for field, value in kwargs.items():
                if field in allowed_fields and value is not None:
                    setattr(patient, field, value)
                    updated_fields.append(field)
                elif field not in allowed_fields and value is not None:
                    logger.warning(f"[PatientUpdate] Skipping invalid field '{field}' - not in Patient model")
            
            if updated_fields:
                db.session.commit()
                logger.info(f"[PatientUpdate] Updated patient {patient_id}: {updated_fields}")
            else:
                logger.info(f"[PatientUpdate] No valid fields to update for patient {patient_id}")
            
            return True, None
        
        except Exception as e:
            db.session.rollback()
            error = f"Error updating patient: {str(e)}"
            logger.error(f"[PatientUpdate] {error}")
            return False, error
    
    @staticmethod
    def search_patients(tenant_id: int, search_term: str, limit: int = 10) -> list:
        """
        Search for patients by name or phone
        
        Args:
            tenant_id: Tenant ID
            search_term: Search term (name or phone number)
            limit: Max results to return
        
        Returns:
            List of matching patients
        """
        try:
            # Try to match by phone first
            if validate_phone_number(search_term):
                normalized_phone = format_phone_number(search_term)
                results = Patient.query.filter(
                    Patient.tenant_id == tenant_id,
                    Patient.mobile_e164 == normalized_phone
                ).limit(limit).all()
                
                if results:
                    return results
            
            # Search by name
            search_pattern = f"%{search_term}%"
            results = Patient.query.filter(
                Patient.tenant_id == tenant_id,
                Patient.name.ilike(search_pattern)
            ).limit(limit).all()
            
            logger.info(f"[PatientSearch] Found {len(results)} patients for: {search_term}")
            return results
        
        except Exception as e:
            logger.error(f"[PatientSearch] Error searching patients: {e}")
            return []
    
    @staticmethod
    def get_patient_greeting(patient: PatientLookupResult, language: str = 'en') -> str:
        """
        Generate natural greeting for existing patient
        
        Args:
            patient: PatientLookupResult
            language: Language (en/hi/bn)
        
        Returns:
            Greeting message
        """
        if not patient.found or not patient.name:
            return ""
        
        greetings = {
            'en': f"Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. We have your profile on file.",
            'hi': f"अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। हमारे पास आपका प्रोफाइल है।",
            'bn': f"অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আমাদের কাছে আপনার প্রোফাইল আছে।",
        }
        
        return greetings.get(language, greetings['en'])
    
    @staticmethod
    def get_registration_acknowledgment(language: str = 'en') -> str:
        """
        Generate acknowledgment for new patient
        
        Args:
            language: Language (en/hi/bn)
        
        Returns:
            Acknowledgment message
        """
        messages = {
            'en': "Thank you for registering with us. Let me help you book your appointment.",
            'hi': "हमारे साथ रजिस्टर करने के लिए धन्यवाद। मुझे आपकी अपॉइंटमेंट बुक करने में मदद करने दीजिए।",
            'bn': "আমাদের সাথে নিবন্ধন করার জন্য ধন্যবাদ। আমাকে আপনার অ্যাপয়েন্টমেন্ট বুক করতে সাহায্য করতে দিন।",
        }
        
        return messages.get(language, messages['en'])


def get_patient_lookup_service() -> PatientLookupService:
    """Get singleton instance of PatientLookupService"""
    return PatientLookupService()
