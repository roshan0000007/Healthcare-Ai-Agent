# 📝 Exact Code Changes Applied

## File 1: `src/handlers/conversation_orchestrator.py`

### Change 1: Fixed Silence Timeout Logic (Lines 100-130)

**Location:** Silence detection and counter management

**BEFORE:**
```python
if buffer_frames == 0:
    consecutive_empty_buffers += 1
    
    if last_audio_time is not None:
        time_since_audio = (time.time() - last_audio_time)
        
        if time_since_audio >= silence_timeout_seconds and accumulated_text.strip():
            logger.info(f"[ConvOrch] 🔇 Silence detected...")
            
            transcribed_text = accumulated_text
            confidence = 0.85
            last_audio_time = None
            accumulated_text = ""
            # BUG: goto_llm_phase set but then 'continue' skips it!
            goto_llm_phase = True
        else:
            goto_llm_phase = False
    else:
        goto_llm_phase = False
    
    if not goto_llm_phase:
        if consecutive_empty_buffers % 10 == 0:
            logger.debug(f"[ConvOrch] ⏳ Waiting...")
        continue
```

**AFTER:**
```python
if buffer_frames == 0:
    consecutive_empty_buffers += 1
    
    if last_audio_time is not None:
        time_since_audio = (time.time() - last_audio_time)
        
        if time_since_audio >= silence_timeout_seconds and accumulated_text.strip():
            logger.info(f"[ConvOrch] 🔇 Silence detected for {time_since_audio:.1f}s - responding to accumulated query")
            logger.info(f"[ConvOrch]    Accumulated text: '{accumulated_text}'")
            
            # Jump to LLM processing phase with accumulated text
            transcribed_text = accumulated_text.strip()
            confidence = 0.85
            last_audio_time = None
            accumulated_text = ""
            consecutive_empty_buffers = 0  # 🔧 FIX #1: Reset this!
            
            # Jump to phase 4 (skip normal transcription, use accumulated)
            goto_llm_phase = True
        else:
            goto_llm_phase = False
    else:
        goto_llm_phase = False
    
    if not goto_llm_phase:
        if consecutive_empty_buffers % 10 == 0:
            logger.debug(f"[ConvOrch] ⏳ Waiting for caller audio ({consecutive_empty_buffers * 0.1:.1f}s)")
        continue
```

**Key Changes:**
- Line 116: `consecutive_empty_buffers = 0` - Critical reset!
- Line 110-111: Better logging of accumulated text

---

### Change 2: Clear Audio Buffer After Transcription (Line 150)

**Location:** After calling stt_manager.process_audio()

**BEFORE:**
```python
if not goto_llm_phase:
    logger.info(f"[ConvOrch] 📝 Starting transcription...")
    
    try:
        transcription_result = await asyncio.wait_for(
            stt_manager.process_audio(call_id),
            timeout=10.0
        )
    except asyncio.TimeoutError:
        logger.warning(f"[ConvOrch] ⏱️  Transcription timeout")
        transcription_result = None
    # BUG: Buffer NOT cleared! Audio frames will be re-processed
    
    if not transcription_result:
        logger.warning(f"[ConvOrch] ⚠️  Transcription failed or empty")
        continue
```

**AFTER:**
```python
if not goto_llm_phase:
    logger.info(f"[ConvOrch] 📝 Starting transcription...")
    
    try:
        transcription_result = await asyncio.wait_for(
            stt_manager.process_audio(call_id),
            timeout=10.0
        )
    except asyncio.TimeoutError:
        logger.warning(f"[ConvOrch] ⏱️  Transcription timeout")
        transcription_result = None
    
    # 🔥 FIX #2: Clear the audio buffer after processing to prevent re-processing
    if stt_session.audio_buffer:
        stt_session.audio_buffer.clear()
        logger.debug(f"[ConvOrch] 🧹 Audio buffer cleared after transcription")
    
    if not transcription_result:
        logger.warning(f"[ConvOrch] ⚠️  Transcription failed or empty")
        continue
```

**Key Changes:**
- Lines 159-161: Added buffer clearing with logging
- Prevents duplicate transcriptions from same audio frames

---

### Change 3: Add Turn Count Logging (Line 175)

**Location:** After extracting transcribed text

**BEFORE:**
```python
accumulated_text += " " + transcribed_text if accumulated_text else transcribed_text
logger.info(f"[ConvOrch] ✅ Transcription: '{transcribed_text}'")
logger.info(f"[ConvOrch]    Confidence: {confidence}")
logger.info(f"[ConvOrch]    Language: {language}")
logger.info(f"[ConvOrch]    Accumulated so far: '{accumulated_text.strip()}'")
continue
```

**AFTER:**
```python
accumulated_text += " " + transcribed_text if accumulated_text else transcribed_text
logger.info(f"[ConvOrch] ✅ Transcription: '{transcribed_text}'")
logger.info(f"[ConvOrch]    Confidence: {confidence}")
logger.info(f"[ConvOrch]    Language: {language}")
logger.info(f"[ConvOrch]    Accumulated so far: '{accumulated_text.strip()}'")
logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")  # 🔧 FIX #3
continue
```

**Key Changes:**
- Line 175: Show current turn count at transcription time

---

### Change 4: Improve LLM Response Phase Logging (Lines 210-220)

**Location:** When sending to LLM

**BEFORE:**
```python
# Send to receptionist flow for response generation
logger.info(f"[ConvOrch] 🤖 Sending to LLM for response generation...")

try:
    ai_response = await asyncio.wait_for(
        receptionist.process_customer_response(transcribed_text),
        timeout=15.0
    )
```

