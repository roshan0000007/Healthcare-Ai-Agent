"""
Google Sheets Booking Exporter
Exports completed bookings to Google Sheets with 8 required columns only.
Automatically creates columns matching required booking fields.
"""

import logging
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime
import aiohttp
import json
import os

logger = logging.getLogger(__name__)


class GoogleSheetsBookingExporter:
    """
    Export booking data to Google Sheets via webhook.
    
    Features:
    - Export only 8 required columns for clean sheet
    - Automatic column creation on first run
    - Retry logic with exponential backoff
    - Async operation to prevent blocking call flow
    - Auto-create column headers on first run
    """
    
    # Field mapping for Google Sheets - 8 REQUIRED COLUMNS ONLY
    # Maps internal field names to Google Sheets column names
    FIELD_MAPPING = {
        'booking_ref': 'Booking Reference',
        'patient_name': 'Patient Name',
        'service_name': 'Service Name',
        'total_amount': 'Total Amount (₹)',
        'appointment_date': 'Date (DD-Mon-YYYY)',
        'appointment_time': 'Time (HH:MM)',
        'collection_mode': 'Collection Mode (Center/Home)',
        'collection_address': 'Collection Address',
    }
    
    # Required fields that must be present (all 8 columns)
    REQUIRED_FIELDS = [
        'booking_ref',
        'patient_name',
        'service_name',
        'total_amount',
        'appointment_date',
        'appointment_time',
        'collection_mode',
        'collection_address',
    ]
    
    def __init__(self, webhook_url: Optional[str] = None):
        self.webhook_url = webhook_url
        self.session: Optional[aiohttp.ClientSession] = None
        self.max_retries = 3
        self.retry_delay = 1  # seconds
    
    @classmethod
    def initialize_sheet_headers(cls):
        """
        Initialize Google Sheet with 8 required column headers on startup.
        Call this once when the application starts.
        """
        try:
            from google.oauth2.service_account import Credentials
            from google.auth.transport.requests import Request
            import gspread
            
            # Get credentials from environment
            creds_file = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            sheet_id = os.getenv('GOOGLE_SHEET_ID')
            tab_name = os.getenv('GOOGLE_SHEET_TAB', 'Apollo_healthcare')
            
            if not creds_file or not sheet_id:
                logger.warning("[GSheetsInit] ⚠️  Missing Google Sheets credentials or sheet ID - skipping header initialization")
                return False
            
            if not os.path.exists(creds_file):
                logger.warning(f"[GSheetsInit] ⚠️  Credentials file not found: {creds_file}")
                return False
            
            logger.info("[GSheetsInit] 📋 Initializing Google Sheet headers (8 columns)...")
            logger.info(f"[GSheetsInit]    ├─ Sheet ID: {sheet_id}")
            logger.info(f"[GSheetsInit]    ├─ Tab Name: {tab_name}")
            logger.info(f"[GSheetsInit]    └─ Credentials: {creds_file}")
            
            # Authenticate with Google Sheets API
            credentials = Credentials.from_service_account_file(
                creds_file,
                scopes=['https://www.googleapis.com/auth/spreadsheets']
            )
            
            # Create gspread client
            gc = gspread.authorize(credentials)
            
            # Open the spreadsheet
            spreadsheet = gc.open_by_key(sheet_id)
            
            # Get or create the worksheet
            try:
                worksheet = spreadsheet.worksheet(tab_name)
                logger.info(f"[GSheetsInit] ✅ Found existing tab: {tab_name}")
            except gspread.exceptions.WorksheetNotFound:
                logger.info(f"[GSheetsInit] 🆕 Creating new tab: {tab_name}")
                worksheet = spreadsheet.add_worksheet(title=tab_name, rows=1000, cols=50)
            
            # Check if headers already exist
            first_row = worksheet.row_values(1)
            
            # Get the required headers (8 columns)
            required_headers = list(cls.FIELD_MAPPING.values())
            
            # Check if headers are correct (8 columns with correct names)
            if first_row and len(first_row) > 0:
                existing_headers = [h for h in first_row if h]  # Get non-empty headers
                
                # If headers exist but there are extra columns (35 columns), clean up
                if len(existing_headers) > len(required_headers):
                    logger.info(f"[GSheetsInit] 🧹 CLEANUP: Found {len(existing_headers)} columns, cleaning to 8 required columns only")
                    
                    # Clear all existing data
                    worksheet.clear()
                    logger.info(f"[GSheetsInit]    ✅ Cleared all existing data")
                    
                    # Add only the 8 required headers
                    headers = required_headers
                    worksheet.insert_rows([headers], 1)
                    
                    logger.info(f"[GSheetsInit] ✅ Cleaned up: 35 → 8 columns")
                    for idx, header in enumerate(headers, 1):
                        logger.info(f"[GSheetsInit]    {idx}. {header}")
                    
                    return True
                
                # If headers match the required 8 columns, all good
                elif existing_headers == required_headers:
                    logger.info(f"[GSheetsInit] ✅ Headers already correct (8 columns)")
                    return True
                else:
                    logger.info(f"[GSheetsInit] ℹ️  Headers exist in row 1")
                    logger.info(f"[GSheetsInit]    Existing: {len(existing_headers)} columns")
                    logger.info(f"[GSheetsInit]    Required: {len(required_headers)} columns")
                    return True
            
            # Prepare headers from FIELD_MAPPING (8 columns only)
            headers = list(cls.FIELD_MAPPING.values())
            
            logger.info(f"[GSheetsInit] 📝 Adding {len(headers)} required column headers...")
            
            # Update first row with headers
            worksheet.insert_rows([headers], 1)
            
            logger.info(f"[GSheetsInit] ✅ Headers added successfully (8 columns)")
            for idx, header in enumerate(headers, 1):
                logger.info(f"[GSheetsInit]    {idx}. {header}")
            
            return True
        
        except ImportError:
            logger.warning("[GSheetsInit] ⚠️  gspread or google-auth not installed - cannot initialize headers")
            logger.warning("[GSheetsInit]    Install with: pip install gspread google-auth-oauthlib google-auth-httplib2")
            return False
        
        except Exception as e:
            logger.error(f"[GSheetsInit] ❌ Error initializing headers: {str(e)}")
            logger.error(f"[GSheetsInit]    Traceback: {str(e)}")
            import traceback
            logger.error(f"[GSheetsInit]    {traceback.format_exc()}")
            return False
    
    async def export_booking(self, booking_data: Dict[str, Any], allow_partial: bool = False) -> bool:
        """
        Export booking to Google Sheets (8 columns only).
        
        Args:
            booking_data: Complete booking data dictionary
            allow_partial: If True, export even with missing fields (for call-end saves)
        
        Returns:
            True if export successful, False otherwise
        """
        # First try direct gspread write (most reliable)
        try:
            success = self._write_to_sheet_direct(booking_data, allow_partial)
            if success:
                logger.info(f"[GSheetsExport] ✅ Successfully exported directly to Google Sheets")
                return True
        except Exception as e:
            logger.warning(f"[GSheetsExport] ⚠️  Direct write failed: {str(e)}")
            # Fall through to webhook
        
        # Fallback to webhook if direct write not available or failed
        if not self.webhook_url:
            logger.warning(f"[GSheetsExport] ⚠️  No webhook URL configured and direct write unavailable - skipping export")
            return False
        
        # Validate required fields (8 columns) - skip if allow_partial is True
        if not allow_partial:
            missing = self._validate_required_fields(booking_data)
            if missing:
                logger.error(f"[GSheetsExport] ❌ Missing required fields: {missing}")
                return False
        else:
            # In partial mode, just log what we have
            missing = self._validate_required_fields(booking_data)
            if missing:
                logger.info(f"[GSheetsExport] ℹ️  Partial export (missing {len(missing)} fields): {missing}")
        
        try:
            # Prepare payload
            payload = self._prepare_payload(booking_data, allow_partial=allow_partial)
            
            export_mode = "partial" if allow_partial else "complete"
            logger.info(f"[GSheetsExport] 📤 Exporting booking to Google Sheets via webhook ({export_mode} mode, 8 columns)")
            logger.info(f"[GSheetsExport]    ├─ Booking Ref: {booking_data.get('booking_ref')}")
            logger.info(f"[GSheetsExport]    ├─ Patient: {booking_data.get('patient_name', 'N/A')}")
            logger.info(f"[GSheetsExport]    ├─ Service: {booking_data.get('service_name', 'N/A')}")
            logger.info(f"[GSheetsExport]    └─ Webhook: {self.webhook_url[:50]}...")
            
            # Send with retry logic
            success = await self._send_with_retry(payload)
            
            if success:
                logger.info(f"[GSheetsExport] ✅ Successfully exported to Google Sheets ({export_mode})")
                logger.info(f"[GSheetsExport]    ├─ Booking Ref: {booking_data.get('booking_ref')}")
                logger.info(f"[GSheetsExport]    └─ Timestamp: {datetime.utcnow().isoformat()}")
            else:
                logger.error(f"[GSheetsExport] ❌ Failed to export after retries ({export_mode})")
                logger.error(f"[GSheetsExport]    └─ Booking Ref: {booking_data.get('booking_ref')}")
            
            return success
        
        except Exception as e:
            logger.error(f"[GSheetsExport] ❌ Export error: {str(e)}")
            logger.error(f"[GSheetsExport]    Booking Ref: {booking_data.get('booking_ref')}")
            import traceback
            logger.error(f"[GSheetsExport]    Traceback: {traceback.format_exc()}")
            return False
    
    def _write_to_sheet_direct(self, booking_data: Dict[str, Any], allow_partial: bool = False) -> bool:
        """
        Write directly to Google Sheets using gspread library.
        This is more reliable than webhook approach.
        
        Args:
            booking_data: Booking data to write
            allow_partial: If True, write even with missing fields
        
        Returns:
            True if successful, False otherwise
        """
        try:
            import gspread
            from google.oauth2.service_account import Credentials
        except ImportError:
            logger.warning("[GSheetsExport] ⚠️  gspread or google-auth not installed, skipping direct write")
            logger.warning("[GSheetsExport]    Install with: pip install gspread google-auth-oauthlib")
            return False
        
        try:
            creds_file = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
            sheet_id = os.getenv('GOOGLE_SHEET_ID')
            tab_name = os.getenv('GOOGLE_SHEET_TAB', 'Apollo_healthcare')
            
            if not creds_file or not sheet_id:
                logger.warning("[GSheetsExport] ⚠️  Missing credentials or sheet ID for direct write")
                return False
            
            if not os.path.exists(creds_file):
                logger.warning(f"[GSheetsExport] ⚠️  Credentials file not found: {creds_file}")
                logger.warning(f"[GSheetsExport]    Checked: {os.path.abspath(creds_file)}")
                return False
            
            # Validate fields
            if not allow_partial:
                missing = self._validate_required_fields(booking_data)
                if missing:
                    logger.error(f"[GSheetsExport] ❌ Missing required fields: {missing}")
                    return False
            
            logger.info("[GSheetsExport] 🔗 Writing directly to Google Sheets via gspread...")
            logger.info(f"[GSheetsExport]    ├─ Credentials: {creds_file}")
            logger.info(f"[GSheetsExport]    ├─ Sheet ID: {sheet_id}")
            logger.info(f"[GSheetsExport]    ├─ Tab: {tab_name}")
            logger.info(f"[GSheetsExport]    └─ Booking Ref: {booking_data.get('booking_ref')}")
            
            # Authenticate
            credentials = Credentials.from_service_account_file(
                creds_file,
                scopes=['https://www.googleapis.com/auth/spreadsheets']
            )
            
            gc = gspread.authorize(credentials)
            spreadsheet = gc.open_by_key(sheet_id)
            
            # Get or create worksheet
            try:
                worksheet = spreadsheet.worksheet(tab_name)
                logger.info(f"[GSheetsExport]    ✓ Found tab: {tab_name}")
            except gspread.exceptions.WorksheetNotFound:
                logger.info(f"[GSheetsExport]    ✓ Creating tab: {tab_name}")
                worksheet = spreadsheet.add_worksheet(title=tab_name, rows=1000, cols=50)
            
            # Prepare row data in correct column order
            row_data = []
            for field_name in self.REQUIRED_FIELDS:
                value = booking_data.get(field_name)
                if value is None:
                    value = '' if allow_partial else 'N/A'
                row_data.append(str(value))
            
            # Append row to sheet
            logger.info(f"[GSheetsExport] 📝 Appending row with 8 columns...")
            worksheet.append_row(row_data, table_range="A1")
            
            logger.info(f"[GSheetsExport] ✅ Row appended successfully")
            for idx, (field, value) in enumerate(zip(self.REQUIRED_FIELDS, row_data), 1):
                logger.info(f"[GSheetsExport]    {idx}. {field}: {str(value)[:50]}")
            
            return True
        
        except Exception as e:
            logger.error(f"[GSheetsExport] ❌ Direct write failed: {str(e)}")
            import traceback
            logger.error(f"[GSheetsExport]    {traceback.format_exc()}")
            return False
    
    def _validate_required_fields(self, booking_data: Dict[str, Any]) -> List[str]:
        """Check for required fields (8 columns only)"""
        missing = []
        for field in self.REQUIRED_FIELDS:
            if field not in booking_data or booking_data[field] is None:
                missing.append(field)
        return missing
    
    def _prepare_payload(self, booking_data: Dict[str, Any], allow_partial: bool = False) -> Dict[str, Any]:
        """
        Prepare payload for Google Sheets webhook (8 columns only).
        
        Converts internal field names to Google Sheets column names.
        Only includes the 8 required columns.
        In partial mode, includes empty strings for missing fields.
        """
        # Map only the 8 required fields to column names
        mapped_data = {}
        
        for internal_name in self.REQUIRED_FIELDS:
            value = booking_data.get(internal_name)
            display_name = self.FIELD_MAPPING.get(internal_name)
            # In partial mode, use empty string for missing values
            mapped_data[display_name] = value if value is not None else ('N/A' if allow_partial else value)
        
        payload = {
            'type': 'booking_export',
            'booking_ref': booking_data.get('booking_ref'),
            'timestamp': datetime.utcnow().isoformat(),
            'data': mapped_data,
        }
        
        logger.info(f"[GSheetsExport] 📋 Prepared payload with 8 required columns")
        for col_name, value in mapped_data.items():
            value_str = str(value)[:50] if value else 'N/A'
            logger.info(f"[GSheetsExport]    ├─ {col_name}: {value_str}")
        
        return payload
    
    async def _send_with_retry(self, payload: Dict[str, Any]) -> bool:
        """
        Send payload to webhook with retry logic.
        
        Uses exponential backoff: 1s, 2s, 4s
        """
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        headers = {
            'Content-Type': 'application/json',
            'User-Agent': 'ApolloHealthcare-BookingExporter/1.0',
        }
        
        for attempt in range(self.max_retries):
            try:
                logger.info(f"[GSheetsExport] 🔄 Sending (attempt {attempt + 1}/{self.max_retries})")
                
                async with self.session.post(
                    self.webhook_url,
                    json=payload,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as response:
                    if response.status == 200:
                        logger.info(f"[GSheetsExport] ✅ Received 200 OK from webhook")
                        return True
                    else:
                        logger.warning(f"[GSheetsExport] ⚠️  Webhook returned {response.status}")
                        response_text = await response.text()
                        logger.warning(f"[GSheetsExport]    Response: {response_text[:200]}")
                        
                        # Don't retry on client errors (4xx)
                        if 400 <= response.status < 500:
                            logger.error(f"[GSheetsExport] ❌ Client error ({response.status}) - not retrying")
                            return False
            
            except asyncio.TimeoutError:
                logger.warning(f"[GSheetsExport] ⏱️  Timeout on attempt {attempt + 1}")
            
            except aiohttp.ClientError as e:
                logger.warning(f"[GSheetsExport] ⚠️  Connection error: {str(e)}")
            
            except Exception as e:
                logger.warning(f"[GSheetsExport] ⚠️  Error: {str(e)}")
            
            # Retry with exponential backoff (except on last attempt)
            if attempt < self.max_retries - 1:
                wait_time = self.retry_delay * (2 ** attempt)
                logger.info(f"[GSheetsExport] ⏳ Waiting {wait_time}s before retry...")
                await asyncio.sleep(wait_time)
        
        logger.error(f"[GSheetsExport] ❌ All {self.max_retries} attempts failed")
        return False
    
    async def close(self):
        """Close async session"""
        if self.session:
            await self.session.close()
    
    @staticmethod
    def prepare_booking_export_data(
        booking_details: Dict[str, Any],
        manager,  # BookingStateManager
        call_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Prepare booking export data with 8 required columns only.
        
        Args:
            booking_details: Details from BookingPersistenceService.persist_complete_booking()
            manager: BookingStateManager instance with all collected data
            call_data: Optional call metadata (ignored - only 8 columns exported)
        
        Returns:
            Dictionary with only 8 required columns for Google Sheets export
        """
        from .patient_lookup_service import sanitize_stored_name
        export_data = {
            # 8 REQUIRED COLUMNS ONLY
            'booking_ref': booking_details.get('booking_ref'),
            'patient_name': sanitize_stored_name(manager.state.patient_name),
            'service_name': manager.state.selected_service_name,
            # Doctor/OPD and some services have no fixed price → 0 instead of None
            # (None made the required-field check reject the whole row)
            'total_amount': manager.state.selected_service_price or 0,
            'appointment_date': manager.state.preferred_date,
            'appointment_time': manager.state.preferred_time,
            'collection_mode': manager.state.collection_mode,
            # Center visits have no address → write a label instead of rejecting the row
            'collection_address': manager.state.collection_address or (
                'Center visit' if manager.state.collection_mode == 'center' else ''),
        }
        
        return export_data
    
    @staticmethod
    def prepare_partial_export_data(
        call_id: str,
        manager,  # BookingStateManager
    ) -> Dict[str, Any]:
        """
        Prepare partial booking export data from current session state.
        Called when call ends, regardless of booking completion status.
        
        Args:
            call_id: Call ID for booking reference
            manager: BookingStateManager instance with collected data
        
        Returns:
            Dictionary with partial data (empty strings for missing fields)
        """
        import hashlib
        from datetime import datetime
        
        # Generate booking ref from call ID if not available
        booking_ref = manager.state.booking_ref or f"PARTIAL-{hashlib.md5(call_id.encode()).hexdigest()[:8].upper()}"
        
        from .patient_lookup_service import sanitize_stored_name
        
        # Collect whatever data is available
        export_data = {
            # 8 COLUMNS - use empty string for missing
            'booking_ref': booking_ref,
            'patient_name': sanitize_stored_name(manager.state.patient_name) or '',
            'service_name': manager.state.selected_service_name or '',
            'total_amount': manager.state.selected_service_price or '',
            'appointment_date': manager.state.preferred_date or '',
            'appointment_time': manager.state.preferred_time or '',
            'collection_mode': manager.state.collection_mode or '',
            'collection_address': manager.state.collection_address or '',
        }
        
        logger.info(f"[GSheetsPartial] 📋 Prepared partial export for call: {call_id}")
        logger.info(f"[GSheetsPartial]    ├─ Booking Ref: {booking_ref}")
        logger.info(f"[GSheetsPartial]    ├─ Patient: {export_data.get('patient_name', 'N/A')}")
        logger.info(f"[GSheetsPartial]    ├─ Service: {export_data.get('service_name', 'N/A')}")
        logger.info(f"[GSheetsPartial]    ├─ Date: {export_data.get('appointment_date', 'N/A')}")
        logger.info(f"[GSheetsPartial]    └─ Time: {export_data.get('appointment_time', 'N/A')}")
        
        return export_data
