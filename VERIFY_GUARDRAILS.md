# Verification Guide - Guardrails Implementation

## Quick Verification Checklist

### File Creation Verification

```bash
# Check all new files exist
ls -la src/stt/speaker_isolation_rnn.py
ls -la src/handlers/conversation_guardrails.py
ls -la docs/GUARDRAILS_IMPLEMENTATION.md
ls -la GUARDRAILS_QUICK_START.md
ls -la IMPLEMENTATION_SUMMARY.md
```

Expected: All files should exist without errors

### Import Verification

```python
# Test imports work
python -c "from src.stt.speaker_isolation_rnn import get_speaker_isolation"
# Expected: No error

python -c "from src.handlers.conversation_guardrails import get_conversation_guardrails, ConversationPhase"
# Expected: No error

python -c "from src.stt.stt_audio_filter import AudioFilter"
# Expected: No error (should have enable_speaker_isolation parameter)
```

---

## Detailed Verification Tests

### Test 1: Speaker Isolation Module

#### File: `src/stt/speaker_isolation_rnn.py`

**Verify imports:**
```python
import numpy as np
import librosa
# Optional:
try:
    import tensorflow as tf
    from tensorflow import keras
    print("✓ TensorFlow available")
except:
    print("✓ TensorFlow unavailable - will use fallback")
```

**Test instantiation:**
```python
from src.stt.speaker_isolation_rnn import SpeakerIsolationRNN

isolator = SpeakerIsolationRNN(sr=8000)
print(f"✓ Model initialized: {isolator.initialized}")
```

**Test speaker isolation:**
```python
# Create test audio (8kHz, 1 second)
import numpy as np
test_audio = np.random.randn(8000).astype(np.float32) * 0.1

isolated, stats = isolator.isolate_speaker(test_audio)
print(f"✓ Isolation applied: {stats['isolation_applied']}")
print(f"  - Suppression: {stats['noise_suppression_ratio']*100:.1f}%")
print(f"  - Processing time: {stats['processing_time']*1000:.1f}ms")
```

**Test confidence scoring:**
```python
confidence = isolator.detect_speaker_confidence(test_audio)
print(f"✓ Speaker confidence: {confidence:.2f}")
# Expected: 0.0-1.0 range
```

---

### Test 2: Conversation Guardrails Module

#### File: `src/handlers/conversation_guardrails.py`

**Verify imports:**
```python
from src.handlers.conversation_guardrails import (
    ConversationGuardrails,
    ConversationPhase,
    ResponseRestriction,
    get_conversation_guardrails,
    GuardrailDecision,
    QueryContext
)
print("✓ All classes imported successfully")
```

**Test instantiation:**
```python
guardrails = get_conversation_guardrails("test-call-123")
print(f"✓ Guardrails initialized for call: test-call-123")
print(f"  - Current phase: {guardrails.current_phase.value}")
print(f"  - Turn count: {guardrails.turn_count}")
```

**Test query analysis:**
```python
# Test clear query
context = guardrails._analyze_query_context("I need a blood test appointment")
print(f"✓ Query analysis (clear):")
print(f"  - Has medical intent: {context.has_medical_intent}")
print(f"  - Ambiguity score: {context.ambiguity_score:.2f}")
print(f"  - Requires clarification: {context.requires_clarification}")

# Test ambiguous query
context = guardrails._analyze_query_context("Maybe I think I need something?")
print(f"✓ Query analysis (ambiguous):")
print(f"  - Ambiguity score: {context.ambiguity_score:.2f}")
print(f"  - Requires clarification: {context.requires_clarification}")
```

**Test response validation:**
```python
decision = guardrails.check_response_allowed(
    caller_input="I need an appointment",
    llm_response="Let me book you an appointment",
    stt_confidence=0.92
)
print(f"✓ Response validation:")
print(f"  - Phase: {decision.phase.value}")
print(f"  - Restriction: {decision.restriction.value}")
print(f"  - Action: {decision.action}")
print(f"  - Confidence: {decision.confidence:.2f}")
```

**Test phase transition:**
```python
# Start in GREETING
print(f"Initial phase: {guardrails.current_phase.value}")

# Try to advance to QUALIFICATION
success = guardrails.advance_phase(ConversationPhase.QUALIFICATION)
print(f"✓ Phase transition: {success}")
print(f"  - New phase: {guardrails.current_phase.value}")

# Get phase status
status = guardrails.get_phase_status()
print(f"✓ Phase status:")
print(f"  - Phase: {status.get('phase')}")
print(f"  - Turn: {status.get('turn')}/{status.get('max_turns')}")
```

---

### Test 3: Audio Filter Enhancement

#### File: `src/stt/stt_audio_filter.py`

