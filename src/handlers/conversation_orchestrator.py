"""
🎙️ CONVERSATION ORCHESTRATOR - Main Listening & Response Loop with Guardrails
Orchestrates the continuous audio → transcription → LLM → TTS → audio cycle

Enhanced with:
- Conversation guardrails (phase tracking, response validation)
- RNN speaker isolation (background noise suppression)
- Query clarification (ask for details when needed)
- Response stopping rules (prevent premature/erroneous responses)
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
        logger.info(f"[ConvOrch]    ├─ Language: {language}")
        logger.info(f"[ConvOrch]    ├─ Expected flow: Send greeting → Listen → Transcribe → LLM → Send response")
        logger.info(f"[ConvOrch]    └─ Initializing managers and sessions...")
        
        from ..stt import get_stt_manager
        from ..tts import get_tts_manager
        from ..voice.receptionist_flow import ReceptionistFlow
        from ..voice.audio_session import get_audio_session
        
        stt_manager = get_stt_manager()
        tts_manager = get_tts_manager()
        
        if not stt_manager or not tts_manager:
            logger.error("[ConvOrch] ❌ Required managers not available")
            logger.error(f"[ConvOrch]    ├─ STT Manager: {stt_manager}")
            logger.error(f"[ConvOrch]    └─ TTS Manager: {tts_manager}")
            return
        
        logger.info(f"[ConvOrch] ✅ Managers initialized successfully")
        
        # 🔥 FIX: Create session_data with default patient registration status
        # In a new call, we should default to asking for patient details (safe approach)
        # unless explicitly marked as existing patient
        session_data = {
            'patient_verified': False,  # Default: treat as new patient
            'pending_patient_registration': True,  # Default: ask for details
            'patient_id': None,
            'patient_name': None,
            'patient_phone': None,
            'patient_registration_step': 'collect_name',
        }
        
        # Try to retrieve actual patient lookup results from call session
        try:
            from ..session_manager import get_call_session
            from ..handlers.call_handler import get_cached_ari_caller_number
            from ..services.patient_lookup_service import PatientLookupService
            
            call_session = get_call_session(call_id)
            if call_session:
                # Update with actual patient data if available
                if hasattr(call_session, '_custom_data') and call_session._custom_data:
                    # Custom data was set by call_handler via session_mgr.update_session()
                    custom_data = call_session._custom_data
                    session_data['patient_verified'] = custom_data.get('patient_verified', False)
                    session_data['pending_patient_registration'] = custom_data.get('pending_patient_registration', True)
                    session_data['patient_id'] = custom_data.get('patient_id')
                    session_data['patient_name'] = custom_data.get('patient_name')
                    session_data['patient_phone'] = custom_data.get('patient_phone')
                
                # Also check direct attributes on CallSession
                if call_session.patient_id:
                    session_data['patient_id'] = call_session.patient_id
                if call_session.patient_name:
                    session_data['patient_name'] = call_session.patient_name
                if call_session.patient_phone:
                    session_data['patient_phone'] = call_session.patient_phone
                
                logger.info(f"[ConvOrch] 📋 Patient lookup session data loaded:")
                logger.info(f"[ConvOrch]    ├─ patient_verified: {session_data.get('patient_verified')}")
                logger.info(f"[ConvOrch]    ├─ pending_patient_registration: {session_data.get('pending_patient_registration')}")
                logger.info(f"[ConvOrch]    ├─ patient_id: {session_data.get('patient_id')}")
                logger.info(f"[ConvOrch]    └─ patient_registration_step: {session_data.get('patient_registration_step')}")
            
            # 🔥 FIX: If patient_verified still False, try direct lookup by cached ARI caller number
            # This handles race conditions where session update from call_handler hasn't completed yet
            if not session_data.get('patient_verified') and not session_data.get('patient_phone'):
                logger.info(f"[ConvOrch] 🔍 Patient verification flags not set. Attempting direct lookup...")
                
                ari_caller_number = get_cached_ari_caller_number(call_id)
                if ari_caller_number:
                    logger.info(f"[ConvOrch]    ├─ Found ARI cached caller: {ari_caller_number}")
                    logger.info(f"[ConvOrch]    └─ Performing direct patient lookup...")
                    
                    # Perform direct patient lookup
                    lookup_result = PatientLookupService.lookup_by_phone(
                        caller_number=ari_caller_number,
                        tenant_id=1
                    )
                    
                    if lookup_result.found:
                        logger.info(f"[ConvOrch] ✅ DIRECT LOOKUP: Existing patient found!")
                        logger.info(f"[ConvOrch]    ├─ ID: {lookup_result.patient_id}")
                        logger.info(f"[ConvOrch]    ├─ UHID: {lookup_result.uhid}")
                        logger.info(f"[ConvOrch]    ├─ Name: {lookup_result.name}")
                        logger.info(f"[ConvOrch]    └─ Setting flags: patient_verified=True")
                        
                        # Update session_data with existing patient info
                        session_data['patient_verified'] = True
                        session_data['pending_patient_registration'] = False
                        session_data['patient_id'] = lookup_result.patient_id
                        session_data['patient_name'] = lookup_result.name
                        session_data['patient_phone'] = lookup_result.phone
                        session_data['patient_age'] = lookup_result.age
                        session_data['patient_gender'] = lookup_result.gender
                    else:
                        logger.info(f"[ConvOrch] 🆕 DIRECT LOOKUP: Patient NOT found (new patient)")
                        logger.info(f"[ConvOrch]    └─ Setting flags: patient_verified=False, pending_registration=True")
                        session_data['patient_phone'] = ari_caller_number
                
        except Exception as e:
            logger.debug(f"[ConvOrch] ℹ️  Could not retrieve patient lookup data: {e}")
            logger.debug(f"[ConvOrch]    └─ Using defaults (treat as new patient)")
        
        # Create sessions
        tts_manager.create_session(call_id, language=language)
        
        # 🔥 PART 5 FIX: Initialize noise floor measurement during greeting
        from ..core.noise_floor_meter import get_or_create_noise_floor_meter
        from ..config import KRISP_ENABLED
        
        noise_floor_meter = get_or_create_noise_floor_meter(call_id)
        noise_floor_meter.start_measurement(measurement_duration_ms=2000, krisp_enabled=KRISP_ENABLED)
        
        logger.info(f"[ConvOrch] 📊 Noise floor measurement started during greeting playback")
        
        # 🔥 FIX: Pass session_data with patient lookup results to receptionist
        receptionist = ReceptionistFlow(call_id, language, tenant_id=1, session_data=session_data)
        
        logger.info(f"[ConvOrch] ✅ Receptionist created with patient lookup data:")
        if session_data.get('pending_patient_registration'):
            logger.info(f"[ConvOrch]    └─ 🆕 NEW PATIENT FLOW: Will enforce one-by-one intake")
        elif session_data.get('patient_verified'):
            logger.info(f"[ConvOrch]    └─ ✅ EXISTING PATIENT FLOW: Skip intake, proceed to booking")
        
        # 🔥 CRITICAL FIX: Store receptionist instance in global registry for call_handler to retrieve
        from ..voice.receptionist_flow import _active_conversations
        _active_conversations[call_id] = receptionist
        logger.info(f"[ConvOrch] ✅ Receptionist stored in _active_conversations for retrieval at call end")
        
        logger.info(f"[ConvOrch] ✅ Sessions created for receptionist flow")
        
        # 🔥 FIX: Call start_call() to play opening prompt BEFORE listening loop starts
        logger.info(f"[ConvOrch] 📢 Playing opening prompt based on patient status...")
        opening_prompt = await receptionist.start_call()
        logger.info(f"[ConvOrch] ✅ Opening prompt sent: {opening_prompt[:60]}...")
        
        # 🔥 FIX: If new patient registration, the opening prompt asked for name
        # The listening loop below will capture their response
        logger.info(f"[ConvOrch] 📢 Greeting sent after DTMF selection (CLIENT_GREETING)")
        logger.info(f"[ConvOrch]    ├─ Language: {language}")
        logger.info(f"[ConvOrch]    ├─ Ready to listen for caller response...")
        logger.info(f"[ConvOrch]    └─ Initializing conversation flow...")
        
        # 🔥 CRITICAL FIX: Ensure audio input is unblocked after greeting
        # (ReceptionistFlow._synthesize_and_send should do this, but verify)
        # NO SLEEP — Resume listening immediately after TTS playback
        audio_session = await get_audio_session(call_id)
        if audio_session:
            if audio_session.audio_input_gated:
                logger.warning(f"[ConvOrch] ⚠️ Audio input still GATED! Forcing unblock...")
                await audio_session.unlock_audio_input_atomic()  # Use atomic unlock (FIX #9)
                logger.info(f"[ConvOrch] ✅ Audio input now UNBLOCKED")
            else:
                logger.info(f"[ConvOrch] ✅ Audio input confirmed UNBLOCKED")
        else:
            logger.warning(f"[ConvOrch] ⚠️ No audio session found for {call_id}")
        
        # ========== MAIN CONVERSATION LOOP ==========
        # 🔥 PHASE 2 FIX: Use language-aware VAD config from config.py
        from ..config import SilenceDetectionConfig
        
        turn_number = 0
        MIN_SPEECH_MS = SilenceDetectionConfig.get_min_speech_duration(language)
        SILENCE_TIMEOUT_MS = SilenceDetectionConfig.get_silence_timeout(language)
        MAX_UTTERANCE_MS = SilenceDetectionConfig.get_max_utterance_duration(language)
        
        logger.info(f"[ConvOrch] 🔧 VAD Configuration for {language}:")
        logger.info(f"[ConvOrch]    ├─ Min speech: {MIN_SPEECH_MS}ms")
        logger.info(f"[ConvOrch]    ├─ Silence timeout: {SILENCE_TIMEOUT_MS}ms")
        logger.info(f"[ConvOrch]    └─ Max utterance: {MAX_UTTERANCE_MS}ms")
        
        while True:
            turn_number += 1
            logger.info(f"[ConvOrch] ============ TURN {turn_number} ============")
            logger.info(f"[ConvOrch] 🎤 LISTENING for caller speech...")
            
            # 🔥 PHASE 12 FIX: Reset listening phase flag at start of new listening cycle
            # This ensures TTS can't start until THIS cycle's listening completes
            try:
                from ..session_manager import get_call_session
                session = get_call_session(call_id)
                if session and hasattr(session, 'call_session'):
                    session.call_session.listening_phase_complete = False
                    logger.info(f"[ConvOrch] 🔄 Listening phase RESET - ready to capture new utterance")
            except:
                pass
            
            try:
                # ========== STEP 1: WAIT FOR COMPLETE UTTERANCE ==========
                utterance_audio = await _wait_for_complete_utterance(
                    call_id, stt_manager, 
                    min_speech_ms=MIN_SPEECH_MS,
                    silence_timeout_ms=SILENCE_TIMEOUT_MS,
                    max_utterance_ms=MAX_UTTERANCE_MS
                )
                
                if utterance_audio is None:
                    # 🔥 FIX: "no speech this turn" used to END the conversation loop, so the
                    # booking flow stopped mid-way (caller then heard silence and hung up).
                    # Only stop when the call is really gone; otherwise re-prompt and keep listening.
                    call_alive = (stt_manager.get_session(call_id) is not None
                                  and (await get_audio_session(call_id)) is not None)
                    if not call_alive:
                        logger.info(f"[ConvOrch] Call ended during listening")
                        break
                    
                    silent_turns = getattr(receptionist, '_silent_turns', 0) + 1
                    receptionist._silent_turns = silent_turns
                    MAX_SILENT_TURNS = 3
                    logger.warning(f"[ConvOrch] 🔇 No speech this turn ({silent_turns}/{MAX_SILENT_TURNS}) - re-prompting")
                    
                    if silent_turns >= MAX_SILENT_TURNS:
                        bye = {
                            'hi': "लगता है आपकी आवाज़ नहीं आ रही है। हम आपको जल्द ही वापस कॉल करेंगे। धन्यवाद!",
                            'bn': "মনে হচ্ছে আপনার কথা শোনা যাচ্ছে না। আমরা শীঘ্রই আপনাকে কল করব। ধন্যবাদ!",
                        }.get(receptionist.language,
                              "It seems I can't hear you. Our team will call you back shortly. Thank you!")
                        await receptionist._synthesize_and_send(bye, purpose="farewell")
                        break
                    
                    still_there = {
                        'hi': "क्या आप लाइन पर हैं?",
                        'bn': "আপনি কি লাইনে আছেন?",
                    }.get(receptionist.language, "Are you still there?")
                    pending_q = getattr(receptionist, 'last_asked_question', None)
                    reprompt = f"{still_there} {pending_q}" if pending_q else still_there
                    await receptionist._synthesize_and_send(reprompt, purpose="repeat_prompt")
                    continue
                
                receptionist._silent_turns = 0
                logger.info(f"[ConvOrch] ✅ Utterance captured: {len(utterance_audio)} bytes")
                
                # ========== STEP 2: TRANSCRIBE (ONCE) ==========
                logger.info(f"[ConvOrch] 📝 Transcribing utterance...")
                stt_result_tuple = await _transcribe_utterance(stt_manager, call_id, utterance_audio)
                
                # 🔥 NEW: Unpack result tuple (text, confidence, is_valid)
                if stt_result_tuple:
                    stt_result, stt_confidence, is_valid_transcription = stt_result_tuple
                else:
                    stt_result, stt_confidence, is_valid_transcription = "", 0.0, False
                
                # 🔥 NEW: Check if transcription passed validation
                if not is_valid_transcription:
                    logger.warning(f"[ConvOrch] ⚠️  Transcription validation failed")
                    logger.warning(f"[ConvOrch]    ├─ Text: '{stt_result}'")
                    logger.warning(f"[ConvOrch]    ├─ Confidence: {stt_confidence:.2f}")
                    logger.warning(f"[ConvOrch]    ├─ Audio size: {len(utterance_audio)} bytes")
                    logger.warning(f"[ConvOrch]    └─ Likely causes: Too short (<300ms), low confidence (<0.75), or background noise")
                    
                    # 🔥 FIX: Use language-specific repeat prompt
                    if receptionist.language == 'hi':
                        repeat_text = "मुझे समझ नहीं आया। कृपया थोड़ा जोर से बोलें या दोहराएं?"
                    elif receptionist.language == 'bn':
                        repeat_text = "আমি বুঝতে পারিনি। দয়া করে আরও জোরে বলুন বা পুনরাবৃত্তি করুন?"
                    else:
                        repeat_text = "I didn't catch that. Could you please speak a bit louder or repeat?"
                    
                    await receptionist._synthesize_and_send(
                        repeat_text,
                        purpose="repeat_prompt"
                    )
                    
                    # 🔥 NEW: After repeat prompt, ask the last question again (booking flow)
                    if receptionist and hasattr(receptionist, 'last_asked_question') and receptionist.last_asked_question:
                        logger.info(f"[ConvOrch] 📋 Repeating last booking question after repeat prompt")
                        await receptionist._synthesize_and_send(
                            receptionist.last_asked_question,
                            purpose="booking_question"
                        )
                    
                    continue
                
                # 🔥 ENHANCED: Reject background noise more aggressively
                if not stt_result or not stt_result.strip():
                    logger.warning(f"[ConvOrch] ⚠️  Empty transcription")
                    logger.warning(f"[ConvOrch]    ├─ Audio size: {len(utterance_audio)} bytes")
                    logger.warning(f"[ConvOrch]    ├─ Possible causes: VAD too aggressive, speech too quiet, or no actual speech")
                    logger.warning(f"[ConvOrch]    └─ Asking caller to repeat or speak up...")
                    
                    # 🔥 FIX: Use language-specific repeat prompt
                    if receptionist.language == 'hi':
                        repeat_text = "मुझे समझ नहीं आया। कृपया थोड़ा जोर से बोलें या दोहराएं?"
                    elif receptionist.language == 'bn':
                        repeat_text = "আমি বুঝতে পারিনি। দয়া করে আরও জোরে বলুন বা পুনরাবৃত্তি করুন?"
                    else:
                        repeat_text = "I didn't catch that. Could you please speak a bit louder or repeat?"
                    
                    await receptionist._synthesize_and_send(
                        repeat_text,
                        purpose="repeat_prompt"
                    )
                    
                    # 🔥 NEW: After repeat prompt, ask the last question again (booking flow)
                    if receptionist and hasattr(receptionist, 'last_asked_question') and receptionist.last_asked_question:
                        logger.info(f"[ConvOrch] 📋 Repeating last booking question after repeat prompt")
                        await receptionist._synthesize_and_send(
                            receptionist.last_asked_question,
                            purpose="booking_question"
                        )
                    
                    continue
                
                # 🔥 NEW: Check if transcription is likely background noise/gibberish
                # Common background noise patterns that shouldn't be accepted
                gibberish_patterns = [
                    'uh', 'ah', 'mm', 'hm', 'um', 'erm', 'hmm',  # Filler sounds
                    'hello hello', 'hello hello hello',  # Echo/repetition
                    '[inaudible]', 'inaudible', 'background',  # STT markers
                    '...', '…', '♪', '♫',  # Non-speech markers
                ]
                
                # Check if stt_result is VERY short or just gibberish
                stt_lower = stt_result.lower().strip()
                is_likely_noise = (
                    len(stt_result) <= 2 or  # Single or 2-char sounds like "uh", "ah"
                    stt_lower in gibberish_patterns or
                    any(stt_lower == pattern for pattern in gibberish_patterns) or
                    all(c.lower() in 'aeiouhmn ' for c in stt_result)  # Only vowels/hums
                )
                
                # 🔥 FIX: real short answers ("no", "ok", "ha", "ji", numbers) must not be dropped -
                # they are exactly what the booking confirmation / age / PIN steps expect.
                short_answers = {'no', 'ok', 'ha', 'haa', 'han', 'ji', 'na', 'ya', 'yes', 'hi',
                                 'हाँ', 'हां', 'जी', 'ना', 'না'}
                if stt_lower.strip('.!?, ') in short_answers or any(ch.isdigit() for ch in stt_lower):
                    is_likely_noise = False
                
                if is_likely_noise and stt_confidence < 0.9:
                    logger.warning(f"[ConvOrch] 🚫 REJECTED: Likely background noise/gibberish")
                    logger.warning(f"[ConvOrch]    ├─ Text: '{stt_result}'")
                    logger.warning(f"[ConvOrch]    ├─ Confidence: {stt_confidence:.2f}")
                    logger.warning(f"[ConvOrch]    ├─ Likely gibberish: {is_likely_noise}")
                    logger.warning(f"[ConvOrch]    └─ Asking caller to repeat...")
                    
                    # 🔥 FIX: Use language-specific prompt for background noise
                    if receptionist.language == 'hi':
                        noise_text = "पृष्ठभूमि में शोर है। कृपया स्पष्ट बोलें?"
                    elif receptionist.language == 'bn':
                        noise_text = "পটভূমিতে শব্দ আছে। দয়া করে স্পষ্টভাবে কথা বলুন?"
                    else:
                        noise_text = "I think there's background noise. Can you please speak clearly?"
                    
                    await receptionist._synthesize_and_send(
                        noise_text,
                        purpose="repeat_prompt"
                    )
                    
                    # 🔥 NEW: After repeat prompt, ask the last question again (booking flow)
                    if receptionist and hasattr(receptionist, 'last_asked_question') and receptionist.last_asked_question:
                        logger.info(f"[ConvOrch] 📋 Repeating last booking question after repeat prompt")
                        await receptionist._synthesize_and_send(
                            receptionist.last_asked_question,
                            purpose="booking_question"
                        )
                    
                    continue
                
                logger.info(f"[ConvOrch] ✅ Transcribed: '{stt_result[:100]}' (confidence: {stt_confidence:.2f})")
                
                # 🔥 CRITICAL FIX: Signal that listening phase is COMPLETE before processing LLM
                # This prevents TTS from gating audio while next listening phase is in progress
                from ..session_manager import get_call_session
                try:
                    session = get_call_session(call_id)
                    if session and hasattr(session, 'call_session'):
                        session.call_session.listening_phase_complete = True
                        logger.info(f"[ConvOrch] ✅ LISTENING PHASE MARKED COMPLETE - Safe to gate audio for TTS")
                except:
                    pass
                
                # ========== STEP 2.3: APPLY GUARDRAILS & CLARIFICATION ==========
                logger.info(f"[ConvOrch] 🛡️ Applying conversation guardrails...")
                from .conversation_guardrails import get_conversation_guardrails, ResponseRestriction
                
                guardrails = get_conversation_guardrails(call_id)
                
                # 🔥 NEW: Log final confidence level
                logger.info(f"[ConvOrch] 📊 STT Confidence: {stt_confidence:.2f} (minimum required: 0.75)")
                
                # ========== STEP 2.4: DETECT QUERY QUALIFICATION ==========
                logger.info(f"[ConvOrch] ❓ Analyzing query for clarification needs...")
                
                # Check if query is ambiguous or incomplete
                from .conversation_guardrails import ConversationPhase
                query_analysis = guardrails._analyze_query_context(stt_result)
                
                # 🔥 FIX: During an active booking, short answers ("10 AM", "Roshan", "male",
                # "center") look "ambiguous" to the generic analyser and were answered with a
                # clarification prompt instead of being passed to the booking flow.
                booking_active = getattr(receptionist, 'booking_manager', None) is not None
                if booking_active:
                    logger.info(f"[ConvOrch] 📋 Booking flow active - skipping generic clarification check")
                
                if (not booking_active and query_analysis.requires_clarification
                        and guardrails.clarification_attempts < guardrails.MAX_CLARIFICATION_ATTEMPTS):
                    logger.info(f"[ConvOrch] ❓ Clarification needed: {', '.join(query_analysis.missing_details)}")
                    guardrails.clarification_attempts += 1
                    
                    # Ask for clarification instead of processing with LLM
                    clarification_prompt = query_analysis.suggested_followup or "Could you please provide more details?"
                    logger.info(f"[ConvOrch] 📢 Asking for clarification: '{clarification_prompt}'")
                    
                    await receptionist._synthesize_and_send(
                        clarification_prompt,
                        purpose="clarification"
                    )
                    continue
                elif guardrails.clarification_attempts >= guardrails.MAX_CLARIFICATION_ATTEMPTS:
                    logger.warning(f"[ConvOrch] ⚠️  Max clarification attempts exceeded, proceeding with available info")
                    guardrails.clarification_attempts = 0  # Reset counter
                
                logger.info(f"[ConvOrch] ✅ Query is clear enough to process (ambiguity: {query_analysis.ambiguity_score:.2f})")
                
                # ========== STEP 2.5: CHECK BOOKING LOCK ← NEW FIX ==========
                # 🔥 BOOKING LOCK: Prevent external enquiries from interrupting active booking
                try:
                    from ..session_manager import get_call_session
                    session = get_call_session(call_id)
                    booking_lock = False
                    
                    if session and hasattr(session, 'call_session') and session.call_session:
                        booking_state = getattr(session.call_session, 'booking_state', None)
                        booking_lock = getattr(session.call_session, 'booking_lock', False)
                        
                        logger.info(f"[ConvOrch] 🔒 Booking lock check:")
                        logger.info(f"[ConvOrch]    ├─ booking_lock: {booking_lock}")
                        logger.info(f"[ConvOrch]    ├─ booking_state: {booking_state is not None}")
                        logger.info(f"[ConvOrch]    └─ caller input: '{stt_result[:40]}...'")
                        
                        if booking_lock and booking_state:
                            # 🔥 BOOKING IS ACTIVE - Check if response is booking-related
                            # Extract intent from early patterns to determine if booking-related
                            booking_keywords = ['date', 'time', 'slot', 'mode', 'address', 'home', 'center', 'centre', 'confirm', 'yes', 'no']
                            is_booking_response = any(kw in stt_result.lower() for kw in booking_keywords)
                            
                            if not is_booking_response:
                                # 🔥 NON-BOOKING QUERY DURING BOOKING - BLOCK IT
                                logger.warning(f"[ConvOrch] 🔒 BOOKING LOCK ACTIVE: Blocking external enquiry")
                                logger.warning(f"[ConvOrch]    ├─ Query: '{stt_result}'")
                                logger.warning(f"[ConvOrch]    └─ Reason: Booking in progress, cannot interrupt")
                                
                                # Play booking reminder
                                await receptionist._synthesize_and_send(
                                    "Please complete your current booking first. I will help you with your other questions after the booking is confirmed.",
                                    purpose="booking_reminder"
                                )
                                
                                # Repeat the pending booking question
                                # Get current pending question from booking state
                                pending_question = getattr(booking_state, 'pending_question', 'What information do you need help with?')
                                await receptionist._synthesize_and_send(
                                    pending_question,
                                    purpose="booking_question"
                                )
                                
                                logger.info(f"[ConvOrch] 🔒 Booking lock enforced, looping back to listen")
                                continue  # Resume listening without processing enquiry
                except Exception as lock_check_error:
                    logger.error(f"[ConvOrch] ⚠️  Booking lock check failed: {lock_check_error}")
                    # Continue normally if lock check fails
                
                try:
                    # 🔥 PHASE 4: Try to use UNIFIED INTENT ROUTER (if available)
                    # Fallback to existing routing if module not deployed yet
                    from .. import config as _cfg
                    try:
                        from ..routing.unified_intent_router import UnifiedIntentRouter
                        use_unified_router = True
                    except (ImportError, ModuleNotFoundError):
                        logger.warning(f"[ConvOrch] ⚠️  UnifiedIntentRouter not available, using existing routing")
                        use_unified_router = False
                    
                    from ..session_manager import get_call_session
                    
                    # Get current session for context
                    session = get_call_session(call_id)
                    tenant_id = getattr(session, 'tenant_id', 1) if session else 1
                    
                    # Retrieve conversation history
                    conversation_history = []
                    if session and session.call_session and session.call_session.conversation_history:
                        conversation_history = session.call_session.conversation_history
                    
                    if getattr(receptionist, 'pending_patient_registration', False):
                        # ⚡ Name/age/gender intake is handled by fixed prompts in ReceptionistFlow -
                        # skip the routing LLM call (~2.5s per turn) whose result is not used here
                        logger.info(f"[ConvOrch] ⚡ Patient registration in progress - skipping intent routing")
                        workflow_type = "patient_registration"
                        workflow_config = {"intent": "patient_registration", "confidence": 1.0}
                        system_prompt = None
                    elif not getattr(_cfg, 'UNIFIED_ROUTER_ENABLED', False):
                        # ⚡ The routing decision is only stored in receptionist.routing_context,
                        # which ReceptionistFlow never reads (it detects booking/intent itself).
                        # Skipping this LLM call saves ~2.5-3s per turn.
                        workflow_type = "general_llm_conversation"
                        workflow_config = {"intent": "unknown", "confidence": 0.0}
                        system_prompt = None
                    elif use_unified_router:
                        logger.info(f"[ConvOrch] 🎯 ========== UNIFIED ROUTING DECISION ==========")
                        logger.info(f"[ConvOrch]    Input: '{stt_result[:60]}...'")
                        logger.info(f"[ConvOrch]    Language: {language}, Tenant: {tenant_id}")
                        
                        # Make UNIFIED intent decision (replaces 3 competing systems)
                        unified_decision = await UnifiedIntentRouter.make_decision(
                            caller_input=stt_result,
                            language=language,
                            call_id=call_id,
                            tenant_id=tenant_id,
                            conversation_history=conversation_history or [],
                            vector_db_context=None  # Will retrieve if needed
                        )
                        
                        # 🔥 PHASE 10 FIX: Handle None response from unified_decision
                        if unified_decision is None:
                            logger.warning(f"[ConvOrch] ⚠️  UnifiedIntentRouter returned None, falling back to safe defaults")
                            workflow_type = "general_llm_conversation"
                            workflow_config = {"intent": "unknown", "confidence": 0.0}
                            system_prompt = None
                        else:
                            logger.info(f"[ConvOrch] 📋 UNIFIED DECISION RESULT:")
                            logger.info(f"[ConvOrch]    ├─ Intent: {unified_decision.intent.value}")
                            logger.info(f"[ConvOrch]    ├─ Confidence: {unified_decision.confidence:.2f}")
                            logger.info(f"[ConvOrch]    ├─ Workflow: {unified_decision.workflow_type}")
                            logger.info(f"[ConvOrch]    ├─ Strategy: {unified_decision.response_strategy.value if unified_decision.response_strategy else 'none'}")
                            logger.info(f"[ConvOrch]    └─ Service: {unified_decision.service_category or 'none'}")
                            
                            # Map unified decision to orchestrator workflow
                            workflow_type = unified_decision.workflow_type or "general_llm_conversation"
                            workflow_config = {
                                "intent": unified_decision.intent.value,
                                "confidence": unified_decision.confidence,
                                "service_category": unified_decision.service_category,
                                "strategy": unified_decision.response_strategy.value if unified_decision.response_strategy else None,
                            }
                            
                            # 🔥 PHASE 10 FIX: Check if response_strategy exists before accessing its attributes
                            system_prompt = None
                            if unified_decision.response_strategy and hasattr(unified_decision.response_strategy, 'DIRECT_RESPONSE'):
                                if unified_decision.response_strategy == unified_decision.response_strategy.DIRECT_RESPONSE:
                                    system_prompt = unified_decision.llm_response
                            
                            logger.info(f"[ConvOrch] ✅ Routing mapped to orchestrator:")
                            logger.info(f"[ConvOrch]    ├─ Workflow: {workflow_type}")
                            logger.info(f"[ConvOrch]    ├─ Config keys: {list(workflow_config.keys())}")
                            logger.info(f"[ConvOrch]    └─ Has system prompt override: {system_prompt is not None}")
                    else:
                        # 🔥 FALLBACK: Use existing RoutingDecision if UnifiedIntentRouter not available
                        logger.info(f"[ConvOrch] 🔄 Using existing routing system (fallback)")
                        from ..routing.intent_router import RoutingDecision
                        
                        routing_result = await RoutingDecision.make_decision(
                            customer_input=stt_result,
                            language=language,
                            call_id=call_id,
                            tenant_id=tenant_id,
                            conversation_history=conversation_history or [],
                            vector_db=None
                        )
                        
                        # Safely unpack routing result
                        if routing_result and len(routing_result) >= 3:
                            workflow_type, workflow_config, system_prompt = routing_result
                        else:
                            logger.warning(f"[ConvOrch] ⚠️  Invalid routing result, using defaults")
                            workflow_type, workflow_config, system_prompt = "general_llm_conversation", {}, None
                        
                        # Guard against None values
                        if not workflow_type:
                            workflow_type = "general_llm_conversation"
                        if workflow_config is None:
                            workflow_config = {}
                    
                    # Store routing context in receptionist for LLM to use
                    if hasattr(receptionist, 'routing_context'):
                        receptionist.routing_context = {
                            "workflow_type": workflow_type,
                            "workflow_config": workflow_config,
                            "system_prompt_override": system_prompt,
                        }
                    
                except Exception as routing_error:
                    logger.error(f"[ConvOrch] ❌ Routing failed: {routing_error}", exc_info=True)
                    
                    # Fallback to safe defaults
                    logger.warning(f"[ConvOrch] 🔄 Using safe defaults: general_llm_conversation")
                    workflow_type = "general_llm_conversation"
                    workflow_config = {"intent": "unknown", "confidence": 0.0}
                    system_prompt = None
                    
                    if hasattr(receptionist, 'routing_context'):
                        receptionist.routing_context = {
                            "workflow_type": workflow_type,
                            "workflow_config": workflow_config,
                        }
                
                # ========== STEP 3: GENERATE LLM RESPONSE ==========
                logger.info(f"[ConvOrch] 🤖 Processing through LLM...")
                booking_was_active = getattr(receptionist, 'booking_manager', None) is not None
                ai_response = await receptionist.process_customer_response(stt_result)
                
                if not ai_response:
                    ai_response = "I'm having trouble. Can you try again?"
                
                logger.info(f"[ConvOrch] ✅ LLM Response: '{ai_response[:100]}'")
                
                # 🔥 FIX: Booking flow already spoke its reply (question / confirmation). Running the
                # generic guardrails afterwards could play an extra "repeat"/"clarify" prompt on top,
                # interrupting the booking. Skip them while booking is (or just was) in progress.
                if booking_was_active or getattr(receptionist, 'booking_manager', None) is not None:
                    logger.info(f"[ConvOrch] 📋 Booking turn handled by booking flow - guardrail post-check skipped")
                    continue
                
                # ========== STEP 3.5: VALIDATE RESPONSE WITH GUARDRAILS ==========
                logger.info(f"[ConvOrch] 🛡️ Validating LLM response with guardrails...")
                
                # 🔥 FIX: Skip qualification guardrails for natural conversation queries (non-booking)
                # Determine if this is a booking query or natural conversation
                is_booking_query = "booking_manager" in str(type(receptionist).__dict__) or \
                                  hasattr(receptionist, 'booking_manager') and receptionist.booking_manager is not None
                
                skip_qual_check = not is_booking_query
                logger.info(f"[ConvOrch]    ├─ Is booking query: {is_booking_query}")
                logger.info(f"[ConvOrch]    └─ Skip qualification checks: {skip_qual_check}")
                
                guardrail_decision = guardrails.check_response_allowed(
                    caller_input=stt_result,
                    llm_response=ai_response,
                    stt_confidence=stt_confidence if 'stt_confidence' in locals() else 1.0,
                    skip_qualification_check=skip_qual_check
                )
                
                logger.info(f"[ConvOrch] 📋 Guardrail Decision:")
                logger.info(f"[ConvOrch]    ├─ Phase: {guardrail_decision.phase.value}")
                logger.info(f"[ConvOrch]    ├─ Restriction: {guardrail_decision.restriction.value}")
                logger.info(f"[ConvOrch]    ├─ Action: {guardrail_decision.action}")
                logger.info(f"[ConvOrch]    └─ Reason: {guardrail_decision.reason}")
                
                # Handle guardrail decisions
                if guardrail_decision.restriction == ResponseRestriction.BLOCK:
                    logger.warning(f"[ConvOrch] ❌ Response BLOCKED: {guardrail_decision.reason}")
                    await receptionist._synthesize_and_send(
                        "I apologize, I cannot process that request. Please try again.",
                        purpose="blocked_response"
                    )
                    continue
                
                elif guardrail_decision.restriction == ResponseRestriction.REPEAT:
                    logger.info(f"[ConvOrch] 🔄 Asking caller to repeat: {guardrail_decision.reason}")
                    
                    # 🔥 FIX: Use language-specific repeat prompt
                    if receptionist.language == 'hi':
                        repeat_text = "मुझे समझ नहीं आया। कृपया दोहराएं?"
                    elif receptionist.language == 'bn':
                        repeat_text = "আমি বুঝতে পারিনি। দয়া করে পুনরাবৃত্তি করুন?"
                    else:
                        repeat_text = "I didn't understand that. Could you please repeat?"
                    
                    await receptionist._synthesize_and_send(
                        repeat_text,
                        purpose="repeat_prompt"
                    )
                    
                    # 🔥 NEW: After repeat prompt, ask the last question again (booking flow)
                    if receptionist and hasattr(receptionist, 'last_asked_question') and receptionist.last_asked_question:
                        logger.info(f"[ConvOrch] 📋 Repeating last booking question after repeat prompt")
                        await receptionist._synthesize_and_send(
                            receptionist.last_asked_question,
                            purpose="booking_question"
                        )
                    
                    continue
                
                elif guardrail_decision.restriction == ResponseRestriction.REROUTE:
                    logger.warning(f"[ConvOrch] 🔀 Reroute request (not implemented): {guardrail_decision.reason}")
                    # 🔥 PHASE 11 FIX: Don't break out of loop or transfer call
                    # Instead, continue conversation and ask clarifying question
                    followup = guardrail_decision.details.get('suggested_followup', 
                                                            "Could you provide more details?")
                    await receptionist._synthesize_and_send(
                        followup,
                        purpose="clarification"
                    )
                    continue
                
                elif guardrail_decision.restriction == ResponseRestriction.CLARIFY:
                    logger.info(f"[ConvOrch] ❓ Requesting clarification: {guardrail_decision.reason}")
                    followup = guardrail_decision.details.get('suggested_followup', 
                                                            "Could you provide more details?")
                    await receptionist._synthesize_and_send(
                        followup,
                        purpose="clarification"
                    )
                    continue
                
                # Response allowed - normal flow
                logger.info(f"[ConvOrch] ✅ Response validated and allowed")
                
                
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
                                      silence_timeout_ms: int = 800, max_utterance_ms: int = 15000) -> bytes:
    """
    Wait for complete caller utterance using robust silence detection
    
    🔥 KEY LOGIC:
    1. Accumulate audio frames as they arrive
    2. Track "last frame time" - when was the most recent frame received
    3. Only return when BOTH conditions met:
       - We have enough speech (min 300ms)
       - We've had 800ms of SILENCE (no new frames) since last audio (reduced from 1200ms)
    4. Max 15s fallback for safety
    
    🔥 PHASE 14 FIX: Post-capture VAD validation
    - After capturing audio, check if it contains actual voice activity
    - Reject pure noise/silence to prevent unnecessary STT calls
    - Only return utterance if VAD confidence > 0.5
    
    🔥 FIX #6: Safety checks for stale/cached audio:
    - Verify buffer is empty at start of listening
    - Log buffer state transitions
    - Ensure complete clearing after each utterance
    
    🔥 OPTIMIZATION: Reduced silence timeout from 1200ms to 800ms for faster response restart
    This allows listening to resume within 2 seconds instead of 7-8 seconds.
    
    This prevents cutting off on brief network pauses within a sentence.
    """
    try:
        stt_session = stt_manager.get_session(call_id)
        if not stt_session:
            logger.error(f"[ConvOrch] ❌ No STT session for {call_id}")
            return None
        
        if not stt_session.audio_buffer:
            logger.error(f"[ConvOrch] ❌ No audio buffer for {call_id}")
            return None
        
        # 🔥 FIX #6: Verify buffer is clean before starting to listen
        initial_frame_count = stt_session.audio_buffer.get_frame_count()
        if initial_frame_count > 0:
            logger.warning(f"[ConvOrch] ⚠️ Audio buffer not empty at start of listening!")
            logger.warning(f"[ConvOrch]    ├─ Frame count: {initial_frame_count}")
            logger.warning(f"[ConvOrch]    ├─ Stale audio detected - clearing buffer...")
            stt_session.audio_buffer.clear()
            logger.warning(f"[ConvOrch]    └─ ✅ Buffer cleared, proceeding with fresh listening")
        else:
            logger.debug(f"[ConvOrch] ✅ Audio buffer clean at start (frame_count=0)")
        
        utterance_start = time.time()
        last_frame_time = None  # When did we last receive a frame
        last_frame_count = 0  # What was the last frame count
        
        logger.info(f"[ConvOrch] 🎤 Waiting for utterance:")
        logger.info(f"[ConvOrch]    ├─ Min speech: {min_speech_ms}ms")
        logger.info(f"[ConvOrch]    ├─ Silence timeout: {silence_timeout_ms}ms (between words/sentences)")
        logger.info(f"[ConvOrch]    ├─ Max duration: {max_utterance_ms}ms (safety fallback)")
        logger.info(f"[ConvOrch]    ├─ Pre-roll buffer: 300ms (to preserve speech start)")
        logger.info(f"[ConvOrch]    ├─ Post-VAD validation: Reject if VAD confidence < 0.5 (noise/silence)")
        logger.info(f"[ConvOrch]    └─ Strategy: VAD-driven silence detection + voice activity validation")
        
        # 🔥 FIX: Energy-based end-of-utterance detection.
        # RTP queues a frame every 20ms (speech AND silence), so "no new frames" never
        # means silence. The old check only fired because the buffer capped at 100
        # frames (2s), which cut callers off mid-sentence and sent only the tail to STT.
        # Now: classify each new 20ms frame as voiced/unvoiced by RMS against an
        # adaptive noise floor, and end the utterance after `silence_timeout_ms` of
        # unvoiced frames following at least `min_speech_ms` of voiced frames.
        import numpy as np
        from itertools import islice
        
        PRE_ROLL_FRAMES = 15          # 300ms @ 20ms frames kept before speech onset
        MIN_VOICE_RMS = 0.007         # absolute floor for voiced frame (phone speech can be ~0.01)
        NOISE_FLOOR_MULT = 2.5        # voiced if rms > noise_floor * mult
        noise_floor = 0.003
        last_voiced_abs = None        # absolute index of most recent voiced frame
        voiced_ms = 0.0
        trailing_silence_ms = 0.0
        speech_start_abs = None       # absolute frame index of first voiced frame
        processed_abs = 0             # absolute frames already analysed
        silence_duration_ms = 0.0
        speech_onset_time = time.time()
        
        while True:
            await asyncio.sleep(0.1)  # Poll every 100ms
            
            buf = stt_session.audio_buffer
            elapsed_since_start = (time.time() - utterance_start) * 1000
            
            # Safety: buffer cleared externally (e.g. gater) -> restart analysis state
            if processed_abs > buf.frame_counter:
                processed_abs = 0
                speech_start_abs = None
                last_voiced_abs = None
                voiced_ms = 0.0
                trailing_silence_ms = 0.0
            
            total_abs = buf.frame_counter              # frames added since last clear
            new_count = total_abs - processed_abs
            if new_count > 0:
                frames_now = buf.frames
                start = max(0, len(frames_now) - new_count)
                for f in islice(frames_now, start, None):
                    pcm = np.frombuffer(f.audio_data, dtype=np.int16)
                    if pcm.size == 0:
                        continue
                    rms = float(np.sqrt(np.mean((pcm.astype(np.float32) / 32768.0) ** 2)))
                    frame_ms = (len(f.audio_data) * 1000) / (8000 * 2)
                    threshold = max(MIN_VOICE_RMS, noise_floor * NOISE_FLOOR_MULT)
                    if rms > threshold:
                        if speech_start_abs is None:
                            speech_start_abs = processed_abs
                            speech_onset_time = time.time()
                            logger.info(f"[ConvOrch] 🗣️ Speech onset detected (rms={rms:.4f}, threshold={threshold:.4f})")
                        voiced_ms += frame_ms
                        trailing_silence_ms = 0.0
                        last_frame_time = time.time()
                        last_voiced_abs = processed_abs
                    else:
                        # Track background level only from unvoiced frames
                        noise_floor = 0.95 * noise_floor + 0.05 * rms
                        if speech_start_abs is not None:
                            trailing_silence_ms += frame_ms
                    processed_abs += 1
                processed_abs = total_abs  # stay in sync even if oldest frames were dropped
                last_frame_count = buf.get_frame_count()
            
            silence_duration_ms = trailing_silence_ms
            
            # Call hung up / STT session closed → stop waiting immediately
            if stt_manager.get_session(call_id) is None:
                logger.info(f"[ConvOrch] 📴 STT session closed while listening - stopping")
                return None
            
            # 🔥 FIX: speech length = span from onset to last voiced frame (not only frames
            # above threshold). Quiet syllables between loud ones no longer make a real
            # word look like a "blip" that gets discarded.
            speech_span_ms = ((last_voiced_abs - speech_start_abs + 1) * 20.0
                              if speech_start_abs is not None and last_voiced_abs is not None else 0.0)
            effective_speech_ms = max(voiced_ms, speech_span_ms)
            
            # No speech yet: drop leading silence so buffer only keeps pre-roll
            if speech_start_abs is None:
                if elapsed_since_start >= max_utterance_ms:
                    logger.warning(f"[ConvOrch] ⚠️ No speech detected during {max_utterance_ms}ms")
                    buf.clear()
                    return None
                continue
            
            # Not enough voiced audio yet - keep listening
            # Short answers ("yes", "center", "ten") need ~150ms+ of speech span
            min_required_ms = min(min_speech_ms, 160)
            if effective_speech_ms < min_required_ms:
                # Short blip (cough/click) followed by long silence -> reset onset
                if trailing_silence_ms >= silence_timeout_ms:
                    logger.info(f"[ConvOrch] 🔇 Ignoring short blip ({effective_speech_ms:.0f}ms speech)")
                    speech_start_abs = None
                    last_voiced_abs = None
                    voiced_ms = 0.0
                    trailing_silence_ms = 0.0
                if speech_start_abs is None or (time.time() - speech_onset_time) * 1000 < max_utterance_ms:
                    continue
            
            end_of_utterance = trailing_silence_ms >= silence_timeout_ms
            # Max duration counts from speech onset, so a caller who pauses before speaking isn't cut off
            hard_timeout = (time.time() - speech_onset_time) * 1000 >= max_utterance_ms
            
            if end_of_utterance or hard_timeout:
                if hard_timeout and not end_of_utterance:
                    logger.warning(f"[ConvOrch] ⚠️ Max utterance duration reached ({max_utterance_ms}ms) - using captured speech")
                
                # 🔥 END OF UTTERANCE DETECTED: take frames from pre-roll before onset to now
                frames_list = list(buf.frames)
                first_abs_in_buffer = buf.frame_counter - len(frames_list)
                start_idx = max(0, speech_start_abs - PRE_ROLL_FRAMES - first_abs_in_buffer)
                audio = b''.join(f.audio_data for f in frames_list[start_idx:])
                
                logger.info(f"[ConvOrch] 🗣️ Speech segment: voiced={voiced_ms:.0f}ms, "
                            f"trailing_silence={trailing_silence_ms:.0f}ms, noise_floor={noise_floor:.4f}, "
                            f"frames={len(frames_list) - start_idx}")
                
                # 🔥 DEBUG HOOK: Dump buffer to WAV for verification
                import os
                if os.getenv('DEBUG_DUMP_STT_WAV') == '1':
                    wav_path = stt_session.audio_buffer.dump_to_wav(call_id, sample_rate=8000)
                    if wav_path:
                        logger.info(f"[ConvOrch] 🔍 DEBUG: Audio buffer dumped for analysis")
                
                # 🔥 ENHANCED: Detailed buffer state logging with correct calculations
                frame_count = len(frames_list) - start_idx
                last_frame_count = frame_count
                duration_ms = (len(audio) * 1000) / (8000 * 1 * 2)  # duration of audio actually sent to STT
                
                logger.info(f"[ConvOrch] 📊 Audio buffer state - UTTERANCE CAPTURED:")
                logger.info(f"[ConvOrch]    ├─ Total frames: {frame_count}")
                logger.info(f"[ConvOrch]    ├─ Audio size: {len(audio)} bytes")
                logger.info(f"[ConvOrch]    ├─ Duration (calculated): {duration_ms:.0f}ms @ 8kHz")
                logger.info(f"[ConvOrch]    ├─ Expected duration: {(len(audio) * 1000) / (8000 * 1 * 2):.0f}ms @ 8kHz")
                logger.info(f"[ConvOrch]    ├─ Speech threshold: {min_speech_ms}ms")
                logger.info(f"[ConvOrch]    ├─ Silence detected: {silence_duration_ms:.0f}ms (threshold: {silence_timeout_ms}ms)")
                logger.info(f"[ConvOrch]    └─ Frames extracted: {last_frame_count}")
                
                # 🔥 PHASE 14 FIX: Validate that audio contains actual voice activity BEFORE returning
                # This prevents sending pure noise/silence to STT, which causes false empty transcriptions
                from ..stt.stt_detection_engine import CallerVoiceIsolator
                
                # Analyze audio for voice activity patterns
                vad_confidence = CallerVoiceIsolator.detect_vad_confidence(
                    transcript="",  # No transcript yet, analyzing raw audio only
                    language=stt_session.language,
                    audio_data=audio,
                    sample_rate=8000
                )
                
                logger.info(f"[ConvOrch] 🔊 Voice Activity Analysis:")
                logger.info(f"[ConvOrch]    ├─ VAD confidence: {vad_confidence:.2f}")
                logger.info(f"[ConvOrch]    ├─ Audio duration: {duration_ms:.0f}ms")
                logger.info(f"[ConvOrch]    └─ Frame count: {last_frame_count}")
                
                # 🔥 FIX: VAD-ONLY GATE (Faster processing, no RMS check)
                # RMS baseline is unreliable (calculated during TTS with low volume)
                # Use VAD confidence only - more reliable for speech detection
                # This speeds up name capture from ~25s to ~3s
                
                logger.info(f"[NoiseFloor] 🎙️ Voice Activity Gate (VAD-only):")
                logger.info(f"[NoiseFloor]    ├─ VAD confidence: {vad_confidence:.2f}")
                logger.info(f"[NoiseFloor]    ├─ Threshold: 0.30 (minimum for utterance)")
                
                # Use VAD threshold from config
                from ..config import SilenceDetectionConfig
                MIN_VAD_FOR_ACCEPTANCE = SilenceDetectionConfig.MIN_VAD_CONFIDENCE_FOR_UTTERANCE.get(stt_session.language, 0.30)
                
                if vad_confidence < MIN_VAD_FOR_ACCEPTANCE:
                    logger.warning(f"[ConvOrch] 🔇 Insufficient voice activity!")
                    logger.warning(f"[ConvOrch]    ├─ VAD: {vad_confidence:.2f} < {MIN_VAD_FOR_ACCEPTANCE} (threshold)")
                    logger.warning(f"[ConvOrch]    ├─ Audio size: {len(audio)} bytes")
                    logger.warning(f"[ConvOrch]    └─ Discarding and resuming listening")
                    
                    # Clear buffer and resume listening
                    stt_session.audio_buffer.clear()
                    
                    # Reset state to restart listening for actual speech
                    last_frame_time = None
                    last_frame_count = 0
                    utterance_start = time.time()
                    processed_abs = 0
                    speech_start_abs = None
                    last_voiced_abs = None
                    voiced_ms = 0.0
                    trailing_silence_ms = 0.0
                    
                    logger.info(f"[ConvOrch] 🔄 Resuming listening for actual speaker audio...")
                    continue  # Resume listening loop
                
                logger.info(f"[NoiseFloor]    └─ ✅ Decision: ACCEPT (VAD >= {MIN_VAD_FOR_ACCEPTANCE})")
                
                logger.info(f"[ConvOrch] ✅ Voice activity confirmed (VAD: {vad_confidence:.2f})")
                
                # Clear buffer for next utterance
                stt_session.audio_buffer.clear()
                
                # Verify buffer was cleared
                post_clear_frame_count = stt_session.audio_buffer.get_frame_count()
                if post_clear_frame_count > 0:
                    logger.error(f"[ConvOrch] ❌ Buffer clear failed! Frame count after clear: {post_clear_frame_count}")
                    logger.error(f"[ConvOrch]    This may cause stale audio in next utterance!")
                else:
                    logger.debug(f"[ConvOrch] ✅ Buffer cleared successfully (frame_count=0)")
                
                logger.info(f"[ConvOrch] ✅ UTTERANCE CAPTURED:")
                logger.info(f"[ConvOrch]    ├─ Total duration: {duration_ms:.0f}ms")
                logger.info(f"[ConvOrch]    ├─ Silence detected: {silence_duration_ms:.0f}ms (threshold: {silence_timeout_ms}ms)")
                logger.info(f"[ConvOrch]    ├─ Audio size: {len(audio)} bytes")
                logger.info(f"[ConvOrch]    └─ Frame count: {last_frame_count}")
                
                # 🔥 PART 6 FIX: Quality gate - reject utterances < 300ms (minimum speech threshold)
                MIN_UTTERANCE_DURATION_MS = 300
                if duration_ms < MIN_UTTERANCE_DURATION_MS:
                    logger.warning(f"[ConvOrch] ⏱️ Utterance TOO SHORT - quality gate REJECTED")
                    logger.warning(f"[ConvOrch]    ├─ Duration: {duration_ms:.0f}ms (minimum: {MIN_UTTERANCE_DURATION_MS}ms)")
                    logger.warning(f"[ConvOrch]    ├─ Audio size: {len(audio)} bytes")
                    logger.warning(f"[ConvOrch]    ├─ Frame count: {last_frame_count}")
                    logger.warning(f"[ConvOrch]    └─ Likely noise/click/unvoiced sound, discarding and resuming listening")
                    
                    # Clear buffer and resume listening
                    stt_session.audio_buffer.clear()
                    
                    # Reset state to restart listening
                    last_frame_time = None
                    last_frame_count = 0
                    utterance_start = time.time()
                    processed_abs = 0
                    speech_start_abs = None
                    last_voiced_abs = None
                    voiced_ms = 0.0
                    trailing_silence_ms = 0.0
                    
                    logger.info(f"[ConvOrch] 🔄 Resuming listening for longer utterances...")
                    continue  # Resume listening loop
                
                # 🔥 PART 3 FIX: Log segmentation details
                logger.info(f"[VAD] 📊 Utterance segmentation:")
                logger.info(f"[VAD]    ├─ Speech duration: {duration_ms:.0f}ms (min: {min_speech_ms}ms)")
                logger.info(f"[VAD]    ├─ Silence duration: {silence_duration_ms:.0f}ms (timeout: {silence_timeout_ms}ms)")
                logger.info(f"[VAD]    ├─ Total frames: {last_frame_count}")
                logger.info(f"[VAD]    ├─ Audio bytes: {len(audio)}")
                logger.info(f"[VAD]    ├─ Sample rate: 8000Hz (from RTP)")
                logger.info(f"[VAD]    ├─ Frame lifecycle: Captured {frame_count} frames from RTP stream")
                logger.info(f"[VAD]    └─ Verification: {len(audio)} bytes @ 8000Hz = {(len(audio) * 1000) / (8000 * 1 * 2):.0f}ms")
                
                return audio
            
            # Hard timeout safety fallback
            if elapsed_since_start >= max_utterance_ms:
                logger.warning(f"[ConvOrch] ⚠️ Max utterance duration reached ({max_utterance_ms}ms)")
                audio = stt_session.audio_buffer.get_buffer_data()
                stt_session.audio_buffer.clear()
                
                if audio:
                    logger.info(f"[ConvOrch] 📦 Returned {len(audio)} bytes from hard timeout")
                    return audio
                else:
                    logger.warning(f"[ConvOrch] ⚠️ No audio received during {max_utterance_ms}ms window")
                    return None
    
    except Exception as e:
        logger.error(f"[ConvOrch] Error waiting for utterance: {e}", exc_info=True)
        return None


async def _transcribe_utterance(stt_manager, call_id: str, audio_data: bytes) -> tuple:
    """
    Transcribe complete utterance - called ONCE per utterance
    
    Returns:
        tuple: (text: str, confidence: float, is_valid: bool)
        - text: Transcribed text
        - confidence: STT confidence (0.0-1.0)
        - is_valid: Whether transcription passed all validation checks
    """
    try:
        from ..stt.audio_buffer import AudioBuffer
        
        # Calculate audio duration (8kHz, 16-bit PCM = 2 bytes per sample)
        sample_rate = 8000
        audio_duration_ms = (len(audio_data) / 2) / (sample_rate / 1000)
        logger.info(f"[ConvOrch] 📊 Audio duration: {audio_duration_ms:.0f}ms, size: {len(audio_data)} bytes")
        
        # 🔥 NEW: Reject very short audio (likely background noise, not actual speech)
        # Background noise is typically <300ms, actual speech is usually >500ms
        MIN_SPEECH_DURATION_MS = 300
        if audio_duration_ms < MIN_SPEECH_DURATION_MS:
            logger.warning(f"[ConvOrch] ❌ Audio too short ({audio_duration_ms:.0f}ms < {MIN_SPEECH_DURATION_MS}ms), rejecting as noise")
            return "", 0.0, False
        
        # Create buffer with complete audio (no sample_rate param needed)
        buffer = AudioBuffer(buffer_size=max(32000, len(audio_data) + 1000))
        buffer.add_frame(audio_data)
        
        logger.info(f"[ConvOrch] 📊 STT buffer prepared: {len(audio_data)} bytes")
        
        # 🔥 FIX: Get session language and set STT processor to correct language
        session = stt_manager.get_session(call_id)
        if session:
            original_language = stt_manager.processor.config.language
            stt_manager.processor.config.language = session.language
            logger.info(f"[ConvOrch] 📢 STT language set to: {session.language} (call: {call_id})")
        
        # Process with timeout
        result = await asyncio.wait_for(
            stt_manager.processor.process_buffer(buffer),
            timeout=10.0
        )
        
        # Restore original language
        if session:
            stt_manager.processor.config.language = original_language
        
        if result and result.text and result.confidence > 0.1:
            logger.info(f"[ConvOrch] ✅ STT result: '{result.text}' (conf: {result.confidence:.2f})")
            
            # 🔥 FIX #5: Apply caller voice isolation checks
            from ..stt.stt_detection_engine import CallerVoiceIsolator
            
            # Get language from session for VAD analysis
            lang = session.language if session else "en"
            
            # Get audio data for VAD analysis
            vad_confidence = CallerVoiceIsolator.detect_vad_confidence(
                transcript=result.text,
                language=lang,
                audio_data=audio_data,  # Pass raw audio for spectral analysis
                sample_rate=8000  # RTP audio is 8kHz
            )
            
            # Validate using caller voice isolation
            filtered_text, is_valid_caller_voice, rejection_reason = CallerVoiceIsolator.filter_caller_voice_only(
                transcript=result.text,
                transcription_confidence=result.confidence,
                vad_confidence=vad_confidence,
                is_listening_state=True,  # Always in listening state during caller speech
                source="caller"  # Audio comes from RTP receive (caller channel)
            )
            
            if not is_valid_caller_voice:
                logger.warning(f"[ConvOrch] 🚫 Caller voice isolation rejected: {rejection_reason}")
                return result.text, result.confidence, False
            
            logger.info(f"[ConvOrch] ✅ Caller voice isolation passed: VAD={vad_confidence:.2f}")
            
            # 🔥 NEW: Auto-detect language from transcribed text on first utterance
            if session and not session.language_locked and not session.preferred_language:
                from ..services.language_detection_service import LanguageDetectionService
                lang_detection = LanguageDetectionService.detect_from_text(result.text)
                final_lang = LanguageDetectionService.update_language_preference(
                    session,
                    lang_detection.language,
                    lang_detection.confidence
                )
                logger.info(f"[ConvOrch] 🌍 Language auto-detected: {final_lang} (confidence: {lang_detection.confidence:.2f})")
            
            # 🔥 NEW: Return full result with confidence for validation
            return result.text, result.confidence, True
        elif result and result.text:
            logger.warning(f"[ConvOrch] ⚠️ Low confidence: '{result.text}' (conf: {result.confidence:.2f})")
            # 🔥 FIX: If confidence is below 0.75 (75%), reject as likely background noise
            MIN_CONFIDENCE = 0.75
            if result.confidence < MIN_CONFIDENCE:
                logger.warning(f"[ConvOrch] ❌ Confidence too low ({result.confidence:.2f} < {MIN_CONFIDENCE}), rejecting as background noise")
                return result.text, result.confidence, False
            return result.text, result.confidence, True  # Return with confidence for validation
        
        logger.warning(f"[ConvOrch] ⚠️ No transcription result")
        return "", 0.0, False
    
    except asyncio.TimeoutError:
        logger.warning("[ConvOrch] STT timeout (>10s)")
        return "", 0.0, False
    except Exception as e:
        logger.error(f"[ConvOrch] Transcription error: {e}", exc_info=True)
        return "", 0.0, False


async def stop_conversation_orchestrator(call_id: str) -> None:
    """
    Stop the conversation orchestrator for a call
    
    Args:
        call_id: Unique call identifier
    """
    logger.info(f"[ConvOrch] 🛑 Stopping conversation orchestrator for {call_id}")
    # The orchestrator task will be cancelled by on_call_end()
