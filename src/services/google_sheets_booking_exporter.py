"""
Google Sheets Booking Exporter
Exports completed bookings to Google Sheets with dynamic column mapping.
Automatically creates columns matching booking fields.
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
    - Dynamic column mapping from booking fields
    - Automatic column creation for new fields
    - Multi-language field names
    - Retry logic with exponential backoff
    - Async operation to prevent blocking call flow
    - Auto-create column headers on first run
    """
    
    # Field mapping for Google Sheets columns
    # Maps internal field names to Google Sheets column names
    FIELD_MAPPING = {
        # Booking Reference & IDs
        'booking_id': 'Booking ID',
        'booking_ref': 'Booking Reference',
        'call_id': 'Call ID',
        'tenant_id': 'Tenant ID',
        
        # Patient Information
        'patient_id': 'Patient ID',
        'patient_name': 'Patient Name',
        'patient_phone': 'Patient Phone',
        'patient_age': 'Patient Age',
        'patient_gender': 'Patient Gender',
        'patient_email': 'Patient Email',
        'is_new_patient': 'New Patient',
        
        # Service Information
        'service_type': 'Service Type',  # test/package
        'service_id': 'Service ID',
        'service_name': 'Service Name',
        'service_price': 'Service Price',
        
        # Appointment Details
        'appointment_date': 'Appointment Date',
        'appointment_time': 'Appointment Time',
        'slot_id': 'Slot ID',
        'appointment_duration': 'Duration',
        
        # Collection Information
        'collection_mode': 'Collection Mode',  # center/home
        'collection_center': 'Collection Center',
        'collection_address': 'Collection Address',
        'collection_pin': 'Collection PIN',
        
        # Booking Details
        'total_amount': 'Total Amount',
        'payment_status': 'Payment Status',
        'booking_status': 'Booking Status',
        'confirmation_sent': 'Confirmation Sent',
        
        # Call Information
        'call_duration': 'Call Duration (sec)',
        'call_language': 'Language',
        'stt_confidence_avg': 'STT Confidence',
        'turns_taken': 'Turns Taken',
        
        # Timestamps
        'booking_created_at': 'Booking Created',
        'call_started_at': 'Call Started',
        'call_ended_at': 'Call Ended',
        'exported_at': 'Exported At',
    }
    
    # Required fields that must be present
    REQUIRED_FIELDS = [
        'booking_ref',
        'patient_name',
        'patient_phone',
        'service_name',
        'appointment_date',
        'appointment_time',
        'collection_mode',
        'total_amount',
        'booking_status',
    ]
    
    def __init__(self, webhook_url: Optional[str] = None):
        self.webhook_url = webhook_url
        self.session: Optional[aiohttp.ClientSession] = None
        self.max_retries = 3
        self.retry_delay = 1  # seconds
    
    @classmethod
    def initialize_sheet_headers(cls):
        """
        Initialize Google Sheet with column headers on startup.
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
            
            logger.info("[GSheetsInit] 📋 Initializing Google Sheet headers...")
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
            
            if first_row and len(first_row) > 0 and first_row[0]:
                logger.info(f"[GSheetsInit] ℹ️  Headers already exist in row 1")
                logger.info(f"[GSheetsInit]    First row has {len([x for x in first_row if x])} columns")
                return True
            
            # Prepare headers from FIELD_MAPPING
            headers = list(cls.FIELD_MAPPING.values())
            
            logger.info(f"[GSheetsInit] 📝 Adding {len(headers)} column headers...")
            
            # Update first row with headers
            worksheet.insert_rows([headers], 1)
            
            logger.info(f"[GSheetsInit] ✅ Headers added successfully")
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
    
    async def export_booking(self, booking_data: Dict[str, Any]) -> bool:
        """
        Export booking to Google Sheets.
        
        Args:
            booking_data: Complete booking data dictionary
        
        Returns:
            True if export successful, False otherwise
        """
        if not self.webhook_url:
            logger.warning(f"[GSheetsExport] ⚠️  No webhook URL configured - skipping export")
            return False
        
        # Validate required fields
        missing = self._validate_required_fields(booking_data)
        if missing:
            logger.error(f"[GSheetsExport] ❌ Missing required fields: {missing}")
            return False
        
        try:
            # Prepare payload
            payload = self._prepare_payload(booking_data)
            
            logger.info(f"[GSheetsExport] 📤 Exporting booking to Google Sheets")
            logger.info(f"[GSheetsExport]    ├─ Booking Ref: {booking_data.get('booking_ref')}")
            logger.info(f"[GSheetsExport]    ├─ Patient: {booking_data.get('patient_name')}")
            logger.info(f"[GSheetsExport]    ├─ Service: {booking_data.get('service_name')}")
            logger.info(f"[GSheetsExport]    └─ Webhook: {self.webhook_url[:50]}...")
            
            # Send with retry logic
            success = await self._send_with_retry(payload)
            
            if success:
                logger.info(f"[GSheetsExport] ✅ Successfully exported to Google Sheets")
                logger.info(f"[GSheetsExport]    ├─ Booking Ref: {booking_data.get('booking_ref')}")
                logger.info(f"[GSheetsExport]    └─ Timestamp: {booking_data.get('exported_at')}")
            else:
                logger.error(f"[GSheetsExport] ❌ Failed to export after retries")
                logger.error(f"[GSheetsExport]    └─ Booking Ref: {booking_data.get('booking_ref')}")
            
            return success
        
        except Exception as e:
            logger.error(f"[GSheetsExport] ❌ Export error: {str(e)}")
            logger.error(f"[GSheetsExport]    Booking Ref: {booking_data.get('booking_ref')}")
            import traceback
            logger.error(f"[GSheetsExport]    Traceback: {traceback.format_exc()}")
            return False
    
    def _validate_required_fields(self, booking_data: Dict[str, Any]) -> List[str]:
        """Check for required fields"""
        missing = []
        for field in self.REQUIRED_FIELDS:
            if field not in booking_data or booking_data[field] is None:
                missing.append(field)
        return missing
    
    def _prepare_payload(self, booking_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Prepare payload for Google Sheets webhook.
        
        Converts internal field names to Google Sheets column names.
        Includes dynamic column metadata for new fields.
        """
        # Ensure exported_at is set
        if 'exported_at' not in booking_data:
            booking_data['exported_at'] = datetime.utcnow().isoformat()
        
        # Map fields to column names
        mapped_data = {}
        columns_metadata = []
        
        for internal_name, value in booking_data.items():
            # Get display name from mapping
            display_name = self.FIELD_MAPPING.get(internal_name, internal_name)
            
            # Store mapped value
            mapped_data[display_name] = value
            
            # Track column metadata for new fields
            if internal_name not in self.FIELD_MAPPING:
                columns_metadata.append({
                    'field': internal_name,
                    'display_name': display_name,
                    'value_type': type(value).__name__,
                })
        
        payload = {
            'type': 'booking_export',
            'booking_ref': booking_data.get('booking_ref'),
            'timestamp': booking_data.get('exported_at'),
            'data': mapped_data,
        }
        
        # Include metadata if there are new columns
        if columns_metadata:
            payload['new_columns'] = columns_metadata
            logger.info(f"[GSheetsExport] 📋 New columns detected: {len(columns_metadata)}")
            for col in columns_metadata:
                logger.info(f"[GSheetsExport]    ├─ {col['display_name']} ({col['value_type']})")
        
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
        Prepare complete booking export data from booking details and call data.
        
        Args:
            booking_details: Details from BookingPersistenceService.persist_complete_booking()
            manager: BookingStateManager instance with all collected data
            call_data: Optional call metadata (duration, language, STT confidence, etc.)
        
        Returns:
            Dictionary ready for Google Sheets export
        """
        export_data = {
            # Booking Reference & IDs
            'booking_id': booking_details.get('booking_id'),
            'booking_ref': booking_details.get('booking_ref'),
            'call_id': manager.state.call_id,
            'tenant_id': manager.state.tenant_id,
            
            # Patient Information
            'patient_id': manager.state.patient_id,
            'patient_name': manager.state.patient_name,
            'patient_phone': manager.state.patient_phone,
            'patient_age': manager.state.patient_age,
            'patient_gender': manager.state.patient_gender,
            'patient_email': getattr(manager.state, 'patient_email', None),
            'is_new_patient': manager.state.is_new_patient,
            
            # Service Information
            'service_type': manager.state.selected_service_type,
            'service_id': manager.state.selected_service_id,
            'service_name': manager.state.selected_service_name,
            'service_price': manager.state.selected_service_price,
            
            # Appointment Details
            'appointment_date': manager.state.preferred_date,
            'appointment_time': manager.state.preferred_time,
            'slot_id': manager.state.slot_id,
            
            # Collection Information
            'collection_mode': manager.state.collection_mode,
            'collection_address': manager.state.collection_address,
            'collection_pin': manager.state.collection_pin,
            
            # Booking Details
            'total_amount': manager.state.selected_service_price,
            'payment_status': 'pending',  # Will be updated after payment
            'booking_status': 'confirmed',
            'confirmation_sent': True,
            
            # Timestamps
            'booking_created_at': datetime.utcnow().isoformat(),
            'exported_at': datetime.utcnow().isoformat(),
        }
        
        # Add optional call data
        if call_data:
            export_data.update(call_data)
        
        return export_data
    
    # Field mapping for Google Sheets columns
    # Maps internal field names to Google Sheets column names
    FIELD_MAPPING = {
        # Booking Reference & IDs
        'booking_id': 'Booking ID',
        'booking_ref': 'Booking Reference',
        'call_id': 'Call ID',
        'tenant_id': 'Tenant ID',
        
        # Patient Information
        'patient_id': 'Patient ID',
        'patient_name': 'Patient Name',
        'patient_phone': 'Patient Phone',
        'patient_age': 'Patient Age',
        'patient_gender': 'Patient Gender',
        'patient_email': 'Patient Email',
        'is_new_patient': 'New Patient',
        
        # Service Information
        'service_type': 'Service Type',  # test/package
        'service_id': 'Service ID',
        'service_name': 'Service Name',
        'service_price': 'Service Price',
        
        # Appointment Details
        'appointment_date': 'Appointment Date',
        'appointment_time': 'Appointment Time',
        'slot_id': 'Slot ID',
        'appointment_duration': 'Duration',
        
        # Collection Information
        'collection_mode': 'Collection Mode',  # center/home
        'collection_center': 'Collection Center',
        'collection_address': 'Collection Address',
        'collection_pin': 'Collection PIN',
        
        # Booking Details
        'total_amount': 'Total Amount',
        'payment_status': 'Payment Status',
        'booking_status': 'Booking Status',
        'confirmation_sent': 'Confirmation Sent',
        
        # Call Information
        'call_duration': 'Call Duration (sec)',
        'call_language': 'Language',
        'stt_confidence_avg': 'STT Confidence',
        'turns_taken': 'Turns Taken',
        
        # Timestamps
        'booking_created_at': 'Booking Created',
        'call_started_at': 'Call Started',
        'call_ended_at': 'Call Ended',
        'exported_at': 'Exported At',
    }
    
    # Required fields that must be present
    REQUIRED_FIELDS = [
        'booking_ref',
        'patient_name',
        'patient_phone',
        'service_name',
        'appointment_date',
        'appointment_time',
        'collection_mode',
        'total_amount',
        'booking_status',
    ]
    
    def __init__(self, webhook_url: Optional[str] = None):
        self.webhook_url = webhook_url
        self.session: Optional[aiohttp.ClientSession] = None
        self.max_retries = 3
        self.retry_delay = 1  # seconds
    
    async def export_booking(self, booking_data: Dict[str, Any]) -> bool:
        """
        Export booking to Google Sheets.
        
        Args:
            booking_data: Complete booking data dictionary
        
        Returns:
            True if export successful, False otherwise
        """
        if not self.webhook_url:
            logger.warning(f"[GSheetsExport] ⚠️  No webhook URL configured - skipping export")
            return False
        
        # Validate required fields
        missing = self._validate_required_fields(booking_data)
        if missing:
            logger.error(f"[GSheetsExport] ❌ Missing required fields: {missing}")
            return False
        
        try:
            # Prepare payload
            payload = self._prepare_payload(booking_data)
            
            logger.info(f"[GSheetsExport] 📤 Exporting booking to Google Sheets")
            logger.info(f"[GSheetsExport]    ├─ Booking Ref: {booking_data.get('booking_ref')}")
            logger.info(f"[GSheetsExport]    ├─ Patient: {booking_data.get('patient_name')}")
            logger.info(f"[GSheetsExport]    ├─ Service: {booking_data.get('service_name')}")
            logger.info(f"[GSheetsExport]    └─ Webhook: {self.webhook_url[:50]}...")
            
            # Send with retry logic
            success = await self._send_with_retry(payload)
            
            if success:
                logger.info(f"[GSheetsExport] ✅ Successfully exported to Google Sheets")
                logger.info(f"[GSheetsExport]    ├─ Booking Ref: {booking_data.get('booking_ref')}")
                logger.info(f"[GSheetsExport]    └─ Timestamp: {booking_data.get('exported_at')}")
            else:
                logger.error(f"[GSheetsExport] ❌ Failed to export after retries")
                logger.error(f"[GSheetsExport]    └─ Booking Ref: {booking_data.get('booking_ref')}")
            
            return success
        
        except Exception as e:
            logger.error(f"[GSheetsExport] ❌ Export error: {str(e)}")
            logger.error(f"[GSheetsExport]    Booking Ref: {booking_data.get('booking_ref')}")
            import traceback
            logger.error(f"[GSheetsExport]    Traceback: {traceback.format_exc()}")
            return False
    
    def _validate_required_fields(self, booking_data: Dict[str, Any]) -> List[str]:
        """Check for required fields"""
        missing = []
        for field in self.REQUIRED_FIELDS:
            if field not in booking_data or booking_data[field] is None:
                missing.append(field)
        return missing
    
    def _prepare_payload(self, booking_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Prepare payload for Google Sheets webhook.
        
        Converts internal field names to Google Sheets column names.
        Includes dynamic column metadata for new fields.
        """
        # Ensure exported_at is set
        if 'exported_at' not in booking_data:
            booking_data['exported_at'] = datetime.utcnow().isoformat()
        
        # Map fields to column names
        mapped_data = {}
        columns_metadata = []
        
        for internal_name, value in booking_data.items():
            # Get display name from mapping
            display_name = self.FIELD_MAPPING.get(internal_name, internal_name)
            
            # Store mapped value
            mapped_data[display_name] = value
            
            # Track column metadata for new fields
            if internal_name not in self.FIELD_MAPPING:
                columns_metadata.append({
                    'field': internal_name,
                    'display_name': display_name,
                    'value_type': type(value).__name__,
                })
        
        payload = {
            'type': 'booking_export',
            'booking_ref': booking_data.get('booking_ref'),
            'timestamp': booking_data.get('exported_at'),
            'data': mapped_data,
        }
        
        # Include metadata if there are new columns
        if columns_metadata:
            payload['new_columns'] = columns_metadata
            logger.info(f"[GSheetsExport] 📋 New columns detected: {len(columns_metadata)}")
            for col in columns_metadata:
                logger.info(f"[GSheetsExport]    ├─ {col['display_name']} ({col['value_type']})")
        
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
        Prepare complete booking export data from booking details and call data.
        
        Args:
            booking_details: Details from BookingPersistenceService.persist_complete_booking()
            manager: BookingStateManager instance with all collected data
            call_data: Optional call metadata (duration, language, STT confidence, etc.)
        
        Returns:
            Dictionary ready for Google Sheets export
        """
        export_data = {
            # Booking Reference & IDs
            'booking_id': booking_details.get('booking_id'),
            'booking_ref': booking_details.get('booking_ref'),
            'call_id': manager.state.call_id,
            'tenant_id': manager.state.tenant_id,
            
            # Patient Information
            'patient_id': manager.state.patient_id,
            'patient_name': manager.state.patient_name,
            'patient_phone': manager.state.patient_phone,
            'patient_age': manager.state.patient_age,
            'patient_gender': manager.state.patient_gender,
            'patient_email': getattr(manager.state, 'patient_email', None),
            'is_new_patient': manager.state.is_new_patient,
            
            # Service Information
            'service_type': manager.state.selected_service_type,
            'service_id': manager.state.selected_service_id,
            'service_name': manager.state.selected_service_name,
            'service_price': manager.state.selected_service_price,
            
            # Appointment Details
            'appointment_date': manager.state.preferred_date,
            'appointment_time': manager.state.preferred_time,
            'slot_id': manager.state.slot_id,
            
            # Collection Information
            'collection_mode': manager.state.collection_mode,
            'collection_address': manager.state.collection_address,
            'collection_pin': manager.state.collection_pin,
            
            # Booking Details
            'total_amount': manager.state.selected_service_price,
            'payment_status': 'pending',  # Will be updated after payment
            'booking_status': 'confirmed',
            'confirmation_sent': True,
            
            # Timestamps
            'booking_created_at': datetime.utcnow().isoformat(),
            'exported_at': datetime.utcnow().isoformat(),
        }
        
        # Add optional call data
        if call_data:
            export_data.update(call_data)
        
        return export_data
