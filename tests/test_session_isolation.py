"""
Test Suite: Session Isolation & Concurrent Calls

Verifies that multiple simultaneous calls:
- Maintain independent state
- Don't interfere with each other's audio
- Keep conversation history separate
- Preserve booking details correctly
- End cleanly without affecting other calls
"""

import pytest
import asyncio
from datetime import datetime
from typing import List

# Import from project
import sys
sys.path.insert(0, '/d:/Apollo Healthcare')

from src.models.call_session import (
    CallSession, CallState, BookingStatus, BookingState,
    create_call_session, get_call_session, delete_call_session, get_active_session_count
)


class TestSessionIsolation:
    """Test per-call session isolation"""
    
    def test_session_creation_isolated(self):
        """Test that each session has independent state"""
        # Create two sessions
        session1 = create_call_session(
            call_id="call_001",
            tenant_id=1,
            caller_number="9876543210",
            dnid="7971100726"
        )
        
        session2 = create_call_session(
            call_id="call_002",
            tenant_id=1,
            caller_number="9876543211",
            dnid="7971100726"
        )
        
        # Verify they're different objects
        assert session1.call_id == "call_001"
        assert session2.call_id == "call_002"
        assert session1 is not session2
        
        # Verify retrieval
        assert get_call_session("call_001") is session1
        assert get_call_session("call_002") is session2
    
    def test_state_independence(self):
        """Test that state changes in one session don't affect another"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Set different states
        asyncio.run(session1.set_state(CallState.GREETING))
        asyncio.run(session2.set_state(CallState.LISTENING))
        
        # Verify states are independent
        assert session1.state == CallState.GREETING
        assert session2.state == CallState.LISTENING
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    def test_utterance_buffer_independence(self):
        """Test that utterance buffers don't mix between sessions"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Add frames to different sessions
        asyncio.run(session1.add_utterance_frame(b"audio_session1_frame1"))
        asyncio.run(session2.add_utterance_frame(b"audio_session2_frame1"))
        asyncio.run(session1.add_utterance_frame(b"audio_session1_frame2"))
        
        # Get audio from each session
        audio1 = asyncio.run(session1.get_current_utterance())
        audio2 = asyncio.run(session2.get_current_utterance())
        
        # Verify they're different
        assert audio1 == b"audio_session1_frame1audio_session1_frame2"
        assert audio2 == b"audio_session2_frame1"
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    def test_conversation_history_independence(self):
        """Test that conversation histories don't mix"""
        from src.models.call_session import ConversationTurn
        
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Add turns to different sessions
        turn1_1 = ConversationTurn(
            turn_number=1,
            caller_text="Hello from session 1",
            caller_language="en",
            stt_confidence=0.95,
            ai_response="Response in session 1",
            ai_language="en"
        )
        
        turn2_1 = ConversationTurn(
            turn_number=1,
            caller_text="Hello from session 2",
            caller_language="en",
            stt_confidence=0.92,
            ai_response="Response in session 2",
            ai_language="en"
        )
        
        session1.add_turn(turn1_1)
        session2.add_turn(turn2_1)
        
        # Verify turns are separate
        assert len(session1.turns) == 1
        assert len(session2.turns) == 1
        assert session1.turns[0].caller_text == "Hello from session 1"
        assert session2.turns[0].caller_text == "Hello from session 2"
        assert session1.turn_count == 1
        assert session2.turn_count == 1
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    def test_booking_state_independence(self):
        """Test that booking states don't mix between sessions"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Set different booking details
        session1.booking_state.patient_name = "Patient 1"
        session1.booking_state.phone_number = "9876543210"
        session1.booking_state.tests = ["CBC", "TSH"]
        
        session2.booking_state.patient_name = "Patient 2"
        session2.booking_state.phone_number = "9876543211"
        session2.booking_state.tests = ["LIPID"]
        
        # Verify they're separate
        assert session1.booking_state.patient_name == "Patient 1"
        assert session2.booking_state.patient_name == "Patient 2"
        assert session1.booking_state.tests == ["CBC", "TSH"]
        assert session2.booking_state.tests == ["LIPID"]
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    def test_language_locked_independence(self):
        """Test that language_locked setting is independent"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Set different languages
        session1.language_locked = "en"
        session2.language_locked = "hi"
        
        # Verify independence
        assert session1.language_locked == "en"
        assert session2.language_locked == "hi"
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    def test_session_cleanup_isolation(self):
        """Test that deleting one session doesn't affect another"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Verify both exist
        assert get_active_session_count() == 2
        
        # Delete session1
        delete_call_session("call_001")
        
        # Verify session2 still exists
        assert get_session("call_001") is None
        assert get_call_session("call_002") is not None
        assert get_active_session_count() == 1
        
        # Cleanup
        delete_call_session("call_002")


class TestConcurrentCalls:
    """Test concurrent call handling"""
    
    @pytest.mark.asyncio
    async def test_concurrent_utterance_processing(self):
        """Test concurrent utterance processing doesn't interfere"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Simulate concurrent audio input
        async def add_frames_to_session(session, frames):
            for frame in frames:
                await session.add_utterance_frame(frame)
        
        # Run concurrently
        await asyncio.gather(
            add_frames_to_session(session1, [b"audio1_1", b"audio1_2", b"audio1_3"]),
            add_frames_to_session(session2, [b"audio2_1", b"audio2_2"])
        )
        
        # Verify frames didn't mix
        audio1 = await session1.get_current_utterance()
        audio2 = await session2.get_current_utterance()
        
        assert audio1 == b"audio1_1audio1_2audio1_3"
        assert audio2 == b"audio2_1audio2_2"
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    @pytest.mark.asyncio
    async def test_concurrent_state_transitions(self):
        """Test concurrent state transitions don't interfere"""
        sessions = [
            create_call_session(f"call_{i:03d}", 1, f"987654321{i}", "7971100726")
            for i in range(5)
        ]
        
        # Simulate state transitions for all sessions concurrently
        async def transition_states(session, state_sequence):
            for state in state_sequence:
                await session.set_state(state)
                await asyncio.sleep(0.01)  # Small delay
        
        states_per_session = [
            [CallState.GREETING, CallState.LISTENING, CallState.PROCESSING_STT],
            [CallState.LISTENING, CallState.PROCESSING_STT, CallState.PROCESSING_LLM],
            [CallState.PROCESSING_STT, CallState.PROCESSING_TTS, CallState.SPEAKING],
            [CallState.LISTENING, CallState.BOOKING, CallState.FINALIZING],
            [CallState.GREETING, CallState.LISTENING, CallState.ENDED],
        ]
        
        # Run transitions concurrently
        await asyncio.gather(*[
            transition_states(sessions[i], states_per_session[i])
            for i in range(5)
        ])
        
        # Verify final states are what we expect
        assert sessions[0].state == CallState.PROCESSING_STT
        assert sessions[1].state == CallState.PROCESSING_LLM
        assert sessions[2].state == CallState.SPEAKING
        assert sessions[3].state == CallState.FINALIZING
        assert sessions[4].state == CallState.ENDED
        
        # Cleanup
        for session in sessions:
            delete_call_session(session.call_id)
    
    @pytest.mark.asyncio
    async def test_concurrent_turn_recording(self):
        """Test recording turns concurrently doesn't cause data loss"""
        from src.models.call_session import ConversationTurn
        
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        async def record_turns(session, num_turns):
            for i in range(num_turns):
                turn = ConversationTurn(
                    turn_number=i+1,
                    caller_text=f"Query {i+1}",
                    caller_language="en",
                    stt_confidence=0.9,
                    ai_response=f"Response {i+1}",
                    ai_language="en"
                )
                session.add_turn(turn)
                await asyncio.sleep(0.01)
        
        # Record turns concurrently
        await asyncio.gather(
            record_turns(session1, 3),
            record_turns(session2, 5)
        )
        
        # Verify turn counts
        assert session1.turn_count == 3
        assert session2.turn_count == 5
        assert len(session1.turns) == 3
        assert len(session2.turns) == 5
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")
    
    @pytest.mark.asyncio
    async def test_concurrent_utterance_clearance(self):
        """Test clearing utterances concurrently"""
        session1 = create_call_session("call_001", 1, "9876543210", "7971100726")
        session2 = create_call_session("call_002", 1, "9876543211", "7971100726")
        
        # Add frames
        await session1.add_utterance_frame(b"audio1")
        await session2.add_utterance_frame(b"audio2")
        
        # Clear concurrently
        await asyncio.gather(
            session1.clear_current_utterance(),
            session2.clear_current_utterance()
        )
        
        # Verify both are cleared
        audio1 = await session1.get_current_utterance()
        audio2 = await session2.get_current_utterance()
        
        assert audio1 is None
        assert audio2 is None
        
        # Cleanup
        delete_call_session("call_001")
        delete_call_session("call_002")


