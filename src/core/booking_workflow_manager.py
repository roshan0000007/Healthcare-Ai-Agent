"""
Booking Workflow Manager
Integrates BookingWorkflowGuard with actual booking orchestration.
Ensures booking workflow lock is enforced while collecting fields.
"""

import logging
from typing import Optional, Tuple, Dict, Any
from datetime import datetime

from .booking_workflow_guard import BookingWorkflowGuard
from .response_deduplication_guard import ResponseDeduplicationGuard

logger = logging.getLogger(__name__)


class BookingWorkflowManager:
    """
    High-level manager for booking workflows.
    
    Combines:
    1. BookingWorkflowGuard - Enforces workflow lock (no response leakage)
    2. ResponseDeduplicationGuard - Prevents question repetition
    3. BookingStateManager - Tracks collected fields
    4. BookingConversationLogger - Persists conversation history
    """
    
    def __init__(self, call_id: str, language: str = 'en'):
        self.call_id = call_id
        self.language = language
        
        # Initialize guards
        self.workflow_guard = BookingWorkflowGuard.get_or_create(call_id)
        self.dedup_guard = ResponseDeduplicationGuard.get_or_create(call_id)
        
        logger.info(f"[BookingMgr] 🛡️ Initialized for call {call_id}")
        logger.info(f"[BookingMgr]    ├─ Workflow Guard: Active")
        logger.info(f"[BookingMgr]    ├─ Deduplication Guard: Active")
        logger.info(f"[BookingMgr]    └─ Language: {language}")
    
    def activate_booking(self):
        """Activate booking workflow - lock conversation to booking context"""
        self.workflow_guard.activate_booking_workflow()
        logger.info(f"[BookingMgr] 🔒 BOOKING WORKFLOW LOCKED")
    
    def record_booking_turn(self, field_name: str, field_value: Any) -> bool:
        """Record a booking field collection turn"""
        success = self.workflow_guard.record_booking_turn(field_name, field_value)
        
        if success:
            self.dedup_guard.record_question(
                field_name=field_name,
                question_text=f"Collecting {field_name}",
                attempt=1
            )
        
        return success
    
    def should_allow_response(self, response_type: str) -> Tuple[bool, Optional[str]]:
        """
        Check if a response is allowed in current booking context.
        
        Returns:
            (allowed, reason_if_blocked)
        """
        allowed, reason = self.workflow_guard.should_allow_response(response_type)
        
        if not allowed:
            logger.warning(f"[BookingMgr] 🛑 BLOCKED response type: {response_type}")
            logger.warning(f"[BookingMgr]    └─ Reason: {reason}")
        
        return allowed, reason
    
    def check_extraction_failure(self, field_name: str) -> bool:
        """
        Handle failed extraction - check if we should escalate.
        
        Returns:
            True if should escalate to human, False to retry
        """
        self.dedup_guard.record_failed_response("", reason="extraction_failed")
        
        if self.dedup_guard.should_escalate_to_human():
            logger.warning(f"[BookingMgr] 🚨 ESCALATION: Max extraction attempts exceeded")
            logger.warning(f"[BookingMgr]    Field: {field_name}")
            logger.warning(f"[BookingMgr]    Attempts: {self.dedup_guard.field_attempt_count}")
            return True
        
        return False
    
    def mark_booking_complete(self, booking_ref: str):
        """Mark booking workflow as complete"""
        self.workflow_guard.mark_complete(booking_ref)
        logger.info(f"[BookingMgr] ✅ Booking completed: {booking_ref}")
    
    def mark_booking_abandoned(self, reason: str = "user_requested"):
        """Mark booking workflow as abandoned"""
        self.workflow_guard.mark_abandoned(reason)
        logger.warning(f"[BookingMgr] ⚠️  Booking abandoned: {reason}")
    
    def get_workflow_status(self) -> Dict[str, Any]:
        """Get current status of booking workflow"""
        return {
            'workflow': self.workflow_guard.get_status(),
            'deduplication': self.dedup_guard.get_status(),
        }
    
    def cleanup(self):
        """Clean up workflow on call end"""
        logger.info(f"[BookingMgr] 🧹 Cleaning up booking workflow for {self.call_id}")
        
        final_status = self.get_workflow_status()
        logger.info(f"[BookingMgr] Final status:")
        logger.info(f"[BookingMgr]    ├─ Workflow state: {final_status['workflow']['state']}")
        logger.info(f"[BookingMgr]    ├─ Turns taken: {final_status['workflow']['turn_count']}")
        logger.info(f"[BookingMgr]    ├─ Fields collected: {final_status['workflow']['fields_collected']}")
        logger.info(f"[BookingMgr]    └─ Booking Ref: {final_status['workflow']['booking_ref']}")
        
        BookingWorkflowGuard.cleanup(self.call_id)
        ResponseDeduplicationGuard.cleanup(self.call_id)


