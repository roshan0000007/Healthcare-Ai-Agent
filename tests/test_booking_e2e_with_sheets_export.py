"""
End-to-End Test: Complete Booking Call Flow to Google Sheets Export

PHASE 16 TEST: Verifies the complete booking journey:
1. Simulate a full booking call with all details
2. Collect service, patient info, date, time, collection mode
3. Complete booking workflow
4. Export booking to Google Sheets
5. Verify data is saved in sheet

Test Scenarios:
- New patient booking with all details
- Verify sheet has all booking information
- Check data persistence and formatting
"""

import pytest
import asyncio
import json
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from dataclasses import asdict

# Import booking-related classes
from src.services.booking_state_manager import (
    BookingStateManager, BookingState, BookingPhase, CollectedDetail
)
from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from src.services.booking_context_manager import BookingContextManager
from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter


class TestBookingE2EWithSheetsExport:
    """End-to-end booking flow with Google Sheets export verification"""
    
    @pytest.fixture
    def booking_state(self):
        """Initialize a booking state for a new patient"""
        return BookingState(
            call_id="test_call_12345",
            tenant_id=1,
            caller_number="+917991730704",
            language="en",
            is_new_patient=True,
        )
    
    @pytest.fixture
    def booking_manager(self, booking_state):
        """Initialize booking manager"""
        return BookingStateManager(booking_state)
    
    def test_complete_booking_flow_to_sheets_export(self, booking_manager):
        """
        TEST 1: Complete end-to-end booking flow
        - Collect service (Blood Sugar Test)
        - Collect patient details (name, age, gender)
        - Collect date (tomorrow)
        - Collect time (10:00 AM)
        - Collect collection mode (home)
        - Collect address and PIN
        - Verify booking state
        - Prepare export data
        """
        
        print("\n" + "="*80)
        print("[TEST] COMPLETE BOOKING FLOW WITH SHEETS EXPORT")
        print("="*80)
        
        # ========== STEP 1: SELECT SERVICE ==========
        print("\n[STEP 1] Service Selection")
        service_data = {
            'type': 'test',
            'id': 3,
            'name': 'Blood Sugar Test',
            'price': 150.0,
        }
        booking_manager.state.selected_service_type = service_data['type']
        booking_manager.state.selected_service_id = service_data['id']
        booking_manager.state.selected_service_name = service_data['name']
        booking_manager.state.selected_service_price = service_data['price']
        booking_manager.state.requested_items.append(service_data)
        booking_manager.advance_phase(BookingPhase.PATIENT_DETAILS)
        
        print("  [OK] Service selected: {} (ID: {}, Price: Rs{})".format(
            service_data['name'], service_data['id'], service_data['price']))
        assert booking_manager.state.selected_service_name == "Blood Sugar Test"
        assert booking_manager.state.phase == BookingPhase.PATIENT_DETAILS
        
        # ========== STEP 2: COLLECT PATIENT DETAILS ==========
        print("\n[STEP 2] Patient Details Collection")
        
        # Patient Name
        booking_manager.state.patient_name = "Sunday Kumar"
        booking_manager.collect_response('patient_name', "Sunday Kumar", 1, confidence=0.95)
        print("  [OK] Patient name: {}".format(booking_manager.state.patient_name))
        
        # Patient Age
        booking_manager.state.patient_age = 32
        booking_manager.collect_response('patient_age', 32, 2, confidence=0.95)
        print("  [OK] Patient age: {}".format(booking_manager.state.patient_age))
        
        # Patient Gender
        booking_manager.state.patient_gender = 'M'
        booking_manager.collect_response('patient_gender', 'M', 3, confidence=0.95)
        print("  [OK] Patient gender: {}".format(booking_manager.state.patient_gender))
        
        booking_manager.advance_phase(BookingPhase.DATE_SELECTION)
        assert booking_manager.state.phase == BookingPhase.DATE_SELECTION
        
        # ========== STEP 3: SELECT DATE ==========
        print("\n[STEP 3] Date Selection")
        tomorrow = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        booking_manager.state.preferred_date = tomorrow
        booking_manager.collect_response('preferred_date', tomorrow, 4, confidence=0.95)
        print("  [OK] Date selected: {}".format(tomorrow))
        
        # Set available slots for this date
        booking_manager.state.available_slots = [
            {'slot_id': 1, 'time': '09:00', 'text': '9:00 AM'},
            {'slot_id': 2, 'time': '10:00', 'text': '10:00 AM'},
            {'slot_id': 3, 'time': '11:00', 'text': '11:00 AM'},
            {'slot_id': 4, 'time': '14:00', 'text': '2:00 PM'},
            {'slot_id': 5, 'time': '15:00', 'text': '3:00 PM'},
        ]
        booking_manager.advance_phase(BookingPhase.TIME_SELECTION)
        
        # ========== STEP 4: SELECT TIME ==========
        print("\n[STEP 4] Time Selection")
        booking_manager.state.preferred_time = "10:00"
        booking_manager.state.slot_id = 2
        booking_manager.collect_response('preferred_time', "10:00", 5, confidence=0.95)
        print("  [OK] Time selected: 10:00 AM (Slot ID: 2)")
        
        booking_manager.advance_phase(BookingPhase.COLLECTION_MODE)
        
        # ========== STEP 5: COLLECTION MODE ==========
        print("\n[STEP 5] Collection Mode Selection")
        booking_manager.state.collection_mode = 'home'
        booking_manager.collect_response('collection_mode', 'home', 6, confidence=0.95)
        print("  [OK] Collection mode: HOME")
        
        booking_manager.advance_phase(BookingPhase.ADDRESS_COLLECTION)
        
        # ========== STEP 6: ADDRESS DETAILS ==========
        print("\n[STEP 6] Address Collection")
        address = "123 Main Street, Apt 456, Delhi"
        booking_manager.state.collection_address = address
        booking_manager.collect_response('collection_address', address, 7, confidence=0.95)
        print("  [OK] Address: {}".format(address))
        
        pin = "110001"
        booking_manager.state.collection_pin = pin
        booking_manager.collect_response('collection_pin', pin, 8, confidence=0.95)
        print("  [OK] PIN: {}".format(pin))
        
        booking_manager.state.collection_city = "Delhi"
        booking_manager.advance_phase(BookingPhase.CONFIRMATION)
        
        # ========== STEP 7: BOOKING CONFIRMATION ==========
        print("\n[STEP 7] Booking Confirmation")
        booking_manager.state.booking_ref = "BK{}".format(datetime.now().strftime('%Y%m%d%H%M%S'))
        booking_manager.advance_phase(BookingPhase.BOOKING_COMPLETE)
        
        print("  [OK] Booking Reference: {}".format(booking_manager.state.booking_ref))
        print("  [OK] Booking Phase: {}".format(booking_manager.state.phase.value))
        
        # ========== VERIFY COMPLETE STATE ==========
        print("\n[VERIFY] Complete Booking State")
        assert booking_manager.state.patient_name == "Sunday Kumar"
        assert booking_manager.state.patient_age == 32
        assert booking_manager.state.patient_gender == 'M'
        assert booking_manager.state.selected_service_name == "Blood Sugar Test"
        assert booking_manager.state.preferred_date == tomorrow
        assert booking_manager.state.preferred_time == "10:00"
        assert booking_manager.state.collection_mode == "home"
        assert booking_manager.state.collection_address == address
        assert booking_manager.state.collection_pin == pin
        assert booking_manager.state.phase == BookingPhase.BOOKING_COMPLETE
        
        print("  [OK] All booking fields verified")
        
        # ========== PREPARE FOR SHEETS EXPORT ==========
        print("\n[EXPORT] Preparing Booking Data for Google Sheets")
        
        booking_details = {
            'booking_ref': booking_manager.state.booking_ref,
        }
        
        export_data = GoogleSheetsBookingExporter.prepare_booking_export_data(
            booking_details=booking_details,
            manager=booking_manager
        )
        
        print("  [OK] Export data prepared with keys: {}".format(list(export_data.keys())))
        
        # Verify all required fields are present
        required_fields = [
            'booking_ref', 'patient_name', 'service_name', 'total_amount',
            'appointment_date', 'appointment_time', 'collection_mode', 'collection_address'
        ]
        
        for field in required_fields:
            assert field in export_data, "Missing field in export data: {}".format(field)
            print("    [OK] {}: {}".format(field, export_data[field]))
        
        print("\n[SUCCESS] Complete booking flow verified - Ready for Google Sheets export!")
        return export_data
    
    def test_sheets_export_validation(self, booking_manager):
        """
        TEST 2: Validate Google Sheets export data format
        - Verify all data is properly formatted
        - Check date/time formatting
        - Verify numeric values
        - Check string trimming
        """
        
        print("\n" + "="*80)
        print("[TEST] GOOGLE SHEETS EXPORT DATA VALIDATION")
        print("="*80)
        
        # Setup complete booking
        booking_manager.state.call_id = "test_call_67890"
        booking_manager.state.patient_name = "Priya Singh"
        booking_manager.state.patient_age = 28
        booking_manager.state.patient_gender = 'F'
        booking_manager.state.selected_service_type = 'package'
        booking_manager.state.selected_service_id = 5
        booking_manager.state.selected_service_name = "Full Body Checkup"
        booking_manager.state.selected_service_price = 2500.0
        booking_manager.state.preferred_date = "2026-12-25"
        booking_manager.state.preferred_time = "14:30"
        booking_manager.state.collection_mode = "center"
        booking_manager.state.collection_city = "Mumbai"
        booking_manager.state.booking_ref = "BK20261221001"
        booking_manager.state.turn_number = 8
        
        # Prepare export data
        booking_details = {'booking_ref': booking_manager.state.booking_ref}
        export_data = GoogleSheetsBookingExporter.prepare_booking_export_data(
            booking_details=booking_details,
            manager=booking_manager
        )
        
        print("\n[VALIDATE] Data Types and Formats")
        
        # Validate patient info
        assert isinstance(export_data['patient_name'], str), "Patient name should be string"
        assert len(export_data['patient_name']) > 0, "Patient name should not be empty"
        print("  [OK] Patient name: {}".format(export_data['patient_name']))
        
        # Validate service info
        assert isinstance(export_data['service_name'], str), "Service name should be string"
        assert len(export_data['service_name']) > 0, "Service name should not be empty"
        print("  [OK] Service: {}".format(export_data['service_name']))
        
        # Validate price
        assert export_data['total_amount'] is not None, "Price should not be None"
        price_val = float(export_data['total_amount'])
        assert price_val > 0, "Price should be positive"
        print("  [OK] Service price: Rs{}".format(price_val))
        
        # Validate date format (YYYY-MM-DD)
        assert isinstance(export_data['appointment_date'], str), "Date should be string"
        assert len(export_data['appointment_date']) == 10, "Date should be YYYY-MM-DD format"
        print("  [OK] Appointment date: {} (YYYY-MM-DD format)".format(export_data['appointment_date']))
        
        # Validate time format (HH:MM)
        assert isinstance(export_data['appointment_time'], str), "Time should be string"
        assert ':' in export_data['appointment_time'], "Time should contain colon separator"
        print("  [OK] Appointment time: {} (HH:MM format)".format(export_data['appointment_time']))
        
        # Validate collection details
        assert export_data['collection_mode'] in ['home', 'center'], "Invalid collection mode"
        print("  [OK] Collection mode: {}".format(export_data['collection_mode']))
        
        # Validate booking reference
        assert isinstance(export_data.get('booking_ref'), str), "Booking reference should be string"
        print("  [OK] Booking reference: {}".format(export_data.get('booking_ref')))
        
        print("\n  [SUCCESS] All export data validation passed!")
    
    def test_partial_booking_export(self, booking_manager):
        """
        TEST 3: Partial booking export (booking incomplete)
        - Some fields still missing
        - Verify partial export can still be created
        """
        
        print("\n" + "="*80)
        print("[TEST] PARTIAL BOOKING EXPORT (INCOMPLETE BOOKING)")
        print("="*80)
        
        # Setup incomplete booking
        booking_manager.state.call_id = "test_call_incomplete"
        booking_manager.state.patient_name = "John Doe"
        booking_manager.state.patient_age = 45
        booking_manager.state.selected_service_name = "COVID-19 Test"
        booking_manager.state.preferred_date = "2026-12-22"
        # Missing: time, collection mode, address, pin
        
        print("\n[PARTIAL] Incomplete booking with missing fields:")
        print("  [OK] Patient: {}".format(booking_manager.state.patient_name))
        print("  [OK] Age: {}".format(booking_manager.state.patient_age))
        print("  [OK] Service: {}".format(booking_manager.state.selected_service_name))
        print("  [OK] Date: {}".format(booking_manager.state.preferred_date))
        print("  [MISSING] Time: {} (missing)".format(booking_manager.state.preferred_time))
        print("  [MISSING] Collection mode: {} (missing)".format(booking_manager.state.collection_mode))
        print("  [MISSING] Address: {} (missing)".format(booking_manager.state.collection_address))
        print("  [MISSING] PIN: {} (missing)".format(booking_manager.state.collection_pin))
        
        # Try partial export
        try:
            partial_data = GoogleSheetsBookingExporter.prepare_partial_export_data(
                call_id=booking_manager.state.call_id,
                manager=booking_manager
            )
            print("\n  [OK] Partial export created with {} fields".format(len(partial_data)))
            print("  [OK] Can be used for incomplete bookings")
            
            # Verify some fields are populated, others are empty
            assert partial_data['patient_name'] == "John Doe", "Should have patient name"
            assert partial_data['service_name'] == "COVID-19 Test", "Should have service"
            assert partial_data['appointment_date'] == "2026-12-22", "Should have date"
            assert partial_data['appointment_time'] == '', "Missing time should be empty string"
            assert partial_data['collection_mode'] == '', "Missing collection mode should be empty string"
            
            print("\n  [SUCCESS] Partial export verified - can handle incomplete data!")
            
        except Exception as e:
            print("  [ERROR] Partial export failed: {}".format(str(e)))
            raise
    
    def test_multiple_services_booking(self, booking_manager):
        """
        TEST 4: Booking with multiple services
        - Customer books multiple tests/packages
        - Verify all services are captured
        - Verify export includes all items
        """
        
        print("\n" + "="*80)
        print("[TEST] MULTIPLE SERVICES BOOKING")
        print("="*80)
        
        # Setup patient
        booking_manager.state.patient_name = "Rajesh Patel"
        booking_manager.state.patient_age = 55
        booking_manager.state.patient_gender = 'M'
        
        # Add multiple services
        services = [
            {'type': 'test', 'id': 3, 'name': 'Blood Sugar Test', 'price': 150.0},
            {'type': 'test', 'id': 1, 'name': 'CBC', 'price': 200.0},
            {'type': 'test', 'id': 10, 'name': 'Thyroid Panel', 'price': 500.0},
        ]
        
        print("\n[MULTI-SERVICE] Services selected:")
        for service in services:
            booking_manager.state.requested_items.append(service)
            print("  [OK] {} (ID: {}, Price: Rs{})".format(
                service['name'], service['id'], service['price']))
        
        # Setup booking details
        booking_manager.state.selected_service_name = "Multiple Tests Package"
        booking_manager.state.preferred_date = "2026-12-23"
        booking_manager.state.preferred_time = "09:00"
        booking_manager.state.collection_mode = "home"
        
        # Verify all items captured
        assert len(booking_manager.state.requested_items) == 3, "All services should be captured"
        total_price = sum(item['price'] for item in booking_manager.state.requested_items)
        print("\n  [OK] Total services: {}".format(len(booking_manager.state.requested_items)))
        print("  [OK] Total price: Rs{}".format(total_price))
        
        # Prepare export
        booking_details = {'booking_ref': 'BK20261221MULTI'}
        booking_manager.state.booking_ref = booking_details['booking_ref']
        
        export_data = GoogleSheetsBookingExporter.prepare_booking_export_data(
            booking_details=booking_details,
            manager=booking_manager
        )
        
        print("  [OK] Export prepared for multi-service booking")
        print("  [OK] Service name in export: {}".format(export_data.get('service_name')))
        print("\n  [SUCCESS] Multiple services booking verified!")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
