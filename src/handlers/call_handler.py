"""
Call Lifecycle Handlers
Handles call start and end events
"""

import asyncio
import logging
from typing import Optional, Dict, Any
from datetime import datetime

# INTEGRATION IMPORTS
from src.llm.orchestrator import ConversationManager
from src.services.conversation_service import ConversationService
from src.redis import save_call_session, update_call_session, get_call_session, delete_call_session, get_session_manager
from src.models import db  # 🔥 FIX: Import db from src.models, not from src.db

log = logging.getLogger(__name__)

# 🔥 CRITICAL: In-memory cache for ARI extracted caller numbers
# This is ESSENTIAL - ensures we have the actual caller number even if session fails
_ARI_CALLER_CACHE: Dict[str, str] = {}

def cache_ari_caller_number(call_id: str, caller_number: str) -> None:
    """Cache the ARI extracted caller number for later retrieval"""
    _ARI_CALLER_CACHE[call_id] = caller_number
    log.info(f"[CallHandler-Cache] 💾 Cached ARI caller: {call_id} = {caller_number}")

def get_cached_ari_caller_number(call_id: str) -> Optional[str]:
    """Retrieve the cached ARI caller number"""
    caller = _ARI_CALLER_CACHE.get(call_id)
    if caller:
        log.info(f"[CallHandler-Cache] 🔍 Retrieved cached ARI caller: {call_id} = {caller}")
        return caller
    log.warning(f"[CallHandler-Cache] ⚠️ No cached ARI caller for: {call_id}")
    return None

def clear_ari_caller_cache(call_id: str) -> None:
    """Clear cached entry after call end"""
    if call_id in _ARI_CALLER_CACHE:
        del _ARI_CALLER_CACHE[call_id]
        log.info(f"[CallHandler-Cache] 🧹 Cleared cache for: {call_id}")


def safe_get(d: Optional[Dict], key: str, default: str = "") -> str:
    """
    Safely get a value from dict and ensure it's a string, never None.
    Helper function for handling session data safely.
    """
    if not d:
        return default
    val = d.get(key, default)
    if val is None:
        return default
    return str(val).strip()


# ============================================================
# FIRE-AND-FORGET CLEANUP TASKS (Non-blocking background work)
# ============================================================

async def _background_cleanup_task(call_id: str, services_dict: Dict[str, Any]) -> None:
    """
    Background cleanup task - runs asynchronously without blocking call end
    
    Performs cleanup that doesn't need to complete before call ends:
    - Log final statistics (including RTP frame counters)
    - Cleanup service resources
    - Cache invalidation
    
    Args:
        call_id: Call identifier
        services_dict: Dictionary of services to cleanup
    """
    try:
        log.info(f"[CallHandler] 🔄 Background cleanup started for {call_id}")
        
        # 🔥 CRITICAL: Log media statistics (frame counters)
        try:
            from ..services.media_service import get_media_service
            media_service = get_media_service()
            if media_service:
                media_session = await media_service.get_session(call_id)
                if media_session:
                    frames_sent = getattr(media_session, 'frames_sent', 0)
                    frames_received = getattr(media_session, 'frames_received', 0)
                    local_port = getattr(media_session, 'local_port', 'unknown')
                    
                    log.info(f"[MediaService] 📊 Final RTP Statistics for {call_id}:")
                    log.info(f"[MediaService]    Frames sent (TX): {frames_sent}")
                    log.info(f"[MediaService]    Frames received (RX): {frames_received}")
                    log.info(f"[MediaService]    Local RTP port: {local_port}")
                    
                    if frames_sent == 0 and frames_received == 0:
                        log.warning(f"[MediaService] ⚠️  No RTP activity detected (frames sent=0, received=0)")
                    elif frames_sent > 0:
                        log.info(f"[MediaService] ✅ Audio successfully transmitted ({frames_sent} frames)")
                    
                else:
                    log.warning(f"[CallHandler] ⚠️ Media session not found for statistics")
            else:
                log.warning(f"[CallHandler] ⚠️ Media service not available for statistics")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error logging media statistics: {e}")
        
        # Cleanup STT session
        try:
            if services_dict.get('stt_service'):
                stt_service = services_dict['stt_service']
                stt_service.end_call_transcription(call_id)
                log.debug(f"[CallHandler] ✅ STT session cleanup complete")
            else:
                # Fallback: Use STTManager directly
                from ..stt import get_stt_manager
                stt_manager = get_stt_manager()
                if stt_manager:
                    stt_manager.close_session(call_id)
                    stt_manager.cleanup_session(call_id)
                    log.debug(f"[CallHandler] ✅ STT session closed and cleaned")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error cleaning STT: {e}")
        
        # Cleanup TTS session
        try:
            if services_dict.get('tts_service'):
                tts_service = services_dict['tts_service']
                tts_service.end_call_response(call_id)
                log.debug(f"[CallHandler] ✅ TTS session cleanup complete")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error cleaning TTS: {e}")
        
        # Cleanup media resources and release RTP port
        try:
            if services_dict.get('media_service'):
                media_service = services_dict['media_service']
                await media_service.release_call_resources(call_id)
                log.debug(f"[CallHandler] ✅ Media resources released (RTP port freed)")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error releasing media resources: {e}")
        
        # Cleanup conversation from memory
        try:
            from ..services.conversation_integration import cleanup_conversation
            await cleanup_conversation(call_id)
            log.debug(f"[CallHandler] ✅ Conversation memory cleanup complete")
        except Exception as e:
            log.debug(f"[CallHandler] ⚠️ Error cleaning conversation: {e}")
        
        log.info(f"[CallHandler] ✅ Background cleanup completed for {call_id}")
        
    except Exception as e:
        log.warning(f"[CallHandler] ⚠️ Error in background cleanup: {e}")


def _create_background_cleanup_task(call_id: str, services_dict: Dict[str, Any]) -> None:
    """
    Create fire-and-forget background cleanup task
    
    This allows on_call_end() to return immediately while cleanup continues
    in the background without blocking other calls
    
    Args:
        call_id: Call identifier
        services_dict: Dictionary of services to cleanup
    """
    try:
        # 🔥 FIRE-AND-FORGET: Schedule task but don't wait for it
        asyncio.create_task(_background_cleanup_task(call_id, services_dict))
        log.info(f"[CallHandler] 🚀 Background cleanup task queued for {call_id}")
    except Exception as e:
        log.warning(f"[CallHandler] ⚠️ Could not create background task: {e}")


# ============================================================
# GOOGLE SHEETS EXPORT TRIGGER HELPERS
# ============================================================

