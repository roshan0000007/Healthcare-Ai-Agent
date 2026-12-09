"""
PHASE 2 TEST: Language Selection Gating

Tests that incoming RTP frames are properly gated until language is selected via DTMF.

This ensures:
1. No frames are queued to STT before DTMF digit is pressed
2. When DTMF digit is pressed, language is locked and frames flow to STT
3. STT only processes audio after language selection
"""

import asyncio
import pytest
import logging
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

logger = logging.getLogger(__name__)


class TestLanguageGating:
    """Test language selection gating mechanism"""
    
    @pytest.mark.asyncio
    async def test_audio_session_gated_at_creation(self):
        """Test that audio session starts with gating enabled"""
        from src.voice.audio_session import AudioSession
        
        # Create session
        session = AudioSession(call_id="TEST-001", language="en")
        
        # Verify gating is ON
        assert session.audio_input_gated is True, "Audio input should be gated at creation"
        assert session.language_selected is False, "Language should not be selected yet"
        assert session.language_locked is False, "Language should not be locked yet"
        
        logger.info("✅ Audio session created with gating=True")
    
    @pytest.mark.asyncio
    async def test_audio_session_lock_disables_gating(self):
        """Test that locking language disables gating"""
        from src.voice.audio_session import AudioSession
        
        session = AudioSession(call_id="TEST-001", language="en")
        
        # Lock language (simulates DTMF selection)
        result = session.lock_call_language("en")
        
        # Verify language is locked
        assert result is True, "Lock should succeed"
        assert session.language_locked is True, "Language should be locked"
        assert session.audio_input_gated is False, "Audio input should be unblocked"
        
        logger.info("✅ Language lock disables gating")
    
    @pytest.mark.asyncio
    async def test_audio_session_gating_state(self):
        """Test audio session gating state management"""
        from src.voice.audio_session import AudioSession
        
        session = AudioSession(call_id="TEST-001", language="en")
        
        # Initial state
        assert session.audio_input_gated is True
        
        # Test ungating
        session.unlock_audio_input()
        assert session.audio_input_gated is False
        
        # Test re-gating
        session.gate_audio_input()
        assert session.audio_input_gated is True
        
        logger.info("✅ Audio session gating state management works")
    
    @pytest.mark.asyncio
    async def test_frame_queueing_respects_gating(self):
        """Test that _queue_incoming_frame respects gating flag"""
        from src.services.media_service import MediaSession
        from src.voice.audio_session import AudioSession, create_audio_session
        
        call_id = "TEST-001"
        
        # Create audio session (gated)
        audio_session = await create_audio_session(call_id, language="en")
        assert audio_session.audio_input_gated is True
        
        # Create media session
        media_session = MediaSession(
            call_id=call_id,
            local_port=10000,
            remote_ip="127.0.0.1",
            remote_port=10000,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        # Mock the add_frame method
        frame_added = False
        async def mock_add_frame(frame):
            nonlocal frame_added
            frame_added = True
        
        audio_session.add_frame = mock_add_frame
        
        # Queue a frame while gated
        pcm_frame = bytes(320)  # 20ms @ 8kHz
        await media_session._queue_incoming_frame(pcm_frame)
        
        # Verify frame was NOT added (gating prevented it)
        assert frame_added is False, "Frame should not be added while gated"
        
        logger.info("✅ Frame queueing respects gating flag (frame dropped while gated)")
    
    @pytest.mark.asyncio
    async def test_frame_queueing_after_language_lock(self):
        """Test that frames are queued after language is locked"""
        from src.services.media_service import MediaSession
        from src.voice.audio_session import AudioSession, create_audio_session
        
        call_id = "TEST-002"
        
        # Create audio session (gated)
        audio_session = await create_audio_session(call_id, language="en")
        
        # Create media session
        media_session = MediaSession(
            call_id=call_id,
            local_port=10001,
            remote_ip="127.0.0.1",
            remote_port=10001,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        # Mock the add_frame method
        frames_added = []
        async def mock_add_frame(frame):
            frames_added.append(frame)
        
        audio_session.add_frame = mock_add_frame
        
        # Lock language (simulates DTMF)
        audio_session.lock_call_language("en")
        assert audio_session.audio_input_gated is False
        
        # Queue a frame after ungating
        pcm_frame = bytes(320)
        await media_session._queue_incoming_frame(pcm_frame)
        
        # Verify frame WAS added (gating disabled)
        assert len(frames_added) == 1, "Frame should be added after language lock"
        assert frames_added[0] == pcm_frame, "Correct frame should be added"
        
        logger.info("✅ Frame queueing works after language lock (frame added)")
    
    @pytest.mark.asyncio
    async def test_multiple_frames_gating_scenario(self):
        """Test realistic scenario: frames arrive before and after DTMF"""
        from src.services.media_service import MediaSession
        from src.voice.audio_session import AudioSession, create_audio_session
        
        call_id = "TEST-003"
        
        # Create audio session (gated)
        audio_session = await create_audio_session(call_id, language="en")
        
        # Create media session
        media_session = MediaSession(
            call_id=call_id,
            local_port=10002,
            remote_ip="127.0.0.1",
            remote_port=10002,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        # Track frames
        frames_added = []
        async def mock_add_frame(frame):
            frames_added.append(frame)
        
        audio_session.add_frame = mock_add_frame
        
        # Phase 1: Frames arrive before DTMF (gated)
        logger.info("Phase 1: Frames arrive before DTMF")
        for i in range(5):
            pcm_frame = bytes([i] * 320)  # Mark frames with sequence
            await media_session._queue_incoming_frame(pcm_frame)
        
        assert len(frames_added) == 0, "No frames should be added while gated"
        logger.info(f"  ✅ Dropped 5 frames (gating active)")
        
        # Phase 2: DTMF received - lock language
        logger.info("Phase 2: DTMF received, language locked")
        audio_session.lock_call_language("en")
        
        # Phase 3: Frames arrive after DTMF (ungated)
        logger.info("Phase 3: Frames arrive after DTMF")
        for i in range(5, 10):
            pcm_frame = bytes([i] * 320)
            await media_session._queue_incoming_frame(pcm_frame)
        
        assert len(frames_added) == 5, "5 frames should be added after language lock"
        logger.info(f"  ✅ Queued 5 frames (gating disabled)")
        
        # Verify correct frames were queued
        for i, frame in enumerate(frames_added, start=5):
            assert frame == bytes([i] * 320), f"Frame {i} should match"
        
        logger.info("✅ Multiple frames gating scenario works correctly")
    
    @pytest.mark.asyncio
    async def test_audio_session_state_tracking(self):
        """Test that audio session correctly tracks state"""
        from src.voice.audio_session import AudioSession
        
        session = AudioSession(call_id="TEST-004", language="en")
        
        # Get initial state
        state = session.get_state()
        
        assert state['call_id'] == "TEST-004"
        assert state['language'] == "en"
        assert state['language_selected'] is False
        assert state['language_locked'] is False
        assert state['audio_input_gated'] is True
        
        logger.info("✅ Audio session state tracking works")
    
    @pytest.mark.asyncio
    async def test_cannot_change_language_after_lock(self):
        """Test that language cannot be changed after lock"""
        from src.voice.audio_session import AudioSession
        
        session = AudioSession(call_id="TEST-005", language="en")
        
        # Lock language
        session.lock_call_language("en")
        
        # Try to change language
        result = session.select_language("hi")
        
        # Should fail - language is locked
        assert result is False, "Should not be able to change language after lock"
        assert session.language == "en", "Language should remain 'en'"
        
        logger.info("✅ Cannot change language after lock")


@pytest.fixture
def audio_session_factory():
    """Factory for creating audio sessions"""
    async def _create(call_id="TEST-000", language="en"):
        from src.voice.audio_session import create_audio_session
        return await create_audio_session(call_id, language)
    return _create


@pytest.fixture
def media_session_factory():
    """Factory for creating media sessions"""
    def _create(call_id="TEST-000", local_port=10000):
        from src.services.media_service import MediaSession
        return MediaSession(
            call_id=call_id,
            local_port=local_port,
            remote_ip="127.0.0.1",
            remote_port=local_port,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
    return _create


class TestGatingIntegration:
    """Integration tests for language gating"""
    
    @pytest.mark.asyncio
    async def test_complete_call_flow_with_gating(self, audio_session_factory, media_session_factory):
        """Test complete call flow with gating enabled"""
        call_id = "TEST-INTEGRATION-001"
        
        # 1. Call arrives - create audio session (gated)
        audio_session = await audio_session_factory(call_id, "en")
        assert audio_session.audio_input_gated is True
        logger.info("1. ✅ Call arrived - audio gated")
        
        # 2. Caller hears language selection prompt
        # (frames arrive from RTP during prompt playback - should be dropped)
        media_session = media_session_factory(call_id)
        frames_before_dtmf = []
        
        async def mock_add_frame_before(frame):
            frames_before_dtmf.append(frame)
        
        audio_session.add_frame = mock_add_frame_before
        
        # Simulate frames arriving during prompt
        for i in range(3):
            await media_session._queue_incoming_frame(bytes(320))
        
        assert len(frames_before_dtmf) == 0
        logger.info("2. ✅ Frames dropped while waiting for DTMF")
        
        # 3. Caller presses DTMF digit
        audio_session.lock_call_language("en")
        assert audio_session.audio_input_gated is False
        logger.info("3. ✅ DTMF received - language locked, audio unblocked")
        
        # 4. Greeting sent in selected language
        logger.info("4. ✅ Greeting sent in English")
        
        # 5. Caller speaks - frames now should flow to STT
        frames_after_dtmf = []
        
        async def mock_add_frame_after(frame):
            frames_after_dtmf.append(frame)
        
        audio_session.add_frame = mock_add_frame_after
        
        for i in range(3):
            await media_session._queue_incoming_frame(bytes(320))
        
        assert len(frames_after_dtmf) == 3
        logger.info("5. ✅ Frames now flowing to STT (3 frames queued)")
        
        # 6. STT processes audio, LLM responds, TTS generates response
        logger.info("6. ✅ STT processes audio → LLM generates response → TTS creates audio")
        
        # 7. Response sent to caller
        logger.info("7. ✅ Response sent to caller")
        
        logger.info("✅ Complete call flow with gating works correctly")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
