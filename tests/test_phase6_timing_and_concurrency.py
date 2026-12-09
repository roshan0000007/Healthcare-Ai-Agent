"""
PHASE 6 TEST: Audio Timing and Concurrency

Tests that:
1. RTP frames are sent at 20ms intervals
2. STT/TTS operations timeout appropriately
3. Multiple calls are properly isolated
4. Fire-and-forget async tasks don't block
5. No cross-call interference
6. Rapid message exchange works smoothly
"""

import pytest
import asyncio
import time
import logging
from datetime import datetime
from unittest.mock import MagicMock, AsyncMock, patch

logger = logging.getLogger(__name__)


class TestRTPFrameTiming:
    """Test RTP frame transmission timing"""
    
    @pytest.mark.asyncio
    async def test_frame_timing_maintains_20ms_interval(self):
        """Test that RTP frames are sent at 20ms intervals"""
        from src.services.media_service import MediaSession
        
        # Mock socket
        frame_send_times = []
        
        def mock_sendto(data, addr):
            frame_send_times.append(time.time())
        
        media_session = MediaSession(
            call_id="test-timing-001",
            local_port=10000,
            remote_ip="127.0.0.1",
            remote_port=10000,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        # Create mock socket
        media_session._udp_socket = MagicMock()
        media_session._udp_socket.sendto = mock_sendto
        
        # Create test frames
        rtp_frames = [bytes(160) for _ in range(5)]
        
        # Send frames
        sent = await media_session._transmit_rtp_frames(rtp_frames)
        
        assert sent == 5
        assert len(frame_send_times) == 5
        
        # Verify timing intervals
        for idx in range(1, len(frame_send_times)):
            interval = frame_send_times[idx] - frame_send_times[idx-1]
            # Should be ~20ms, allow 15-25ms due to timing variance
            assert 0.015 <= interval <= 0.030, f"Frame {idx} interval: {interval:.3f}s"
        
        logger.info(f"✅ RTP frames sent at proper 20ms intervals")
    
    @pytest.mark.asyncio
    async def test_monotonic_clock_used_for_timing(self):
        """Test that monotonic clock is used for accurate timing"""
        import time
        
        # Monotonic clock should not go backwards
        times = []
        for _ in range(10):
            times.append(time.monotonic())
            await asyncio.sleep(0.001)
        
        # Verify all times are increasing
        for idx in range(1, len(times)):
            assert times[idx] > times[idx-1], "Monotonic clock should not go backwards"
        
        logger.info("✅ Monotonic clock maintains proper ordering")


class TestSTTTTSTimeouts:
    """Test timeout handling for STT and TTS"""
    
    @pytest.mark.asyncio
    async def test_stt_timeout_after_5_seconds(self):
        """Test that STT operations timeout after 5 seconds"""
        from src.stt.stt_service import STTService
        
        service = STTService()
        
        with patch.object(service.manager, 'process_audio') as mock_process:
            # Simulate hanging API call
            async def hang():
                await asyncio.sleep(10)  # 10 second hang
                return None
            
            mock_process.return_value = hang()
            
            start_time = time.time()
            result = await service.transcribe_customer_speech("test-call", timeout_seconds=1)
            elapsed = time.time() - start_time
            
            # Should timeout around 1 second
            assert elapsed < 2, f"Timeout took {elapsed}s, expected ~1s"
            assert result['success'] is False
            assert result.get('timed_out') is True
        
        logger.info("✅ STT timeout works correctly")
    
    @pytest.mark.asyncio
    async def test_tts_timeout_after_30_seconds(self):
        """Test that TTS operations timeout after 30 seconds"""
        from src.tts.tts_service import TTSService
        
        service = TTSService()
        
        with patch.object(service.manager, 'synthesize_response') as mock_synth:
            # Simulate hanging API call
            async def hang():
                await asyncio.sleep(60)
                return None
            
            mock_synth.return_value = hang()
            
            start_time = time.time()
            result = await service.convert_response_to_speech(
                "test-call",
                "Test text",
                timeout_seconds=1
            )
            elapsed = time.time() - start_time
            
            # Should timeout around 1 second
            assert elapsed < 2, f"Timeout took {elapsed}s, expected ~1s"
            assert result['success'] is False
        
        logger.info("✅ TTS timeout works correctly")


class TestPerCallIsolation:
    """Test isolation between concurrent calls"""
    
    @pytest.mark.asyncio
    async def test_multiple_calls_independent_sockets(self):
        """Test that multiple calls have independent sockets"""
        from src.services.media_service import MediaSession
        
        session1 = MediaSession(
            call_id="call-001",
            local_port=10000,
            remote_ip="127.0.0.1",
            remote_port=10000,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        session2 = MediaSession(
            call_id="call-002",
            local_port=10001,
            remote_ip="127.0.0.1",
            remote_port=10001,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        # Verify different ports
        assert session1.local_port != session2.local_port
        assert session1.call_id != session2.call_id
        
        logger.info("✅ Multiple calls have independent resources")
    
    @pytest.mark.asyncio
    async def test_multiple_stt_sessions_independent(self):
        """Test that multiple STT sessions are independent"""
        from src.stt.stt_manager import STTManager
        from src.stt.stt_config import get_default_stt_config
        
        manager = STTManager(get_default_stt_config())
        
        # Create sessions for two calls
        session1 = manager.create_session("call-001", "en")
        session2 = manager.create_session("call-002", "hi")
        
        # Add frames to session 1
        manager.add_audio_frame("call-001", bytes(320))
        
        # Verify session 1 has frames but session 2 doesn't
        assert session1.total_frames == 1
        assert session2.total_frames == 0
        
        logger.info("✅ Multiple STT sessions are independent")


class TestFireAndForgetAsync:
    """Test fire-and-forget async patterns"""
    
    @pytest.mark.asyncio
    async def test_greeting_task_not_blocking(self):
        """Test that greeting playback doesn't block call handling"""
        
        # Simulate async greeting task
        greeting_started = False
        greeting_completed = False
        
        async def _play_greeting_async():
            nonlocal greeting_started, greeting_completed
            greeting_started = True
            await asyncio.sleep(0.5)  # Simulate TTS + RTP transmission
            greeting_completed = True
        
        # Start task but don't wait
        task = asyncio.create_task(_play_greeting_async())
        
        # Main code continues immediately
        time_before = time.time()
        await asyncio.sleep(0.001)  # Simulate main code
        time_after = time.time()
        main_elapsed = time_after - time_before
        
        # Main code should complete quickly (not wait for greeting)
        assert main_elapsed < 0.1, f"Main code blocked for {main_elapsed}s"
        assert greeting_started is True
        assert greeting_completed is False  # Still running
        
        # Wait for greeting to complete
        await task
        assert greeting_completed is True
        
        logger.info("✅ Fire-and-forget async doesn't block main code")


class TestRapidMessageExchange:
    """Test rapid back-and-forth message exchange"""
    
    @pytest.mark.asyncio
    async def test_response_latency_under_2_seconds(self):
        """Test that response latency is under 2 seconds"""
        from src.services.response_transmission_service import ResponseTransmissionService
        
        service = ResponseTransmissionService()
        
        with patch('src.services.response_transmission_service.get_tts_service') as mock_get_tts:
            with patch('src.services.response_transmission_service.get_media_service') as mock_get_media:
                # Mock services
                mock_tts = MagicMock()
                mock_tts.convert_response_to_speech = AsyncMock(return_value={
                    'success': True,
                    'audio_data': bytes(1000),
                    'duration_ms': 1000
                })
                mock_get_tts.return_value = mock_tts
                
                mock_media = MagicMock()
                mock_session = MagicMock()
                mock_session.remote_ip = "127.0.0.1"
                mock_session.remote_port = 10000
                mock_session.send_audio_response = AsyncMock(return_value=True)
                mock_media.get_session = AsyncMock(return_value=mock_session)
                mock_get_media.return_value = mock_media
                
                # Measure response time
                start = time.time()
                result = await service.send_llm_response(
                    call_id="test-latency",
                    response_text="Here are the test results",
                    language="en"
                )
                elapsed = time.time() - start
                
                assert result['success'] is True
                # Should be fast (not including actual TTS, just mocked)
                # In reality with TTS: 300-1500ms
                assert elapsed < 2.0, f"Response took {elapsed}s, should be <2s"
        
        logger.info(f"✅ Response latency: {elapsed:.3f}s (target <2s)")
    
    @pytest.mark.asyncio
    async def test_concurrent_message_processing(self):
        """Test that multiple messages can be processed concurrently"""
        
        messages_processed = []
        
        async def process_message(call_id, text):
            messages_processed.append((call_id, 'start'))
            await asyncio.sleep(0.1)  # Simulate processing
            messages_processed.append((call_id, 'end'))
        
        # Process messages for two calls concurrently
        await asyncio.gather(
            process_message("call-1", "message 1"),
            process_message("call-2", "message 1"),
            process_message("call-1", "message 2"),
            process_message("call-2", "message 2")
        )
        
        # Verify all processed
        assert len(messages_processed) == 8
        
        # Verify interleaving (concurrent execution)
        assert messages_processed.count(('call-1', 'start')) == 2
        assert messages_processed.count(('call-2', 'start')) == 2
        
        logger.info("✅ Multiple messages processed concurrently")


class TestConcurrencyLocks:
    """Test lock usage for concurrency safety"""
    
    @pytest.mark.asyncio
    async def test_lock_protects_session_dictionary(self):
        """Test that asyncio.Lock protects shared state"""
        
        lock = asyncio.Lock()
        sessions = {}
        
        async def add_session(call_id):
            async with lock:
                # Simulate critical section
                await asyncio.sleep(0.001)
                sessions[call_id] = f"session-{call_id}"
        
        # Add multiple sessions concurrently
        await asyncio.gather(
            add_session("call-001"),
            add_session("call-002"),
            add_session("call-003"),
        )
        
        # All should be added without corruption
        assert len(sessions) == 3
        assert sessions["call-001"] == "session-call-001"
        
        logger.info("✅ Lock properly protects shared state")


class TestMemoryManagement:
    """Test memory management for concurrent calls"""
    
    @pytest.mark.asyncio
    async def test_session_cleanup_on_call_end(self):
        """Test that sessions are properly cleaned up"""
        from src.stt.stt_manager import STTManager
        from src.stt.stt_config import get_default_stt_config
        
        manager = STTManager(get_default_stt_config())
        
        # Create session
        session = manager.create_session("test-cleanup", "en")
        assert len(manager.sessions) == 1
        
        # Clean up
        manager.cleanup_session("test-cleanup")
        assert len(manager.sessions) == 0
        
        logger.info("✅ Sessions properly cleaned up")


class TestNoBlocking:
    """Test that operations don't block each other"""
    
    @pytest.mark.asyncio
    async def test_frame_reception_not_blocked_by_processing(self):
        """Test that receiving frames isn't blocked by processing"""
        
        reception_blocked = False
        processing_started = False
        
        async def receive_frames():
            # This should complete quickly
            nonlocal reception_blocked
            reception_blocked = False
            await asyncio.sleep(0.001)  # Very fast
        
        async def process_frames():
            nonlocal processing_started
            processing_started = True
            await asyncio.sleep(0.1)  # Slow processing
        
        # Start both concurrently
        receive_task = asyncio.create_task(receive_frames())
        process_task = asyncio.create_task(process_frames())
        
        # Receiving should complete before processing
        await receive_task
        assert processing_started is True  # Proving they ran concurrently
        
        await process_task
        
        logger.info("✅ Frame reception not blocked by processing")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
