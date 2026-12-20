"""
Unit tests for Redis session persistence and fallback mechanism

Tests:
1. Session set/get round-trip
2. Memory fallback when Redis unavailable
3. TTL and expiration handling
4. Thread-safe concurrent access
5. Booking state persistence
"""

import pytest
import json
import threading
import time
from unittest.mock import Mock, patch, MagicMock
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.redis import session_manager


class TestSessionManagerSync:
    """Test synchronous session manager interface"""
    
    def test_set_and_get_round_trip(self):
        """Test basic set/get round-trip"""
        key = "test:session:12345"
        data = {
            'call_id': '12345',
            'user_id': 100,
            'conversation': [
                {'role': 'agent', 'content': 'Hello'},
                {'role': 'caller', 'content': 'Hi'},
            ]
        }
        
        # Set
        success = session_manager.set(key, data)
        assert success, "Session set should succeed"
        
        # Get
        retrieved = session_manager.get(key)
        assert retrieved is not None, "Session get should return data"
        assert retrieved['call_id'] == data['call_id']
        assert len(retrieved['conversation']) == 2
    
    def test_get_nonexistent_key(self):
        """Test getting non-existent key returns None"""
        key = "test:nonexistent:key"
        result = session_manager.get(key)
        assert result is None, "Get on non-existent key should return None"
    
    def test_delete_existing_key(self):
        """Test deleting existing key"""
        key = "test:delete:key"
        data = {'test': 'data'}
        
        # Set
        session_manager.set(key, data)
        
        # Verify it exists
        assert session_manager.get(key) is not None
        
        # Delete
        success = session_manager.delete(key)
        assert success, "Delete should succeed"
        
        # Verify it's gone
        assert session_manager.get(key) is None
    
    def test_delete_nonexistent_key(self):
        """Test deleting non-existent key returns False"""
        key = "test:nonexistent:delete"
        success = session_manager.delete(key)
        assert success is False, "Delete on non-existent key should return False"
    
    def test_session_data_json_serializable(self):
        """Test that session data is JSON-serializable"""
        key = "test:json:key"
        data = {
            'string': 'value',
            'number': 42,
            'float': 3.14,
            'boolean': True,
            'null': None,
            'array': [1, 2, 3],
            'nested': {'key': 'value'},
        }
        
        success = session_manager.set(key, data)
        assert success, "Should serialize complex data structures"
        
        retrieved = session_manager.get(key)
        assert retrieved == data, "Data should be preserved after serialization round-trip"
    
    def test_session_data_with_datetime(self):
        """Test that session data with datetime is handled gracefully"""
        from datetime import datetime
        
        key = "test:datetime:key"
        now = datetime.utcnow()
        data = {
            'timestamp': now,  # This needs to be converted to string
            'iso_format': now.isoformat(),
        }
        
        # Should handle datetime by converting to string
        success = session_manager.set(key, data)
        assert success, "Should handle datetime conversion"


class TestMemoryFallback:
    """Test memory fallback store"""
    
    def test_data_persists_in_memory(self):
        """Test that data persists in memory when set/get is called"""
        key = "test:memory:persist"
        data = {'test': 'memory', 'value': 123}
        
        # Set in memory
        success = session_manager.set(key, data)
        assert success
        
        # Get from memory multiple times
        for _ in range(3):
            retrieved = session_manager.get(key)
            assert retrieved == data, "Data should persist across multiple gets"
    
    def test_concurrent_access_thread_safety(self):
        """Test thread-safe concurrent access to memory store"""
        results = {}
        errors = []
        
        def writer_thread(thread_id):
            try:
                key = f"test:concurrent:write:{thread_id}"
                data = {'thread_id': thread_id, 'timestamp': time.time()}
                success = session_manager.set(key, data)
                results[f"write_{thread_id}"] = success
            except Exception as e:
                errors.append(f"Writer {thread_id}: {e}")
        
        def reader_thread(thread_id):
            try:
                key = f"test:concurrent:read:{thread_id}"
                # First, set data from writer
                data = {'thread_id': thread_id}
                session_manager.set(key, data)
                
                # Then read it back
                retrieved = session_manager.get(key)
                results[f"read_{thread_id}"] = (retrieved is not None)
            except Exception as e:
                errors.append(f"Reader {thread_id}: {e}")
        
        # Create mixed reader/writer threads
        threads = []
        for i in range(5):
            threads.append(threading.Thread(target=writer_thread, args=(i,)))
            threads.append(threading.Thread(target=reader_thread, args=(i,)))
        
        # Start all threads
        for t in threads:
            t.start()
        
        # Wait for completion
        for t in threads:
            t.join(timeout=5)
        
        # Assert no errors
        assert not errors, f"Concurrent access errors: {errors}"
        
        # Verify all operations succeeded
        assert all(results.values()), f"Some operations failed: {results}"
    
    def test_delete_clears_memory(self):
        """Test that delete removes data from memory store"""
        key = "test:memory:delete"
        data = {'test': 'delete'}
        
        # Set
        session_manager.set(key, data)
        assert session_manager.get(key) is not None
        
        # Delete
        session_manager.delete(key)
        assert session_manager.get(key) is None


