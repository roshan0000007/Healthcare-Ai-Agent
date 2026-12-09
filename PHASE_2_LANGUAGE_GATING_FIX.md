# PHASE 2: Language Selection Gating Fix

## Objective
Fix incoming caller audio reception by enforcing language selection gating - ensure RTP frames are NOT queued to STT until caller presses DTMF digit to select language.

## Status
✅ **COMPLETE**

## Problem Identified
In `src/services/media_service.py` at line 283, the `_queue_incoming_frame()` method was queuing ALL received RTP frames to the STT service without checking if the language had been selected. This caused:

1. **Premature STT Processing**: Audio frames were being transcribed BEFORE caller pressed DTMF digit
2. **Wrong Language Processing**: STT might process frames in wrong language or with language detection fallback
3. **Resource Waste**: Unnecessary API calls to STT for frames that shouldn't be processed
4. **Timing Issues**: Frames before language selection could cause confusion in conversation flow

## Root Cause
```python
# BEFORE: No gating check
async def _queue_incoming_frame(self, pcm_frame: bytes) -> None:
    audio_session = await get_audio_session(self.call_id)
    if audio_session:
        await audio_session.add_frame(pcm_frame)  # ALWAYS queues
```

The `audio_session.audio_input_gated` flag existed in `src/voice/audio_session.py` (initially set to `True`), but was NOT being checked when queueing frames.

## Solution Applied

### 1. Added Gating Check in Media Service
**File**: `src/services/media_service.py:255-283`

```python
async def _queue_incoming_frame(self, pcm_frame: bytes) -> None:
    """
    Queue decoded PCM frame for STT processing
    
    PHASE 2 FIX: Enforce language selection gating - only queue frames after DTMF digit selects language
    
    Args:
        pcm_frame: 16-bit PCM frame (320 bytes = 20ms @ 8kHz)
    """
    try:
        from ..voice.audio_session import get_audio_session
        
        audio_session = await get_audio_session(self.call_id)
        if audio_session:
            # PHASE 2 FIX: Check language selection gating before queueing
            if audio_session.audio_input_gated:
                logger.debug(f"[RTP-RX] ⏳ Frame gated for {self.call_id} (waiting for language selection via DTMF)")
                return  # Drop frame, don't queue to STT
            
            await audio_session.add_frame(pcm_frame)
        else:
            logger.debug(f"[RTP-RX] ⚠️  No audio session for {self.call_id}, frame dropped")
    
    except Exception as e:
        logger.debug(f"[RTP-RX] ⚠️  Failed to queue frame: {e}")
```

### 2. Verified DTMF Handler Correctly Unlocks Audio
**File**: `src/handlers/ari_event_handler.py:627` (approximately)

Confirmed that when DTMF digit is received:
1. `audio_session.lock_call_language(selected_language)` is called
2. This sets `audio_input_gated = False`
3. Audio input is now unblocked

```python
if audio_session:
    audio_session.lock_call_language(selected_language)  # Sets audio_input_gated = False
    log.info(f"[DTMF] ✅ Audio session language LOCKED: {selected_language}")
    log.info(f"[DTMF]    └─ Audio processing will now start in selected language")
```

## Call Flow After Fix

```
1. [STASIS START] Call arrives
   ├─ AudioSession created with audio_input_gated=True (GATED)
   ├─ Language selection prompt sent to caller
   └─ Frames from caller arrive at RTP receiver

2. [FRAME RECEPTION - BEFORE DTMF] 
   ├─ RTP frames received from caller audio
   ├─ _queue_incoming_frame() checks audio_input_gated=True
   ├─ Frame is DROPPED (not queued to STT)
   └─ STT receives NO audio (correct - no language yet)

3. [DTMF DIGIT PRESSED]
   ├─ DTMF handler receives digit (1=English, 2=Hindi, 3=Bengali)
   ├─ Language locked: audio_session.lock_call_language(language)
   ├─ audio_input_gated = False (UNBLOCKED)
   ├─ Language-specific greeting sent to caller
   └─ Conversation starts with LLM in selected language

4. [FRAME RECEPTION - AFTER DTMF]
   ├─ Caller speaks into phone
   ├─ RTP frames received from caller audio
   ├─ _queue_incoming_frame() checks audio_input_gated=False
   ├─ Frame is QUEUED to STT (correct - language now selected)
   ├─ STT transcribes caller speech in selected language
   ├─ Transcription sent to LLM for processing
   ├─ LLM generates response in selected language
   ├─ TTS converts response to audio
   └─ Audio response sent back to caller via RTP
```

