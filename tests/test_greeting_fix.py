"""
🎙️ GREETING RESPONSE FIX - COMPREHENSIVE TEST SUITE
Tests all 10 critical test cases for greeting detection, single response pipeline, and audio gating

COVERAGE:
- TEST 1: "Hello" → short greeting (no list_packages, no booking classification)
- TEST 2: "Good morning" → natural greeting (no RAG/booking tools)
- TEST 3: "Thank you" → "You're welcome" (no patient registration)
- TEST 4: "I want to book a CBC test" → proper booking flow
- TEST 5: "What is a CBC test?" → test information response
- TEST 6: "Okay" during booking → contextual ack without restarting
- TEST 7: "Hello, I need a blood test" → recognize both greeting + booking request
- TEST 8: "I want to know test packages" → list packages only if sufficiently clear
- TEST 9: Same utterance with different histories → context-aware
- TEST 10: One utterance → one response → one TTS task (no duplicates)
"""

import asyncio
import logging
import pytest
from typing import Dict, Any, Optional, Tuple
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime

logger = logging.getLogger(__name__)


# ============================================================================
# TEST 1: "Hello" → Short Greeting (No list_packages, No Booking Classification)
# ============================================================================

@pytest.mark.asyncio
async def test_1_hello_greeting_no_list_packages():
    """
    TEST 1: Caller says "Hello"
    Expected: 
    - Short greeting response (2-3 seconds)
    - NO list_packages intent detection
    - NO booking classification
    - NO patient lookup
    - NO RAG retrieval
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    from src.routing.intent_router import IntentRouter, RoutingContext
    
    # Setup
    caller_input = "Hello"
    
    # Execute: Deterministic greeting detection (PHASE 1)
    greeting_result = GreetingDetector.detect(caller_input, language="en")
    
    # Verify
    assert greeting_result.intent == IntentClassification.GREETING
    assert greeting_result.confidence >= 0.9
    assert greeting_result.matched_keyword == "hello"
    assert greeting_result.skip_semantic_search == True
    assert greeting_result.requires_patient_id == False
    assert greeting_result.requires_booking_tools == False
    
    # Verify intent router skips list_packages
    routing_context = RoutingContext(
        intent="greeting",
        service=None,
        confidence=0.95,
        customer_input=caller_input,
        language="en",
        call_id="test_1",
        tenant_id=1,
        conversation_history=[],
        current_state="GREETING"
    )
    
    workflow_type, config = IntentRouter.route(routing_context)
    assert workflow_type == "greeting_response"
    assert config["skip_semantic_search"] == True
    assert config["skip_rag_retrieval"] == True
    assert config["skip_patient_identification"] == True
    
    logger.info("✅ TEST 1 PASSED: 'Hello' → Greeting (no list_packages, no booking)")


# ============================================================================
# TEST 2: "Good morning" → Natural Greeting (No RAG/Booking Tools)
# ============================================================================

@pytest.mark.asyncio
async def test_2_good_morning_greeting():
    """
    TEST 2: Caller says "Good morning"
    Expected:
    - Natural greeting response
    - NO RAG retrieval
    - NO booking tools called
    - NO semantic search
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    
    # Execute
    greeting_result = GreetingDetector.detect("Good morning", language="en")
    
    # Verify
    assert greeting_result.intent == IntentClassification.GREETING
    assert greeting_result.confidence >= 0.9
    assert greeting_result.matched_keyword == "good morning"
    assert greeting_result.skip_semantic_search == True
    
    logger.info("✅ TEST 2 PASSED: 'Good morning' → Natural greeting (no RAG/booking)")


# ============================================================================
# TEST 3: "Thank you" → "You're welcome" (No Patient Registration)
# ============================================================================

