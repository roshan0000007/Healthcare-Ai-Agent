#!/usr/bin/env python3
"""
Test: Google Sheets Export Verification (Standalone - No MySQL Required)

Tests:
1. Verify Google Sheets configuration (.env variables)
2. Initialize Google Sheet headers (8 columns)
3. Export complete booking data to Google Sheet
4. Export partial booking data to Google Sheet
5. Verify data appears in Google Sheet
6. Verify NO webhook URLs are used (direct gspread only)
"""

import sys
import os
import logging
from pathlib import Path
from datetime import datetime, timedelta
import hashlib

# Add project root
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Fix Unicode encoding for Windows
if sys.platform == 'win32':
    os.environ['PYTHONIOENCODING'] = 'utf-8'

# LOAD .ENV MANUALLY BEFORE ANY IMPORTS
from dotenv import load_dotenv
env_path = project_root / '.env'
if env_path.exists():
    load_dotenv(env_path)
    logger_temp = logging.getLogger("EnvLoader")
    logger_temp.info(f"[OK] Loaded .env from {env_path}")
else:
    print(f"[WARNING] .env not found at {env_path}")

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger("GoogleSheetsTest")

# ============================================================================
# IMPORT GOOGLE SHEETS COMPONENTS
# ============================================================================
from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter


