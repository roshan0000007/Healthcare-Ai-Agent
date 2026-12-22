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
    
    # ------------------------------------------------------------------
    # 🔥 SLOT RESOLUTION HELPERS
    # bookings.slot_id is NOT NULL, so every booking row (confirmed or partial)
    # must point at a slots row. These helpers map the caller's spoken
    # date/time/mode to a real slot, and (partial only) fall back to an
    # unbookable placeholder slot (capacity=0) so availability is never affected.
    # ------------------------------------------------------------------
    @staticmethod
    def _parse_date(date_str: Optional[str]):
        from datetime import date as _date, timedelta
        if not date_str:
            return None
        s = str(date_str).strip().lower()
        if s in ('today', 'aaj', 'आज'):
            return _date.today()
        if s in ('tomorrow', 'kal', 'कल'):
            return _date.today() + timedelta(days=1)
        for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d', '%d-%b-%Y'):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        return None
    
    @staticmethod
    def _parse_time(time_str: Optional[str]):
        """Parse 'HH:MM', 'HH:MM:SS', '9', '9 am', '9:30 pm', 'morning', ... into datetime.time"""
        import re
        from datetime import time as _time
        if not time_str:
            return None
        s = str(time_str).strip().lower().replace('.', ':')
        named = {'morning': _time(9, 0), 'subah': _time(9, 0), 'afternoon': _time(14, 0),
                 'dopahar': _time(14, 0), 'evening': _time(17, 0), 'shaam': _time(17, 0)}
        for k, v in named.items():
            if k in s:
                return v
        m = re.search(r'(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*(am|pm|a m|p m)?', s)
        if not m:
            return None
        hour = int(m.group(1))
        minute = int(m.group(2) or 0)
        ampm = (m.group(3) or '').replace(' ', '')
        if ampm == 'pm' and hour < 12:
            hour += 12
        elif ampm == 'am' and hour == 12:
            hour = 0
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            return None
        return _time(hour, minute)
    
    @staticmethod
    def resolve_slot(
        tenant_id: int,
        date_str: Optional[str],
        time_str: Optional[str],
        mode: Optional[str] = None,
        require_capacity: bool = True,
        allow_nearest: bool = True,
    ):
        """Find the best real Slot for a date/time/mode. Must run inside app context.
        
        Match order: exact start time → slot window containing time → nearest start
        (if allow_nearest). Returns Slot or None.
        """
        slot_date = BookingPersistenceService._parse_date(date_str)
        if not slot_date:
            return None
        wanted = BookingPersistenceService._parse_time(time_str)
        
        # 🔥 Ensure real slot rows exist for this date (generated from operating hours)
        try:
            from .slot_query_service import SlotQueryService
            SlotQueryService.ensure_slots_for_date(tenant_id, slot_date)
        except Exception as gen_err:
            logger.warning(f"[BookingPersist] ⚠️ Could not generate slots for {slot_date}: {gen_err}")
        
        query = Slot.query.filter(Slot.tenant_id == tenant_id, Slot.date == slot_date)
        if mode in ('center', 'home'):
            query = query.filter(Slot.mode == mode)
        if require_capacity:
            query = query.filter(Slot.capacity > Slot.booked)
        else:
            query = query.filter(Slot.capacity > 0)  # never pick placeholder slots as "real"
        candidates = query.order_by(Slot.start).all()
        if not candidates:
            return None
        if wanted is None:
            return candidates[0] if allow_nearest else None
        
        for s in candidates:
            if s.start == wanted:
                return s
        for s in candidates:
            if s.start <= wanted < s.end:
                return s
        if not allow_nearest:
            return None
        to_min = lambda t: t.hour * 60 + t.minute
        return min(candidates, key=lambda s: abs(to_min(s.start) - to_min(wanted)))
    
    @staticmethod
    def _get_or_create_placeholder_slot(tenant_id: int, date_str: Optional[str],
                                        time_str: Optional[str], mode: Optional[str]):
        """Placeholder slot for partial bookings with no bookable slot (capacity=0 → never offered)."""
        from datetime import date as _date, time as _time, timedelta
        slot_date = BookingPersistenceService._parse_date(date_str) or _date.today()
        start = BookingPersistenceService._parse_time(time_str) or _time(0, 0)
        end_dt = datetime.combine(slot_date, start) + timedelta(minutes=30)
        end = end_dt.time() if end_dt.date() == slot_date else _time(23, 59)
        slot_mode = mode if mode in ('center', 'home') else 'center'
        
        slot = Slot.query.filter_by(tenant_id=tenant_id, date=slot_date, start=start,
                                    mode=slot_mode, capacity=0).first()
        if slot:
            return slot
        slot = Slot(tenant_id=tenant_id, date=slot_date, start=start, end=end,
                    mode=slot_mode, capacity=0, booked=0, created_at=datetime.utcnow())
        db.session.add(slot)
        db.session.flush()
        logger.info(f"[BookingPartial]    🆕 Placeholder slot created: ID {slot.id} "
                    f"({slot_date} {start.strftime('%H:%M')}, {slot_mode}, capacity=0)")
        return slot
    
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
        preferred_date: Optional[str] = None,  # 🔥 used to resolve slot when slot_id missing
        preferred_time: Optional[str] = None,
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
                
                slot = None
                if slot_id:
                    slot = Slot.query.filter_by(id=slot_id, tenant_id=tenant_id).first()
                    # Slot was picked before collection mode was known → prefer same time in chosen mode
                    if slot and collection_mode in ('center', 'home') and slot.mode != collection_mode:
                        alt = BookingPersistenceService.resolve_slot(
                            tenant_id, slot.date.isoformat(), slot.start.strftime('%H:%M'),
                            mode=collection_mode, require_capacity=True, allow_nearest=False)
                        if alt:
                            logger.info(f"[BookingPersist]    🔁 Switched slot {slot.id} → {alt.id} to match mode '{collection_mode}'")
                            slot = alt
                
                if not slot:
                    # 🔥 FIX: resolve from caller's date/time instead of failing outright
                    slot = BookingPersistenceService.resolve_slot(
                        tenant_id, preferred_date, preferred_time,
                        mode=collection_mode, require_capacity=True, allow_nearest=False)
                    if not slot:
                        slot = BookingPersistenceService.resolve_slot(
                            tenant_id, preferred_date, preferred_time,
                            mode=None, require_capacity=True, allow_nearest=False)
                    if slot:
                        logger.info(f"[BookingPersist]    ✅ Slot resolved from date/time: ID {slot.id} "
                                    f"({slot.date} {slot.start.strftime('%H:%M')}, {slot.mode})")
                
                if not slot:
                    logger.error(f"[BookingPersist]    ❌ No bookable slot (slot_id={slot_id}, "
                                 f"date={preferred_date}, time={preferred_time}, mode={collection_mode})")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot not selected",
                        details={'retry_allowed': True},
                    )
                slot_id = slot.id
                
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
                
                # 🔥 Names stored on the booking row (same values exported to Google Sheets)
                booking_patient_name = (patient_name if patient_name and patient_name != "Unknown" else None) \
                    or (patient.name if patient is not None and getattr(patient, 'name', None) else None)
                from .patient_lookup_service import sanitize_stored_name
                booking_patient_name = sanitize_stored_name(booking_patient_name)
                booking_service_name = service_name
                if not booking_service_name and requested_items:
                    booking_service_name = ", ".join(i.get('name') for i in requested_items if i.get('name')) or None
                
                booking = Booking(
                    booking_ref=booking_ref,
                    tenant_id=tenant_id,
                    patient_id=patient_id,
                    patient_name=(booking_patient_name or '')[:255] or None,
                    service_name=(booking_service_name or '')[:255] or None,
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
                
                booking_item = None
                if service_type == 'service' and service_id:
                    # Doctor/OPD consultation, ultrasound, radiology: no test/package row exists.
                    # The service is stored on bookings.service_name; no booking_items row.
                    logger.info(f"[BookingPersist]    ✅ Service booking ({service_id}): {booking_service_name} "
                                f"(stored on booking row, no test/package item)")
                
                elif service_type == 'test' and service_id:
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
                    logger.info(f"[BookingPersist]    ✅ Package item added: {package.name} (₹{service_price})")
                    
                else:
                    logger.error(f"[BookingPersist]    ❌ Invalid service type: {service_type}/{service_id}")
                    db.session.rollback()
                    return BookingPersistenceResult(
                        success=False,
                        error=f"Invalid service specification"
                    )
                
                if booking_item is not None:
                    db.session.add(booking_item)
                
                # ========== STEP 5: Reserve Slot ==========
                logger.info(f"[BookingPersist] 🔐 STEP 5: Reserve slot")
                
                # Row lock + re-check to avoid overbooking on concurrent calls
                locked_slot = Slot.query.filter_by(id=slot.id).with_for_update().first()
                if locked_slot is not None:
                    slot = locked_slot
                if slot.booked >= slot.capacity:
                    db.session.rollback()
                    logger.warning(f"[BookingPersist]    ❌ Slot filled concurrently: {slot.id}")
                    return BookingPersistenceResult(
                        success=False,
                        error="Slot is now full. Please select another time.",
                        details={'retry_allowed': True},
                    )
                slot.booked = (slot.booked or 0) + 1
                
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


    @staticmethod
    def persist_partial_booking(
        call_id: str,
        manager,  # BookingStateManager
    ) -> bool:
        """
        Persist partial/incomplete booking data to MySQL on call hangup.
        
        Called when call ends during booking flow, regardless of completion status.
        Saves whatever data was collected with status='partial' or 'incomplete'.
        
        🔥 PARTIAL BOOKING FLOW:
        ├─ Patient: Create or use existing (from name + phone)
        ├─ Booking: Create with status='partial'
        ├─ Items: Add collected service (if available)
        ├─ Slot: DO NOT reserve (no slot_id means incomplete)
        └─ CallLog: Link to booking for follow-up
        
        Args:
            call_id: Call ID
            manager: BookingStateManager with partially collected data
        
        Returns:
            bool: True if persisted successfully, False otherwise
        """
        from ..models import db, Patient, Booking, BookingItem, Slot, Test, Package, CallLog
        from ..app import app as flask_app
        from .patient_lookup_service import PatientLookupService
        
        transaction_id = f"PARTIAL_{call_id}_{datetime.now().timestamp()}"
        logger.info(f"[BookingPartial] 💾 Starting partial booking save: {transaction_id}")
        logger.info(f"[BookingPartial]    Call ID: {call_id}")
        logger.info(f"[BookingPartial]    Patient: {manager.state.patient_name or 'N/A'}")
        logger.info(f"[BookingPartial]    Service: {manager.state.selected_service_name or 'N/A'}")
        
        with flask_app.app_context():
            try:
                # ========== IDEMPOTENCY CHECK ==========
                # Check if partial booking already exists for this call
                logger.info(f"[BookingPartial] 🔄 IDEMPOTENCY CHECK: Checking for existing partial bookings")
                
                existing_booking = Booking.query.filter_by(
                    call_id=call_id,
                    tenant_id=manager.state.tenant_id,
                ).first()
                
                if existing_booking:
                    logger.info(f"[BookingPartial] ⚠️  IDEMPOTENT: Partial booking already exists for {call_id}")
                    logger.info(f"[BookingPartial]    Existing ID: {existing_booking.id}")
                    logger.info(f"[BookingPartial]    Existing Status: {existing_booking.status}")
                    return True  # Already saved, don't duplicate
                
                logger.info(f"[BookingPartial] ✅ No existing partial booking - proceeding")
                
                # ========== STEP 1: Patient Record ==========
                # For partial booking, we need at least phone number (fallback: caller's number)
                if not manager.state.patient_phone and getattr(manager.state, 'caller_number', None):
                    manager.state.patient_phone = manager.state.caller_number
                if not manager.state.patient_phone:
                    logger.warning(f"[BookingPartial] ⚠️  No patient phone available - cannot save partial booking")
                    return False
                
                logger.info(f"[BookingPartial] 👤 STEP 1: Patient record")
                
                # Try to get or create patient
                patient_id = None
                patient = None
                
                # First try to use existing patient_id if available
                if manager.state.patient_id:
                    patient = Patient.query.get(manager.state.patient_id)
                    if patient:
                        patient_id = patient.id
                        logger.info(f"[BookingPartial]    ✅ Using existing patient: {patient_id}")
                
                # If not found, try lookup by phone
                if not patient:
                    logger.info(f"[BookingPartial]    🔍 Looking up patient by phone: {manager.state.patient_phone}")
                    existing = PatientLookupService.lookup_by_phone(manager.state.patient_phone, manager.state.tenant_id)
                    
                    if existing.found:
                        patient_id = existing.patient_id
                        patient = Patient.query.get(patient_id)
                        logger.info(f"[BookingPartial]    ✅ Patient already exists: {patient_id}")
                    else:
                        # Try to create new patient (if we have name)
                        if manager.state.patient_name:
                            logger.info(f"[BookingPartial]    🆕 Creating new patient")
                            success, new_patient_id, error = PatientLookupService.create_new_patient(
                                tenant_id=manager.state.tenant_id,
                                caller_number=manager.state.patient_phone,
                                name=manager.state.patient_name,
                                age=manager.state.patient_age,
                                gender=manager.state.patient_gender,
                            )
                            
                            if success:
                                patient_id = new_patient_id
                                patient = Patient.query.get(patient_id)
                                logger.info(f"[BookingPartial]    ✅ Patient created: {patient_id}")
                            else:
                                logger.warning(f"[BookingPartial]    ⚠️  Patient creation failed: {error}")
                                # Continue anyway - we can still create partial booking with just phone
                        else:
                            logger.warning(f"[BookingPartial]    ⚠️  No patient name available")
                
                # ========== STEP 2: Create Partial Booking Record ==========
                logger.info(f"[BookingPartial] 📝 STEP 2: Create partial booking record")
                
                # Generate booking reference for partial booking
                booking_ref = f"PARTIAL-{uuid.uuid4().hex[:8].upper()}"
                
                # Collect available data
                total_amount = manager.state.selected_service_price or 0
                booking_mode = manager.state.collection_mode if manager.state.collection_mode in ('center', 'home') else 'center'
                
                # 🔥 FIX: bookings.slot_id is NOT NULL → always attach a slot.
                # 1) slot chosen in-call, 2) real slot matching caller's date/time (NOT reserved:
                # partial bookings don't consume capacity), 3) capacity=0 placeholder slot.
                slot = None
                if manager.state.slot_id:
                    slot = Slot.query.filter_by(id=manager.state.slot_id,
                                                tenant_id=manager.state.tenant_id).first()
                if not slot:
                    slot = BookingPersistenceService.resolve_slot(
                        manager.state.tenant_id, manager.state.preferred_date, manager.state.preferred_time,
                        mode=manager.state.collection_mode, require_capacity=False, allow_nearest=False)
                if not slot:
                    slot = BookingPersistenceService._get_or_create_placeholder_slot(
                        manager.state.tenant_id, manager.state.preferred_date,
                        manager.state.preferred_time, booking_mode)
                slot_id = slot.id
                logger.info(f"[BookingPartial]    🗓️ Slot linked: ID {slot_id} "
                            f"({slot.date} {slot.start.strftime('%H:%M')}, capacity={slot.capacity}, not reserved)")
                
                # 🔥 Names stored on the booking row (same values exported to Google Sheets)
                partial_patient_name = manager.state.patient_name or (
                    patient.name if patient is not None and getattr(patient, 'name', None) else None)
                from .patient_lookup_service import sanitize_stored_name
                partial_patient_name = sanitize_stored_name(partial_patient_name)
                partial_service_name = manager.state.selected_service_name
                if not partial_service_name and manager.state.requested_items:
                    partial_service_name = ", ".join(
                        i.get('name') for i in manager.state.requested_items if i.get('name')) or None
                
                booking = Booking(
                    booking_ref=booking_ref,
                    tenant_id=manager.state.tenant_id,
                    patient_name=(partial_patient_name or '')[:255] or None,
                    service_name=(partial_service_name or '')[:255] or None,
                    patient_id=patient_id,  # May be None if patient creation failed
                    call_id=call_id,
                    mode=booking_mode,
                    address=manager.state.collection_address or '',
                    pin=manager.state.collection_pin or '',
                    slot_id=slot_id,
                    total=total_amount,
                    # 🔥 FIX: 'partial' is not in bookings.status ENUM('pending','confirmed','completed','cancelled').
                    # Incomplete bookings are stored as 'pending'; the PARTIAL- ref prefix marks them.
                    status='pending',
                    created_at=datetime.utcnow(),
                )
                
                db.session.add(booking)
                db.session.flush()  # Get booking.id without committing
                
                logger.info(f"[BookingPartial]    ✅ Partial booking created: {booking_ref} (ID: {booking.id})")
                
                # ========== STEP 3: Create Booking Items (if service selected) ==========
                logger.info(f"[BookingPartial] 📦 STEP 3: Create booking items")
                
                if manager.state.selected_service_type and manager.state.selected_service_id:
                    if manager.state.selected_service_type == 'test':
                        # Verify test exists
                        test = Test.query.filter_by(
                            id=manager.state.selected_service_id,
                            tenant_id=manager.state.tenant_id
                        ).first()
                        if test:
                            booking_item = BookingItem(
                                booking_id=booking.id,
                                test_id=manager.state.selected_service_id,
                                package_id=None,
                                price=manager.state.selected_service_price or 0,
                                created_at=datetime.utcnow(),
                            )
                            db.session.add(booking_item)
                            logger.info(f"[BookingPartial]    ✅ Test item added: {test.name_en} (₹{manager.state.selected_service_price})")
                        else:
                            logger.warning(f"[BookingPartial]    ⚠️  Test not found: {manager.state.selected_service_id}")
                    
                    elif manager.state.selected_service_type == 'package':
                        # Verify package exists
                        package = Package.query.filter_by(
                            id=manager.state.selected_service_id,
                            tenant_id=manager.state.tenant_id
                        ).first()
                        if package:
                            booking_item = BookingItem(
                                booking_id=booking.id,
                                test_id=None,
                                package_id=manager.state.selected_service_id,
                                price=manager.state.selected_service_price or 0,
                                created_at=datetime.utcnow(),
                            )
                            db.session.add(booking_item)
                            logger.info(f"[BookingPartial]    ✅ Package item added: {package.name} (₹{manager.state.selected_service_price})")
                        else:
                            logger.warning(f"[BookingPartial]    ⚠️  Package not found: {manager.state.selected_service_id}")
                else:
                    logger.info(f"[BookingPartial]    ℹ️  No service selected yet (expected for mid-flow hangup)")
                
                # ========== STEP 4: Update Call Log ==========
                logger.info(f"[BookingPartial] 📞 STEP 4: Update call log")
                
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if call_log:
                    call_log.booking_id = booking.id
                    if patient_id:
                        call_log.patient_id = patient_id
                    logger.info(f"[BookingPartial]    ✅ Call log linked to partial booking")
                else:
                    logger.warning(f"[BookingPartial]    ⚠️  Call log not found: {call_id}")
                
                # ========== STEP 5: Commit Transaction ==========
                logger.info(f"[BookingPartial] 💾 STEP 5: Commit transaction (ATOMIC)")
                
                db.session.commit()
                
                logger.info(f"[BookingPartial] ✅✅✅ PARTIAL BOOKING SAVED SUCCESSFULLY")
                logger.info(f"[BookingPartial]    ├─ Booking ID: {booking.id}")
                logger.info(f"[BookingPartial]    ├─ Reference: {booking_ref}")
                logger.info(f"[BookingPartial]    ├─ Status: pending (partial, ref {booking_ref})")
                logger.info(f"[BookingPartial]    ├─ Slot: {slot_id}")
                logger.info(f"[BookingPartial]    ├─ Patient: {patient_id or 'N/A'}")
                logger.info(f"[BookingPartial]    ├─ Service: {manager.state.selected_service_name or 'N/A'}")
                logger.info(f"[BookingPartial]    └─ Total: ₹{total_amount}")
                
                return True
            
            except Exception as e:
                # Rollback on any error
                try:
                    db.session.rollback()
                except:
                    pass
                
                error_msg = f"Partial booking persistence failed: {str(e)}"
                logger.error(f"[BookingPartial] ❌ {error_msg}")
                logger.error(f"[BookingPartial]    Transaction: {transaction_id}")
                logger.error(f"[BookingPartial]    Exception type: {type(e).__name__}")
                
                import traceback
                logger.error(f"[BookingPartial]    Traceback: {traceback.format_exc()}")
                
                return False


def get_booking_persistence_service() -> BookingPersistenceService:
    """Get singleton instance"""
    return BookingPersistenceService()
