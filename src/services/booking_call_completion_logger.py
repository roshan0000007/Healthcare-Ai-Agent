"""
🔥 PHASE 8: Booking Call Completion Logger
Logs all captured details when call ends
"""

import logging
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class BookingCallCompletionLogger:
    """Logs complete booking summary on call end"""
    
    @staticmethod
    def log_booking_summary(call_id: str, tenant_id: int,
                           booking_context: 'BookingSessionContext',
                           call_duration_seconds: float,
                           language: str = 'en',
                           booking_status: str = 'completed') -> None:
        """
        Log complete booking summary when call ends
        
        Args:
            call_id: Unique call identifier
            tenant_id: Tenant/organization ID
            booking_context: BookingSessionContext with all details
            call_duration_seconds: Total call duration
            language: Language used in call
            booking_status: 'completed', 'abandoned', or 'incomplete'
        """
        try:
            # Get all details
            details = booking_context.get_all_details()
            is_complete = booking_context.is_complete()
            is_confirmed = booking_context.is_confirmed
            
            # Determine status
            status_icon = "✅" if is_confirmed else ("⚠️" if is_complete else "❌")
            status_text = "CONFIRMED" if is_confirmed else ("COMPLETE (pending)" if is_complete else "INCOMPLETE")
            
            # Log summary
            logger.info(f"\n{'='*80}")
            logger.info(f"[BookingCallCompletionLogger] {status_icon} CALL SUMMARY")
            logger.info(f"{'='*80}")
            logger.info(f"Call ID: {call_id}")
            logger.info(f"Duration: {call_duration_seconds:.1f}s")
            logger.info(f"Status: {status_text}")
            
            # Log details
            if details.get('patient_name'):
                logger.info(f"Patient: {details['patient_name']} ({details.get('patient_age')}, {details.get('patient_gender')})")
            
            if details.get('service_name'):
                logger.info(f"Service: {details['service_name']} (₹{details.get('service_price')})")
            
            if details.get('appointment_date'):
                logger.info(f"Appointment: {details['appointment_date']} at {details.get('appointment_time')}")
            
            if details.get('collection_mode'):
                if details['collection_mode'] == 'home':
                    logger.info(f"Collection: Home - {details.get('collection_address')} {details.get('collection_pin')}")
                else:
                    logger.info(f"Collection: Center")
            
            # Count collected fields
            collected = sum([
                1 if details.get('patient_name') else 0,
                1 if details.get('patient_age') else 0,
                1 if details.get('patient_gender') else 0,
                1 if details.get('service_name') else 0,
                1 if details.get('appointment_date') else 0,
                1 if details.get('appointment_time') else 0,
                1 if details.get('collection_mode') else 0,
                1 if details.get('collection_address') else 0,
                1 if details.get('collection_pin') else 0,
            ])
            
            logger.info(f"Completion: {collected}/9 fields")
            logger.info(f"{'='*80}\n")
        
        except Exception as e:
            logger.error(f"[BookingCallCompletionLogger] Error logging summary: {e}")


def log_booking_completion(call_id: str, tenant_id: int, language: str = 'en',
                          call_duration_seconds: float = 0.0,
                          was_completed: bool = False) -> None:
    """
    Main entry point for logging booking on call completion
    
    Args:
        call_id: Call identifier
        tenant_id: Tenant identifier
        language: Language used
        call_duration_seconds: Total call duration
        was_completed: Whether booking was successfully completed
    """
    from .booking_session_context import get_booking_context, BookingSessionContextManager
    
    # Get booking context
    booking_context = get_booking_context(call_id)
    
    if booking_context:
        status = 'confirmed' if was_completed else 'completed'
        BookingCallCompletionLogger.log_booking_summary(
            call_id, tenant_id, booking_context,
            call_duration_seconds, language, status
        )
    
    # Clean up
    BookingSessionContextManager.remove(call_id)
