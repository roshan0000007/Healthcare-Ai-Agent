"""
Patient Service - Lookup and create patient records

Handles:
- Existing patient lookup by phone
- New patient creation
- Patient information updates
- Phone number normalization and validation
"""

import logging
import re
from typing import Optional, Tuple
from datetime import datetime

from .booking_models import PatientInfo
from ..core.connection_pool import get_db_connection

logger = logging.getLogger(__name__)


class PatientService:
    """Service for patient lookups and creation"""
    
    @staticmethod
    def normalize_phone(phone: str) -> str:
        """
        Normalize phone number to consistent format
        
        Removes non-digit characters and handles country codes.
        
        Args:
            phone: Phone number (e.g., "+91-98765-43210", "9876543210")
        
        Returns:
            Normalized phone (10 digits for India)
        """
        # Remove non-digit characters
        digits_only = re.sub(r'\D', '', phone)
        
        # Handle country code (+91 for India)
        if digits_only.startswith("91"):
            digits_only = digits_only[2:]
        
        # Take last 10 digits (Indian mobile/landline)
        digits_only = digits_only[-10:]
        
        return digits_only
    
    @staticmethod
    def lookup_patient(phone: str, tenant_id: int) -> Tuple[bool, Optional[PatientInfo]]:
        """
        Lookup existing patient by phone number
        
        Args:
            phone: Patient phone number
            tenant_id: Tenant/organization ID
        
        Returns:
            Tuple of (found: bool, patient_info: Optional[PatientInfo])
        """
        logger.info(f"[PatientService] Looking up patient by phone: {phone}")
        
        # Normalize phone
        normalized_phone = PatientService.normalize_phone(phone)
        logger.info(f"[PatientService] Normalized phone: {normalized_phone}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Query patient by phone (UNIQUE in schema)
            query = """
                SELECT id, phone, name, age, gender, email, address, pin_code, city
                FROM patients
                WHERE phone = %s
            """
            
            cursor.execute(query, (normalized_phone,))
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            
            if result:
                logger.info(f"[PatientService] ✅ Patient found: {result[2]}")
                patient = PatientInfo(
                    id=result[0],
                    phone=result[1],
                    name=result[2],
                    age=result[3],
                    gender=result[4],
                    email=result[5],
                    address=result[6],
                    pin_code=result[7],
                    city=result[8],
                    is_existing=True,
                )
                return True, patient
            else:
                logger.info(f"[PatientService] ⚠️ Patient not found")
                # Return minimal patient info for new booking
                patient = PatientInfo(
                    phone=normalized_phone,
                    is_existing=False,
                )
                return False, patient
        
        except Exception as e:
            logger.error(f"[PatientService] ❌ Error looking up patient: {e}", exc_info=True)
            # Return not found on error (assume new patient)
            patient = PatientInfo(
                phone=normalized_phone,
                is_existing=False,
            )
            return False, patient
    
    @staticmethod
    def create_patient(
        phone: str,
        name: str,
        age: int,
        gender: str,
        email: Optional[str] = None,
        address: Optional[str] = None,
        pin_code: Optional[str] = None,
        city: Optional[str] = None,
    ) -> Tuple[bool, Optional[PatientInfo], Optional[str]]:
        """
        Create a new patient record
        
        Args:
            phone: Phone number
            name: Patient name
            age: Patient age
            gender: Gender (M/F/O)
            email: Email (optional)
            address: Address (optional)
            pin_code: PIN code (optional)
            city: City (optional)
        
        Returns:
            Tuple of (success: bool, patient_info: Optional[PatientInfo], error: Optional[str])
        """
        logger.info(f"[PatientService] Creating new patient: {name}")
        
        # Validate inputs
        validation_error = PatientService._validate_patient_data(
            name=name,
            age=age,
            gender=gender,
            phone=phone,
        )
        
        if validation_error:
            logger.warning(f"[PatientService] ⚠️ Validation error: {validation_error}")
            return False, None, validation_error
        
        # Normalize phone
        normalized_phone = PatientService.normalize_phone(phone)
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Check if phone already exists (UNIQUE constraint)
            check_query = "SELECT id FROM patients WHERE phone = %s"
            cursor.execute(check_query, (normalized_phone,))
            if cursor.fetchone():
                logger.warning(f"[PatientService] ⚠️ Patient with phone {normalized_phone} already exists")
                cursor.close()
                conn.close()
                return False, None, f"Patient with phone {normalized_phone} already exists"
            
            # Insert new patient
            insert_query = """
                INSERT INTO patients (phone, name, age, gender, email, address, pin_code, city, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            
            cursor.execute(insert_query, (
                normalized_phone,
                name,
                age,
                gender,
                email,
                address,
                pin_code,
                city,
                datetime.now(),
            ))
            
            patient_id = cursor.lastrowid
            conn.commit()
            
            logger.info(f"[PatientService] ✅ Patient created: id={patient_id}, name={name}")
            
            patient = PatientInfo(
                id=patient_id,
                phone=normalized_phone,
                name=name,
                age=age,
                gender=gender,
                email=email,
                address=address,
                pin_code=pin_code,
                city=city,
                is_existing=True,
            )
            
            cursor.close()
            conn.close()
            return True, patient, None
        
        except Exception as e:
            logger.error(f"[PatientService] ❌ Error creating patient: {e}", exc_info=True)
            return False, None, str(e)
    
    @staticmethod
    def _validate_patient_data(
        name: str,
        age: int,
        gender: str,
        phone: str,
    ) -> Optional[str]:
        """
        Validate patient data before creating
        
        Returns:
            Error message if validation fails, None if valid
        """
        # Validate name
        if not name or len(name) < 2 or len(name) > 100:
            return f"Name must be 2-100 characters (got {len(name) if name else 0})"
        
        if not re.match(r"^[a-zA-Z\s\u0900-\u097F\u0980-\u009F]*$", name):
            return "Name contains invalid characters"
        
        # Validate age
        if age is None or age < 0 or age > 120:
            return f"Age must be 0-120 (got {age})"
        
        # Validate gender
        if gender not in ["M", "F", "O"]:
            return f"Gender must be M/F/O (got {gender})"
        
        # Validate phone
        normalized = PatientService.normalize_phone(phone)
        if len(normalized) != 10:
            return f"Phone must be 10 digits (got {len(normalized)})"
        
        return None
    
    @staticmethod
    def get_patient_by_id(patient_id: int) -> Tuple[bool, Optional[PatientInfo]]:
        """
        Get patient by ID
        
        Args:
            patient_id: Patient ID
        
        Returns:
            Tuple of (found: bool, patient_info: Optional[PatientInfo])
        """
        logger.info(f"[PatientService] Getting patient: id={patient_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT id, phone, name, age, gender, email, address, pin_code, city
                FROM patients
                WHERE id = %s
            """
            
            cursor.execute(query, (patient_id,))
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            
            if result:
                patient = PatientInfo(
                    id=result[0],
                    phone=result[1],
                    name=result[2],
                    age=result[3],
                    gender=result[4],
                    email=result[5],
                    address=result[6],
                    pin_code=result[7],
                    city=result[8],
                    is_existing=True,
                )
                return True, patient
            else:
                return False, None
        
        except Exception as e:
            logger.error(f"[PatientService] ❌ Error getting patient: {e}", exc_info=True)
            return False, None
    
    @staticmethod
    def update_patient(
        patient_id: int,
        name: Optional[str] = None,
        age: Optional[int] = None,
        gender: Optional[str] = None,
        email: Optional[str] = None,
        address: Optional[str] = None,
        pin_code: Optional[str] = None,
        city: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Update existing patient record
        
        Args:
            patient_id: Patient ID
            All other fields are optional - only provided fields are updated
        
        Returns:
            Tuple of (success: bool, error: Optional[str])
        """
        logger.info(f"[PatientService] Updating patient: id={patient_id}")
        
        # Build update query
        updates = []
        params = []
        
        if name is not None:
            updates.append("name = %s")
            params.append(name)
        if age is not None:
            updates.append("age = %s")
            params.append(age)
        if gender is not None:
            updates.append("gender = %s")
            params.append(gender)
        if email is not None:
            updates.append("email = %s")
            params.append(email)
        if address is not None:
            updates.append("address = %s")
            params.append(address)
        if pin_code is not None:
            updates.append("pin_code = %s")
            params.append(pin_code)
        if city is not None:
            updates.append("city = %s")
            params.append(city)
        
        if not updates:
            logger.info(f"[PatientService] ℹ️ No fields to update")
            return True, None
        
        # Add updated_at
        updates.append("updated_at = %s")
        params.append(datetime.now())
        
        # Add patient_id for WHERE clause
        params.append(patient_id)
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = f"UPDATE patients SET {', '.join(updates)} WHERE id = %s"
            cursor.execute(query, params)
            conn.commit()
            
            logger.info(f"[PatientService] ✅ Patient updated: id={patient_id}")
            
            cursor.close()
            conn.close()
            return True, None
        
        except Exception as e:
            logger.error(f"[PatientService] ❌ Error updating patient: {e}", exc_info=True)
            return False, str(e)


def get_patient_service() -> type:
    """Get patient service class"""
    return PatientService
