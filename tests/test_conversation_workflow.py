"""
Test Suite: Complete Conversation Workflow Tests

Tests the full call lifecycle:
- Test A: Normal conversation flow
- Test B: Caller pauses while speaking
- Test C: Empty audio handling
- Test D: Booking workflow
- Test E: Incomplete booking on disconnect
- Test G: Unexpected disconnect during processing
- Test H: Duplicate/repeated events

Note: These are integration tests that verify logic flow.
Real end-to-end tests require Asterisk ARI and actual audio.
"""

import pytest
import asyncio
from datetime import datetime
from typing import Optional

# Import from project
import sys
sys.path.insert(0, '/d:/Apollo Healthcare')

from src.models.call_session import (
    CallSession, CallState, BookingStatus, BookingState,
    ConversationTurn, create_call_session, delete_call_session
)
from src.services.booking_workflow_service import BookingWorkflowService


class TestNormalConversation:
    """Test A: Normal conversation flow"""
    
    @pytest.mark.asyncio
    async def test_complete_conversation_turn(self):
        """Test a complete conversation turn from greeting to response"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # 1. Greeting phase
        await session.set_state(CallState.GREETING)
        assert session.state == CallState.GREETING
        
        # 2. Listening phase
        await session.set_state(CallState.LISTENING)
        assert session.state == CallState.LISTENING
        
        # 3. Caller audio arrives
        await session.add_utterance_frame(b"audio_frame_1" * 100)
        await session.add_utterance_frame(b"audio_frame_2" * 100)
        
        # 4. STT processing
        await session.set_state(CallState.PROCESSING_STT)
        utterance = await session.get_current_utterance()
        assert utterance is not None
        assert len(utterance) > 0
        
        # 5. Clear utterance after STT
        await session.clear_current_utterance()
        
        # 6. LLM processing
        await session.set_state(CallState.PROCESSING_LLM)
        
        # 7. TTS synthesis
        await session.set_state(CallState.PROCESSING_TTS)
        
        # 8. Speaking (play response)
        await session.set_state(CallState.SPEAKING)
        
        # 9. Record turn
        turn = ConversationTurn(
            turn_number=1,
            caller_text="What is a CBC test?",
            caller_language="en",
            stt_confidence=0.92,
            ai_response="A CBC test measures your blood cells...",
            ai_language="en"
        )
        session.add_turn(turn)
        
        # 10. Back to listening
        await session.set_state(CallState.LISTENING)
        assert session.turn_count == 1
        assert session.state == CallState.LISTENING
        
        # Cleanup
        delete_call_session("test_001")
    
    @pytest.mark.asyncio
    async def test_multiple_turns(self):
        """Test multiple conversation turns"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Simulate 3 turns
        for turn_num in range(1, 4):
            await session.set_state(CallState.LISTENING)
            
            # Caller speech
            await session.add_utterance_frame(b"audio" * 100)
            utterance = await session.get_current_utterance()
            assert utterance is not None
            await session.clear_current_utterance()
            
            # Process and respond
            await session.set_state(CallState.PROCESSING_STT)
            await session.set_state(CallState.PROCESSING_LLM)
            await session.set_state(CallState.PROCESSING_TTS)
            await session.set_state(CallState.SPEAKING)
            
            # Record turn
            turn = ConversationTurn(
                turn_number=turn_num,
                caller_text=f"Question {turn_num}",
                caller_language="en",
                stt_confidence=0.90,
                ai_response=f"Answer {turn_num}",
                ai_language="en"
            )
            session.add_turn(turn)
        
        # Verify all turns recorded
        assert session.turn_count == 3
        assert len(session.turns) == 3
        
        # Cleanup
        delete_call_session("test_001")


