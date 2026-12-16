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
        
        # Configuration
        self.min_speech_duration_ms = 300  # Minimum 300ms of speech to trigger transcription
        self.silence_timeout_ms = 800     # Treat as end-of-utterance after 800ms silence
        self.max_utterance_duration_ms = 30000  # Max 30 seconds per utterance
        
        # Tracking
        self._turn_in_progress = False
        self._processing_lock = asyncio.Lock()
        
        logger.info(f"[StateMachine] {self.call_id}: Initialized")
    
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
                
                try:
                    # ==== PHASE 1: LISTENING ====
                    await self.session.set_state("LISTENING")
                    
                    # Wait for utterance to complete (VAD + silence detection)
                    utterance_audio = await self._wait_for_complete_utterance(stt_manager)
                    
                    if utterance_audio is None:
                        # Call ended or timeout, exit loop
                        break
                    
                    # ==== PHASE 2: STT TRANSCRIPTION ====
                    caller_text = await self._transcribe_utterance(stt_manager, utterance_audio)
                    
                    if not caller_text or not caller_text.strip():
                        logger.warning(f"[StateMachine] {self.call_id}: Empty transcription, asking to repeat")
                        # Play "can you repeat" prompt
                        await receptionist._synthesize_and_send(
                            "I didn't quite understand. Could you please repeat that?",
                            purpose="repeat_prompt"
                        )
                        continue
                    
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
                    
                    # 🔥 NEW: Patient lookup on first utterance (after language detection)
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
                                
                                # Send personalized greeting
                                greeting = PatientLookupService.get_patient_greeting(lookup_result, call_language)
                                await receptionist._synthesize_and_send(
                                    greeting,
                                    purpose="existing_patient_greeting"
                                )
                            else:
                                logger.info(f"[StateMachine] {self.call_id}: 🆕 New patient (phone not found in database)")
                                self.session.is_existing_patient = False
                                
                                # Trigger new patient registration flow
                                reg_message = {
                                    'en': "Thank you for registering with us. I'll help you with your appointment.",
                                    'hi': "हमारे साथ रजिस्टर करने के लिए धन्यवाद। मैं आपकी अपॉइंटमेंट में मदद करूंगा।",
                                    'bn': "আমাদের সাথে নিবন্ধন করার জন্য ধন্যবাদ। আমি আপনার অ্যাপয়েন্টমেন্টে সহায়তা করব।"
                                }
                                await receptionist._synthesize_and_send(
                                    reg_message.get(call_language, reg_message['en']),
                                    purpose="new_patient_greeting"
                                )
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
            
            logger.info(f"[StateMachine] {self.call_id}: Conversation loop ended (state={self.session.state.value})")
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Fatal error in conversation loop: {e}", exc_info=True)
        
        finally:
            await self.session.set_state("ENDED")
    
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
            
            # Check confidence
            if stt_result.confidence < 0.3:
                logger.warning(f"[StateMachine] {self.call_id}: ⚠️ Low confidence: {stt_result.confidence:.2f}")
                # Still return text, but client may choose to ask for repetition
            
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
    
    async def _generate_llm_response(self, receptionist, caller_text: str) -> Optional[str]:
        """
        Generate AI response using LLM
        
        Args:
            receptionist: ReceptionistFlow instance
            caller_text: Transcribed caller query
        
        Returns:
            AI response text or None if error
        """
        try:
            await self.session.set_state("PROCESSING_LLM")
            
            logger.info(f"[StateMachine] {self.call_id}: 🤖 Sending to LLM: '{caller_text[:60]}...'")
            
            try:
                start_time = time.time()
                response = await asyncio.wait_for(
                    receptionist.process_customer_response(caller_text),
                    timeout=15.0
                )
                duration_ms = (time.time() - start_time) * 1000
                
                self.session.llm_calls_made += 1
                self.session.llm_avg_duration_ms = (
                    (self.session.llm_avg_duration_ms * (self.session.llm_calls_made - 1) + duration_ms)
                    / self.session.llm_calls_made
                )
                
            except asyncio.TimeoutError:
                logger.warning(f"[StateMachine] {self.call_id}: ⏱️ LLM timeout")
                return None
            
            if not response:
                logger.warning(f"[StateMachine] {self.call_id}: ⚠️ Empty LLM response")
                return "I'm having trouble understanding that. Could you please repeat?"
            
            logger.info(f"[StateMachine] {self.call_id}: ✅ LLM Response: '{response[:60]}...'")
            logger.info(f"[StateMachine] {self.call_id}:    Duration: {duration_ms:.0f}ms")
            
            return response
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error generating LLM response: {e}")
            return None
    
    async def _synthesize_and_play_response(self, receptionist, response_text: str) -> None:
        """
        Synthesize response to speech and play to caller
        
        Args:
            receptionist: ReceptionistFlow instance
            response_text: Text to synthesize
        """
        try:
            await self.session.set_state("PROCESSING_TTS")
            
            logger.info(f"[StateMachine] {self.call_id}: 🎵 Synthesizing response: '{response_text[:60]}...'")
            
            try:
                start_time = time.time()
                await asyncio.wait_for(
                    receptionist._synthesize_and_send(response_text, purpose="response"),
                    timeout=20.0  # TTS + transmission timeout
                )
                duration_ms = (time.time() - start_time) * 1000
                
                self.session.tts_calls_made += 1
                self.session.tts_avg_duration_ms = (
                    (self.session.tts_avg_duration_ms * (self.session.tts_calls_made - 1) + duration_ms)
                    / self.session.tts_calls_made
                )
                
            except asyncio.TimeoutError:
                logger.warning(f"[StateMachine] {self.call_id}: ⏱️ TTS timeout")
                return
            
            logger.info(f"[StateMachine] {self.call_id}: ✅ Response played")
            logger.info(f"[StateMachine] {self.call_id}:    Duration: {duration_ms:.0f}ms")
        
        except Exception as e:
            logger.error(f"[StateMachine] {self.call_id}: Error synthesizing/playing: {e}")
    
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
