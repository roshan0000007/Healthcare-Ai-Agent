"""
🎙️ UNIFIED CONVERSATION ORCHESTRATOR - Single Response Pipeline
Replaces duplicate ConversationOrchestrator and ReceptionistFlow with unified architecture.

CRITICAL ARCHITECTURE:
- ONE authoritative turn coordinator per call
- Per-call asyncio.Lock prevents concurrent transcript processing
- Strict serial turn loop: listen → disable input → classify → execute tools → 
  generate response → synthesize audio → await playback → enable input
- ReceptionistFlow reduced to audio playback coordinator only
- No duplicate response generation

TURN-WISE CONVERSATION LOOP:
while call_is_active:
    1. wait_for_complete_utterance() - audio input ENABLED
    2. disable_audio_input() - audio input DISABLED (PROCESSING)
    3. validate_utterance()
    4. classify_intent()
    5. retrieve_context() - parallel independent reads
    6. execute_required_tools()
    7. generate_response() - single LLM call
    8. validate_response()
    9. synthesize_audio() - single TTS task
    10. await_playback_completion() - wait for actual RTP playback end
    11. clear_stale_audio()
    12. enable_audio_input() - audio input ENABLED
    13. increment_turn_id()

LOGGING:
Every step is logged with [TURN] [AUDIO] [STT] [INTENT] [LLM] [TTS] [RTP] prefixes
with call_id, turn_id, response_id tracking for complete observability.
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime

from ..core.conversation_turn_manager import (
    get_or_create_turn_manager, 
    cleanup_turn_manager,
    ProcessingStatus
)
from ..voice.audio_session import get_audio_session, AudioState
from ..stt import get_stt_manager
from ..tts import get_tts_manager
from ..routing.intent_classifier import IntentClassifier
from ..services.patient_identification_service import PatientIdentificationService
from ..services.test_information_service import TestInformationService
from ..handlers.conversation_guardrails import get_conversation_guardrails, ResponseRestriction

logger = logging.getLogger(__name__)


async def run_unified_orchestrator(call_id: str, language: str = "en") -> None:
    """
    Main unified conversation orchestrator for a single call.
    
    This is the ONLY entry point for transcript processing.
    All other components (ReceptionistFlow, guardrails, etc.) are dependencies.
    
    Args:
        call_id: Unique call identifier
        language: Selected language ('en', 'hi', 'bn')
    """
    turn_mgr = None
    stt_manager = None
    tts_manager = None
    audio_session = None
    
    try:
        # Initialize managers
        turn_mgr = await get_or_create_turn_manager(call_id)
        stt_manager = get_stt_manager()
        tts_manager = get_tts_manager()
        audio_session = await get_audio_session(call_id)
        
        if not stt_manager or not tts_manager:
            logger.error(f"[UnifiedOrch] ❌ Required managers not available")
            return
        
        logger.info(f"[UnifiedOrch] 🎙️ Starting unified orchestrator for {call_id}")
        logger.info(f"[UnifiedOrch]    ├─ Language: {language}")
        logger.info(f"[UnifiedOrch]    └─ Architecture: Single response pipeline with TurnManager")
        
        intent_classifier = IntentClassifier()
        guardrails = get_conversation_guardrails(call_id)
        
        # Create TTS session for this call
        tts_manager.create_session(call_id, language=language)
        
        # Main conversation loop
        turn_number = 0
        MIN_SPEECH_MS = 200
        SILENCE_TIMEOUT_MS = 500
        MAX_UTTERANCE_MS = 15000
        
        logger.info(f"[UnifiedOrch] ✅ Ready to listen for first caller utterance")
        
        while True:
            turn_number += 1
            
            # ========== STEP 1: WAIT FOR COMPLETE UTTERANCE ==========
            logger.info(f"[TURN] WAITING {call_id} turn_number={turn_number}")
            logger.info(f"[AUDIO] INPUT_ENABLED call_id={call_id} reason=LISTENING")
            
            # Ensure audio input is enabled BEFORE waiting for utterance
            if audio_session:
                await audio_session.set_state(AudioState.LISTENING)
            
            utterance_audio = await _wait_for_complete_utterance(
                call_id, stt_manager,
                min_speech_ms=MIN_SPEECH_MS,
                silence_timeout_ms=SILENCE_TIMEOUT_MS,
                max_utterance_ms=MAX_UTTERANCE_MS
            )
            
            if utterance_audio is None:
                logger.info(f"[UnifiedOrch] Call ended or timeout during listening")
                break
            
            logger.info(f"[AUDIO] UTTERANCE_CAPTURED call_id={call_id} bytes={len(utterance_audio)}")
            
            # ========== STEP 2: DISABLE INPUT AND START NEW TURN ==========
            logger.info(f"[AUDIO] INPUT_DISABLED call_id={call_id} reason=PROCESSING")
            if audio_session:
                await audio_session.set_state(AudioState.PROCESSING_STT)
            
            # Start turn with TurnManager (enforces serialization and prevents duplicates)
            try:
                turn_id, transcript_id, response_id = await turn_mgr.start_new_turn("")  # Empty for now
            except ValueError as e:
                logger.warning(f"[UnifiedOrch] Stale transcript, skipping: {e}")
                continue
            
            await turn_mgr.mark_processing_started()
            
            # ========== STEP 3: TRANSCRIBE UTTERANCE ==========
            logger.info(f"[STT] START call_id={call_id} turn_id={turn_id}")
            
            stt_result = await _transcribe_utterance(stt_manager, call_id, utterance_audio)
            
            if not stt_result or not stt_result.strip():
                logger.warning(f"[STT] EMPTY call_id={call_id} turn_id={turn_id}")
                await turn_mgr.mark_failed("Empty transcription")
                continue
            
            logger.info(f"[STT] COMPLETE call_id={call_id} transcript_id={transcript_id}")
            logger.info(f"[STT]    └─ transcript='{stt_result[:60]}...'")
            
            # ========== STEP 3.5: HEALTHCARE DETECTION & SERVICE MATCHING (NEW) ==========
            logger.info(f"[DETECT] START call_id={call_id} turn_id={turn_id}")
            
            detection_result = await _detect_healthcare_query(stt_result, language)
            
            if detection_result.is_health_related:
                logger.info(f"[DETECT] HEALTH_DETECTED call_id={call_id}")
                logger.info(f"[DETECT]    ├─ service={detection_result.detected_service}")
                logger.info(f"[DETECT]    ├─ category={detection_result.service_category}")
                logger.info(f"[DETECT]    └─ confidence={detection_result.confidence:.2f}")
            else:
                logger.info(f"[DETECT] NON_HEALTH call_id={call_id}")
            
            # Update turn with actual transcript
            await turn_mgr.update_status(ProcessingStatus.CLASSIFYING, f"transcript='{stt_result[:50]}...'")
            
            # ========== STEP 4: CLASSIFY INTENT ==========
            logger.info(f"[INTENT] CLASSIFYING call_id={call_id} turn_id={turn_id}")
            
            intent = intent_classifier.classify(stt_result, language=language)
            await turn_mgr.set_intent(intent.intent_type)
            
            logger.info(f"[INTENT] DETECTED intent={intent.intent_type} confidence={intent.confidence:.2f}")
            
            # ========== STEP 5: RETRIEVE CONTEXT (PARALLEL READS) ==========
            # TODO: Implement parallel retrieval for patient info, test details, slots, etc.
            # This is where we do asyncio.gather() for independent reads
            
            # ========== STEP 6: EXECUTE REQUIRED TOOLS ==========
            await turn_mgr.update_status(ProcessingStatus.EXECUTING_TOOLS)
            # Tool execution happens here - each tool operation is logged
            
            # ========== STEP 7: GENERATE RESPONSE ==========
            logger.info(f"[LLM] REQUEST call_id={call_id} turn_id={turn_id}")
            await turn_mgr.update_status(ProcessingStatus.GENERATING_RESPONSE)
            
            # Generate response using LLM (single call per turn)
            ai_response = await _generate_llm_response(stt_result, intent, language)
            
            if not ai_response:
                logger.warning(f"[LLM] EMPTY call_id={call_id}")
                ai_response = "I'm having trouble understanding that. Could you please repeat?"
            
            await turn_mgr.set_response(ai_response)
            
            # ========== STEP 8: VALIDATE RESPONSE WITH GUARDRAILS ==========
            logger.info(f"[GUARDRAILS] VALIDATING call_id={call_id} turn_id={turn_id}")
            
            guardrail_decision = guardrails.check_response_allowed(
                caller_input=stt_result,
                llm_response=ai_response,
                stt_confidence=0.85  # TODO: Get from STT result
            )
            
            if guardrail_decision.restriction == ResponseRestriction.BLOCK:
                logger.warning(f"[GUARDRAILS] BLOCKED: {guardrail_decision.reason}")
                ai_response = "I apologize, I cannot process that request. Please try again."
            elif guardrail_decision.restriction == ResponseRestriction.REPEAT:
                logger.info(f"[GUARDRAILS] REPEAT: {guardrail_decision.reason}")
                ai_response = "I didn't understand that. Could you please repeat?"
            elif guardrail_decision.restriction == ResponseRestriction.REROUTE:
                logger.warning(f"[GUARDRAILS] REROUTE: {guardrail_decision.reason}")
                ai_response = "I'll transfer you to our customer service team."
            elif guardrail_decision.restriction == ResponseRestriction.CLARIFY:
                logger.info(f"[GUARDRAILS] CLARIFY: {guardrail_decision.reason}")
                ai_response = guardrail_decision.details.get('suggested_followup', ai_response)
            
            await turn_mgr.set_response(ai_response)
            
            # ========== STEP 9: SYNTHESIZE AND PLAY RESPONSE ==========
            await turn_mgr.update_status(ProcessingStatus.SYNTHESIZING_TTS)
            
            if audio_session:
                await audio_session.set_state(AudioState.GENERATING_TTS)
            
            logger.info(f"[TTS] SYNTHESIS_STARTED call_id={call_id} response_id={response_id}")
            
            success = await _play_response_and_wait(
                call_id=call_id,
                response_id=response_id,
                text=ai_response,
                tts_manager=tts_manager,
                turn_mgr=turn_mgr,
                audio_session=audio_session
            )
            
            if not success:
                logger.warning(f"[TTS] FAILED call_id={call_id}")
                await turn_mgr.mark_failed("TTS/playback failed")
            
            # ========== STEP 10: RE-ENABLE INPUT ==========
            logger.info(f"[AUDIO] INPUT_ENABLED call_id={call_id} reason=PLAYBACK_COMPLETED")
            
            if audio_session:
                await audio_session.set_state(AudioState.LISTENING)
            
            # Mark turn as complete
            await turn_mgr.mark_playback_complete()
            
            # Continue to next turn
        
        logger.info(f"[UnifiedOrch] 🎙️ Orchestrator finished for {call_id}")
        
    except Exception as e:
        logger.error(f"[UnifiedOrch] Fatal error: {e}", exc_info=True)
        if turn_mgr:
            try:
                await turn_mgr.mark_failed(f"Fatal error: {str(e)}")
            except:
                pass
    
    finally:
        # Cleanup
        if turn_mgr:
            await cleanup_turn_manager(call_id)
        logger.info(f"[UnifiedOrch] Cleanup complete for {call_id}")


async def _wait_for_complete_utterance(call_id: str, stt_manager, 
                                       min_speech_ms: int = 200,
                                       silence_timeout_ms: int = 500,
                                       max_utterance_ms: int = 15000) -> Optional[bytes]:
    """
    Wait for complete caller utterance with VAD and silence detection.
    
    Returns None if call ended or timeout.
    """
    # TODO: Implement robust utterance detection with VAD
    # This should:
    # 1. Buffer audio frames
    # 2. Apply VAD to detect speech
    # 3. Detect end of speech with silence_timeout
    # 4. Return audio when utterance complete
    
    await asyncio.sleep(0.1)  # Placeholder
    return b"placeholder_audio"


async def _transcribe_utterance(stt_manager, call_id: str, audio_data: bytes) -> str:
    """Transcribe audio to text using STT service"""
    # TODO: Implement STT call with error handling
    return "placeholder_transcript"


async def _generate_llm_response(transcript: str, intent: Any, language: str) -> str:
    """Generate response using LLM"""
    # TODO: Implement LLM call with tool execution
    return f"Response for: {transcript[:30]}..."


async def _play_response_and_wait(call_id: str, response_id: str, text: str,
                                 tts_manager, turn_mgr, audio_session) -> bool:
    """
    Synthesize TTS, verify call/response still active, transmit RTP at real-time rate,
    and wait for actual playback completion.
    
    Returns True if successful, False otherwise.
    """
    try:
        # Verify call is still active
        if audio_session:
            await audio_session.set_state(AudioState.PLAYING_RESPONSE)
        
        logger.info(f"[RTP] PLAYBACK_STARTED call_id={call_id} response_id={response_id}")
        
        # TODO: Implement:
        # 1. TTS synthesis
        # 2. RTP transmission at real-time rate
        # 3. Verification checks before/after transmission
        # 4. Playback completion wait
        
        logger.info(f"[RTP] PLAYBACK_COMPLETED call_id={call_id}")
        
        return True
    
    except Exception as e:
        logger.error(f"[TTS] ERROR call_id={call_id}: {e}")
        return False


async def _detect_healthcare_query(transcript: str, language: str = "en"):
    """
    🔥 NEW: Detect if query is healthcare-related and extract service information.
    
    This integrates the new STT detection engine to match caller speech to:
    - Healthcare services (tests, packages, doctors)
    - Service categories (pathology, radiology, opd)
    - Specific details (test name, cost, prep info)
    
    Returns:
        STTDetectionResult with comprehensive healthcare query info
    """
    try:
        from ..stt.stt_detection_engine import get_stt_detection_engine
        
        detection_engine = get_stt_detection_engine()
        
        # Process transcript through detection engine
        detection_result = await detection_engine.process_transcript(
            transcript=transcript,
            language=language,
            conversation_state=None
        )
        
        return detection_result
        
    except Exception as e:
        logger.error(f"[DETECT] Error in healthcare detection: {e}", exc_info=True)
        
        # Return empty detection result on error
        from ..stt.stt_detection_engine import STTDetectionResult, HealthQueryType
        return STTDetectionResult(
            transcript=transcript,
            is_health_related=False,
            health_query_type=HealthQueryType.NON_HEALTH,
            detected_service=None,
            service_category=None,
            confidence=0.0,
            entity_matches={},
            intent_classification=None,
            suggested_response=None,
            language=language
        )
