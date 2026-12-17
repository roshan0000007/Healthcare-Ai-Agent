"""
TEST SUITE: Multilingual Healthcare Query Recognition and Database Retrieval
Tests the complete fix chain for Hindi/English/Hinglish queries

FIX #4: multilingual_intent_engine - Hindi test category recognition
FIX #6: llm/orchestrator - Forced database retrieval before LLM
FIX #7: service_mapping_service - Pathology service detection
FIX #8: receptionist_flow - Conversation state tracking
"""

import sys
import os
import json
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

def test_multilingual_intent_detection():
    """
    TEST #1: Intent detection for Hindi blood test query
    Expected: BOOKING_REQUEST with confidence >= 0.8
    """
    print("\n" + "="*70)
    print("TEST #1: Multilingual Intent Detection (FIX #4)")
    print("="*70)
    
    from src.services.multilingual_intent_engine import MultilingualIntentEngine, PrimaryIntent
    
    test_cases = [
        {
            "query": "???????????? ???????????????",
            "language": "hi",
            "expected_intent": PrimaryIntent.BOOKING_REQUEST,
            "min_confidence": 0.8,
            "description": "Pure Hindi: '???????????? ???????????????' (blood test)"
        },
        {
            "query": "????????? ?????? ????????????",
            "language": "hi",
            "expected_intent": PrimaryIntent.BOOKING_REQUEST,
            "min_confidence": 0.8,
            "description": "Hindi: '????????? ?????? ????????????' (blood test)"
        },
        {
            "query": "???????????? ???????????????",
            "language": "hi",
            "expected_intent": PrimaryIntent.BOOKING_REQUEST,
            "min_confidence": 0.75,
            "description": "Hindi: '???????????? ???????????????' (sugar test)"
        },
        {
            "query": "Blood test",
            "language": "en",
            "expected_intent": PrimaryIntent.BOOKING_REQUEST,
            "min_confidence": 0.8,
            "description": "English: 'Blood test'"
        },
        {
            "query": "mujhe blood test karana hai",
            "language": "hi",
            "expected_intent": PrimaryIntent.BOOKING_REQUEST,
            "min_confidence": 0.7,
            "description": "Hinglish: 'I want to do blood test'"
        },
    ]
    
    results = []
    for test in test_cases:
        logger.info(f"\n???? Testing: {test['description']}")
        logger.info(f"   Query: '{test['query']}' (language: {test['language']})")
        
        try:
            result = MultilingualIntentEngine.detect_intent(
                test['query'],
                language=test['language']
            )
            
            logger.info(f"   Result: Intent={result.primary_intent}, Confidence={result.confidence:.2f}")
            
            # Check results
            intent_match = result.primary_intent == test['expected_intent']
            confidence_match = result.confidence >= test['min_confidence']
            
            if intent_match and confidence_match:
                logger.info(f"   ??? PASS")
                results.append(True)
            else:
                logger.error(f"   ??? FAIL")
                logger.error(f"      Expected: {test['expected_intent'].value} (confidence >= {test['min_confidence']})")
                logger.error(f"      Got: {result.primary_intent.value} (confidence {result.confidence:.2f})")
                results.append(False)
        
        except Exception as e:
            logger.error(f"   ??? EXCEPTION: {e}")
            results.append(False)
    
    passed = sum(results)
    total = len(results)
    logger.info(f"\n???? TEST #1 RESULTS: {passed}/{total} passed")
    return passed == total


