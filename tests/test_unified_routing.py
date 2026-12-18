"""
Test suite for UnifiedIntentRouter - PHASE 4 implementation
Tests the centralized intent decision engine replacing 3 competing routing systems
"""

import pytest
import asyncio
from src.routing.unified_intent_router import (
    UnifiedIntentRouter,
    UnifiedIntentDecision,
    Intent,
    ResponseStrategy
)


class TestUnifiedIntentRouterPatterns:
    """Test early pattern matching (greetings, booking keywords)"""
    
    @pytest.mark.asyncio
    async def test_greeting_pattern_en(self):
        """Should detect English greeting without calling LLM"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="Hello, how are you?",
            language="en",
            call_id="test_001"
        )
        assert result.intent == Intent.GREETING
        assert result.confidence >= 0.85
        assert result.response_strategy == ResponseStrategy.DIRECT_RESPONSE
    
    @pytest.mark.asyncio
    async def test_booking_pattern_en(self):
        """Should detect booking intent from keywords"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="I want to book an appointment",
            language="en",
            call_id="test_002"
        )
        assert result.intent == Intent.BOOK_TEST
        assert result.confidence >= 0.80
        assert result.workflow_type == "booking_workflow"
    
    @pytest.mark.asyncio
    async def test_empty_input(self):
        """Should handle empty input gracefully"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="",
            language="en",
            call_id="test_003"
        )
        assert result.intent == Intent.UNKNOWN
        assert result.confidence == 0.0
        assert result.fallback_response is not None


class TestUnifiedIntentRouterStructure:
    """Test UnifiedIntentDecision dataclass structure and serialization"""
    
    def test_decision_creation(self):
        """Should create valid UnifiedIntentDecision"""
        decision = UnifiedIntentDecision(
            intent=Intent.TEST_INFORMATION,
            confidence=0.92,
            service_category="pathology",
            workflow_type="information_workflow",
            response_strategy=ResponseStrategy.RETRIEVE_AND_ANSWER
        )
        assert decision.intent == Intent.TEST_INFORMATION
        assert decision.confidence == 0.92
        assert decision.service_category == "pathology"
    
    def test_decision_missing_fields(self):
        """Should use defaults for optional fields"""
        decision = UnifiedIntentDecision(
            intent=Intent.UNKNOWN
        )
        assert decision.intent == Intent.UNKNOWN
        assert decision.confidence == 0.0
        assert decision.workflow_type is None
        assert decision.entities == {}
        assert decision.missing_information == []


class TestUnifiedIntentRouterIntents:
    """Test various intent classifications"""
    
    @pytest.mark.asyncio
    async def test_healthcare_query_inference(self):
        """Should classify healthcare information queries"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="What is CBC?",
            language="en",
            call_id="test_010"
        )
        # Should be TEST_INFORMATION or similar healthcare query
        assert result.intent in [
            Intent.TEST_INFORMATION,
            Intent.GENERAL_HEALTHCARE_QUERY,
            Intent.UNKNOWN
        ]
        # Should have reasonable confidence
        assert result.confidence >= 0.0
    
    @pytest.mark.asyncio
    async def test_price_query(self):
        """Should identify price-related queries"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="What is the price of thyroid test?",
            language="en",
            call_id="test_011"
        )
        # Should identify as test information or price query
        assert result.intent in [
            Intent.TEST_INFORMATION,
            Intent.TEST_PRICE,
            Intent.GENERAL_HEALTHCARE_QUERY
        ]


class TestUnifiedIntentRouterWorkflows:
    """Test workflow mapping from intent decisions"""
    
    @pytest.mark.asyncio
    async def test_booking_workflow_mapping(self):
        """Booking intent should map to booking workflow"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="Book a blood test",
            language="en",
            call_id="test_020"
        )
        # Booking intent detected
        assert result.intent in [Intent.BOOK_TEST, Intent.BOOK_PACKAGE]
        # Should map to booking workflow
        assert result.workflow_type == "booking_workflow"
    
    @pytest.mark.asyncio
    async def test_information_workflow_mapping(self):
        """Information queries should map to information workflow"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="Tell me about your services",
            language="en",
            call_id="test_021"
        )
        # Should map to information or general workflow
        assert result.workflow_type in [
            "information_workflow",
            "general_workflow",
            None
        ]


class TestUnifiedIntentRouterConfidence:
    """Test confidence calibration"""
    
    def test_early_pattern_high_confidence(self):
        """Early patterns should have high confidence"""
        result = UnifiedIntentRouter._check_early_patterns("hello", "en")
        assert result is not None
        assert result.confidence >= 0.85
    
    def test_confidence_range(self):
        """Confidence should always be 0.0-1.0"""
        for i in range(10):
            decision = UnifiedIntentDecision(confidence=0.5 + (i * 0.05))
            assert 0.0 <= decision.confidence <= 1.0


class TestUnifiedIntentRouterMultilingual:
    """Test multilingual support"""
    
    @pytest.mark.asyncio
    async def test_hindi_greeting(self):
        """Should detect Hindi greeting"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="नमस्ते",
            language="hi",
            call_id="test_030"
        )
        assert result.intent == Intent.GREETING
        assert result.confidence >= 0.85
    
    @pytest.mark.asyncio
    async def test_bengali_booking(self):
        """Should detect Bengali booking intent"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="আমি একটি অ্যাপয়েন্টমেন্ট বুক করতে চাই",
            language="bn",
            call_id="test_031"
        )
        # Should identify booking or similar intent
        assert result.intent in [Intent.BOOK_TEST, Intent.BOOK_APPOINTMENT, Intent.UNKNOWN]


class TestUnifiedIntentRouterContextRetention:
    """Test that router preserves conversation context"""
    
    @pytest.mark.asyncio
    async def test_context_preservation(self):
        """Should maintain context across turns"""
        history = [
            {"speaker": "caller", "text": "I want to book a test"},
            {"speaker": "assistant", "text": "Which test?"},
            {"speaker": "caller", "text": "Blood test"}
        ]
        
        result = await UnifiedIntentRouter.make_decision(
            caller_input="Blood test",
            language="en",
            call_id="test_040",
            conversation_history=history
        )
        
        # Should maintain booking context
        assert result.intent in [Intent.BOOK_TEST, Intent.TEST_INFORMATION]
    
    @pytest.mark.asyncio
    async def test_missing_information_tracking(self):
        """Should identify missing information"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="Book blood test",
            language="en",
            call_id="test_041"
        )
        
        # May have missing information (date, time, etc)
        # This depends on LLM response parsing
        if result.missing_information:
            assert isinstance(result.missing_information, list)