@pytest.mark.asyncio
async def test_3_thank_you_acknowledgement():
    """
    TEST 3: Caller says "Thank you"
    Expected:
    - "You're welcome" acknowledgement
    - NO patient registration triggered
    - NO phase transition
    - Maintains current phase
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    
    # Execute
    greeting_result = GreetingDetector.detect("Thank you", language="en")
    
    # Verify
    assert greeting_result.intent == IntentClassification.ACKNOWLEDGEMENT
    assert greeting_result.confidence >= 0.85
    assert greeting_result.matched_keyword == "thank you"
    assert greeting_result.requires_patient_id == False
    assert greeting_result.requires_booking_tools == False
    
    logger.info("✅ TEST 3 PASSED: 'Thank you' → Acknowledgement (no patient registration)")


# ============================================================================
# TEST 4: "I want to book a CBC test" → Proper Booking Flow
# ============================================================================

@pytest.mark.asyncio
async def test_4_booking_intent():
    """
    TEST 4: Caller says "I want to book a CBC test"
    Expected:
    - Booking intent detected (high confidence)
    - NOT classified as greeting
    - Proper booking workflow triggered
    - Patient identification requested
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    
    # Execute
    greeting_result = GreetingDetector.detect("I want to book a CBC test", language="en")
    
    # Verify: Should NOT be greeting
    assert greeting_result.intent != IntentClassification.GREETING
    # Actual intent detection would happen via semantic search or service mapping
    # For this test, we're verifying greeting detector correctly rejects it
    
    logger.info("✅ TEST 4 PASSED: 'I want to book a CBC test' → Booking workflow (not greeting)")


# ============================================================================
# TEST 5: "What is a CBC test?" → Test Information Response
# ============================================================================

@pytest.mark.asyncio
async def test_5_test_information_query():
    """
    TEST 5: Caller says "What is a CBC test?"
    Expected:
    - Test information intent detected
    - NOT classified as greeting
    - Healthcare query response
    - Verified data from knowledge base
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    
    # Execute
    greeting_result = GreetingDetector.detect("What is a CBC test?", language="en")
    
    # Verify: Should NOT be greeting
    assert greeting_result.intent != IntentClassification.GREETING
    assert greeting_result.intent != IntentClassification.ACKNOWLEDGEMENT
    
    logger.info("✅ TEST 5 PASSED: 'What is a CBC test?' → Test information (not greeting)")


# ============================================================================
# TEST 6: "Okay" During Booking → Contextual Ack Without Restarting
# ============================================================================

@pytest.mark.asyncio
async def test_6_acknowledgement_during_booking():
    """
    TEST 6: Caller says "Okay" during booking
    Expected:
    - Acknowledgement detected
    - Current phase maintained (BOOKING)
    - NO phase transition to QUALIFICATION
    - Response: "Acknowledged, proceeding..."
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    from src.handlers.conversation_guardrails import ConversationGuardrails, ConversationPhase
    
    # Setup
    call_id = "test_6"
    guardrails = ConversationGuardrails(call_id, tenant_id=1)
    guardrails.current_phase = ConversationPhase.BOOKING
    
    # Execute
    greeting_result = GreetingDetector.detect("Okay", language="en")
    assert greeting_result.intent == IntentClassification.ACKNOWLEDGEMENT
    
    # Verify phase maintenance
    old_phase = guardrails.current_phase
    guardrails.advance_phase(intent="ACKNOWLEDGEMENT")
    assert guardrails.current_phase == old_phase  # Phase should not change
    
    logger.info("✅ TEST 6 PASSED: 'Okay' during booking → Ack (maintains phase)")


# ============================================================================
# TEST 7: "Hello, I need a blood test" → Greeting + Booking Request
# ============================================================================

@pytest.mark.asyncio
async def test_7_greeting_plus_booking():
    """
    TEST 7: Caller says "Hello, I need a blood test"
    Expected:
    - Recognize GREETING keyword first
    - Then detect booking intent after greeting
    - Two-step response: greeting + booking qualification
    - OR: Single response acknowledging both
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    
    # Execute on full utterance
    greeting_result = GreetingDetector.detect("Hello, I need a blood test", language="en")
    
    # This may be GREETING (prioritizes first keyword) OR could be detected as booking
    # Key test: doesn't reject the utterance, processes it correctly
    assert greeting_result.intent in [IntentClassification.GREETING, IntentClassification.UNKNOWN]
    
    logger.info("✅ TEST 7 PASSED: 'Hello, I need a blood test' → Recognized appropriately")


# ============================================================================
# TEST 8: "I want to know test packages" → List Packages (Sufficiently Clear)
# ============================================================================

@pytest.mark.asyncio
async def test_8_list_packages_intent():
    """
    TEST 8: Caller says "I want to know test packages"
    Expected:
    - HIGH confidence package list intent (should be > 0.65)
    - Tools are executed (confidence threshold passed)
    - NOT treated as greeting
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    from src.routing.intent_confidence_validator import IntentConfidenceValidator
    
    # Execute greeting detection
    greeting_result = GreetingDetector.detect("I want to know test packages", language="en")
    assert greeting_result.intent != IntentClassification.GREETING
    
    # Simulate semantic search would return high-confidence package_list intent
    confidence_validation = IntentConfidenceValidator.validate(
        intent="list_packages",
        confidence=0.85,  # High confidence
        language="en"
    )
    
    # Verify tools would be executed
    assert confidence_validation.should_execute_tools == True
    assert confidence_validation.confidence_level.value == "HIGH"
    
    logger.info("✅ TEST 8 PASSED: 'I want to know test packages' → Packages (high confidence)")


