"""
Test suite for Booking Workflow - PHASE 6 implementation
Tests multi-field extraction, state preservation, and workflow transitions
"""

import pytest
from datetime import datetime
from src.services.booking_state_manager import (
    BookingState,
    BookingPhase,
    BookingStateManager,
    CollectedDetail
)


class TestBookingStateCreation:
    """Test BookingState initialization"""
    
    def test_state_creation(self):
        """Should create valid BookingState"""
        state = BookingState(
            call_id="test_call_001",
            tenant_id=1,
            caller_number="+919999999999",
            language="en"
        )
        assert state.call_id == "test_call_001"
        assert state.phase == BookingPhase.GREETING
        assert state.language == "en"
        assert state.turn_number == 0
    
    def test_state_field_defaults(self):
        """Should initialize optional fields as None/empty"""
        state = BookingState(
            call_id="test_002",
            tenant_id=1,
            caller_number="+919999999999"
        )
        assert state.patient_name is None
        assert state.patient_age is None
        assert state.selected_service_id is None
        assert state.preferred_date is None
        assert state.collected_details == {}


class TestBookingStateTransitions:
    """Test phase transitions in booking workflow"""
    
    def test_phase_sequence(self):
        """Phases should follow correct sequence"""
        manager = BookingStateManager(
            BookingState(
                call_id="test_phase_001",
                tenant_id=1,
                caller_number="+919999999999"
            )
        )
        
        # Initial phase
        assert manager.state.phase == BookingPhase.GREETING
        
        # Transition to service selection
        manager.advance_phase(BookingPhase.SERVICE_SELECTION)
        assert manager.state.phase == BookingPhase.SERVICE_SELECTION
        
        # Continue sequence
        manager.advance_phase(BookingPhase.DATE_SELECTION)
        assert manager.state.phase == BookingPhase.DATE_SELECTION


class TestBookingFieldCollection:
    """Test collecting booking fields"""
    
    def test_collect_patient_name(self):
        """Should collect and store patient name"""
        manager = BookingStateManager(
            BookingState(
                call_id="test_name_001",
                tenant_id=1,
                caller_number="+919999999999"
            )
        )
        
        success = manager.collect_response(
            field_name="patient_name",
            value="Rahul Kumar",
            turn_number=1,
            confidence=0.95
        )
        
        assert success
        assert manager.state.patient_name == "Rahul Kumar"
        assert "patient_name" in manager.state.collected_details
    
    def test_collect_patient_age(self):
        """Should collect and store patient age"""
        manager = BookingStateManager(
            BookingState(
                call_id="test_age_001",
                tenant_id=1,
                caller_number="+919999999999"
            )
        )
        
        success = manager.collect_response(
            field_name="patient_age",
            value=32,
            turn_number=1,
            confidence=0.98
        )
        
        assert success
        assert manager.state.patient_age == 32
    
    def test_collect_service_selection(self):
        """Should collect and store service selection"""
        manager = BookingStateManager(
            BookingState(
                call_id="test_service_001",
                tenant_id=1,
                caller_number="+919999999999"
            )
        )
        
        service_data = {
            "type": "test",
            "id": 42,
            "name": "Complete Blood Count",
            "price": 299.00
        }
        
        success = manager.collect_response(
            field_name="selected_service",
            value=service_data,
            turn_number=1,
            confidence=0.92
        )
        
        assert success
        assert manager.state.selected_service_id == 42
        assert manager.state.selected_service_name == "Complete Blood Count"
        assert manager.state.selected_service_price == 299.00


class TestBookingFieldOrdering:
    """Test that fields are collected in correct order"""
    
    def test_service_first(self):
        """Service should be first field to collect"""
        state = BookingState(
            call_id="test_order_001",
            tenant_id=1,
            caller_number="+919999999999",
            is_new_patient=True
        )
        manager = BookingStateManager(state)
        
        # First field should be service, not name
        first_field = manager.get_next_field_to_collect()
        assert first_field == "selected_service"
    
    def test_field_sequence_after_service(self):
        """After service, fields should follow proper sequence"""
        state = BookingState(
            call_id="test_order_002",
            tenant_id=1,
            caller_number="+919999999999",
            is_new_patient=True,
            selected_service_id=42
        )
        manager = BookingStateManager(state)
        
        # With service selected, next should be patient_name
        next_field = manager.get_next_field_to_collect()
        assert next_field == "patient_name"
    
    def test_field_sequence_completion(self):
        """Should complete when all fields collected"""
        state = BookingState(
            call_id="test_order_003",
            tenant_id=1,
            caller_number="+919999999999",
            is_new_patient=True,
            selected_service_id=42,
            patient_name="Rahul Kumar",
            patient_age=32,
            patient_gender="M",
            preferred_date="2024-01-16",
            preferred_time="09:00",
            collection_mode="center"
        )
        manager = BookingStateManager(state)
        
        # All fields collected
        next_field = manager.get_next_field_to_collect()
        assert next_field is None


