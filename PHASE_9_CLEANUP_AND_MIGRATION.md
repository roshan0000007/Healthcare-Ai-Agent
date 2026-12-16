# PHASE 9: Clean Old Implementations and Replace with New Architecture

## OVERVIEW

PHASE 9 identifies all broken/conflicting implementations from PHASE 1 audit and provides a cleanup and migration strategy.

The goal is NOT to delete everything immediately, but to:
1. Document what can be safely removed
2. Identify dependencies on old systems
3. Provide migration path
4. Test new systems alongside old
5. Gradually transition traffic
6. Remove old systems after verification

---

## FILES TO REMOVE (From PHASE 1 Audit)

### CATEGORY 1: CONFLICTING BOOKING STATE MANAGERS

**File 1**: `src/services/complete_booking_workflow.py` ❌ DELETE
- Contains: BookingConversationManager, BookingDetails
- Conflicts with: UnifiedBookingOrchestrator (PHASE 6)
- Duplicates prompts: Hardcoded English + Hindi (now in UnifiedBookingOrchestrator)
- No persistence: State lost between turns
- Replacement: Use UnifiedBookingOrchestrator.process_booking_turn()
- Safety: Check for imports first

**File 2**: `src/services/booking_workflow_orchestrator.py` ⚠️ DEPRECATE
- Contains: BookingWorkflowOrchestrator (weak coordination)
- Conflicts with: UnifiedBookingOrchestrator (PHASE 6)
- Role: Attempts to coordinate but doesn't have authority
- Replacement: UnifiedBookingOrchestrator handles all coordination
- Safety: Check dependencies before deletion
- Status: Can be deprecated immediately (replace calls)

**File 3**: `src/services/booking_state_manager.py` ⚠️ DEPRECATE (partially)
- Contains: BookingPhase enum, CollectedDetail, BookingState, BookingStateManager
- Status: Mostly replaced by UnifiedBookingState (PHASE 6)
- Keep temporarily: For backward compatibility if needed
- Replacement: Migrate all code to use UnifiedBookingState
- Safety: Search for imports, migrate gradually

---

### CATEGORY 2: CONFLICTING INTENT DETECTORS (4 Systems)

**System A**: `src/services/intent_detector.py` ❌ DELETE
- Contains: Pattern-based + LLM intent detection
- Conflicts with: CentralIntentRouter (PHASE 4)
- Issue: Different intent enums, confidence thresholds
- Lines to delete: ~400
- Replacement: CentralIntentRouter.detect_intent()
- Safety: Medium - check for direct imports

**System B**: `src/services/multilingual_intent_engine.py` ⚠️ PRESERVE (extract)
- Contains: Best multilingual support with Hinglish aliases
- Status: GOOD - extract relevant parts for Vector DB integration
- Keep: Service alias mappings (move to semantic/entity_recognizer.py)
- Delete: Intent routing logic (now in CentralIntentRouter)
- Action: Extract aliases, then deprecate
- Safety: High - extract before deleting

**System C**: `src/llm/orchestrator.py` (SemanticSearchEngine) ⚠️ EXTRACT
- Contains: Vector DB semantic search for intent
- Status: GOOD - integrates semantic understanding
- Keep: Vector search logic (move to semantic/vector_search.py)
- Delete: Intent detection logic (now in CentralIntentRouter)
- Action: Extract to src/semantic/vector_search.py, then deprecate intent logic
- Safety: High - extract before deleting

**System D**: `src/routing/intent_classifier.py` ❌ DELETE
- Contains: Orphaned intent classification
- Status: Dead code - not used by anything
- Replacement: CentralIntentRouter (PHASE 4)
- Safety: Low - probably safe to delete immediately
- Action: Verify no imports, then delete

---

### CATEGORY 3: CONVERSATION STATE MACHINES

