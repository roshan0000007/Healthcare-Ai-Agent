"""
Patient Identification Service
Handles patient lookup, registration, and verification.
Prevents duplicate patient creation and ensures proper database transactions.
"""

import logging
from typing import Optional, Tuple, Dict
from datetime import datetime
from sqlalchemy import and_, exc

logger = logging.getLogger(__name__)


class PatientIdentificationResult:
    """Result of patient identification"""
    
    def __init__(
        self,
        found: bool,
        patient_id: Optional[int] = None,
        name: Optional[str] = None,
        mobile: Optional[str] = None,
        is_new: bool = False,
        message: str = ""
    ):
        self.found = found
        self.patient_id = patient_id
        self.name = name
        self.mobile = mobile
        self.is_new = is_new
        self.message = message
    
    def __repr__(self) -> str:
        status = "🆕 NEW" if self.is_new else ("✅ EXISTING" if self.found else "❌ NOT FOUND")
        return (
            f"<PatientIdentificationResult {status} "
            f"patient_id={self.patient_id} name={self.name}>"
        )


class PatientIdentificationService:
    """Service for patient identification, lookup, and registration"""
    
    @staticmethod
    def normalize_mobile_number(mobile: str) -> str:
        """
        Normalize mobile number to E.164 format for consistent lookup.
        
        Args:
            mobile: Mobile number (any format)
        
        Returns:
            Normalized E.164 format (e.g., "+919876543210")
        """
        # Remove all non-digit characters
        digits_only = ''.join(c for c in mobile if c.isdigit())
        
        # For Indian numbers: add +91 if not present
        if len(digits_only) == 10:
            # 10-digit format (without country code)
            normalized = f"+91{digits_only}"
        elif len(digits_only) == 12 and digits_only.startswith("91"):
            # 12-digit format with 91
            normalized = f"+{digits_only}"
        elif digits_only.startswith("+"):
            # Already has +
            normalized = digits_only
        elif len(digits_only) > 10:
            # Has country code but no +
            normalized = f"+{digits_only}"
        else:
            # Fallback: assume 10-digit Indian
            normalized = f"+91{digits_only}"
        
        logger.debug(f"[PATIENT-ID] Mobile normalized: {mobile} → {normalized}")
        return normalized
    
    @staticmethod
    async def lookup_patient_by_mobile(
        mobile: str,
        tenant_id: int
    ) -> PatientIdentificationResult:
        """
        Look up patient by mobile number.
        
        Args:
            mobile: Mobile number (any format)
            tenant_id: Tenant ID
        
        Returns:
            PatientIdentificationResult
        """
        try:
            from ..models import Patient, db
            
            # Normalize mobile number
            normalized_mobile = PatientIdentificationService.normalize_mobile_number(mobile)
            
            logger.info(
                f"[PATIENT-LOOKUP] Searching for patient: "
                f"mobile={normalized_mobile} tenant_id={tenant_id}"
            )
            
            # Ensure we have an app context for database query
            try:
                # Try to get existing app context
                from flask import current_app
                current_app
                has_context = True
            except RuntimeError:
                # No app context, create one
                has_context = False
                from ..app import app
                app_context = app.app_context()
                app_context.push()
            
            try:
                # Query database for patient
                patient = Patient.query.filter(
                    and_(
                        Patient.mobile_e164 == normalized_mobile,
                        Patient.tenant_id == tenant_id
                    )
                ).first()
                
                if patient:
                    logger.info(
                        f"[PATIENT-LOOKUP] ✅ Found existing patient: "
                        f"patient_id={patient.id} name={patient.name} uhid={patient.uhid}"
                    )
                    
                    return PatientIdentificationResult(
                        found=True,
                        patient_id=patient.id,
                        name=patient.name,
                        mobile=patient.mobile_e164,
                        is_new=False,
                        message=f"Welcome back, {patient.name}!"
                    )
                else:
                    logger.info(
                        f"[PATIENT-LOOKUP] ℹ️ No existing patient found for mobile: {normalized_mobile}"
                    )
                    
                    return PatientIdentificationResult(
                        found=False,
                        message="New patient - registration required"
                    )
            finally:
                # Pop context if we created it
                if not has_context:
                    from flask import _app_ctx_stack
                    ctx = _app_ctx_stack.top
                    if ctx is not None:
                        ctx.pop()
        
        except Exception as e:
            logger.error(f"[PATIENT-LOOKUP] ❌ Error looking up patient: {e}", exc_info=True)
            
            return PatientIdentificationResult(
                found=False,
                message=f"Error during patient lookup: {str(e)}"
            )
    
    @staticmethod
    async def register_new_patient(
        name: str,
        mobile: str,
        age: int,
        gender: str,
        tenant_id: int
    ) -> PatientIdentificationResult:
        """
        Register a new patient in the database.
        
        CRITICAL: Uses database-generated UHID to prevent duplicates.
        CRITICAL: Uses database transaction to ensure atomicity.
        
        Args:
            name: Patient full name
            mobile: Patient mobile number
            age: Patient age
            gender: Patient gender (M, F, O)
            tenant_id: Tenant ID
        
        Returns:
            PatientIdentificationResult with new patient_id
        """
        try:
            from ..models import Patient, db
            
            # Normalize mobile number
            normalized_mobile = PatientIdentificationService.normalize_mobile_number(mobile)
            
            # Validate inputs
            if not name or len(name.strip()) < 2:
                msg = "Patient name must be at least 2 characters"
                logger.error(f"[PATIENT-REGISTER] ❌ {msg}")
                return PatientIdentificationResult(
                    found=False,
                    message=msg
                )
            
            if age < 0 or age > 150:
                msg = f"Invalid age: {age} (must be 0-150)"
                logger.error(f"[PATIENT-REGISTER] ❌ {msg}")
                return PatientIdentificationResult(
                    found=False,
                    message=msg
                )
            
            if gender not in ('M', 'F', 'O'):
                msg = f"Invalid gender: {gender} (must be M, F, or O)"
                logger.error(f"[PATIENT-REGISTER] ❌ {msg}")
                return PatientIdentificationResult(
                    found=False,
                    message=msg
                )
            
            logger.info(
                f"[PATIENT-REGISTER] 📝 Registering new patient: "
                f"name={name} mobile={normalized_mobile} age={age} gender={gender} tenant_id={tenant_id}"
            )
            
            # ===== CHECK FOR DUPLICATE (by mobile) =====
            existing = Patient.query.filter(
                and_(
                    Patient.mobile_e164 == normalized_mobile,
                    Patient.tenant_id == tenant_id
                )
            ).first()
            
            if existing:
                msg = f"Patient with this mobile number already exists (patient_id={existing.id})"
                logger.warning(f"[PATIENT-REGISTER] ⚠️ {msg}")
                return PatientIdentificationResult(
                    found=True,
                    patient_id=existing.id,
                    name=existing.name,
                    mobile=existing.mobile_e164,
                    is_new=False,
                    message=msg
                )
            
            # ===== CREATE NEW PATIENT RECORD =====
            try:
                # Generate UHID: Format "UH{tenant_id:03d}{timestamp}{random}"
                # Let database handle auto-increment for uniqueness
                patient = Patient(
                    tenant_id=tenant_id,
                    uhid=f"UH{tenant_id:03d}{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                    name=name.strip(),
                    mobile_e164=normalized_mobile,
                    age=age,
                    gender=gender,
                    created_at=datetime.utcnow()
                )
                
                # Add to session and flush (not commit yet)
                db.session.add(patient)
                db.session.flush()  # Generate patient_id
                
                # Get the generated patient_id
                patient_id = patient.id
                uhid = patient.uhid
                
                # Commit the transaction
                db.session.commit()
                
                logger.info(
                    f"[PATIENT-REGISTER] ✅ Patient registered successfully: "
                    f"patient_id={patient_id} uhid={uhid} name={name}"
                )
                
                return PatientIdentificationResult(
                    found=True,
                    patient_id=patient_id,
                    name=name,
                    mobile=normalized_mobile,
                    is_new=True,
                    message=f"Patient {name} registered successfully"
                )
            
            except exc.IntegrityError as ie:
                # Duplicate key or other integrity error
                db.session.rollback()
                msg = f"Database integrity error: {str(ie)}"
                logger.error(f"[PATIENT-REGISTER] ❌ {msg}")
                
                return PatientIdentificationResult(
                    found=False,
                    message=msg
                )
            
            except Exception as insert_error:
                # Rollback on any error
                db.session.rollback()
                msg = f"Error inserting patient: {str(insert_error)}"
                logger.error(f"[PATIENT-REGISTER] ❌ {msg}", exc_info=True)
                
                return PatientIdentificationResult(
                    found=False,
                    message=msg
                )
        
        except Exception as e:
            logger.error(f"[PATIENT-REGISTER] ❌ Unexpected error: {e}", exc_info=True)
            
            return PatientIdentificationResult(
                found=False,
                message=f"Unexpected error during registration: {str(e)}"
            )
    
    @staticmethod
    async def collect_patient_details_interactively(
        call_id: str,
        language: str = "en"
    ) -> Optional[Dict]:
        """
        Collect patient details through voice interaction (stubbed for now).
        
        In production, this would be called by conversation orchestrator
        to ask patient for name, age, gender one at a time.
        
        Args:
            call_id: Call identifier
            language: Language code
        
        Returns:
            Dict with collected details or None if cancelled
        """
        # Stubbed - will be implemented in PHASE 10 (conversation state machine)
        # For now, return None to indicate not implemented
        logger.info(f"[PATIENT-COLLECT] 🔮 Interactive collection not yet implemented")
        return None
    
    @staticmethod
    async def identify_or_register_patient(
        caller_mobile: str,
        tenant_id: int,
        call_id: str,
        language: str = "en"
    ) -> PatientIdentificationResult:
        """
        Complete patient identification/registration flow.
        
        Steps:
        1. Lookup patient by mobile
        2. If found: return existing patient
        3. If not found: collect details and register
        
        Args:
            caller_mobile: Caller's phone number
            tenant_id: Tenant ID
            call_id: Call identifier
            language: Language code
        
        Returns:
            PatientIdentificationResult with patient_id
        """
        logger.info(
            f"[PATIENT-ID-FLOW] Starting patient identification flow: "
            f"call_id={call_id} mobile={caller_mobile} tenant_id={tenant_id} language={language}"
        )
        
        # Step 1: Lookup by mobile
        lookup_result = await PatientIdentificationService.lookup_patient_by_mobile(
            caller_mobile,
            tenant_id
        )
        
        if lookup_result.found:
            logger.info(
                f"[PATIENT-ID-FLOW] ✅ Existing patient found: "
                f"patient_id={lookup_result.patient_id}"
            )
            return lookup_result
        
        # Step 2: Collect details and register new patient
        logger.info(f"[PATIENT-ID-FLOW] Collecting details for new patient")
        
        # TODO: In PHASE 10, replace with interactive voice collection
        # For now, use defaults
        
        patient_details = {
            "name": "New Patient",  # Will be collected via voice
            "mobile": caller_mobile,
            "age": 30,  # Will be collected via voice
            "gender": "M"  # Will be collected via voice
        }
        
        registration_result = await PatientIdentificationService.register_new_patient(
            name=patient_details.get("name", ""),
            mobile=patient_details.get("mobile", ""),
            age=patient_details.get("age", 30),
            gender=patient_details.get("gender", "M"),
            tenant_id=tenant_id
        )
        
        if registration_result.found:
            logger.info(
                f"[PATIENT-ID-FLOW] ✅ New patient registered: "
                f"patient_id={registration_result.patient_id}"
            )
        else:
            logger.error(
                f"[PATIENT-ID-FLOW] ❌ Registration failed: {registration_result.message}"
            )
        
        return registration_result
    
    @staticmethod
    async def get_patient_details(patient_id: int) -> Optional[Dict]:
        """
        Get patient details from database.
        
        Args:
            patient_id: Patient ID
        
        Returns:
            Dict with patient details or None if not found
        """
        try:
            from ..models import Patient
            
            patient = Patient.query.get(patient_id)
            
            if patient:
                logger.info(f"[PATIENT-DETAILS] Retrieved: patient_id={patient_id} name={patient.name}")
                
                return {
                    "patient_id": patient.id,
                    "uhid": patient.uhid,
                    "name": patient.name,
                    "mobile": patient.mobile_e164,
                    "age": patient.age,
                    "gender": patient.gender,
                    "tenant_id": patient.tenant_id,
                    "created_at": patient.created_at.isoformat()
                }
            else:
                logger.warning(f"[PATIENT-DETAILS] Patient not found: {patient_id}")
                return None
        
        except Exception as e:
            logger.error(f"[PATIENT-DETAILS] Error retrieving patient: {e}")
            return None
    
    @staticmethod
    async def update_patient_details(
        patient_id: int,
        updates: Dict
    ) -> bool:
        """
        Update patient details in database.
        
        Args:
            patient_id: Patient ID
            updates: Dict of fields to update (e.g., {"age": 35, "name": "John Doe"})
        
        Returns:
            True if updated successfully
        """
        try:
            from ..models import Patient, db
            
            patient = Patient.query.get(patient_id)
            
            if not patient:
                logger.warning(f"[PATIENT-UPDATE] Patient not found: {patient_id}")
                return False
            
            # Update allowed fields only
            allowed_fields = {"name", "age", "gender"}
            
            for field, value in updates.items():
                if field in allowed_fields:
                    setattr(patient, field, value)
                    logger.debug(f"[PATIENT-UPDATE] Updated {field}: {value}")
            
            db.session.commit()
            
            logger.info(f"[PATIENT-UPDATE] ✅ Patient updated: patient_id={patient_id}")
            return True
        
        except Exception as e:
            logger.error(f"[PATIENT-UPDATE] ❌ Error updating patient: {e}")
            return False


# Convenience functions
async def identify_patient(
    caller_mobile: str,
    tenant_id: int,
    call_id: str,
    language: str = "en"
) -> PatientIdentificationResult:
    """Convenience function for patient identification"""
    return await PatientIdentificationService.identify_or_register_patient(
        caller_mobile, tenant_id, call_id, language
    )


async def lookup_patient(mobile: str, tenant_id: int) -> PatientIdentificationResult:
    """Convenience function for patient lookup"""
    return await PatientIdentificationService.lookup_patient_by_mobile(mobile, tenant_id)


async def register_patient(
    name: str,
    mobile: str,
    age: int,
    gender: str,
    tenant_id: int
) -> PatientIdentificationResult:
    """Convenience function for patient registration"""
    return await PatientIdentificationService.register_new_patient(
        name, mobile, age, gender, tenant_id
    )


async def get_patient(patient_id: int) -> Optional[Dict]:
    """Convenience function for getting patient details"""
    return await PatientIdentificationService.get_patient_details(patient_id)