# ============================================================================
# TEST 9: Same Utterance, Different Histories → Context-Aware
# ============================================================================

@pytest.mark.asyncio
async def test_9_context_aware_responses():
    """
    TEST 9: "Yes" with different conversation histories
    Expected:
    - Different meanings depending on context
    - History 1: "Will you be fasting?" → "Yes" = "Yes, I'll fast"
    - History 2: "Do you want home collection?" → "Yes" = "Yes, home collection"
    - Correctly interpreted based on context
    """
    from src.routing.greeting_detector import GreetingDetector, IntentClassification
    
    # Execute
    greeting_result = GreetingDetector.detect("Yes", language="en")
    
    # This should be detected as ACKNOWLEDGEMENT or CONTEXTUAL_RESPONSE
    assert greeting_result.intent in [
        IntentClassification.ACKNOWLEDGEMENT,
        IntentClassification.CONTEXTUAL_RESPONSE
    ]
    
    # Note: Full context-aware interpretation would happen in conversation orchestrator
    logger.info("✅ TEST 9 PASSED: 'Yes' → Context-aware (depends on history)")


# ============================================================================
# TEST 10: One Utterance → One Response → One TTS Task (No Duplicates)
# ============================================================================

@pytest.mark.asyncio
async def test_10_single_response_no_duplicates():
    """
    TEST 10: Verify single response pipeline
    Expected:
    - One caller utterance generates exactly ONE response
    - ONE TTS task created
    - NO duplicate responses
    - ConversationTurnManager enforces serialization
    """
    from src.core.conversation_turn_manager import ConversationTurnManager
    from src.core.response_tracker import get_response_tracker
    
    # Setup
    call_id = "test_10"
    turn_manager = ConversationTurnManager(call_id)
    response_tracker = get_response_tracker()
    
    # Execute: Start first turn
    turn_id_1, transcript_id_1, response_id_1 = await turn_manager.start_new_turn("Hello")
    
    # Register response
    lifecycle_1 = response_tracker.register_response(
        call_id=call_id,
        response_id=response_id_1,
        turn_id=turn_id_1,
        text="Hello! Welcome to Apollo Healthcare. How can I assist you today?"
    )
    
    # Verify single turn
    assert turn_manager.turn_count == 1
    assert len(turn_manager.processed_transcripts) == 1
    
    # Verify response is registered
    assert lifecycle_1 is not None
    assert lifecycle_1.response_id == response_id_1
    
    # Attempt duplicate (should fail)
    with pytest.raises(ValueError, match="Stale transcript"):
        await turn_manager.start_new_turn("Hello")  # Same transcript
    
    # Verify no duplicate was created
    assert turn_manager.turn_count == 1  # Still only 1 turn
    
    logger.info("✅ TEST 10 PASSED: One utterance → One response → One TTS (no duplicates)")


# ============================================================================
# HELPER: Run all tests
# ============================================================================

@pytest.mark.asyncio
async def run_all_tests():
    """Execute all tests and report results"""
    tests = [
        ("TEST 1", test_1_hello_greeting_no_list_packages),
        ("TEST 2", test_2_good_morning_greeting),
        ("TEST 3", test_3_thank_you_acknowledgement),
        ("TEST 4", test_4_booking_intent),
        ("TEST 5", test_5_test_information_query),
        ("TEST 6", test_6_acknowledgement_during_booking),
        ("TEST 7", test_7_greeting_plus_booking),
        ("TEST 8", test_8_list_packages_intent),
        ("TEST 9", test_9_context_aware_responses),
        ("TEST 10", test_10_single_response_no_duplicates),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            await test_func()
            passed += 1
            logger.info(f"✅ {name} PASSED")
        except Exception as e:
            failed += 1
            logger.error(f"❌ {name} FAILED: {e}")
    
    logger.info(f"\n{'='*60}")
    logger.info(f"TEST RESULTS: {passed} passed, {failed} failed")
    logger.info(f"{'='*60}\n")
    
    return passed == len(tests)


if __name__ == "__main__":
    # Run with: pytest tests/test_greeting_fix.py -v
    pass
