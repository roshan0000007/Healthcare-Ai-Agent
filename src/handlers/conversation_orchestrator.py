"""
🎙️ CONVERSATION ORCHESTRATOR - Main Listening & Response Loop
Orchestrates the continuous audio → transcription → LLM → TTS → audio cycle

This is the MISSING PIECE that enables end-to-end calling!
"""

import asyncio
import logging
import time
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


async def start_conversation_orchestrator(call_id: str, language: str = "en") -> None:
    """
    🔥 START THE LISTENING LOOP - Main orchestrator for a call
    
    This runs as a background task from on_call_start() and coordinates:
    1. Wait for audio frames to be buffered
    2. Transcribe buffered audio
    3. Send to LLM for response
    4. Convert response to speech
    5. Send audio to caller
    6. Resume listening for next response
    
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
        
        # Get managers
        stt_manager = get_stt_manager()
        tts_manager = get_tts_manager()
        
        if not stt_manager:
            logger.error("[ConvOrch] ❌ STT manager not available")
            return
        
        if not tts_manager:
            logger.error("[ConvOrch] ❌ TTS manager not available")
            return
        
        # 🔥 CREATE TTS SESSION FOR THIS CALL (CRITICAL FIX)
        # This was missing - orchestrator tried to use TTS without creating session first
        tts_session = tts_manager.create_session(call_id, language=language)
        logger.info(f"[ConvOrch] ✅ TTS session created for {call_id}")
        
        # Create receptionist flow for this call
        receptionist = ReceptionistFlow(call_id, language)
        logger.info(f"[ConvOrch] ✅ ReceptionistFlow created for {call_id}")
        
        # Start conversation with opening greeting + prompt
        greeting = await receptionist.start_conversation()
        logger.info(f"[ConvOrch] 📢 Opening greeting sent: '{greeting[:50]}...'")
        
        # ========== MAIN LISTENING LOOP ==========
        # This loop runs continuously during the call
        loop_iteration = 0
        consecutive_empty_buffers = 0
        max_empty_iterations = 100  # 10 seconds at 100ms per iteration
        
        last_audio_time = None  # Track when we last got audio
        silence_timeout_seconds = 2.5  # Respond after 2.5 seconds of silence
        accumulated_text = ""  # Accumulate transcriptions within a silence window
        
        while True:
            loop_iteration += 1
            try:
                # ========== PHASE 1: CHECK FOR BUFFERED AUDIO ==========
                # Wait a bit for frames to arrive and accumulate
                await asyncio.sleep(0.1)  # 100ms check interval
                
                # Get the STT session for this call
                stt_session = stt_manager.get_session(call_id)
                if not stt_session:
                    logger.warning(f"[ConvOrch] ⚠️  STT session not found for {call_id}")
                    break
                
                # Check if audio buffer has frames
                if not stt_session.audio_buffer:
                    logger.debug(f"[ConvOrch] ⚠️  No audio buffer for {call_id}")
                    continue
                
                buffer_frames = stt_session.audio_buffer.get_frame_count()
                
                if buffer_frames == 0:
                    # No audio this iteration
                    consecutive_empty_buffers += 1
                    
                    # 🔥 SILENCE TIMEOUT: Respond after 2.5 seconds of no audio
                    if last_audio_time is not None:
                        time_since_audio = (time.time() - last_audio_time)
                        
                        if time_since_audio >= silence_timeout_seconds and accumulated_text.strip():
                            logger.info(f"[ConvOrch] 🔇 Silence detected for {time_since_audio:.1f}s - responding to accumulated query")
                            logger.info(f"[ConvOrch]    Accumulated text: '{accumulated_text}'")
                            
                            # Jump to LLM processing phase with accumulated text
                            transcribed_text = accumulated_text.strip()
                            confidence = 0.85  # Reasonable confidence for accumulated speech
                            last_audio_time = None
                            accumulated_text = ""
                            consecutive_empty_buffers = 0
                            
                            # Jump to phase 4 (skip normal transcription, use accumulated)
                            goto_llm_phase = True
                        else:
                            goto_llm_phase = False
                    else:
                        goto_llm_phase = False
                    
                    if not goto_llm_phase:
                        if consecutive_empty_buffers % 10 == 0:  # Log every 1 second
                            logger.debug(f"[ConvOrch] ⏳ Waiting for caller audio ({consecutive_empty_buffers * 0.1:.1f}s)")
                        continue
                
                else:
                    # Audio detected!
                    goto_llm_phase = False
                    consecutive_empty_buffers = 0
                    last_audio_time = time.time()  # Track when we last heard audio
                    
                    # buffer_size is a property, not a method
                    buffer_size_bytes = getattr(stt_session.audio_buffer, 'buffer_size', buffer_frames * 160)
                    if callable(buffer_size_bytes):
                        buffer_size_bytes = buffer_frames * 160
                    
                    logger.info(f"[ConvOrch] 🎤 Audio detected: {buffer_frames} frames (~{buffer_size_bytes} bytes)")
                
                # ========== PHASE 2: TRANSCRIBE BUFFERED AUDIO ==========
                if not goto_llm_phase:
                    # Trigger transcription with timeout
                    logger.info(f"[ConvOrch] 📝 Starting transcription...")
                    
                    try:
                        transcription_result = await asyncio.wait_for(
                            stt_manager.process_audio(call_id),
                            timeout=10.0  # 10-second timeout for transcription
                        )
                    except asyncio.TimeoutError:
                        logger.warning(f"[ConvOrch] ⏱️  Transcription timeout")
                        transcription_result = None
                    
                    # 🔥 CRITICAL: Clear the audio buffer after processing to prevent re-processing
                    if stt_session.audio_buffer:
                        stt_session.audio_buffer.clear()
                        logger.debug(f"[ConvOrch] 🧹 Audio buffer cleared after transcription")
                    
                    if not transcription_result:
                        logger.warning(f"[ConvOrch] ⚠️  Transcription failed or empty")
                        continue
                    
                    # ========== PHASE 3: EXTRACT TRANSCRIBED TEXT ==========
                    transcribed_text = transcription_result.text
                    confidence = transcription_result.confidence
                    
                    if not transcribed_text or not transcribed_text.strip():
                        logger.debug(f"[ConvOrch] ⚠️  Empty transcription text")
                        accumulated_text += " " + transcribed_text  # Still accumulate
                        continue
                    
                    # Accumulate text in case more arrives before silence timeout
                    accumulated_text += " " + transcribed_text if accumulated_text else transcribed_text
                    logger.info(f"[ConvOrch] ✅ Transcription: '{transcribed_text}'")
                    logger.info(f"[ConvOrch]    Confidence: {confidence}")
                    logger.info(f"[ConvOrch]    Language: {language}")
                    logger.info(f"[ConvOrch]    Accumulated so far: '{accumulated_text.strip()}'")
                    logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")
                    continue  # Wait for more audio or silence timeout
                
                # ========== PHASE 4: PAUSE LISTENING & GENERATE LLM RESPONSE ==========
                # Only proceed if we have meaningful text
                if not transcribed_text or not transcribed_text.strip():
                    logger.warning(f"[ConvOrch] ⚠️  Skipping LLM - no valid transcribed text")
                    accumulated_text = ""
                    last_audio_time = None
                    continue
                
                # 🔇 CRITICAL: GATE AUDIO INPUT BEFORE LLM PROCESSING
                # This prevents caller voice from being captured while AI is generating response
                logger.info(f"[ConvOrch] 🔇 GATING AUDIO INPUT (pausing listening)...")
                
                audio_session = await get_audio_session(call_id)
                if audio_session:
                    if not audio_session.audio_input_gated:
                        audio_session.gate_audio_input()
                        logger.info(f"[ConvOrch]    ✅ Audio input GATED - no caller voice will be accepted during LLM processing")
                    else:
                        logger.debug(f"[ConvOrch]    Audio input already gated")
                else:
                    logger.warning(f"[ConvOrch]    ⚠️ Audio session not found for gating")
                
                # Reset accumulated text after using it
                accumulated_text = ""
                last_audio_time = None
                consecutive_empty_buffers = 0
                
                # Send to receptionist flow for response generation
                logger.info(f"[ConvOrch] 🤖 Sending to LLM for response generation...")
                logger.info(f"[ConvOrch]    Turn: {receptionist.context.turn_count + 1}")
                logger.info(f"[ConvOrch]    Customer input: '{transcribed_text.strip()}'")
                
                try:
                    ai_response = await asyncio.wait_for(
                        receptionist.process_customer_response(transcribed_text),
                        timeout=15.0  # 15-second timeout for LLM
                    )
                except asyncio.TimeoutError:
                    logger.warning(f"[ConvOrch] ⏱️  LLM response timeout")
                    ai_response = "I'm having trouble processing that. Can you repeat?"
                
                if not ai_response:
                    ai_response = "I didn't quite understand. Can you please repeat?"
                
                logger.info(f"[ConvOrch] ✅ LLM Response: '{ai_response[:60]}...'")
                logger.info(f"[ConvOrch]    Audio input still GATED (listening paused)")
                logger.info(f"[ConvOrch]    Sending to caller...")
                
                # ========== PHASE 5: SEND RESPONSE TO CALLER ==========
                # _synthesize_and_send() in receptionist_flow handles:
                # - TTS synthesis (or uses pre-cached)
                # - Audio transmission
                # - Listening pause management (additional gating if needed)
                # - Listening resume after TTS complete
                
                await receptionist._synthesize_and_send(ai_response, purpose="response")
                logger.info(f"[ConvOrch] 🎵 TTS synthesis and playback completed")
                logger.info(f"[ConvOrch]    Audio input will be UNGATED after TTS completes")
                
                # ========== PHASE 6: BACK TO LISTENING ==========
                logger.info(f"[ConvOrch] 🎤 Ready for next caller response")
                logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")
                logger.info(f"[ConvOrch]    Session ID: {call_id} (persistent across all turns)")
                
                # Loop will resume listening in next iteration
                
            except Exception as e:
                logger.error(f"[ConvOrch] ❌ Error in conversation loop iteration {loop_iteration}: {e}", exc_info=True)
                await asyncio.sleep(0.5)  # Brief pause before retry
                continue
        
        logger.warning(f"[ConvOrch] ⏹️  Conversation orchestrator stopped for {call_id}")
        
    except Exception as e:
        logger.error(f"[ConvOrch] ❌ Fatal error in orchestrator: {e}", exc_info=True)


async def stop_conversation_orchestrator(call_id: str) -> None:
    """
    Stop the conversation orchestrator for a call
    
    Args:
        call_id: Unique call identifier
    """
    logger.info(f"[ConvOrch] 🛑 Stopping conversation orchestrator for {call_id}")
    # The orchestrator task will be cancelled by on_call_end()
