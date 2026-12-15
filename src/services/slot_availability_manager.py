"""
Slot Availability Manager - PHASE 6 Implementation

Handles real slot availability checking and booking confirmation.

Critical features:
1. Fetch genuinely available slots from database
2. Prevent double booking with database constraints
3. Reserve slots atomically
4. Handle simultaneous booking requests
5. Support for home and center collections
6. Date range validation (next 30 days)
"""

import logging
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
from datetime import datetime, date, timedelta
from enum import Enum

logger = logging.getLogger(__name__)


@dataclass
class AvailableSlot:
    """Represents an available booking slot"""
    slot_id: int
    date: str  # YYYY-MM-DD
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    capacity: int
    booked: int
    available: int  # capacity - booked
    collection_type: str  # 'center' or 'home'
    
    def __str__(self) -> str:
        """Human-readable slot representation"""
        return f"{self.date} {self.start_time}-{self.end_time} ({self.available}/{self.capacity} slots)"


class SlotAvailabilityManager:
    """
    Manages slot availability checking and reservation.
    
    Design:
    - Query database for truly available slots
    - Use database transactions for atomic reservation
    - Prevent race conditions with pessimistic locking
    - Support concurrent booking requests
    """
    
    MIN_DAYS_AHEAD = 1  # Can't book for today (minimum 1 day ahead)
    MAX_DAYS_AHEAD = 30  # Can't book beyond 30 days
    
    @staticmethod
    def get_available_slots(
        tenant_id: int,
        appointment_date: str,  # YYYY-MM-DD
        service_id: Optional[int] = None,
        collection_type: Optional[str] = None,  # 'center' or 'home'
        app: Optional[Any] = None
    ) -> List[AvailableSlot]:
        """
        Fetch genuinely available slots for a date.
        
        Args:
            tenant_id: Tenant ID
            appointment_date: Date to check (YYYY-MM-DD)
            service_id: Optional service ID filter
            collection_type: Optional collection type filter ('center' or 'home')
            app: Flask application instance
        
        Returns:
            List of available slots
        """
        
        from ..models import db, Slot
        
        if not app:
            from ..app import app
        
        with app.app_context():
            try:
                logger.info(f"[SlotMgr] 🔍 Checking slots for {appointment_date}")
                
                # Validate date
                try:
                    check_date = datetime.strptime(appointment_date, '%Y-%m-%d').date()
                except ValueError:
                    logger.error(f"[SlotMgr] ❌ Invalid date format: {appointment_date}")
                    return []
                
                today = date.today()
                days_ahead = (check_date - today).days
                
                # Check if date is within valid range
                if days_ahead < SlotAvailabilityManager.MIN_DAYS_AHEAD:
                    logger.warning(f"[SlotMgr] ⚠️ Date is in past or too close: {appointment_date}")
                    return []
                
                if days_ahead > SlotAvailabilityManager.MAX_DAYS_AHEAD:
                    logger.warning(f"[SlotMgr] ⚠️ Date too far in future: {appointment_date}")
                    return []
                
                # Query database for slots
                query = Slot.query.filter(
                    Slot.tenant_id == tenant_id,
                    Slot.date == check_date
                )
                
                # Optional filters
                if collection_type:
                    query = query.filter(Slot.mode == collection_type)
                
                slots = query.order_by(Slot.start.asc()).all()
                
                # Convert to AvailableSlot objects, only including truly available
                available_slots = []
                for slot in slots:
                    available_count = slot.capacity - slot.booked
                    
                    if available_count > 0:
                        available_slots.append(AvailableSlot(
                            slot_id=slot.id,
                            date=appointment_date,
                            start_time=slot.start.strftime('%H:%M'),
                            end_time=slot.end.strftime('%H:%M'),
                            capacity=slot.capacity,
                            booked=slot.booked,
                            available=available_count,
                            collection_type=slot.mode
                        ))
                
                logger.info(f"[SlotMgr] ✅ Found {len(available_slots)} available slots for {appointment_date}")
                for slot in available_slots:
                    logger.info(f"[SlotMgr]    • {slot}")
                
                return available_slots
            
            except Exception as e:
                logger.error(f"[SlotMgr] ❌ Error fetching slots: {str(e)}")
                return []
    
    @staticmethod
    def get_slot_details(
        slot_id: int,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> Optional[Dict[str, Any]]:
        """Get detailed information about a specific slot"""
        
        from ..models import db, Slot
        
        if not app:
            from ..app import app
        
        with app.app_context():
            try:
                slot = Slot.query.filter_by(id=slot_id, tenant_id=tenant_id).first()
                
                if not slot:
                    logger.warning(f"[SlotMgr] ⚠️ Slot not found: {slot_id}")
                    return None
                
                return {
                    'slot_id': slot.id,
                    'date': slot.date.isoformat(),
                    'start_time': slot.start.strftime('%H:%M'),
                    'end_time': slot.end.strftime('%H:%M'),
                    'capacity': slot.capacity,
                    'booked': slot.booked,
                    'available': slot.capacity - slot.booked,
                    'collection_type': slot.mode
                }
            
            except Exception as e:
                logger.error(f"[SlotMgr] ❌ Error getting slot details: {str(e)}")
                return None
    
    @staticmethod
    def reserve_slot(
        slot_id: int,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Reserve a slot atomically.
        
        CRITICAL: This must be atomic to prevent double booking.
        Uses database transaction and pessimistic locking.
        
        Returns:
            (success, error_message)
        """
        
        from ..models import db, Slot
        from sqlalchemy.exc import SQLAlchemyError
        
        if not app:
            from ..app import app
        
        with app.app_context():
            try:
                logger.info(f"[SlotMgr] 🔒 Attempting to reserve slot {slot_id}")
                
                # Start transaction
                # Use FOR UPDATE to lock the row (pessimistic locking)
                slot = db.session.query(Slot).filter(
                    Slot.id == slot_id,
                    Slot.tenant_id == tenant_id
                ).with_for_update().first()
                
                if not slot:
                    logger.error(f"[SlotMgr] ❌ Slot not found or not for this tenant: {slot_id}")
                    db.session.rollback()
                    return False, "Slot not found"
                
                # Check if still available after locking
                available = slot.capacity - slot.booked
                if available <= 0:
                    logger.error(f"[SlotMgr] ❌ Slot is now full: {slot_id}")
                    db.session.rollback()
                    return False, "Slot is no longer available"
                
                # Increment booked count
                slot.booked += 1
                
                # Commit transaction
                db.session.commit()
                
                logger.info(f"[SlotMgr] ✅ Slot reserved successfully: {slot_id}")
                logger.info(f"[SlotMgr]    ├─ Booked: {slot.booked}/{slot.capacity}")
                logger.info(f"[SlotMgr]    └─ Available: {slot.capacity - slot.booked}")
                
                return True, None
            
            except SQLAlchemyError as e:
                logger.error(f"[SlotMgr] ❌ Database error during reservation: {str(e)}")
                db.session.rollback()
                return False, "Failed to reserve slot"
            
            except Exception as e:
                logger.error(f"[SlotMgr] ❌ Unexpected error during reservation: {str(e)}")
                db.session.rollback()
                return False, str(e)
    
    @staticmethod
    def release_slot(
        slot_id: int,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Release a previously reserved slot (e.g., if booking cancelled before confirmation).
        
        Returns:
            (success, error_message)
        """
        
        from ..models import db, Slot
        from sqlalchemy.exc import SQLAlchemyError
        
        if not app:
            from ..app import app
        
        with app.app_context():
            try:
                logger.info(f"[SlotMgr] 🔓 Attempting to release slot {slot_id}")
                
                slot = db.session.query(Slot).filter(
                    Slot.id == slot_id,
                    Slot.tenant_id == tenant_id
                ).with_for_update().first()
                
                if not slot:
                    logger.error(f"[SlotMgr] ❌ Slot not found: {slot_id}")
                    db.session.rollback()
                    return False, "Slot not found"
                
                # Decrement booked count (but not below 0)
                if slot.booked > 0:
                    slot.booked -= 1
                
                db.session.commit()
                
                logger.info(f"[SlotMgr] ✅ Slot released: {slot_id}")
                logger.info(f"[SlotMgr]    └─ Available: {slot.capacity - slot.booked}")
                
                return True, None
            
            except SQLAlchemyError as e:
                logger.error(f"[SlotMgr] ❌ Database error during release: {str(e)}")
                db.session.rollback()
                return False, "Failed to release slot"
            
            except Exception as e:
                logger.error(f"[SlotMgr] ❌ Unexpected error: {str(e)}")
                db.session.rollback()
                return False, str(e)
    
    @staticmethod
    def check_slot_still_available(
        slot_id: int,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Double-check that a slot is still available before final booking confirmation.
        
        Call this immediately before saving booking record to prevent race conditions.
        
        Returns:
            (is_available, error_message)
        """
        
        from ..models import db, Slot
        
        if not app:
            from ..app import app
        
        with app.app_context():
            try:
                slot = Slot.query.filter_by(
                    id=slot_id,
                    tenant_id=tenant_id
                ).first()
                
                if not slot:
                    logger.error(f"[SlotMgr] ❌ Slot not found: {slot_id}")
                    return False, "Slot not found"
                
                available = slot.capacity - slot.booked
                
                if available <= 0:
                    logger.error(f"[SlotMgr] ❌ Slot is full: {slot_id}")
                    return False, "Slot is no longer available"
                
                logger.info(f"[SlotMgr] ✅ Slot is still available: {slot_id}")
                return True, None
            
            except Exception as e:
                logger.error(f"[SlotMgr] ❌ Error checking slot: {str(e)}")
                return False, str(e)
    
    @staticmethod
    def get_suggested_alternative_slots(
        tenant_id: int,
        originally_requested_date: str,
        num_suggestions: int = 3,
        app: Optional[Any] = None
    ) -> List[AvailableSlot]:
        """
        When a slot is unavailable, suggest alternative dates/times.
        
        Returns:
            List of alternative available slots
        """
        
        if not app:
            from ..app import app
        
        alternatives = []
        
        try:
            check_date = datetime.strptime(originally_requested_date, '%Y-%m-%d').date()
        except ValueError:
            logger.error(f"[SlotMgr] ❌ Invalid date format: {originally_requested_date}")
            return []
        
        # Try next 7 days starting from day after requested date
        for days_offset in range(1, 8):
            alternative_date = check_date + timedelta(days=days_offset)
            slots = SlotAvailabilityManager.get_available_slots(
                tenant_id, alternative_date.isoformat(), app=app
            )
            
            if slots:
                alternatives.extend(slots[:num_suggestions // 3])
                if len(alternatives) >= num_suggestions:
                    break
        
        logger.info(f"[SlotMgr] 📋 Suggested {len(alternatives)} alternative slots")
        return alternatives[:num_suggestions]


if __name__ == "__main__":
    # Test slot availability
    print("\n" + "="*80)
    print("SLOT AVAILABILITY MANAGER - SAMPLE")
    print("="*80 + "\n")
    
    # Example output (would work with real database)
    test_slots = [
        AvailableSlot(1, "2024-12-20", "09:00", "10:00", 5, 3, 2, "center"),
        AvailableSlot(2, "2024-12-20", "10:00", "11:00", 5, 5, 0, "center"),
        AvailableSlot(3, "2024-12-20", "14:00", "15:00", 5, 2, 3, "center"),
    ]
    
    print("Available slots for 2024-12-20:")
    for slot in test_slots:
        print(f"  • {slot}")
    
    print("\nSlot {0} is available: {1}".format(test_slots[0].slot_id, test_slots[0].available > 0))
    print("Slot {0} is full: {1}".format(test_slots[1].slot_id, test_slots[1].available <= 0))
