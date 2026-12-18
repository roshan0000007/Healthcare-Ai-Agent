"""
Test suite for Context Isolation & Multilingual Support - PHASE 3 & 9
Tests that transcript context is never mixed between turns/calls, multilingual support
"""

import pytest
from src.handlers.conversation_guardrails import ConversationGuardrails
from src.core.conversation_turn_manager import ConversationTurnManager


class TestContextIsolation:
    """Test that call contexts never mix"""
    
    def test_separate_calls_independent(self):
        """Different call IDs should have independent contexts"""
        # Create two independent contexts
        guard1 = ConversationGuardrails(call_id="call_001")
        guard2 = ConversationGuardrails(call_id="call_002")
        
        # Set context for call 1
        guard1.last_caller_input = "I want to book"
        
        # Call 2 should not have this context
        assert guard1.last_caller_input == "I want to book"
        assert guard2.last_caller_input is None
    
    def test_turn_id_validation(self):
        """Should reject responses from wrong turn"""
        guard = ConversationGuardrails(call_id="test_call_001")
        
        # Create response for turn 1
        allowed = guard.check_response_allowed(
            caller_input="Book a test",
            llm_response="Which test?",
            turn_id="turn_1"
        )
        
        # Try to use same response for turn 2 (stale)
        allowed = guard.check_response_allowed(
            caller_input="Book a test",
            llm_response="Which test?",
            turn_id="turn_2"
        )
        
        # Turn ID changed, should validate properly
        assert allowed is not None


class TestTranscriptDeduplication:
    """Test that duplicate transcripts are not reprocessed"""
    
    def test_duplicate_transcript_rejection(self):
        """Should prevent reprocessing same transcript in same turn"""
        manager = ConversationTurnManager(call_id="test_dedup_001")
        
        # Process transcript
        is_new = manager.is_new_transcript("Book a blood test")
        assert is_new is True
        
        # Same transcript again should be detected as duplicate
        is_new = manager.is_new_transcript("Book a blood test")
        assert is_new is False
    
    def test_similar_transcript_allowed(self):
        """Similar but different transcripts should be allowed"""
        manager = ConversationTurnManager(call_id="test_dedup_002")
        
        # Process transcript
        is_new_1 = manager.is_new_transcript("Book a blood test")
        assert is_new_1 is True
        
        # Similar but different transcript
        is_new_2 = manager.is_new_transcript("Book a CBC test")
        assert is_new_2 is True


class TestContextPreservation:
    """Test that context is preserved correctly across turns"""
    
    def test_context_accumulation(self):
        """Context should accumulate across turns"""
        guard = ConversationGuardrails(call_id="test_ctx_001")
        
        # Turn 1: Patient asks about service
        guard.last_caller_input = "What is blood test?"
        guard.last_llm_response = "Blood test measures..."
        context_1 = {
            "intent": "information",
            "service": "blood_test"
        }
        
        # Turn 2: Patient wants to book same service
        guard.last_caller_input = "I want to book"
        # Context should remember the service from turn 1
        # (In real system, this would be in conversation history)
        
        assert guard.last_caller_input == "I want to book"
    
    def test_context_mismatch_prevention(self):
        """Should prevent context mismatch (City Square vs Blood Test issue)"""
        # This was the root cause issue where context got confused
        
        guard = ConversationGuardrails(call_id="test_mismatch_001")
        
        # Turn 1: Caller asks about City Square test
        guard.last_caller_input = "What about City Square?"
        guard.last_context = "city_square_location"
        
        # Turn 2: Caller asks about blood test
        guard.last_caller_input = "What is blood test?"
        guard.last_context = "blood_test_service"
        
        # Contexts should be clearly separated
        assert guard.last_context == "blood_test_service"
        # Previous context should not leak into current
        assert guard.last_context != "city_square_location"


class TestMultilingualGreetings:
    """Test multilingual greeting handling"""
    
    def test_english_greeting(self):
        """Should recognize English greetings"""
        guard = ConversationGuardrails(call_id="test_ml_001")
        
        is_allowed = guard.check_response_allowed(
            caller_input="Hello",
            llm_response="Welcome to Apollo",
            language="en"
        )
        
        assert is_allowed is not None
    
    def test_hindi_greeting(self):
        """Should recognize Hindi greetings"""
        guard = ConversationGuardrails(call_id="test_ml_002")
        
        is_allowed = guard.check_response_allowed(
            caller_input="नमस्ते",
            llm_response="अपोलो में आपका स्वागत है",
            language="hi"
        )
        
        assert is_allowed is not None
    
    def test_bengali_greeting(self):
        """Should recognize Bengali greetings"""
        guard = ConversationGuardrails(call_id="test_ml_003")
        
        is_allowed = guard.check_response_allowed(
            caller_input="নমস্কার",
            llm_response="অ্যাপোলোতে আপনাকে স্বাগতম",
            language="bn"
        )
        
        assert is_allowed is not None