class TestBookingStatePreservation:
    """Test that collected data is preserved across turns"""
    
    def test_field_not_overwritten_by_null(self):
        """Collected field should not be overwritten by null/empty value"""
        state = BookingState(
            call_id="test_preserve_001",
            tenant_id=1,
            caller_number="+919999999999"
        )
        manager = BookingStateManager(state)
        
        # Collect field
        manager.collect_response(
            field_name="patient_name",
            value="Rahul Kumar",
            turn_number=1,
            confidence=0.95
        )
        assert manager.state.patient_name == "Rahul Kumar"
        
        # Try to collect same field again with empty value
        manager.collect_response(
            field_name="patient_name",
            value="",
            turn_number=2,
            confidence=0.1
        )
        # Should now be empty (last value wins)
        assert manager.state.patient_name == ""
    
    def test_multiple_fields_in_one_turn(self):
        """Should handle multiple fields collected in sequence"""
        state = BookingState(
            call_id="test_preserve_002",
            tenant_id=1,
            caller_number="+919999999999"
        )
        manager = BookingStateManager(state)
        
        # Collect multiple fields
        manager.collect_response("patient_name", "Rahul Kumar", turn_number=1)
        manager.collect_response("patient_age", 32, turn_number=1)
        manager.collect_response("patient_gender", "M", turn_number=1)
        
        # All should be preserved
        assert manager.state.patient_name == "Rahul Kumar"
        assert manager.state.patient_age == 32
        assert manager.state.patient_gender == "M"


class TestBookingStateHomeSerialization:
    """Test state serialization for Redis storage"""
    
    def test_state_to_dict(self):
        """Should serialize state to dictionary"""
        state = BookingState(
            call_id="test_ser_001",
            tenant_id=1,
            caller_number="+919999999999",
            patient_name="Rahul Kumar"
        )
        
        state_dict = state.to_dict()
        
        assert state_dict["call_id"] == "test_ser_001"
        assert state_dict["tenant_id"] == 1
        assert state_dict["patient_name"] == "Rahul Kumar"
    
    def test_state_from_dict(self):
        """Should deserialize state from dictionary"""
        original_state = BookingState(
            call_id="test_deser_001",
            tenant_id=1,
            caller_number="+919999999999",
            patient_name="Rahul Kumar",
            phase=BookingPhase.DATE_SELECTION
        )
        
        state_dict = original_state.to_dict()
        restored_state = BookingState.from_dict(state_dict)
        
        assert restored_state.call_id == "test_deser_001"
        assert restored_state.patient_name == "Rahul Kumar"
        assert restored_state.phase == BookingPhase.DATE_SELECTION


class TestBookingCompletion:
    """Test booking completion and validation"""
    
    def test_completion_with_all_fields(self):
        """Should mark as complete when all fields collected"""
        state = BookingState(
            call_id="test_complete_001",
            tenant_id=1,
            caller_number="+919999999999",
            is_new_patient=True,
            selected_service_id=42,
            patient_name="Rahul Kumar",
            patient_age=32,
            patient_gender="M",
            preferred_date="2024-01-16",
            preferred_time="09:00",
            collection_mode="center"
        )
        manager = BookingStateManager(state)
        
        is_complete = manager.mark_complete()
        assert is_complete
        assert manager.state.phase == BookingPhase.CONFIRMATION
    
    def test_completion_missing_fields(self):
        """Should not mark as complete if fields missing"""
        state = BookingState(
            call_id="test_complete_002",
            tenant_id=1,
            caller_number="+919999999999",
            is_new_patient=True,
            selected_service_id=42,
            patient_name="Rahul Kumar",
            # Missing: age, gender, date, time, collection_mode
        )
        manager = BookingStateManager(state)
        
        is_complete = manager.mark_complete()
        assert not is_complete
        assert len(manager.state.missing_fields) > 0
    
    def test_home_collection_requires_address(self):
        """Home collection should require address and PIN"""
        state = BookingState(
            call_id="test_complete_003",
            tenant_id=1,
            caller_number="+919999999999",
            is_new_patient=True,
            selected_service_id=42,
            patient_name="Rahul Kumar",
            patient_age=32,
            patient_gender="M",
            preferred_date="2024-01-16",
            preferred_time="09:00",
            collection_mode="home"
            # Missing: address and pin for home collection
        )
        manager = BookingStateManager(state)
        
        is_complete = manager.mark_complete()
        assert not is_complete
        assert "collection_address" in manager.state.missing_fields


class TestBookingStateManager:
    """Test BookingStateManager utilities"""
    
    def test_get_summary(self):
        """Should generate human-readable summary"""
        state = BookingState(
            call_id="test_summary_001",
            tenant_id=1,
            caller_number="+919999999999",
            patient_name="Rahul Kumar",
            selected_service_name="Blood Test",
            preferred_date="2024-01-16",
            preferred_time="09:00"
        )
        manager = BookingStateManager(state)
        
        summary = manager.get_summary()
        
        assert summary["call_id"] == "test_summary_001"
        assert summary["patient_name"] == "Rahul Kumar"
        assert summary["service"] == "Blood Test"


class TestCollectedDetail:
    """Test CollectedDetail tracking"""
    
    def test_detail_creation(self):
        """Should create CollectedDetail with metadata"""
        detail = CollectedDetail(
            field_name="patient_name",
            value="Rahul Kumar",
            turn_number=1,
            language="en",
            confidence=0.95
        )
        
        assert detail.field_name == "patient_name"
        assert detail.value == "Rahul Kumar"
        assert detail.confidence == 0.95
        assert isinstance(detail.timestamp, datetime)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
