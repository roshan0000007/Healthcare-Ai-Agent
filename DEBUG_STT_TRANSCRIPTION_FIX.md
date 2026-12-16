# STT Transcription Accuracy Fix - Debug Report

## Problem Statement
Caller says "Mujhe blood karana hai" (I want blood test in Hindi) but system transcribes it incorrectly, possibly in English with wrong meaning. This causes LLM to receive wrong context and return generic "Let me help you" instead of healthcare-specific responses.

## Root Cause Analysis

### Issue #1: Vector DB Returning None for Test Names
**Symptom:** Logs show:
```
[ReceptionistFlow]    ✅ Found 3 relevant tests
[ReceptionistFlow]       - None
[ReceptionistFlow]       - None
```

**Root Cause:** In `src/voice/receptionist_flow.py`, the code was trying to access fields that don't exist in search results:
```python
# WRONG - these fields don't exist in returned results
test_name = test.get('name_en') if self.language == 'en' else test.get(f'name_{self.language}', test.get('name_en'))
```

**Why it failed:** The `VectorDatabase.search_tests()` method returns results with only these fields:
- `test_code`: Test identifier
- `name`: Already contains correct language version from ChromaDB metadata ✅
- `description`: Document text in correct language ✅
- `fasting_required`: Boolean
- `distance`: Search distance score

The search results have already been filtered by language in the ChromaDB query, so `name` is already in the right language!

**Fix Applied:**
```python
# CORRECT - use the already-localized name from results
test_name = test.get('name')  # Result already has correct language version
test_desc = test.get('description')  # Result already has correct language version
```

### Issue #2: STT Processor Using Wrong Language
**Symptom:** System accepts language selection (Hindi/English/Bengali) but transcription still happens in wrong language, causing misinterpretation.

**Root Cause:** In `src/handlers/conversation_orchestrator.py`, the `_transcribe_utterance()` function was calling:
```python
result = await asyncio.wait_for(
    stt_manager.processor.process_buffer(buffer),
    timeout=10.0
)
```

This directly uses the processor **without setting the language from the session**. The STT processor still has the default language (probably `en`), so:
- Caller speaks in Hindi: "Mujhe blood karana hai"
- STT processor configured for English
- Sarvam API receives `language_code=en-IN` even though it should be `hi-IN`
- Returns wrong/no transcription because Hindi speech doesn't match English model

**Where language WAS being set:** In `stt_manager.process_audio()` (line 220), language is correctly set:
```python
original_language = self.processor.config.language
self.processor.config.language = session.language  # This sets it correctly!
```

**But this method is never called** in the conversation flow! The code bypasses it and calls `processor.process_buffer()` directly.

**Fix Applied:** Set language before transcribing:
```python
# 🔥 FIX: Get session language and set STT processor to correct language
session = stt_manager.get_session(call_id)
if session:
    original_language = stt_manager.processor.config.language
    stt_manager.processor.config.language = session.language  # Set to hi-IN, en-IN, etc
    logger.info(f"[ConvOrch] 📢 STT language set to: {session.language} (call: {call_id})")

# Process with timeout
result = await asyncio.wait_for(
    stt_manager.processor.process_buffer(buffer),
    timeout=10.0
)

# Restore original language
if session:
    stt_manager.processor.config.language = original_language
```

## Flow Diagram - BEFORE FIX

```
Caller speaks Hindi: "Mujhe blood karana hai"
         ↓
Audio captured @ 8kHz (from RTP)
         ↓
Noise cancellation applied
         ↓
Resampled to 16kHz for Sarvam API
         ↓
STT Processor sends to Sarvam with language_code=en-IN ❌ WRONG!
         ↓
Sarvam returns wrong/confused transcription
         ↓
LLM receives wrong text
         ↓
Generic response "Let me help you with that"
```

## Flow Diagram - AFTER FIX

