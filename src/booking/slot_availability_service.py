"""
Slot Availability Service - Query and reserve slots with atomic concurrency control

Handles:
- Query available slots for given date and collection type
- Atomic slot reservation with MySQL transactions
- Race condition prevention (last-slot problem)
- Slot capacity management
"""

import logging
from typing import Optional, List, Tuple
from datetime import date, datetime, timedelta

from .booking_models import SlotInfo
from ..core.connection_pool import get_db_connection

logger = logging.getLogger(__name__)


class SlotAvailabilityService:
    """Service for slot queries and reservations"""
    
    @staticmethod
    def get_available_slots(
        tenant_id: int,
        booking_date: date,
        collection_type: str = "center",
    ) -> Tuple[bool, List[SlotInfo], Optional[str]]:
        """
        Get all available slots for a given date
        
        Args:
            tenant_id: Tenant/organization ID
            booking_date: Date to query
            collection_type: 'center' or 'home'
        
        Returns:
            Tuple of (success, slots_list, error_message)
        """
        logger.info(f"[SlotAvailability] Getting slots: date={booking_date}, type={collection_type}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT id, slot_date, slot_time, collection_type, available_count, booked_count
                FROM slots
                WHERE tenant_id = %s
                  AND slot_date = %s
                  AND collection_type = %s
                  AND active = TRUE
                  AND booked_count < available_count
                ORDER BY slot_time ASC
            """
            
            cursor.execute(query, (tenant_id, booking_date, collection_type))
            results = cursor.fetchall()
            cursor.close()
            conn.close()
            
            slots = []
            for row in results:
                slot = SlotInfo(
                    id=row[0],
                    date=row[1],
                    time=row[2],
                    collection_type=row[3],
                    available_count=row[4],
                    booked_count=row[5],
                )
                slots.append(slot)
            
            logger.info(f"[SlotAvailability] ✅ Found {len(slots)} available slots")
            return True, slots, None
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error getting slots: {e}", exc_info=True)
            return False, [], str(e)
    
    @staticmethod
    def get_available_dates(
        tenant_id: int,
        collection_type: str = "center",
        days_ahead: int = 90,
    ) -> Tuple[bool, List[date], Optional[str]]:
        """
        Get all dates that have available slots
        
        Args:
            tenant_id: Tenant ID
            collection_type: 'center' or 'home'
            days_ahead: How many days to check ahead
        
        Returns:
            Tuple of (success, dates_list, error_message)
        """
        logger.info(f"[SlotAvailability] Getting available dates: type={collection_type}, days={days_ahead}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            today = date.today()
            future_date = today + timedelta(days=days_ahead)
            
            query = """
                SELECT DISTINCT slot_date
                FROM slots
                WHERE tenant_id = %s
                  AND collection_type = %s
                  AND active = TRUE
                  AND booked_count < available_count
                  AND slot_date >= %s
                  AND slot_date <= %s
                ORDER BY slot_date ASC
            """
            
            cursor.execute(query, (tenant_id, collection_type, today, future_date))
            results = cursor.fetchall()
            cursor.close()
            conn.close()
            
            dates = [row[0] for row in results]
            
            logger.info(f"[SlotAvailability] ✅ Found {len(dates)} dates with available slots")
            return True, dates, None
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error getting dates: {e}", exc_info=True)
            return False, [], str(e)
    
    @staticmethod
    def reserve_slot(
        slot_id: int,
        tenant_id: int,
    ) -> Tuple[bool, Optional[str]]:
        """
        Reserve a slot with atomic transaction
        
        **CRITICAL**: This uses atomic UPDATE with capacity check to prevent race conditions.
        Two simultaneous calls cannot both book the last available slot.
        
        SQL: UPDATE slots SET booked_count = booked_count + 1 
             WHERE id = ? AND booked_count < available_count AND tenant_id = ?
        
        If affected rows == 1: Reservation successful
        If affected rows == 0: Slot full (another call booked it)
        
        Args:
            slot_id: Slot ID to reserve
            tenant_id: Tenant ID (security check)
        
        Returns:
            Tuple of (success, error_message)
        """
        logger.info(f"[SlotAvailability] Reserving slot: id={slot_id}, tenant={tenant_id}")
        
        try:
            conn = get_db_connection()
            conn.autocommit = False  # Explicit transaction control
            cursor = conn.cursor()
            
            try:
                # Start transaction
                cursor.execute("START TRANSACTION")
                
                # Acquire row lock and check capacity in single atomic operation
                # This prevents: Check passes → Another call books → We book (overbooking)
                lock_query = """
                    SELECT id, booked_count, available_count
                    FROM slots
                    WHERE id = %s AND tenant_id = %s
                    FOR UPDATE
                """
                
                cursor.execute(lock_query, (slot_id, tenant_id))
                slot_row = cursor.fetchone()
                
                if not slot_row:
                    logger.warning(f"[SlotAvailability] ⚠️ Slot not found: {slot_id}")
                    conn.rollback()
                    return False, "Slot not found"
                
                slot_id_check, booked_count, available_count = slot_row
                
                # Check if slot has availability
                if booked_count >= available_count:
                    logger.warning(f"[SlotAvailability] ⚠️ Slot full: booked={booked_count}, available={available_count}")
                    conn.rollback()
                    return False, "Slot is fully booked"
                
                # Atomic increment
                update_query = """
                    UPDATE slots
                    SET booked_count = booked_count + 1,
                        updated_at = %s
                    WHERE id = %s AND tenant_id = %s
                """
                
                cursor.execute(update_query, (datetime.now(), slot_id, tenant_id))
                
                if cursor.rowcount != 1:
                    logger.warning(f"[SlotAvailability] ⚠️ Slot update failed: rowcount={cursor.rowcount}")
                    conn.rollback()
                    return False, "Failed to reserve slot"
                
                # Commit transaction
                conn.commit()
                
                logger.info(f"[SlotAvailability] ✅ Slot reserved successfully: {slot_id}")
                return True, None
            
            except Exception as e:
                conn.rollback()
                logger.error(f"[SlotAvailability] ❌ Transaction error: {e}", exc_info=True)
                raise
            
            finally:
                cursor.close()
                conn.close()
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error reserving slot: {e}", exc_info=True)
            return False, str(e)
    
    @staticmethod
    def release_slot(
        slot_id: int,
        tenant_id: int,
    ) -> Tuple[bool, Optional[str]]:
        """
        Release a previously reserved slot (for booking cancellations)
        
        Args:
            slot_id: Slot ID to release
            tenant_id: Tenant ID
        
        Returns:
            Tuple of (success, error_message)
        """
        logger.info(f"[SlotAvailability] Releasing slot: id={slot_id}, tenant={tenant_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Decrement booked count (can't go below 0)
            query = """
                UPDATE slots
                SET booked_count = GREATEST(0, booked_count - 1),
                    updated_at = %s
                WHERE id = %s AND tenant_id = %s AND booked_count > 0
            """
            
            cursor.execute(query, (datetime.now(), slot_id, tenant_id))
            
            if cursor.rowcount == 1:
                conn.commit()
                logger.info(f"[SlotAvailability] ✅ Slot released: {slot_id}")
                return True, None
            else:
                logger.warning(f"[SlotAvailability] ⚠️ Slot release failed: rowcount={cursor.rowcount}")
                return False, "Failed to release slot"
            
            cursor.close()
            conn.close()
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error releasing slot: {e}", exc_info=True)
            return False, str(e)
    
    @staticmethod
    def get_slot_info(slot_id: int, tenant_id: int) -> Tuple[bool, Optional[SlotInfo]]:
        """
        Get detailed information about a specific slot
        
        Args:
            slot_id: Slot ID
            tenant_id: Tenant ID
        
        Returns:
            Tuple of (found, slot_info)
        """
        logger.info(f"[SlotAvailability] Getting slot info: id={slot_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT id, slot_date, slot_time, collection_type, available_count, booked_count, active
                FROM slots
                WHERE id = %s AND tenant_id = %s
            """
            
            cursor.execute(query, (slot_id, tenant_id))
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            
            if result:
                slot = SlotInfo(
                    id=result[0],
                    date=result[1],
                    time=result[2],
                    collection_type=result[3],
                    available_count=result[4],
                    booked_count=result[5],
                )
                return True, slot
            else:
                return False, None
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error getting slot info: {e}", exc_info=True)
            return False, None
    
    @staticmethod
    def check_slot_availability(
        slot_id: int,
        tenant_id: int,
    ) -> Tuple[bool, bool, Optional[str]]:
        """
        Check if a slot is still available without reserving it
        
        Args:
            slot_id: Slot ID
            tenant_id: Tenant ID
        
        Returns:
            Tuple of (slot_exists, is_available, error_message)
        """
        logger.info(f"[SlotAvailability] Checking availability: id={slot_id}")
        
        try:
            found, slot_info = SlotAvailabilityService.get_slot_info(slot_id, tenant_id)
            
            if not found:
                return False, False, "Slot not found"
            
            is_available = slot_info.is_available
            
            if is_available:
                logger.info(f"[SlotAvailability] ✅ Slot is available")
                return True, True, None
            else:
                logger.info(f"[SlotAvailability] ⚠️ Slot is full")
                return True, False, "Slot is fully booked"
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error checking availability: {e}", exc_info=True)
            return False, False, str(e)
    
    @staticmethod
    def get_slot_statistics(tenant_id: int) -> Tuple[bool, dict, Optional[str]]:
        """
        Get slot usage statistics for a tenant
        
        Args:
            tenant_id: Tenant ID
        
        Returns:
            Tuple of (success, stats_dict, error_message)
        """
        logger.info(f"[SlotAvailability] Getting slot statistics: tenant={tenant_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Get statistics
            query = """
                SELECT
                    COUNT(*) as total_slots,
                    SUM(available_count) as total_capacity,
                    SUM(booked_count) as total_booked,
                    SUM(available_count - booked_count) as total_available,
                    COUNT(CASE WHEN booked_count >= available_count THEN 1 END) as full_slots,
                    COUNT(CASE WHEN booked_count > 0 THEN 1 END) as partially_booked
                FROM slots
                WHERE tenant_id = %s AND active = TRUE
            """
            
            cursor.execute(query, (tenant_id,))
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            
            if result:
                stats = {
                    "total_slots": result[0],
                    "total_capacity": result[1],
                    "total_booked": result[2],
                    "total_available": result[3],
                    "full_slots": result[4],
                    "partially_booked": result[5],
                    "utilization_percent": int((result[2] / result[1] * 100)) if result[1] else 0,
                }
                return True, stats, None
            else:
                return True, {}, None
        
        except Exception as e:
            logger.error(f"[SlotAvailability] ❌ Error getting statistics: {e}", exc_info=True)
            return False, {}, str(e)


def get_slot_availability_service() -> type:
    """Get slot availability service class"""
    return SlotAvailabilityService
