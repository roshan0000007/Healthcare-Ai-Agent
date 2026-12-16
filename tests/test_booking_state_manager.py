"""
Unit Tests for BookingStateManager
Tests field collection, phase transitions, and state machine logic
"""

import pytest
from datetime import datetime, timedelta
from src.services.booking_state_manager import (
    BookingStateManager,
    BookingPhase,
    BookingState,
)


class TestBookingStateManagerInitialization:
    """Test BookingStateManager initialization and setup"""
    
    def test_initialize_new_booking_session(self):
        """Test creating a new booking session"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="en"
        )
        
        assert manager is not None
        assert manager.call_id == "test_call_123"
        assert manager.tenant_id == 1
        assert manager.caller_phone == "+919876543210"
        assert manager.language == "en"
        assert manager.state.phase == BookingPhase.PATIENT_REGISTRATION
        assert manager.state.patient_name is None
        assert manager.state.patient_age is None
        assert manager.state.patient_gender is None
        
    def test_initialize_hindi_language(self):
        """Test initialization with Hindi language"""
        manager = BookingStateManager.initialize(
            call_id="test_hi_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="hi"
        )
        
        assert manager.language == "hi"
        
    def test_initialize_bengali_language(self):
        """Test initialization with Bengali language"""
        manager = BookingStateManager.initialize(
            call_id="test_bn_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="bn"
        )
        
        assert manager.language == "bn"


class TestBookingStateFieldCollection:
    """Test field collection and validation logic"""
    
    def test_collect_patient_name(self):
        """Test collecting patient name field"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Should be on PATIENT_REGISTRATION phase, field patient_name
        success, field, value = manager.process_field("Rajesh Kumar")
        
        assert success is True
        assert field == "patient_name"
        assert value == "Rajesh Kumar"
        assert manager.state.patient_name == "Rajesh Kumar"
        
    def test_collect_patient_age(self):
        """Test collecting patient age field"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Set name first
        manager.process_field("Rajesh Kumar")
        
        # Now collect age
        success, field, value = manager.process_field("35")
        
        assert success is True
        assert field == "patient_age"
        assert value == 35
        assert manager.state.patient_age == 35
        
    def test_collect_patient_gender(self):
        """Test collecting patient gender field"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Set name and age
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        
        # Collect gender
        success, field, value = manager.process_field("Male")
        
        assert success is True
        assert field == "patient_gender"
        assert value == "M"
        assert manager.state.patient_gender == "M"
        
    def test_gender_normalization_female(self):
        """Test gender normalization for Female"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        success, field, value = manager.process_field("Female")
        
        assert value == "F"
        assert manager.state.patient_gender == "F"
        
    def test_gender_normalization_other(self):
        """Test gender normalization for Other"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        success, field, value = manager.process_field("Other")
        
        assert value == "O"
        assert manager.state.patient_gender == "O"
        
    def test_age_validation_valid_age(self):
        """Test age validation with valid age"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        
        # Test valid ages
        for age_str in ["18", "35", "65", "100"]:
            manager2 = BookingStateManager.initialize(
                call_id=f"test_{age_str}",
                tenant_id=1,
                caller_phone="+919876543210"
            )
            manager2.process_field("Test Name")
            success, field, value = manager2.process_field(age_str)
            
            assert success is True
            assert isinstance(value, int)
            assert value == int(age_str)
            
    def test_age_validation_invalid_age(self):
        """Test age validation with invalid age"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        
        # Test invalid ages
        for invalid_age in ["abc", "-5", "150", "0"]:
            manager2 = BookingStateManager.initialize(
                call_id=f"test_invalid_{invalid_age}",
                tenant_id=1,
                caller_phone="+919876543210"
            )
            manager2.process_field("Test Name")
            success, field, value = manager2.process_field(invalid_age)
            
            assert success is False
            assert field == "patient_age"