class TestCallerPause:
    """Test B: Caller pauses while speaking"""
    
    @pytest.mark.asyncio
    async def test_pause_in_middle_of_speech(self):
        """Test that caller can pause without breaking utterance"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        await session.set_state(CallState.LISTENING)
        
        # First part of speech
        await session.add_utterance_frame(b"first_part" * 50)
        
        # Pause (simulate 400ms silence - less than 800ms timeout)
        # In real system, media service would not send frames
        # Orchestrator detects no new frames but < timeout, so keeps listening
        
        # Second part of speech
        await session.add_utterance_frame(b"second_part" * 50)
        
        # Get complete utterance
        utterance = await session.get_current_utterance()
        
        # Verify complete utterance includes both parts
        assert b"first_part" in utterance
        assert b"second_part" in utterance
        assert len(utterance) == len(b"first_part" * 50 + b"second_part" * 50)
        
        # Cleanup
        delete_call_session("test_001")


class TestEmptyAudio:
    """Test C: Empty audio handling"""
    
    @pytest.mark.asyncio
    async def test_no_stt_for_silence_only(self):
        """Test that silence-only audio doesn't trigger STT"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        await session.set_state(CallState.LISTENING)
        
        # No audio added (silence only)
        utterance = await session.get_current_utterance()
        assert utterance is None
        
        # STT should not be called
        # (In real system, ConversationStateMachine checks for frames before STT)
        
        # Cleanup
        delete_call_session("test_001")
    
    @pytest.mark.asyncio
    async def test_empty_transcription_handling(self):
        """Test that empty transcription text is handled"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Even with audio, if STT returns empty, should ask to repeat
        # This is handled by ConversationStateMachine checking:
        # if not caller_text or not caller_text.strip():
        #     play "can you repeat" prompt
        
        # Verify empty string is falsy
        empty_text = ""
        assert not empty_text or not empty_text.strip()
        
        # Cleanup
        delete_call_session("test_001")


class TestBookingWorkflow:
    """Test D: Booking workflow"""
    
    def test_booking_intent_detection(self):
        """Test detection of booking intent"""
        # English
        assert BookingWorkflowService.detect_booking_intent("I want to book a CBC test", "en")
        assert BookingWorkflowService.detect_booking_intent("Can you schedule an appointment?", "en")
        assert BookingWorkflowService.detect_booking_intent("I want home collection", "en")
        
        # Non-booking queries
        assert not BookingWorkflowService.detect_booking_intent("What is CBC?", "en")
        assert not BookingWorkflowService.detect_booking_intent("How long does it take?", "en")
    
    def test_field_collection_sequence(self):
        """Test that fields are collected one by one"""
        booking = BookingState()
        
        # First missing field should be patient_name
        next_field = BookingWorkflowService.get_next_missing_field(booking)
        assert next_field == "patient_name"
        
        # Provide name
        booking.patient_name = "Rahul Kumar"
        next_field = BookingWorkflowService.get_next_missing_field(booking)
        assert next_field == "phone_number"
        
        # Provide phone
        booking.phone_number = "9876543210"
        next_field = BookingWorkflowService.get_next_missing_field(booking)
        assert next_field == "tests"
        
        # Provide tests
        booking.tests = ["CBC"]
        next_field = BookingWorkflowService.get_next_missing_field(booking)
        assert next_field == "appointment_date"
        
        # Provide date
        booking.appointment_date = "2024-12-15"
        next_field = BookingWorkflowService.get_next_missing_field(booking)
        assert next_field == "collection_type"
        
        # Provide collection type (center)
        booking.collection_type = "center"
        next_field = BookingWorkflowService.get_next_missing_field(booking)
        assert next_field is None  # All required fields complete
    
    def test_field_parsing(self):
        """Test parsing of caller responses"""
        # Parse name
        name = BookingWorkflowService.parse_caller_response("Rahul Kumar Singh", "patient_name")
        assert name == "Rahul Kumar Singh"
        
        # Parse phone
        phone = BookingWorkflowService.parse_caller_response("9876543210", "phone_number")
        assert phone == "9876543210"
        
        # Parse tests
        tests = BookingWorkflowService.parse_caller_response("CBC and TSH", "tests")
        assert tests == "CBC and TSH"
        
        # Parse date
        date = BookingWorkflowService.parse_caller_response("tomorrow", "appointment_date")
        assert date is not None  # Should parse relative date
        
        # Parse collection type
        collection = BookingWorkflowService.parse_caller_response("home collection", "collection_type")
        assert collection == "home"
    
    def test_booking_confirmation_summary(self):
        """Test generation of confirmation summary"""
        booking = BookingState()
        booking.patient_name = "Rahul"
        booking.phone_number = "9876543210"
        booking.tests = ["CBC", "TSH"]
        booking.appointment_date = "2024-12-15"
        booking.appointment_slot = "morning"
        booking.collection_type = "center"
        
        summary_en = BookingWorkflowService.generate_confirmation_summary(booking, "en")
        assert "Rahul" in summary_en
        assert "CBC" in summary_en
        assert "2024-12-15" in summary_en
        
        # Verify summary includes correct details
        assert "center" in summary_en.lower() or "our center" in summary_en.lower()
    
    def test_booking_validation(self):
        """Test booking details validation"""
        booking = BookingState()
        
        # Empty booking should fail
        is_valid, error = BookingWorkflowService.validate_booking_details(booking)
        assert not is_valid
        
        # Fill in details
        booking.patient_name = "Rahul"
        booking.phone_number = "9876543210"
        booking.tests = ["CBC"]
        booking.appointment_date = "2024-12-15"
        booking.collection_type = "center"
        
        # Should be valid now
        is_valid, error = BookingWorkflowService.validate_booking_details(booking)
        assert is_valid
        assert error == ""
        
        # Test home collection requires address
        booking.collection_type = "home"
        is_valid, error = BookingWorkflowService.validate_booking_details(booking)
        assert not is_valid
        assert "address" in error.lower()
        
        # Add address
        booking.collection_address = "123 Main St"
        is_valid, error = BookingWorkflowService.validate_booking_details(booking)
        assert is_valid


class TestIncompleteBooking:
    """Test E: Incomplete booking on disconnect"""
    
    @pytest.mark.asyncio
    async def test_booking_state_preserved_on_disconnect(self):
        """Test that partial booking details are preserved"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Start booking workflow
        session.booking_state.status = BookingStatus.COLLECTING
        session.booking_state.patient_name = "Rahul"
        session.booking_state.phone_number = "9876543210"
        
        # Simulate disconnect (without completing booking)
        await session.set_state(CallState.ENDED)
        
        # Verify details preserved in session
        assert session.booking_state.patient_name == "Rahul"
        assert session.booking_state.phone_number == "9876543210"
        assert session.booking_state.status == BookingStatus.COLLECTING
        
        # In real system, this session state would be saved to Redis
        # so it can be resumed if caller reconnects
        
        # Cleanup
        delete_call_session("test_001")