class BookingWorkflowValidator:
    """
    Validates booking workflow transitions and responses.
    Ensures workflow integrity and prevents invalid state changes.
    """
    
    @staticmethod
    def validate_response_type_for_state(
        workflow_state: str,
        response_type: str,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate if response type is appropriate for current workflow state.
        
        Args:
            workflow_state: Current workflow state (ACTIVE, CONFIRMING, COMPLETE, etc.)
            response_type: Type of response to send
        
        Returns:
            (valid, error_message)
        """
        if workflow_state == "INACTIVE":
            # Any response allowed when no booking
            return True, None
        
        elif workflow_state == "ACTIVE":
            # Only booking-related responses allowed
            allowed = [
                'booking_question',
                'clarification_request',
                'error_message',
                'service_suggestions',
            ]
            
            if response_type not in allowed:
                return False, f"Response type '{response_type}' not allowed during active booking"
            
            return True, None
        
        elif workflow_state == "CONFIRMING":
            # Only confirmation-related responses
            allowed = [
                'booking_confirmation',
                'clarification_request',
                'error_message',
            ]
            
            if response_type not in allowed:
                return False, f"Response type '{response_type}' not allowed during confirmation"
            
            return True, None
        
        elif workflow_state == "COMPLETE":
            # Completion message allowed once
            if response_type == 'booking_complete':
                return True, None
            else:
                return False, f"Only booking_complete message allowed when workflow is COMPLETE"
        
        elif workflow_state == "ABANDONED":
            # Final message allowed
            if response_type in ['error_message', 'goodbye_message']:
                return True, None
            else:
                return False, f"Only error/goodbye messages allowed when workflow is ABANDONED"
        
        return False, f"Unknown workflow state: {workflow_state}"
    
    @staticmethod
    def validate_field_collection_sequence(
        current_field: str,
        next_field: str,
        is_new_patient: bool,
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate that fields are collected in correct order.
        
        Args:
            current_field: Field just collected
            next_field: Next field to collect
            is_new_patient: Whether patient is new
        
        Returns:
            (valid, error_message)
        """
        
        # Define expected sequence
        sequence_new_patient = [
            'selected_service',
            'patient_name',
            'patient_age',
            'patient_gender',
            'preferred_date',
            'preferred_time',
            'collection_mode',
            'collection_address',  # Only if home collection
            'collection_pin',       # Only if home collection
        ]
        
        sequence_existing_patient = [
            'selected_service',
            'preferred_date',
            'preferred_time',
            'collection_mode',
            'collection_address',  # Only if home collection
            'collection_pin',       # Only if home collection
        ]
        
        expected_sequence = sequence_new_patient if is_new_patient else sequence_existing_patient
        
        # Find current position
        try:
            current_idx = expected_sequence.index(current_field)
        except ValueError:
            return False, f"Unknown field: {current_field}"
        
        # Check if next field is valid
        # Allow skipping some fields (like address/PIN if not home collection)
        allowed_next_fields = []
        
        # Next sequential field
        if current_idx + 1 < len(expected_sequence):
            allowed_next_fields.append(expected_sequence[current_idx + 1])
        
        # Additional logic for conditional fields
        if current_field == 'collection_mode':
            # Can go to address (if home) or confirmation (if center)
            allowed_next_fields.extend(['collection_address', 'confirmation', 'collection_pin'])
        
        if next_field not in allowed_next_fields and next_field != 'confirmation':
            return False, f"Invalid field sequence: {current_field} → {next_field}"
        
        return True, None