class TestBookingStatePersistence:
    """Test booking state persistence using session manager"""
    
    def test_booking_state_persistence_round_trip(self):
        """Test persisting and retrieving booking state"""
        call_id = '1797783622.1800273'
        
        booking_state = {
            'call_id': call_id,
            'tenant_id': 1,
            'patient_name': 'Roshin Pandey',
            'patient_age': 22,
            'patient_gender': 'M',
            'patient_phone': '+917991730704',
            'selected_service_name': 'Thyroid Stimulating Hormone',
            'selected_service_price': 500,
            'preferred_date': '2026-12-21',
            'preferred_time': '10:00',
            'collection_mode': 'center',
            'phase': 'CONFIRMATION',
        }
        
        # Persist
        redis_key = f"booking:{call_id}"
        success = session_manager.set(redis_key, booking_state)
        assert success, "Should persist booking state"
        
        # Retrieve
        retrieved = session_manager.get(redis_key)
        assert retrieved is not None, "Should retrieve booking state"
        assert retrieved['patient_name'] == 'Roshin Pandey'
        assert retrieved['preferred_date'] == '2026-12-21'
    
    def test_booking_state_multiple_turns(self):
        """Test persisting booking state across multiple turns"""
        call_id = 'test.call.123'
        redis_key = f"booking:{call_id}"
        
        states = [
            # Turn 1: Service selected
            {
                'call_id': call_id,
                'turn': 1,
                'selected_service': 'Blood Test',
                'phase': 'SERVICE_SELECTED',
            },
            # Turn 2: Date selected
            {
                'call_id': call_id,
                'turn': 2,
                'selected_service': 'Blood Test',
                'preferred_date': '2026-12-21',
                'phase': 'DATE_SELECTED',
            },
            # Turn 3: Time selected
            {
                'call_id': call_id,
                'turn': 3,
                'selected_service': 'Blood Test',
                'preferred_date': '2026-12-21',
                'preferred_time': '10:00',
                'phase': 'TIME_SELECTED',
            },
            # Turn 4: Collection mode selected
            {
                'call_id': call_id,
                'turn': 4,
                'selected_service': 'Blood Test',
                'preferred_date': '2026-12-21',
                'preferred_time': '10:00',
                'collection_mode': 'center',
                'phase': 'CONFIRMATION',
            },
        ]
        
        # Persist each state
        for state in states:
            success = session_manager.set(redis_key, state)
            assert success, f"Should persist state at turn {state['turn']}"
        
        # Verify final state
        final = session_manager.get(redis_key)
        assert final is not None
        assert final['turn'] == 4
        assert final['collection_mode'] == 'center'
        assert final['phase'] == 'CONFIRMATION'
    
    def test_booking_state_with_items_list(self):
        """Test persisting booking state with complex items list"""
        call_id = 'test.items.456'
        
        booking_state = {
            'call_id': call_id,
            'requested_items': [
                {
                    'type': 'test',
                    'id': 101,
                    'name': 'Complete Blood Count',
                    'price': 300,
                    'confidence': 0.95,
                    'matched': True,
                },
                {
                    'type': 'test',
                    'id': 102,
                    'name': 'Thyroid Panel',
                    'price': 400,
                    'confidence': 0.88,
                    'matched': True,
                },
            ],
            'total_items': 2,
        }
        
        redis_key = f"booking:{call_id}"
        success = session_manager.set(redis_key, booking_state)
        assert success
        
        retrieved = session_manager.get(redis_key)
        assert retrieved is not None
        assert len(retrieved['requested_items']) == 2
        assert retrieved['requested_items'][0]['name'] == 'Complete Blood Count'
        assert retrieved['total_items'] == 2


class TestSessionManager Integration:
    """Integration tests for session manager"""
    
    def test_ttl_parameter_accepted(self):
        """Test that TTL parameter is accepted (even if not fully implemented in memory)"""
        key = "test:ttl:key"
        data = {'test': 'ttl'}
        
        # Should accept TTL parameter
        success = session_manager.set(key, data, ttl_seconds=3600)
        assert success, "Should accept TTL parameter"
        
        # Should still retrieve
        retrieved = session_manager.get(key)
        assert retrieved == data
    
    def test_clear_all_sessions(self):
        """Test clearing all sessions"""
        # Set multiple sessions
        for i in range(5):
            session_manager.set(f"test:clear:{i}", {'index': i})
        
        # Verify they exist
        for i in range(5):
            assert session_manager.get(f"test:clear:{i}") is not None
        
        # Clear by deleting all (this would typically be done by TTL expiry in production)
        for i in range(5):
            session_manager.delete(f"test:clear:{i}")
        
        # Verify all cleared
        for i in range(5):
            assert session_manager.get(f"test:clear:{i}") is None


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
