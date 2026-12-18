"""
Apollo Healthcare Services Module
Exports all booking workflow services

PHASE 17 FIX: Cleaned up stale imports and ensured all modules exist before importing
"""

import sys
import logging

logger = logging.getLogger(__name__)

# List of required services modules
REQUIRED_MODULES = [
    'booking_state_manager',
    'booking_persistence_service',
    'patient_lookup_service',
    'slot_query_service',
    'test_package_matching_service',
    'booking_confirmation_generator',
    'booking_context_manager',
    'booking_workflow_orchestrator',
    'call_audit_logger',
    'conversation_persistence_service',
    'conversation_service',
    'lead_storage_service',
    'media_service',
    'response_transmission_service',
]

# 🔥 PHASE 17: Import with error handling to catch missing modules early
try:
    from .booking_state_manager import (
        BookingStateManager,
        BookingPhase,
        BookingState,
    )
    logger.info("[Services] ✅ booking_state_manager imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import booking_state_manager: {e}")
    raise

try:
    from .booking_persistence_service import BookingPersistenceService
    logger.info("[Services] ✅ booking_persistence_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import booking_persistence_service: {e}")
    raise

try:
    from .patient_lookup_service import PatientLookupService
    logger.info("[Services] ✅ patient_lookup_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import patient_lookup_service: {e}")
    raise

try:
    from .slot_query_service import SlotQueryService
    logger.info("[Services] ✅ slot_query_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import slot_query_service: {e}")
    raise

try:
    from .test_package_matching_service import TestPackageMatchingService
    logger.info("[Services] ✅ test_package_matching_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import test_package_matching_service: {e}")
    raise

try:
    from .booking_confirmation_generator import BookingConfirmationGenerator
    logger.info("[Services] ✅ booking_confirmation_generator imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import booking_confirmation_generator: {e}")
    raise

try:
    from .booking_context_manager import BookingContextManager
    logger.info("[Services] ✅ booking_context_manager imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import booking_context_manager: {e}")
    raise

try:
    from .booking_workflow_orchestrator import BookingWorkflowOrchestrator
    logger.info("[Services] ✅ booking_workflow_orchestrator imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import booking_workflow_orchestrator: {e}")
    raise

# Support services
try:
    from .call_audit_logger import CallAuditLogger
    logger.info("[Services] ✅ call_audit_logger imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import call_audit_logger: {e}")
    raise

try:
    from .conversation_persistence_service import ConversationPersistenceService
    logger.info("[Services] ✅ conversation_persistence_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import conversation_persistence_service: {e}")
    raise

try:
    from .conversation_service import ConversationService
    logger.info("[Services] ✅ conversation_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import conversation_service: {e}")
    raise

try:
    from .lead_storage_service import LeadStorageService
    logger.info("[Services] ✅ lead_storage_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import lead_storage_service: {e}")
    raise

try:
    from .media_service import get_media_service
    logger.info("[Services] ✅ media_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import media_service: {e}")
    raise

try:
    from .response_transmission_service import ResponseTransmissionService
    logger.info("[Services] ✅ response_transmission_service imported")
except ImportError as e:
    logger.error(f"[Services] ❌ Failed to import response_transmission_service: {e}")
    raise

logger.info("[Services] ✅ All services loaded successfully")

__all__ = [
    # Booking workflow services
    'BookingStateManager',
    'BookingPhase',
    'BookingState',
    'BookingPersistenceService',
    'PatientLookupService',
    'SlotQueryService',
    'TestPackageMatchingService',
    'BookingConfirmationGenerator',
    'BookingContextManager',
    'BookingWorkflowOrchestrator',
    # Support services
    'CallAuditLogger',
    'ConversationPersistenceService',
    'ConversationService',
    'LeadStorageService',
    'get_media_service',
    'ResponseTransmissionService',
]