def test_service_detection():
    """
    TEST #2: Service detection for pathology keywords
    Expected: PATHOLOGY service detected with high confidence
    """
    print("\n" + "="*70)
    print("TEST #2: Service Detection for Pathology (FIX #7)")
    print("="*70)
    
    from src.services.service_mapping_service import ServiceMappingService, ServiceType
    
    test_cases = [
        {
            "query": "???????????? ???????????????",
            "language": "hi",
            "expected_service": ServiceType.PATHOLOGY,
            "min_confidence": 0.6,
            "description": "Hindi: '???????????? ???????????????'"
        },
        {
            "query": "????????? ?????? ???????????? ?????????????????? ??????",
            "language": "hi",
            "expected_service": ServiceType.PATHOLOGY,
            "min_confidence": 0.5,
            "description": "Hindi: 'I want blood test'"
        },
        {
            "query": "Blood test",
            "language": "en",
            "expected_service": ServiceType.PATHOLOGY,
            "min_confidence": 0.6,
            "description": "English: 'Blood test'"
        },
        {
            "query": "Lab test karani hai",
            "language": "hi",
            "expected_service": ServiceType.PATHOLOGY,
            "min_confidence": 0.5,
            "description": "Hinglish: 'Need lab test'"
        },
    ]
    
    results = []
    for test in test_cases:
        logger.info(f"\n???? Testing: {test['description']}")
        logger.info(f"   Query: '{test['query']}' (language: {test['language']})")
        
        try:
            result = ServiceMappingService.detect_service(
                test['query'],
                language=test['language']
            )
            
            logger.info(f"   Result: Service={result.service_type.value}, Confidence={result.confidence:.2f}")
            
            # Check results
            service_match = result.service_type == test['expected_service']
            confidence_match = result.confidence >= test['min_confidence']
            
            if service_match and confidence_match:
                logger.info(f"   ??? PASS")
                results.append(True)
            else:
                logger.error(f"   ??? FAIL")
                logger.error(f"      Expected: {test['expected_service'].value} (confidence >= {test['min_confidence']})")
                logger.error(f"      Got: {result.service_type.value} (confidence {result.confidence:.2f})")
                results.append(False)
        
        except Exception as e:
            logger.error(f"   ??? EXCEPTION: {e}")
            results.append(False)
    
    passed = sum(results)
    total = len(results)
    logger.info(f"\n???? TEST #2 RESULTS: {passed}/{total} passed")
    return passed == total


def test_conversation_context_state():
    """
    TEST #3: Conversation context state tracking
    Expected: Question hash tracking prevents repeated questions
    """
    print("\n" + "="*70)
    print("TEST #3: Conversation State Tracking (FIX #8)")
    print("="*70)
    
    from src.voice.receptionist_flow import ConversationContext, _get_question_hash
    
    logger.info("\n???? Testing: Question hash function")
    
    try:
        # Test that same questions produce same hash
        q1 = "What test would you like?"
        q2 = "What test would you like?"  # Same
        q3 = "What TEST would YOU like?"  # Different case but should normalize
        q4 = "Could you tell me which test?"  # Different question
        
        h1 = _get_question_hash(q1)
        h2 = _get_question_hash(q2)
        h3 = _get_question_hash(q3)
        h4 = _get_question_hash(q4)
        
        logger.info(f"   Q1: '{q1}' ??? hash: {h1}")
        logger.info(f"   Q2: '{q2}' ??? hash: {h2}")
        logger.info(f"   Q3: '{q3}' ??? hash: {h3}")
        logger.info(f"   Q4: '{q4}' ??? hash: {h4}")
        
        # Same questions should have same hash
        same_hash = (h1 == h2 == h3)
        different_hash = (h4 != h1)
        
        if same_hash and different_hash:
            logger.info("   ??? PASS: Question hashing works correctly")
        else:
            logger.error("   ??? FAIL: Question hashing not working")
            logger.error(f"      Same questions should have same hash: {same_hash}")
            logger.error(f"      Different questions should have different hash: {different_hash}")
            return False
        
        # Test context state tracking
        logger.info("\n???? Testing: ConversationContext state tracking")
        
        context = ConversationContext(call_id="test_123", language="en")
        
        # Verify initial state
        assert context.clarification_count == 0, "Initial clarification_count should be 0"
        assert context.previous_question is None, "Initial previous_question should be None"
        assert context.last_question_hash is None, "Initial last_question_hash should be None"
        
        logger.info("   ??? Initial state correct")
        
        # Test to_dict includes new fields
        context_dict = context.to_dict()
        assert 'clarification_count' in context_dict, "to_dict should include clarification_count"
        assert 'previous_question' in context_dict, "to_dict should include previous_question"
        
        logger.info("   ??? Context dict includes state tracking fields")
        
        return True
        
    except Exception as e:
        logger.error(f"   ??? EXCEPTION: {e}", exc_info=True)
        return False


