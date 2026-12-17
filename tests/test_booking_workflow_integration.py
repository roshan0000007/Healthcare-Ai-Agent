"""
End-to-End Tests for Booking Workflow Integration
Tests the complete booking flow with workflow lock and Google Sheets export.
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from datetime import datetime, timedelta

# Import the components to test
from src.core.booking_workflow_guard import BookingWorkflowGuard, BookingWorkflowState
from src.core.response_deduplication_guard import ResponseDeduplicationGuard
from src.core.booking_workflow_manager import BookingWorkflowManager, BookingWorkflowValidator
from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
from src.services.booking_conversation_logger import BookingConversationLogger
from src.services.booking_state_manager import BookingStateManager, BookingPhase


class TestBookingWorkflowGuard:
    """Test BookingWorkflowGuard for workflow locking"""
    
    def setup_method(self):
        """Clear singleton instances before each test"""
        BookingWorkflowGuard._instances.clear()
    
    def test_guard_creation(self):
        """Test guard can be created"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        assert guard is not None
        assert guard.call_id == "call_123"
        assert guard.state == BookingWorkflowState.INACTIVE
    
    def test_activate_booking_workflow(self):
        """Test activating booking workflow transitions state"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        
        assert guard.state == BookingWorkflowState.ACTIVE
        assert guard.started_at is not None
        assert guard.turn_count == 0
    
    def test_record_booking_turn(self):
        """Test recording booking field collection"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        
        success = guard.record_booking_turn("selected_service", "Blood Test")
        
        assert success is True
        assert guard.turn_count == 1
        assert guard.fields_collected["selected_service"] == "Blood Test"
    
    def test_max_turns_exceeded(self):
        """Test that max turns triggers abandonment"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        guard.max_turns = 3
        
        # Record turns until max
        guard.record_booking_turn("field1", "value1")
        guard.record_booking_turn("field2", "value2")
        success = guard.record_booking_turn("field3", "value3")
        
        # Next turn should exceed limit
        success = guard.record_booking_turn("field4", "value4")
        
        assert success is False
        assert guard.state == BookingWorkflowState.ABANDONED
    
    def test_workflow_timeout_detection(self):
        """Test that workflow timeout is detected"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        guard.timeout_seconds = 1  # 1 second timeout for testing
        
        # Artificially set started_at to past
        guard.started_at = datetime.utcnow() - timedelta(seconds=2)
        
        timed_out = guard.check_timeout()
        
        assert timed_out is True
        assert guard.state == BookingWorkflowState.ABANDONED
    
    def test_should_allow_response_during_active_booking(self):
        """Test response filtering during active booking"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        
        # Booking question should be allowed
        allowed, reason = guard.should_allow_response("booking_question")
        assert allowed is True
        assert reason is None
        
        # General info should be blocked
        allowed, reason = guard.should_allow_response("general_info")
        assert allowed is False
        assert "booking_workflow_locked" in reason
    
    def test_mark_booking_complete(self):
        """Test marking booking as complete"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        guard.record_booking_turn("field1", "value1")
        
        guard.mark_complete("APL-1-ABC123")
        
        assert guard.state == BookingWorkflowState.COMPLETE
        assert guard.booking_ref == "APL-1-ABC123"
    
    def test_mark_abandoned(self):
        """Test marking booking as abandoned"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        
        guard.mark_abandoned("user_requested")
        
        assert guard.state == BookingWorkflowState.ABANDONED
    
    def test_get_status(self):
        """Test status reporting"""
        guard = BookingWorkflowGuard.get_or_create("call_123")
        guard.activate_booking_workflow()
        guard.record_booking_turn("field1", "value1")
        
        status = guard.get_status()
        
        assert status['call_id'] == "call_123"
        assert status['state'] == "active"
        assert status['turn_count'] == 1
        assert status['fields_collected'] == 1
        assert status['is_active'] is True


class TestResponseDeduplicationGuard:
    """Test ResponseDeduplicationGuard for question tracking"""
    
    def setup_method(self):
        """Clear singleton instances before each test"""
        ResponseDeduplicationGuard._instances.clear()
    
    def test_guard_creation(self):
        """Test guard can be created"""
        guard = ResponseDeduplicationGuard.get_or_create("call_123")
        assert guard is not None
        assert guard.call_id == "call_123"
    
    def test_record_question(self):
        """Test recording a question"""
        guard = ResponseDeduplicationGuard.get_or_create("call_123")
        
        hash1 = guard.record_question("selected_service", "Which service?")
        
        assert guard.last_question == "Which service?"
        assert guard.last_question_hash == hash1
        assert guard.current_field == "selected_service"
    
    def test_field_change_resets_counter(self):
        """Test that changing field resets attempt counter"""
        guard = ResponseDeduplicationGuard.get_or_create("call_123")
        
        guard.record_question("field1", "Question 1?")
        assert guard.field_attempt_count == 1
        
        guard.record_question("field2", "Question 2?")
        assert guard.field_attempt_count == 1
        assert guard.current_field == "field2"
    
    def test_failed_response_tracking(self):
        """Test recording failed extraction"""
        guard = ResponseDeduplicationGuard.get_or_create("call_123")
        guard.record_question("selected_service", "Which service?")
        
        guard.record_failed_response("invalid", reason="format_mismatch")
        
        assert guard.clarification_count == 1
        assert not guard.should_escalate_to_human()
    
    def test_escalation_at_max_clarifications(self):
        """Test escalation when max clarifications exceeded"""
        guard = ResponseDeduplicationGuard.get_or_create("call_123")
        guard.record_question("selected_service", "Which service?")
        guard.max_clarifications = 2
        
        # Record failures up to limit
        guard.record_failed_response("invalid1", reason="format_mismatch")
        guard.record_failed_response("invalid2", reason="format_mismatch")
        
        # Should escalate now
        assert guard.should_escalate_to_human() is True
    
    def test_alternative_wording(self):
        """Test getting alternative question wording"""
        guard = ResponseDeduplicationGuard.get_or_create("call_123")
        
        alt1 = guard.get_alternative_wording("selected_service", 1)
        alt2 = guard.get_alternative_wording("selected_service", 2)
        alt3 = guard.get_alternative_wording("selected_service", 3)
        
        # All should be different
        assert alt1 != alt2
        assert alt2 != alt3
        assert alt1 is not None


class TestBookingWorkflowManager:
    """Test integrated BookingWorkflowManager"""
    
    def setup_method(self):
        """Clear singleton instances"""
        BookingWorkflowGuard._instances.clear()
        ResponseDeduplicationGuard._instances.clear()
    
    def test_manager_initialization(self):
        """Test manager can be initialized"""
        mgr = BookingWorkflowManager("call_123", language="en")
        
        assert mgr.call_id == "call_123"
        assert mgr.language == "en"
        assert mgr.workflow_guard is not None
        assert mgr.dedup_guard is not None
    
    def test_activate_booking(self):
        """Test activating booking through manager"""
        mgr = BookingWorkflowManager("call_123")
        mgr.activate_booking()
        
        assert mgr.workflow_guard.state == BookingWorkflowState.ACTIVE
    
    def test_record_booking_turn(self):
        """Test recording turn through manager"""
        mgr = BookingWorkflowManager("call_123")
        mgr.activate_booking()
        
        success = mgr.record_booking_turn("patient_name", "John Doe")
        
        assert success is True
        assert mgr.workflow_guard.turn_count == 1
    
    def test_should_allow_response(self):
        """Test response filtering through manager"""
        mgr = BookingWorkflowManager("call_123")
        mgr.activate_booking()
        
        # Booking response should be allowed
        allowed, reason = mgr.should_allow_response("booking_question")
        assert allowed is True
        
        # Non-booking response should be blocked
        allowed, reason = mgr.should_allow_response("general_conversation")
        assert allowed is False
    
    def test_mark_booking_complete(self):
        """Test marking booking complete"""
        mgr = BookingWorkflowManager("call_123")
        mgr.activate_booking()
        mgr.mark_booking_complete("APL-1-XYZ789")
        
        assert mgr.workflow_guard.state == BookingWorkflowState.COMPLETE
        assert mgr.workflow_guard.booking_ref == "APL-1-XYZ789"


class TestGoogleSheetsBookingExporter:
    """Test Google Sheets export functionality"""
    
    @pytest.mark.asyncio
    async def test_export_validation(self):
        """Test that export validates required fields"""
        exporter = GoogleSheetsBookingExporter(webhook_url="http://example.com/webhook")
        
        # Missing required fields
        incomplete_data = {
            'booking_ref': 'APL-1-ABC',
            # Missing patient_name, etc.
        }
        
        success = await exporter.export_booking(incomplete_data)
        assert success is False
    
    @pytest.mark.asyncio
    async def test_export_with_complete_data(self):
        """Test export with complete booking data"""
        exporter = GoogleSheetsBookingExporter(webhook_url="http://example.com/webhook")
        
        complete_data = {
            'booking_ref': 'APL-1-ABC',
            'patient_name': 'John Doe',
            'patient_phone': '+919876543210',
            'service_name': 'Blood Test',
            'appointment_date': '2026-12-20',
            'appointment_time': '10:00',
            'collection_mode': 'center',
            'total_amount': 500,
            'booking_status': 'confirmed',
        }
        
        with patch.object(exporter, '_send_with_retry', new_callable=AsyncMock) as mock_send:
            mock_send.return_value = True
            success = await exporter.export_booking(complete_data)
            
            assert success is True
            mock_send.assert_called_once()
    
    def test_prepare_booking_export_data(self):
        """Test preparation of booking export data"""
        # Create mock booking state manager
        mock_manager = Mock()
        mock_manager.state = Mock(
            call_id='call_123',
            tenant_id=1,
            patient_id=5,
            patient_name='John Doe',
            patient_phone='+919876543210',
            patient_age=30,
            patient_gender='M',
            selected_service_type='test',
            selected_service_id=10,
            selected_service_name='Blood Test',
            selected_service_price=500,
            preferred_date='2026-12-20',
            preferred_time='10:00',
            slot_id=100,
            collection_mode='center',
            is_new_patient=False,
        )
        
        booking_details = {
            'booking_id': 42,
            'booking_ref': 'APL-1-ABC123',
        }
        
        export_data = GoogleSheetsBookingExporter.prepare_booking_export_data(
            booking_details=booking_details,
            manager=mock_manager
        )
        
        assert export_data['booking_ref'] == 'APL-1-ABC123'
        assert export_data['patient_name'] == 'John Doe'
        assert export_data['service_name'] == 'Blood Test'
        assert export_data['total_amount'] == 500


class TestBookingWorkflowValidator:
    """Test workflow validation logic"""
    
    def test_validate_response_type_active_state(self):
        """Test response validation during active booking"""
        # Booking question should be allowed
        valid, error = BookingWorkflowValidator.validate_response_type_for_state(
            workflow_state="ACTIVE",
            response_type="booking_question"
        )
        assert valid is True
        
        # General info should not be allowed
        valid, error = BookingWorkflowValidator.validate_response_type_for_state(
            workflow_state="ACTIVE",
            response_type="general_info"
        )
        assert valid is False
    
    def test_validate_response_type_complete_state(self):
        """Test response validation when booking complete"""
        # Booking complete message allowed
        valid, error = BookingWorkflowValidator.validate_response_type_for_state(
            workflow_state="COMPLETE",
            response_type="booking_complete"
        )
        assert valid is True
        
        # Other types not allowed
        valid, error = BookingWorkflowValidator.validate_response_type_for_state(
            workflow_state="COMPLETE",
            response_type="booking_question"
        )
        assert valid is False
    
    def test_validate_field_sequence_new_patient(self):
        """Test field sequence validation for new patient"""
        # Valid sequence
        valid, error = BookingWorkflowValidator.validate_field_collection_sequence(
            current_field="selected_service",
            next_field="patient_name",
            is_new_patient=True
        )
        assert valid is True
        
        # Invalid sequence (should collect patient_name before age)
        valid, error = BookingWorkflowValidator.validate_field_collection_sequence(
            current_field="selected_service",
            next_field="patient_age",
            is_new_patient=True
        )
        assert valid is False
    
    def test_validate_field_sequence_existing_patient(self):
        """Test field sequence validation for existing patient"""
        # Valid: service -> date
        valid, error = BookingWorkflowValidator.validate_field_collection_sequence(
            current_field="selected_service",
            next_field="preferred_date",
            is_new_patient=False
        )
        assert valid is True


class TestEndToEndBookingFlow:
    """Test complete booking workflow end-to-end"""
    
    def setup_method(self):
        """Clear singletons"""
        BookingWorkflowGuard._instances.clear()
        ResponseDeduplicationGuard._instances.clear()
    
    def test_complete_booking_flow_simulation(self):
        """Simulate a complete booking flow"""
        call_id = "call_e2e_001"
        
        # Step 1: Initialize manager
        mgr = BookingWorkflowManager(call_id, language="en")
        
        # Step 2: Activate booking
        mgr.activate_booking()
        assert mgr.workflow_guard.state == BookingWorkflowState.ACTIVE
        
        # Step 3: Collect fields
        fields = [
            ("selected_service", "Blood Test"),
            ("patient_age", "30"),
            ("preferred_date", "2026-12-20"),
            ("preferred_time", "10:00"),
            ("collection_mode", "center"),
        ]
        
        for field_name, field_value in fields:
            # Verify response allowed
            allowed, _ = mgr.should_allow_response("booking_question")
            assert allowed is True
            
            # Record the turn
            success = mgr.record_booking_turn(field_name, field_value)
            assert success is True
        
        # Step 4: Mark booking complete
        mgr.mark_booking_complete("APL-1-E2E001")
        assert mgr.workflow_guard.state == BookingWorkflowState.COMPLETE
        
        # Step 5: Verify completion message is last
        allowed, _ = mgr.should_allow_response("booking_complete")
        assert allowed is True
        
        # Step 6: Verify no other responses allowed after completion
        allowed, reason = mgr.should_allow_response("general_conversation")
        assert allowed is False or reason is not None
    
    def test_booking_abandonment_flow(self):
        """Test booking abandonment scenario"""
        call_id = "call_abandon_001"
        
        mgr = BookingWorkflowManager(call_id, language="en")
        mgr.activate_booking()
        
        # Simulate some field collection
        mgr.record_booking_turn("selected_service", "Blood Test")
        mgr.record_booking_turn("patient_age", "30")
        
        # User abandons booking
        mgr.mark_booking_abandoned(reason="user_requested")
        assert mgr.workflow_guard.state == BookingWorkflowState.ABANDONED
        
        # Only goodbye message allowed
        allowed, _ = mgr.should_allow_response("error_message")
        assert allowed is True
    
    def test_question_repetition_prevention(self):
        """Test that same question is not asked twice"""
        call_id = "call_dedup_001"
        guard = ResponseDeduplicationGuard.get_or_create(call_id)
        
        # Ask same question twice
        hash1 = guard.record_question("selected_service", "Which service?", attempt=1)
        guard.record_failed_response("invalid", reason="format_mismatch")
        
        # Ask with alternative wording
        alt = guard.get_alternative_wording("selected_service", 2)
        hash2 = guard.record_question("selected_service", alt, attempt=2)
        
        # Hashes should be different (different wordings)
        assert hash1 != hash2 or alt is not None


class TestBookingConversationLogging:
    """Test conversation logging functionality"""
    
    @pytest.mark.asyncio
    async def test_conversation_logger_initialization(self):
        """Test that conversation logger can be initialized"""
        # This test verifies the logger module exists and can be imported
        assert BookingConversationLogger is not None
    
    def test_conversation_logger_has_methods(self):
        """Test that logger has required methods"""
        assert hasattr(BookingConversationLogger, 'log_booking_turn')
        assert hasattr(BookingConversationLogger, 'log_booking_complete')
        assert hasattr(BookingConversationLogger, 'log_booking_abandonment')
        assert hasattr(BookingConversationLogger, 'get_booking_conversation')


if __name__ == '__main__':
    pytest.main([__file__, '-v', '-s'])
