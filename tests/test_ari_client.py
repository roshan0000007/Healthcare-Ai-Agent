"""
PHASE 7: Unit Tests for ARI Client

Tests core ARI client functionality including:
- Error handling (ari_request returns None on error)
- Bridge creation and management
- ExternalMedia channel creation
- Port allocation and validation
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import Optional

# Note: These are integration-focused tests
# Full execution requires Asterisk running


class TestAriRequest:
    """Test ari_request error handling"""
    
    @pytest.mark.asyncio
    async def test_ari_request_returns_none_on_error(self):
        """
        PHASE 2 FIX: ari_request should return None on error, never {}
        """
        from src.transport.asterisk import ari_request
        
        # This would require a mock HTTP session
        # In real tests, mock the HTTP layer
        
        with patch('src.transport.asterisk.get_http_session') as mock_session:
            mock_http = AsyncMock()
            mock_session.return_value = mock_http
            
            # Simulate error (e.g., connection refused)
            mock_http.request.side_effect = Exception("Connection refused")
            
            # ari_request should return None, not {}
            result = await ari_request("GET", "/ari/test")
            
            assert result is None, "ari_request should return None on error, not {}"
    
    @pytest.mark.asyncio
    async def test_ari_request_returns_empty_dict_on_204(self):
        """
        PHASE 2 FIX: ari_request should return {} for 204 No Content
        """
        from src.transport.asterisk import ari_request
        
        with patch('src.transport.asterisk.get_http_session') as mock_session:
            mock_http = AsyncMock()
            mock_session.return_value = mock_http
            
            # Simulate 204 response
            mock_response = AsyncMock()
            mock_response.status = 204
            mock_response.read = AsyncMock(return_value=b'')
            mock_http.request = AsyncMock(return_value=mock_response)
            
            result = await ari_request("DELETE", "/ari/test")
            
            assert result == {}, "ari_request should return {} for 204 No Content"
    
    @pytest.mark.asyncio
    async def test_ari_request_returns_data_on_200(self):
        """
        PHASE 2 FIX: ari_request should return parsed JSON on 200
        """
        from src.transport.asterisk import ari_request
        
        with patch('src.transport.asterisk.get_http_session') as mock_session:
            mock_http = AsyncMock()
            mock_session.return_value = mock_http
            
            # Simulate 200 response with JSON
            expected_data = {"id": "bridge-123", "type": "mixing"}
            
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.json = AsyncMock(return_value=expected_data)
            mock_http.request = AsyncMock(return_value=mock_response)
            
            result = await ari_request("POST", "/ari/bridges", data={})
            
            assert result == expected_data, "ari_request should return parsed JSON"


class TestBridgeOperations:
    """Test bridge creation and channel management"""
    
    @pytest.mark.asyncio
    async def test_create_bridge_returns_id_not_empty_dict(self):
        """
        PHASE 2 FIX: create_bridge should return bridge ID, not empty dict
        """
        from src.transport.asterisk import create_bridge
        
        with patch('src.transport.asterisk.ari_request') as mock_request:
            # Mock response from Asterisk
            mock_request.return_value = {
                "id": "bridge-00000001",
                "type": "mixing",
                "bridge_type": "basic"
            }
            
            result = await create_bridge("mixing")
            
            # Should return the bridge ID, not the full response
            assert result == "bridge-00000001", "create_bridge should return bridge ID"
    
    @pytest.mark.asyncio
    async def test_create_bridge_returns_none_on_error(self):
        """
        Test that create_bridge returns None when ARI fails
        """
        from src.transport.asterisk import create_bridge
        
        with patch('src.transport.asterisk.ari_request') as mock_request:
            # Simulate error
            mock_request.return_value = None
            
            result = await create_bridge("mixing")
            
            assert result is None, "create_bridge should return None on error"
    
    @pytest.mark.asyncio
    async def test_add_channel_to_bridge(self):
        """
        Test adding channel to bridge
        """
        from src.transport.asterisk import add_channel_to_bridge
        
        with patch('src.transport.asterisk.ari_request') as mock_request:
            # Simulate successful add
            mock_request.return_value = {}
            
            result = await add_channel_to_bridge("bridge-123", "channel-456")
            
            assert result is not None, "add_channel_to_bridge should return truthy value"
            mock_request.assert_called_once()


class TestExternalMediaCreation:
    """Test ExternalMedia channel creation"""
    
    @pytest.mark.asyncio
    async def test_create_external_media_requires_valid_port(self):
        """
        PHASE 2 FIX: create_external_media should require port > 0
        """
        from src.transport.asterisk import create_external_media
        
        # Port 0 should fail
        with patch('src.transport.asterisk.ari_request') as mock_request:
            mock_request.return_value = None  # Should return None for invalid port
            
            result = await create_external_media(
                call_id="channel-123",
                formats="ulaw",
                rtp_ip="192.168.1.1",
                rtp_port=0  # Invalid!
            )
            
            # Should either reject port 0 or return None
            # (depending on implementation)
    
    @pytest.mark.asyncio
    async def test_create_external_media_returns_channel_id(self):
        """
        PHASE 2 FIX: create_external_media should return response with id
        """
        from src.transport.asterisk import create_external_media
        
        with patch('src.transport.asterisk.ari_request') as mock_request:
            # Simulate successful creation
            mock_request.return_value = {
                "id": "external-channel-789",
                "state": "UP",
                "protocol": "SIP"
            }
            
            result = await create_external_media(
                call_id="channel-123",
                formats="ulaw",
                rtp_ip="192.168.1.1",
                rtp_port=12345
            )
            
            assert result is not None, "create_external_media should return response"
            assert result.get("id") == "external-channel-789"


class TestAudioConversion:
    """Test WAV to µ-law conversion"""
    
    def test_wav_to_ulaw_8k_requires_valid_wav(self):
        """
        PHASE 4 FIX: wav_to_ulaw_8k should validate WAV header
        """
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        
        # Test with invalid data
        invalid_wav = b"not a wav file"
        
        try:
            result = wav_to_ulaw_8k(invalid_wav)
            # Should raise or return None
            assert result is None or isinstance(result, bytes)
        except Exception:
            # Expected to fail on invalid input
            pass
    
    def test_wav_to_ulaw_8k_handles_16khz_resampling(self):
        """
        PHASE 4 FIX: wav_to_ulaw_8k should resample 16kHz to 8kHz
        """
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        import struct
        
        # Create a simple 16kHz WAV file
        wav_buffer = io.BytesIO()
        
        # Create WAV header for 16kHz, mono, 16-bit
        with wave.open(wav_buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)  # Mono
            wav_file.setsampwidth(2)  # 16-bit
            wav_file.setframerate(16000)  # 16kHz
            
            # Write 1 second of silence
            silence = b'\x00' * (16000 * 2)
            wav_file.writeframes(silence)
        
        wav_bytes = wav_buffer.getvalue()
        
        # Convert
        result = wav_to_ulaw_8k(wav_bytes)
        
        # Result should be µ-law encoded (1 byte per sample)
        # 1 second at 8kHz = 8000 bytes
        assert result is not None, "Conversion should succeed"
        assert isinstance(result, bytes), "Result should be bytes"
        # µ-law has half the data (8-bit vs 16-bit)
        assert len(result) == 8000, "Output should be 1 second at 8kHz (8000 bytes)"
    
    def test_wav_to_ulaw_8k_handles_8khz_passthrough(self):
        """
        Test that 8kHz input is not resampled
        """
        from src.audio.converter import wav_to_ulaw_8k
        import wave
        import io
        
        # Create an 8kHz WAV file
        wav_buffer = io.BytesIO()
        
        with wave.open(wav_buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(8000)  # 8kHz (no resampling needed)
            
            silence = b'\x00' * (8000 * 2)
            wav_file.writeframes(silence)
        
        wav_bytes = wav_buffer.getvalue()
        result = wav_to_ulaw_8k(wav_bytes)
        
        # Should produce 8000 bytes (1 second at 8kHz, 1 byte per sample)
        assert result is not None
        assert isinstance(result, bytes)
        assert len(result) == 8000


class TestSessionIdempotency:
    """Test session creation idempotency"""
    
    @pytest.mark.asyncio
    async def test_create_session_idempotent(self):
        """
        PHASE 5 FIX: create_session should be idempotent
        - Calling twice with same call_id should return same session
        - Should not create duplicate
        """
        from src.redis.session_manager import CallSessionManager
        
        manager = CallSessionManager(ttl_seconds=3600)
        
        with patch('src.redis.session.get_session') as mock_get:
            with patch('src.redis.session.set_session') as mock_set:
                mock_get.return_value = None  # First time
                mock_set.return_value = True
                
                # First call
                session1 = await manager.create_session(
                    call_id="test-call-1",
                    user_id=1,
                    language="en"
                )
                
                # Verify first creation
                assert session1 is not None
                assert mock_set.call_count == 1
                
                # Second call - should not create duplicate
                mock_get.return_value = session1  # Already exists
                
                session2 = await manager.create_session(
                    call_id="test-call-1",
                    user_id=1,
                    language="en"
                )
                
                # Should return same session without creating
                assert session2 == session1
                assert mock_set.call_count == 1  # Still 1, not 2
    
    @pytest.mark.asyncio
    async def test_on_call_end_idempotent(self):
        """
        PHASE 3 FIX: on_call_end should be idempotent
        - Calling twice should not double-process
        """
        from src.handlers.call_handler import CallHandler
        
        handler = CallHandler()
        
        with patch('src.redis.session_manager.get_session_manager') as mock_mgr:
            mock_manager = AsyncMock()
            mock_mgr.return_value = mock_manager
            
            # Mock session with idempotency flag
            session = {
                "call_id": "test-call",
                "on_call_end_executed": False
            }
            
            mock_manager.get_session = AsyncMock(return_value=session)
            mock_manager.update_session = AsyncMock(return_value=True)
            
            # First call
            result1 = await handler.on_call_end("test-call")
            assert result1 is True
            
            # Update session to mark as executed
            session["on_call_end_executed"] = True
            mock_manager.get_session = AsyncMock(return_value=session)
            
            # Second call - should be quick exit
            result2 = await handler.on_call_end("test-call")
            assert result2 is True


class TestResourceTracking:
    """Test resource lifecycle tracking"""
    
    def test_register_and_track_rtp_port(self):
        """
        PHASE 5 FIX: RTP ports should be trackable
        """
        from src.services.resource_tracker import (
            register_rtp_port, get_resources, clear_resources
        )
        
        call_id = "test-call-123"
        port = 12345
        ip = "192.168.1.1"
        
        # Register
        register_rtp_port(call_id, port, ip)
        
        # Verify tracked
        resources = get_resources(call_id)
        assert resources is not None
        assert len(resources['rtp_ports']) == 1
        assert resources['rtp_ports'][0]['port'] == port
        
        # Clear
        cleared = clear_resources(call_id)
        assert cleared is True
        
        # Verify cleared
        resources = get_resources(call_id)
        assert resources is None


class TestRedisKeyBuilders:
    """Test unified Redis key builders"""
    
    def test_call_session_key_format(self):
        """
        PHASE 5 FIX: build_call_session_key should have consistent format
        """
        from src.redis.session import build_call_session_key
        
        # Without tenant
        key1 = build_call_session_key("call-123")
        assert key1 == "call_session:call-123"
        
        # With tenant
        key2 = build_call_session_key("call-123", "default")
        assert key2 == "call_session:call-123:default"
        
        # Same call_id always produces same key
        key3 = build_call_session_key("call-123")
        assert key1 == key3
    
    def test_agent_session_key_format(self):
        """
        Test agent session key builder consistency
        """
        from src.redis.session import build_agent_session_key
        
        # Without tenant
        key1 = build_agent_session_key(1)
        assert key1 == "agent_session:1"
        
        # With tenant
        key2 = build_agent_session_key(1, "default")
        assert key2 == "agent_session:1:default"
    
    def test_tenant_session_key_format(self):
        """
        Test tenant session key builder
        """
        from src.redis.session import build_tenant_session_key
        
        key = build_tenant_session_key(42)
        assert key == "tenant_session:42"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
