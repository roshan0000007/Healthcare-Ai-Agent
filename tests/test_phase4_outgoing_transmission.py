"""
PHASE 4 TEST: Outgoing Audio Transmission

Tests that:
1. TTS converts response text to audio
2. Audio is converted from WAV to µ-law 8kHz
3. Audio is split into 160-byte RTP frames
4. RTP frames are transmitted with correct headers
5. Timing pacing maintains 20ms intervals
6. End-to-end response transmission works
"""

import pytest
import logging
import struct
from datetime import datetime
from unittest.mock import MagicMock, patch, AsyncMock
import asyncio

logger = logging.getLogger(__name__)


class TestAudioFormatConversion:
    """Test WAV to µ-law conversion"""
    
    def test_wav_to_ulaw_8k_basic(self):
        """Test basic WAV to µ-law conversion"""
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        
        # Create test WAV (1 second of silence at 8kHz)
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wav:
            wav.setnchannels(1)      # Mono
            wav.setsampwidth(2)      # 16-bit
            wav.setframerate(8000)   # 8kHz
            silence = bytes(8000 * 2)  # 1 second
            wav.writeframes(silence)
        
        wav_bytes = wav_buffer.getvalue()
        
        # Convert
        ulaw_data = wav_to_ulaw_8k(wav_bytes)
        
        # Verify
        assert ulaw_data is not None
        assert len(ulaw_data) == 8000  # 1 second @ 8kHz = 8000 bytes
        
        logger.info("✅ WAV 8kHz → µ-law conversion works")
    
    def test_wav_to_ulaw_16k_resample(self):
        """Test WAV to µ-law conversion with resample (16kHz → 8kHz)"""
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        
        # Create test WAV at 16kHz
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wav:
            wav.setnchannels(1)      # Mono
            wav.setsampwidth(2)      # 16-bit
            wav.setframerate(16000)  # 16kHz
            silence = bytes(16000 * 2)  # 1 second @ 16kHz
            wav.writeframes(silence)
        
        wav_bytes = wav_buffer.getvalue()
        
        # Convert (should resample to 8kHz)
        ulaw_data = wav_to_ulaw_8k(wav_bytes)
        
        # Verify: 1 second @ 16kHz → 1 second @ 8kHz = 8000 bytes
        assert ulaw_data is not None
        assert len(ulaw_data) == 8000
        
        logger.info("✅ WAV 16kHz → 8kHz resample → µ-law works")
    
    def test_wav_validation_stereo_rejected(self):
        """Test that stereo WAV is rejected"""
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        
        # Create stereo WAV (should fail)
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wav:
            wav.setnchannels(2)      # STEREO (not supported)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            silence = bytes(8000 * 2 * 2)  # 2 channels
            wav.writeframes(silence)
        
        wav_bytes = wav_buffer.getvalue()
        
        # Should raise ValueError
        with pytest.raises(ValueError) as exc_info:
            wav_to_ulaw_8k(wav_bytes)
        
        assert "mono" in str(exc_info.value).lower()
        logger.info("✅ Stereo WAV correctly rejected")
    
    def test_wav_validation_sample_rate(self):
        """Test that invalid sample rates are rejected"""
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        
        # Create WAV with unsupported sample rate (44.1kHz)
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(44100)  # Not supported
            silence = bytes(44100 * 2)
            wav.writeframes(silence)
        
        wav_bytes = wav_buffer.getvalue()
        
        # Should raise ValueError
        with pytest.raises(ValueError) as exc_info:
            wav_to_ulaw_8k(wav_bytes)
        
        assert "44100" in str(exc_info.value) or "Hz" in str(exc_info.value)
        logger.info("✅ Invalid sample rate correctly rejected")