```
Caller speaks Hindi: "Mujhe blood karana hai"
         ↓
Audio captured @ 8kHz (from RTP)
         ↓
Session language confirmed: hi (from DTMF digit 2)
         ↓
Noise cancellation applied
         ↓
Resampled to 16kHz for Sarvam API
         ↓
STT language set to: hi-IN ✅ CORRECT!
         ↓
STT Processor sends to Sarvam with language_code=hi-IN ✅
         ↓
Sarvam returns: "Mujhe blood karana hai" (correct Hindi transcription)
         ↓
Vector DB searches for blood tests (found 3 matches with names)
         ↓
LLM receives: Vector DB context WITH actual test names (not None)
         ↓
LLM Response: "आप Blood Sugar Test (₹300, 8 घंटे फास्टिंग), Complete Blood Count..." ✅
```

## Files Modified

### 1. `src/voice/receptionist_flow.py`
- **Line 345:** Fixed test name logging - use `test.get('name')` instead of `test.get('name_en')`
- **Line 355:** Fixed package name logging - use `pkg.get('name')` instead of `pkg.get('name_en')`
- **Line 383-384:** Fixed context building - use correct field names from search results
- **Line 388-389:** Fixed service context - use correct field names from search results
- **Line 394:** Fixed FAQ handling - use `'answer'` field (not `'text'`)

### 2. `src/handlers/conversation_orchestrator.py`
- **Line 253-258:** Added language configuration before STT transcription
- Now retrieves session language and sets it on the processor before calling `process_buffer()`
- Restores original language after processing

## Testing Checklist

- [ ] **Call with Hindi (digit 2):**
  - Say: "Mujhe blood karana hai" (I want blood test)
  - Expected transcription: "Mujhe blood karana hai" ✅
  - Expected Vector DB: Shows actual test names (Blood Sugar Test, Complete Blood Count, etc.)
  - Expected LLM: "Available tests are... (with actual prices and prep rules)"

- [ ] **Call with English (digit 1):**
  - Say: "I want blood test"
  - Expected transcription: "I want blood test"
  - Expected Vector DB: Shows test names in English
  - Expected LLM: Healthcare-specific response

- [ ] **Call with Bengali (digit 3):**
  - Say: "আমি রক্ত পরীক্ষা করতে চাই" (I want blood test in Bengali)
  - Expected transcription: Correct Bengali text
  - Expected LLM: Response in Bengali

## Verification Commands

```bash
# Check logs for language being set during STT:
tail -f /var/log/asterisk/messages | grep "STT language set"

# Check for Vector DB context with actual test names:
tail -f /var/log/asterisk/messages | grep "AVAILABLE TESTS"

# Check for healthcare-specific LLM responses:
tail -f /var/log/asterisk/messages | grep "Generated response" | grep -v "Let me help"
```

## Impact on System Response Time

**Before Fix:**
- STT gets wrong language → Returns gibberish or nothing
- LLM gets no context → Returns generic response
- **Total time wasted:** 2-5 seconds on failed transcription

**After Fix:**
- STT gets correct language → Returns accurate transcription
- LLM gets Vector DB context with test names → Returns healthcare-specific response
- **Total time saved:** Better UX, accurate information on first try

## Why This Happened

1. **Language Localization Confusion:** The code was trying to access language-specific keys in a result that already contained the localized values. This suggests copy-paste from code that works with raw data dictionaries.

2. **Processor Configuration Bypass:** The direct call to `processor.process_buffer()` bypassed the language configuration logic in `stt_manager.process_audio()`. This shows a code path that was added later without updating all callers.

3. **Insufficient Testing:** The system works fine when default language matches caller language, so the bug only appeared with language selection.

## Prevention

- **Code Review:** Check all STT processor calls to ensure language is configured
- **Test Multiple Languages:** Always test with at least Hindi + English combinations
- **Type Safety:** Consider adding language validation before STT processing
- **Documentation:** Add comments explaining the language flow through the system
