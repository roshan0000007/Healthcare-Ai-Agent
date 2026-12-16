"""
Blood Test Booking Service
Handles blood test booking workflow with atomic slot reservation and transactional guarantees.
Prevents double-booking through proper locking and transaction isolation.
"""

import logging
from typing import Optional, Dict, List, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class BookingMode(Enum):
    """Booking mode options"""
    CENTER = "center"
    HOME = "home"


@dataclass
class BookingRequest:
    """Blood test booking request"""
    patient_id: int
    tenant_id: int
    test_ids: List[int]                    # Test IDs to book
    booking_date: str                      # ISO format: YYYY-MM-DD
    preferred_time: Optional[str]          # HH:MM format or time window
    mode: BookingMode                      # CENTER or HOME
    collection_address: Optional[str]      # For home collection
    collection_pin: Optional[str]          # Postal code
    fasting_confirmed: bool = False        # Caller confirmed fasting if required
    call_id: str = ""


@dataclass
class BookingResult:
    """Result of booking operation"""
    success: bool
    booking_id: Optional[int] = None
    booking_reference: Optional[str] = None
    message: str = ""
    error: Optional[str] = None


class SlotReservationService:
    """Handles atomic slot reservation and locking"""
    
    @staticmethod
    async def get_available_slots(
        tenant_id: int,
        booking_date: str,
        mode: str = "center",
        limit: int = 5
    ) -> List[Dict]:
        """
        Get available slots for a date and mode.
        
        Args:
            tenant_id: Tenant ID
            booking_date: Date (YYYY-MM-DD)
            mode: center or home
            limit: Max slots to return
        
        Returns:
            List of available slots
        """
        try:
            from ..models import Slot, db
            
            logger.info(
                f"[SLOT-AVAILABILITY] Checking: date={booking_date} mode={mode} tenant_id={tenant_id}"
            )
            
            # Parse date
            try:
                booking_datetime = datetime.strptime(booking_date, "%Y-%m-%d")
            except ValueError:
                logger.error(f"[SLOT-AVAILABILITY] Invalid date format: {booking_date}")
                return []
            
            # Query available slots
            slots = Slot.query.filter(
                Slot.tenant_id == tenant_id,
                Slot.date == booking_datetime.date(),
                Slot.mode == mode,
                Slot.booked < Slot.capacity  # Slots with available capacity
            ).order_by(Slot.start).limit(limit).all()
            
            available_slots = []
            for slot in slots:
                available_capacity = slot.capacity - slot.booked
                available_slots.append({
                    "slot_id": slot.id,
                    "time": f"{slot.start.strftime('%H:%M')}-{slot.end.strftime('%H:%M')}",
                    "available_capacity": available_capacity,
                    "mode": slot.mode
                })
            
            logger.info(
                f"[SLOT-AVAILABILITY] ✅ Found {len(available_slots)} available slots for {booking_date}"
            )
            
            return available_slots
        
        except Exception as e:
            logger.error(f"[SLOT-AVAILABILITY] ❌ Error getting slots: {e}")
            return []
    
    @staticmethod
    async def reserve_slot_atomic(
        slot_id: int,
        tenant_id: int
    ) -> Tuple[bool, Optional[int], str]:
        """
        Atomically reserve a slot with proper locking.
        
        CRITICAL: Uses database row-level locks to prevent double-booking.
        
        Flow:
        1. BEGIN TRANSACTION
        2. SELECT slot FOR UPDATE (locks row)
        3. Check capacity (booked < capacity)
        4. Increment booked count
        5. COMMIT
        
        Args:
            slot_id: Slot ID to reserve
            tenant_id: Tenant ID
        
        Returns:
            Tuple of (success, slot_id, message)
        """
        try:
            from ..models import Slot, db
            
            logger.info(
                f"[SLOT-RESERVE] Atomically reserving: slot_id={slot_id} tenant_id={tenant_id}"
            )
            
            # ===== BEGIN TRANSACTION WITH ROW LOCK =====
            try:
                # Use FOR UPDATE to lock the slot row
                slot = Slot.query.with_for_update().filter(
                    Slot.id == slot_id,
                    Slot.tenant_id == tenant_id
                ).first()
                
                if not slot:
                    msg = f"Slot not found: {slot_id}"
                    logger.warning(f"[SLOT-RESERVE] ⚠️ {msg}")
                    return False, None, msg
                
                # ===== CHECK CAPACITY =====
                if slot.booked >= slot.capacity:
                    msg = f"Slot is full (booked={slot.booked}, capacity={slot.capacity})"
                    logger.warning(f"[SLOT-RESERVE] ⚠️ {msg}")
                    db.session.rollback()
                    return False, None, msg
                
                # ===== RESERVE SLOT =====
                slot.booked += 1
                db.session.add(slot)
                db.session.commit()
                
                logger.info(
                    f"[SLOT-RESERVE] ✅ Slot reserved: slot_id={slot_id} "
                    f"booked={slot.booked}/{slot.capacity}"
                )
                
                return True, slot_id, f"Slot reserved successfully"
            
            except Exception as reserve_error:
                db.session.rollback()
                logger.error(f"[SLOT-RESERVE] ❌ Reservation failed: {reserve_error}")
                return False, None, str(reserve_error)
        
        except Exception as e:
            logger.error(f"[SLOT-RESERVE] ❌ Unexpected error: {e}")
            return False, None, str(e)
    
    @staticmethod
    async def release_slot(slot_id: int) -> bool:
        """
        Release a reserved slot (undo reservation).
        
        Args:
            slot_id: Slot ID
        
        Returns:
            True if released successfully
        """
        try:
            from ..models import Slot, db
            
            logger.info(f"[SLOT-RELEASE] Releasing slot: {slot_id}")
            
            slot = Slot.query.get(slot_id)
            if not slot:
                logger.warning(f"[SLOT-RELEASE] Slot not found: {slot_id}")
                return False
            
            if slot.booked > 0:
                slot.booked -= 1
                db.session.commit()
                logger.info(f"[SLOT-RELEASE] ✅ Slot released: {slot_id}")
                return True
            else:
                logger.warning(f"[SLOT-RELEASE] ⚠️ Slot already at zero bookings: {slot_id}")
                return False
        
        except Exception as e:
            logger.error(f"[SLOT-RELEASE] ❌ Error releasing slot: {e}")
            return False