def trigger_complete_export(booking_details: Dict[str, Any], booking_manager) -> None:
    """
    Trigger complete booking export to Google Sheets.
    
    Call this when a booking is successfully completed.
    Uses fire-and-forget background threading so it doesn't block call completion.
    
    Args:
        booking_details: Details dict from BookingPersistenceService.persist_complete_booking()
                        Should contain: booking_ref, booking_id, timestamp, etc.
        booking_manager: BookingStateManager instance with all collected data
    """
    try:
        from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
        
        log.info(f"[CallHandler] 📊 Triggering complete booking export to Google Sheets")
        log.info(f"[CallHandler]    ├─ Booking Ref: {booking_details.get('booking_ref')}")
        log.info(f"[CallHandler]    ├─ Patient: {booking_manager.state.patient_name}")
        log.info(f"[CallHandler]    ├─ Service: {booking_manager.state.selected_service_name}")
        log.info(f"[CallHandler]    └─ Date: {booking_manager.state.preferred_date}")
        
        # Fire-and-forget: doesn't block, runs in background thread
        BookingWorkflowOrchestrator._export_to_google_sheets_async(
            booking_details=booking_details,
            manager=booking_manager
        )
        
        log.info(f"[CallHandler] ✅ Complete booking export queued successfully")
        
        # Push the same completed booking to Spark CRM (fire-and-forget)
        try:
            from ..services.crm_booking_exporter import CRMBookingExporter
            CRMBookingExporter.push_booking_async(booking_details, booking_manager)
        except Exception as crm_error:
            log.warning(f"[CallHandler] ⚠️ Could not start CRM push (non-critical): {crm_error}")
        
    except ImportError as e:
        log.error(f"[CallHandler] ❌ Failed to import BookingWorkflowOrchestrator: {e}")
    except Exception as e:
        log.error(f"[CallHandler] ❌ Error triggering complete export: {e}", exc_info=True)


def trigger_partial_export(call_id: str, booking_manager) -> None:
    """
    Trigger partial booking export to Google Sheets.
    
    Call this when a call ends, regardless of booking completion status.
    Exports whatever data was collected (may have empty fields).
    Uses fire-and-forget background threading so it doesn't block call termination.
    
    Args:
        call_id: Call identifier
        booking_manager: BookingStateManager instance with partially collected data
    """
    try:
        from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
        
        log.info(f"[CallHandler] 📊 Triggering partial booking export to Google Sheets (call end)")
        log.info(f"[CallHandler]    ├─ Call ID: {call_id}")
        log.info(f"[CallHandler]    ├─ Patient: {booking_manager.state.patient_name or 'N/A'}")
        log.info(f"[CallHandler]    ├─ Service: {booking_manager.state.selected_service_name or 'N/A'}")
        log.info(f"[CallHandler]    └─ Date: {booking_manager.state.preferred_date or 'N/A'}")
        
        # Fire-and-forget: doesn't block, runs in background thread
        BookingWorkflowOrchestrator._export_partial_to_google_sheets_async(
            call_id=call_id,
            manager=booking_manager
        )
        
        log.info(f"[CallHandler] ✅ Partial booking export queued successfully")
        
    except ImportError as e:
        log.error(f"[CallHandler] ❌ Failed to import BookingWorkflowOrchestrator: {e}")
    except Exception as e:
        log.error(f"[CallHandler] ❌ Error triggering partial export: {e}", exc_info=True)


