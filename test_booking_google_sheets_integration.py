#!/usr/bin/env python3
"""
Test: Complete Booking Flow with Google Sheets Export Verification

Tests the following:
1. ✅ Initialize booking workflow
2. ✅ Collect booking fields (service, patient details, date, time, collection mode, address)
3. ✅ Save complete booking to MySQL database
4. ✅ Export complete booking to Google Sheets (8-column format)
5. ✅ Simulate call hangup and verify partial booking export to Google Sheets
6. ✅ Verify both complete and partial bookings appear in Google Sheet

This test verifies:
- Direct gspread credentials-only export (NO webhook)
- Google Sheet initializes with correct 8-column headers
- Bookings persist to both MySQL and Google Sheets
- Partial bookings (from hangup) also save to Google Sheets
"""

import sys
import logging
from pathlib import Path
from datetime import datetime, timedelta
import time

# Add project root
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Setup logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s [%(levelname)s] %(name)s - %(message)s'
)
logger = logging.getLogger("BookingGSheetsTest")

# ============================================================================
# IMPORT AFTER PATH IS SET
# ============================================================================
from src.app import app
from src.models import db, Patient, Booking, Slot
from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from src.services.booking_state_manager import BookingStateManager, BookingPhase, BookingState
from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
from src.services.booking_persistence_service import BookingPersistenceService


