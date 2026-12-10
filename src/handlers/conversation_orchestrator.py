"""
🎙️ CONVERSATION ORCHESTRATOR - Main Listening & Response Loop
Orchestrates the continuous audio → transcription → LLM → TTS → audio cycle

This is the MISSING PIECE that enables end-to-end calling!
"""

import asyncio
import logging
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
        from ..voice.receptionist_flow import ReceptionistFlow
        from ..voice.audio_session import get_audio_session
        
        # Get managers
        stt_manager = get_stt_manager()
        if not stt_manager:
            logger.error("[ConvOrch] ❌ STT manager not available")
            return
        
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
                    consecutive_empty_buffers += 1
                    if consecutive_empty_buffers % 10 == 0:  # Log every 1 second
                        logger.debug(f"[ConvOrch] ⏳ Waiting for caller audio ({consecutive_empty_buffers * 0.1:.1f}s)")
                    
                    # Timeout after 10 seconds of silence
                    if consecutive_empty_buffers >= max_empty_iterations:
                        logger.warning(f"[ConvOrch] ⏱️  No audio received for 10 seconds - possible dead silence")
                        # Don't break, keep waiting (caller may still be there)
                        consecutive_empty_buffers = 0  # Reset counter
                    continue
                
                # Audio detected!
                consecutive_empty_buffers = 0
                # buffer_size is a property, not a method
                buffer_size_bytes = getattr(stt_session.audio_buffer, 'buffer_size', buffer_frames * 160)
                if callable(buffer_size_bytes):
                    buffer_size_bytes = buffer_frames * 160
                
                logger.info(f"[ConvOrch] 🎤 Audio detected: {buffer_frames} frames (~{buffer_size_bytes} bytes)")
                
                # ========== PHASE 2: TRANSCRIBE BUFFERED AUDIO ==========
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
                
                if not transcription_result:
                    logger.warning(f"[ConvOrch] ⚠️  Transcription failed or empty")
                    continue
                
                # ========== PHASE 3: EXTRACT TRANSCRIBED TEXT ==========
                transcribed_text = transcription_result.text
                confidence = transcription_result.confidence
                
                if not transcribed_text or not transcribed_text.strip():
                    logger.debug(f"[ConvOrch] ⚠️  Empty transcription text")
                    continue
                
                logger.info(f"[ConvOrch] ✅ Transcription: '{transcribed_text}'")
                logger.info(f"[ConvOrch]    Confidence: {confidence:.2f}")
                logger.info(f"[ConvOrch]    Language: {transcription_result.language}")
                
                # ========== PHASE 4: PAUSE LISTENING & GENERATE LLM RESPONSE ==========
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
                
                # Send to receptionist flow for response generation
                logger.info(f"[ConvOrch] 🤖 Sending to LLM for response generation...")
                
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
                
                logger.info(f"[ConvOrch] 🎵 TTS synthesis and playback triggered (async)")
                logger.info(f"[ConvOrch]    Audio input will be UNGATED after TTS completes")
                
                # Note: receptionist_flow._synthesize_and_send handles resuming listening
                # via unlock_audio_input() after TTS and natural pause
                
                # ========== PHASE 6: BACK TO LISTENING ==========
                logger.info(f"[ConvOrch] 🎤 Ready for next caller response")
                logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")
                
                # Loop will resume listening in next iteration
                
            except Exception as e:
                logger.error(f"[ConvOrch] ❌ Error in conversation loop iteration {loop_iteration}: {e}", exc_info=True)
                await asyncio.sleep(0.5)  # Brief pause before retry
                continue
                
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
