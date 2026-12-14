#!/usr/bin/env python3
"""
🧪 Test STT Detection Engine
Tests the complete healthcare query detection pipeline
"""

import asyncio
import sys
import logging
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.stt.stt_detection_engine import (
    get_stt_detection_engine,
    HealthQueryType,
    HealthcareServiceDatabase,
    HealthcareQueryDetector,
    HealthQueryClassifier
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Test cases
TEST_CASES = [
    # Healthcare queries - should be detected
    {
        'text': 'I want to book a blood test',
        'language': 'en',
        'expected_health': True,
        'expected_service': 'Complete Blood Count'
    },
    {
        'text': 'What is the cost of CT scan?',
        'language': 'en',
        'expected_health': True,
        'expected_service': 'CT Scan'
    },
    {
        'text': 'I need an appointment with a doctor',
        'language': 'en',
        'expected_health': True,
        'expected_service': 'General Consultation'
    },
    {
        'text': 'Tell me about thyroid function test',
        'language': 'en',
        'expected_health': True,
        'expected_service': 'Thyroid Function Test'
    },
    {
        'text': 'Do I need to fast for blood glucose test?',
        'language': 'en',
        'expected_health': True,
        'expected_service': 'Blood Glucose Test'
    },
    {
        'text': 'What packages do you have?',
        'language': 'en',
        'expected_health': True,
        'expected_service': None  # Package inquiry
    },
    {
        'text': 'I want to book the senior care package',
        'language': 'en',
        'expected_health': True,
        'expected_service': "Senior Care Package"
    },
    {
        'text': 'What is your location?',
        'language': 'en',
        'expected_health': False,
        'expected_service': None
    },
    {
        'text': 'Book me for X-ray',
        'language': 'en',
        'expected_health': True,
        'expected_service': 'X-Ray'
    },
    {
        'text': 'मुझे CBC test करवानी है',
        'language': 'hi',
        'expected_health': True,
        'expected_service': None  # Hindi query
    }
]


async def test_detection_engine():
    """Test the complete detection engine"""
    logger.info("=" * 80)
    logger.info("🧪 Testing STT Detection Engine")
    logger.info("=" * 80)
    
    engine = get_stt_detection_engine()
    passed = 0
    failed = 0
    
    for i, test_case in enumerate(TEST_CASES, 1):
        logger.info(f"\n[TEST {i}] Testing: '{test_case['text']}'")
        
        try:
            result = await engine.process_transcript(
                transcript=test_case['text'],
                language=test_case['language']
            )
            
            # Check health detection
            health_match = result.is_health_related == test_case['expected_health']
            status = "✅ PASS" if health_match else "❌ FAIL"
            
            logger.info(f"  {status} - Health detection")
            logger.info(f"      Expected: {test_case['expected_health']}, Got: {result.is_health_related}")
            
            if result.is_health_related:
                logger.info(f"      Query type: {result.health_query_type.value}")
                logger.info(f"      Service: {result.detected_service}")
                logger.info(f"      Category: {result.service_category}")
                logger.info(f"      Confidence: {result.confidence:.2f}")
                logger.info(f"      Intent: {result.intent_classification}")
                
                if result.entity_matches:
                    logger.info(f"      Entities: {result.entity_matches}")
            
            if health_match:
                passed += 1
            else:
                failed += 1
        
        except Exception as e:
            logger.error(f"  ❌ FAIL - Exception: {e}", exc_info=True)
            failed += 1
    
    logger.info("\n" + "=" * 80)
    logger.info(f"Results: {passed} passed, {failed} failed")
    logger.info("=" * 80)
    
    return passed, failed


def test_service_database():
    """Test service database"""
    logger.info("\n" + "=" * 80)
    logger.info("🗄️ Testing Service Database")
    logger.info("=" * 80)
    
    db = HealthcareServiceDatabase()
    
    # Test exact match
    logger.info("\n[Test 1] Exact test match:")
    test = db.find_test_by_name("CBC")
    logger.info(f"  Input: 'CBC'")
    logger.info(f"  Found: {test['name'] if test else 'None'}")
    
    # Test alias match
    logger.info("\n[Test 2] Alias match:")
    test = db.find_test_by_name("blood sugar")
    logger.info(f"  Input: 'blood sugar'")
    logger.info(f"  Found: {test['name'] if test else 'None'}")
    
    # Test package match
    logger.info("\n[Test 3] Package match:")
    pkg = db.find_package_by_name("senior care")
    logger.info(f"  Input: 'senior care'")
    logger.info(f"  Found: {pkg['name'] if pkg else 'None'}")
    
    # Test similar tests
    logger.info("\n[Test 4] Similar tests:")
    keywords = ['blood', 'test', 'glucose']
    similar = db.find_similar_tests(keywords)
    logger.info(f"  Keywords: {keywords}")
    logger.info(f"  Found {len(similar)} matches:")
    for test in similar[:3]:
        logger.info(f"    - {test['name']} (score: {test['match_score']})")


def test_query_detector():
    """Test healthcare query detector"""
    logger.info("\n" + "=" * 80)
    logger.info("🔍 Testing Healthcare Query Detector")
    logger.info("=" * 80)
    
    test_queries = [
        "I want to book a blood test",
        "What is the cost?",
        "Tell me the weather",
        "Do I need to fast?"
    ]
    
    for query in test_queries:
        is_health, keywords = HealthcareQueryDetector.is_health_related(query)
        logger.info(f"\nQuery: '{query}'")
        logger.info(f"  Health-related: {is_health}")
        logger.info(f"  Keywords: {keywords}")


def test_query_classifier():
    """Test healthcare query classifier"""
    logger.info("\n" + "=" * 80)
    logger.info("🏷️ Testing Healthcare Query Classifier")
    logger.info("=" * 80)
    
    test_queries = [
        "Book me a blood test",
        "What is CBC?",
        "Cost of ultrasound?",
        "Doctor appointment",
        "My appointment status"
    ]
    
    for query in test_queries:
        query_type, confidence = HealthQueryClassifier.classify(query)
        logger.info(f"\nQuery: '{query}'")
        logger.info(f"  Type: {query_type.value}")
        logger.info(f"  Confidence: {confidence:.2f}")


async def main():
    """Run all tests"""
    
    # Test database
    test_service_database()
    
    # Test detector
    test_query_detector()
    
    # Test classifier
    test_query_classifier()
    
    # Test full detection engine
    passed, failed = await test_detection_engine()
    
    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("📊 Test Summary")
    logger.info("=" * 80)
    logger.info(f"Total tests run: {len(TEST_CASES)}")
    logger.info(f"Passed: {passed}")
    logger.info(f"Failed: {failed}")
    logger.info(f"Success rate: {100*passed/(passed+failed):.1f}%")
    
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