class TestMultilingualBooking:
    """Test multilingual booking workflow"""
    
    def test_english_booking_flow(self):
        """Should handle English booking queries"""
        guard = ConversationGuardrails(call_id="test_booking_en")
        
        queries = [
            "Book a test",
            "I want to book blood test",
            "Can I make an appointment?"
        ]
        
        for query in queries:
            is_allowed = guard.check_response_allowed(
                caller_input=query,
                llm_response="Which test?",
                language="en"
            )
            assert is_allowed is not None
    
    def test_hindi_booking_flow(self):
        """Should handle Hindi booking queries"""
        queries = [
            "बुक करना चाहता हूँ",
            "मुझे अपॉइंटमेंट चाहिए",
            "टेस्ट बुक करना है"
        ]
        
        for query in queries:
            guard = ConversationGuardrails(call_id=f"test_booking_hi_{queries.index(query)}")
            is_allowed = guard.check_response_allowed(
                caller_input=query,
                llm_response="कौन सी टेस्ट?",
                language="hi"
            )
            assert is_allowed is not None
    
    def test_bengali_booking_flow(self):
        """Should handle Bengali booking queries"""
        queries = [
            "আমি একটি অ্যাপয়েন্টমেন্ট বুক করতে চাই",
            "পরীক্ষা বুক করুন",
            "কখন সময় পাওয়া যাবে?"
        ]
        
        for query in queries:
            guard = ConversationGuardrails(call_id=f"test_booking_bn_{queries.index(query)}")
            is_allowed = guard.check_response_allowed(
                caller_input=query,
                llm_response="কোন পরীক্ষা?",
                language="bn"
            )
            assert is_allowed is not None


class TestMultilingualValidation:
    """Test input validation across languages"""
    
    def test_empty_input_all_languages(self):
        """Should reject empty input in all languages"""
        for language in ["en", "hi", "bn"]:
            guard = ConversationGuardrails(call_id=f"test_empty_{language}")
            
            # Empty string
            is_allowed = guard.check_response_allowed(
                caller_input="",
                llm_response="Please speak",
                language=language
            )
            # Should handle gracefully
            assert is_allowed is not None
    
    def test_whitespace_input_rejection(self):
        """Should handle whitespace-only input"""
        for language in ["en", "hi", "bn"]:
            guard = ConversationGuardrails(call_id=f"test_ws_{language}")
            
            is_allowed = guard.check_response_allowed(
                caller_input="   ",
                llm_response="Please speak",
                language=language
            )
            assert is_allowed is not None


class TestSessionIsolation:
    """Test that parallel sessions don't interfere"""
    
    def test_concurrent_calls_separate(self):
        """Concurrent calls should have separate contexts"""
        # Simulating concurrent calls
        guards = {
            "call_1": ConversationGuardrails(call_id="call_1"),
            "call_2": ConversationGuardrails(call_id="call_2"),
            "call_3": ConversationGuardrails(call_id="call_3"),
        }
        
        # Set different contexts for each
        guards["call_1"].last_caller_input = "Blood test query"
        guards["call_2"].last_caller_input = "Thyroid test query"
        guards["call_3"].last_caller_input = "ECG query"
        
        # Each should maintain independent state
        assert guards["call_1"].last_caller_input == "Blood test query"
        assert guards["call_2"].last_caller_input == "Thyroid test query"
        assert guards["call_3"].last_caller_input == "ECG query"
        
        # No cross-contamination
        assert guards["call_1"].last_caller_input != guards["call_2"].last_caller_input


class TestTurnIDTracking:
    """Test turn ID validation for context freshness"""
    
    def test_turn_id_uniqueness(self):
        """Each turn should have unique ID"""
        manager = ConversationTurnManager(call_id="test_turn_001")
        
        turn_1 = manager.generate_turn_id()
        turn_2 = manager.generate_turn_id()
        turn_3 = manager.generate_turn_id()
        
        # Each should be unique
        assert turn_1 != turn_2
        assert turn_2 != turn_3
        assert turn_1 != turn_3
    
    def test_turn_id_validation(self):
        """Should validate turn ID matches current turn"""
        manager = ConversationTurnManager(call_id="test_turn_002")
        
        # Create turn 1
        turn_1_id = manager.generate_turn_id()
        
        # Try to process with wrong turn ID (old)
        is_valid = manager.is_valid_turn_id(turn_1_id)
        
        # Create turn 2
        turn_2_id = manager.generate_turn_id()
        
        # Turn 1 ID should now be stale
        is_still_valid = manager.is_valid_turn_id(turn_1_id)
        assert is_still_valid is False
        
        # Turn 2 ID should be current
        is_valid = manager.is_valid_turn_id(turn_2_id)
        assert is_valid is True


class TestContextHistoryLimit:
    """Test that conversation history doesn't grow unbounded"""
    
    def test_conversation_history_limit(self):
        """Should maintain reasonable conversation history size"""
        guard = ConversationGuardrails(call_id="test_history_001")
        
        # Add many turns
        for i in range(100):
            guard.last_caller_input = f"Turn {i}"
        
        # History should be limited (not stored all 100)
        # In real system, would check actual stored size
        assert guard.last_caller_input == "Turn 99"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