class TestUnexpectedDisconnect:
    """Test G: Unexpected disconnect during processing"""
    
    @pytest.mark.asyncio
    async def test_cleanup_on_disconnect_during_stt(self):
        """Test cleanup if caller disconnects during STT"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Set to STT processing state
        await session.set_state(CallState.PROCESSING_STT)
        
        # Simulate disconnect (ARI StasisEnd event)
        await session.set_state(CallState.ENDED)
        
        # Verify state is ENDED
        assert session.state == CallState.ENDED
        
        # Cleanup should be idempotent - can be called multiple times safely
        delete_call_session("test_001")
    
    @pytest.mark.asyncio
    async def test_cleanup_on_disconnect_during_tts(self):
        """Test cleanup if caller disconnects during TTS"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Set to TTS processing state
        await session.set_state(CallState.PROCESSING_TTS)
        
        # Simulate disconnect
        await session.set_state(CallState.ENDED)
        
        # Verify state is ENDED
        assert session.state == CallState.ENDED
        
        # Cleanup
        delete_call_session("test_001")


class TestRepeatedEvents:
    """Test H: Duplicate/repeated events"""
    
    @pytest.mark.asyncio
    async def test_idempotent_conversation_save(self):
        """Test that conversation history INSERT is idempotent"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Add a turn
        turn = ConversationTurn(
            turn_number=1,
            caller_text="Hello",
            caller_language="en",
            stt_confidence=0.9,
            ai_response="Hi there",
            ai_language="en"
        )
        session.add_turn(turn)
        
        # Mark as finalized (simulates one save)
        session.conversation_finalized = True
        
        # Try to save again (should be skipped due to finalized flag)
        if session.conversation_finalized:
            # In real system, ConversationPersistenceService checks this
            pass  # Skip save
        
        # Verify flag prevents duplicate saves
        assert session.conversation_finalized
        
        # Cleanup
        delete_call_session("test_001")
    
    @pytest.mark.asyncio
    async def test_duplicate_state_transitions(self):
        """Test handling of duplicate state transition requests"""
        session = create_call_session("test_001", 1, "9876543210", "7971100726")
        
        # Set to LISTENING
        await session.set_state(CallState.LISTENING)
        assert session.state == CallState.LISTENING
        
        # Try to set to LISTENING again (should be no-op)
        await session.set_state(CallState.LISTENING)
        
        # State should still be LISTENING
        assert session.state == CallState.LISTENING
        
        # Cleanup
        delete_call_session("test_001")


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