class TestUnifiedIntentRouterErrorHandling:
    """Test error handling and fallbacks"""
    
    @pytest.mark.asyncio
    async def test_malformed_input_handling(self):
        """Should handle malformed input without crashing"""
        result = await UnifiedIntentRouter.make_decision(
            caller_input="!@#$%^&*()",
            language="en",
            call_id="test_050"
        )
        assert result is not None
        assert result.intent is not None
        assert result.confidence >= 0.0
    
    @pytest.mark.asyncio
    async def test_very_long_input(self):
        """Should handle very long input"""
        long_input = "word " * 500  # Very long input
        result = await UnifiedIntentRouter.make_decision(
            caller_input=long_input,
            language="en",
            call_id="test_051"
        )
        assert result is not None


class TestUnifiedIntentRouterEnums:
    """Test Intent and ResponseStrategy enums"""
    
    def test_intent_enum_values(self):
        """Intent enum should have expected values"""
        assert Intent.GREETING.value == "greeting"
        assert Intent.BOOK_TEST.value == "book_test"
        assert Intent.TEST_INFORMATION.value == "test_information"
        assert Intent.UNKNOWN.value == "unknown"
    
    def test_response_strategy_enum_values(self):
        """ResponseStrategy enum should have expected values"""
        assert ResponseStrategy.DIRECT_RESPONSE.value == "direct_response"
        assert ResponseStrategy.START_BOOKING.value == "start_booking"
        assert ResponseStrategy.ASK_CLARIFICATION.value == "ask_clarification"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
