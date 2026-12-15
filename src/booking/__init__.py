"""
Booking Module - Clean, modular booking workflow implementation

This module provides a complete, database-driven booking system with:
- Field-specific extraction (dates, times, services, demographics)
- Atomic slot reservation with MySQL transactions
- Proper state machine for conversation flow
- Integration with TTS and RTP audio pipeline
- Multi-language support (English, Hindi, Hinglish)
- Concurrent booking safety
"""

from .booking_models import (
    BookingPhase,
    BookingState,
    BookingField,
    FieldExtractionResult,
    PatientInfo,
    BookingSession,
    SlotInfo,
)

from .booking_constants import (
    BOOKING_FIELDS_ORDER,
    FIELD_PROMPTS,
    BOOKING_PHASES,
    FIELD_EXTRACTORS,
)

from .booking_intent_router import (
    BookingIntentRouter,
    BookingIntentType,
    BookingIntentResult,
)

from .booking_orchestrator import (
    BookingOrchestrator,
)

from .patient_service import PatientService
from .service_catalog_service import ServiceCatalogService
from .slot_availability_service import SlotAvailabilityService
from .booking_repository import BookingRepository
from .booking_state_manager import BookingStateManager

from .booking_response_handler import BookingResponseHandler

__all__ = [
    "BookingPhase",
    "BookingState",
    "BookingField",
    "FieldExtractionResult",
    "PatientInfo",
    "BookingSession",
    "SlotInfo",
    "BOOKING_FIELDS_ORDER",
    "FIELD_PROMPTS",
    "BOOKING_PHASES",
    "FIELD_EXTRACTORS",
    "BookingIntentRouter",
    "BookingIntentType",
    "BookingIntentResult",
    "BookingOrchestrator",
    "PatientService",
    "ServiceCatalogService",
    "SlotAvailabilityService",
    "BookingRepository",
    "BookingStateManager",
    "BookingResponseHandler",
]