**AFTER:**
```python
# Send to receptionist flow for response generation
logger.info(f"[ConvOrch] 🤖 Sending to LLM for response generation...")
logger.info(f"[ConvOrch]    Turn: {receptionist.context.turn_count + 1}")  # 🔧 FIX #4
logger.info(f"[ConvOrch]    Customer input: '{transcribed_text.strip()}'")  # 🔧 FIX #4

try:
    ai_response = await asyncio.wait_for(
        receptionist.process_customer_response(transcribed_text),
        timeout=15.0
    )
```

**Key Changes:**
- Shows turn number and customer input before LLM processing

---

### Change 5: Add Session Persistence Logging (Line 240)

**Location:** After TTS complete, back to listening

**BEFORE:**
```python
logger.info(f"[ConvOrch] 🎤 Ready for next caller response")
logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")

# Loop will resume listening in next iteration
```

**AFTER:**
```python
logger.info(f"[ConvOrch] 🎤 Ready for next caller response")
logger.info(f"[ConvOrch]    Turn count: {receptionist.context.turn_count + 1}")
logger.info(f"[ConvOrch]    Session ID: {call_id} (persistent across all turns)")  # 🔧 FIX #5

# Loop will resume listening in next iteration
```

**Key Changes:**
- Explicitly show session persistence across turns

---

## File 2: `src/voice/receptionist_flow.py`

### Change 1: Enhanced Turn Logging (Lines 160-172)

**Location:** In `process_customer_response()` method

**BEFORE:**
```python
try:
    self.context.turn_count += 1
    logger.info(f"[ReceptionistFlow] Turn {self.context.turn_count}: Customer response")
    logger.debug(f"[ReceptionistFlow] Response: {response_text}")
    
    # Determine context and generate response
    response = await self._generate_contextual_response(response_text)
    
    # Send response (fire-and-forget, non-blocking)
    if response:
        asyncio.create_task(self._synthesize_and_send(response, "contextual"))
    
    return response
```

**AFTER:**
```python
try:
    self.context.turn_count += 1
    logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")  # 🔧 FIX #1
    logger.info(f"[ReceptionistFlow] Session: {self.call_id} (persistent)")  # 🔧 FIX #1
    logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")  # 🔧 FIX #1
    
    # Determine context and generate response
    response = await self._generate_contextual_response(response_text)
    
    logger.info(f"[ReceptionistFlow] 🤖 AI response: {response[:60]}..." if response else "No response")  # 🔧 FIX #2
    logger.info(f"[ReceptionistFlow] 📋 Context state: {self.context.state}")  # 🔧 FIX #2
    if self.context.customer_name:
        logger.info(f"[ReceptionistFlow] 👤 Customer: {self.context.customer_name}")  # 🔧 FIX #2
    if self.context.selected_package:
        logger.info(f"[ReceptionistFlow] 📦 Package: {self.context.selected_package}")  # 🔧 FIX #2
    
    # Send response (fire-and-forget, non-blocking)
    if response:
        asyncio.create_task(self._synthesize_and_send(response, "contextual"))
    
    return response
```

**Key Changes:**
- Lines 164-166: Clear turn separator with session indication
- Lines 171-176: Enhanced context logging showing state and customer info

---

## Summary of All Changes

| File | Lines | Type | Severity |
|------|-------|------|----------|
| conversation_orchestrator.py | 116 | Fix | CRITICAL |
| conversation_orchestrator.py | 159-161 | Fix | CRITICAL |
| conversation_orchestrator.py | 175 | Enhancement | Medium |
| conversation_orchestrator.py | 212-213 | Enhancement | Medium |
| conversation_orchestrator.py | 240 | Enhancement | Medium |
| receptionist_flow.py | 164-176 | Enhancement | Medium |

---

## Testing the Changes

### How to Verify Line 116 is Applied
```python
# Line 116 should read:
consecutive_empty_buffers = 0
# This line MUST be inside the silence timeout IF block
# and AFTER transcribed_text = accumulated_text.strip()
```

### How to Verify Line 159-161 is Applied
```python
# Lines 159-161 should read:
if stt_session.audio_buffer:
    stt_session.audio_buffer.clear()
    logger.debug(f"[ConvOrch] 🧹 Audio buffer cleared after transcription")
# This comes AFTER process_audio() call, BEFORE checking transcription_result
```

### How to Verify receptionist_flow.py is Applied
```python
# Lines 164-166 should read:
logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")
logger.info(f"[ReceptionistFlow] Session: {self.call_id} (persistent)")
logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")
# These should appear AFTER self.context.turn_count += 1
```

---

## Git Commands to Check Changes

```bash
# See all changes
git diff src/handlers/conversation_orchestrator.py
git diff src/voice/receptionist_flow.py

# See specific line
git diff src/handlers/conversation_orchestrator.py | grep -A5 -B5 "🧹 Audio buffer"

# Verify file has correct line count
wc -l src/handlers/conversation_orchestrator.py
# Should be around 260 lines (was ~240 before changes)
```

---

## Rollback if Needed

```bash
# Revert a single file
git checkout src/handlers/conversation_orchestrator.py

# Revert both files
git checkout src/handlers/conversation_orchestrator.py src/voice/receptionist_flow.py

# Then restart services
systemctl restart apollo-healthcare
```

---

## Files Not Changed

The following files were NOT modified and don't need changes:

- `src/stt/stt_manager.py` - Already has proper session handling
- `src/stt/audio_buffer.py` - Already has `.clear()` method
- `src/voice/audio_session.py` - Already has gating logic
- All other files remain unchanged

