#!/usr/bin/env python
"""Quick test to write booking data directly to Google Sheets"""

import os
import sys
from datetime import datetime

print("\n" + "="*80)
print("GOOGLE SHEETS DIRECT WRITE TEST")
print("="*80)

# Check environment
creds_file = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
sheet_id = os.getenv('GOOGLE_SHEET_ID')
tab_name = os.getenv('GOOGLE_SHEET_TAB', 'Apollo_healthcare')

print(f"\n[CONFIG]")
print(f"  Credentials: {creds_file}")
print(f"  Sheet ID: {sheet_id}")
print(f"  Tab: {tab_name}")

if not creds_file or not sheet_id:
    print("\n[ERROR] Missing credentials or sheet ID")
    sys.exit(1)

if not os.path.exists(creds_file):
    print(f"\n[ERROR] Credentials file not found: {creds_file}")
    sys.exit(1)

print(f"\n[OK] Credentials file exists")

# Try to import gspread
try:
    import gspread
    from google.oauth2.service_account import Credentials
    print("[OK] gspread library imported")
except ImportError as e:
    print(f"[ERROR] Failed to import gspread: {e}")
    print("[INFO] Install with: pip install gspread google-auth-oauthlib")
    sys.exit(1)

try:
    print(f"\n[SETUP] Authenticating with Google...")
    
    # Authenticate
    credentials = Credentials.from_service_account_file(
        creds_file,
        scopes=['https://www.googleapis.com/auth/spreadsheets']
    )
    
    gc = gspread.authorize(credentials)
    print("[OK] Authentication successful")
    
    # Open spreadsheet
    print(f"\n[OPEN] Opening spreadsheet: {sheet_id}")
    spreadsheet = gc.open_by_key(sheet_id)
    print(f"[OK] Spreadsheet opened: {spreadsheet.title}")
    
    # Get or create worksheet
    print(f"\n[TAB] Looking for tab: {tab_name}")
    try:
        worksheet = spreadsheet.worksheet(tab_name)
        print(f"[OK] Found existing tab")
    except gspread.exceptions.WorksheetNotFound:
        print(f"[CREATE] Creating new tab: {tab_name}")
        worksheet = spreadsheet.add_worksheet(title=tab_name, rows=1000, cols=50)
        print(f"[OK] Tab created")
    
    # Check headers
    print(f"\n[HEADERS] Checking first row...")
    first_row = worksheet.row_values(1)
    
    if first_row and len(first_row) > 0:
        non_empty = [h for h in first_row if h]
        print(f"[INFO] Found {len(non_empty)} existing headers")
        for idx, header in enumerate(non_empty[:10], 1):
            print(f"  {idx}. {header}")
    else:
        print("[INFO] No headers found in row 1")
    
    # Prepare test booking data
    print(f"\n[DATA] Preparing test booking row...")
    
    test_booking = {
        'booking_ref': f"TEST-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        'patient_name': "Test Patient Direct",
        'service_name': "Direct Write Test Service",
        'total_amount': 999.99,
        'appointment_date': datetime.now().strftime("%Y-%m-%d"),
        'appointment_time': "14:30",
        'collection_mode': "home",
        'collection_address': "Direct Test Address, City",
    }
    
    # Prepare row in correct order
    from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
    
    REQUIRED_FIELDS = GoogleSheetsBookingExporter.REQUIRED_FIELDS
    
    row_data = []
    print(f"[ROW] Data to write (8 columns):")
    for idx, field in enumerate(REQUIRED_FIELDS, 1):
        value = test_booking.get(field, '')
        row_data.append(str(value))
        print(f"  {idx}. {field}: {value}")
    
    # Append row
    print(f"\n[APPEND] Appending row to sheet...")
    worksheet.append_row(row_data, table_range="A1")
    print(f"[OK] Row appended successfully!")
    
    # Verify by reading last few rows
    print(f"\n[VERIFY] Reading last 3 rows from sheet...")
    all_rows = worksheet.get_all_values()
    
    if len(all_rows) > 1:
        # Get last 3 rows (excluding header if exists)
        last_rows = all_rows[-3:]
        for idx, row in enumerate(last_rows, len(all_rows)-2):
            print(f"  Row {idx}: {row[:3]}...")  # Show first 3 columns
    
    print(f"\n[SUCCESS] Test completed successfully!")
    print(f"[INFO] Go to Google Sheets to verify the new row was added:")
    print(f"  Sheet: {sheet_id}")
    print(f"  Tab: {tab_name}")
    print(f"  Look for booking ref: {test_booking['booking_ref']}")

except Exception as e:
    print(f"\n[ERROR] {str(e)}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