**Verify method signature:**
```python
import inspect
from src.stt.stt_audio_filter import AudioFilter

# Check if enable_speaker_isolation parameter exists
sig = inspect.signature(AudioFilter.preprocess_for_stt)
params = list(sig.parameters.keys())
print(f"✓ Method parameters: {params}")
# Expected: ['audio_data', 'sr', 'enable_speaker_isolation']

if 'enable_speaker_isolation' in params:
    print("✓ enable_speaker_isolation parameter exists")
else:
    print("✗ enable_speaker_isolation parameter MISSING")
```

**Test preprocessing with speaker isolation:**
```python
import numpy as np

# Create test audio (8kHz, 1 second)
test_audio = np.random.randn(8000).astype(np.float32) * 0.1

# Test with speaker isolation enabled
result = AudioFilter.preprocess_for_stt(
    test_audio, 
    sr=8000,
    enable_speaker_isolation=True
)
print(f"✓ Preprocessing with isolation:")
print(f"  - Input: {len(test_audio)} samples")
print(f"  - Output: {len(result)} samples")
print(f"  - Reduction: {(1 - len(result)/len(test_audio))*100:.1f}%")

# Test with speaker isolation disabled
result = AudioFilter.preprocess_for_stt(
    test_audio, 
    sr=8000,
    enable_speaker_isolation=False
)
print(f"✓ Preprocessing without isolation:")
print(f"  - Output: {len(result)} samples")
```

---

### Test 4: Conversation Orchestrator Integration

#### File: `src/handlers/conversation_orchestrator.py`

**Verify imports added:**
```python
# Check file contains new imports
with open("src/handlers/conversation_orchestrator.py", "r") as f:
    content = f.read()
    
if "conversation_guardrails" in content:
    print("✓ Guardrails imported in orchestrator")
else:
    print("✗ Guardrails NOT imported")

if "get_conversation_guardrails" in content:
    print("✓ get_conversation_guardrails used")
else:
    print("✗ get_conversation_guardrails NOT used")

if "ResponseRestriction" in content:
    print("✓ ResponseRestriction checks added")
else:
    print("✗ ResponseRestriction checks MISSING")
```

**Check log patterns:**
```
# When running conversation orchestrator, you should see:

# After STT:
"[ConvGuardrails] 🔍 Checking response for phase: greeting"

# When clarification needed:
"[ConvGuardrails] ❓ Clarification needed: ['reason_for_visit']"

# When response validated:
"[ConvOrch] ✅ Response validated and allowed"

# When response blocked:
"[ConvOrch] ❌ Response BLOCKED: Medical advice in greeting phase"
```

---

## Integration Test: End-to-End Flow

### Setup

```python
# Create test environment
import asyncio
import numpy as np
from src.stt.speaker_isolation_rnn import get_speaker_isolation
from src.handlers.conversation_guardrails import get_conversation_guardrails

# Initialize components
call_id = "test-e2e-001"
isolator = get_speaker_isolation()
guardrails = get_conversation_guardrails(call_id)
```

### Scenario 1: Clear Query with Clean Audio

```python
# Step 1: Create clean audio (no background noise)
clean_audio = np.random.randn(8000).astype(np.float32) * 0.05
print("Step 1: ✓ Clean audio created")

# Step 2: Apply speaker isolation
isolated, stats = isolator.isolate_speaker(clean_audio)
print(f"Step 2: ✓ Isolated audio (suppression: {stats['noise_suppression_ratio']*100:.1f}%)")

# Step 3: Simulate STT result
stt_result = "I need a blood test appointment"
stt_confidence = 0.95
print(f"Step 3: ✓ STT result: '{stt_result}' (confidence: {stt_confidence})")

# Step 4: Analyze query
context = guardrails._analyze_query_context(stt_result)
print(f"Step 4: ✓ Query analysis:")
print(f"       - Ambiguity: {context.ambiguity_score:.2f}")
print(f"       - Needs clarification: {context.requires_clarification}")

# Step 5: Simulate LLM response
llm_response = "Let me book your blood test appointment for tomorrow at 10 AM"

# Step 6: Validate response
decision = guardrails.check_response_allowed(
    caller_input=stt_result,
    llm_response=llm_response,
    stt_confidence=stt_confidence
)
print(f"Step 6: ✓ Response validation:")
print(f"       - Restriction: {decision.restriction.value}")
print(f"       - Action: {decision.action}")

# Expected: All steps pass without errors
```

### Scenario 2: Ambiguous Query

```python
# Ambiguous input
stt_result = "Maybe I think I need something?"
context = guardrails._analyze_query_context(stt_result)

print(f"Query: '{stt_result}'")
print(f"Ambiguity: {context.ambiguity_score:.2f}")
print(f"Missing details: {context.missing_details}")
print(f"Suggested followup: {context.suggested_followup}")

# Expected: 
# - Ambiguity > 0.6
# - requires_clarification = True
# - Suggested followup provided
```