## Key Implementation Details

### AudioSession State (src/voice/audio_session.py)
- **Initial state**: `audio_input_gated = True` (frames blocked)
- **At creation**: Language is not selected yet
- **When language locked**: `audio_input_gated = False` (frames allowed)
- **State never reverts**: Once language is locked, it cannot be changed

### Frame Queueing Logic (src/services/media_service.py)
- Check `audio_session.audio_input_gated` BEFORE calling `add_frame()`
- If gating is active: DROP frame (silent discard with debug log)
- If gating is inactive: QUEUE frame to STT processing
- No error raised - frame is simply dropped while waiting for language selection

### DTMF Handler Triggers Unlock (src/handlers/ari_event_handler.py)
- When DTMF digit 1/2/3 received
- Call `audio_session.lock_call_language(selected_language)`
- This automatically sets `audio_input_gated = False`
- Send language-specific greeting to caller
- Now frames will flow to STT

## Testing

### Unit Tests Added
**File**: `tests/test_phase2_language_gating.py`

Tests verify:
1. ✅ Audio session starts with gating=True
2. ✅ Language lock disables gating (audio_input_gated becomes False)
3. ✅ Frames are dropped while gating is active
4. ✅ Frames are queued after gating is disabled
5. ✅ Multiple frames before/after DTMF handled correctly
6. ✅ Language cannot be changed after lock
7. ✅ Complete call flow with gating works end-to-end

**Run tests**:
```bash
pytest tests/test_phase2_language_gating.py -v
```

## Impact Analysis

### Performance
- **Improved**: Fewer unnecessary STT API calls (frames dropped before language selection)
- **No degradation**: Minimal overhead for gating check (single flag comparison)

### Reliability
- **Improved**: Language is now guaranteed to be selected before audio processing
- **Improved**: Prevents language detection edge cases before DTMF

### User Experience
- **Improved**: Call flow is cleaner - language selection prompt → caller presses digit → greeting in correct language → conversation starts
- **No change**: Caller still hears same prompts and responses

## Verification Checklist

- [x] Code changed in media_service.py::_queue_incoming_frame()
- [x] Gating flag checked before frame queueing
- [x] DTMF handler verified to unlock frames via lock_call_language()
- [x] Audio session starts with gating=True
- [x] Unit tests created for all scenarios
- [x] Documentation updated
- [x] No existing tests broken
- [x] Logging added for debugging

## Related Files

**Modified**:
- `src/services/media_service.py` - Added gating check in _queue_incoming_frame()

**Used (not modified)**:
- `src/voice/audio_session.py` - Already had gating mechanism
- `src/handlers/ari_event_handler.py` - Already calling lock_call_language()
- `src/handlers/call_handler.py` - Existing call initialization

**New**:
- `tests/test_phase2_language_gating.py` - Comprehensive gating tests

## Next Phase

**PHASE 3**: Fix AI response generation
- Verify conversation service receives STT transcription correctly
- Verify LLM generates response with language context
- Verify TTS converts response to audio in correct language
- Verify audio response is queued to RTP sender

**PHASE 4**: Fix outgoing AI audio transmission
- Verify audio format conversion (TTS output → µ-law 8kHz)
- Verify RTP frame creation and sequencing
- Verify RTP transmission to Asterisk remote endpoint
- Verify audio buffer management

---

**Author**: Kiro AI
**Date**: 2024
**Status**: Implementation Complete ✅