class TestSessionMetrics:
    """Test session performance metrics"""
    
    def test_metrics_accumulation(self):
        """Test that metrics accumulate correctly"""
        session = create_call_session("call_001", 1, "9876543210", "7971100726")
        
        # Simulate RTP frames
        asyncio.run(session.add_utterance_frame(b"audio" * 160))  # 800 bytes
        asyncio.run(session.add_utterance_frame(b"audio" * 160))
        asyncio.run(session.add_utterance_frame(b"audio" * 160))
        
        # Verify metrics
        assert session.rtp_frames_received == 3
        assert session.rtp_bytes_received == 2400
        
        # Simulate STT calls
        session.stt_calls_made = 3
        session.stt_avg_duration_ms = 500
        
        # Simulate TTS calls
        session.tts_calls_made = 2
        session.tts_avg_duration_ms = 1000
        
        # Simulate LLM calls
        session.llm_calls_made = 2
        session.llm_avg_duration_ms = 2000
        
        # Verify metrics persist
        assert session.stt_calls_made == 3
        assert session.stt_avg_duration_ms == 500
        assert session.tts_calls_made == 2
        assert session.llm_calls_made == 2
        
        # Cleanup
        delete_call_session("call_001")


if __name__ == "__main__":
    # Run tests
    pytest.main([__file__, "-v"])