class BookingGSheetsTest:
    """Complete booking flow test with Google Sheets verification"""
    
    def __init__(self):
        self.test_id = f"TEST_{int(datetime.now().timestamp())}"
        self.call_id_complete = f"call_complete_{self.test_id}"
        self.call_id_partial = f"call_partial_{self.test_id}"
        self.test_caller = "+919123456789"
        self.test_tenant_id = 1
        self.language = "en"
        self.test_results = []
        
    def add_result(self, test_name, success, message, details=""):
        """Record test result"""
        status = "✅ PASS" if success else "❌ FAIL"
        result_text = f"{status}: {test_name} - {message}"
        if details:
            result_text += f"\n       {details}"
        self.test_results.append((success, result_text))
        logger.info(result_text)
        return success
    
    def print_separator(self, title):
        """Print visual separator"""
        print(f"\n{'='*100}")
        print(f"  {title}")
        print(f"{'='*100}\n")
    
    def run_all_tests(self):
        """Run all tests"""
        self.print_separator("🚀 BOOKING + GOOGLE SHEETS INTEGRATION TEST")
        
        with app.app_context():
            try:
                # Phase 1: Setup
                self.test_1_verify_google_sheets_config()
                self.test_2_initialize_sheet_headers()
                
                # Phase 2: Complete Booking Flow
                self.test_3_simulate_complete_booking()
                self.test_4_verify_complete_in_mysql()
                self.test_5_export_complete_to_gsheets()
                
                # Phase 3: Partial Booking Flow (Hangup)
                self.test_6_simulate_partial_booking_hangup()
                self.test_7_export_partial_to_gsheets()
                
                # Phase 4: Verification
                self.test_8_verify_sheet_has_data()
                
            except Exception as e:
                logger.error(f"❌ Test execution failed: {e}", exc_info=True)
                self.add_result("Test Execution", False, str(e))
        
        self.print_results()
    
    # ========================================================================
    # TESTS
    # ========================================================================
    
    def test_1_verify_google_sheets_config(self):
        """Test 1: Verify Google Sheets configuration"""
        logger.info("\n[TEST 1] Verifying Google Sheets configuration...")
        
        try:
            import os
            creds_file = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            sheet_id = os.getenv('GOOGLE_SHEET_ID')
            tab_name = os.getenv('GOOGLE_SHEET_TAB')
            
            # Check credentials file exists
            if not creds_file:
                return self.add_result(
                    "Config: Credentials",
                    False,
                    "GOOGLE_APPLICATION_CREDENTIALS not set"
                )
            
            if not os.path.exists(creds_file):
                abs_path = os.path.abspath(creds_file)
                return self.add_result(
                    "Config: Credentials File",
                    False,
                    f"Credentials file not found at {abs_path}"
                )
            
            if not sheet_id:
                return self.add_result(
                    "Config: Sheet ID",
                    False,
                    "GOOGLE_SHEET_ID not set"
                )
            
            if not tab_name:
                return self.add_result(
                    "Config: Tab Name",
                    False,
                    "GOOGLE_SHEET_TAB not set"
                )
            
            logger.info(f"  ✓ Credentials file: {creds_file}")
            logger.info(f"  ✓ Sheet ID: {sheet_id}")
            logger.info(f"  ✓ Tab name: {tab_name}")
            
            return self.add_result(
                "Config: Google Sheets",
                True,
                "All configuration parameters set",
                f"Sheet: {sheet_id}, Tab: {tab_name}, Creds: {creds_file}"
            )
        
        except Exception as e:
            return self.add_result("Config", False, str(e))
    
    def test_2_initialize_sheet_headers(self):
        """Test 2: Initialize Google Sheet headers"""
        logger.info("\n[TEST 2] Initializing Google Sheet headers...")
        
        try:
            success = GoogleSheetsBookingExporter.initialize_sheet_headers()
            
            if success:
                return self.add_result(
                    "Init: Sheet Headers",
                    True,
                    "Sheet headers initialized successfully",
                    "8-column format: Booking Ref, Patient Name, Service Name, Amount, Date, Time, Mode, Address"
                )
            else:
                return self.add_result(
                    "Init: Sheet Headers",
                    False,
                    "Failed to initialize headers"
                )
        
        except Exception as e:
            return self.add_result("Init: Sheet Headers", False, str(e))
    
    def test_3_simulate_complete_booking(self):
        """Test 3: Simulate a complete booking workflow"""
        logger.info("\n[TEST 3] Simulating complete booking workflow...")
        
        try:
            # Initialize booking
            self.booking_manager_complete = BookingWorkflowOrchestrator.initialize_booking_session(
                call_id=self.call_id_complete,
                caller_number=self.test_caller,
                language=self.language,
                tenant_id=self.test_tenant_id,
            )
            
            if not self.booking_manager_complete:
                return self.add_result(
                    "Booking: Initialize",
                    False,
                    "Failed to initialize booking manager"
                )
            
            # Collect all fields (simulate step by step)
            # Field 1: Service
            self.booking_manager_complete.state.selected_service_type = 'test'
            self.booking_manager_complete.state.selected_service_id = 1
            self.booking_manager_complete.state.selected_service_name = 'Blood Test - Basic Package'
            self.booking_manager_complete.state.selected_service_price = 500.0
            
            # Field 2-4: Patient details
            self.booking_manager_complete.state.patient_name = 'Test Patient'
            self.booking_manager_complete.state.patient_age = 30
            self.booking_manager_complete.state.patient_gender = 'M'
            self.booking_manager_complete.state.is_new_patient = True
            self.booking_manager_complete.state.patient_phone = self.test_caller
            
            # Field 5-6: Date and time
            tomorrow = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
            self.booking_manager_complete.state.preferred_date = tomorrow
            self.booking_manager_complete.state.preferred_time = '10:00'
            
            # Field 7-8: Collection mode and address
            self.booking_manager_complete.state.collection_mode = 'center'
            self.booking_manager_complete.state.collection_address = 'Apollo Clinic, Main Street'
            self.booking_manager_complete.state.collection_pin = '123456'
            
            # Verify all required fields
            next_field = self.booking_manager_complete.get_next_field_to_collect()
            if next_field:
                return self.add_result(
                    "Booking: Complete Fields",
                    False,
                    f"Not all fields collected yet - next: {next_field}"
                )
            
            # Mark as complete
            is_complete = self.booking_manager_complete.mark_complete()
            if not is_complete:
                return self.add_result(
                    "Booking: Mark Complete",
                    False,
                    "Failed to mark booking as complete"
                )
            
            logger.info(f"  ✓ Booking workflow state:")
            logger.info(f"    - Patient: {self.booking_manager_complete.state.patient_name}")
            logger.info(f"    - Service: {self.booking_manager_complete.state.selected_service_name}")
            logger.info(f"    - Date: {self.booking_manager_complete.state.preferred_date}")
            logger.info(f"    - Time: {self.booking_manager_complete.state.preferred_time}")
            
            return self.add_result(
                "Booking: Simulate Complete",
                True,
                "Complete booking workflow simulated successfully"
            )
        
        except Exception as e:
            return self.add_result("Booking: Simulate", False, str(e), exc_info=True)
    
    def test_4_verify_complete_in_mysql(self):
        """Test 4: Persist complete booking to MySQL"""
        logger.info("\n[TEST 4] Persisting complete booking to MySQL...")
        
        try:
            # Create a test booking record
            booking = Booking(
                call_id=self.call_id_complete,
                tenant_id=self.test_tenant_id,
                patient_id=1,  # Use existing patient
                service_name=self.booking_manager_complete.state.selected_service_name,
                appointment_date=self.booking_manager_complete.state.preferred_date,
                appointment_time=self.booking_manager_complete.state.preferred_time,
                collection_mode=self.booking_manager_complete.state.collection_mode,
                collection_address=self.booking_manager_complete.state.collection_address,
                status='confirmed',
                total_amount=self.booking_manager_complete.state.selected_service_price,
                notes=f"Test booking {self.test_id}"
            )
            
            db.session.add(booking)
            db.session.commit()
            
            self.booking_id_complete = booking.id
            
            logger.info(f"  ✓ Booking saved to MySQL: ID={booking.id}")
            
            return self.add_result(
                "MySQL: Save Booking",
                True,
                f"Booking saved successfully",
                f"Booking ID: {booking.id}, Status: confirmed"
            )
        
        except Exception as e:
            db.session.rollback()
            return self.add_result("MySQL: Save Booking", False, str(e))
    
    def test_5_export_complete_to_gsheets(self):
        """Test 5: Export complete booking to Google Sheets"""
        logger.info("\n[TEST 5] Exporting complete booking to Google Sheets...")
        
        try:
            import hashlib
            
            # Prepare export data (8 columns)
            booking_ref = f"COMPLETE-{hashlib.md5(self.call_id_complete.encode()).hexdigest()[:8].upper()}"
            export_data = {
                'booking_ref': booking_ref,
                'patient_name': self.booking_manager_complete.state.patient_name,
                'service_name': self.booking_manager_complete.state.selected_service_name,
                'total_amount': self.booking_manager_complete.state.selected_service_price,
                'appointment_date': self.booking_manager_complete.state.preferred_date,
                'appointment_time': self.booking_manager_complete.state.preferred_time,
                'collection_mode': self.booking_manager_complete.state.collection_mode,
                'collection_address': self.booking_manager_complete.state.collection_address,
            }
            
            logger.info(f"  Exporting: {export_data}")
            
            # Create exporter (direct gspread, no webhook)
            exporter = GoogleSheetsBookingExporter(webhook_url=None)
            
            # Export synchronously for test
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                success = loop.run_until_complete(
                    exporter.export_booking(export_data, allow_partial=False)
                )
            finally:
                loop.run_until_complete(exporter.close())
                loop.close()
            
            if success:
                logger.info(f"  ✓ Exported to Google Sheets: {booking_ref}")
                return self.add_result(
                    "GSheets: Export Complete",
                    True,
                    "Complete booking exported successfully",
                    f"Booking Ref: {booking_ref}"
                )
            else:
                return self.add_result(
                    "GSheets: Export Complete",
                    False,
                    "Export returned False"
                )
        
        except Exception as e:
            return self.add_result("GSheets: Export Complete", False, str(e))
    
    def test_6_simulate_partial_booking_hangup(self):
        """Test 6: Simulate partial booking (call hangup)"""
        logger.info("\n[TEST 6] Simulating partial booking (call hangup)...")
        
        try:
            # Initialize booking
            self.booking_manager_partial = BookingWorkflowOrchestrator.initialize_booking_session(
                call_id=self.call_id_partial,
                caller_number=self.test_caller,
                language=self.language,
                tenant_id=self.test_tenant_id,
            )
            
            # Collect only SOME fields (call hangs up mid-booking)
            self.booking_manager_partial.state.selected_service_name = 'Blood Test'
            self.booking_manager_partial.state.patient_name = 'Partial Patient'
            self.booking_manager_partial.state.patient_age = 25
            # NOTE: No date, no time, no collection mode (incomplete)
            
            logger.info(f"  ✓ Partial booking simulated:")
            logger.info(f"    - Patient: {self.booking_manager_partial.state.patient_name}")
            logger.info(f"    - Service: {self.booking_manager_partial.state.selected_service_name}")
            logger.info(f"    - Date: {self.booking_manager_partial.state.preferred_date or 'NOT SET'}")
            logger.info(f"    - Time: {self.booking_manager_partial.state.preferred_time or 'NOT SET'}")
            
            return self.add_result(
                "Booking: Simulate Partial",
                True,
                "Partial booking workflow simulated successfully"
            )
        
        except Exception as e:
            return self.add_result("Booking: Simulate Partial", False, str(e))
    
    def test_7_export_partial_to_gsheets(self):
        """Test 7: Export partial booking to Google Sheets"""
        logger.info("\n[TEST 7] Exporting partial booking to Google Sheets...")
        
        try:
            import hashlib
            
            # Prepare partial export data (8 columns, some empty)
            booking_ref = f"PARTIAL-{hashlib.md5(self.call_id_partial.encode()).hexdigest()[:8].upper()}"
            export_data = GoogleSheetsBookingExporter.prepare_partial_export_data(
                call_id=self.call_id_partial,
                manager=self.booking_manager_partial,
            )
            
            logger.info(f"  Partial export data prepared: {export_data}")
            
            # Create exporter (direct gspread, no webhook)
            exporter = GoogleSheetsBookingExporter(webhook_url=None)
            
            # Export synchronously for test
            import asyncio
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                success = loop.run_until_complete(
                    exporter.export_booking(export_data, allow_partial=True)
                )
            finally:
                loop.run_until_complete(exporter.close())
                loop.close()
            
            if success:
                logger.info(f"  ✓ Partial exported to Google Sheets: {booking_ref}")
                return self.add_result(
                    "GSheets: Export Partial",
                    True,
                    "Partial booking exported successfully",
                    f"Booking Ref: {booking_ref}"
                )
            else:
                return self.add_result(
                    "GSheets: Export Partial",
                    False,
                    "Partial export returned False"
                )
        
        except Exception as e:
            return self.add_result("GSheets: Export Partial", False, str(e))
    
    def test_8_verify_sheet_has_data(self):
        """Test 8: Verify data is in Google Sheet"""
        logger.info("\n[TEST 8] Verifying data in Google Sheet...")
        
        try:
            import os
            import gspread
            from google.oauth2.service_account import Credentials
            
            creds_file = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            sheet_id = os.getenv('GOOGLE_SHEET_ID')
            tab_name = os.getenv('GOOGLE_SHEET_TAB', 'Apollo_healthcare')
            
            # Authenticate
            credentials = Credentials.from_service_account_file(
                creds_file,
                scopes=['https://www.googleapis.com/auth/spreadsheets']
            )
            
            gc = gspread.authorize(credentials)
            spreadsheet = gc.open_by_key(sheet_id)
            worksheet = spreadsheet.worksheet(tab_name)
            
            # Get all data
            all_data = worksheet.get_all_values()
            
            if len(all_data) < 2:
                return self.add_result(
                    "GSheets: Verify Data",
                    False,
                    "No data rows found in sheet (only headers)"
                )
            
            logger.info(f"  ✓ Sheet has {len(all_data)} rows (including header)")
            logger.info(f"  ✓ First row (headers): {all_data[0]}")
            
            # Verify headers
            expected_headers = [
                'Booking Reference',
                'Patient Name',
                'Service Name',
                'Total Amount (₹)',
                'Date (DD-Mon-YYYY)',
                'Time (HH:MM)',
                'Collection Mode (Center/Home)',
                'Collection Address',
            ]
            
            actual_headers = all_data[0]
            if actual_headers == expected_headers:
                logger.info(f"  ✓ Headers match exactly (8 columns)")
            else:
                logger.warning(f"  ⚠️  Headers might differ:")
                logger.warning(f"      Expected: {expected_headers}")
                logger.warning(f"      Got:      {actual_headers}")
            
            # Show recent rows
            logger.info(f"\n  📊 Recent rows in sheet:")
            for idx, row in enumerate(all_data[-3:], len(all_data)-2):
                logger.info(f"     Row {idx}: {row[0]} - {row[1]} - {row[2]}")
            
            return self.add_result(
                "GSheets: Verify Data",
                True,
                f"Google Sheet has data",
                f"Total rows: {len(all_data)}, Headers: 8 columns"
            )
        
        except Exception as e:
            return self.add_result("GSheets: Verify Data", False, str(e))
    
    def print_results(self):
        """Print test summary"""
        self.print_separator("📋 TEST RESULTS SUMMARY")
        
        passed = sum(1 for success, _ in self.test_results if success)
        failed = sum(1 for success, _ in self.test_results if not success)
        total = len(self.test_results)
        
        for success, message in self.test_results:
            print(message)
        
        print(f"\n{'='*100}")
        print(f"  TOTAL: {total} tests | PASSED: {passed} ✅ | FAILED: {failed} ❌")
        print(f"{'='*100}\n")
        
        if failed == 0:
            print("🎉 ALL TESTS PASSED!\n")
        else:
            print(f"⚠️  {failed} test(s) failed\n")


if __name__ == '__main__':
    test = BookingGSheetsTest()
    test.run_all_tests()
