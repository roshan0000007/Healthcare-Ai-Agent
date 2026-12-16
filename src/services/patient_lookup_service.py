"""
Patient Lookup Service
Checks MySQL patient table for existing or new patients
Used for:
1. Call arrival (optional scan for patient data)
2. Booking queries (mandatory lookup to retrieve patient info)
"""

import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime

from ..models import Patient, db
from ..app import app

logger = logging.getLogger(__name__)


class PatientLookupService:
    """Patient lookup and verification service"""
    
    @staticmethod
    def normalize_phone(phone_number: str) -> str:
        """
        Normalize phone number to E.164 format for DB lookup
        
        Input formats:
        - 9876543210 (10 digits)
        - +919876543210 (E.164)
        - 91-9876543210 (with country code)
        - 09876543210 (leading 0)
        
        Output: +919876543210 (E.164 format)
        
        Args:
            phone_number: Phone number in any format
            
        Returns:
            Normalized E.164 format or empty string if invalid
        """
        try:
            if not phone_number:
                return ""
            
            # Remove all non-digit characters
            digits = ''.join(c for c in str(phone_number) if c.isdigit())
            
            if not digits:
                logger.warning(f"[PatientLookup] ⚠️ No digits found in phone: {phone_number}")
                return ""
            
            # Remove leading 0 if present
            if digits.startswith('0'):
                digits = digits[1:]
            
            # Add India country code if needed
            if not digits.startswith('91'):
                digits = '91' + digits
            
            # Ensure exactly 12 digits (91 + 10 digit number)
            if len(digits) != 12:
                logger.warning(f"[PatientLookup] ⚠️ Invalid phone length after normalization: {digits}")
                return ""
            
            normalized = f"+{digits}"
            logger.debug(f"[PatientLookup] 📱 Normalized phone: {phone_number} → {normalized}")
            return normalized
            
        except Exception as e:
            logger.error(f"[PatientLookup] ❌ Error normalizing phone: {e}")
            return ""
    
    @staticmethod
    def lookup_patient_by_phone(
        phone_number: str,
        tenant_id: int
    ) -> Tuple[Optional[Patient], str]:
        """
        🔥 CALL ARRIVAL: Check if patient exists in DB by phone number
        
        Used when call arrives - optional scan for existing patient data
        Returns patient info if found, allows fallback to new patient flow
        
        Args:
            phone_number: Caller's phone number (from ARI)
            tenant_id: Tenant ID (from DNID resolution)
            
        Returns:
            Tuple: (Patient object or None, status message)
        """
        try:
            with app.app_context():
                # Normalize phone to E.164
                normalized_phone = PatientLookupService.normalize_phone(phone_number)
                
                if not normalized_phone:
                    logger.warning(f"[PatientLookup] ⚠️ Could not normalize phone: {phone_number}")
                    return None, "invalid_phone"
                
                # Query patient table with tenant isolation
                patient = Patient.query.filter_by(
                    tenant_id=tenant_id,
                    mobile_e164=normalized_phone
                ).first()
                
                if patient:
                    logger.info(f"[PatientLookup] ✅ Existing patient found")
                    logger.info(f"[PatientLookup]    ├─ Patient ID: {patient.id}")
                    logger.info(f"[PatientLookup]    ├─ Name: {patient.name}")
                    logger.info(f"[PatientLookup]    ├─ UHID: {patient.uhid}")
                    logger.info(f"[PatientLookup]    ├─ Age: {patient.age}")
                    logger.info(f"[PatientLookup]    ├─ Gender: {patient.gender}")
                    logger.info(f"[PatientLookup]    └─ Phone: {patient.mobile_e164}")
                    return patient, "existing_patient"
                else:
                    logger.info(f"[PatientLookup] ℹ️ No existing patient found for {normalized_phone}")
                    logger.info(f"[PatientLookup]    └─ Will treat as NEW PATIENT in booking flow")
                    return None, "new_patient"
        
        except Exception as e:
            logger.error(f"[PatientLookup] ❌ Error looking up patient: {e}")
            return None, "lookup_error"
    
    @staticmethod
    def create_new_patient(
        tenant_id: int,
        phone_number: str,
        name: Optional[str] = None,
        age: Optional[int] = None,
        gender: Optional[str] = None
    ) -> Tuple[Optional[Patient], str]:
        """
        🔥 BOOKING FLOW: Create new patient record if doesn't exist
        
        Called when booking query detected and patient not found in DB
        Creates initial patient record with caller's info
        
        Args:
            tenant_id: Tenant ID
            phone_number: Caller's phone number
            name: Patient name (from caller input)
            age: Patient age (from caller input)
            gender: Patient gender (M/F/O)
            
        Returns:
            Tuple: (Patient object or None, status message)
        """
        try:
            with app.app_context():
                # Normalize phone
                normalized_phone = PatientLookupService.normalize_phone(phone_number)
                
                if not normalized_phone:
                    logger.error(f"[PatientLookup] ❌ Could not normalize phone for new patient: {phone_number}")
                    return None, "invalid_phone"
                
                # Check again (double-check in case of race condition)
                existing = Patient.query.filter_by(
                    tenant_id=tenant_id,
                    mobile_e164=normalized_phone
                ).first()
                
                if existing:
                    logger.info(f"[PatientLookup] ℹ️ Patient already exists (race condition check)")
                    return existing, "existing_patient"
                
                # Generate UHID (Unique Health ID)
                # Format: APL-TENANT{tenant_id}-{timestamp}-{random}
                import random
                import string
                timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
                random_suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
                uhid = f"APL-{tenant_id}-{timestamp}-{random_suffix}"
                
                # Create new patient
                new_patient = Patient(
                    tenant_id=tenant_id,
                    uhid=uhid,
                    name=name or "Unknown",
                    mobile_e164=normalized_phone,
                    age=age or 0,
                    gender=gender or "O"  # Other as default
                )
                
                db.session.add(new_patient)
                db.session.commit()
                
                logger.info(f"[PatientLookup] ✅ New patient created")
                logger.info(f"[PatientLookup]    ├─ Patient ID: {new_patient.id}")
                logger.info(f"[PatientLookup]    ├─ UHID: {new_patient.uhid}")
                logger.info(f"[PatientLookup]    ├─ Name: {new_patient.name}")
                logger.info(f"[PatientLookup]    ├─ Phone: {new_patient.mobile_e164}")
                logger.info(f"[PatientLookup]    ├─ Age: {new_patient.age}")
                logger.info(f"[PatientLookup]    └─ Gender: {new_patient.gender}")
                
                return new_patient, "new_patient_created"
        
        except Exception as e:
            logger.error(f"[PatientLookup] ❌ Error creating new patient: {e}")
            db.session.rollback()
            return None, "creation_error"
    
    @staticmethod
    def update_patient_info(
        patient_id: int,
        name: Optional[str] = None,
        age: Optional[int] = None,
        gender: Optional[str] = None
    ) -> Tuple[Optional[Patient], str]:
        """
        🔥 BOOKING FLOW: Update patient info during conversation
        
        Called when caller provides additional info (name, age, gender)
        during booking process
        
        Args:
            patient_id: Patient ID
            name: Updated name
            age: Updated age
            gender: Updated gender
            
        Returns:
            Tuple: (Updated Patient object or None, status message)
        """
        try:
            with app.app_context():
                patient = Patient.query.get(patient_id)
                
                if not patient:
                    logger.error(f"[PatientLookup] ❌ Patient not found: {patient_id}")
                    return None, "patient_not_found"
                
                # Update fields if provided
                updated = False
                
                if name and name != patient.name:
                    old_name = patient.name
                    patient.name = name
                    logger.info(f"[PatientLookup] ✅ Updated name: {old_name} → {name}")
                    updated = True
                
                if age and age != patient.age:
                    old_age = patient.age
                    patient.age = age
                    logger.info(f"[PatientLookup] ✅ Updated age: {old_age} → {age}")
                    updated = True
                
                if gender and gender != patient.gender:
                    old_gender = patient.gender
                    patient.gender = gender
                    logger.info(f"[PatientLookup] ✅ Updated gender: {old_gender} → {gender}")
                    updated = True
                
                if updated:
                    db.session.commit()
                    logger.info(f"[PatientLookup] ✅ Patient info updated: {patient.uhid}")
                    return patient, "updated"
                else:
                    logger.info(f"[PatientLookup] ℹ️ No changes to patient info")
                    return patient, "no_changes"
        
        except Exception as e:
            logger.error(f"[PatientLookup] ❌ Error updating patient: {e}")
            db.session.rollback()
            return None, "update_error"
    
    @staticmethod
    def get_patient_dict(patient: Optional[Patient]) -> Dict[str, Any]:
        """
        Convert Patient object to dictionary for LLM context
        
        Args:
            patient: Patient object or None
            
        Returns:
            Dictionary with patient info or empty dict
        """
        if not patient:
            return {}
        
        return {
            "patient_id": patient.id,
            "uhid": patient.uhid,
            "name": patient.name,
            "phone": patient.mobile_e164,
            "age": patient.age,
            "gender": patient.gender,
            "is_existing": True
        }


def get_patient_lookup_service() -> PatientLookupService:
    """Get singleton instance of PatientLookupService"""
    return PatientLookupService()