class CallHandler:
    """
    Handles call lifecycle events:
    - Call start: Initialize session
    - Call end: Cleanup and persist conversation
    """

    async def on_call_start(
        self,
        call_id: str,
        user_id: int,
        dnid: str,
        caller_number: str
    ) -> bool:
        """
        When call arrives - initialize session
        
        Args:
            call_id: Unique call ID
            user_id: User ID
            dnid: Called number
            caller_number: Caller's number
            
        Returns:
            True if successful
        """
        try:
            log.info(f"[CallHandler] Call start: {call_id} from {caller_number}")

            # 🔥 Get session manager with TTL support (default: 1 hour = 3600s)
            session_mgr = get_session_manager(ttl_seconds=3600)
            if not session_mgr:
                log.error("[CallHandler] Session manager not initialized")
                return False

            session = await session_mgr.create_session(
                call_id=call_id,
                user_id=user_id,
                agent_name="AI Agent",
                language="en",
                tenant_code="default",
                ttl_seconds=3600  # 1 hour TTL - prevents orphaned sessions
            )

            if not session:
                log.error("[CallHandler] Failed to create session")
                return False

            log.info(f"[CallHandler] ✅ Session initialized for {call_id}")
            log.info(f"[CallHandler] 📱 Received caller_number: {repr(caller_number)}")
            
            # ============================================================
            # INTEGRATION: Initialize ConversationManager
            # ============================================================
            try:
                log.info(f"[CallHandler] 🤖 ConversationManager available (static methods)")
                
                # ConversationManager only has static methods, no instantiation needed
                # Store in session for reference that it's available
                language = "en"  # Default language (will be set by DTMF)
                try:
                    await session_mgr.update_session(
                        call_id,
                        {
                            'conversation_manager': 'available',
                            'language': language,
                            'tenant_id': user_id,
                            'dnid': dnid
                        }
                    )
                except Exception as update_error:
                    log.debug(f"[CallHandler] ⚠️  Could not update session: {update_error} (session may still be initializing)")
                
                log.info(f"[CallHandler] ✅ ConversationManager available")
                log.info(f"[CallHandler] 📊 Language: {language}")
                
            except Exception as e:
                log.error(f"[CallHandler] ❌ Failed to initialize ConversationManager: {e}", exc_info=True)
                log.warning(f"[CallHandler] ⚠️ Continuing without ConversationManager")
            
            # ============================================================
            # END INTEGRATION
            # ============================================================
            
            # 🔥 CRITICAL: In-memory cache for ARI extracted caller numbers
            # This is ESSENTIAL - ensures we have the actual caller number even if session fails
            # ✅ CRITICAL FIX #2: Store caller_number from ARI at call start in E.164 format
            # This ensures mobile_number never becomes 'unknown' or 'N/A' or placeholder
            if caller_number and caller_number != "unknown" and str(caller_number).strip():
                # Normalize phone number to E.164 format (+91XXXXXXXXXX for India)
                digits_only = ''.join(c for c in str(caller_number) if c.isdigit())
                
                # Remove leading 0 if present
                if digits_only.startswith('0'):
                    digits_only = digits_only[1:]
                
                # Add +91 country code for India if not present
                if len(digits_only) == 10:
                    normalized_caller_e164 = f"+91{digits_only}"
                elif len(digits_only) == 12 and digits_only.startswith("91"):
                    normalized_caller_e164 = f"+{digits_only}"
                else:
                    # Fallback: assume 10-digit Indian
                    normalized_caller_e164 = f"+91{digits_only[-10:]}" if len(digits_only) >= 10 else f"+91{digits_only}"
                
                log.info(f"[CallHandler] 📱 Original caller_number: {repr(caller_number)}")
                log.info(f"[CallHandler] 📱 Normalized E.164: {repr(normalized_caller_e164)}")
                
                # 🔥 CRITICAL: Cache in memory immediately
                cache_ari_caller_number(call_id, normalized_caller_e164)
                
                # Store in session for later retrieval at call end
                try:
                    await session_mgr.update_session(
                        call_id,
                        {"caller_number": normalized_caller_e164}
                    )
                    log.info(f"[CallHandler] ✅ Stored in session: caller_number = {repr(normalized_caller_e164)}")
                except Exception as e:
                    log.warning(f"[CallHandler] ⚠️ Could not store caller_number in session: {e}")
                
                # Store in CustomerRequirementService as mobile_number (service not yet available, skipping)
                log.debug(f"[CallHandler] 📝 Skipping CustomerRequirementService (not available)")
            else:
                log.warning(f"[CallHandler] ⚠️ Invalid caller_number: {repr(caller_number)}")
                # Store placeholder but don't use it yet - wait for customer-provided number
                try:
                    await session_mgr.update_session(
                        call_id,
                        {"caller_number": "unknown"}
                    )
                except Exception as e:
                    log.debug(f"[CallHandler] Could not store placeholder caller_number: {e}")
            
            # Initialize LLM failover service for this call (service not yet available, skipping)
            log.debug(f"[CallHandler] 🤖 LLM failover service not yet available, skipping")
            
            # 🔥 TOOL-BACKED PATIENT LOOKUP: Right after greeting completion
            # Mandatory lookup to determine: existing patient (skip intake) vs new patient (one-by-one intake)
            try:
                from ..services.patient_lookup_service import PatientLookupService
                
                log.info(f"[CallHandler] 🔍 TOOL: Performing mandatory patient lookup on StasisStart")
                
                # Normalize caller number to E.164 format for lookup
                normalized_caller = normalized_caller_e164 if 'normalized_caller_e164' in locals() else caller_number
                
                # 🔥 TOOL-BACKED: lookup_patient_by_phone(mobile_e164, tenant_id)
                lookup_result = PatientLookupService.lookup_by_phone(
                    caller_number=normalized_caller,
                    tenant_id=user_id
                )
                
                log.info(f"[CallHandler] 📊 Patient lookup result:")
                log.info(f"[CallHandler]    ├─ Found: {lookup_result.found}")
                
                if lookup_result.found:
                    # ✅ EXISTING PATIENT: Skip patient intake, proceed directly to booking
                    log.info(f"[CallHandler] ✅ EXISTING PATIENT IDENTIFIED")
                    log.info(f"[CallHandler]    ├─ Patient ID: {lookup_result.patient_id}")
                    log.info(f"[CallHandler]    ├─ UHID: {lookup_result.uhid}")
                    log.info(f"[CallHandler]    ├─ Name: {lookup_result.name}")
                    log.info(f"[CallHandler]    ├─ Age: {lookup_result.age}")
                    log.info(f"[CallHandler]    ├─ Gender: {lookup_result.gender}")
                    log.info(f"[CallHandler]    └─ DECISION: Skip patient intake, proceed to booking")
                    
                    # Store in session with flag to skip patient intake
                    try:
                        await session_mgr.update_session(
                            call_id,
                            {
                                "patient_id": lookup_result.patient_id,
                                "uhid": lookup_result.uhid,
                                "patient_name": lookup_result.name,
                                "patient_age": lookup_result.age,
                                "patient_gender": lookup_result.gender,
                                "patient_verified": True,  # 🔥 Flag: Don't ask for patient details
                                "pending_patient_registration": False,  # No registration needed
                                "patient_status": "existing"
                            }
                        )
                        log.info(f"[CallHandler] ✅ Existing patient info + verification flags stored in session")
                    except Exception as e:
                        log.warning(f"[CallHandler] ⚠️  Could not store patient info: {e}")
                
                else:
                    # 🆕 NEW PATIENT: Trigger mandatory one-by-one intake
                    log.info(f"[CallHandler] 🆕 NEW PATIENT (not in database)")
                    log.info(f"[CallHandler]    ├─ Phone: {normalized_caller}")
                    log.info(f"[CallHandler]    ├─ Error: {lookup_result.error}")
                    log.info(f"[CallHandler]    └─ DECISION: Trigger one-by-one patient intake (name → age → gender)")
                    
                    # Store in session with flag to enforce patient registration
                    try:
                        await session_mgr.update_session(
                            call_id,
                            {
                                "patient_verified": False,  # 🔥 Flag: Must collect patient details
                                "pending_patient_registration": True,  # 🔥 Flag: Enforce one-by-one intake
                                "patient_phone": normalized_caller,  # Store phone for registration
                                "patient_status": "new",
                                "patient_registration_step": "collect_name"  # Next step: ask for name
                            }
                        )
                        log.info(f"[CallHandler] ✅ New patient flow initialized with one-by-one intake flags")
                    except Exception as e:
                        log.warning(f"[CallHandler] ⚠️  Could not store new patient flags: {e}")
                        
            except Exception as e:
                log.warning(f"[CallHandler] ⚠️  Patient lookup error (non-critical): {e}")
                log.warning(f"[CallHandler]    └─ Continuing with call, receptionist will handle patient intake")
            
            # 🔧 CRITICAL: Create AudioSession for language selection and gating
            try:
                from ..voice.audio_session import create_audio_session
                
                # Create AudioSession BEFORE media - this gates incoming audio until DTMF selects language
                audio_session = await create_audio_session(call_id, language="en")
                if audio_session:
                    log.info(f"[CallHandler] ✅ AudioSession created for {call_id}: language locked=False, audio_input_gated=True")
                    log.info(f"[CallHandler]    └─ Audio input is BLOCKED until DTMF digit selects language")
                else:
                    log.warning(f"[CallHandler] ⚠️  Failed to create AudioSession for {call_id}")
                    
            except Exception as e:
                log.warning(f"[CallHandler] Error creating AudioSession: {e}")
            
            # 🔧 CRITICAL: Create media (RTP) session for audio streaming
            try:
                from ..services.media_service import get_media_service, MediaConfig
                
                media_service = get_media_service()
                if media_service:
                    # Create proper MediaConfig with all required fields
                    media_config = MediaConfig(
                        call_id=call_id,
                        channel_id=call_id,
                        external_media_id=call_id,
                        bridge_id=call_id,
                        user_id=user_id,
                        campaign_id=0,
                        dnid=dnid,
                        language="en",
                        codec=0,
                        sample_rate=8000,
                        frame_size=160
                    )
                    
                    media_session = await media_service.create_session(media_config)
                    if media_session:
                        log.info(f"[CallHandler] ✅ Media session created for {call_id}")
                        
                        # ========== LIFECYCLE LOG: Media Session Ready ==========
                        try:
                            from ..services.call_lifecycle_logger import get_call_lifecycle_logger
                            lifecycle_logger = get_call_lifecycle_logger()
                            if lifecycle_logger and hasattr(media_session, 'local_port'):
                                lifecycle_logger.log_media_session_ready(call_id, media_session.local_port)
                        except Exception as e:
                            log.debug(f"[CallHandler] Error logging media session ready: {e}")
                    else:
                        log.warning(f"[CallHandler] Failed to create media session, audio may not work")
                else:
                    log.warning("[CallHandler] Media service not available, audio may not work")
                    
            except Exception as e:
                log.warning(f"[CallHandler] Error creating media session: {e}")
            
            # 🔧 CRITICAL: Create STT session for audio transcription (FIX FOR SILENT CALLER AUDIO)
            # This creates a session that will receive and buffer audio frames from the caller
            try:
                from ..stt import get_stt_manager
                
                stt_manager = get_stt_manager()
                if stt_manager:
                    stt_session = stt_manager.create_session(call_id, language="en")
                    if stt_session:
                        log.info(f"[CallHandler] ✅ STT session created for {call_id}")
                        log.info(f"[CallHandler]    └─ Ready to buffer incoming caller audio frames")
                    else:
                        log.warning(f"[CallHandler] ⚠️  Failed to create STT session for {call_id}")
                else:
                    log.warning("[CallHandler] ⚠️ STT manager not available, caller audio will not be transcribed")
            except Exception as e:
                log.warning(f"[CallHandler] Error creating STT session: {e}")
            
            # 🔥 NEW: WELCOME MESSAGE - Play before DTMF menu on call arrival
            # This greets the caller with "Welcome to Apollo Healthcare"
            # Then plays the DTMF language selection menu
            try:
                from ..voice.dtmf_prompts import get_welcome_message_audio, get_language_selection_audio
                
                log.info(f"[CallHandler] 👋 Playing welcome message + DTMF language selection menu (pre-cached)")
                
                # Create async task for welcome + DTMF menu playback - DON'T AWAIT (fire-and-forget)
                # This allows system to be ready for DTMF input immediately after both messages
                async def _play_welcome_and_dtmf_menu_async():
                    """
                    🔥 ENHANCED: Play welcome message, then DTMF language selection menu without blocking call initialization.
                    
                    Sequence:
                    1. Play "Welcome to Apollo Healthcare. Please select your language." (3-4 seconds)
                    2. Wait for audio playback + 1 second pause
                    3. Play "Press 1 for English, 2 for Hindi, 3 for Bengali" (3-4 seconds)
                    4. System waits for DTMF digit to lock language
                    
                    🔥 CRITICAL: Sending audio sequentially with proper timing to prevent overlap
                    """
                    try:
                        log.info(f"[CallHandler] 👋 Welcome + DTMF playback starting...")
                        
                        if not media_service:
                            log.warning(f"[CallHandler] ⚠️ Media service not available, cannot play audio")
                            return
                        
                        media_session = await media_service.get_session(call_id)
                        if not media_session:
                            log.warning(f"[CallHandler] ⚠️ Media session not found for call {call_id}")
                            return
                        
                        # 🔥 PHASE 1: Play welcome message first
                        welcome_audio = get_welcome_message_audio()
                        
                        if welcome_audio and len(welcome_audio) > 0:
                            log.info(f"[CallHandler] 👋 PHASE 1: Welcome message")
                            log.info(f"[CallHandler]    ├─ Audio size: {len(welcome_audio)} bytes")
                            log.info(f"[CallHandler]    ├─ Content: 'Welcome to Apollo Healthcare. Please select your language.'")
                            log.info(f"[CallHandler]    └─ Status: Sending to caller...")
                            
                            try:
                                await media_session.send_audio_response(welcome_audio)
                                log.info(f"[CallHandler] ✅ Welcome message sent successfully")
                                
                                # Calculate wait time: 1 second only for DTMF menu to play
                                welcome_duration_sec = max(len(welcome_audio) / 8000, 2.0)  # At least 2 seconds
                                total_wait = 1.0  # Wait only 1 second before DTMF menu
                                log.info(f"[CallHandler] ⏱️  PHASE 1 WAIT: {total_wait:.1f}s (waiting for DTMF menu to play)")
                                await asyncio.sleep(total_wait)
                                log.info(f"[CallHandler] ⏰ Welcome playback completed, proceeding to DTMF menu...")
                                
                            except Exception as e:
                                log.error(f"[CallHandler] ❌ Error sending welcome message: {e}")
                                log.warning(f"[CallHandler] ⚠️  Continuing with DTMF menu anyway...")
                        else:
                            log.warning(f"[CallHandler] ⚠️ Welcome message audio not available or empty, skipping to DTMF menu...")
                            await asyncio.sleep(0.5)  # Still add a small pause
                        
                        # 🔥 PHASE 2: Play DTMF menu instructions
                        dtmf_audio = get_language_selection_audio()
                        
                        if dtmf_audio and len(dtmf_audio) > 0:
                            log.info(f"[CallHandler] 📢 PHASE 2: DTMF menu instructions")
                            log.info(f"[CallHandler]    ├─ Audio size: {len(dtmf_audio)} bytes")
                            log.info(f"[CallHandler]    ├─ Content: 'Press 1 for English, Press 2 for Hindi, Press 3 for Bengali'")
                            log.info(f"[CallHandler]    └─ Status: Sending to caller...")
                            
                            try:
                                await media_session.send_audio_response(dtmf_audio)
                                log.info(f"[CallHandler] ✅ DTMF menu sent successfully")
                                
                                # Calculate duration for logging
                                dtmf_duration_sec = max(len(dtmf_audio) / 8000, 2.0)
                                log.info(f"[CallHandler] ⏱️  DTMF menu playing for ~{dtmf_duration_sec:.1f}s")
                                log.info(f"[CallHandler] 👂 System ready: Waiting for caller DTMF input (1, 2, or 3)...")
                                
                            except Exception as e:
                                log.error(f"[CallHandler] ❌ Error sending DTMF menu: {e}")
                        else:
                            log.warning(f"[CallHandler] ⚠️ DTMF menu audio not available or empty")
                            
                    except asyncio.TimeoutError:
                        log.warning(f"[CallHandler] ⚠️ DTMF menu playback timeout")
                    except Exception as e:
                        log.error(f"[CallHandler] ❌ Unexpected error playing DTMF menu: {e}", exc_info=True)
                
                # 🔥 CRITICAL: Use asyncio.create_task() for FIRE-AND-FORGET
                # This returns immediately, system is READY FOR DTMF INPUT
                welcome_dtmf_task = asyncio.create_task(_play_welcome_and_dtmf_menu_async())
                
                log.info(f"[CallHandler] 👋 Welcome + DTMF menu task created (async, non-blocking)")
                log.info(f"[CallHandler] ✅ System READY for DTMF input (waiting for digit 1, 2, or 3)")
                
                # 🔊 ADD DTMF MENU PROMPT TO CONVERSATION HISTORY
                # DTMF menu is the first message in the call conversation
                try:
                    dtmf_menu_text = "Please select your language. Press 1 for English, Press 2 for Hindi, Press 3 for Bengali."
                    dtmf_message = {
                        "sender": "AGENT",
                        "text": dtmf_menu_text,
                        "timestamp": datetime.utcnow().isoformat(),
                        "turn": 0,  # First turn - DTMF menu
                        "type": "dtmf_menu"
                    }
                    
                    # Add to session conversation
                    if "conversation" not in session:
                        session["conversation"] = []
                    
                    session["conversation"].insert(0, dtmf_message)
                    
                    # Update session with DTMF menu in conversation
                    await session_mgr.update_session(
                        call_id,
                        {"conversation": session["conversation"]}
                    )
                    
                    log.info(f"[CallHandler] 🎙️ DTMF menu prompt added to conversation history (turn 0)")
                except Exception as e:
                    log.warning(f"[CallHandler] ⚠️ Error adding DTMF menu to conversation: {e}")
                
            except Exception as e:
                log.warning(f"[CallHandler] Error initializing DTMF menu: {e}")
                # Continue even if DTMF menu fails - call can still proceed with DTMF reception
            
            # 🔥 CRITICAL: Start conversation orchestrator (MAIN LISTENING LOOP)
            # This orchestrator handles the continuous cycle:
            # 1. Wait for caller audio frames to buffer
            # 2. Transcribe audio → STT
            # 3. Send to LLM for response
            # 4. Convert response to speech (TTS)
            # 5. Send audio to caller
            # 6. Resume listening for next response
            # ⚠️ REMOVED: Don't start orchestrator here - it will timeout during DTMF menu!
            # Instead, start it after DTMF digit is received and language is locked.
            # (see ari_event_handler.py line ~535)
            
            return True

        except Exception as e:
            log.error(f"[CallHandler] on_call_start error: {e}")
            return False

    async def on_call_end(
        self,
        call_id: str,
        user_id: int = 0,
        caller_number: str = "unknown"
    ) -> bool:
        """
        When call ends - save conversation and cleanup using proper termination sequence.
        
        CRITICAL PHASE 4 FIX:
        - Idempotent: on_call_end() may be called multiple times
        - Only critical cleanup in finally block
        - All complex business logic removed (booking, patient creation) until services available
        - Channel cleanup delegated to asterisk.py cleanup_call_mapping()
        
        Args:
            call_id: Call ID
            user_id: User ID
            caller_number: Caller's phone number
            
        Returns:
            True if successful
        """
        try:
            log.info(f"[CallHandler] 📞 Call ending: {call_id}")

            # FIX: Idempotency guard—on_call_end() may be called multiple times
            session_mgr = get_session_manager()
            if not session_mgr:
                log.error("[CallHandler] Session manager not available")
                return False

            session = await session_mgr.get_session(call_id)
            if not session:
                log.warning(f"[CallHandler] No session found for {call_id}")
                return False
            
            # Check if on_call_end already executed (idempotency flag)
            if session.get("on_call_end_executed", False):
                log.info(f"[CallHandler] ✅ on_call_end already executed (idempotent), skipping re-execution")
                return True
            
            # Mark immediately at start to prevent concurrent re-entry
            try:
                await session_mgr.update_session(call_id, {"on_call_end_executed": True})
            except Exception as e:
                log.warning(f"[CallHandler] Warning: Could not mark on_call_end_executed: {e}")

            # Get ARI caller number for reference
            ari_caller_number = get_cached_ari_caller_number(call_id)
            if not ari_caller_number:
                ari_caller_number = session.get("caller_number")
            
            if ari_caller_number:
                log.info(f"[CallHandler] 📱 ARI Caller Number: {ari_caller_number}")
            else:
                log.warning(f"[CallHandler] ⚠️ ARI caller_number NOT available")

            log.info(f"[CallHandler] 📋 Session retrieved for {call_id}")
            
            # 🔥 HELPER: Analyze sentiment from conversation text
            def analyze_sentiment(text: str, language: str = "en") -> tuple:
                """Analyze sentiment from conversation text
                
                Returns:
                    (dominant_sentiment, sentiment_dict)
                """
                try:
                    text_lower = text.lower()
                    
                    # 🔥 Sentiment keywords for English
                    positive_keywords_en = {
                        'positive': ['great', 'good', 'excellent', 'perfect', 'amazing', 'thank', 
                                   'thanks', 'love', 'perfect', 'best', 'awesome', 'wonderful',
                                   'satisfied', 'happy', 'helpful', 'friendly', 'quick', 'easy']
                    }
                    negative_keywords_en = {
                        'negative': ['bad', 'terrible', 'horrible', 'poor', 'awful', 'hate',
                                   'angry', 'frustrated', 'upset', 'disappointed', 'slow',
                                   'complicated', 'difficult', 'expensive', 'waste', 'scam']
                    }
                    
                    # 🔥 Sentiment keywords for Hindi
                    positive_keywords_hi = {
                        'positive': ['अच्छा', 'बढ़िया', 'शानदार', 'सुंदर', 'परफेक्ट', 'धन्यवाद',
                                   'प्यार', 'खुश', 'सहायक', 'मैत्रीपूर्ण', 'तेज', 'आसान']
                    }
                    negative_keywords_hi = {
                        'negative': ['बुरा', 'भयानक', 'खराब', 'गरीब', 'निराश', 'क्रोधित',
                                   'परेशान', 'महंगा', 'बर्बादी', 'धोखा', 'कठिन']
                    }
                    
                    # Select keywords based on language
                    if language == 'hi':
                        positive_kws = positive_keywords_hi.get('positive', [])
                        negative_kws = negative_keywords_hi.get('negative', [])
                    else:
                        positive_kws = positive_keywords_en.get('positive', [])
                        negative_kws = negative_keywords_en.get('negative', [])
                    
                    # Count sentiment words
                    positive_count = sum(1 for kw in positive_kws if kw in text_lower)
                    negative_count = sum(1 for kw in negative_kws if kw in text_lower)
                    
                    # Determine dominant sentiment
                    if positive_count > negative_count:
                        dominant = "positive"
                    elif negative_count > positive_count:
                        dominant = "negative"
                    else:
                        dominant = "neutral"
                    
                    return dominant, {
                        'positive': positive_count,
                        'negative': negative_count,
                        'dominant': dominant
                    }
                except Exception as e:
                    log.warning(f"[CallHandler] ⚠️ Sentiment analysis error: {e}")
                    return "neutral", {'positive': 0, 'negative': 0, 'dominant': 'neutral'}
            
            # 🔥 SAVE COMPLETE CONVERSATION WITH ALL METADATA
            log.info(f"[CallHandler] 💾 Saving complete conversation history with all metadata...")
            try:
                from ..services.conversation_service import ConversationService
                from ..models import CallLog
                from ..app import app  # 🔥 Import Flask app for context
                from datetime import datetime
                import json
                
                # 🔥 WRAP DB OPERATIONS IN APP CONTEXT
                with app.app_context():
                    # Get tenant_id from call_log
                    call_log = CallLog.query.filter_by(call_id=call_id).first()
                    if not call_log:
                        log.warning(f"[CallHandler] ⚠️ Call log not found for {call_id} - conversation not saved")
                    else:
                        tenant_id = call_log.tenant_id
                        dnid = call_log.did
                        
                        # 🔥 Get conversation context from receptionist flow
                        from ..voice.receptionist_flow import get_receptionist_flow
                        receptionist = get_receptionist_flow(call_id)
                        context = receptionist.context
                        
                        log.info(f"[CallHandler] 📊 Context Data:")
                        log.info(f"[CallHandler]    ├─ turn_count: {context.turn_count}")
                        log.info(f"[CallHandler]    ├─ conversation_history length: {len(context.conversation_history)}")
                        log.info(f"[CallHandler]    ├─ full_conversation_text length: {len(context.full_conversation_text) if context.full_conversation_text else 0}")
                        log.info(f"[CallHandler]    └─ customer_name: {context.customer_name}")
                        
                        # 🔥 Build complete conversation text from history
                        # Priority 1: Use full_conversation_text if available
                        if context.full_conversation_text and context.full_conversation_text.strip():
                            conversation_text = context.full_conversation_text
                            log.info(f"[CallHandler] ✅ Using full_conversation_text ({len(conversation_text)} chars)")
                        
                        # Priority 2: Rebuild from conversation_history if full_text missing
                        elif context.conversation_history and len(context.conversation_history) > 0:
                            log.info(f"[CallHandler] 🔄 Rebuilding conversation text from {len(context.conversation_history)} turns...")
                            conversation_lines = []
                            for turn in context.conversation_history:
                                speaker = turn.get("speaker", "unknown")
                                text = turn.get("text", "")
                                if speaker and text:
                                    conversation_lines.append(f"{speaker.capitalize()}: {text}")
                            conversation_text = "\n".join(conversation_lines)
                            log.info(f"[CallHandler] ✅ Rebuilt conversation text ({len(conversation_text)} chars from {len(conversation_lines)} lines)")
                        
                        # Priority 3: Try STT manager transcript
                        else:
                            from ..stt import get_stt_manager
                            stt_manager = get_stt_manager()
                            stt_transcript = ""
                            if stt_manager:
                                try:
                                    stt_session = stt_manager.get_session(call_id)
                                    if stt_session and hasattr(stt_session, 'full_transcript'):
                                        stt_transcript = stt_session.full_transcript.strip()
                                        log.info(f"[CallHandler] ✅ Using STT transcript ({len(stt_transcript)} chars)")
                                except Exception as stt_error:
                                    log.warning(f"[CallHandler] ⚠️ STT retrieval failed: {stt_error}")
                            
                            if stt_transcript:
                                conversation_text = stt_transcript
                            else:
                                log.warning(f"[CallHandler] ⚠️ No conversation text available")
                                conversation_text = "No conversation recorded"
                        
                        # Count customer and assistant messages from context history
                        customer_messages = [t for t in context.conversation_history if t.get("speaker") == "customer"]
                        assistant_messages = [t for t in context.conversation_history if t.get("speaker") == "assistant"]
                        
                        log.info(f"[CallHandler] 💬 Message Count:")
                        log.info(f"[CallHandler]    ├─ Customer messages: {len(customer_messages)}")
                        log.info(f"[CallHandler]    ├─ Assistant messages: {len(assistant_messages)}")
                        log.info(f"[CallHandler]    └─ Total turns: {context.turn_count}")
                        
                        # 🔥 Store conversation history as JSON if available (for detailed tracking)
                        conversation_history_json = []
                        try:
                            for idx, turn in enumerate(context.conversation_history):
                                conversation_history_json.append({
                                    "turn_number": idx + 1,
                                    "speaker": turn.get("speaker", "unknown"),
                                    "message": turn.get("text", "")
                                })
                        except Exception as e:
                            log.warning(f"[CallHandler] ⚠️ Error building conversation history JSON: {e}")
                        
                        log.info(f"[CallHandler] 📝 Conversation history prepared: {len(conversation_history_json)} turns")
                        
                        # 🔥 ANALYZE SENTIMENT
                        dominant_sentiment, sentiment_data = analyze_sentiment(
                            conversation_text,
                            language=context.language or 'en'
                        )
                        
                        # 🔥 EXTRACT KEY INFORMATION
                        # Detect booking intent from context
                        detected_intent = "general_query"
                        if context.selected_package or any("booking" in str(t).lower() for t in context.conversation_history):
                            detected_intent = "booking_inquiry"
                        if context.appointment_date:
                            detected_intent = "appointment_booking"
                        
                        # Prepare extracted slots from context
                        extracted_slots = {
                            "customer_name": context.customer_name,
                            "customer_phone": context.customer_phone,
                            "selected_package": context.selected_package,
                            "appointment_date": context.appointment_date,
                            "preferred_location": context.preferred_location,
                        }
                        # Remove None values
                        extracted_slots = {k: v for k, v in extracted_slots.items() if v}
                        
                        # 🔥 FIX: If booking manager is active, also extract from booking state
                        if receptionist.booking_manager:
                            booking_state = receptionist.booking_manager.state
                            extracted_slots.update({
                                "patient_name": booking_state.patient_name,
                                "patient_age": booking_state.patient_age,
                                "patient_gender": booking_state.patient_gender,
                                "service_type": booking_state.selected_service_type,
                                "service_id": booking_state.selected_service_id,
                                "service_name": booking_state.selected_service_name,
                                "slot_id": booking_state.slot_id,
                                "collection_mode": booking_state.collection_mode,
                                "booking_phase": booking_state.phase.value if booking_state.phase else None,
                            })
                            # Remove None values
                            extracted_slots = {k: v for k, v in extracted_slots.items() if v}
                        
                        # Key intents list
                        key_intents = []
                        if context.selected_package:
                            key_intents.append("package_selection")
                        if context.customer_name:
                            key_intents.append("customer_identified")
                        if context.customer_phone:
                            key_intents.append("contact_captured")
                        if context.appointment_date:
                            key_intents.append("appointment_scheduled")
                        if detected_intent == "booking_inquiry":
                            key_intents.append("booking_intent")
                        
                        # 🔥 SAVE WITH ALL METADATA
                        try:
                            result = ConversationService.save_conversation(
                                dnid=dnid,
                                userid=tenant_id,
                                campid=0,
                                caller_number=ari_caller_number or "unknown",
                                conversation_text=conversation_text,
                                call_id=call_id,
                                call_duration=int((datetime.utcnow() - (call_log.created_at or datetime.utcnow())).total_seconds()),
                                call_arrived_time=call_log.created_at,
                                call_start_time=call_log.created_at,
                                call_end_time=datetime.utcnow(),
                                detected_intent=detected_intent,
                                detected_language=context.language or 'en',
                                intent_confidence=0.95 if detected_intent != "general_query" else 0.5,
                                dominant_sentiment=dominant_sentiment,
                                customer_name=context.customer_name,
                                customer_phone=context.customer_phone,
                                product_of_interest=context.selected_package,
                                total_turns=len(context.conversation_history) or context.turn_count,  # 🔥 Use actual count
                                total_customer_messages=len(customer_messages),
                                total_shubh_messages=len(assistant_messages),
                                extracted_slots=extracted_slots,
                                key_intents=key_intents,
                                speaker="default",  # TTS voice used
                            )
                            
                            if result:
                                log.info(f"[CallHandler] ✅ Conversation saved successfully")
                                log.info(f"[CallHandler]    UUID: {result.uuid}")
                                log.info(f"[CallHandler]    Intent: {detected_intent}")
                                log.info(f"[CallHandler]    Sentiment: {dominant_sentiment}")
                                log.info(f"[CallHandler]    Turns: {len(context.conversation_history)}")
                                log.info(f"[CallHandler]    Customer msgs: {len(customer_messages)}")
                                log.info(f"[CallHandler]    Assistant msgs: {len(assistant_messages)}")
                                log.info(f"[CallHandler]    Extracted slots: {list(extracted_slots.keys())}")
                                log.info(f"[CallHandler]    Key intents: {key_intents}")
                                log.info(f"[CallHandler]    Conversation text length: {len(conversation_text)} chars")
                            else:
                                log.error(f"[CallHandler] ❌ Conversation save returned None")
                        
                        except TypeError as e:
                            # Handle any parameter mismatch
                            log.warning(f"[CallHandler] ⚠️ Parameter error during save: {e}")
                            log.warning(f"[CallHandler]    Retrying with minimal parameters...")
                            try:
                                result = ConversationService.save_conversation(
                                    dnid=dnid,
                                    userid=tenant_id,
                                    campid=0,
                                    caller_number=ari_caller_number or "unknown",
                                    conversation_text=conversation_text,
                                    call_id=call_id,
                                    call_duration=int((datetime.utcnow() - (call_log.created_at or datetime.utcnow())).total_seconds()),
                                    call_arrived_time=call_log.created_at,
                                    call_start_time=call_log.created_at,
                                    call_end_time=datetime.utcnow(),
                                    detected_language=context.language or 'en',
                                )
                                if result:
                                    log.info(f"[CallHandler] ✅ Conversation saved (minimal): {result.uuid}")
                                else:
                                    log.error(f"[CallHandler] ❌ Minimal save failed")
                            except Exception as retry_error:
                                log.error(f"[CallHandler] ❌ Retry failed: {retry_error}", exc_info=True)
                        
                        except Exception as e:
                            log.error(f"[CallHandler] ❌ Error saving conversation: {e}", exc_info=True)
                            # Never block hangup on persistence failure
                        
                        # 🔥 NEW: HANGUP PARTIAL PATIENT SAVE
                        # If patient registration was started but not completed, save partial patient record
                        try:
                            session = await session_mgr.get_session(call_id)
                            
                            # Check if patient registration was in progress
                            pending_registration = session.get("pending_patient_registration", False)
                            patient_phone = session.get("patient_phone")
                            patient_name = session.get("patient_name")
                            patient_age = session.get("patient_age")
                            patient_gender = session.get("patient_gender")
                            
                            if pending_registration and patient_phone:
                                log.info(f"[CallHandler] 🔥 HANGUP PARTIAL PATIENT SAVE DETECTED")
                                log.info(f"[CallHandler]    ├─ Phone: {patient_phone}")
                                log.info(f"[CallHandler]    ├─ Name: {patient_name or 'NOT PROVIDED'}")
                                log.info(f"[CallHandler]    ├─ Age: {patient_age or 'NOT PROVIDED'}")
                                log.info(f"[CallHandler]    └─ Gender: {patient_gender or 'NOT PROVIDED'}")
                                
                                # At least one field beyond phone was collected
                                if patient_name or patient_age or patient_gender:
                                    log.info(f"[CallHandler] 💾 Attempting to save partial patient record...")
                                    
                                    from ..services.patient_lookup_service import PatientLookupService
                                    
                                    # Try to create partial patient record
                                    # Use provided data, or fallback to empty strings
                                    success, patient_id, uhid, error = PatientLookupService.create_new_patient(
                                        tenant_id=tenant_id,
                                        caller_number=patient_phone,
                                        name=patient_name or "Caller",  # Fallback name
                                        age=patient_age,
                                        gender=patient_gender
                                    )
                                    
                                    if success:
                                        log.info(f"[CallHandler] ✅ PARTIAL PATIENT RECORD CREATED")
                                        log.info(f"[CallHandler]    ├─ Patient ID: {patient_id}")
                                        log.info(f"[CallHandler]    ├─ UHID: {uhid}")
                                        log.info(f"[CallHandler]    ├─ Status: PARTIAL (from hangup)")
                                        log.info(f"[CallHandler]    └─ Ready for follow-up booking")
                                    else:
                                        log.warning(f"[CallHandler] ⚠️ Partial patient save failed: {error}")
                                else:
                                    log.info(f"[CallHandler] ℹ️ No patient data collected yet - skipping partial save")
                            else:
                                log.debug(f"[CallHandler] ℹ️ No patient registration in progress (not applicable)")
                        
                        except Exception as patient_save_error:
                            log.warning(f"[CallHandler] ⚠️ Error in hangup partial patient save: {patient_save_error}", exc_info=True)
                        
                        # 🔥 PHASE 10 FIX: Also update CallLog directly with conversation_text
                        try:
                            # 🔥 FIX: Import db from src.models, not from src.db
                            from ..models import db
                            call_log.conversation_text = conversation_text
                            call_log.end_time = datetime.utcnow()
                            call_log.duration_seconds = int((datetime.utcnow() - (call_log.created_at or datetime.utcnow())).total_seconds())
                            db.session.commit()
                            log.info(f"[CallHandler] ✅ CallLog updated with conversation_text ({len(conversation_text)} chars)")
                        except Exception as db_error:
                            log.warning(f"[CallHandler] ⚠️ Error updating CallLog: {db_error}")
                            try:
                                db.session.rollback()
                            except:
                                pass
                        
                        # 🔥 NEW FIX: If booking flow was started but incomplete, try to persist partial booking
                        try:
                            from ..voice.receptionist_flow import get_receptionist_flow
                            receptionist = get_receptionist_flow(call_id)
                            
                            booking_has_data = bool(
                                receptionist and receptionist.booking_manager
                                and receptionist.booking_manager.has_booking_data()
                            )
                            
                            if receptionist and receptionist.booking_manager and not booking_has_data:
                                # Booking flow was opened (e.g. "OPD timing?" misread as booking) but the
                                # caller gave no booking details → general enquiry: no booking row, no Sheet row
                                _bs = receptionist.booking_manager.state
                                log.info(f"[CallHandler] ℹ️ Booking flow opened but NO booking details given "
                                         f"(phase={_bs.phase.value}, service=None, date/time=None) - "
                                         f"treating as general enquiry: skipping bookings table + Google Sheet save")
                            
                            if booking_has_data:
                                log.info(f"[CallHandler] 💾 BOOKING FLOW WAS ACTIVE - Attempting to persist partial booking...")
                                
                                booking_state = receptionist.booking_manager.state
                                
                                # 🔥 FIX: save as CONFIRMED only if the caller actually said "yes"
                                # (phase BOOKING_COMPLETE). Anything else is saved as a partial
                                # (status=pending) booking with whatever was collected.
                                from ..services.booking_state_manager import BookingPhase as _BP
                                caller_confirmed = booking_state.phase == _BP.BOOKING_COMPLETE
                                if booking_state.selected_service_id and caller_confirmed:
                                    log.info(f"[CallHandler] 🔍 Partial booking found:")
                                    log.info(f"[CallHandler]    ├─ Patient: {booking_state.patient_name}")
                                    log.info(f"[CallHandler]    ├─ Phone: {booking_state.patient_phone}")
                                    log.info(f"[CallHandler]    ├─ Age: {booking_state.patient_age}")
                                    log.info(f"[CallHandler]    ├─ Gender: {booking_state.patient_gender}")
                                    log.info(f"[CallHandler]    ├─ Service: {booking_state.selected_service_name}")
                                    log.info(f"[CallHandler]    ├─ Slot: {booking_state.slot_id}")
                                    log.info(f"[CallHandler]    └─ Collection: {booking_state.collection_mode}")
                                    
                                    # Try to persist
                                    from ..services.booking_persistence_service import BookingPersistenceService
                                    
                                    result = BookingPersistenceService.persist_complete_booking(
                                        tenant_id=booking_state.tenant_id,
                                        call_id=call_id,
                                        patient_id=booking_state.patient_id,
                                        patient_name=booking_state.patient_name or "Unknown",
                                        patient_phone=booking_state.patient_phone or booking_state.caller_number,
                                        patient_age=booking_state.patient_age,
                                        patient_gender=booking_state.patient_gender,
                                        service_type=booking_state.selected_service_type or 'test',
                                        service_id=booking_state.selected_service_id,
                                        service_name=booking_state.selected_service_name,
                                        service_price=booking_state.selected_service_price or 0.0,
                                        slot_id=booking_state.slot_id,
                                        collection_mode=booking_state.collection_mode,
                                        collection_address=booking_state.collection_address,
                                        collection_pin=booking_state.collection_pin,
                                        preferred_date=booking_state.preferred_date,
                                        preferred_time=booking_state.preferred_time,
                                    )
                                    
                                    if result.success:
                                        log.info(f"[CallHandler] ✅ PARTIAL BOOKING PERSISTED!")
                                        log.info(f"[CallHandler]    ├─ Booking ID: {result.booking_id}")
                                        log.info(f"[CallHandler]    ├─ Reference: {result.booking_ref}")
                                        log.info(f"[CallHandler]    └─ Details: {result.details}")
                                        
                                        # 🔥 FIX: booking already saved + exported during the call
                                        # (idempotent return) → don't export again (it had booking_ref=None
                                        # and would add a duplicate row)
                                        already_saved = getattr(result, 'is_duplicate', False) or \
                                            (result.details or {}).get('idempotent_return')
                                        if already_saved:
                                            log.info(f"[CallHandler] ℹ️ Booking {result.booking_ref} was already saved and exported during the call - skipping re-export")
                                        else:
                                            # Booking first saved at hangup → export it to Google Sheets
                                            try:
                                                receptionist.booking_manager.state.booking_ref = result.booking_ref
                                                export_details = dict(result.details or {})
                                                export_details['booking_ref'] = result.booking_ref
                                                log.info(f"[CallHandler] 📊 Triggering Google Sheets export for complete booking...")
                                                trigger_complete_export(export_details, receptionist.booking_manager)
                                                log.info(f"[CallHandler] ✅ Complete booking export triggered")
                                            except Exception as export_error:
                                                log.warning(f"[CallHandler] ⚠️ Error triggering Google Sheets export: {export_error}")
                                    else:
                                        log.warning(f"[CallHandler] ⚠️ Partial booking persistence failed: {result.error}")
                                        log.warning(f"[CallHandler]    Details: {result.details}")
                                        # 🔥 FIX: fall back to partial save (DB status=pending + Sheets)
                                        # so the collected data is not lost
                                        try:
                                            trigger_partial_export(call_id, receptionist.booking_manager)
                                        except Exception as partial_export_error:
                                            log.warning(f"[CallHandler] ⚠️ Error triggering partial export: {partial_export_error}")
                                else:
                                    log.info(f"[CallHandler] ℹ️ Booking not confirmed by caller - saving as PARTIAL (status=pending)")
                                    log.info(f"[CallHandler]    ├─ Phase: {booking_state.phase.value}")
                                    log.info(f"[CallHandler]    ├─ Service: {booking_state.selected_service_id}")
                                    log.info(f"[CallHandler]    ├─ Date/Time: {booking_state.preferred_date} {booking_state.preferred_time}")
                                    log.info(f"[CallHandler]    └─ Slot: {booking_state.slot_id} (resolved/placeholder at save time)")
                                    
                                    # 🔥 NEW: Still export whatever data was collected to Google Sheets
                                    # Even if booking was incomplete, save what we have
                                    try:
                                        log.info(f"[CallHandler] 📊 Exporting partial call data to Google Sheets (even though booking incomplete)...")
                                        trigger_partial_export(call_id, receptionist.booking_manager)
                                        log.info(f"[CallHandler] ✅ Partial call data export triggered")
                                    except Exception as partial_export_error:
                                        log.warning(f"[CallHandler] ⚠️ Error triggering partial export: {partial_export_error}")
                            else:
                                log.debug(f"[CallHandler] ℹ️ No active booking flow for this call")
                        
                        except Exception as booking_error:
                            log.warning(f"[CallHandler] ⚠️ Error attempting partial booking persistence: {booking_error}", exc_info=True)
            
            except Exception as e:
                log.warning(f"[CallHandler] ⚠️ Error in conversation persistence: {e}", exc_info=True)
            
            log.info(f"[CallHandler] ✅ Call end processing initiated")
            
            return True

        except Exception as e:
            log.error(f"[CallHandler] Error in on_call_end: {e}", exc_info=True)
            return False

        finally:
            # CRITICAL: Cleanup ALWAYS runs regardless of success/failure
            log.info(f"[CallHandler] 🧹 Cleanup phase for {call_id}")
            
            try:
                # Clear cache
                clear_ari_caller_cache(call_id)
                log.debug(f"[CallHandler] ✅ ARI caller cache cleared")
            except Exception as e:
                log.warning(f"[CallHandler] ⚠️ Error clearing cache: {e}")
            
            try:
                # Clean up call channel mapping (caller vs ExternalMedia IDs)
                from ..transport.asterisk import cleanup_call_mapping
                await cleanup_call_mapping(call_id)
                log.debug(f"[CallHandler] ✅ Call channel mapping cleaned up")
            except Exception as e:
                log.warning(f"[CallHandler] ⚠️ Error cleaning up call mapping: {e}")
            
            # Fire-and-forget background cleanup (non-blocking)
            try:
                services_dict = {}
                log.debug(f"[CallHandler] 🧹 Background cleanup tasks queued")
                _create_background_cleanup_task(call_id, services_dict)
            except Exception as e:
                log.warning(f"[CallHandler] ⚠️ Error queueing background cleanup: {e}")

    async def get_call_status(self, call_id: str) -> Optional[Dict[str, Any]]:
        """Get current call status"""
        try:
            session_mgr = get_session_manager()
            if not session_mgr:
                return None

            session = await session_mgr.get_session(call_id)
            if not session:
                return None

            return {
                "call_id": call_id,
                "user_id": session.get("user_id"),
                "language": session.get("language", "en"),
                "created_at": session.get("created_at"),
                "conversation_turns": len(session.get("conversation", []))
            }

        except Exception as e:
            log.error(f"[CallHandler] get_call_status error: {e}")
            return None


async def init_call_handler():
    """Initialize call handler"""
    return CallHandler()


def get_call_handler() -> Optional[CallHandler]:
    """Get call handler instance"""
    return CallHandler()