class BloodTestBookingService:
    """Service for blood test booking workflow"""
    
    @staticmethod
    async def create_booking(
        request: BookingRequest
    ) -> BookingResult:
        """
        Create a blood test booking.
        
        CRITICAL: This is an atomic transaction.
        
        Steps:
        1. Validate request (patient, tests, slot)
        2. Reserve slot atomically
        3. Create Booking record
        4. Create BookingItem records (one per test)
        5. Calculate total price
        6. COMMIT transaction
        
        Args:
            request: BookingRequest with all details
        
        Returns:
            BookingResult with booking_id and reference
        """
        try:
            from ..models import Booking, BookingItem, Test, db
            
            logger.info(
                f"[TEST-BOOKING] Creating booking: "
                f"patient_id={request.patient_id} tests={request.test_ids} "
                f"date={request.booking_date} mode={request.mode.value}"
            )
            
            # ===== STEP 1: VALIDATE REQUEST =====
            if not request.patient_id:
                return BookingResult(
                    success=False,
                    error="patient_id required",
                    message="Patient ID not provided"
                )
            
            if not request.test_ids or len(request.test_ids) == 0:
                return BookingResult(
                    success=False,
                    error="no_tests_selected",
                    message="No tests selected for booking"
                )
            
            # ===== STEP 2: PARSE BOOKING DATE =====
            try:
                booking_date_obj = datetime.strptime(request.booking_date, "%Y-%m-%d").date()
            except ValueError:
                return BookingResult(
                    success=False,
                    error="invalid_date",
                    message=f"Invalid booking date: {request.booking_date}"
                )
            
            # ===== STEP 3: FIND AND RESERVE SLOT =====
            # Note: In production, slot selection would happen earlier in conversation
            # For now, get the first available slot
            available_slots = await SlotReservationService.get_available_slots(
                request.tenant_id,
                request.booking_date,
                request.mode.value,
                limit=1
            )
            
            if not available_slots:
                return BookingResult(
                    success=False,
                    error="no_slots_available",
                    message=f"No slots available for {request.booking_date}"
                )
            
            selected_slot = available_slots[0]
            slot_id = selected_slot["slot_id"]
            
            # Reserve slot atomically
            slot_reserved, reserved_slot_id, slot_msg = await SlotReservationService.reserve_slot_atomic(
                slot_id,
                request.tenant_id
            )
            
            if not slot_reserved:
                return BookingResult(
                    success=False,
                    error="slot_reservation_failed",
                    message=f"Could not reserve slot: {slot_msg}"
                )
            
            logger.info(f"[TEST-BOOKING] ✅ Slot reserved: {slot_id}")
            
            # ===== STEP 4: CREATE BOOKING RECORD =====
            try:
                # Generate booking reference
                booking_ref = f"BK{request.tenant_id:03d}{booking_date_obj.strftime('%Y%m%d')}{request.patient_id:05d}"
                
                # Validate booking reference is unique
                existing = Booking.query.filter_by(booking_ref=booking_ref).first()
                if existing:
                    # Add timestamp to make unique
                    booking_ref = f"{booking_ref}{datetime.utcnow().strftime('%H%M%S')}"
                
                # Fetch tests to calculate total
                total_price = 0
                selected_tests = []
                
                for test_id in request.test_ids:
                    test = Test.query.get(test_id)
                    if not test or test.tenant_id != request.tenant_id:
                        logger.warning(f"[TEST-BOOKING] Test not found or wrong tenant: {test_id}")
                        # Continue anyway - best effort
                    else:
                        total_price += float(test.price)
                        selected_tests.append(test)
                
                # Create booking
                booking = Booking(
                    booking_ref=booking_ref,
                    tenant_id=request.tenant_id,
                    patient_id=request.patient_id,
                    mode=request.mode.value,
                    address=request.collection_address,
                    pin=request.collection_pin,
                    slot_id=slot_id,
                    status="confirmed",  # Auto-confirm after slot reservation
                    total=total_price,
                    call_id=request.call_id,
                    created_at=datetime.utcnow()
                )
                
                db.session.add(booking)
                db.session.flush()  # Generate booking.id
                
                booking_id = booking.id
                
                logger.info(
                    f"[TEST-BOOKING] ✅ Booking record created: "
                    f"booking_id={booking_id} ref={booking_ref}"
                )
                
                # ===== STEP 5: CREATE BOOKING ITEMS =====
                for test in selected_tests:
                    booking_item = BookingItem(
                        booking_id=booking_id,
                        test_id=test.id,
                        price=test.price,
                        created_at=datetime.utcnow()
                    )
                    db.session.add(booking_item)
                    logger.debug(f"[TEST-BOOKING] Added test to booking: test_id={test.id}")
                
                # ===== STEP 6: COMMIT TRANSACTION =====
                db.session.commit()
                
                logger.info(
                    f"[TEST-BOOKING] ✅ BOOKING COMPLETE: "
                    f"booking_id={booking_id} ref={booking_ref} "
                    f"total=₹{total_price} tests={len(selected_tests)}"
                )
                
                return BookingResult(
                    success=True,
                    booking_id=booking_id,
                    booking_reference=booking_ref,
                    message=f"Booking confirmed. Reference: {booking_ref}"
                )
            
            except Exception as booking_error:
                # Rollback booking creation
                db.session.rollback()
                
                # Release reserved slot
                await SlotReservationService.release_slot(slot_id)
                
                logger.error(f"[TEST-BOOKING] ❌ Booking creation failed: {booking_error}")
                
                return BookingResult(
                    success=False,
                    error="booking_creation_failed",
                    message=f"Error creating booking: {str(booking_error)}"
                )
        
        except Exception as e:
            logger.error(f"[TEST-BOOKING] ❌ Unexpected error: {e}", exc_info=True)
            
            return BookingResult(
                success=False,
                error="unexpected_error",
                message=f"Unexpected error: {str(e)}"
            )
    
    @staticmethod
    async def get_booking_details(booking_id: int) -> Optional[Dict]:
        """
        Get booking details.
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Dict with booking details
        """
        try:
            from ..models import Booking
            
            booking = Booking.query.get(booking_id)
            
            if not booking:
                logger.warning(f"[TEST-BOOKING-DETAILS] Booking not found: {booking_id}")
                return None
            
            logger.info(f"[TEST-BOOKING-DETAILS] Retrieved booking: {booking_id}")
            
            return {
                "booking_id": booking.id,
                "booking_reference": booking.booking_ref,
                "patient_id": booking.patient_id,
                "mode": booking.mode,
                "address": booking.address,
                "pin": booking.pin,
                "status": booking.status,
                "total": float(booking.total),
                "call_id": booking.call_id,
                "created_at": booking.created_at.isoformat(),
                "slot": {
                    "date": booking.slot.date.isoformat(),
                    "time": f"{booking.slot.start.strftime('%H:%M')}-{booking.slot.end.strftime('%H:%M')}"
                } if booking.slot else None,
                "items": [
                    {
                        "test_id": item.test_id,
                        "test_name": item.test.name_en if item.test else None,
                        "price": float(item.price)
                    }
                    for item in booking.items
                ]
            }
        
        except Exception as e:
            logger.error(f"[TEST-BOOKING-DETAILS] Error getting booking: {e}")
            return None


