#!/usr/bin/env python3
"""
Unit Test for Booking Workflow Logic (No Database Required)

Tests the booking state machine and field collection logic without database connectivity
"""

import sys
from pathlib import Path
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.services.booking_state_manager import (
    BookingPhase, BookingState, BookingStateManager, CollectedDetail
)

def test_booking_state_initialization():
    """Test 1: Initialize booking state"""
    print("\n" + "="*80)
    print("TEST 1: Initialize Booking State")
    print("="*80)
    
    try:
        # Create initial state with proper phase for booking workflow
        booking_state = BookingState(
            call_id="test_call_123",
            caller_number="+919876543210",
            tenant_id=1,
            language="en",
            phase=BookingPhase.SERVICE_SELECTION,
            is_new_patient=True
        )
        
        manager = BookingStateManager(booking_state)
        
        # Verify initial state
        assert manager.state.phase == BookingPhase.SERVICE_SELECTION, \
            f"Wrong initial phase: {manager.state.phase.value}"
        
        assert not manager.state.selected_service_id, \
            "Service should not be selected initially"
        
        # Verify next field is service
        next_field = manager.get_next_field_to_collect()
        assert next_field == 'selected_service', \
            f"First field should be 'selected_service', got {next_field}"
        
        print("PASS: Booking state initialized correctly")
        print(f"  - Phase: {manager.state.phase.value}")
        print(f"  - Next field: {next_field}")
        print(f"  - Language: {manager.state.language}")
        return True
    
    except AssertionError as e:
        print(f"FAIL: {e}")
        return False
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def test_field_collection_order():
    """Test 2: Verify correct field collection order"""
    print("\n" + "="*80)
    print("TEST 2: Field Collection Order")
    print("="*80)
    
    try:
        manager = BookingStateManager(
            BookingState(
                call_id="test_call_123",
                caller_number="+919876543210",
                tenant_id=1,
                language="en",
                phase=BookingPhase.SERVICE_SELECTION,
                is_new_patient=True
            )
        )
        
        # Expected field collection order
        expected_order = [
            'selected_service',
            'patient_name',
            'patient_age',
            'patient_gender',
            'preferred_date',
            'preferred_time',
            'collection_mode',
        ]
        
        actual_order = []
        
        for idx in range(10):  # Collect up to 10 fields
            field = manager.get_next_field_to_collect()
            if not field:
                break
            
            actual_order.append(field)
            
            # Simulate collecting the field
            if field == 'selected_service':
                manager.collect_response(field, {
                    'type': 'test',
                    'id': 1,
                    'name': 'Blood Test',
                    'price': 500
                }, idx+1)
            elif field == 'patient_name':
                manager.collect_response(field, 'John Doe', idx+1)
            elif field == 'patient_age':
                manager.collect_response(field, 35, idx+1)
            elif field == 'patient_gender':
                manager.collect_response(field, 'M', idx+1)
            elif field == 'preferred_date':
                manager.collect_response(field, '2026-12-25', idx+1)
            elif field == 'preferred_time':
                manager.collect_response(field, '10:00', idx+1)
            elif field == 'collection_mode':
                manager.collect_response(field, 'center', idx+1)
        
        # Verify order matches
        for i, (expected, actual) in enumerate(zip(expected_order, actual_order)):
            if expected != actual:
                print(f"FAIL: Field {i+1} - expected '{expected}', got '{actual}'")
                return False
        
        print("PASS: Field collection order is correct")
        for i, field in enumerate(actual_order, 1):
            print(f"  {i}. {field}")
        
        return True
    
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def test_service_question():
    """Test 3: Get service question"""
    print("\n" + "="*80)
    print("TEST 3: Get Service Question")
    print("="*80)
    
    try:
        manager = BookingStateManager(
            BookingState(
                call_id="test_call_123",
                caller_number="+919876543210",
                tenant_id=1,
                language="en",
                phase=BookingPhase.SERVICE_SELECTION,
                is_new_patient=True
            )
        )
        
        # Get next question
        question = manager.get_next_question()
        
        assert question is not None, "Question should not be None"
        assert isinstance(question, dict), "Question should be a dict"
        assert question.get('field') == 'selected_service', \
            f"First question should ask for service, got field: {question.get('field')}"
        
        prompt = question.get('prompt', '')
        assert 'service' in prompt.lower() or 'test' in prompt.lower() or 'package' in prompt.lower(), \
            f"Prompt should mention service/test/package: {prompt}"
        
        print("PASS: Service question retrieved correctly")
        print(f"  Field: {question.get('field')}")
        print(f"  Prompt: {prompt}")
        return True
    
    except AssertionError as e:
        print(f"FAIL: {e}")
        return False
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def test_field_prompts():
    """Test 4: All field prompts available"""
    print("\n" + "="*80)
    print("TEST 4: Field Prompts")
    print("="*80)
    
    try:
        manager = BookingStateManager(
            BookingState(
                call_id="test_call_123",
                caller_number="+919876543210",
                tenant_id=1,
                language="en"
            )
        )
        
        # Check all fields have prompts
        required_fields = [
            'selected_service',
            'patient_name',
            'patient_age',
            'patient_gender',
            'preferred_date',
            'preferred_time',
            'collection_mode',
        ]
        
        missing_prompts = []
        for field in required_fields:
            prompt = manager.FIELD_PROMPTS.get(field, {}).get('en')
            if not prompt:
                missing_prompts.append(field)
        
        if missing_prompts:
            print(f"FAIL: Missing prompts for: {missing_prompts}")
            return False
        
        print("PASS: All fields have prompts")
        for field in required_fields:
            prompt = manager.FIELD_PROMPTS.get(field, {}).get('en')
            print(f"  {field}: {prompt[:50]}...")
        
        return True
    
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def test_response_collection():
    """Test 5: Collect responses"""
    print("\n" + "="*80)
    print("TEST 5: Response Collection")
    print("="*80)
    
    try:
        manager = BookingStateManager(
            BookingState(
                call_id="test_call_123",
                caller_number="+919876543210",
                tenant_id=1,
                language="en",
                phase=BookingPhase.SERVICE_SELECTION,
                is_new_patient=True
            )
        )
        
        # Collect service
        success = manager.collect_response(
            'selected_service',
            {
                'type': 'test',
                'id': 1,
                'name': 'Blood Test',
                'price': 500
            },
            1
        )
        
        assert success, "Failed to collect service"
        assert manager.state.selected_service_id == 1, "Service ID not set"
        assert manager.state.selected_service_name == 'Blood Test', "Service name not set"
        
        # Collect name
        success = manager.collect_response('patient_name', 'John Doe', 2)
        assert success, "Failed to collect name"
        assert manager.state.patient_name == 'John Doe', "Name not set"
        
        # Verify details are recorded
        assert 'selected_service' in manager.state.collected_details, \
            "Service not in collected_details"
        assert 'patient_name' in manager.state.collected_details, \
            "Name not in collected_details"
        
        print("PASS: Responses collected successfully")
        print(f"  Collected details: {len(manager.state.collected_details)}")
        for field, detail in manager.state.collected_details.items():
            print(f"    - {field}: {detail.value}")
        
        return True
    
    except AssertionError as e:
        print(f"FAIL: {e}")
        return False
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def test_multilingual_prompts():
    """Test 6: Multilingual prompt support"""
    print("\n" + "="*80)
    print("TEST 6: Multilingual Prompts")
    print("="*80)
    
    try:
        languages = ['en', 'hi', 'bn']
        manager = BookingStateManager(
            BookingState(
                call_id="test_call_123",
                caller_number="+919876543210",
                tenant_id=1,
                language="en",
                phase=BookingPhase.SERVICE_SELECTION,
                is_new_patient=True
            )
        )
        
        all_ok = True
        for lang in languages:
            # Check service prompt exists
            prompt = manager.FIELD_PROMPTS.get('selected_service', {}).get(lang)
            if not prompt:
                print(f"  FAIL: Missing {lang} prompt for selected_service")
                all_ok = False
            else:
                try:
                    # Try to print, but handle Unicode errors
                    print(f"  OK: {lang} - {prompt[:40]}...")
                except UnicodeEncodeError:
                    # Windows console encoding issue - this is OK, the prompt exists
                    print(f"  OK: {lang} - [prompt exists, {len(prompt)} chars]")
        
        if not all_ok:
            return False
        
        print("PASS: All multilingual prompts available")
        return True
    
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def main():
    """Run all tests"""
    print("\n")
    print("*" * 80)
    print(" BOOKING STATE MACHINE - UNIT TESTS (No Database Required)")
    print("*" * 80)
    
    tests = [
        ("Test 1: Booking State Initialization", test_booking_state_initialization),
        ("Test 2: Field Collection Order", test_field_collection_order),
        ("Test 3: Service Question", test_service_question),
        ("Test 4: Field Prompts", test_field_prompts),
        ("Test 5: Response Collection", test_response_collection),
        ("Test 6: Multilingual Prompts", test_multilingual_prompts),
    ]
    
    results = []
    for test_name, test_func in tests:
        result = test_func()
        results.append((test_name, result))
    
    # Print summary
    print("\n" + "="*80)
    print(" TEST SUMMARY")
    print("="*80 + "\n")
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "PASS" if result else "FAIL"
        symbol = "[OK]" if result else "[XX]"
        print(f"{symbol} {test_name}: {status}")
    
    print(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n*** ALL TESTS PASSED ***")
        print("\nBooking state machine is working correctly!")
        print("Ready for integration testing with database and LLM.")
    else:
        print(f"\n*** {total - passed} TEST(S) FAILED ***")
    
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