### Scenario 3: Noisy Audio

```python
# Create noisy audio (background noise mixed in)
clean = np.random.randn(8000).astype(np.float32) * 0.05
noise = np.random.randn(8000).astype(np.float32) * 0.03  # Background noise
noisy_audio = clean + noise

print(f"Before isolation: {np.std(noisy_audio):.4f}")

isolated, stats = isolator.isolate_speaker(noisy_audio)
print(f"After isolation: {np.std(isolated):.4f}")
print(f"Noise suppression: {stats['noise_suppression_ratio']*100:.1f}%")

# Expected: Suppression > 30%
```

---

## Performance Verification

### Timing Tests

```python
import time
import numpy as np

# Test 1: Speaker Isolation Timing
audio = np.random.randn(8000).astype(np.float32) * 0.1

start = time.time()
isolated, stats = isolator.isolate_speaker(audio)
duration = (time.time() - start) * 1000

print(f"Speaker Isolation Timing: {duration:.1f}ms")
# Expected: 50-200ms

# Test 2: Query Analysis Timing
start = time.time()
context = guardrails._analyze_query_context("I need an appointment")
duration = (time.time() - start) * 1000

print(f"Query Analysis Timing: {duration:.1f}ms")
# Expected: <20ms

# Test 3: Response Validation Timing
start = time.time()
decision = guardrails.check_response_allowed(
    "I need help",
    "Let me help you",
    0.9
)
duration = (time.time() - start) * 1000

print(f"Response Validation Timing: {duration:.1f}ms")
# Expected: <15ms
```

---

## Log Verification

### Expected Log Patterns

#### Speaker Isolation Active
```
[AudioFilter] 🎤 Applying RNN speaker isolation...
[AudioFilter]    ✅ Speaker isolation applied:
[AudioFilter]       ├─ Noise suppression: 42.5%
[AudioFilter]       ├─ Processing time: 85.3ms
[AudioFilter]       └─ Output: 532481 samples
```

#### Query Clarification Triggered
```
[ConvGuardrails] ❓ Analyzing query for clarification needs...
[ConvGuardrails] ❓ Clarification needed: ['reason_for_visit']
[ConvOrch] 📢 Asking for clarification: 'What test would you like?'
```

#### Response Validation Passed
```
[ConvOrch] 🛡️ Validating LLM response with guardrails...
[ConvOrch] 📋 Guardrail Decision:
[ConvOrch]    ├─ Phase: information
[ConvOrch]    ├─ Restriction: allow
[ConvOrch]    ├─ Action: send_response
[ConvOrch]    └─ Reason: Response passed all checks
[ConvOrch] ✅ Response validated and allowed
```

#### Response Blocked
```
[ConvOrch] ❌ Response BLOCKED: Medical advice in greeting phase
```

---

## Checklist for Verification

- [ ] All 3 new files created and importable
- [ ] Speaker isolation RNN initializes without errors
- [ ] Conversation guardrails instantiate properly
- [ ] Query analysis detects ambiguity correctly
- [ ] Response validation works as expected
- [ ] Phase tracking and transitions function
- [ ] Log patterns appear in console/logs
- [ ] Timing tests pass (<300ms total overhead)
- [ ] Integration tests run end-to-end
- [ ] No import errors in orchestrator

---

## Success Criteria

✅ **All verification tests pass**
- Speaker isolation applies 30%+ suppression
- Query analysis detects ambiguity > 0.6 for ambiguous queries
- Response validation blocks inappropriate responses
- Phase transitions work smoothly
- Performance overhead < 300ms per turn
- Log output matches expected patterns

---

## Troubleshooting During Verification

| Issue | Solution |
|-------|----------|
| ImportError for speaker_isolation_rnn | Check file exists: `ls src/stt/speaker_isolation_rnn.py` |
| TensorFlow not available | Expected - fallback to spectral gating works |
| Guardrails not imported in orchestrator | Check conversation_orchestrator.py has import statement |
| Speaker isolation suppression 0% | Check fallback spectral gating is working |
| Query analysis always returns clear | Check AMBIGUITY_THRESHOLD is set correctly |
| Logs not showing new patterns | Check log level is INFO or DEBUG |

---

## Documentation Verification

- [ ] `GUARDRAILS_QUICK_START.md` - Quick reference guide ✓
- [ ] `docs/GUARDRAILS_IMPLEMENTATION.md` - Detailed docs ✓
- [ ] `IMPLEMENTATION_SUMMARY.md` - Overview and architecture ✓
- [ ] `VERIFY_GUARDRAILS.md` - This file ✓

---

**Verification Complete! Ready for deployment.** 🎉