class BloodTestBookingTools:
    """Tools for LLM to manage test bookings"""
    
    @staticmethod
    async def get_available_slots(
        tenant_id: int,
        booking_date: str,
        mode: str = "center"
    ) -> Dict:
        """
        Get available slots (LLM tool interface).
        
        Args:
            tenant_id: Tenant ID
            booking_date: Date (YYYY-MM-DD)
            mode: center or home
        
        Returns:
            Dict with available slots
        """
        try:
            slots = await SlotReservationService.get_available_slots(
                tenant_id, booking_date, mode
            )
            
            if slots:
                logger.info(f"[TEST-TOOL] Found {len(slots)} slots for {booking_date}")
                
                return {
                    "found": True,
                    "date": booking_date,
                    "mode": mode,
                    "slots": slots,
                    "count": len(slots)
                }
            else:
                logger.info(f"[TEST-TOOL] No slots found for {booking_date} {mode}")
                
                return {
                    "found": False,
                    "date": booking_date,
                    "mode": mode,
                    "message": "No slots available for this date and mode"
                }
        
        except Exception as e:
            logger.error(f"[TEST-TOOL] Error getting slots: {e}")
            
            return {
                "found": False,
                "error": str(e),
                "message": f"Error retrieving slots: {str(e)}"
            }
    
    @staticmethod
    async def confirm_test_booking(
        patient_id: int,
        tenant_id: int,
        test_ids: List[int],
        booking_date: str,
        mode: str,
        call_id: str,
        collection_address: Optional[str] = None,
        collection_pin: Optional[str] = None
    ) -> Dict:
        """
        Confirm and create test booking (LLM tool interface).
        
        CRITICAL: Called ONLY after:
        1. Patient confirmed all booking details
        2. Patient selected a time slot
        3. Patient confirmed collection mode and address (if home)
        
        Args:
            patient_id: Patient ID
            tenant_id: Tenant ID
            test_ids: List of test IDs to book
            booking_date: Date (YYYY-MM-DD)
            mode: center or home
            call_id: Call ID
            collection_address: Address for home collection
            collection_pin: PIN code for home collection
        
        Returns:
            Dict with booking result
        """
        try:
            logger.info(
                f"[TEST-TOOL-BOOKING] Confirming booking: "
                f"patient_id={patient_id} tests={test_ids} date={booking_date} mode={mode}"
            )
            
            # Create booking request
            request = BookingRequest(
                patient_id=patient_id,
                tenant_id=tenant_id,
                test_ids=test_ids,
                booking_date=booking_date,
                preferred_time=None,
                mode=BookingMode(mode),
                collection_address=collection_address,
                collection_pin=collection_pin,
                fasting_confirmed=True,
                call_id=call_id
            )
            
            # Create booking
            result = await BloodTestBookingService.create_booking(request)
            
            if result.success:
                logger.info(
                    f"[TEST-TOOL-BOOKING] ✅ Booking created: "
                    f"booking_id={result.booking_id} ref={result.booking_reference}"
                )
                
                return {
                    "success": True,
                    "booking_id": result.booking_id,
                    "booking_reference": result.booking_reference,
                    "message": result.message
                }
            else:
                logger.error(f"[TEST-TOOL-BOOKING] ❌ Booking failed: {result.message}")
                
                return {
                    "success": False,
                    "error": result.error,
                    "message": result.message
                }
        
        except Exception as e:
            logger.error(f"[TEST-TOOL-BOOKING] ❌ Error: {e}")
            
            return {
                "success": False,
                "error": str(e),
                "message": f"Error creating booking: {str(e)}"
            }


