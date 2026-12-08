"""
Lead Storage Service
Handles saving call data to Google Sheets with webhook payload format
"""

import logging
import aiohttp
from typing import Optional, Dict, Any
from datetime import datetime
import json

logger = logging.getLogger(__name__)


class LeadStorageService:
    """Service for storing call leads to Google Sheets"""
    
    def __init__(self, webhook_url: Optional[str] = None):
        """Initialize lead storage service
        
        Args:
            webhook_url: Google Sheets webhook URL for appending rows
        """
        self.webhook_url = webhook_url
        self.session: Optional[aiohttp.ClientSession] = None
        
        logger.info(f"[LeadStorageService] Initialized: webhook_url={'configured' if webhook_url else 'not configured'}")
    
    async def initialize(self):
        """Initialize async session"""
        if self.session is None:
            self.session = aiohttp.ClientSession()
            logger.info("[LeadStorageService] Async session initialized")
    
    async def close(self):
        """Close async session"""
        if self.session:
            await self.session.close()
            self.session = None
            logger.info("[LeadStorageService] Async session closed")
    
    async def save_requirements(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Save requirements/lead to Google Sheets
        
        This method accepts the existing payload format and converts it
        to the new webhook schema format.
        
        Args:
            payload: Dictionary with call data
        
        Returns:
            Dictionary with success status and response details
        """
        try:
            await self.initialize()
            
            if not self.webhook_url:
                logger.warning("[LeadStorageService] ⚠️ Webhook URL not configured")
                return {"success": False, "message": "Webhook URL not configured"}
            
            # Convert old payload format to new webhook schema
            webhook_payload = self._convert_to_webhook_payload(payload)
            
            logger.info(f"[LeadStorageService] 📤 Sending to Google Sheets webhook...")
            logger.info(f"[LeadStorageService] Payload: {json.dumps(webhook_payload, indent=2)}")
            
            # Send to webhook
            async with self.session.post(
                self.webhook_url,
                json=webhook_payload,
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                if response.status in [200, 201]:
                    response_data = await response.json()
                    logger.info(f"[LeadStorageService] ✅ Successfully saved to Google Sheets")
                    logger.info(f"[LeadStorageService] Response: {response_data}")
                    return {"success": True, "data": response_data}
                else:
                    error_text = await response.text()
                    logger.error(f"[LeadStorageService] ❌ Webhook failed: {response.status}")
                    logger.error(f"[LeadStorageService] Error: {error_text}")
                    return {"success": False, "message": f"Webhook returned {response.status}", "error": error_text}
        
        except aiohttp.ClientError as e:
            logger.error(f"[LeadStorageService] ❌ Connection error: {e}")
            return {"success": False, "message": f"Connection error: {str(e)}"}
        except Exception as e:
            logger.error(f"[LeadStorageService] ❌ Error saving to sheets: {e}", exc_info=True)
            return {"success": False, "message": f"Error: {str(e)}"}
    
    def _convert_to_webhook_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Convert old payload format to new webhook schema
        
        Args:
            payload: Old format with fields like call_session_id, mobile_number, etc.
        
        Returns:
            Payload in new webhook format with all required fields
        """
        
        # Map old fields to new webhook schema
        webhook_payload = {
            # Call Identification
            "call_id": payload.get("call_session_id", payload.get("call_id", "")),
            "timestamp": payload.get("call_timestamp", datetime.utcnow().isoformat()),
            
            # Language & Detection
            "language_detected": self._map_language(payload.get("detected_language", "English")),
            
            # Patient Type
            "patient_type": self._detect_patient_type(payload),
            "patient_id": None,  # Will be set if patient exists in DB
            
            # Patient Information
            "patient_name": payload.get("customer_name", ""),
            "mobile_number": payload.get("mobile_number", ""),
            "age": self._extract_age(payload),
            "gender": self._extract_gender(payload),
            
            # Service/Intent
            "intent": self._map_intent(payload.get("interested_products", "")),
            "service_or_doctor_name": payload.get("interested_products", ""),
            
            # Appointment Details
            "collection_mode": self._extract_collection_mode(payload),
            "address": payload.get("location", ""),
            "preferred_date_time": self._extract_preferred_datetime(payload),
            
            # Medical Information
            "prep_and_prescription_notes": self._extract_prep_notes(payload),
            "urgency_level": self._extract_urgency(payload),
            
            # Call Status
            "call_status": self._extract_call_status(payload),
            "call_summary": self._generate_call_summary(payload)
        }
        
        return webhook_payload
    
    @staticmethod
    def _map_language(language: str) -> str:
        """Map internal language codes to webhook format
        
        Args:
            language: Language code or name
        
        Returns:
            Mapped language name
        """
        language_map = {
            'en': 'English',
            'en-IN': 'English',
            'hi': 'Hindi',
            'hi-IN': 'Hindi',
            'bn': 'Bengali',
            'bn-IN': 'Bengali',
            'english': 'English',
            'hindi': 'Hindi',
            'bengali': 'Bengali',
        }
        
        return language_map.get(language.lower(), 'English')
    
    @staticmethod
    def _detect_patient_type(payload: Dict[str, Any]) -> str:
        """Detect if patient is new or existing
        
        Args:
            payload: Call payload
        
        Returns:
            'new_patient' or 'existing_patient'
        """
        # If customer_name captured and no previous data, likely new patient
        if payload.get("customer_name") and payload.get("customer_name") != "N/A":
            # Check if we have any existing patient ID or history
            # For now, assume new patient if name captured
            return "new_patient"
        
        return "existing_patient"
    
    @staticmethod
    def _extract_age(payload: Dict[str, Any]) -> Optional[int]:
        """Extract age from payload
        
        Args:
            payload: Call payload
        
        Returns:
            Age as integer or None
        """
        # Age might be in extracted_slots or customer info
        # For now, return None as age extraction from conversation requires NLP
        return None
    
    @staticmethod
    def _extract_gender(payload: Dict[str, Any]) -> Optional[str]:
        """Extract gender from payload
        
        Args:
            payload: Call payload
        
        Returns:
            Gender (Male, Female, Other) or None
        """
        # Gender might be inferred from customer name or conversation
        # For now, return None as requires advanced NLP
        return None
    
    @staticmethod
    def _map_intent(intent: str) -> str:
        """Map service/product to intent
        
        Args:
            intent: Service or product name
        
        Returns:
            Mapped intent code
        """
        intent_map = {
            'cardiac': 'cardiac_package',
            'cardiac package': 'cardiac_package',
            'usg': 'ultrasound_usg',
            'ultrasound': 'ultrasound_usg',
            'ultrasound (usg)': 'ultrasound_usg',
            'whole abdomen': 'ultrasound_usg',
            'pathology': 'pathology_blood_test',
            'blood test': 'pathology_blood_test',
            'wellness': 'wellness_checkup',
            'checkup': 'wellness_checkup',
            'pregnancy': 'pregnancy_package',
            'covid': 'covid_test',
        }
        
        intent_lower = intent.lower()
        
        # Direct match
        if intent_lower in intent_map:
            return intent_map[intent_lower]
        
        # Partial match
        for key, value in intent_map.items():
            if key in intent_lower or intent_lower in key:
                return value
        
        # Default
        return "general_inquiry"
    
    @staticmethod
    def _extract_collection_mode(payload: Dict[str, Any]) -> str:
        """Extract collection/appointment mode
        
        Args:
            payload: Call payload
        
        Returns:
            Collection mode (center_visit, home_collection, telemedicine)
        """
        # Check if address mentioned (home collection) or center visit
        if payload.get("location") and payload.get("location") != "N/A":
            return "center_visit"  # Default to center if location given
        
        # Could be inferred from conversation
        return "center_visit"  # Default
    
    @staticmethod
    def _extract_preferred_datetime(payload: Dict[str, Any]) -> Optional[str]:
        """Extract preferred date and time
        
        Args:
            payload: Call payload
        
        Returns:
            Formatted date-time string or None
        """
        # This would come from conversation extraction or NER
        # For now, return None
        return None
    
    @staticmethod
    def _extract_prep_notes(payload: Dict[str, Any]) -> str:
        """Extract preparation and prescription notes
        
        Args:
            payload: Call payload
        
        Returns:
            Prep notes string
        """
        # Could include fasting instructions, prescriptions, etc.
        # Extracted from conversation during call
        return payload.get("bulk_and_other_requirements", "")
    
    @staticmethod
    def _extract_urgency(payload: Dict[str, Any]) -> str:
        """Extract urgency level
        
        Args:
            payload: Call payload
        
        Returns:
            Urgency level (normal, high, emergency)
        """
        # Inferred from customer tone, intent, and conversation
        return "normal"  # Default
    
    @staticmethod
    def _extract_call_status(payload: Dict[str, Any]) -> str:
        """Extract call status
        
        Args:
            payload: Call payload
        
        Returns:
            Call status (appointment_requested, inquiry_only, follow_up_required, etc.)
        """
        # Determine from collected data and conversation
        if payload.get("interested_products") and payload.get("interested_products") != "N/A":
            return "appointment_requested"
        
        return "inquiry_only"
    
    @staticmethod
    def _generate_call_summary(payload: Dict[str, Any]) -> str:
        """Generate a summary of the call
        
        Args:
            payload: Call payload
        
        Returns:
            Call summary string
        """
        parts = []
        
        # Patient info
        if payload.get("customer_name") and payload.get("customer_name") != "N/A":
            parts.append(f"Patient {payload['customer_name']}")
        
        # Service requested
        if payload.get("interested_products") and payload.get("interested_products") != "N/A":
            parts.append(f"requested {payload['interested_products']}")
        
        # Timing
        if payload.get("call_timestamp"):
            parts.append(f"on {payload['call_timestamp'][:10]}")
        
        # Additional notes
        if payload.get("bulk_and_other_requirements") and payload.get("bulk_and_other_requirements") != "N/A":
            parts.append(f". Notes: {payload['bulk_and_other_requirements'][:50]}")
        
        summary = " ".join(parts)
        return summary if summary else "Call inquiry received"


# Global instance
_lead_storage_service: Optional[LeadStorageService] = None


def get_lead_storage_service(webhook_url: Optional[str] = None) -> LeadStorageService:
    """Get global lead storage service instance
    
    Args:
        webhook_url: Optional webhook URL (uses env var if not provided)
    
    Returns:
        LeadStorageService instance
    """
    global _lead_storage_service
    
    if _lead_storage_service is None:
        if not webhook_url:
            from ..config import GOOGLE_SHEET_ID
            # Construct webhook URL from sheet ID if available
            if GOOGLE_SHEET_ID:
                # You'll need to set the actual webhook URL in env variable
                from ..config import os
                webhook_url = os.getenv('GOOGLE_SHEETS_WEBHOOK_URL', '')
        
        _lead_storage_service = LeadStorageService(webhook_url=webhook_url)
    
    return _lead_storage_service


def init_lead_storage_service(webhook_url: str) -> LeadStorageService:
    """Initialize global lead storage service
    
    Args:
        webhook_url: Google Sheets webhook URL
    
    Returns:
        LeadStorageService instance
    """
    global _lead_storage_service
    _lead_storage_service = LeadStorageService(webhook_url=webhook_url)
    return _lead_storage_service
