"""
Pytest configuration and fixtures for Apollo Healthcare AI Agent tests
"""

import sys
import pytest
import asyncio
import os
from pathlib import Path
from unittest.mock import Mock, AsyncMock, patch

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture(scope="session")
def event_loop():
    """
    Create event loop for async tests
    """
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_config():
    """
    Load test configuration
    """
    return {
        'ARI_URL': 'http://localhost:8088',
        'ARI_USER': 'asterisk',
        'ARI_PASS': 'asterisk',
        'ASTERISK_IP': 'localhost',
        'REDIS_HOST': 'localhost',
        'REDIS_PORT': 6379,
        'GROQ_API_KEY': 'test_key',
        'SARVAM_API_KEY': 'test_key',
    }


@pytest.fixture
def mock_ari_response():
    """
    Mock ARI HTTP response
    """
    response = AsyncMock()
    response.status = 200
    response.json = AsyncMock(return_value={"id": "test-id"})
    response.read = AsyncMock(return_value=b"")
    return response


@pytest.fixture
def mock_redis_client():
    """
    Mock Redis client
    """
    client = AsyncMock()
    client.ping = AsyncMock(return_value=True)
    client.info = AsyncMock(return_value={
        "redis_version": "7.0.0",
        "connected_clients": 5,
        "used_memory_human": "2.5M",
        "uptime_in_seconds": 86400,
    })
    client.get = AsyncMock(return_value=None)
    client.set = AsyncMock(return_value=True)
    client.setex = AsyncMock(return_value=True)
    client.delete = AsyncMock(return_value=1)
    client.expire = AsyncMock(return_value=1)
    client.keys = AsyncMock(return_value=[])
    return client


@pytest.fixture
def mock_session():
    """
    Mock session data
    """
    return {
        "call_id": "channel-test.1",
        "user_id": 1,
        "agent_name": "AI Agent",
        "language": "en",
        "tenant_code": "default",
        "conversation": [],
        "created_at": "2024-12-09T10:00:00",
        "on_call_end_executed": False,
    }


@pytest.fixture
def mock_media_session():
    """
    Mock media session
    """
    session = AsyncMock()
    session.call_id = "channel-test.1"
    session.local_port = 12345
    session.remote_ip = "192.168.1.100"
    session.remote_port = 54321
    session.frames_sent = 0
    session.frames_received = 0
    session.send_audio_response = AsyncMock(return_value=True)
    session.set_remote_endpoint = Mock()
    return session


@pytest.fixture
def mock_bridge():
    """
    Mock bridge data
    """
    return {
        "id": "bridge-test.1",
        "type": "mixing",
        "bridge_type": "basic",
        "channels": ["channel-test.1", "external-channel-test.1"],
    }


@pytest.fixture
def mock_external_media():
    """
    Mock ExternalMedia channel
    """
    return {
        "id": "external-channel-test.1",
        "state": "UP",
        "protocol": "SIP",
        "type": "external_media",
    }


@pytest.fixture
def cleanup_resources():
    """
    Cleanup fixture to clear resources after test
    """
    yield
    
    # Cleanup
    try:
        from src.services.resource_tracker import cleanup_all
        cleanup_all()
    except Exception:
        pass


@pytest.fixture
def mock_config(monkeypatch, test_config):
    """
    Mock configuration values
    """
    for key, value in test_config.items():
        monkeypatch.setenv(key, str(value))
    
    return test_config


# Markers
def pytest_configure(config):
    """
    Register custom markers
    """
    config.addinivalue_line(
        "markers", "unit: mark test as a unit test"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as an integration test"
    )
    config.addinivalue_line(
        "markers", "asyncio: mark test as async"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow"
    )


# Logging
@pytest.fixture(autouse=True)
def setup_logging():
    """
    Setup logging for tests
    """
    import logging
    
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    return logging.getLogger(__name__)
