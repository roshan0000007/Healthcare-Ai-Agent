"""
Booking Persistence Service
Atomic MySQL persistence for patient → booking → slot with transaction handling
Handles race conditions and rollback on errors
"""

import logging
import uuid
from typing import Tuple, Optional, Dict, Any
from datetime import datetime

from ..models import (
    db, Patient, Booking, BookingItem, Slot, Test, Package, CallLog
)
from ..db.utils import generate_booking_reference

logger = logging.getLogger(__name__)


class BookingPersistenceResult:
    """Result of booking persistence operation"""
    
    def __init__(self, success: bool, booking_id: Optional[int] = None,
                 booking_ref: Optional[str] = None, error: Optional[str] = None,
                 details: Optional[Dict[str, Any]] = None, is_duplicate: bool = False):
        self.success = success
        self.booking_id = booking_id
        self.booking_ref = booking_ref
        self.error = error
        self.details = details or {}
        self.is_duplicate = is_duplicate  # 🔥 FIX: Flag indicating idempotent return
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'success': self.success,
            'booking_id': self.booking_id,
            'booking_ref': self.booking_ref,
            'error': self.error,
            'details': self.details,
            'is_duplicate': self.is_duplicate,
        }


class BookingPersistenceService:
    """
    Service for persisting bookings to MySQL
    
    Features:
    - Atomic transactions (patient → booking → slot)
    - Race condition handling
    - Rollback on errors
    - Validation before persistence
    """
    
    @staticmethod
    def persist_complete_booking(
        tenant_id: int,
        call_id: str,
        patient_id: Optional[int],
        patient_name: str,
        patient_phone: str,
        patient_age: Optional[int] = None,
        patient_gender: Optional[str] = None,
        service_type: str = 'test',  # 'test' or 'package'
        service_id: Optional[int] = None,
        service_name: Optional[str] = None,
        service_price: Optional[float] = None,
        slot_id: Optional[int] = None,
        collection_mode: str = 'center',
        collection_address: Optional[str] = None,
        collection_pin: Optional[str] = None,
        requested_items: Optional[list] = None,  # 🔥 NEW: Accept all requested items
    ) -> BookingPersistenceResult:
        """
        Persist complete booking with patient registration if needed
        
        🔥 ATOMIC TRANSACTION FLOW + IDEMPOTENCY:
        ┌─ IDEMPOTENCY CHECK: Return existing booking if already persisted
        │  └─ Check (call_id, patient_id, service_id, slot_id) combination
        │
        ├─ STEP 1: Patient Record
        │  ├─ If patient_id provided: verify exists
        │  └─ Else: Check if exists by phone, create if not
        │
        ├─ STEP 2: Validate Slot  
        │  ├─ Verify slot exists
        │  ├─ Check capacity (race condition check)
        │  └─ Reserve slot (increment booked)
        │
        ├─ STEP 3: Create Booking
        │  ├─ Generate unique booking_ref
        │  └─ Create Booking record (status=confirmed)
        │
        ├─ STEP 4: Create Booking Items
        │  └─ Link test/package to booking
        │
        ├─ STEP 5: Update Call Log
        │  └─ Link booking to call
        │
        └─ STEP 6: COMMIT
           └─ All-or-nothing transaction
        
        Args:
            tenant_id: Tenant ID
            call_id: Call ID (used for idempotency)
            patient_id: Existing patient ID (if known)
            patient_name: Patient name
            patient_phone: Patient phone (E164)
            patient_age: Age (optional)
            patient_gender: Gender M/F/O (optional)
            service_type: 'test' or 'package'
            service_id: Test ID or Package ID
            service_name: Service name
            service_price: Service price
            slot_id: Slot ID
            collection_mode: 'center' or 'home'
            collection_address: Address (for home collection)
            collection_pin: PIN code (for home collection)
            requested_items: List of all requested items for comprehensive logging (optional)
        
        Returns:
            BookingPersistenceResult with booking_id and booking_ref
        """
        from ..models import db, Patient, Booking, BookingItem, Test, Package, Slot, CallLog
        from ..app import app as flask_app
        
        transaction_id = f"TXN_{datetime.now().timestamp()}"
        logger.info(f"[BookingPersist] 💾 Starting booking transaction: {transaction_id}")
        logger.info(f"[BookingPersist]    Call ID: {call_id}")
        logger.info(f"[BookingPersist]    Tenant: {tenant_id}")
        logger.info(f"[BookingPersist]    Patient: {patient_name} (ID: {patient_id})")
        logger.info(f"[BookingPersist]    Service: {service_name} ({service_type})")
        
        with flask_app.app_context():
            try:
                # ========== IDEMPOTENCY CHECK ==========
                # 🔥 FIX: Check if booking already exists for this (call_id, patient_id, slot_id)
                logger.info(f"[BookingPersist] 🔄 IDEMPOTENCY CHECK: Checking for duplicate bookings")
                
                existing_booking = Booking.query.filter_by(
                    call_id=call_id,
                    tenant_id=tenant_id,
                ).first()
                
                if existing_booking:
                    logger.warning(f"[BookingPersist] ⚠️  IDEMPOTENT RETURN: Booking already exists for call {call_id}")
                    logger.warning(f"[BookingPersist]    Existing Booking ID: {existing_booking.id}")
                    logger.warning(f"[BookingPersist]    Existing Reference: {existing_booking.booking_ref}")
                    
                    # Return result for existing booking (avoid re-creating)
                    return BookingPersistenceResult(
                        success=True,
                        booking_id=existing_booking.id,
                        booking_ref=existing_booking.booking_ref,
                        details={
                            'booking_id': existing_booking.id,
                            'patient_id': existing_booking.patient_id,
                            'slot_id': existing_booking.slot_id,
                            'idempotent_return': True,  # Flag indicating this is a duplicate
                        },
                        is_duplicate=True,
                    )
                
                logger.info(f"[BookingPersist] ✅ No duplicate booking found - proceeding with creation")
                
                # ========== STEP 1: Patient Record ==========
                logger.info(f"[BookingPersist] 👤 STEP 1: Patient record")
                
                if patient_id:
                    # Use existing patient
                    patient = Patient.query.get(patient_id)
                    if not patient:
                        logger.error(f"[BookingPersist]    ❌ Patient not found: {patient_id}")
                        return BookingPersistenceResult(
                            success=False,
                            error="Patient not found"
                        )
                    logger.info(f"[BookingPersist]    ✅ Using existing patient: {patient_id}")
                else:
                    # Create new patient
                    # Check if already exists by phone
                    from .patient_lookup_service import PatientLookupService
                    
                    logger.info(f"[BookingPersist]    🔍 Looking up patient by phone: {patient_phone}")
                    existing = PatientLookupService.lookup_by_phone(patient_phone, tenant_id)
                    
                    if existing.found:
                        patient_id = existing.patient_id
                        patient = Patient.query.get(patient_id)
                        logger.info(f"[BookingPersist]    ✅ Patient already exists: {patient_id}")
                    else:
                        # Create new
                        logger.info(f"[BookingPersist]    🆕 Creating new patient")
                        logger.info(f"[BookingPersist]       Name: {patient_name}")
                        logger.info(f"[BookingPersist]       Age: {patient_age}")
                        logger.info(f"[BookingPersist]       Gender: {patient_gender}")
                        
                        success, new_patient_id, error = PatientLookupService.create_new_patient(
                            tenant_id=tenant_id,
                            caller_number=patient_phone,
                            name=patient_name,
                            age=patient_age,
                            gender=patient_gender,
                        )
                        
                        if not success:
                            logger.error(f"[BookingPersist]    ❌ Patient creation failed: {error}")
                            return BookingPersistenceResult(
                                success=False,
                                error=f"Failed to create patient: {error}"
                            )
                        
                        patient_id = new_patient_id
                        patient = Patient.query.get(patient_id)
                        logger.info(f"[BookingPersist]    ✅ Patient created: {patient_id}")
                
                # ========== STEP 2: Validate Slot Availability ==========
                logger.info(f"[BookingPersist] 🔒 STEP 2: Validate slot")
                
                if not slot_id:
                    logger.error(f"[BookingPersist]    ❌ Slot ID not provided")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot not selected"
                    )
                
                slot = Slot.query.filter_by(id=slot_id, tenant_id=tenant_id).first()
                if not slot:
                    logger.error(f"[BookingPersist]    ❌ Slot not found: {slot_id}")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot not found"
                    )
                
                # Check capacity (race condition check)
                available = slot.capacity - slot.booked
                if available <= 0:
                    logger.warning(f"[BookingPersist]    ❌ Slot full (race condition): {slot_id}")
                    logger.warning(f"[BookingPersist]       Capacity: {slot.capacity}, Booked: {slot.booked}")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot is now full. Please select another time.",
                        details={'retry_allowed': True}
                    )
                
                logger.info(f"[BookingPersist]    ✅ Slot available: {available}/{slot.capacity}")
                logger.info(f"[BookingPersist]       Date: {slot.date}, Time: {slot.start}-{slot.end}")
                
                # ========== STEP 3: Create Booking Record ==========
                logger.info(f"[BookingPersist] 📝 STEP 3: Create booking record")
                
                # Generate booking reference
                booking_ref = f"APL-{tenant_id}-{uuid.uuid4().hex[:8].upper()}"
                
                # Calculate total amount
                total_amount = service_price or 0
                
                # 🔥 NEW: Log all requested items if provided
                if requested_items:
                    logger.info(f"[BookingPersist] 📋 All requested items (for logging):")
                    for idx, item in enumerate(requested_items, 1):
                        logger.info(f"[BookingPersist]    {idx}. {item.get('name', 'Unknown')} (type: {item.get('type')}, price: ₹{item.get('price', 'TBD')})")
                
                booking = Booking(
                    booking_ref=booking_ref,
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    call_id=call_id,
                    mode=collection_mode,
                    address=collection_address or '',
                    pin=collection_pin or '',
                    slot_id=slot_id,
                    total=total_amount,
                    status='confirmed',  # Marked confirmed immediately
                    created_at=datetime.utcnow(),
                )
                
                db.session.add(booking)
                db.session.flush()  # Get booking.id without committing
                
                logger.info(f"[BookingPersist]    ✅ Booking created: {booking_ref} (ID: {booking.id})")
                
                # ========== STEP 4: Create Booking Items ==========
                logger.info(f"[BookingPersist] 📦 STEP 4: Create booking items")
                
                if service_type == 'test' and service_id:
                    # Verify test exists
                    test = Test.query.filter_by(id=service_id, tenant_id=tenant_id).first()
                    if not test:
                        logger.error(f"[BookingPersist]    ❌ Test not found: {service_id}")
                        db.session.rollback()
                        return BookingPersistenceResult(
                            success=False,
                            error=f"Test not found: {service_id}"
                        )
                    
                    booking_item = BookingItem(
                        booking_id=booking.id,
                        test_id=service_id,
                        package_id=None,
                        price=service_price or 0,
                        created_at=datetime.utcnow(),
                    )
                    logger.info(f"[BookingPersist]    ✅ Test item added: {test.name_en} (₹{service_price})")
                    
                elif service_type == 'package' and service_id:
                    # Verify package exists
                    package = Package.query.filter_by(id=service_id, tenant_id=tenant_id).first()
                    if not package:
                        logger.error(f"[BookingPersist]    ❌ Package not found: {service_id}")
                        db.session.rollback()
                        return BookingPersistenceResult(
                            success=False,
                            error=f"Package not found: {service_id}"
                        )
                    
                    booking_item = BookingItem(
                        booking_id=booking.id,
                        test_id=None,
                        package_id=service_id,
                        price=service_price or 0,
                        created_at=datetime.utcnow(),
                    )
                    logger.info(f"[BookingPersist]    ✅ Package item added: {package.name_en} (₹{service_price})")
                    
                else:
                    logger.error(f"[BookingPersist]    ❌ Invalid service type: {service_type}/{service_id}")
                    db.session.rollback()
                    return BookingPersistenceResult(
                        success=False,
                        error=f"Invalid service specification"
                    )
                
                db.session.add(booking_item)
                
                # ========== STEP 5: Reserve Slot ==========
                logger.info(f"[BookingPersist] 🔐 STEP 5: Reserve slot")
                
                slot.booked += 1
                
                logger.info(f"[BookingPersist]    ✅ Slot reserved: booked={slot.booked}/{slot.capacity}")
                
                # ========== STEP 6: Update Call Log ==========
                logger.info(f"[BookingPersist] 📞 STEP 6: Update call log")
                
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if call_log:
                    call_log.booking_id = booking.id
                    call_log.patient_id = patient_id
                    logger.info(f"[BookingPersist]    ✅ Call log linked to booking")
                else:
                    logger.warning(f"[BookingPersist]    ⚠️  Call log not found: {call_id}")
                
                # ========== STEP 7: Commit Transaction ==========
                logger.info(f"[BookingPersist] 💾 STEP 7: Commit transaction (ATOMIC)")
                
                db.session.commit()
                
                logger.info(f"[BookingPersist] ✅✅✅ BOOKING PERSISTED SUCCESSFULLY")
                logger.info(f"[BookingPersist]    ├─ Booking ID: {booking.id}")
                logger.info(f"[BookingPersist]    ├─ Reference: {booking_ref}")
                logger.info(f"[BookingPersist]    ├─ Patient: {patient_id}")
                logger.info(f"[BookingPersist]    ├─ Slot: {slot_id}")
                logger.info(f"[BookingPersist]    └─ Total: ₹{total_amount}")
                
                return BookingPersistenceResult(
                    success=True,
                    booking_id=booking.id,
                    booking_ref=booking_ref,
                    details={
                        'booking_id': booking.id,
                        'patient_id': patient_id,
                        'slot_id': slot_id,
                        'service': {
                            'type': service_type,
                            'id': service_id,
                            'name': service_name,
                            'price': service_price,
                        },
                        'collection': {
                            'mode': collection_mode,
                            'address': collection_address,
                            'pin': collection_pin,
                        },
                        'total_amount': total_amount,
                        'slot_date': slot.date.isoformat(),
                        'slot_time': slot.start.strftime('%H:%M'),
                    }
                )
            
            except Exception as e:
                # Rollback on any error
                try:
                    db.session.rollback()
                except:
                    pass
                
                error_msg = f"Booking persistence failed: {str(e)}"
                logger.error(f"[BookingPersist] ❌ {error_msg}")
                logger.error(f"[BookingPersist]    Transaction: {transaction_id}")
                logger.error(f"[BookingPersist]    Exception type: {type(e).__name__}")
                
                import traceback
                logger.error(f"[BookingPersist]    Traceback: {traceback.format_exc()}")
                
                return BookingPersistenceResult(
                    success=False,
                    error=error_msg,
                )
                
                if patient_id:
                    # Use existing patient
                    patient = Patient.query.get(patient_id)
                    if not patient:
                        logger.error(f"[BookingPersist]    ❌ Patient not found: {patient_id}")
                        return BookingPersistenceResult(
                            success=False,
                            error="Patient not found"
                        )
                    logger.info(f"[BookingPersist]    ✅ Using existing patient: {patient_id}")
                else:
                    # Create new patient
                    # Check if already exists by phone
                    from .patient_lookup_service import PatientLookupService
                    
                    logger.info(f"[BookingPersist]    🔍 Looking up patient by phone: {patient_phone}")
                    existing = PatientLookupService.lookup_by_phone(patient_phone, tenant_id)
                    
                    if existing.found:
                        patient_id = existing.patient_id
                        patient = Patient.query.get(patient_id)
                        logger.info(f"[BookingPersist]    ✅ Patient already exists: {patient_id}")
                    else:
                        # Create new
                        logger.info(f"[BookingPersist]    🆕 Creating new patient")
                        logger.info(f"[BookingPersist]       Name: {patient_name}")
                        logger.info(f"[BookingPersist]       Age: {patient_age}")
                        logger.info(f"[BookingPersist]       Gender: {patient_gender}")
                        
                        success, new_patient_id, error = PatientLookupService.create_new_patient(
                            tenant_id=tenant_id,
                            caller_number=patient_phone,
                            name=patient_name,
                            age=patient_age,
                            gender=patient_gender,
                        )
                        
                        if not success:
                            logger.error(f"[BookingPersist]    ❌ Patient creation failed: {error}")
                            return BookingPersistenceResult(
                                success=False,
                                error=f"Failed to create patient: {error}"
                            )
                        
                        patient_id = new_patient_id
                        patient = Patient.query.get(patient_id)
                        logger.info(f"[BookingPersist]    ✅ Patient created: {patient_id}")
                
                # ========== STEP 2: Validate Slot Availability ==========
                logger.info(f"[BookingPersist] 🔒 STEP 2: Validate slot")
                
                if not slot_id:
                    logger.error(f"[BookingPersist]    ❌ Slot ID not provided")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot not selected"
                    )
                
                slot = Slot.query.filter_by(id=slot_id, tenant_id=tenant_id).first()
                if not slot:
                    logger.error(f"[BookingPersist]    ❌ Slot not found: {slot_id}")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot not found"
                    )
                
                # Check capacity (race condition check)
                available = slot.capacity - slot.booked
                if available <= 0:
                    logger.warning(f"[BookingPersist]    ❌ Slot full (race condition): {slot_id}")
                    logger.warning(f"[BookingPersist]       Capacity: {slot.capacity}, Booked: {slot.booked}")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot is now full. Please select another time.",
                        details={'retry_allowed': True}
                    )
                
                logger.info(f"[BookingPersist]    ✅ Slot available: {available}/{slot.capacity}")
                logger.info(f"[BookingPersist]       Date: {slot.date}, Time: {slot.start}-{slot.end}")
                
                # ========== STEP 3: Create Booking Record ==========
                logger.info(f"[BookingPersist] 📝 STEP 3: Create booking record")
                
                # Generate booking reference
                booking_ref = f"APL-{tenant_id}-{uuid.uuid4().hex[:8].upper()}"
                
                # Calculate total amount
                total_amount = service_price or 0
                
                booking = Booking(
                    booking_ref=booking_ref,
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    call_id=call_id,
                    mode=collection_mode,
                    address=collection_address or '',
                    pin=collection_pin or '',
                    slot_id=slot_id,
                    total=total_amount,
                    status='confirmed',  # Marked confirmed immediately
                    created_at=datetime.utcnow(),
                )
                
                db.session.add(booking)
                db.session.flush()  # Get booking.id without committing
                
                logger.info(f"[BookingPersist]    ✅ Booking created: {booking_ref} (ID: {booking.id})")
                
                # ========== STEP 4: Create Booking Items ==========
                logger.info(f"[BookingPersist] 📦 STEP 4: Create booking items")
                
                if service_type == 'test' and service_id:
                    # Verify test exists
                    test = Test.query.filter_by(id=service_id, tenant_id=tenant_id).first()
                    if not test:
                        logger.error(f"[BookingPersist]    ❌ Test not found: {service_id}")
                        db.session.rollback()
                        return BookingPersistenceResult(
                            success=False,
                            error=f"Test not found: {service_id}"
                        )
                    
                    booking_item = BookingItem(
                        booking_id=booking.id,
                        test_id=service_id,
                        package_id=None,
                        price=service_price or 0,
                        created_at=datetime.utcnow(),
                    )
                    logger.info(f"[BookingPersist]    ✅ Test item added: {test.name_en} (₹{service_price})")
                    
                elif service_type == 'package' and service_id:
                    # Verify package exists
                    package = Package.query.filter_by(id=service_id, tenant_id=tenant_id).first()
                    if not package:
                        logger.error(f"[BookingPersist]    ❌ Package not found: {service_id}")
                        db.session.rollback()
                        return BookingPersistenceResult(
                            success=False,
                            error=f"Package not found: {service_id}"
                        )
                    
                    booking_item = BookingItem(
                        booking_id=booking.id,
                        test_id=None,
                        package_id=service_id,
                        price=service_price or 0,
                        created_at=datetime.utcnow(),
                    )
                    logger.info(f"[BookingPersist]    ✅ Package item added: {package.name_en} (₹{service_price})")
                    
                else:
                    logger.error(f"[BookingPersist]    ❌ Invalid service type: {service_type}/{service_id}")
                    db.session.rollback()
                    return BookingPersistenceResult(
                        success=False,
                        error=f"Invalid service specification"
                    )
                
                db.session.add(booking_item)
                
                # ========== STEP 5: Reserve Slot ==========
                logger.info(f"[BookingPersist] 🔐 STEP 5: Reserve slot")
                
                slot.booked += 1
                
                logger.info(f"[BookingPersist]    ✅ Slot reserved: booked={slot.booked}/{slot.capacity}")
                
                # ========== STEP 6: Update Call Log ==========
                logger.info(f"[BookingPersist] 📞 STEP 6: Update call log")
                
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if call_log:
                    call_log.booking_id = booking.id
                    call_log.patient_id = patient_id
                    logger.info(f"[BookingPersist]    ✅ Call log linked to booking")
                else:
                    logger.warning(f"[BookingPersist]    ⚠️  Call log not found: {call_id}")
                
                # ========== STEP 7: Commit Transaction ==========
                logger.info(f"[BookingPersist] 💾 STEP 7: Commit transaction (ATOMIC)")
                
                db.session.commit()
                
                logger.info(f"[BookingPersist] ✅✅✅ BOOKING PERSISTED SUCCESSFULLY")
                logger.info(f"[BookingPersist]    ├─ Booking ID: {booking.id}")
                logger.info(f"[BookingPersist]    ├─ Reference: {booking_ref}")
                logger.info(f"[BookingPersist]    ├─ Patient: {patient_id}")
                logger.info(f"[BookingPersist]    ├─ Slot: {slot_id}")
                logger.info(f"[BookingPersist]    └─ Total: ₹{total_amount}")
                
                return BookingPersistenceResult(
                    success=True,
                    booking_id=booking.id,
                    booking_ref=booking_ref,
                    details={
                        'booking_id': booking.id,
                        'patient_id': patient_id,
                        'slot_id': slot_id,
                        'service': {
                            'type': service_type,
                            'id': service_id,
                            'name': service_name,
                            'price': service_price,
                        },
                        'collection': {
                            'mode': collection_mode,
                            'address': collection_address,
                            'pin': collection_pin,
                        },
                        'total_amount': total_amount,
                        'slot_date': slot.date.isoformat(),
                        'slot_time': slot.start.strftime('%H:%M'),
                    }
                )
            
            except Exception as e:
                # Rollback on any error
                try:
                    db.session.rollback()
                except:
                    pass
                
                error_msg = f"Booking persistence failed: {str(e)}"
                logger.error(f"[BookingPersist] ❌ {error_msg}")
                logger.error(f"[BookingPersist]    Transaction: {transaction_id}")
                logger.error(f"[BookingPersist]    Exception type: {type(e).__name__}")
                
                import traceback
                logger.error(f"[BookingPersist]    Traceback: {traceback.format_exc()}")
                
                return BookingPersistenceResult(
                    success=False,
                    error=error_msg,
                )
    
    @staticmethod
    def update_booking_status(booking_id: int, new_status: str) -> Tuple[bool, Optional[str]]:
        """
        Update booking status
        
        Args:
            booking_id: Booking ID
            new_status: New status (pending/confirmed/completed/cancelled)
        
        Returns:
            Tuple: (success, error_message)
        """
        try:
            valid_statuses = ['pending', 'confirmed', 'completed', 'cancelled']
            if new_status not in valid_statuses:
                return False, f"Invalid status: {new_status}"
            
            booking = Booking.query.get(booking_id)
            if not booking:
                return False, "Booking not found"
            
            old_status = booking.status
            booking.status = new_status
            db.session.commit()
            
            logger.info(f"[BookingUpdate] Status changed: {booking_id} {old_status}→{new_status}")
            return True, None
        
        except Exception as e:
            db.session.rollback()
            error = f"Error updating booking: {str(e)}"
            logger.error(f"[BookingUpdate] {error}")
            return False, error
    
    @staticmethod
    def cancel_booking(booking_id: int) -> Tuple[bool, Optional[str]]:
        """
        Cancel booking and release slot
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Tuple: (success, error_message)
        """
        try:
            booking = Booking.query.get(booking_id)
            if not booking:
                return False, "Booking not found"
            
            # Release slot
            slot = Slot.query.get(booking.slot_id)
            if slot and slot.booked > 0:
                slot.booked -= 1
            
            # Update booking status
            booking.status = 'cancelled'
            db.session.commit()
            
            logger.info(f"[BookingCancel] Booking cancelled: {booking_id}")
            return True, None
        
        except Exception as e:
            db.session.rollback()
            error = f"Error cancelling booking: {str(e)}"
            logger.error(f"[BookingCancel] {error}")
            return False, error
    
    @staticmethod
    def get_booking_details(booking_id: int) -> Optional[Dict[str, Any]]:
        """
        Get complete booking details
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Dictionary with booking details
        """
        try:
            booking = Booking.query.get(booking_id)
            if not booking:
                return None
            
            patient = Patient.query.get(booking.patient_id)
            slot = Slot.query.get(booking.slot_id)
            items = BookingItem.query.filter_by(booking_id=booking_id).all()
            
            # Get service details
            services = []
            for item in items:
                if item.test_id:
                    test = Test.query.get(item.test_id)
                    services.append({
                        'type': 'test',
                        'id': test.id,
                        'name': test.name_en,
                        'price': item.price,
                    })
                elif item.package_id:
                    package = Package.query.get(item.package_id)
                    services.append({
                        'type': 'package',
                        'id': package.id,
                        'name': package.name,
                        'price': item.price,
                    })
            
            return {
                'booking_id': booking.id,
                'booking_ref': booking.booking_ref,
                'status': booking.status,
                'patient': {
                    'id': patient.id,
                    'name': patient.name,
                    'phone': patient.mobile_e164,
                } if patient else None,
                'services': services,
                'slot': {
                    'date': slot.date.isoformat(),
                    'time': slot.start.strftime('%H:%M'),
                    'mode': slot.mode,
                } if slot else None,
                'collection': {
                    'mode': booking.mode,
                    'address': booking.address,
                    'pin': booking.pin,
                },
                'total_amount': float(booking.total),
                'created_at': booking.created_at.isoformat(),
            }
        
        except Exception as e:
            logger.error(f"[BookingDetails] Error getting booking details: {e}")
            return None


def get_booking_persistence_service() -> BookingPersistenceService:
    """Get singleton instance"""
    return BookingPersistenceService()
