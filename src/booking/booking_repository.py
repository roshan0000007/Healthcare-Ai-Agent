"""
Booking Repository - Database persistence with atomic transactions

Handles:
- Creating booking records
- Creating booking items (tests/packages in booking)
- Updating booking status
- Retrieving booking information
- Transaction management
"""

import logging
from typing import Optional, Tuple, List, Dict, Any
from datetime import datetime

from .booking_models import BookingState, PatientInfo
from ..core.connection_pool import get_db_connection

logger = logging.getLogger(__name__)


class BookingRepository:
    """Repository for booking database operations"""
    
    @staticmethod
    def create_booking(
        booking_state: BookingState,
        patient_id: int,
        booking_reference: str,
    ) -> Tuple[bool, Optional[int], Optional[str]]:
        """
        Create a new booking record with associated items in a single transaction
        
        **ATOMIC TRANSACTION**:
        1. Create booking record
        2. Create booking_items (tests/packages)
        3. If any step fails, entire transaction rolls back
        
        Args:
            booking_state: Complete booking state with all collected fields
            patient_id: Patient ID (from database)
            booking_reference: Generated booking reference
        
        Returns:
            Tuple of (success, booking_id, error_message)
        """
        logger.info(f"[BookingRepository] Creating booking: ref={booking_reference}")
        
        try:
            conn = get_db_connection()
            conn.autocommit = False  # Explicit transaction control
            cursor = conn.cursor()
            
            try:
                cursor.execute("START TRANSACTION")
                
                # 1. Create booking record
                booking_query = """
                    INSERT INTO bookings (
                        booking_ref,
                        tenant_id,
                        call_id,
                        patient_id,
                        collection_mode,
                        collection_address,
                        collection_pin,
                        slot_id,
                        total_amount,
                        status,
                        created_at,
                        updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                
                now = datetime.now()
                cursor.execute(booking_query, (
                    booking_reference,
                    booking_state.tenant_id,
                    booking_state.call_id,
                    patient_id,
                    booking_state.collection_mode,
                    booking_state.collection_address,
                    booking_state.collection_pin,
                    booking_state.selected_slot.id if booking_state.selected_slot else None,
                    booking_state.total_amount,
                    "confirmed",  # Initial status
                    now,
                    now,
                ))
                
                booking_id = cursor.lastrowid
                logger.info(f"[BookingRepository] ✅ Booking created: id={booking_id}")
                
                # 2. Create booking items
                if booking_state.service_type == "test" and booking_state.service_id:
                    # Single test
                    item_query = """
                        INSERT INTO booking_items (booking_id, test_id, amount, created_at)
                        VALUES (%s, %s, %s, %s)
                    """
                    
                    cursor.execute(item_query, (
                        booking_id,
                        booking_state.service_id,
                        booking_state.total_amount,
                        now,
                    ))
                    
                    logger.info(f"[BookingRepository] ✅ Booking item created: test_id={booking_state.service_id}")
                
                elif booking_state.service_type == "package" and booking_state.service_id:
                    # Package with multiple tests
                    item_query = """
                        INSERT INTO booking_items (booking_id, package_id, amount, created_at)
                        VALUES (%s, %s, %s, %s)
                    """
                    
                    cursor.execute(item_query, (
                        booking_id,
                        booking_state.service_id,
                        booking_state.total_amount,
                        now,
                    ))
                    
                    logger.info(f"[BookingRepository] ✅ Booking item created: package_id={booking_state.service_id}")
                
                # Commit transaction
                conn.commit()
                logger.info(f"[BookingRepository] ✅ Booking transaction committed: id={booking_id}")
                
                return True, booking_id, None
            
            except Exception as e:
                conn.rollback()
                logger.error(f"[BookingRepository] ❌ Transaction rolled back: {e}", exc_info=True)
                raise
            
            finally:
                cursor.close()
                conn.close()
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error creating booking: {e}", exc_info=True)
            return False, None, str(e)
    
    @staticmethod
    def get_booking(booking_id: int) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """
        Get booking details by booking ID
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Tuple of (found, booking_dict)
        """
        logger.info(f"[BookingRepository] Getting booking: id={booking_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Get booking
            booking_query = """
                SELECT id, booking_ref, tenant_id, call_id, patient_id, collection_mode,
                       collection_address, collection_pin, slot_id, total_amount, status,
                       created_at, updated_at
                FROM bookings
                WHERE id = %s
            """
            
            cursor.execute(booking_query, (booking_id,))
            booking_row = cursor.fetchone()
            
            if not booking_row:
                cursor.close()
                conn.close()
                return False, None
            
            # Get booking items
            items_query = """
                SELECT id, test_id, package_id, amount, created_at
                FROM booking_items
                WHERE booking_id = %s
            """
            
            cursor.execute(items_query, (booking_id,))
            items_rows = cursor.fetchall()
            cursor.close()
            conn.close()
            
            booking = {
                "id": booking_row[0],
                "ref": booking_row[1],
                "tenant_id": booking_row[2],
                "call_id": booking_row[3],
                "patient_id": booking_row[4],
                "collection_mode": booking_row[5],
                "collection_address": booking_row[6],
                "collection_pin": booking_row[7],
                "slot_id": booking_row[8],
                "total_amount": float(booking_row[9]),
                "status": booking_row[10],
                "created_at": booking_row[11],
                "updated_at": booking_row[12],
                "items": [
                    {
                        "id": item[0],
                        "test_id": item[1],
                        "package_id": item[2],
                        "amount": float(item[3]),
                        "created_at": item[4],
                    }
                    for item in items_rows
                ],
            }
            
            return True, booking
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error getting booking: {e}", exc_info=True)
            return False, None
    
    @staticmethod
    def get_booking_by_reference(booking_ref: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """
        Get booking details by booking reference
        
        Args:
            booking_ref: Booking reference code
        
        Returns:
            Tuple of (found, booking_dict)
        """
        logger.info(f"[BookingRepository] Getting booking by ref: {booking_ref}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = "SELECT id FROM bookings WHERE booking_ref = %s"
            cursor.execute(query, (booking_ref,))
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            
            if result:
                booking_id = result[0]
                return BookingRepository.get_booking(booking_id)
            else:
                return False, None
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error getting booking by ref: {e}", exc_info=True)
            return False, None
    
    @staticmethod
    def update_booking_status(
        booking_id: int,
        status: str,
    ) -> Tuple[bool, Optional[str]]:
        """
        Update booking status
        
        Args:
            booking_id: Booking ID
            status: New status (confirmed, completed, cancelled, etc.)
        
        Returns:
            Tuple of (success, error_message)
        """
        logger.info(f"[BookingRepository] Updating booking status: id={booking_id}, status={status}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                UPDATE bookings
                SET status = %s, updated_at = %s
                WHERE id = %s
            """
            
            cursor.execute(query, (status, datetime.now(), booking_id))
            conn.commit()
            
            if cursor.rowcount == 1:
                logger.info(f"[BookingRepository] ✅ Booking status updated: id={booking_id}")
                return True, None
            else:
                logger.warning(f"[BookingRepository] ⚠️ Booking not found: id={booking_id}")
                return False, "Booking not found"
            
            cursor.close()
            conn.close()
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error updating status: {e}", exc_info=True)
            return False, str(e)
    
    @staticmethod
    def get_bookings_for_patient(patient_id: int) -> Tuple[bool, List[Dict[str, Any]], Optional[str]]:
        """
        Get all bookings for a patient
        
        Args:
            patient_id: Patient ID
        
        Returns:
            Tuple of (success, bookings_list, error_message)
        """
        logger.info(f"[BookingRepository] Getting bookings for patient: id={patient_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT id, booking_ref, status, created_at
                FROM bookings
                WHERE patient_id = %s
                ORDER BY created_at DESC
            """
            
            cursor.execute(query, (patient_id,))
            results = cursor.fetchall()
            cursor.close()
            conn.close()
            
            bookings = [
                {
                    "id": row[0],
                    "ref": row[1],
                    "status": row[2],
                    "created_at": row[3],
                }
                for row in results
            ]
            
            return True, bookings, None
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error getting patient bookings: {e}", exc_info=True)
            return False, [], str(e)
    
    @staticmethod
    def get_bookings_for_slot(slot_id: int) -> Tuple[bool, List[int], Optional[str]]:
        """
        Get all booking IDs for a given slot
        
        Args:
            slot_id: Slot ID
        
        Returns:
            Tuple of (success, booking_ids_list, error_message)
        """
        logger.info(f"[BookingRepository] Getting bookings for slot: id={slot_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT id
                FROM bookings
                WHERE slot_id = %s AND status = 'confirmed'
            """
            
            cursor.execute(query, (slot_id,))
            results = cursor.fetchall()
            cursor.close()
            conn.close()
            
            booking_ids = [row[0] for row in results]
            
            return True, booking_ids, None
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error getting slot bookings: {e}", exc_info=True)
            return False, [], str(e)
    
    @staticmethod
    def cancel_booking(booking_id: int) -> Tuple[bool, Optional[str]]:
        """
        Cancel a booking
        
        Args:
            booking_id: Booking ID
        
        Returns:
            Tuple of (success, error_message)
        """
        logger.info(f"[BookingRepository] Cancelling booking: id={booking_id}")
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Update status to cancelled
            query = """
                UPDATE bookings
                SET status = 'cancelled', updated_at = %s
                WHERE id = %s
            """
            
            cursor.execute(query, (datetime.now(), booking_id))
            conn.commit()
            
            if cursor.rowcount == 1:
                logger.info(f"[BookingRepository] ✅ Booking cancelled: id={booking_id}")
                return True, None
            else:
                return False, "Booking not found"
            
            cursor.close()
            conn.close()
        
        except Exception as e:
            logger.error(f"[BookingRepository] ❌ Error cancelling booking: {e}", exc_info=True)
            return False, str(e)
    
    @staticmethod
    def generate_booking_reference(call_id: str, tenant_id: int) -> str:
        """
        Generate a unique booking reference code
        
        Format: TENANT_ID-CALL_ID-TIMESTAMP
        Example: 1-1797323127.77-20261215
        
        Args:
            call_id: Asterisk call ID
            tenant_id: Tenant ID
        
        Returns:
            Booking reference code
        """
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        # Clean call_id to alphanumeric
        clean_call_id = "".join(c for c in call_id if c.isalnum())[:12]
        ref = f"BK{tenant_id}{clean_call_id}{timestamp}"
        
        logger.info(f"[BookingRepository] Generated booking reference: {ref}")
        return ref


def get_booking_repository() -> type:
    """Get booking repository class"""
    return BookingRepository