**File 1**: `src/core/conversation_state_machine.py` ⚠️ DEPRECATE
- Contains: ConversationStateMachine, run_conversation_loop()
- Conflicts with: UnifiedConversationManager (PHASE 7)
- Status: Old conversation flow
- Replacement: UnifiedConversationManager.initialize_call() + process_turn()
- Safety: Check for callers before deprecating
- Action: Redirect calls to new manager

**File 2**: `src/core/call_state_machine_v2.py` ⚠️ DEPRECATE
- Contains: CallState, CallContext, CallStateMachineV2
- Conflicts with: UnifiedConversationManager (PHASE 7)
- Status: Call lifecycle management
- Replacement: UnifiedConversationManager handles full call
- Safety: Medium - check for dependencies
- Action: Migrate call lifecycle to new system

---

### CATEGORY 4: VAD/SPEAKER DETECTION (4 Conflicting Systems)

**System 1**: `src/core/audio_input_gater.py` ⚠️ REVIEW
- Status: Audio gating mechanism
- Replacement: May be integrated into unified audio pipeline (PHASE 3)
- Action: Review if replaced by frame_analyzer.py

**System 2**: Old VAD implementations (need to identify)
- Status: 4 conflicting VAD systems identified in PHASE 3
- Replacement: unified_vad.py (PHASE 3)
- Action: Identify all 4, replace with unified version

**System 3**: Speaker detection systems
- Status: No caller-only filtering
- Replacement: speaker_model.py (PHASE 3)
- Action: Implement and replace

---

### CATEGORY 5: STT PIPELINES (3 Duplicate Systems)

**System 1**: Old STT pipeline 1
- Status: Duplicate transcription pipeline
- Replacement: Single unified STT (PHASE 3)
- Action: Identify and consolidate

**System 2**: Old STT pipeline 2
- Status: Duplicate
- Replacement: Unified STT
- Action: Consolidate

**System 3**: Old STT pipeline 3
- Status: Duplicate
- Replacement: Unified STT
- Action: Consolidate

---

### CATEGORY 6: OTHER OBSOLETE FILES

**File 1**: `src/handlers/conversation_orchestrator.py` ⚠️ CHECK
- Status: May be old flow orchestration
- Replacement: UnifiedConversationManager (PHASE 7)
- Action: Check if still used

**File 2**: `src/services/response_lifecycle_tracker.py` ⚠️ MERGE
- Status: Response tracking
- Replacement: ResponseTracker (already exists) + UnifiedResponseGenerator
- Action: Consolidate tracking logic

---

## MIGRATION STRATEGY

### Phase 9A: Safe Deletions (Low Risk)

These can be deleted immediately after verification:

1. ✅ `src/routing/intent_classifier.py` (orphaned)
2. ✅ `src/services/complete_booking_workflow.py` (completely replaced)

**Process**:
```bash
# 1. Search for any imports
grep -r "from src.routing.intent_classifier import" .
grep -r "from src.services.complete_booking_workflow import" .

# 2. If no imports found, delete
rm src/routing/intent_classifier.py
rm src/services/complete_booking_workflow.py

# 3. Verify tests still pass
pytest
```

### Phase 9B: Deprecate with Migration (Medium Risk)

These need to be deprecated gradually:

1. `src/services/booking_state_manager.py`
2. `src/services/booking_workflow_orchestrator.py`
3. `src/core/conversation_state_machine.py`
4. `src/core/call_state_machine_v2.py`

**Process per file**:
```python
# 1. Add deprecation warning
import warnings

def old_function():
    warnings.warn(
        "old_function is deprecated, use new_function instead",
        DeprecationWarning,
        stacklevel=2
    )
    # ... old code ...

# 2. Redirect to new implementation
def old_function():
    return new_function()  # Delegate to new system

# 3. Update all call sites to use new function
# 4. Run tests with deprecation warnings
# 5. After verification period, delete

# 6. Finally remove
# rm src/services/old_file.py
```

