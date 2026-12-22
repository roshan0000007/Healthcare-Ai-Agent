"""
Spark CRM Booking Exporter

Pushes COMPLETED bookings to Spark CRM (public direct-acquisition endpoint).
Runs alongside the Google Sheets export, in a background thread, so a slow or
failing CRM never blocks the call.

Payload sent (statusId / sourceId are fixed, read from .env):
{
  "patient": "<patient name>",
  "email": "<patient email, if collected>",
  "phone": "<10-digit phone>",
  "company": CRM_DEFAULT_COMPANY,
  "score": CRM_DEFAULT_SCORE,
  "statusId": CRM_STATUS_ID,
  "sourceId": CRM_SOURCE_ID,
  "customData": {
    "booking_reference", "patient_name", "service_name", "total_amount",
    "date" (YYYY-MM-DD), "time" (HH:MM), "collection_mode" (HOME/CENTER),
    "collection_address"
  }
}
"""

import logging
import re
import threading
import time
from typing import Any, Dict, Optional

import requests

logger = logging.getLogger(__name__)


class CRMBookingExporter:
    """Builds the CRM payload from booking state and POSTs it with retries."""

    # Booking refs already pushed by this process (guards against the two
    # completion paths - in-call confirm and hangup save - pushing twice)
    _pushed_refs: set = set()
    _lock = threading.Lock()

    def __init__(
        self,
        api_url: Optional[str] = None,
        status_id: Optional[str] = None,
        source_id: Optional[str] = None,
        company: Optional[str] = None,
        score: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ):
        from .. import config

        self.api_url = api_url if api_url is not None else config.CRM_API_URL
        self.status_id = status_id if status_id is not None else config.CRM_STATUS_ID
        self.source_id = source_id if source_id is not None else config.CRM_SOURCE_ID
        self.company = company if company is not None else config.CRM_DEFAULT_COMPANY
        self.score = str(score if score is not None else config.CRM_DEFAULT_SCORE)
        self.timeout = timeout if timeout is not None else config.CRM_TIMEOUT_SECONDS
        self.max_retries = max(1, max_retries if max_retries is not None else config.CRM_MAX_RETRIES)

    # ------------------------------------------------------------------
    # Payload building
    # ------------------------------------------------------------------
    @staticmethod
    def normalize_phone(phone: Optional[str]) -> str:
        """Return the last 10 digits (strips +91 / 0 prefixes, spaces, dashes)."""
        if not phone:
            return ''
        digits = re.sub(r'\D', '', str(phone))
        return digits[-10:] if len(digits) >= 10 else digits

    @staticmethod
    def normalize_mode(mode: Optional[str]) -> str:
        if not mode:
            return ''
        mode = str(mode).strip().lower()
        if mode.startswith('home'):
            return 'HOME'
        if mode.startswith('center') or mode.startswith('centre'):
            return 'CENTER'
        return mode.upper()

    @staticmethod
    def normalize_amount(amount: Any) -> Any:
        if amount in (None, ''):
            return 0
        try:
            value = float(amount)
            return int(value) if value.is_integer() else value
        except (TypeError, ValueError):
            return 0

    def build_payload(self, booking: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build the CRM payload from a flat booking dict with keys:
        booking_ref, patient_name, patient_email, patient_phone, service_name,
        total_amount, appointment_date, appointment_time, collection_mode,
        collection_address
        """
        mode = self.normalize_mode(booking.get('collection_mode'))
        address = booking.get('collection_address') or ('Center visit' if mode == 'CENTER' else '')
        patient_name = (booking.get('patient_name') or '').strip()

        payload: Dict[str, Any] = {
            'patient': patient_name,
            'phone': self.normalize_phone(booking.get('patient_phone')),
            'company': self.company,
            'score': self.score,
            'statusId': self.status_id,
            'sourceId': self.source_id,
            'customData': {
                'booking_reference': booking.get('booking_ref') or '',
                'patient_name': patient_name,
                'service_name': booking.get('service_name') or '',
                'total_amount': self.normalize_amount(booking.get('total_amount')),
                'date': booking.get('appointment_date') or '',
                'time': booking.get('appointment_time') or '',
                'collection_mode': mode,
                'collection_address': address,
            },
        }
        email = (booking.get('patient_email') or '').strip()
        if email:
            payload['email'] = email
        return payload

    @staticmethod
    def booking_from_manager(booking_details: Dict[str, Any], manager) -> Dict[str, Any]:
        """Flatten BookingStateManager state + persistence result into a booking dict."""
        state = manager.state
        details = booking_details or {}
        booking_ref = (
            details.get('booking_ref')
            or (details.get('details') or {}).get('booking_ref')
            or state.booking_ref
        )
        from .patient_lookup_service import sanitize_stored_name
        return {
            'booking_ref': booking_ref,
            'patient_name': sanitize_stored_name(state.patient_name),
            'patient_email': getattr(state, 'patient_email', None),
            'patient_phone': state.patient_phone or state.caller_number,
            'service_name': state.selected_service_name,
            'total_amount': state.selected_service_price,
            'appointment_date': state.preferred_date,
            'appointment_time': state.preferred_time,
            'collection_mode': state.collection_mode,
            'collection_address': state.collection_address,
        }

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------
    def push_booking(self, booking: Dict[str, Any]) -> bool:
        """POST one completed booking to the CRM. Returns True on 2xx."""
        if not self.api_url:
            logger.warning("[CRMExport] ⚠️  CRM_API_URL not configured - skipping CRM push")
            return False
        if not self.status_id or not self.source_id:
            logger.warning("[CRMExport] ⚠️  CRM_STATUS_ID / CRM_SOURCE_ID not configured - skipping CRM push")
            return False

        booking_ref = booking.get('booking_ref')
        if not booking_ref:
            logger.warning("[CRMExport] ⚠️  Booking has no reference - not a completed booking, skipping")
            return False

        with self._lock:
            if booking_ref in self._pushed_refs:
                logger.info(f"[CRMExport] ℹ️  Booking {booking_ref} already pushed to CRM - skipping")
                return True
            self._pushed_refs.add(booking_ref)

        payload = self.build_payload(booking)
        logger.info(f"[CRMExport] 📤 Pushing booking {booking_ref} to CRM")
        logger.info(f"[CRMExport]    ├─ Patient: {payload['patient']}")
        logger.info(f"[CRMExport]    ├─ Phone: {payload['phone']}")
        logger.info(f"[CRMExport]    ├─ Service: {payload['customData']['service_name']}")
        logger.info(f"[CRMExport]    └─ Date/Time: {payload['customData']['date']} {payload['customData']['time']}")

        for attempt in range(1, self.max_retries + 1):
            try:
                response = requests.post(
                    self.api_url,
                    json=payload,
                    headers={
                        'Content-Type': 'application/json',
                        'User-Agent': 'ApolloHealthcare-CRMExporter/1.0',
                    },
                    timeout=self.timeout,
                )
                if 200 <= response.status_code < 300:
                    crm_status = ''
                    try:
                        crm_status = (response.json().get('data') or {}).get('status', '')
                    except ValueError:
                        pass
                    logger.info(f"[CRMExport] ✅ CRM accepted booking {booking_ref} "
                                f"(HTTP {response.status_code}, status={crm_status or 'n/a'})")
                    return True

                logger.warning(f"[CRMExport] ⚠️  CRM returned HTTP {response.status_code} "
                               f"(attempt {attempt}/{self.max_retries}): {response.text[:300]}")
                if 400 <= response.status_code < 500 and response.status_code != 429:
                    break  # client error - retrying won't help

            except requests.RequestException as e:
                logger.warning(f"[CRMExport] ⚠️  CRM request failed (attempt {attempt}/{self.max_retries}): {e}")

            if attempt < self.max_retries:
                time.sleep(2 ** (attempt - 1))  # 1s, 2s, 4s

        # Allow a later retry for this booking ref
        with self._lock:
            self._pushed_refs.discard(booking_ref)
        logger.error(f"[CRMExport] ❌ Failed to push booking {booking_ref} to CRM")
        return False

    # ------------------------------------------------------------------
    # Fire-and-forget entry point used by the booking flow
    # ------------------------------------------------------------------
    @classmethod
    def push_booking_async(cls, booking_details: Dict[str, Any], manager) -> None:
        """Push a completed booking to the CRM on a daemon thread (never blocks the call)."""
        from .. import config

        if not getattr(config, 'CRM_ENABLED', False):
            logger.info("[CRMExport] ℹ️  CRM push disabled (CRM_ENABLED=false)")
            return

        try:
            booking = cls.booking_from_manager(booking_details, manager)
        except Exception as e:
            logger.error(f"[CRMExport] ❌ Could not read booking data for CRM push: {e}")
            return

        def _run():
            try:
                cls().push_booking(booking)
            except Exception as e:
                logger.error(f"[CRMExport] ❌ CRM push error: {e}", exc_info=True)

        threading.Thread(target=_run, daemon=True, name=f"crm-push-{booking.get('booking_ref')}").start()
        logger.info(f"[CRMExport] 🚀 CRM push thread started for booking {booking.get('booking_ref')}")
