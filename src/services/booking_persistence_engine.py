"""
Atomic Booking Persistence Engine - PHASE 7 & 8 Implementation

Handles database persistence for complete bookings with:
1. Atomic transactions (ACID properties)
2. Proper Flask app context management
3. Patient creation/lookup with duplicate prevention
4. Booking record creation with proper relationships
5. Slot reservation in same transaction
6. Proper error handling and rollback
7. Booking reference generation

CRITICAL: All database operations wrapped with app.app_context() to prevent
"Working outside of application context" errors.
"""

import logging
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from datetime import datetime
import uuid
import string
import random

logger = logging.getLogger(__name__)


@dataclass
class BookingPersistenceResult:
    """Result of booking persistence operation"""
    success: bool
    booking_id: Optional[int] = None
    booking_ref: Optional[str] = None
    patient_id: Optional[int] = None
    error_message: Optional[str] = None
    details: Dict[str, Any] = None


class BookingPersistenceEngine:
    """
    Atomic booking persistence with proper database transaction management.
    
    Workflow:
    1. Begin transaction
    2. Lookup or create patient
    3. Create booking record
    4. Create booking items (tests/packages)
    5. Reserve slot (increment booked count)
    6. Persist call_turns
    7. Commit transaction (all or nothing)
    """
    
    @staticmethod
    def _generate_booking_reference(tenant_id: int, length: int = 8) -> str:
        """
        Generate unique booking reference.
        Format: APL-TENANT-RANDOMCODE
        Example: APL-001-ABC123XY
        """
        # Prefix with tenant info
        prefix = f"APL-{tenant_id:03d}-"
        
        # Random alphanumeric suffix
        chars = string.ascii_uppercase + string.digits
        suffix = ''.join(random.choice(chars) for _ in range(length))
        
        return prefix + suffix
    
    @staticmethod
    def persist_complete_booking(
        booking_details: Dict[str, Any],
        call_id: str,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> BookingPersistenceResult:
        """
        Persist complete booking to database atomically.
        
        🔥 PHASE 7 & 8: Wraps ALL database operations with app.app_context()
        to prevent Flask application context errors.
        
        Args:
            booking_details: Complete booking information with:
                - caller_number, patient_name, patient_age, patient_gender
                - selected_service_id, selected_service_name
                - appointment_date, slot_id
                - collection_type, collection_address
            call_id: Asterisk call ID
            tenant_id: Tenant ID
            app: Flask application instance
        
        Returns:
            BookingPersistenceResult with success status and booking details
        """
        
        from ..models import db, Patient, Booking, BookingItem, Test, Slot, CallLog
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        # 🔥 CRITICAL: Wrap ALL database operations with app.app_context()
        with app.app_context():
            try:
                logger.info(f"[BookingPersist] 💾 Starting atomic booking persistence")
                logger.info(f"[BookingPersist]    ├─ Call ID: {call_id}")
                logger.info(f"[BookingPersist]    ├─ Tenant ID: {tenant_id}")
                logger.info(f"[BookingPersist]    ├─ Service: {booking_details.get('selected_service_name')}")
                logger.info(f"[BookingPersist]    └─ Patient: {booking_details.get('patient_name')}")
                
                # ================================================================
                # STEP 1: PATIENT LOOKUP OR CREATION
                # ================================================================
                
                caller_number = booking_details.get('caller_number')
                patient_id = booking_details.get('patient_id')
                is_new_patient = booking_details.get('is_new_patient', True)
                
                logger.info(f"[BookingPersist] 👤 Patient lookup/creation...")
                
                if patient_id:
                    # Existing patient - verify exists
                    patient = Patient.query.filter_by(
                        id=patient_id,
                        tenant_id=tenant_id
                    ).first()
                    
                    if not patient:
                        logger.error(f"[BookingPersist] ❌ Patient not found: {patient_id}")
                        return BookingPersistenceResult(
                            success=False,
                            error_message="Patient not found in database"
                        )
                    
                    logger.info(f"[BookingPersist] ✓ Existing patient: {patient.id} ({patient.name})")
                
                else:
                    # New patient - create record
                    if not caller_number or not booking_details.get('patient_name'):
                        logger.error(f"[BookingPersist] ❌ Missing required fields for new patient")
                        return BookingPersistenceResult(
                            success=False,
                            error_message="Missing patient name or phone number"
                        )
                    
                    # Check for existing patient with same phone
                    existing_patient = Patient.query.filter_by(
                        tenant_id=tenant_id,
                        mobile_e164=caller_number
                    ).first()
                    
                    if existing_patient:
                        logger.warning(f"[BookingPersist] ⚠️ Patient already exists, reusing: {existing_patient.id}")
                        patient = existing_patient
                        patient_id = patient.id
                    
                    else:
                        # Create new patient
                        # Generate UHID (unique health ID)
                        uhid = f"APL-{tenant_id}-{uuid.uuid4().hex[:8].upper()}"
                        
                        patient = Patient(
                            tenant_id=tenant_id,
                            uhid=uhid,
                            name=booking_details.get('patient_name'),
                            mobile_e164=caller_number,
                            age=booking_details.get('patient_age', 0),
                            gender=booking_details.get('patient_gender', 'M'),
                            created_at=datetime.utcnow()
                        )
                        
                        db.session.add(patient)
                        db.session.flush()  # Get the ID without committing
                        patient_id = patient.id
                        
                        logger.info(f"[BookingPersist] ✓ New patient created: {patient_id} ({patient.uhid})")
                
                # ================================================================
                # STEP 2: SERVICE LOOKUP
                # ================================================================
                
                service_id = booking_details.get('selected_service_id')
                service_name = booking_details.get('selected_service_name')
                
                logger.info(f"[BookingPersist] 🔍 Service lookup...")
                
                if not service_id:
                    # Try to match service by name
                    test = Test.query.filter_by(
                        tenant_id=tenant_id
                    ).filter(
                        Test.name_en.ilike(f"%{service_name}%")
                    ).first()
                    
                    if test:
                        service_id = test.id
                        logger.info(f"[BookingPersist] ✓ Service matched: {test.id} ({test.name_en})")
                    else:
                        # Service not found - this would cause booking to fail
                        logger.error(f"[BookingPersist] ❌ Service not found: {service_name}")
                        return BookingPersistenceResult(
                            success=False,
                            error_message=f"Service '{service_name}' not found in database"
                        )
                
                # ================================================================
                # STEP 3: SLOT RESERVATION AND VERIFICATION
                # ================================================================
                
                slot_id = booking_details.get('slot_id')
                appointment_date = booking_details.get('appointment_date')
                
                logger.info(f"[BookingPersist] 🔒 Slot verification...")
                
                slot = Slot.query.filter_by(
                    id=slot_id,
                    tenant_id=tenant_id
                ).with_for_update().first()
                
                if not slot:
                    logger.error(f"[BookingPersist] ❌ Slot not found: {slot_id}")
                    db.session.rollback()
                    return BookingPersistenceResult(
                        success=False,
                        error_message="Slot not found"
                    )
                
                # Check availability one last time
                available = slot.capacity - slot.booked
                if available <= 0:
                    logger.error(f"[BookingPersist] ❌ Slot is full: {slot_id}")
                    db.session.rollback()
                    return BookingPersistenceResult(
                        success=False,
                        error_message="Slot is no longer available"
                    )
                
                # Reserve the slot (increment booked count)
                slot.booked += 1
                logger.info(f"[BookingPersist] ✓ Slot reserved: {slot_id} (booked: {slot.booked}/{slot.capacity})")
                
                # ================================================================
                # STEP 4: CREATE BOOKING RECORD
                # ================================================================
                
                logger.info(f"[BookingPersist] 📝 Creating booking record...")
                
                booking_ref = BookingPersistenceEngine._generate_booking_reference(tenant_id)
                
                booking = Booking(
                    booking_ref=booking_ref,
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    mode=booking_details.get('collection_type', 'center'),
                    address=booking_details.get('collection_address'),
                    pin=booking_details.get('collection_pin'),
                    slot_id=slot_id,
                    status='confirmed',
                    total=booking_details.get('total_amount', 0),
                    call_id=call_id,
                    created_at=datetime.utcnow()
                )
                
                db.session.add(booking)
                db.session.flush()  # Get the ID
                booking_id = booking.id
                
                logger.info(f"[BookingPersist] ✓ Booking created: {booking_id} (ref: {booking_ref})")
                
                # ================================================================
                # STEP 5: CREATE BOOKING ITEMS
                # ================================================================
                
                logger.info(f"[BookingPersist] 📦 Creating booking items...")
                
                if service_id:
                    # Get test details for amount
                    test = Test.query.get(service_id)
                    test_amount = float(test.price) if test else 0
                    
                    booking_item = BookingItem(
                        booking_id=booking_id,
                        test_id=service_id,
                        price=test_amount,
                        created_at=datetime.utcnow()
                    )
                    
                    db.session.add(booking_item)
                    logger.info(f"[BookingPersist] ✓ Booking item created: test={service_id}")
                
                # ================================================================
                # STEP 6: UPDATE CALL LOG
                # ================================================================
                
                logger.info(f"[BookingPersist] 📞 Updating call log...")
                
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if call_log:
                    call_log.booking_id = booking_id
                    call_log.patient_id = patient_id
                    logger.info(f"[BookingPersist] ✓ Call log linked to booking")
                
                # ================================================================
                # STEP 7: COMMIT TRANSACTION
                # ================================================================
                
                logger.info(f"[BookingPersist] 💾 Committing transaction...")
                
                db.session.commit()
                
                logger.info(f"[BookingPersist] ✅ BOOKING PERSISTED SUCCESSFULLY!")
                logger.info(f"[BookingPersist]    ├─ Booking ID: {booking_id}")
                logger.info(f"[BookingPersist]    ├─ Booking Ref: {booking_ref}")
                logger.info(f"[BookingPersist]    ├─ Patient ID: {patient_id}")
                logger.info(f"[BookingPersist]    ├─ Slot ID: {slot_id}")
                logger.info(f"[BookingPersist]    └─ Call ID: {call_id}")
                
                return BookingPersistenceResult(
                    success=True,
                    booking_id=booking_id,
                    booking_ref=booking_ref,
                    patient_id=patient_id,
                    details={
                        'booking_ref': booking_ref,
                        'appointment_date': appointment_date,
                        'service': service_name,
                        'patient_name': booking_details.get('patient_name'),
                        'collection_type': booking_details.get('collection_type')
                    }
                )
            
            except Exception as e:
                logger.error(f"[BookingPersist] ❌ Error during booking persistence: {str(e)}")
                logger.error(f"[BookingPersist]    └─ Exception: {type(e).__name__}")
                
                # Rollback the entire transaction
                db.session.rollback()
                
                return BookingPersistenceResult(
                    success=False,
                    error_message=f"Failed to persist booking: {str(e)}"
                )
    
    @staticmethod
    def lookup_booking_by_reference(
        booking_ref: str,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Lookup booking details by reference number.
        
        🔥 PHASE 7 & 8: Wrapped with app.app_context()
        """
        
        from ..models import db, Booking
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                booking = Booking.query.filter_by(
                    booking_ref=booking_ref,
                    tenant_id=tenant_id
                ).first()
                
                if not booking:
                    return None
                
                return {
                    'booking_id': booking.id,
                    'booking_ref': booking.booking_ref,
                    'patient_id': booking.patient_id,
                    'slot_id': booking.slot_id,
                    'status': booking.status,
                    'collection_type': booking.mode,
                    'created_at': booking.created_at.isoformat()
                }
            
            except Exception as e:
                logger.error(f"[BookingPersist] ❌ Error looking up booking: {str(e)}")
                return None
    
    @staticmethod
    def cancel_booking(
        booking_id: int,
        tenant_id: int,
        reason: Optional[str] = None,
        app: Optional[Any] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Cancel a booking and release the slot.
        
        🔥 PHASE 7 & 8: Wrapped with app.app_context()
        """
        
        from ..models import db, Booking, Slot
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                logger.info(f"[BookingPersist] 🗑️ Cancelling booking {booking_id}")
                
                booking = Booking.query.filter_by(
                    id=booking_id,
                    tenant_id=tenant_id
                ).first()
                
                if not booking:
                    return False, "Booking not found"
                
                # Release the slot
                slot = Slot.query.get(booking.slot_id)
                if slot and slot.booked > 0:
                    slot.booked -= 1
                    logger.info(f"[BookingPersist] ✓ Slot released: {slot.id}")
                
                # Update booking status
                booking.status = 'cancelled'
                
                db.session.commit()
                
                logger.info(f"[BookingPersist] ✅ Booking cancelled: {booking_id}")
                return True, None
            
            except Exception as e:
                logger.error(f"[BookingPersist] ❌ Error cancelling booking: {str(e)}")
                db.session.rollback()
                return False, str(e)


if __name__ == "__main__":
    print("\n" + "="*80)
    print("BOOKING PERSISTENCE ENGINE - SAMPLE")
    print("="*80 + "\n")
    
    # Example booking details
    sample_booking = {
        'caller_number': '+919876543210',
        'patient_name': 'Rohit Kumar',
        'patient_age': 28,
        'patient_gender': 'M',
        'selected_service_id': 1,
        'selected_service_name': 'Complete Blood Count',
        'appointment_date': '2024-12-20',
        'slot_id': 1,
        'collection_type': 'center',
        'total_amount': 500,
        'is_new_patient': True
    }
    
    print("Sample booking to persist:")
    for key, value in sample_booking.items():
        print(f"  {key}: {value}")
    
    print("\nBooking reference generation example:")
    for i in range(3):
        ref = BookingPersistenceEngine._generate_booking_reference(tenant_id=1)
        print(f"  • {ref}")
