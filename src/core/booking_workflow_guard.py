"""
Booking Workflow Guard
Enforces booking workflow locking to prevent response leakage outside booking context.
Once a booking intent is detected, ALL subsequent responses must be booking-related until completion.
"""

import logging
from typing import Optional, Dict, Any
from enum import Enum
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class BookingWorkflowState(Enum):
    """State of booking workflow"""
    INACTIVE = "inactive"  # No active booking
    ACTIVE = "active"  # Booking in progress
    CONFIRMING = "confirming"  # Waiting for confirmation
    COMPLETE = "complete"  # Booking completed
    ABANDONED = "abandoned"  # Booking abandoned by caller


class BookingWorkflowGuard:
    """
    Guard to enforce booking workflow locking.
    
    🔥 CRITICAL REQUIREMENT:
    Once booking intent is detected, the conversation MUST stay locked in booking workflow
    until one of:
    1. All fields collected and booking confirmed → state = COMPLETE
    2. Caller explicitly says "nevermind", "cancel", "exit" → state = ABANDONED
    3. Timeout (15 minutes) → state = ABANDONED
    4. Max turns (30) → state = ABANDONED
    
    Any response outside booking workflow while in ACTIVE state is BLOCKED.
    """
    
    _instances: Dict[str, 'BookingWorkflowGuard'] = {}
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.state = BookingWorkflowState.INACTIVE
        self.started_at: Optional[datetime] = None
        self.turn_count = 0
        self.max_turns = 30
        self.timeout_seconds = 900  # 15 minutes
        
        # Tracking
        self.fields_collected: Dict[str, Any] = {}
        self.last_activity_at: Optional[datetime] = None
        self.booking_ref: Optional[str] = None
        
        logger.info(f"[BookingGuard] 🛡️ Created for call: {call_id}")
    
    @classmethod
    def get_or_create(cls, call_id: str) -> 'BookingWorkflowGuard':
        """Get existing guard or create new one"""
        if call_id not in cls._instances:
            cls._instances[call_id] = cls(call_id)
        return cls._instances[call_id]
    
    def activate_booking_workflow(self):
        """Activate booking workflow - lock conversation to booking context"""
        if self.state != BookingWorkflowState.INACTIVE:
            logger.warning(f"[BookingGuard] ⚠️  Booking already active for call {self.call_id}")
            return
        
        self.state = BookingWorkflowState.ACTIVE
        self.started_at = datetime.utcnow()
        self.last_activity_at = datetime.utcnow()
        self.turn_count = 0
        
        logger.info(f"[BookingGuard] 🔒 BOOKING WORKFLOW ACTIVATED for {self.call_id}")
        logger.info(f"[BookingGuard]    ├─ State: ACTIVE")
        logger.info(f"[BookingGuard]    ├─ Started: {self.started_at.isoformat()}")
        logger.info(f"[BookingGuard]    ├─ Timeout: {self.timeout_seconds}s ({self.timeout_seconds//60}min)")
        logger.info(f"[BookingGuard]    └─ Max turns: {self.max_turns}")
    
    def record_booking_turn(self, field_name: str, field_value: Any) -> bool:
        """
        Record a booking field collection turn.
        
        Returns:
            True if turn is valid, False if limits exceeded
        """
        if self.state != BookingWorkflowState.ACTIVE:
            logger.warning(f"[BookingGuard] ⚠️  Recording turn when not ACTIVE (state: {self.state.value})")
            return False
        
        self.turn_count += 1
        self.last_activity_at = datetime.utcnow()
        self.fields_collected[field_name] = field_value
        
        logger.info(f"[BookingGuard] 📝 Turn {self.turn_count}/{self.max_turns}")
        logger.info(f"[BookingGuard]    ├─ Field: {field_name}")
        logger.info(f"[BookingGuard]    ├─ Value: {str(field_value)[:60]}")
        logger.info(f"[BookingGuard]    └─ Collected: {len(self.fields_collected)} fields")
        
        # Check limits
        if self.turn_count > self.max_turns:
            logger.warning(f"[BookingGuard] ❌ Max turns exceeded ({self.turn_count}>{self.max_turns})")
            self.state = BookingWorkflowState.ABANDONED
            return False
        
        return True
    
    def check_timeout(self) -> bool:
        """
        Check if booking workflow has timed out.
        
        Returns:
            True if timed out (and state set to ABANDONED), False otherwise
        """
        if self.state != BookingWorkflowState.ACTIVE:
            return False
        
        elapsed = (datetime.utcnow() - self.started_at).total_seconds()
        
        if elapsed > self.timeout_seconds:
            logger.warning(f"[BookingGuard] ⏰ BOOKING WORKFLOW TIMEOUT")
            logger.warning(f"[BookingGuard]    ├─ Elapsed: {elapsed}s (limit: {self.timeout_seconds}s)")
            logger.warning(f"[BookingGuard]    └─ Abandoning workflow")
            self.state = BookingWorkflowState.ABANDONED
            return True
        
        return False
    
    def mark_confirming(self):
        """Mark workflow as waiting for final confirmation"""
        if self.state == BookingWorkflowState.ACTIVE:
            self.state = BookingWorkflowState.CONFIRMING
            logger.info(f"[BookingGuard] ✅ State changed to CONFIRMING for {self.call_id}")
    
    def mark_complete(self, booking_ref: str):
        """Mark booking workflow as complete"""
        self.state = BookingWorkflowState.COMPLETE
        self.booking_ref = booking_ref
        
        elapsed = (datetime.utcnow() - self.started_at).total_seconds()
        logger.info(f"[BookingGuard] ✅✅✅ BOOKING WORKFLOW COMPLETED")
        logger.info(f"[BookingGuard]    ├─ Booking Ref: {booking_ref}")
        logger.info(f"[BookingGuard]    ├─ Turns taken: {self.turn_count}/{self.max_turns}")
        logger.info(f"[BookingGuard]    ├─ Time elapsed: {elapsed:.1f}s")
        logger.info(f"[BookingGuard]    └─ Fields collected: {len(self.fields_collected)}")
    
    def mark_abandoned(self, reason: str = "user_requested"):
        """Mark booking workflow as abandoned"""
        if self.state in [BookingWorkflowState.COMPLETE, BookingWorkflowState.ABANDONED]:
            return
        
        self.state = BookingWorkflowState.ABANDONED
        
        elapsed = (datetime.utcnow() - self.started_at).total_seconds() if self.started_at else 0
        logger.warning(f"[BookingGuard] ⚠️  BOOKING WORKFLOW ABANDONED")
        logger.warning(f"[BookingGuard]    ├─ Reason: {reason}")
        logger.warning(f"[BookingGuard]    ├─ Turns taken: {self.turn_count}")
        logger.warning(f"[BookingGuard]    ├─ Time elapsed: {elapsed:.1f}s")
        logger.warning(f"[BookingGuard]    └─ Fields collected: {len(self.fields_collected)}")
    
    def should_allow_response(self, response_type: str) -> tuple[bool, Optional[str]]:
        """
        Check if a response should be allowed in current booking workflow state.
        
        Args:
            response_type: Type of response (e.g., 'booking_question', 'general_info', 'greeting')
        
        Returns:
            Tuple: (allowed, reason_if_blocked)
        """
        # Check timeout first
        if self.check_timeout():
            return False, "booking_workflow_timeout"
        
        # If workflow not active, allow any response
        if self.state == BookingWorkflowState.INACTIVE:
            return True, None
        
        # If workflow complete, allow completion message once, then block
        if self.state == BookingWorkflowState.COMPLETE:
            return True, None  # Allow final completion message
        
        # If workflow abandoned, allow final message, then block
        if self.state == BookingWorkflowState.ABANDONED:
            return True, None  # Allow final message
        
        # If workflow ACTIVE or CONFIRMING, ONLY allow booking-related responses
        if self.state in [BookingWorkflowState.ACTIVE, BookingWorkflowState.CONFIRMING]:
            # Allowed response types during booking
            allowed_types = [
                'booking_question',  # Questions about fields
                'booking_confirmation',  # Confirmation prompt
                'booking_complete',  # Completion message
                'clarification_request',  # Asking for clarification on input
                'error_message',  # Error handling
            ]
            
            # Check if response type is allowed
            if response_type not in allowed_types:
                reason = f"booking_workflow_locked (attempt to send {response_type} during active booking)"
                logger.warning(f"[BookingGuard] 🛑 BLOCKED non-booking response: {response_type}")
                logger.warning(f"[BookingGuard]    ├─ State: {self.state.value}")
                logger.warning(f"[BookingGuard]    ├─ Allowed types: {', '.join(allowed_types)}")
                logger.warning(f"[BookingGuard]    └─ Call: {self.call_id}")
                return False, reason
        
        return True, None
    
    def get_status(self) -> Dict[str, Any]:
        """Get current status of booking workflow"""
        elapsed = None
        if self.started_at:
            elapsed = (datetime.utcnow() - self.started_at).total_seconds()
        
        return {
            'call_id': self.call_id,
            'state': self.state.value,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'turn_count': self.turn_count,
            'max_turns': self.max_turns,
            'elapsed_seconds': elapsed,
            'timeout_seconds': self.timeout_seconds,
            'fields_collected': len(self.fields_collected),
            'booking_ref': self.booking_ref,
            'is_active': self.state == BookingWorkflowState.ACTIVE,
            'is_locked': self.state in [BookingWorkflowState.ACTIVE, BookingWorkflowState.CONFIRMING],
        }
    
    @classmethod
    def cleanup(cls, call_id: str):
        """Clean up guard instance for ended call"""
        if call_id in cls._instances:
            guard = cls._instances[call_id]
            logger.info(f"[BookingGuard] 🧹 Cleaning up guard for {call_id}")
            logger.info(f"[BookingGuard]    Final state: {guard.state.value}")
            del cls._instances[call_id]
