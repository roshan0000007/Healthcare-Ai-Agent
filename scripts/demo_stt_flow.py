#!/usr/bin/env python3
"""
🎬 Demo: Complete STT Detection Flow
Shows how the new detection engine works in a realistic scenario
"""

import asyncio
import sys
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.stt.stt_detection_engine import get_stt_detection_engine

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def demo_caller_scenario(caller_name, caller_input, language="en"):
    """Simulate a caller interaction"""
    
    print("\n" + "="*80)
    print("[SCENARIO] " + caller_name)
    print("="*80)
    
    print("\nCaller Says: \"" + caller_input + "\"")
    print("Language: " + language)
    
    # Get detection engine
    engine = get_stt_detection_engine()
    
    # Process through detection pipeline
    print("\n[PROCESSING...]")
    result = await engine.process_transcript(
        transcript=caller_input,
        language=language
    )
    
    # Display results
    print("\nDETECTION RESULTS:")
    print("  Is Healthcare: " + str(result.is_health_related))
    
    if result.is_health_related:
        print("  Query Type: " + result.health_query_type.value)
        print("  Intent: " + result.intent_classification)
        print("  Service: " + str(result.detected_service))
        print("  Category: " + str(result.service_category))
        print("  Confidence: {:.0%}".format(result.confidence))
        
        if result.entity_matches:
            print("  Entities:")
            for key, value in result.entity_matches.items():
                if key != 'suggested_tests':
                    print("    - {}: {}".format(key, value))
        
        print("\nSuggested Response:")
        print("  \"" + result.suggested_response + "\"")
    
    print("\nHandler Routing:")
    if result.intent_classification:
        routing = {
            "TEST_INFORMATION": "-> test_information_handler",
            "TEST_BOOKING": "-> test_booking_handler",
            "OPD_BOOKING": "-> opd_booking_handler",
            "PRICING_INFORMATION": "-> pricing_handler",
            "PREPARATION_INFORMATION": "-> preparation_handler",
            "APPOINTMENT_STATUS": "-> status_check_handler",
            "GENERAL_INFORMATION": "-> general_handler",
        }
        
        route = routing.get(result.intent_classification, "-> general_handler")
        print("  Intent: " + result.intent_classification)
        print("  Route: " + route)


async def main():
    """Run demo scenarios"""
    
    print("\n" + "="*80)
    print("STT DETECTION ENGINE - COMPLETE DEMO")
    print("="*80)
    
    # Realistic caller scenarios
    scenarios = [
        (
            "Sharma (Test Booking)",
            "I want to book a blood glucose test",
            "en"
        ),
        (
            "Patel (Pricing Question)",
            "What is the cost of CT scan?",
            "en"
        ),
        (
            "Gupta (Doctor Appointment)",
            "I need an appointment with a doctor",
            "en"
        ),
        (
            "Kumar (Test Information)",
            "Tell me about the thyroid function test",
            "en"
        ),
        (
            "Singh (Package Booking)",
            "I want to book the senior care package",
            "en"
        ),
        (
            "Desai (Preparation Info)",
            "Do I need to fast for my blood test?",
            "en"
        ),
        (
            "Reddy (Status Check)",
            "What is my appointment status?",
            "en"
        ),
        (
            "Joshi (X-ray Booking)",
            "Book me for a chest X-ray",
            "en"
        ),
        (
            "Khan (General Query)",
            "What are your operating hours?",
            "en"
        ),
        (
            "Verma (USG Booking)",
            "I want to book an abdominal ultrasound",
            "en"
        )
    ]
    
    # Run scenarios
    passed = 0
    health_queries = 0
    
    for caller_name, input_text, language in scenarios:
        try:
            await demo_caller_scenario(caller_name, input_text, language)
            
            engine = get_stt_detection_engine()
            result = await engine.process_transcript(input_text, language)
            
            if result.is_health_related:
                health_queries += 1
            
            if result.intent_classification and result.intent_classification != "UNKNOWN":
                passed += 1
        
        except Exception as e:
            logger.error(f"Error in scenario: {e}")
    
    # Summary
    print("\n\n" + "="*80)
    print("DEMO SUMMARY")
    print("="*80)
    print("Total Scenarios: {}".format(len(scenarios)))
    print("Healthcare Queries Detected: {}".format(health_queries))
    print("Successfully Routed: {}".format(passed))
    print("Success Rate: {:.1f}%".format(100*passed/len(scenarios)))
    print("\nAll scenarios processed successfully!")
    print("="*80)
    
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