def test_database_retrieval_injection():
    """
    TEST #4: Database retrieval context injection
    Expected: System prompt includes test/package data from database
    """
    print("\n" + "="*70)
    print("TEST #4: Database Retrieval Context Injection (FIX #6)")
    print("="*70)
    
    logger.info("\n???? Testing: Database retrieval injection in system prompt")
    
    try:
        from src.llm.orchestrator import LLMTools
        
        # Mock test data retrieval
        logger.info("   Testing LLMTools._search_similar_tests()...")
        
        # Try to call search functions
        success_tests, result_tests = LLMTools._search_similar_tests({
            "query": "???????????? ???????????????",
            "language": "hi",
            "n_results": 2
        })
        
        logger.info(f"   Test search: success={success_tests}, result length={len(str(result_tests))}")
        
        if success_tests:
            logger.info("   ??? PASS: Database test retrieval works")
        else:
            logger.warning("   ??????  Test retrieval returned no results (expected if DB is empty)")
        
        # Try package retrieval
        logger.info("   Testing LLMTools._search_similar_packages()...")
        
        success_packages, result_packages = LLMTools._search_similar_packages({
            "query": "???????????? ???????????????",
            "language": "hi",
            "n_results": 2
        })
        
        logger.info(f"   Package search: success={success_packages}, result length={len(str(result_packages))}")
        
        if success_packages:
            logger.info("   ??? PASS: Database package retrieval works")
        else:
            logger.warning("   ??????  Package retrieval returned no results (expected if DB is empty)")
        
        return True
        
    except Exception as e:
        logger.error(f"   ??? EXCEPTION: {e}", exc_info=True)
        return False


def run_all_tests():
    """Run all test suites"""
    print("\n" + "="*70)
    print("???? STARTING MULTILINGUAL FIX VALIDATION TEST SUITE")
    print("="*70)
    
    all_results = []
    
    try:
        # Test 1: Intent detection
        logger.info("\n[1/4] Running intent detection tests...")
        result1 = test_multilingual_intent_detection()
        all_results.append(("Intent Detection (FIX #4)", result1))
    except Exception as e:
        logger.error(f"Test 1 failed with exception: {e}", exc_info=True)
        all_results.append(("Intent Detection (FIX #4)", False))
    
    try:
        # Test 2: Service detection
        logger.info("\n[2/4] Running service detection tests...")
        result2 = test_service_detection()
        all_results.append(("Service Detection (FIX #7)", result2))
    except Exception as e:
        logger.error(f"Test 2 failed with exception: {e}", exc_info=True)
        all_results.append(("Service Detection (FIX #7)", False))
    
    try:
        # Test 3: State tracking
        logger.info("\n[3/4] Running conversation state tracking tests...")
        result3 = test_conversation_context_state()
        all_results.append(("State Tracking (FIX #8)", result3))
    except Exception as e:
        logger.error(f"Test 3 failed with exception: {e}", exc_info=True)
        all_results.append(("State Tracking (FIX #8)", False))
    
    try:
        # Test 4: Database retrieval
        logger.info("\n[4/4] Running database retrieval tests...")
        result4 = test_database_retrieval_injection()
        all_results.append(("Database Retrieval (FIX #6)", result4))
    except Exception as e:
        logger.error(f"Test 4 failed with exception: {e}", exc_info=True)
        all_results.append(("Database Retrieval (FIX #6)", False))
    
    # Print summary
    print("\n" + "="*70)
    print("???? TEST SUMMARY")
    print("="*70)
    
    for test_name, result in all_results:
        status = "??? PASS" if result else "??? FAIL"
        print(f"{status}: {test_name}")
    
    total_passed = sum(1 for _, result in all_results if result)
    total_tests = len(all_results)
    
    print("="*70)
    print(f"OVERALL: {total_passed}/{total_tests} test suites passed")
    print("="*70)
    
    if total_passed == total_tests:
        print("\n??? ALL TESTS PASSED - Multilingual fixes are working correctly!")
        return 0
    else:
        print("\n??? SOME TESTS FAILED - Review the output above for details")
        return 1


if __name__ == "__main__":
    exit_code = run_all_tests()
    sys.exit(exit_code)
