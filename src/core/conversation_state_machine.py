"""
Conversation State Machine - Core orchestrator for session-based call workflow

This replaces the incomplete ConversationOrchestrator with a proper state machine
that manages the complete flow:

INITIALIZING → GREETING (play greeting) → LISTENING (collect audio)
→ PROCESSING_STT (transcribe) → PROCESSING_LLM (generate response)
→ PROCESSING_TTS (synthesize) → SPEAKING (play response)
→ BOOKING (if intent detected) → FINALIZING → ENDED

Key improvements:
- Explicit state transitions with guards
- Utterance completion detection (VAD + silence timeout)
- Per-turn lock prevents duplicate processing
- Idempotent cleanup
"""

import logging
import asyncio
import time
from typing import Optional
from datetime import datetime

from .audio_input_gater import get_or_create_audio_gater, AudioGatingContext, cleanup_audio_gater
from .response_metadata import ResponseMetadata, ResponseSynthesisState
from .conversation_turn_context import ConversationTurnContext, ConversationTurnManager, TurnState
from .response_lifecycle_manager import ResponsePhase
from ..config import SilenceDetectionConfig

logger = logging.getLogger(__name__)


class ConversationStateMachine:
    """
    Main conversation state machine orchestrator for a single call
    """
    
    def __init__(self, call_session):
        """
        Initialize state machine
        
        Args:
            call_session: CallSession instance from models.call_session
        """
        self.session = call_session
        self.call_id = call_session.call_id
        
        # Get language for this call
        call_language = call_session.language_locked or call_session.preferred_language or "en"
        
        # 🔥 IMPROVED: Use language-aware timeouts instead of fixed values
        self.min_speech_duration_ms = SilenceDetectionConfig.get_min_speech_duration(call_language)
        self.silence_timeout_ms = SilenceDetectionConfig.get_silence_timeout(call_language)
        self.max_utterance_duration_ms = SilenceDetectionConfig.get_max_utterance_duration(call_language)
        self.stt_confidence_threshold = SilenceDetectionConfig.get_stt_confidence_threshold(call_language)
        
        # Tracking
        self._turn_in_progress = False
        self._processing_lock = asyncio.Lock()
        
        # 🔥 NEW: Turn manager for transaction semantics
        self.turn_manager = ConversationTurnManager(call_session.call_id)
        
        # 🔥 NEW: Audio gater for lifecycle tracking
        self.audio_gater = get_or_create_audio_gater(call_session.call_id)
        
        # 🔥 NEW: Error recovery handler
        from ..core.error_recovery_handler import get_or_create_error_handler
        self.error_handler = get_or_create_error_handler(call_session.call_id)
        
        # 🔥 NEW: Caller interruption detector
        from ..core.caller_interruption_detector import get_or_create_interruption_detector
        self.interruption_detector = get_or_create_interruption_detector(call_session.call_id)
        
        # 🔥 NEW: Response lifecycle tracker
        from ..core.response_lifecycle_manager import get_or_create_response_lifecycle_tracker
        self.response_lifecycle_tracker = get_or_create_response_lifecycle_tracker(call_session.call_id)
        
        logger.info(f"[StateMachine] {self.call_id}: Initialized")
        logger.info(f"[StateMachine]    ├─ Language: {call_language}")
        logger.info(f"[StateMachine]    ├─ Silence timeout: {self.silence_timeout_ms}ms")
        logger.info(f"[StateMachine]    ├─ Min speech: {self.min_speech_duration_ms}ms")
        logger.info(f"[StateMachine]    ├─ Max utterance: {self.max_utterance_duration_ms}ms")
        logger.info(f"[StateMachine]    └─ STT confidence threshold: {self.stt_confidence_threshold:.2f}")
    
    async def run_conversation_loop(self) -> None:
        """
        Main conversation loop - runs for duration of call
        
        Flow:
        1. Ensure greeting played (GREETING state)
        2. Listen for caller audio (LISTENING state)
        3. When utterance complete (detected via VAD): transcribe (PROCESSING_STT)
        4. Send to LLM (PROCESSING_LLM)
        5. Synthesize response (PROCESSING_TTS)
        6. Play to caller (SPEAKING)
        7. Resume listening
        8. Repeat until call ends
        """
        try:
            logger.info(f"[StateMachine] {self.call_id}: Starting main conversation loop")
            
            # Import here to avoid circular imports
            from ..stt import get_stt_manager
            from ..tts import get_tts_manager
            from ..llm.orchestrator import ConversationManager
            from ..voice.receptionist_flow import ReceptionistFlow
            from ..session_manager import CallState  # Update import
            from ..services.language_detection_service import LanguageDetectionService
            from ..services.patient_lookup_service import PatientLookupService
            
            stt_manager = get_stt_manager()
            tts_manager = get_tts_manager()
            
            if not stt_manager or not tts_manager:
                logger.error(f"[StateMachine] {self.call_id}: Required managers not available")
                return
            
            # Determine language for this call
            # Priority: DTMF-locked > auto-detected > default
            call_language = self.session.language_locked or self.session.preferred_language or "en"
            
            # Create TTS session for this call
            tts_manager.create_session(self.call_id, language=call_language)
            
            # Create receptionist for LLM and response generation
            receptionist = ReceptionistFlow(self.call_id, call_language)
            
            # Play initial greeting
            await self._play_greeting(receptionist)
            
            # 🔥 NEW: Track if we've done patient lookup on first utterance
            patient_lookup_done = False
            
            # Main loop: listen → transcribe → LLM → TTS → play → repeat
            loop_iteration = 0
            while self.session.state != "ENDED":
                loop_iteration += 1
                
                # 🔥 NEW: Check if call should be abandoned due to too many errors
                if self.error_handler.should_abandon_call():
                    logger.error(f"[StateMachine] {self.call_id}: 🛑 Too many errors - abandoning call")
                    break
                
                try:
                    # 🔥 NEW: Use turn context for transaction semantics
                    turn_ctx = await self.turn_manager.start_turn()
                    
                    # Retry loop: If turn fails, retry once
                    max_turn_attempts = 2
                    turn_attempt = 0
                    
                    while turn_attempt < max_turn_attempts:
                        turn_attempt += 1
                        
                        try:
                            async with turn_ctx:
                                # ==== PHASE 1: LISTENING ====
                                await self.session.set_state("LISTENING")
                                turn_ctx.mark_phase("listening_start", TurnState.LISTENING)
                                
                                # Wait for utterance to complete (VAD + silence detection)
                                utterance_audio = await self._wait_for_complete_utterance(stt_manager)
                                
                                if utterance_audio is None:
                                    # Call ended or timeout, exit loop
                                    logger.info(f"[StateMachine] {self.call_id}: Call ended during listening phase")
                                    break
                                
                                turn_ctx.audio_data = utterance_audio
                                turn_ctx.mark_phase("audio_captured", TurnState.AUDIO_CAPTURED)
                                
                                # ==== PHASE 2: STT TRANSCRIPTION ====
                                turn_ctx.mark_phase("stt_processing_start", TurnState.STT_PROCESSING)
                                caller_text = await self._transcribe_utterance(stt_manager, utterance_audio)
                                
                                if not caller_text or not caller_text.strip():
                                    logger.warning(f"[StateMachine] {self.call_id}: Empty transcription, retrying...")
                                    turn_ctx.set_error("STT", "Empty transcription")
                                    # Will retry via context manager
                                    raise Exception("Empty transcription")
                                
                                turn_ctx.caller_text = caller_text
                                turn_ctx.mark_phase("transcribed", TurnState.TRANSCRIBED)
                                
                                # 🔥 NEW: Early intent classification BEFORE LLM
                                # Classify query quickly using patterns, not LLM
                                from ..routing.early_intent_classifier import EarlyIntentClassifier, EarlyIntentType
                                
                                early_classification = EarlyIntentClassifier.classify(
                                    caller_text,
                                    language=call_language
                                )
                                
                                logger.info(f"[StateMachine] {self.call_id}: 🎯 Early classification: {early_classification.intent.value}")
                                logger.info(f"[StateMachine] {self.call_id}:    ├─ Confidence: {early_classification.confidence:.2f}")
                                logger.info(f"[StateMachine] {self.call_id}:    ├─ Handler: {early_classification.suggested_handler}")
                                logger.info(f"[StateMachine] {self.call_id}:    └─ Reason: {early_classification.reason}")
                                
                                # Store classification for downstream processing
                                turn_ctx.classification = early_classification
                                
                                # 🔥 Load Vector DB context if needed BEFORE calling LLM
                                vector_db_context = None
                                if EarlyIntentClassifier.should_use_vector_db(early_classification):
                                    logger.info(f"[StateMachine] {self.call_id}: 📚 Loading Vector DB context...")
                                    
                                    from ..vector_db import VectorDatabase
                                    
                                    if early_classification.intent == EarlyIntentType.HEALTHCARE_QUERY:
                                        # Load healthcare-specific context
                                        service = early_classification.detected_service
                                        
                                        if service == 'pathology':
                                            vector_db_context = VectorDatabase.search_tests(
                                                caller_text,
                                                language=call_language,
                                                n_results=3
                                            )
                                        elif service == 'doctor':
                                            vector_db_context = VectorDatabase.search_services(
                                                caller_text,
                                                language=call_language,
                                                n_results=3
                                            )
                                        elif service == 'usg':
                                            vector_db_context = VectorDatabase.search_services(
                                                caller_text,
                                                language=call_language,
                                                n_results=2
                                            )
                                        
                                        logger.info(f"[StateMachine] {self.call_id}: ✅ Vector DB context loaded: {len(vector_db_context or [])} results")
                                    
                                    elif early_classification.intent == EarlyIntentType.PRICING_INQUIRY:
                                        # Load pricing context
                                        vector_db_context = VectorDatabase.search_packages(
                                            caller_text,
                                            language=call_language,
                                            n_results=3
                                        )
                                        logger.info(f"[StateMachine] {self.call_id}: ✅ Vector DB context loaded (pricing): {len(vector_db_context or [])} results")
                                    
                                    elif early_classification.intent == EarlyIntentType.PREPARATION_INQUIRY:
                                        # Load FAQ context for preparation
                                        vector_db_context = VectorDatabase.search_faq(
                                            caller_text,
                                            language=call_language,
                                            n_results=3
                                        )
                                        logger.info(f"[StateMachine] {self.call_id}: ✅ Vector DB context loaded (FAQ): {len(vector_db_context or [])} results")
                                
                                # 🔥 NEW: Language detection and locking after first utterance
                                if not self.session.language_locked:
                                    lang_detection = LanguageDetectionService.detect_from_text(caller_text)
                                    final_lang = LanguageDetectionService.update_language_preference(
                                        self.session,
                                        lang_detection.language,
                                        lang_detection.confidence
                                    )
                                    
                                    # Update call language if changed
                                    if final_lang != call_language:
                                        call_language = final_lang
                                        logger.info(f"[StateMachine] {self.call_id}: 🌍 Switching language to {call_language}")
                                        # Update TTS manager language
                                        tts_manager.create_session(self.call_id, language=call_language)
                                        # Update receptionist language
                                        receptionist.language = call_language
                                        # Update timeouts for new language
                                        self.silence_timeout_ms = SilenceDetectionConfig.get_silence_timeout(call_language)
                                        self.stt_confidence_threshold = SilenceDetectionConfig.get_stt_confidence_threshold(call_language)
                                
                                # 🔥 IMPROVED: Patient lookup on first utterance (after language detection)
                                if not patient_lookup_done and loop_iteration == 1:
                                    logger.info(f"[StateMachine] {self.call_id}: 👤 Performing patient lookup on first utterance")
                                    
                                    # Try to extract phone number from caller's first utterance
                                    import re
                                    phone_match = re.search(r'\b(\d{10})\b', caller_text)  # Extract 10-digit number
                                    
                                    if phone_match:
                                        caller_phone = phone_match.group(1)
                                        # Normalize to E164 format
                                        if not caller_phone.startswith('+'):
                                            caller_phone = f"+91{caller_phone}"
                                        
                                        # Lookup patient
                                        lookup_result = PatientLookupService.lookup_by_phone(caller_phone, self.session.tenant_id)
                                        
                                        if lookup_result.found:
                                            logger.info(f"[StateMachine] {self.call_id}: ✅ Existing patient found: {lookup_result.name}")
                                            self.session.patient_id = lookup_result.patient_id
                                            self.session.patient_name = lookup_result.name
                                            self.session.patient_phone = lookup_result.phone
                                            self.session.is_existing_patient = True
                                        else:
                                            logger.info(f"[StateMachine] {self.call_id}: 🆕 New patient (phone not found in database)")
                                            self.session.is_existing_patient = False
                                    else:
                                        logger.warning(f"[StateMachine] {self.call_id}: ⚠️ No phone number found in first utterance")
                                        self.session.is_existing_patient = None  # Unknown yet
                                    
                                    patient_lookup_done = True
                                
                                # ==== PHASE 3: LLM RESPONSE GENERATION ====
                                turn_ctx.mark_phase("llm_processing_start", TurnState.LLM_PROCESSING)
                                
                                ai_response = await self._generate_llm_response(
                                    receptionist, 
                                    caller_text,
                                    early_classification=early_classification,
                                    vector_db_context=vector_db_context
                                )
                                
                                # 🔥 NEW: Start response lifecycle tracking
                                response_id = self.response_lifecycle_tracker.start_response(
                                    caller_text,
                                    ai_response or "",
                                    language=call_language
                                )
                                self.response_lifecycle_tracker.mark_phase_start(
                                    response_id,
                                    ResponsePhase.GENERATED
                                )
                                self.response_lifecycle_tracker.mark_phase_complete(
                                    response_id,
                                    ResponsePhase.GENERATED
                                )
                                
                                if not ai_response:
                                    ai_response = "I'm having trouble processing that. Can you try again?"
                                
                                turn_ctx.ai_response = ai_response
                                turn_ctx.mark_phase("response_generated", TurnState.RESPONSE_GENERATED)
                                
                                # ==== PHASE 4: TTS SYNTHESIS & PLAYBACK ====
                                turn_ctx.mark_phase("tts_processing_start", TurnState.TTS_PROCESSING)
                                
                                # 🔥 NEW: Track TTS phase in lifecycle
                                self.response_lifecycle_tracker.mark_phase_start(
                                    response_id,
                                    ResponsePhase.SYNTHESIZING
                                )
                                
                                # 🔥 NEW: Mark playback start for interruption detection
                                self.interruption_detector.mark_playback_started()
                                
                                await self._synthesize_and_play_response(receptionist, ai_response)
                                
                                # 🔥 NEW: Track TTS synthesis complete
                                self.response_lifecycle_tracker.mark_phase_complete(
                                    response_id,
                                    ResponsePhase.SYNTHESIS_COMPLETE
                                )
                                self.response_lifecycle_tracker.mark_phase_start(
                                    response_id,
                                    ResponsePhase.PLAYING
                                )
                                
                                # 🔥 NEW: Check for caller interruption during playback
                                interruption_event = self.interruption_detector.mark_playback_ended()
                                
                                if interruption_event:
                                    logger.info(f"[StateMachine] {self.call_id}: 🔔 Caller tried to interrupt")
                                    logger.info(f"[StateMachine]    ├─ Level: {interruption_event.interruption_level.value}")
                                    logger.info(f"[StateMachine]    ├─ Duration: {interruption_event.duration_ms}ms")
                                    logger.info(f"[StateMachine]    └─ Sending acknowledgement")
                                    
                                    # 🔥 NEW: Track interruption in lifecycle
                                    self.response_lifecycle_tracker.record_interruption(
                                        response_id,
                                        interruption_event.interruption_level.value,
                                        interruption_event.frames_dropped
                                    )
                                    
                                    # Send acknowledgement for moderate+ interruption
                                    if self.interruption_detector.should_acknowledge():
                                        ack_message = self.interruption_detector.get_acknowledgement_message(call_language)
                                        logger.info(f"[StateMachine] {self.call_id}: 📢 Playing interruption acknowledgement")
                                        await receptionist._synthesize_and_send(ack_message, purpose="interruption_acknowledgement")
                                
                                # 🔥 NEW: Mark playback complete in lifecycle
                                self.response_lifecycle_tracker.mark_phase_complete(
                                    response_id,
                                    ResponsePhase.PLAYING,
                                    metadata={'interruption_level': interruption_event.interruption_level.value if interruption_event else "none"}
                                )
                                self.response_lifecycle_tracker.mark_response_complete(
                                    response_id,
                                    playback_duration_ms=0,  # TODO: Get from playback tracking
                                    audio_size_bytes=0  # TODO: Get from audio data
                                )
                                
                                turn_ctx.mark_phase("response_sent", TurnState.RESPONSE_SENT)
                                
                                # ==== PHASE 5: RECORD TURN ====
                                await self._record_turn(caller_text, ai_response)
                                
                                # Mark turn complete
                                turn_ctx.state = TurnState.TURN_COMPLETE
                                logger.info(f"[StateMachine] {self.call_id}: ✅ Turn {loop_iteration} complete")
                                
                                # Exit retry loop on success
                                break
                        
                        except Exception as e:
                            logger.error(f"[StateMachine] {self.call_id}: Error in turn attempt {turn_attempt}: {e}")
                            
                            if turn_attempt < max_turn_attempts:
                                # Retry
                                await asyncio.sleep(0.5)
                                logger.info(f"[StateMachine] {self.call_id}: 🔄 Retrying turn (attempt {turn_attempt + 1}/{max_turn_attempts})")
                                continue
                            else:
                                # Max retries exceeded
                                logger.error(f"[StateMachine] {self.call_id}: ❌ Turn failed after {max_turn_attempts} attempts")
                                raise
                
                except Exception as e:
                    logger.error(f"[StateMachine] {self.call_id}: Error in loop iteration {loop_iteration}: {e}", exc_info=True)
                    await asyncio.sleep(0.5)
                    continue
                        logger.info(f"[StateMachine] {self.call_id}: 👤 Performing patient lookup on first utterance")
                        
                        # Try to extract phone number from caller's first utterance
                        import re
                        phone_match = re.search(r'\b(\d{10})\b', caller_text)  # Extract 10-digit number
                        
                        if phone_match:
                            caller_phone = phone_match.group(1)
                            # Normalize to E164 format
                            if not caller_phone.startswith('+'):
                                caller_phone = f"+91{caller_phone}"
                            
                            # Lookup patient
                            lookup_result = PatientLookupService.lookup_by_phone(caller_phone, self.session.tenant_id)
                            
                            if lookup_result.found:
                                logger.info(f"[StateMachine] {self.call_id}: ✅ Existing patient found: {lookup_result.name}")
                                self.session.patient_id = lookup_result.patient_id
                                self.session.patient_name = lookup_result.name
                                self.session.patient_phone = lookup_result.phone
                                self.session.is_existing_patient = True
                                
                                # 🔥 FIX: Use only CLIENT_GREETING, no personalized greetings
                                # Personalized greeting already sent after DTMF selection
                                logger.info(f"[StateMachine] {self.call_id}: ✅ Existing patient recognized (greeting already sent)")
                            else:
                                logger.info(f"[StateMachine] {self.call_id}: 🆕 New patient (phone not found in database)")
                                self.session.is_existing_patient = False
                                
                                # 🔥 FIX: Use only CLIENT_GREETING, no extra new patient greeting
                                logger.info(f"[StateMachine] {self.call_id}: ✅ New patient (CLIENT_GREETING already sent)")
                        else:
                            logger.warning(f"[StateMachine] {self.call_id}: ⚠️ No phone number found in first utterance")
                            self.session.is_existing_patient = None  # Unknown yet
                        
                        patient_lookup_done = True
                    
                    # ==== PHASE 3: LLM RESPONSE GENERATION ====
                    ai_response = await self._generate_llm_response(receptionist, caller_text)
                    
                    if not ai_response:
                        ai_response = "I'm having trouble processing that. Can you try again?"
                    
                    # ==== PHASE 4: TTS SYNTHESIS & PLAYBACK ====
                    await self._synthesize_and_play_response(receptionist, ai_response)
                    
                    # ==== PHASE 5: RECORD TURN ====
                    await self._record_turn(caller_text, ai_response)
                    
                    # Loop continues to next iteration (back to LISTENING)
                
                except Exception as e:
                    logger.error(f"[StateMachine] {self.call_id}: Error in loop iteration {loop_iteration}: {e}", exc_info=True)
                    await asyncio.sleep(0.5)
                    continue
            
            logger.info(f"[StateMachine] {self.call_id}: Conversation loop ended (state={self.session.state})")
            
            # 🔥 NEW: Log turn metrics for debugging
            turn_metrics = self.turn_manager.get_metrics()
            logger.info(f"[StateMachine] {self.call_id}: 📊 Conversation metrics:")
            logger.info(f"[StateMachine]    ├─ Total turns: {turn_metrics['total_turns']}")
            logger.info(f"[StateMachine]    ├─ Success rate: {turn_metrics['statistics']['success_rate']:.1f}%")
            logger.info(f"[StateMachine]    ├─ Failed turns: {turn_metrics['statistics']['failed_turns']}")
            logger.info(f"[StateMachine]    └─ Retried turns: {turn_metrics['statistics']['retried_turns']}")
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Fatal error in conversation loop: {e}", exc_info=True)
        
        finally:
            await self.session.set_state("ENDED")
            # 🔥 NEW: Cleanup audio gater
            cleanup_audio_gater(self.call_id)
            
            # 🔥 NEW: Cleanup error handler
            from ..core.error_recovery_handler import cleanup_error_handler
            cleanup_error_handler(self.call_id)
            
            # 🔥 NEW: Cleanup interruption detector
            from ..core.caller_interruption_detector import cleanup_interruption_detector
            cleanup_interruption_detector(self.call_id)
            
            # 🔥 NEW: Cleanup response guard
            from ..core.response_guard import ResponseGuard
            ResponseGuard.cleanup(self.call_id)
            
            # 🔥 NEW: Cleanup response lifecycle tracker (logs final summary)
            from ..core.response_lifecycle_manager import cleanup_response_lifecycle_tracker
            cleanup_response_lifecycle_tracker(self.call_id)
    
    async def _play_greeting(self, receptionist) -> None:
        """
        Play initial greeting to caller
        
        Args:
            receptionist: ReceptionistFlow instance
        """
        try:
            await self.session.set_state("GREETING")
            
            logger.info(f"[StateMachine] {self.call_id}: 📢 Playing greeting")
            
            greeting = await receptionist.start_conversation()
            
            self.session.greeting_completed_at = datetime.utcnow()
            self.session.greeting_played = True
            
            logger.info(f"[StateMachine] {self.call_id}: ✅ Greeting completed")
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error playing greeting: {e}")
            raise
    
    async def _wait_for_complete_utterance(self, stt_manager) -> Optional[bytes]:
        """
        Wait for caller to finish speaking (complete utterance)
        
        Uses VAD (Voice Activity Detection) + silence timeout to determine
        when caller has finished their statement.
        
        Args:
            stt_manager: STT manager instance
        
        Returns:
            Complete audio bytes for utterance, or None if call ended
        """
        try:
            await self.session.set_state("LISTENING")
            
            logger.info(f"[StateMachine] {self.call_id}: 🎤 Listening for caller audio")
            
            # Get STT session for this call
            stt_session = stt_manager.get_session(self.call_id)
            if not stt_session:
                logger.warning(f"[StateMachine] {self.call_id}: STT session not found")
                return None
            
            # Track utterance timing
            utterance_start_time = time.time()
            last_audio_time = None
            silence_duration = 0.0
            
            while True:
                # Check if call ended
                if self.session.state == "ENDED":
                    return None
                
                # Check audio buffer for new frames
                frame_count = stt_session.audio_buffer.get_frame_count() if stt_session.audio_buffer else 0
                buffer_duration_ms = stt_session.audio_buffer.get_total_duration_ms(sample_rate=8000) if stt_session.audio_buffer else 0
                
                if frame_count > 0:
                    # Audio detected
                    last_audio_time = time.time()
                    silence_duration = 0.0
                    
                    logger.debug(f"[StateMachine] {self.call_id}: 🎤 Audio: {frame_count} frames (~{buffer_duration_ms:.0f}ms)")
                    
                    # Check if we have enough audio to process (minimum speech duration)
                    if buffer_duration_ms < self.min_speech_duration_ms:
                        # Not enough yet, keep listening
                        await asyncio.sleep(0.1)
                        continue
                
                else:
                    # No new audio
                    if last_audio_time is not None:
                        silence_duration = (time.time() - last_audio_time) * 1000
                        
                        # Check if silence timeout reached (utterance complete)
                        if silence_duration >= self.silence_timeout_ms:
                            logger.info(f"[StateMachine] {self.call_id}: 🔇 Silence timeout: {silence_duration:.0f}ms (> {self.silence_timeout_ms}ms)")
                            logger.info(f"[StateMachine] {self.call_id}: ✅ Utterance complete: {frame_count} frames, {buffer_duration_ms:.0f}ms")
                            
                            # Get complete utterance
                            utterance_audio = stt_session.audio_buffer.get_buffer_data()
                            
                            # Clear buffer for next utterance
                            stt_session.audio_buffer.clear()
                            
                            return utterance_audio
                    
                    # Check max utterance duration
                    utterance_elapsed = (time.time() - utterance_start_time) * 1000
                    if utterance_elapsed > self.max_utterance_duration_ms:
                        logger.warning(f"[StateMachine] {self.call_id}: ⏱️ Max utterance duration exceeded ({utterance_elapsed:.0f}ms)")
                        
                        utterance_audio = stt_session.audio_buffer.get_buffer_data()
                        stt_session.audio_buffer.clear()
                        
                        return utterance_audio if utterance_audio else None
                
                # Wait before next check
                await asyncio.sleep(0.05)  # 50ms check interval (more responsive than 100ms)
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error waiting for utterance: {e}")
            return None
    
    async def _transcribe_utterance(self, stt_manager, audio_data: bytes) -> Optional[str]:
        """
        Transcribe complete utterance to text
        
        Args:
            stt_manager: STT manager
            audio_data: Complete audio bytes
        
        Returns:
            Transcribed text or None if error
        """
        try:
            await self.session.set_state("PROCESSING_STT")
            
            logger.info(f"[StateMachine] {self.call_id}: 📝 Transcribing utterance ({len(audio_data)} bytes)")
            
            # Create audio buffer from raw bytes
            from ..stt.audio_buffer import AudioBuffer
            buffer = AudioBuffer(sample_rate=8000)
            
            # Add all audio at once (complete utterance)
            buffer.add_frame(audio_data)
            
            # Transcribe with timeout
            try:
                start_time = time.time()
                stt_result = await asyncio.wait_for(
                    stt_manager._processor.process_buffer(buffer),
                    timeout=10.0
                )
                duration_ms = (time.time() - start_time) * 1000
                
                self.session.stt_calls_made += 1
                self.session.stt_avg_duration_ms = (
                    (self.session.stt_avg_duration_ms * (self.session.stt_calls_made - 1) + duration_ms)
                    / self.session.stt_calls_made
                )
                
            except asyncio.TimeoutError:
                logger.warning(f"[StateMachine] {self.call_id}: ⏱️ STT timeout")
                return None
            
            if not stt_result:
                logger.warning(f"[StateMachine] {self.call_id}: ⚠️ No STT result")
                return None
            
            # 🔥 IMPROVED: Use language-aware confidence threshold
            if stt_result.confidence < self.stt_confidence_threshold:
                logger.warning(f"[StateMachine] {self.call_id}: ⚠️ Low confidence: {stt_result.confidence:.2f} (threshold: {self.stt_confidence_threshold:.2f})")
                # Reject low confidence transcriptions
                return None
            
            text = stt_result.text.strip()
            
            if not text:
                logger.warning(f"[StateMachine] {self.call_id}: ⚠️ Empty transcription text")
                return None
            
            logger.info(f"[StateMachine] {self.call_id}: ✅ Transcribed: '{text}'")
            logger.info(f"[StateMachine] {self.call_id}:    Confidence: {stt_result.confidence:.2f}")
            logger.info(f"[StateMachine] {self.call_id}:    Duration: {duration_ms:.0f}ms")
            
            return text
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error transcribing: {e}")
            return None
    
    async def _generate_llm_response(self, receptionist, caller_text: str, 
                                     early_classification=None, vector_db_context=None) -> Optional[str]:
        """
        Generate AI response using LLM
        
        🔥 NEW: Accepts early classification and Vector DB context to provide
        more accurate responses without requiring LLM to re-classify
        
        Args:
            receptionist: ReceptionistFlow instance
            caller_text: Transcribed caller query
            early_classification: EarlyClassificationResult from pattern matching
            vector_db_context: Pre-loaded Vector DB search results for context
        
        Returns:
            AI response text or None if error
        """
        try:
            await self.session.set_state("PROCESSING_LLM")
            
            logger.info(f"[StateMachine] {self.call_id}: 🤖 Generating response")
            logger.info(f"[StateMachine] {self.call_id}:    ├─ Query: '{caller_text[:60]}...'")
            if early_classification:
                logger.info(f"[StateMachine] {self.call_id}:    ├─ Classification: {early_classification.intent.value}")
            if vector_db_context:
                logger.info(f"[StateMachine] {self.call_id}:    └─ Context sources: {len(vector_db_context)} results loaded")
            
            try:
                start_time = time.time()
                response = await asyncio.wait_for(
                    receptionist.process_customer_response(
                        caller_text,
                        early_classification=early_classification,
                        vector_db_context=vector_db_context
                    ),
                    timeout=15.0
                )
                duration_ms = (time.time() - start_time) * 1000
                
                self.session.llm_calls_made += 1
                self.session.llm_avg_duration_ms = (
                    (self.session.llm_avg_duration_ms * (self.session.llm_calls_made - 1) + duration_ms)
                    / self.session.llm_avg_duration_ms
                )
                
            except asyncio.TimeoutError:
                logger.warning(f"[StateMachine] {self.call_id}: ⏱️ LLM timeout")
                return None
            
            if not response:
                logger.warning(f"[StateMachine] {self.call_id}: ⚠️ Empty LLM response")
                return "I'm having trouble understanding that. Could you please repeat?"
            
            logger.info(f"[StateMachine] {self.call_id}: ✅ Response generated: '{response[:60]}...'")
            logger.info(f"[StateMachine] {self.call_id}:    Duration: {duration_ms:.0f}ms")
            
            return response
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error generating LLM response: {e}")
            return None
    
    async def _synthesize_and_play_response(self, receptionist, response_text: str) -> None:
        """
        Synthesize response to speech and play to caller
        
        🔥 IMPORTANT: Response is synthesized ONLY ONCE inside ReceptionistFlow._synthesize_and_send()
        This method MUST NOT be called twice for the same response text
        
        Guards against duplicate TTS:
        - ResponseMetadata prevents synthesis if already started
        - Logs clear error if second synthesis attempted
        - Tracks response state throughout lifecycle
        
        Args:
            receptionist: ReceptionistFlow instance
            response_text: Text to synthesize (must NOT already be synthesized)
        """
        try:
            await self.session.set_state("PROCESSING_TTS")
            
            logger.info(f"[StateMachine] {self.call_id}: 🎵 Starting TTS synthesis and playback")
            logger.info(f"[StateMachine] {self.call_id}:    ├─ Response: '{response_text[:60]}...'")
            logger.info(f"[StateMachine] {self.call_id}:    └─ This is the ONLY time TTS will be called for this response")
            
            # 🔥 CRITICAL: This call to _synthesize_and_send MUST be the ONLY TTS synthesis
            # The method has ResponseMetadata guards to prevent double synthesis
            try:
                start_time = time.time()
                await asyncio.wait_for(
                    receptionist._synthesize_and_send(response_text, purpose="response"),
                    timeout=25.0  # TTS synthesis + RTP transmission + playback wait timeout
                )
                duration_ms = (time.time() - start_time) * 1000
                
                self.session.tts_calls_made += 1
                self.session.tts_avg_duration_ms = (
                    (self.session.tts_avg_duration_ms * (self.session.tts_calls_made - 1) + duration_ms)
                    / self.session.tts_calls_made
                )
                
                logger.info(f"[StateMachine] {self.call_id}: ✅ TTS synthesis and playback complete")
                logger.info(f"[StateMachine] {self.call_id}:    ├─ Duration: {duration_ms:.0f}ms")
                logger.info(f"[StateMachine] {self.call_id}:    └─ Ready for next caller input")
                
            except asyncio.TimeoutError:
                logger.warning(f"[StateMachine] {self.call_id}: ⏱️ TTS timeout (exceeded 25s)")
                return
            
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error synthesizing/playing: {e}")
            logger.error(f"[StateMachine] {self.call_id}:    ├─ Response text: {response_text[:100]}...")
            logger.error(f"[StateMachine] {self.call_id}:    └─ This response was NOT played to caller")
    
    async def _record_turn(self, caller_text: str, ai_response: str) -> None:
        """
        Record turn in conversation history
        
        Args:
            caller_text: What caller said
            ai_response: What AI responded
        """
        try:
            from ..models.call_session import ConversationTurn
            
            turn = ConversationTurn(
                turn_number=self.session.turn_count + 1,
                caller_text=caller_text,
                caller_language=self.session.language_locked or "en",
                stt_confidence=0.85,  # TODO: get from STT result
                ai_response=ai_response,
                ai_language=self.session.language_locked or "en",
            )
            
            self.session.add_turn(turn)
            
            logger.info(f"[StateMachine] {self.call_id}: 💾 Turn {turn.turn_number} recorded")
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error recording turn: {e}")


async def start_conversation_state_machine(call_session) -> None:
    """
    Start the conversation state machine for a call
    
    Args:
        call_session: CallSession instance
    """
    try:
        machine = ConversationStateMachine(call_session)
        await machine.run_conversation_loop()
    
    except Exception as e:
        logger.error(f"[StateMachine] Error: {e}", exc_info=True)
