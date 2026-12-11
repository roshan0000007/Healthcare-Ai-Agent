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
    🔥 MAIN CONVERSATION LOOP - Proper end-to-end flow
    
    Fixed to:
    1. Wait for COMPLETE utterances (VAD + silence detection)
    2. Only call STT ONCE per utterance (not every 100ms)
    3. Process through LLM → TTS → RTP playback
    4. Repeat listening cycle
    
    Args:
        call_id: Unique call identifier
        language: Conversation language ('en', 'hi', 'bn')
    """
    try:
        logger.info(f"[ConvOrch] 🎙️ Starting conversation orchestrator for {call_id}")
        
        from ..stt import get_stt_manager
        from ..tts import get_tts_manager
        from ..voice.receptionist_flow import ReceptionistFlow
        from ..voice.audio_session import get_audio_session
        
        stt_manager = get_stt_manager()
        tts_manager = get_tts_manager()
        
        if not stt_manager or not tts_manager:
            logger.error("[ConvOrch] ❌ Required managers not available")
            return
        
        # Create sessions
        tts_manager.create_session(call_id, language=language)
        receptionist = ReceptionistFlow(call_id, language)
        
        # 🔥 FIX: Greeting was ALREADY played in ARI handler!
        # Don't play it again - just verify audio is unblocked and start listening
        logger.info(f"[ConvOrch] ✅ Greeting already played by ARI handler")
        
        # 🔥 CRITICAL FIX: Ensure audio input is unblocked after greeting
        # (ReceptionistFlow._synthesize_and_send should do this, but verify)
        await asyncio.sleep(0.2)  # Small delay to ensure greeting TTS completed
        audio_session = await get_audio_session(call_id)
        if audio_session:
            if audio_session.audio_input_gated:
                logger.warning(f"[ConvOrch] ⚠️ Audio input still GATED! Forcing unblock...")
                audio_session.unlock_audio_input()
                logger.info(f"[ConvOrch] ✅ Audio input now UNBLOCKED")
            else:
                logger.info(f"[ConvOrch] ✅ Audio input confirmed UNBLOCKED")
        else:
            logger.warning(f"[ConvOrch] ⚠️ No audio session found for {call_id}")
        
        # ========== MAIN CONVERSATION LOOP ==========
        turn_number = 0
        MIN_SPEECH_MS = 200           # Minimum 200ms of speech (more lenient)
        SILENCE_TIMEOUT_MS = 500      # 500ms silence = end utterance (FAST!)
        MAX_UTTERANCE_MS = 15000      # 15 second max (not 30)
        
        while True:
            turn_number += 1
            logger.info(f"[ConvOrch] ============ TURN {turn_number} ============")
            logger.info(f"[ConvOrch] 🎤 LISTENING for caller speech...")
            
            try:
                # ========== STEP 1: WAIT FOR COMPLETE UTTERANCE ==========
                utterance_audio = await _wait_for_complete_utterance(
                    call_id, stt_manager, 
                    min_speech_ms=MIN_SPEECH_MS,
                    silence_timeout_ms=SILENCE_TIMEOUT_MS,
                    max_utterance_ms=MAX_UTTERANCE_MS
                )
                
                if utterance_audio is None:
                    logger.info(f"[ConvOrch] Call ended or timeout during listening")
                    break
                
                logger.info(f"[ConvOrch] ✅ Utterance captured: {len(utterance_audio)} bytes")
                
                # ========== STEP 2: TRANSCRIBE (ONCE) ==========
                logger.info(f"[ConvOrch] 📝 Transcribing utterance...")
                stt_result = await _transcribe_utterance(stt_manager, call_id, utterance_audio)
                
                if not stt_result or not stt_result.strip():
                    logger.warning(f"[ConvOrch] ⚠️  Empty transcription, asking to repeat")
                    await receptionist._synthesize_and_send(
                        "I didn't hear anything. Could you please speak again?",
                        purpose="repeat_prompt"
                    )
                    continue
                
                logger.info(f"[ConvOrch] ✅ Transcribed: '{stt_result[:100]}'")
                
                # ========== STEP 3: GENERATE LLM RESPONSE ==========
                logger.info(f"[ConvOrch] 🤖 Processing through LLM...")
                ai_response = await receptionist.process_customer_response(stt_result)
                
                if not ai_response:
                    ai_response = "I'm having trouble. Can you try again?"
                
                logger.info(f"[ConvOrch] ✅ LLM Response: '{ai_response[:100]}'")
                
                # 🔥 CRITICAL FIX: Don't play response here!
                # process_customer_response() already calls _synthesize_and_send()
                # (line 226 in receptionist_flow.py with purpose="contextual")
                # Playing here too causes DUPLICATE TTS calls and aiohttp session errors
                
                # logger.info(f"[ConvOrch] 🎵 Playing response...")
                # await receptionist._synthesize_and_send(ai_response, purpose="response")
                # logger.info(f"[ConvOrch] ✅ Playback complete")
                
                logger.info(f"[ConvOrch] ✅ Response handled by ReceptionistFlow")
                
                # Loop continues to next turn
                
            except Exception as e:
                logger.error(f"[ConvOrch] Error in turn {turn_number}: {e}", exc_info=True)
                await asyncio.sleep(0.5)
                continue
        
        logger.info(f"[ConvOrch] Call ended")
        
    except Exception as e:
        logger.error(f"[ConvOrch] Fatal error: {e}", exc_info=True)


async def _wait_for_complete_utterance(call_id: str, stt_manager, min_speech_ms: int = 300, 
                                      silence_timeout_ms: int = 800, max_utterance_ms: int = 30000) -> bytes:
    """Wait for complete caller utterance using VAD + silence detection"""
    try:
        stt_session = stt_manager.get_session(call_id)
        if not stt_session:
            logger.error(f"[ConvOrch] ❌ No STT session for {call_id}")
            return None
        
        if not stt_session.audio_buffer:
            logger.error(f"[ConvOrch] ❌ No audio buffer for {call_id}")
            return None
        
        utterance_start = time.time()
        first_audio_time = None
        last_frame_time = None  # 🔥 TRACK WHEN LAST FRAME ACTUALLY ARRIVED
        poll_count = 0
        last_frame_count = 0
        
        logger.info(f"[ConvOrch] 🎤 Waiting for utterance (min={min_speech_ms}ms, silence={silence_timeout_ms}ms, max={max_utterance_ms}ms)")
        
        while (time.time() - utterance_start) * 1000 < max_utterance_ms:
            await asyncio.sleep(0.1)  # Check every 100ms (more responsive)
            poll_count += 1
            
            frame_count = stt_session.audio_buffer.get_frame_count()
            duration_ms = stt_session.audio_buffer.get_total_duration_ms(sample_rate=8000)
            
            # Debug log on frame change or every 10 polls
            if frame_count != last_frame_count or poll_count % 10 == 0:
                elapsed_ms = (time.time() - utterance_start) * 1000
                logger.debug(f"[ConvOrch] Poll {poll_count} ({elapsed_ms:.0f}ms): frames={frame_count}, duration={duration_ms:.0f}ms")
                last_frame_count = frame_count
            
            if frame_count > 0:
                # Audio detected
                if first_audio_time is None:
                    logger.info(f"[ConvOrch] ✅ Audio detected! ({frame_count} frames, {duration_ms:.0f}ms)")
                    first_audio_time = time.time()
                
                # 🔥 UPDATE: Mark when we see frames, but only if frame_count increased
                # This tracks "last time we saw NEW frames"
                if frame_count > last_frame_count:
                    last_frame_time = time.time()  # New frames arrived!
                    logger.info(f"[ConvOrch] 📈 Frame update: {last_frame_count} → {frame_count} frames")
                
                # Once we have enough speech accumulated (200ms+), start listening for silence
                if duration_ms >= min_speech_ms and last_frame_time:
                    # We have minimum speech, now check for silence timeout
                    silence_duration = (time.time() - last_frame_time) * 1000
                    
                    # 🔥 CRITICAL FIX: Detect caller interrupting bot response
                    # If frame_count rapidly increases after silence, that's caller speaking over bot
                    if frame_count > 100 and silence_duration < 100:
                        # Lots of frames with minimal silence = likely caller interrupting bot
                        audio = stt_session.audio_buffer.get_buffer_data()
                        stt_session.audio_buffer.clear()
                        logger.info(f"[ConvOrch] 🛑 Caller INTERRUPTING bot response! ({frame_count} frames, {silence_duration:.0f}ms silence)")
                        logger.info(f"[ConvOrch]    ✅ Processing caller interruption ({duration_ms:.0f}ms captured)")
                        return audio
                    
                    if silence_duration >= silence_timeout_ms:
                        # End of utterance detected
                        audio = stt_session.audio_buffer.get_buffer_data()
                        stt_session.audio_buffer.clear()
                        logger.info(f"[ConvOrch] ✅ Utterance complete: {duration_ms:.0f}ms speech + {silence_duration:.0f}ms silence, {len(audio)} bytes")
                        return audio
                    elif duration_ms >= 15000:
                        # Long speech (15s+) - return even without silence to avoid delays
                        audio = stt_session.audio_buffer.get_buffer_data()
                        stt_session.audio_buffer.clear()
                        logger.info(f"[ConvOrch] ✅ Long speech detected: {duration_ms:.0f}ms (returning without silence), {len(audio)} bytes")
                        return audio
            else:
                # No frames available right now - but that might be normal
                # Only process silence if we've seen frames before
                if last_frame_time and duration_ms > 0:
                    silence_duration = (time.time() - last_frame_time) * 1000
                    
                    # If we have minimum speech AND silence_timeout triggered
                    if duration_ms >= min_speech_ms and silence_duration >= silence_timeout_ms:
                        # End of utterance detected
                        audio = stt_session.audio_buffer.get_buffer_data()
                        stt_session.audio_buffer.clear()
                        logger.info(f"[ConvOrch] ✅ Utterance complete: {duration_ms:.0f}ms speech + {silence_duration:.0f}ms silence, {len(audio)} bytes")
                        return audio
        
        # Max duration reached
        logger.warning(f"[ConvOrch] ⚠️  Max utterance duration reached (30s)")
        logger.info(f"[ConvOrch] 📊 Final state: {frame_count} frames, {duration_ms:.0f}ms duration")
        audio = stt_session.audio_buffer.get_buffer_data()
        stt_session.audio_buffer.clear()
        if audio:
            logger.info(f"[ConvOrch] 📦 Returning {len(audio)} bytes from timeout")
            return audio
        else:
            logger.warning(f"[ConvOrch] ⚠️  No audio received during entire 30s listening window - caller may be silent")
            return None
    
    except Exception as e:
        logger.error(f"[ConvOrch] Error waiting for utterance: {e}", exc_info=True)
        return None


async def _transcribe_utterance(stt_manager, call_id: str, audio_data: bytes) -> str:
    """Transcribe complete utterance - called ONCE per utterance"""
    try:
        from ..stt.audio_buffer import AudioBuffer
        
        # Create buffer with complete audio (no sample_rate param needed)
        buffer = AudioBuffer(buffer_size=max(32000, len(audio_data) + 1000))
        buffer.add_frame(audio_data)
        
        logger.info(f"[ConvOrch] 📊 STT buffer prepared: {len(audio_data)} bytes")
        
        # Process with timeout
        result = await asyncio.wait_for(
            stt_manager.processor.process_buffer(buffer),
            timeout=10.0
        )
        
        if result and result.text and result.confidence > 0.1:
            logger.info(f"[ConvOrch] ✅ STT result: '{result.text}' (conf: {result.confidence:.2f})")
            return result.text
        elif result and result.text:
            logger.warning(f"[ConvOrch] ⚠️ Low confidence: '{result.text}' (conf: {result.confidence:.2f})")
            return result.text  # Return anyway - better than empty
        
        logger.warning(f"[ConvOrch] ⚠️ No transcription result")
        return None
    
    except asyncio.TimeoutError:
        logger.warning("[ConvOrch] STT timeout (>10s)")
        return None
    except Exception as e:
        logger.error(f"[ConvOrch] Transcription error: {e}", exc_info=True)
        return None


async def stop_conversation_orchestrator(call_id: str) -> None:
    """
    Stop the conversation orchestrator for a call
    
    Args:
        call_id: Unique call identifier
    """
    logger.info(f"[ConvOrch] 🛑 Stopping conversation orchestrator for {call_id}")
    # The orchestrator task will be cancelled by on_call_end()