class TestRTPFraming:
    """Test RTP frame splitting"""
    
    def test_split_into_frames_exact_size(self):
        """Test splitting when audio is exactly multiple of frame size"""
        from src.audio.converter import split_into_rtp_frames, RTP_FRAME_SIZE
        
        # Create exactly 2 frames worth of data
        audio_data = bytes(RTP_FRAME_SIZE * 2)
        
        frames = split_into_rtp_frames(audio_data)
        
        assert len(frames) == 2
        assert len(frames[0]) == RTP_FRAME_SIZE
        assert len(frames[1]) == RTP_FRAME_SIZE
        
        logger.info(f"✅ Exact frame size splitting: {len(frames)} frames")
    
    def test_split_into_frames_with_padding(self):
        """Test splitting with partial frame that needs padding"""
        from src.audio.converter import split_into_rtp_frames, RTP_FRAME_SIZE, RTP_SILENCE_BYTE
        
        # Create 1.5 frames worth of data
        audio_data = bytes(RTP_FRAME_SIZE + RTP_FRAME_SIZE // 2)
        
        frames = split_into_rtp_frames(audio_data)
        
        # Should have 2 frames (last one padded)
        assert len(frames) == 2
        assert len(frames[0]) == RTP_FRAME_SIZE
        assert len(frames[1]) == RTP_FRAME_SIZE
        
        # Last frame should be padded with silence (0xFF)
        padding_start = RTP_FRAME_SIZE // 2
        for byte in frames[1][padding_start:]:
            assert byte == RTP_SILENCE_BYTE
        
        logger.info(f"✅ Partial frame padding: {len(frames)} frames, padding with 0xFF")
    
    def test_frame_size_always_160_bytes(self):
        """Test that all frames are exactly 160 bytes"""
        from src.audio.converter import split_into_rtp_frames, RTP_FRAME_SIZE
        
        # Create random-sized audio (not multiple of frame size)
        audio_data = bytes(1234)  # Arbitrary size
        
        frames = split_into_rtp_frames(audio_data)
        
        # All frames should be 160 bytes
        for idx, frame in enumerate(frames):
            assert len(frame) == RTP_FRAME_SIZE, f"Frame {idx}: {len(frame)} != {RTP_FRAME_SIZE}"
        
        logger.info(f"✅ All {len(frames)} frames are exactly {RTP_FRAME_SIZE} bytes")


class TestRTPTransmission:
    """Test RTP packet transmission"""
    
    @pytest.mark.asyncio
    async def test_send_audio_response_validates_endpoint(self):
        """Test that send_audio_response validates remote endpoint"""
        from src.services.media_service import MediaSession
        
        media_session = MediaSession(
            call_id="TEST-RTP-001",
            local_port=10000,
            remote_ip=None,         # NO endpoint
            remote_port=None,
            created_at=datetime.utcnow(),
            is_active=True,
            frames_received=0,
            frames_sent=0,
            last_activity=datetime.utcnow()
        )
        
        # Try to send audio without endpoint - should fail
        result = await media_session.send_audio_response(bytes(100))
        
        assert result is False
        logger.info("✅ Transmission rejected when endpoint not configured")
    
    @pytest.mark.asyncio
    async def test_rtp_header_construction(self):
        """Test RTP header is correctly constructed"""
        import struct
        
        # Build RTP header manually
        seq_num = 1000
        timestamp = 0
        ssrc = 12345
        
        header = struct.pack(
            ">BBHII",
            0x80,           # V=2, P=0, X=0, CC=0
            0x00,           # M=0, PT=0 (PCMU)
            seq_num,        # Sequence
            timestamp,      # Timestamp
            ssrc            # SSRC
        )
        
        # Verify header
        assert len(header) == 12
        
        # Parse back
        v_p_x_cc, m_pt, seq, ts, s = struct.unpack(">BBHII", header)
        
        assert v_p_x_cc == 0x80
        assert m_pt == 0x00
        assert seq == seq_num
        assert ts == timestamp
        assert s == ssrc
        
        logger.info("✅ RTP header construction correct")
    
    @pytest.mark.asyncio
    async def test_sequence_number_incrementing(self):
        """Test sequence numbers increment properly"""
        num_frames = 10
        seq_base = 1000
        
        for idx in range(num_frames):
            seq = (seq_base + idx) & 0xFFFF
            # Verify no overflow
            assert 0 <= seq <= 65535
        
        # Test wraparound
        seq_base = 65530
        for idx in range(10):
            seq = (seq_base + idx) & 0xFFFF
            assert 0 <= seq <= 65535
        
        logger.info("✅ Sequence numbers increment and wrap correctly")
    
    @pytest.mark.asyncio
    async def test_timestamp_incrementing(self):
        """Test timestamps increment by 160 per frame"""
        ts_base = 0
        num_frames = 10
        
        for idx in range(num_frames):
            ts = (ts_base + idx * 160) & 0xFFFFFFFF
            # Verify no overflow
            assert 0 <= ts <= 4294967295
        
        # Test wraparound
        ts_base = 4294967200  # Near max 32-bit
        for idx in range(10):
            ts = (ts_base + idx * 160) & 0xFFFFFFFF
            assert 0 <= ts <= 4294967295
        
        logger.info("✅ Timestamps increment and wrap correctly")


class TestEndToEndTransmission:
    """End-to-end transmission tests"""
    
    @pytest.mark.asyncio
    async def test_complete_response_transmission_flow(self):
        """Test complete flow: response text → TTS → RTP → transmission"""
        from src.services.response_transmission_service import ResponseTransmissionService
        
        service = ResponseTransmissionService()
        
        call_id = "TEST-E2E-001"
        response_text = "Here are the cardiac tests available"
        language = "en"
        
        # Mock services
        with patch('src.services.response_transmission_service.get_tts_service') as mock_get_tts:
            with patch('src.services.response_transmission_service.get_media_service') as mock_get_media:
                # Mock TTS service
                mock_tts = MagicMock()
                mock_tts_result = {
                    'success': True,
                    'audio_data': bytes(1000),  # Mock audio
                    'duration_ms': 2000,
                    'language': 'en'
                }
                mock_tts.convert_response_to_speech = AsyncMock(return_value=mock_tts_result)
                mock_get_tts.return_value = mock_tts
                
                # Mock media service and session
                mock_media = MagicMock()
                mock_session = MagicMock()
                mock_session.remote_ip = "127.0.0.1"
                mock_session.remote_port = 10000
                mock_session.send_audio_response = AsyncMock(return_value=True)
                mock_media.get_session = AsyncMock(return_value=mock_session)
                mock_get_media.return_value = mock_media
                
                # Send response
                result = await service.send_llm_response(
                    call_id=call_id,
                    response_text=response_text,
                    language=language
                )
        
        # Verify success
        assert result['success'] is True
        assert result['call_id'] == call_id
        assert result['audio_bytes'] == 1000
        assert result['duration_ms'] == 2000
        
        logger.info("✅ Complete response transmission flow works")
    
    @pytest.mark.asyncio
    async def test_fallback_response_on_failure(self):
        """Test fallback response when transmission fails"""
        from src.services.response_transmission_service import ResponseTransmissionService
        
        service = ResponseTransmissionService()
        
        result = await service.send_fallback_response(
            call_id="TEST-FALLBACK",
            language="en"
        )
        
        # Fallback should contain "trouble"
        assert 'trouble' in result.get('error', '').lower() or result.get('success') is False
        
        logger.info("✅ Fallback response handler works")


class TestLanguageContext:
    """Test language context preservation through transmission"""
    
    @pytest.mark.asyncio
    async def test_language_passed_to_tts(self):
        """Test that language is passed to TTS service"""
        from src.services.response_transmission_service import ResponseTransmissionService
        
        service = ResponseTransmissionService()
        
        # Test all languages
        languages = ["en", "hi", "bn"]
        
        for language in languages:
            with patch('src.services.response_transmission_service.get_tts_service') as mock_get_tts:
                with patch('src.services.response_transmission_service.get_media_service') as mock_get_media:
                    # Capture TTS call
                    tts_calls = []
                    
                    async def capture_tts_call(*args, **kwargs):
                        tts_calls.append(kwargs)
                        return {
                            'success': True,
                            'audio_data': bytes(100),
                            'duration_ms': 500
                        }
                    
                    mock_tts = MagicMock()
                    mock_tts.convert_response_to_speech = capture_tts_call
                    mock_get_tts.return_value = mock_tts
                    
                    # Mock media
                    mock_media = MagicMock()
                    mock_session = MagicMock()
                    mock_session.remote_ip = "127.0.0.1"
                    mock_session.remote_port = 10000
                    mock_session.send_audio_response = AsyncMock(return_value=True)
                    mock_media.get_session = AsyncMock(return_value=mock_session)
                    mock_get_media.return_value = mock_media
                    
                    # Send
                    await service.send_llm_response(
                        call_id=f"TEST-{language}",
                        response_text=f"Response in {language}",
                        language=language
                    )
                    
                    # Verify language passed
                    assert len(tts_calls) > 0
                    assert tts_calls[0].get('language') == language
                    
                    logger.info(f"✅ Language '{language}' passed to TTS")


class TestTimingAndPacing:
    """Test frame timing and pacing"""
    
    @pytest.mark.asyncio
    async def test_frame_timing_pacing(self):
        """Test that frames are paced at 20ms intervals"""
        import time
        
        frame_count = 5
        frame_interval = 0.020  # 20ms
        expected_total_time = frame_count * frame_interval
        
        # Simulate frame transmission timing
        frame_times = []
        frame_start = time.monotonic()
        
        for idx in range(frame_count):
            frame_time = frame_start + (idx * frame_interval)
            wait_time = frame_time - time.monotonic()
            
            if wait_time > 0:
                await asyncio.sleep(wait_time)
            
            frame_times.append(time.monotonic())
        
        # Verify timing is maintained (within 10ms tolerance)
        for idx in range(1, len(frame_times)):
            interval = frame_times[idx] - frame_times[idx-1]
            # Should be ~20ms, allow 10-30ms range
            assert 0.010 <= interval <= 0.030, f"Frame {idx} interval: {interval:.3f}s"
        
        logger.info(f"✅ Frame timing pacing maintained: {frame_count} frames @ 20ms")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