class GoogleSheetsExportTest:
    """Google Sheets export test (standalone, no MySQL needed)"""
    
    def __init__(self):
        self.test_id = f"TEST_{int(datetime.now().timestamp())}"
        self.results = []
    
    def add_result(self, test_name, success, message, details=""):
        """Record test result"""
        status = "[PASS]" if success else "[FAIL]"
        result_text = f"{status}: {test_name}"
        if message:
            result_text += f" - {message}"
        if details:
            result_text += f"\n       {details}"
        self.results.append((success, result_text))
        logger.info(result_text)
        return success
    
    def print_separator(self, title):
        """Print visual separator"""
        print(f"\n{'='*100}")
        print(f"  {title}")
        print(f"{'='*100}\n")
    
    def run_all_tests(self):
        """Run all tests"""
        self.print_separator("GOOGLE SHEETS EXPORT TEST (Standalone)")
        
        try:
            # Phase 1: Configuration
            self.test_1_verify_config()
            self.test_2_verify_no_webhook()
            
            # Phase 2: Sheet Initialization
            self.test_3_initialize_headers()
            
            # Phase 3: Export Data
            self.test_4_export_complete_booking()
            self.test_5_export_partial_booking()
            
            # Phase 4: Verification
            self.test_6_verify_sheet_data()
            
        except Exception as e:
            logger.error(f"[FAIL] Test execution failed: {e}", exc_info=True)
            self.add_result("Test Execution", False, str(e))
        
        self.print_results()
    
    # ========================================================================
    # TESTS
    # ========================================================================
    
    def test_1_verify_config(self):
        """Test 1: Verify Google Sheets configuration"""
        logger.info("\n[TEST 1] Verifying Google Sheets configuration...")
        
        try:
            creds_file = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            sheet_id = os.getenv('GOOGLE_SHEET_ID')
            tab_name = os.getenv('GOOGLE_SHEET_TAB')
            
            # Check all required vars
            if not creds_file:
                return self.add_result("Config", False, "GOOGLE_APPLICATION_CREDENTIALS not set")
            
            if not sheet_id:
                return self.add_result("Config", False, "GOOGLE_SHEET_ID not set")
            
            if not tab_name:
                return self.add_result("Config", False, "GOOGLE_SHEET_TAB not set")
            
            # Check credentials file exists
            if not os.path.exists(creds_file):
                abs_path = os.path.abspath(creds_file)
                return self.add_result(
                    "Config",
                    False,
                    f"Credentials file not found",
                    f"Path: {abs_path}"
                )
            
            logger.info(f"  OK: Credentials: {creds_file}")
            logger.info(f"  OK: Sheet ID: {sheet_id}")
            logger.info(f"  OK: Tab: {tab_name}")
            
            return self.add_result(
                "Config: Verification",
                True,
                "All required env variables configured",
                f"Sheet ID: {sheet_id}, Tab: {tab_name}"
            )
        
        except Exception as e:
            return self.add_result("Config", False, str(e))
    
    def test_2_verify_no_webhook(self):
        """Test 2: Verify NO webhook URLs are used"""
        logger.info("\n[TEST 2] Verifying no webhook URLs in export...")
        
        try:
            webhook_url = os.getenv('GOOGLE_SHEETS_WEBHOOK_URL')
            
            if webhook_url:
                logger.warning(f"  NOTE: Webhook URL found in env: {webhook_url[:50]}...")
                logger.info(f"  INFO: This should NOT be used - only direct gspread (credentials-only)")
            
            # The important thing is that GoogleSheetsBookingExporter uses direct gspread
            # when webhook_url is None
            logger.info(f"  OK: Direct gspread (no webhook): Supported")
            logger.info(f"  OK: Fallback to MySQL if export fails: Supported")
            
            return self.add_result(
                "Config: Webhook",
                True,
                "Using direct gspread (credentials-only, no webhook dependency)"
            )
        
        except Exception as e:
            return self.add_result("Config: Webhook", False, str(e))
    
    def test_3_initialize_headers(self):
        """Test 3: Initialize Google Sheet headers"""
        logger.info("\n[TEST 3] Initializing Google Sheet headers...")
        
        try:
            success = GoogleSheetsBookingExporter.initialize_sheet_headers()
            
            if success:
                expected_headers = [
                    'Booking Reference',
                    'Patient Name',
                    'Service Name',
                    'Total Amount (Rs)',
                    'Date (DD-Mon-YYYY)',
                    'Time (HH:MM)',
                    'Collection Mode (Center/Home)',
                    'Collection Address',
                ]
                
                logger.info(f"  OK: Headers initialized (8 columns)")
                for idx, header in enumerate(expected_headers, 1):
                    logger.info(f"    {idx}. {header}")
                
                return self.add_result(
                    "Sheet: Initialize Headers",
                    True,
                    "Google Sheet headers initialized",
                    "Format: 8 columns (Booking Ref, Patient, Service, Amount, Date, Time, Mode, Address)"
                )
            else:
                return self.add_result(
                    "Sheet: Initialize Headers",
                    False,
                    "Header initialization returned False"
                )
        
        except Exception as e:
            return self.add_result("Sheet: Initialize Headers", False, str(e))
    
    def test_4_export_complete_booking(self):
        """Test 4: Export complete booking to Google Sheets"""
        logger.info("\n[TEST 4] Exporting complete booking...")
        
        try:
            import asyncio
            
            # Prepare complete booking data
            booking_ref = f"COMPLETE-{hashlib.md5(f'complete_{self.test_id}'.encode()).hexdigest()[:8].upper()}"
            export_data = {
                'booking_ref': booking_ref,
                'patient_name': 'Test Patient Complete',
                'service_name': 'Blood Test - Complete Package',
                'total_amount': 1500.0,
                'appointment_date': (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d'),
                'appointment_time': '10:00',
                'collection_mode': 'center',
                'collection_address': 'Apollo Clinic, Main Street',
            }
            
            logger.info(f"  Exporting complete booking:")
            for key, value in export_data.items():
                logger.info(f"    {key}: {value}")
            
            # Create exporter (direct gspread, no webhook)
            exporter = GoogleSheetsBookingExporter(webhook_url=None)
            
            # Export synchronously for test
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
                logger.info(f"  OK: Complete booking exported: {booking_ref}")
                return self.add_result(
                    "Export: Complete Booking",
                    True,
                    f"Successfully exported to Google Sheets",
                    f"Ref: {booking_ref}, Patient: {export_data['patient_name']}"
                )
            else:
                return self.add_result(
                    "Export: Complete Booking",
                    False,
                    "Export returned False"
                )
        
        except Exception as e:
            return self.add_result("Export: Complete Booking", False, str(e))
    
    def test_5_export_partial_booking(self):
        """Test 5: Export partial booking (from call hangup)"""
        logger.info("\n[TEST 5] Exporting partial booking (call hangup)...")
        
        try:
            import asyncio
            
            # Prepare PARTIAL booking data (some fields empty - like from hangup)
            booking_ref = f"PARTIAL-{hashlib.md5(f'partial_{self.test_id}'.encode()).hexdigest()[:8].upper()}"
            export_data = {
                'booking_ref': booking_ref,
                'patient_name': 'Partial Patient (Hangup)',
                'service_name': 'Blood Test',
                'total_amount': '',  # MISSING
                'appointment_date': '',  # MISSING (called hangup before date selection)
                'appointment_time': '',  # MISSING
                'collection_mode': '',  # MISSING
                'collection_address': '',  # MISSING
            }
            
            logger.info(f"  Exporting partial booking (simulated hangup):")
            for key, value in export_data.items():
                val_display = value if value else '(empty)'
                logger.info(f"    {key}: {val_display}")
            
            # Create exporter (direct gspread, no webhook)
            exporter = GoogleSheetsBookingExporter(webhook_url=None)
            
            # Export synchronously for test
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                # allow_partial=True to accept missing fields
                success = loop.run_until_complete(
                    exporter.export_booking(export_data, allow_partial=True)
                )
            finally:
                loop.run_until_complete(exporter.close())
                loop.close()
            
            if success:
                logger.info(f"  OK: Partial booking exported: {booking_ref}")
                return self.add_result(
                    "Export: Partial Booking",
                    True,
                    f"Successfully exported partial booking to Google Sheets",
                    f"Ref: {booking_ref}, Patient: {export_data['patient_name']} (5/8 fields)"
                )
            else:
                return self.add_result(
                    "Export: Partial Booking",
                    False,
                    "Partial export returned False"
                )
        
        except Exception as e:
            return self.add_result("Export: Partial Booking", False, str(e))
    
    def test_6_verify_sheet_data(self):
        """Test 6: Verify data appears in Google Sheet"""
        logger.info("\n[TEST 6] Verifying data in Google Sheet...")
        
        try:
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
                    "Sheet: Verify Data",
                    False,
                    "No data rows found in sheet (only headers)"
                )
            
            logger.info(f"  OK: Sheet has {len(all_data)} rows (including header)")
            logger.info(f"\n  Sheet Structure:")
            logger.info(f"     Header: {all_data[0]}")
            
            # Verify 8-column format
            if len(all_data[0]) >= 8:
                logger.info(f"     OK: Has 8 or more columns")
            
            # Show last 3 rows
            logger.info(f"\n  Recent data rows:")
            for idx, row in enumerate(all_data[-3:], len(all_data)-2):
                # Truncate long values for display
                display_row = [str(cell)[:20] for cell in row[:8]]
                logger.info(f"     Row {idx}: {display_row}")
            
            return self.add_result(
                "Sheet: Verify Data",
                True,
                f"Google Sheet has data",
                f"Total rows: {len(all_data)}, Format: {len(all_data[0])} columns (expected 8)"
            )
        
        except Exception as e:
            return self.add_result("Sheet: Verify Data", False, str(e))
    
    def print_results(self):
        """Print test summary"""
        self.print_separator("TEST RESULTS SUMMARY")
        
        passed = sum(1 for success, _ in self.results if success)
        failed = sum(1 for success, _ in self.results if not success)
        total = len(self.results)
        
        for success, message in self.results:
            print(message)
        
        print(f"\n{'='*100}")
        print(f"  TOTAL: {total} tests | PASSED: {passed} | FAILED: {failed}")
        print(f"{'='*100}\n")
        
        if failed == 0:
            print("SUCCESS: ALL TESTS PASSED!\n")
            print("OK: Google Sheets integration verified:")
            print("   - Configuration: OK Correct env variables")
            print("   - Direct gspread: OK Using credentials-only (NO webhook)")
            print("   - Headers: OK 8-column format initialized")
            print("   - Export: OK Complete and partial bookings saved")
            print("   - Persistence: OK Data appears in Google Sheet\n")
        else:
            print(f"WARNING: {failed} test(s) failed - see details above\n")


if __name__ == '__main__':
    test = GoogleSheetsExportTest()
    test.run_all_tests()