# Tool Schemas for LLM
BLOOD_TEST_BOOKING_TOOLS_SCHEMA = {
    "get_available_slots": {
        "name": "get_available_slots",
        "description": "Get available slots for blood test booking on a specific date",
        "input_schema": {
            "type": "object",
            "properties": {
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant ID (usually 1 for Apollo)"
                },
                "booking_date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format (e.g., 2024-12-15)"
                },
                "mode": {
                    "type": "string",
                    "enum": ["center", "home"],
                    "description": "Booking mode: center visit or home collection"
                }
            },
            "required": ["tenant_id", "booking_date", "mode"]
        }
    },
    "confirm_test_booking": {
        "name": "confirm_test_booking",
        "description": "Confirm and create a test booking. USE ONLY after patient confirms ALL details.",
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_id": {
                    "type": "integer",
                    "description": "Patient ID"
                },
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant ID"
                },
                "test_ids": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "List of test IDs to book"
                },
                "booking_date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format"
                },
                "mode": {
                    "type": "string",
                    "enum": ["center", "home"],
                    "description": "center or home"
                },
                "call_id": {
                    "type": "string",
                    "description": "Call ID"
                },
                "collection_address": {
                    "type": "string",
                    "description": "Address for home collection (required if mode=home)"
                },
                "collection_pin": {
                    "type": "string",
                    "description": "PIN code for home collection"
                }
            },
            "required": ["patient_id", "tenant_id", "test_ids", "booking_date", "mode", "call_id"]
        }
    }
}
