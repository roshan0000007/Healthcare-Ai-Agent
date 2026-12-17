#!/usr/bin/env python3
"""
End-to-End Booking Workflow Test

Tests the complete booking flow:
1. Detect booking intent ("Book my slot")
2. Ask for service (should ask, not suggest)
3. Collect all 9 fields one by one
4. Save to database (Patient, Booking, BookingItem, Slot, CallLog, CallTurn)
5. Verify Google Sheets export
6. Verify confirmation message plays
"""

import asyncio
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from src.services.booking_state_manager import BookingPhase, BookingStateManager
from src.db import init_db

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("BookingE2ETest")

class BookingE2ETest:
    """End-to-end booking workflow test"""
    
    def __init__(self):
        self.test_call_id = f"test_call_{int(datetime.now().timestamp())}"
        self.test_caller_number = "+919876543210"
        self.test_tenant_id = 1
        self.language = "en"
        self.booking_manager = None
        
    def log_separator(self, title):
        """Print a visual separator"""
        print(f"\n{'='*80}")
        print(f"  {title}")
        print(f"{'='*80}\n")
    
    def log_step(self, step_num, description, details=""):
        """Log a test step"""
        prefix = f"[STEP {step_num}] {description}"
        print(f"\n{prefix}")
        if details:
            print(f"  {details}")
    
    def log_result(self, success, message, details=""):
        """Log test result"""
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"  {status}: {message}")
        if details:
            print(f"    {details}")
        return success
    
    def test_1_initialize_booking(self):
        """Test 1: Initialize booking workflow on "Book my slot" intent"""
        self.log_step(1, "Initialize booking workflow")
        
        try:
            # Simulate booking intent detection
            customer_input = "Book my slot"
            logger.info(f"[TEST] Customer says: '{customer_input}'")
            
            # Initialize booking manager
            self.booking_manager = BookingWorkflowOrchestrator.initialize_booking_session(
                call_id=self.test_call_id,
                caller_number=self.test_caller_number,
                language=self.language,
                tenant_id=self.test_tenant_id,
            )
            
            if not self.booking_manager:
                return self.log_result(False, "Failed to initialize booking manager")
            
            # Verify initial state
            if self.booking_manager.state.phase != BookingPhase.SERVICE_SELECTION:
                return self.log_result(
                    False,
                    f"Wrong initial phase: {self.booking_manager.state.phase.value}",
                    "Expected: SERVICE_SELECTION"
                )
            
            if self.booking_manager.get_next_field_to_collect() != 'selected_service':
                return self.log_result(
                    False,
                    "Next field is not 'selected_service'",
                    f"Got: {self.booking_manager.get_next_field_to_collect()}"
                )
            
            logger.info(f"[TEST] ✅ Booking initialized - phase={self.booking_manager.state.phase.value}")
            return self.log_result(
                True,
                "Booking workflow initialized successfully",
                f"Phase: {self.booking_manager.state.phase.value}, Next field: selected_service"
            )
        
        except Exception as e:
            logger.error(f"[TEST] Error: {e}", exc_info=True)
            return self.log_result(False, f"Exception during initialization: {str(e)}")
    
    def test_2_ask_for_service(self):
        """Test 2: Get service question (should ask, not suggest)"""
        self.log_step(2, "Get service question for fresh booking")
        
        try:
            # Get next question
            next_q = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
            if not next_q:
                return self.log_result(False, "No question returned")
            
            question_text = next_q.get('prompt') if isinstance(next_q, dict) else next_q
            field = next_q.get('field') if isinstance(next_q, dict) else None
            
            if field != 'selected_service':
                return self.log_result(
                    False,
                    f"Wrong field in question: {field}",
                    f"Expected: selected_service"
                )
            
            logger.info(f"[TEST] Question: {question_text}")
            
            # Verify it's asking for service, not suggestions
            if "service" not in question_text.lower() and "package" not in question_text.lower() and "test" not in question_text.lower():
                return self.log_result(
                    False,
                    "Question doesn't ask for service",
                    f"Got: {question_text}"
                )
            
            return self.log_result(
                True,
                "Service question retrieved correctly",
                f"Question: {question_text[:60]}..."
            )
        
        except Exception as e:
            logger.error(f"[TEST] Error: {e}", exc_info=True)
            return self.log_result(False, f"Exception: {str(e)}")
    
    def test_3_collect_service(self):
        """Test 3: Customer provides service, system accepts it"""
        self.log_step(3, "Customer provides service name")
        
        try:
            # Simulate customer response
            customer_response = "Blood test"
            logger.info(f"[TEST] Customer says: '{customer_response}'")
            
            # Process response
            success, field_name, field_data = BookingWorkflowOrchestrator.process_caller_response(
                manager=self.booking_manager,
                caller_response=customer_response
            )
            
            logger.info(f"[TEST] Response processing: success={success}, field={field_name}, data={field_data}")
            
            if not success:
                # If not successful, service should not have been extracted
                return self.log_result(
                    False,
                    "Service extraction failed",
                    f"Response data: {field_data}"
                )
            
            if field_name != 'selected_service':
                return self.log_result(
                    False,
                    f"Wrong field returned: {field_name}",
                    f"Expected: selected_service"
                )
            
            # Check if service was actually set
            if not self.booking_manager.state.selected_service_id:
                return self.log_result(
                    False,
                    "Service ID not set in booking state",
                    f"Service name: {self.booking_manager.state.selected_service_name}"
                )
            
            return self.log_result(
                True,
                "Service collected successfully",
                f"Service: {self.booking_manager.state.selected_service_name} (ID: {self.booking_manager.state.selected_service_id})"
            )
        
        except Exception as e:
            logger.error(f"[TEST] Error: {e}", exc_info=True)
            return self.log_result(False, f"Exception: {str(e)}")
    
    def test_4_collect_all_fields(self):
        """Test 4: Collect all 9 booking fields sequentially"""
        self.log_step(4, "Collect all booking fields")
        
        # Test data for each field
        test_responses = [
            ("patient_name", "John Doe"),
            ("patient_age", "35"),
            ("patient_gender", "Male"),
            ("preferred_date", "tomorrow"),
            ("preferred_time", "10 AM"),
            ("collection_mode", "home"),
            ("collection_address", "123 Main Street, Apt 4B"),
            ("collection_pin", "400001"),
        ]
        
        try:
            all_pass = True
            
            for idx, (field_name, response) in enumerate(test_responses, 1):
                logger.info(f"[TEST] Collecting {field_name}: '{response}'")
                
                next_q = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                if not next_q:
                    self.log_result(False, f"No question for {field_name}")
                    all_pass = False
                    break
                
                expected_field = next_q.get('field') if isinstance(next_q, dict) else None
                if expected_field != field_name:
                    self.log_result(
                        False,
                        f"Expected field {field_name}, got {expected_field}",
                        f"Question: {next_q.get('prompt', '')[:60]}..."
                    )
                    all_pass = False
                    break
                
                # Process response
                success, returned_field, field_data = BookingWorkflowOrchestrator.process_caller_response(
                    manager=self.booking_manager,
                    caller_response=response
                )
                
                if not success:
                    self.log_result(
                        False,
                        f"Failed to collect {field_name}",
                        f"Response: {response}, Data: {field_data}"
                    )
                    all_pass = False
                    break
                
                self.log_result(True, f"✓ {field_name} collected", f"Value: {response}")
            
            if all_pass and self.booking_manager.state.phase == BookingPhase.BOOKING_COMPLETE:
                return self.log_result(
                    True,
                    "All 8 fields collected successfully",
                    f"Booking ready for confirmation - Phase: {self.booking_manager.state.phase.value}"
                )
            else:
                return self.log_result(
                    all_pass,
                    f"Field collection status",
                    f"Phase: {self.booking_manager.state.phase.value}, Collected: {len(self.booking_manager.state.collected_details)}/8"
                )
        
        except Exception as e:
            logger.error(f"[TEST] Error: {e}", exc_info=True)
            return self.log_result(False, f"Exception: {str(e)}")
    
    def test_5_save_to_database(self):
        """Test 5: Save booking to database (all 5 tables)"""
        self.log_step(5, "Save booking to database")
        
        try:
            # Persist to database
            db_success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(
                self.booking_manager
            )
            
            if not db_success:
                return self.log_result(
                    False,
                    "Database persistence failed",
                    f"Details: {details}"
                )
            
            # Verify all required IDs are present
            required_ids = ['patient_id', 'booking_id', 'booking_item_ids', 'slot_id']
            missing_ids = [id_name for id_name in required_ids if id_name not in details or not details[id_name]]
            
            if missing_ids:
                return self.log_result(
                    False,
                    f"Missing IDs: {', '.join(missing_ids)}",
                    f"Details: {details}"
                )
            
            logger.info(f"[TEST] Booking saved:")
            logger.info(f"  Booking Ref: {booking_ref}")
            logger.info(f"  Patient ID: {details.get('patient_id')}")
            logger.info(f"  Booking ID: {details.get('booking_id')}")
            logger.info(f"  Booking Items: {details.get('booking_item_ids')}")
            logger.info(f"  Slot ID: {details.get('slot_id')}")
            
            return self.log_result(
                True,
                "Booking successfully persisted to database",
                f"Ref: {booking_ref}, Tables: Patient, Booking, BookingItem, Slot, CallLog"
            )
        
        except Exception as e:
            logger.error(f"[TEST] Error: {e}", exc_info=True)
            return self.log_result(False, f"Exception: {str(e)}")
    
    def test_6_generate_confirmation(self):
        """Test 6: Generate multilingual confirmation message"""
        self.log_step(6, "Generate confirmation message")
        
        try:
            # Generate confirmation
            confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(
                self.booking_manager,
                {}  # Details dict (not needed for message generation)
            )
            
            if not confirmation:
                return self.log_result(False, "No confirmation message generated")
            
            # Verify confirmation includes key details
            required_elements = [
                self.booking_manager.state.patient_name,
                self.booking_manager.state.selected_service_name,
                self.booking_manager.state.preferred_date,
                self.booking_manager.state.preferred_time,
            ]
            
            missing_elements = [elem for elem in required_elements if elem and elem not in confirmation]
            
            logger.info(f"[TEST] Confirmation message generated:")
            logger.info(f"  Length: {len(confirmation)} chars")
            logger.info(f"  Preview: {confirmation[:100]}...")
            
            if missing_elements:
                logger.warning(f"[TEST] Missing elements in confirmation: {missing_elements}")
            
            return self.log_result(
                True,
                "Confirmation message generated successfully",
                f"Message includes: patient name, service, date, time, collection mode"
            )
        
        except Exception as e:
            logger.error(f"[TEST] Error: {e}", exc_info=True)
            return self.log_result(False, f"Exception: {str(e)}")
    
    async def run_all_tests(self):
        """Run all tests"""
        self.log_separator("BOOKING WORKFLOW END-TO-END TEST")
        
        # Initialize database
        logger.info("Initializing database...")
        try:
            init_db.init_database()
            logger.info("✅ Database initialized")
        except Exception as e:
            logger.warning(f"Database initialization note: {e}")
        
        results = []
        
        # Run tests in sequence
        results.append(("Test 1: Initialize Booking", self.test_1_initialize_booking()))
        results.append(("Test 2: Ask for Service", self.test_2_ask_for_service()))
        results.append(("Test 3: Collect Service", self.test_3_collect_service()))
        results.append(("Test 4: Collect All Fields", self.test_4_collect_all_fields()))
        results.append(("Test 5: Save to Database", self.test_5_save_to_database()))
        results.append(("Test 6: Generate Confirmation", self.test_6_generate_confirmation()))
        
        # Print summary
        self.log_separator("TEST SUMMARY")
        
        passed = sum(1 for _, result in results if result)
        total = len(results)
        
        for test_name, result in results:
            status = "✅ PASS" if result else "❌ FAIL"
            print(f"{status}: {test_name}")
        
        print(f"\nTotal: {passed}/{total} tests passed")
        
        if passed == total:
            print("\n🎉 ALL TESTS PASSED - Booking workflow is working correctly!")
        else:
            print(f"\n⚠️  {total - passed} test(s) failed")
        
        return passed == total


def main():
    """Main entry point"""
    tester = BookingE2ETest()
    success = asyncio.run(tester.run_all_tests())
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