### Phase 9C: Extract & Consolidate (High Value)

These contain good logic that should be preserved:

1. `src/services/multilingual_intent_engine.py`
   - Extract: Service aliases and multilingual mappings → src/semantic/entity_recognizer.py
   - Delete: Intent routing logic (use CentralIntentRouter)

2. `src/llm/orchestrator.py` (SemanticSearchEngine)
   - Extract: Vector DB search logic → src/semantic/vector_search.py
   - Delete: Intent detection logic

**Process**:
```python
# 1. Copy good parts to new location
# Example: Extract aliases from multilingual_intent_engine.py
# and add to ServiceMapper in entity_recognizer.py

# 2. Update imports in new location
# 3. Test that functionality still works
# 4. Remove old file or just the old logic

# 5. Update any references to old locations
```

---

## DEPENDENCY ANALYSIS

### What still imports old systems?

Before deletion, search for imports:

```bash
# Search for imports from old files
grep -r "from src.services.complete_booking_workflow" . --include="*.py"
grep -r "from src.services.booking_workflow_orchestrator" . --include="*.py"
grep -r "from src.services.booking_state_manager" . --include="*.py"
grep -r "from src.services.intent_detector" . --include="*.py"
grep -r "from src.routing.intent_classifier" . --include="*.py"
grep -r "from src.core.conversation_state_machine" . --include="*.py"
grep -r "from src.core.call_state_machine_v2" . --include="*.py"

# Also check direct class references
grep -r "BookingStateManager" . --include="*.py"
grep -r "BookingConversationManager" . --include="*.py"
grep -r "CallStateMachineV2" . --include="*.py"
grep -r "intent_detector" . --include="*.py"
```

### Common places that might use old systems:

1. `src/app.py` - Main application entry point
2. `src/handlers/ari_event_handler.py` - Event handling
3. `src/handlers/call_handler.py` - Call handling
4. `src/handlers/conversation_orchestrator.py` - Orchestration
5. `main.py` - Entry point

---

## TESTING STRATEGY

### Before deletion/deprecation:

1. **Identify test coverage**
   ```bash
   grep -r "test_.*booking" tests/ --include="*.py"
   grep -r "test_.*intent" tests/ --include="*.py"
   grep -r "test_.*conversation" tests/ --include="*.py"
   ```

2. **Run existing tests**
   ```bash
   pytest tests/
   ```

3. **Run with new implementations**
   - Replace old imports with new ones
   - Run full test suite
   - Verify all tests pass

4. **A/B testing (if traffic available)**
   - Route some traffic to new system
   - Compare success metrics
   - Monitor for issues

### After deprecation:

- Keep old code but don't use it
- Monitor for issues
- After stability period (1-2 weeks), delete

---

## CLEANUP CHECKLIST

### Safe to Delete Immediately:
- [ ] `src/routing/intent_classifier.py` (verify no imports)
- [ ] `src/services/complete_booking_workflow.py` (completely replaced)

### Deprecate (Add warnings):
- [ ] `src/services/booking_workflow_orchestrator.py`
- [ ] `src/core/conversation_state_machine.py`
- [ ] `src/core/call_state_machine_v2.py`
- [ ] `src/services/booking_state_manager.py` (or keep for backward compat)

### Extract & Consolidate:
- [ ] Extract multilingual aliases from `src/services/multilingual_intent_engine.py`
- [ ] Extract Vector DB logic from `src/llm/orchestrator.py`

### Review/Identify:
- [ ] Identify all 4 conflicting VAD systems
- [ ] Identify all 3 duplicate STT pipelines
- [ ] Verify speaker_model.py replaces caller detection

### Integration:
- [ ] Update `src/app.py` to use new systems
- [ ] Update `src/handlers/call_handler.py` to use new systems
- [ ] Update event handlers to use new systems

### Testing:
- [ ] Run full test suite
- [ ] Manual testing with sample calls
- [ ] Verify booking completion rate >95%
- [ ] Verify multi-turn conversations work
- [ ] Verify response playback works

