"""
🎙️ CONVERSATION ORCHESTRATOR - Main Listening & Response Loop
Orchestrates the continuous audio → transcription → LLM → TTS → audio cycle

🔄 TURN-TAKING FLOW:
LISTENING (100ms check) → THINKING_AND_SPEAKING (LLM) → RESUMING (TTS) → LISTENING

Key improvements:
- End-of-utterance detection (700ms silence + VAD)
- Strict turn state machine prevents duplicate LLM calls
- Buffer cleared after transcription (no trailing noise)
- RTP transmission fully completes before resuming listening
- Frame watermark for circular buffer consumption
"""

import asyncio
import logging
import time
import uuid
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


async def start_conversation_orchestrator(call_id: str, language: str = "en") -> None:
    """
    🎙️ MAIN LISTENING LOOP - Orchestrates conversation with proper turn-taking
    
    State Machine Flow:
    1. LISTENING (100ms loop) - detect audio, trigger transcription when utterance complete
    2. THINKING_AND_SPEAKING (LLM + TTS) - generate response, prevent caller interrupt
    3. RESUMING (RTP transmission) - send complete audio response with proper pacing
    4. Back to LISTENING
    
    Key safety features:
    - End-of-utterance detection (700ms silence + VAD)
    - Turn state locking prevents duplicate LLM calls
    - Buffer explicitly cleared after transcription
    - RTP transmission tracked for completion
    
    Args:
        call_id: Unique call identifier
        language: Conversation language ('en', 'hi', 'bn')
    """
    try:
        logger.info(f"[ConvOrch] 🎙️ Starting conversation orchestrator for {call_id}")
        logger.info(f"[ConvOrch]    Language: {language}")
        logger.info(f"[ConvOrch]    Status: LISTENING (waiting for caller audio)")
        
        # Import here to avoid circular imports
        from ..stt import get_stt_manager
        from ..tts import get_tts_manager
        from ..voice.receptionist_flow import ReceptionistFlow
        from ..voice.audio_session import get_audio_session
        from ..stt.utterance_detector import get_utterance_detector, UtteranceState
        from .turn_state_machine import get_turn_state_machine
        
        # Get managers
        stt_manager = get_stt_manager()
        tts_manager = get_tts_manager()
        utterance_detector = get_utterance_detector()
        
        if not stt_manager or not tts_manager:
            logger.error("[ConvOrch] ❌ Required managers not available")
            return
        
        # Create TTS session for this call
        tts_session = tts_manager.create_session(call_id, language=language)
        
        # Create receptionist flow
        receptionist = ReceptionistFlow(call_id, language)
        
        # Create turn state machine
        turn_state = await get_turn_state_machine(call_id)
        
        logger.info(f"[ConvOrch] ✅ All managers initialized")
        logger.info(f"[ConvOrch]    TTS session: {tts_session}")
        logger.info(f"[ConvOrch]    Turn state: {turn_state}")
        logger.info(f"[ConvOrch]    Utterance detector: sensitivity=700ms silence, min=300ms speech")
        
        # Start conversation with opening greeting
        greeting = await receptionist.start_conversation()
        logger.info(f"[ConvOrch] 📢 Opening greeting sent")
        
        # ========== MAIN LISTENING LOOP ==========
        loop_iteration = 0
        empty_buffer_iterations = 0
        current_utterance = UtteranceState(
            utterance_id=str(uuid.uuid4()),
            call_id=call_id
        )
        last_frame_number = 0
        
        while True:
            loop_iteration += 1
            try:
                # ========== PHASE 1: LISTENING STATE - Detect audio & utterance end ==========
                if not turn_state.is_in_listening_state():
                    logger.debug(f"[ConvOrch] ⏳ Not in LISTENING state (current: {turn_state.get_state()}), waiting...")
                    await asyncio.sleep(0.5)
                    continue
                
                # 100ms check interval for audio
                await asyncio.sleep(0.1)
                
                # Get STT session
                stt_session = stt_manager.get_session(call_id)
                if not stt_session or not stt_session.audio_buffer:
                    logger.warning(f"[ConvOrch] ⚠️  STT session not available")
                    break
                
                # Get buffered audio
                buffer_frames = stt_session.audio_buffer.get_frame_count()
                
                if buffer_frames == 0:
                    empty_buffer_iterations += 1
                    if empty_buffer_iterations % 10 == 0:
                        logger.debug(f"[ConvOrch] ⏳ Waiting for audio ({empty_buffer_iterations * 0.1:.1f}s)")
                    continue
                
                # Audio detected
                empty_buffer_iterations = 0
                current_frame_number = stt_session.audio_buffer.get_stats().get('total_frames', 0)
                
                logger.debug(f"[ConvOrch] 🎤 Audio buffer: {buffer_frames} frames, {current_frame_number} total")
                
                # 🔥 FIX: Trigger transcription only once per buffer accumulation
                # Use frame watermark to avoid re-processing same audio
                if current_frame_number > last_frame_number:
                    # New frames arrived - start transcription
                    last_frame_number = current_frame_number
                    
                    # Mark transcription as in-flight
                    transcription_id = str(uuid.uuid4())
                    if not turn_state.mark_transcription_start(transcription_id):
                        logger.warning(f"[ConvOrch] ⚠️  Could not start transcription (state: {turn_state.get_state()})")
                        continue
                    
                    logger.info(f"[ConvOrch] 📝 Transcription started: {transcription_id}")
                    
                    try:
                        # Transcribe with timeout
                        result = await asyncio.wait_for(
                            stt_manager.process_audio(call_id),
                            timeout=10.0
                        )
                    except asyncio.TimeoutError:
                        logger.warning(f"[ConvOrch] ⏱️  Transcription timeout")
                        result = None
                    
                    turn_state.mark_transcription_complete()
                    
                    if not result or not result.text.strip():
                        logger.debug(f"[ConvOrch] ⚠️  Empty transcription result")
                        continue
                    
                    # Feed frame stats to utterance detector
                    has_speech = result.confidence > utterance_detector.vad_confidence_threshold
                    logger.info(f"[ConvOrch] ✅ Transcribed: '{result.text}' (confidence: {result.confidence:.2f})")
                    
                    # Process frame for utterance detection
                    utterance_complete = utterance_detector.process_frame(
                        current_utterance,
                        frame_number=current_frame_number,
                        has_speech=has_speech,
                        vad_confidence=result.confidence,
                        audio_size_bytes=len(result.text.encode('utf-8'))  # Approx
                    )
                    
                    if utterance_complete == "utterance_complete":
                        logger.info(f"[ConvOrch] ✅ UTTERANCE COMPLETE")
                        logger.info(f"[ConvOrch]    {current_utterance.finalize_reason}")
                        logger.info(f"[ConvOrch]    Speech frames: {len(current_utterance.speech_frames)}")
                        logger.info(f"[ConvOrch]    Total duration: {current_utterance.total_duration_ms:.0f}ms")
                        
                        # Extract final transcription text
                        final_transcription = result.text
                        
                        # 🔥 CRITICAL FIX: Clear buffer after consuming transcription
                        logger.info(f"[ConvOrch] 🧹 Clearing audio buffer (watermark: {current_frame_number})")
                        stt_session.audio_buffer.clear()
                        last_frame_number = 0  # Reset watermark
                        
                        # Reset utterance state for next turn
                        current_utterance = UtteranceState(
                            utterance_id=str(uuid.uuid4()),
                            call_id=call_id
                        )
                        
                        # ========== PHASE 2: TRANSITION TO THINKING_AND_SPEAKING ==========
                        if not turn_state.transition_to_thinking_and_speaking():
                            logger.error(f"[ConvOrch] ❌ State transition failed (current: {turn_state.get_state()})")
                            continue
                        
                        # 🔇 GATE AUDIO INPUT (prevent caller interrupt during LLM/TTS)
                        audio_session = await get_audio_session(call_id)
                        if audio_session and not audio_session.audio_input_gated:
                            audio_session.gate_audio_input()
                            logger.info(f"[ConvOrch]    🔇 Audio input GATED")
                        
                        # Generate LLM response
                        logger.info(f"[ConvOrch] 🤖 Sending to LLM: '{final_transcription}'")
                        
                        try:
                            ai_response = await asyncio.wait_for(
                                receptionist.process_customer_response(final_transcription),
                                timeout=15.0
                            )
                        except asyncio.TimeoutError:
                            logger.warning(f"[ConvOrch] ⏱️  LLM timeout")
                            ai_response = "I'm having trouble processing that. Can you repeat?"
                        
                        if not ai_response:
                            ai_response = "I didn't quite understand. Can you please repeat?"
                        
                        logger.info(f"[ConvOrch] ✅ LLM Response: '{ai_response[:60]}...'")
                        logger.info(f"[ConvOrch]    Transition to RESUMING (TTS)")
                        
                        # ========== PHASE 3: TRANSITION TO RESUMING (RTP transmission) ==========
                        if not turn_state.transition_to_resuming():
                            logger.error(f"[ConvOrch] ❌ State transition to RESUMING failed")
                            continue
                        
                        # Send TTS response (this waits for transmission + pause to complete)
                        logger.info(f"[ConvOrch] 🎵 Sending TTS response (async)...")
                        
                        # 🔥 CRITICAL: This call handles everything:
                        # - TTS synthesis
                        # - RTP transmission with proper pacing
                        # - Wait for transmission to complete
                        # - Add natural pause
                        await receptionist._synthesize_and_send(ai_response, purpose="response")
                        
                        logger.info(f"[ConvOrch] ✅ TTS transmission complete")
                        
                        # ========== PHASE 4: TRANSITION BACK TO LISTENING ==========
                        if not turn_state.transition_to_listening():
                            logger.error(f"[ConvOrch] ❌ Final state transition failed")
                            break
                        
                        # 🔊 UNGATE AUDIO INPUT (resume listening)
                        if audio_session and audio_session.audio_input_gated:
                            audio_session.unlock_audio_input()
                            logger.info(f"[ConvOrch]    🔊 Audio input UNGATED - ready for next turn")
                        
                        logger.info(f"[ConvOrch] 🎤 Back to LISTENING state (turn #{turn_state.turn_count})")
                        
                    else:
                        # Utterance not complete yet, continue accumulating
                        logger.debug(f"[ConvOrch] 🗣️  Utterance still accumulating... (silence: {current_utterance.consecutive_silence_frames * 20:.0f}ms)")
                        continue
                
            except Exception as e:
                logger.error(f"[ConvOrch] ❌ Error in loop iteration {loop_iteration}: {e}", exc_info=True)
                await asyncio.sleep(0.5)
                continue
        
        logger.warning(f"[ConvOrch] ⏹️  Orchestrator stopped for {call_id}")
        
        # Cleanup turn state machine
        from .turn_state_machine import delete_turn_state_machine
        await delete_turn_state_machine(call_id)
        logger.info(f"[ConvOrch] 🧹 Cleaned up turn state machine")
        
    except Exception as e:
        logger.error(f"[ConvOrch] ❌ Fatal error: {e}", exc_info=True)



async def stop_conversation_orchestrator(call_id: str) -> None:
    """
    Stop the conversation orchestrator for a call
    
    Args:
        call_id: Unique call identifier
    """
    logger.info(f"[ConvOrch] 🛑 Stopping conversation orchestrator for {call_id}")
    # The orchestrator task will be cancelled by on_call_end()