class TestBookingPhaseTransitions:
    """Test phase transitions in booking state machine"""
    
    def test_transition_patient_registration_to_service_selection(self):
        """Test phase transition after collecting all patient info"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Initial phase
        assert manager.state.phase == BookingPhase.PATIENT_REGISTRATION
        
        # Collect name
        manager.process_field("Rajesh Kumar")
        assert manager.state.phase == BookingPhase.PATIENT_REGISTRATION
        
        # Collect age
        manager.process_field("35")
        assert manager.state.phase == BookingPhase.PATIENT_REGISTRATION
        
        # Collect gender - should transition to SERVICE_SELECTION
        manager.process_field("Male")
        assert manager.state.phase == BookingPhase.SERVICE_SELECTION
        
    def test_transition_service_selection_to_date_selection(self):
        """Test phase transition after selecting service"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Complete patient registration
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        
        # Now in SERVICE_SELECTION phase
        assert manager.state.phase == BookingPhase.SERVICE_SELECTION
        
        # Select service
        manager.process_field("Blood Sugar Test")
        
        # Should transition to DATE_SELECTION
        assert manager.state.phase == BookingPhase.DATE_SELECTION
        
    def test_transition_date_selection_to_time_selection(self):
        """Test phase transition after selecting date"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Complete patient registration
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        manager.process_field("Blood Sugar Test")
        
        # Now in DATE_SELECTION phase
        assert manager.state.phase == BookingPhase.DATE_SELECTION
        
        # Select date
        manager.process_field("Tomorrow")
        
        # Should transition to TIME_SELECTION
        assert manager.state.phase == BookingPhase.TIME_SELECTION
        
    def test_transition_time_selection_to_mode_selection(self):
        """Test phase transition after selecting time"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Complete all previous steps
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        manager.process_field("Blood Sugar Test")
        manager.process_field("Tomorrow")
        
        # Now in TIME_SELECTION phase
        assert manager.state.phase == BookingPhase.TIME_SELECTION
        
        # Select time
        manager.process_field("10 AM")
        
        # Should transition to MODE_SELECTION
        assert manager.state.phase == BookingPhase.MODE_SELECTION
        
    def test_transition_mode_selection_to_confirmation(self):
        """Test phase transition after selecting collection mode"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Complete all previous steps
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        manager.process_field("Blood Sugar Test")
        manager.process_field("Tomorrow")
        manager.process_field("10 AM")
        
        # Now in MODE_SELECTION phase
        assert manager.state.phase == BookingPhase.MODE_SELECTION
        
        # Select mode
        manager.process_field("Center")
        
        # Should transition to CONFIRMATION
        assert manager.state.phase == BookingPhase.CONFIRMATION


class TestGetNextQuestion:
    """Test getting the next question for the user"""
    
    def test_next_question_patient_name(self):
        """Test next question when collecting patient name"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="en"
        )
        
        question = manager.get_next_question()
        
        assert question is not None
        assert "name" in question.lower()
        
    def test_next_question_patient_age(self):
        """Test next question when collecting patient age"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="en"
        )
        
        manager.process_field("Rajesh Kumar")
        question = manager.get_next_question()
        
        assert question is not None
        assert "age" in question.lower() or "how old" in question.lower()
        
    def test_next_question_patient_gender(self):
        """Test next question when collecting patient gender"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="en"
        )
        
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        question = manager.get_next_question()
        
        assert question is not None
        assert "gender" in question.lower() or "male" in question.lower()
        
    def test_next_question_service_selection(self):
        """Test next question when selecting service"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210",
            language="en"
        )
        
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        question = manager.get_next_question()
        
        assert question is not None
        assert "test" in question.lower() or "service" in question.lower()


class TestStatePersistence:
    """Test state serialization and deserialization"""
    
    def test_serialize_state_to_dict(self):
        """Test converting state to dictionary"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        
        state_dict = manager.state.to_dict()
        
        assert state_dict is not None
        assert state_dict["patient_name"] == "Rajesh Kumar"
        assert state_dict["patient_age"] == 35
        assert state_dict["patient_gender"] == "M"
        assert state_dict["phase"] == BookingPhase.SERVICE_SELECTION.value
        
    def test_serialize_complete_booking(self):
        """Test serializing complete booking state"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        # Complete all fields
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        manager.process_field("Blood Sugar Test")
        manager.process_field("Tomorrow")
        manager.process_field("10 AM")
        manager.process_field("Center")
        
        state_dict = manager.state.to_dict()
        
        assert state_dict["patient_name"] == "Rajesh Kumar"
        assert state_dict["patient_age"] == 35
        assert state_dict["selected_service"] == "Blood Sugar Test"
        assert state_dict["preferred_time"] == "10 AM"
        assert state_dict["collection_mode"] == "Center"


class TestMultilingualSupport:
    """Test multilingual field collection"""
    
    def test_hindi_booking_flow(self):
        """Test booking flow in Hindi"""
        manager = BookingStateManager.initialize(
            call_id="test_hi_call",
            tenant_id=1,
            caller_phone="+919876543210",
            language="hi"
        )
        
        # Collect name in Hindi
        success, field, value = manager.process_field("राजेश कुमार")
        assert success is True
        assert manager.state.patient_name == "राजेश कुमार"
        
        # Collect age
        success, field, value = manager.process_field("35")
        assert success is True
        assert manager.state.patient_age == 35
        
    def test_bengali_booking_flow(self):
        """Test booking flow in Bengali"""
        manager = BookingStateManager.initialize(
            call_id="test_bn_call",
            tenant_id=1,
            caller_phone="+919876543210",
            language="bn"
        )
        
        # Collect name in Bengali
        success, field, value = manager.process_field("রাজেশ কুমার")
        assert success is True
        assert manager.state.patient_name == "রাজেশ কুমার"


class TestErrorHandling:
    """Test error handling and edge cases"""
    
    def test_empty_input_handling(self):
        """Test handling of empty input"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        success, field, value = manager.process_field("")
        assert success is False
        
    def test_whitespace_only_input(self):
        """Test handling of whitespace-only input"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        success, field, value = manager.process_field("   ")
        assert success is False
        
    def test_very_long_name_handling(self):
        """Test handling of very long names"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        long_name = "A" * 500  # Very long name
        success, field, value = manager.process_field(long_name)
        
        # Should truncate or handle gracefully
        assert success is True
        assert len(value) <= 255  # DB field limit


class TestCurrentFieldTracking:
    """Test tracking current field being collected"""
    
    def test_current_field_name_phase(self):
        """Test current field when in name collection phase"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        current_field = manager.get_current_field()
        assert current_field == "patient_name"
        
    def test_current_field_age_phase(self):
        """Test current field when in age collection phase"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        current_field = manager.get_current_field()
        assert current_field == "patient_age"
        
    def test_current_field_service_phase(self):
        """Test current field when in service selection phase"""
        manager = BookingStateManager.initialize(
            call_id="test_call_123",
            tenant_id=1,
            caller_phone="+919876543210"
        )
        
        manager.process_field("Rajesh Kumar")
        manager.process_field("35")
        manager.process_field("Male")
        current_field = manager.get_current_field()
        assert current_field == "selected_service"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