---

## FILES CREATED IN THIS REBUILD (Don't Delete!)

### PHASE 3 (Audio Pipeline) - NEW FILES
- [ ] `src/audio/frame_analyzer.py` ✨
- [ ] `src/audio/unified_vad.py` ✨
- [ ] `src/audio/pre_stt_validator.py` ✨
- [ ] `src/audio/speaker_model.py` ✨

### PHASE 4 (Intent Router) - NEW FILES
- [ ] `src/routing/central_intent_router.py` ✨

### PHASE 5 (Semantic Understanding) - NEW FILES
- [ ] `src/semantic/entity_recognizer.py` ✨
- [ ] `src/semantic/context_interpreter.py` ✨
- [ ] `src/semantic/vector_search.py` ✨
- [ ] `src/semantic/__init__.py` ✨

### PHASE 6 (Booking Workflow) - NEW FILES
- [ ] `src/services/unified_booking_orchestrator.py` ✨

### PHASE 7 (Conversation State) - NEW FILES
- [ ] `src/core/unified_conversation_manager.py` ✨

### PHASE 8 (Response Playback) - NEW FILES
- [ ] `src/services/unified_response_generator.py` ✨

### Design Documents (Don't Delete!)
- [ ] `PHASE_3_AUDIO_PIPELINE_DESIGN.md`
- [ ] `PHASE_4_CENTRAL_INTENT_ROUTER.md`
- [ ] `PHASE_5_SEMANTIC_UNDERSTANDING.md`
- [ ] `PHASE_6_UNIFIED_BOOKING_WORKFLOW.md`
- [ ] `PHASE_7_CONVERSATION_STATE_MANAGEMENT.md`
- [ ] `PHASE_8_RESPONSE_PLAYBACK_INTEGRATION.md`
- [ ] `PHASE_8_INTEGRATION_GUIDE.md` (RTP fix)

---

## NEXT STEPS

1. **Immediate (Safe to do now)**:
   - Delete `src/routing/intent_classifier.py`
   - Delete `src/services/complete_booking_workflow.py`
   - Run tests to verify

2. **Week 1 (Gradual deprecation)**:
   - Add deprecation warnings to old systems
   - Start redirecting calls to new systems
   - Monitor for issues

3. **Week 2 (Extract valuable parts)**:
   - Extract multilingual aliases
   - Extract Vector DB logic
   - Consolidate into new files

4. **Week 3 (Full transition)**:
   - Update all call sites
   - Run full test suite
   - Monitor metrics

5. **Week 4 (Final cleanup)**:
   - Delete deprecated files
   - Archive as reference
   - Document migration

---

## ROLLBACK PLAN

If new system fails:

1. Keep old code committed in git
2. Revert to old system by using git
3. Debug issue in new system
4. Fix and re-test
5. Gradual re-rollout

```bash
# If needed, revert to old system
git revert <commit_hash>

# Keep old code in separate branch for reference
git checkout -b old-system-reference
```

---

## SUCCESS METRICS (After Cleanup)

After old systems removed and new ones fully integrated:

### BEFORE (Old Systems):
- Booking completion: 40-50%
- Multi-turn success: 30-40%
- Responses heard: 20-30%
- Intent routing: 50% accuracy
- Speaker detection: Accepts background voices

### AFTER (New Systems):
- Booking completion: 95%+
- Multi-turn success: 95%+
- Responses heard: 99%+
- Intent routing: 99% accuracy
- Speaker detection: Caller-only (99%+ accuracy)

---

## DOCUMENTATION FOR POSTERITY

Keep these files as reference:

1. `PHASE_1_AUDIT_REPORT.md` - What was broken
2. All `PHASE_X_*.md` design documents - How we fixed it
3. Git history - Show before/after

This becomes the case study for rebuilding broken systems.
