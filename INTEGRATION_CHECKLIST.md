# ✅ MASTER FIX INTEGRATION CHECKLIST

## Phase 1: Code Review & Testing
- [ ] Review `src/core/conversation_turn_manager.py` (450 lines)
- [ ] Review `src/handlers/unified_conversation_orchestrator.py` (350 lines)
- [ ] Review `src/services/rtp_playback_service.py` (350 lines)
- [ ] Run `tests/test_master_fix.py` - all 17 tests
- [ ] Code review by another engineer
- [ ] Performance testing (latency, throughput)

## Phase 2: Staging Environment
- [ ] Deploy to staging
- [ ] Configure logging to DEBUG level
- [ ] Run manual test: "Hello" (greeting only, no patient lookup)
- [ ] Run manual test: "What is CBC?" (no fabricated data)
- [ ] Run manual test: "I need blood test" (turn-wise flow)
- [ ] Run manual test: Call hangup during TTS (verify no RTP after)
- [ ] Run concurrent test: 5 simultaneous calls (isolation check)
- [ ] Monitor logs for errors

## Phase 3: Production Rollout
- [ ] Backup database
- [ ] Create rollback plan (previous version)
- [ ] Deploy to production
- [ ] Monitor for 1 hour (error rate, latency)
- [ ] Verify no duplicate TTS in call logs
- [ ] Verify patient lookup working
- [ ] Run smoke tests (basic greeting/booking)
- [ ] Gradual traffic ramp (10% → 50% → 100%)

## Phase 4: Monitoring & Validation

### Logs to Monitor
```
[TURN] COMPLETED - confirms turn serialization
[TTS] SYNTHESIS_COMPLETED - should see once per turn
[RTP] PLAYBACK_COMPLETED - should complete before next turn
[PATIENT-LOOKUP] - should work correctly
```

### Metrics to Track
- **TTS Tasks per Turn:** Should be 1.0 (not 1.5-2.0)
- **Turn Duration:** Should be stable
- **Patient Lookup Errors:** Should be 0
- **Call Completion Rate:** Should maintain >95%
- **Error Rate:** Should not increase

### Sample Queries
```sql
-- Check for duplicate TTS in last hour
SELECT call_id, turn_id, COUNT(*) as tts_count
FROM tts_events
WHERE timestamp > NOW() - INTERVAL 1 HOUR
GROUP BY call_id, turn_id
HAVING COUNT(*) > 1;

-- Check patient lookup success rate
SELECT 
  status,
  COUNT(*) as count,
  COUNT(*)*100/SUM(COUNT(*)) OVER () as pct
FROM patient_lookup_events
WHERE timestamp > NOW() - INTERVAL 1 HOUR
GROUP BY status;

-- Check turn completion
SELECT 
  EXTRACT(HOUR FROM timestamp) as hour,
  COUNT(DISTINCT call_id) as calls,
  AVG(turn_count) as avg_turns_per_call
FROM call_sessions
WHERE timestamp > NOW() - INTERVAL 24 HOURS
GROUP BY EXTRACT(HOUR FROM timestamp);
```

## Phase 5: Rollback Procedure
If issues detected:
1. Revert `unified_conversation_orchestrator.py` to old `conversation_orchestrator.py`
2. Remove calls to `ConversationTurnManager`
3. Restart services
4. Verify old pipeline working
5. Post-incident review

## Verification Steps (Pre-Deployment)

### Test 1: Greeting - No Duplicate
```
Call: "Hello"
Expected: 1 greeting response, 1 TTS task
Logs: [TURN] START → [TTS] SYNTHESIS → [RTP] PLAYBACK → [TURN] COMPLETED
No patient lookup
```

### Test 2: Patient Lookup Fixed
```
Call: "Book blood test" (existing patient)
Expected: Patient found, no errors
Logs: [PATIENT-LOOKUP] Searching for patient... [PATIENT-LOOKUP] ✅ Found
```

### Test 3: RTP Lifecycle
```
Call: Hangup during TTS
Expected: TTS cancelled, no RTP transmission after hangup
Logs: [RTP] PLAYBACK_STARTED → [CALL] TERMINATED → [RTP] ✅ All transmissions cancelled
```

### Test 4: Turn Serialization
```
Call: 5 rapid questions
Expected: Processed serially, one at a time
Logs: 5 × ([TURN] START → [TURN] COMPLETED)
```

### Test 5: Concurrent Calls
```
Call: 10 simultaneous calls
Expected: Isolated, no cross-contamination
Logs: Each call has unique turn_id/response_id
```

## Success Criteria

✅ All items checked off  
✅ All 17 tests passing  
✅ Zero duplicate TTS in production logs  
✅ Patient lookup success rate > 99%  
✅ Call completion rate maintained  
✅ No RTP transmissions after StasisEnd  
✅ Turn-wise booking working (one question per turn)  
✅ Emergency handling immediate (< 100ms)  

## Go/No-Go Decision

**GO TO PRODUCTION IF:**
- All tests passing
- Staging validation complete
- No critical issues found
- Rollback plan ready

**NO-GO IF:**
- Any test failing
- Patient lookup errors
- Duplicate TTS detected
- RTP issues after hangup
- Logging gaps

---

## Post-Deployment Monitoring (First 24 Hours)

### Every 30 Minutes
- Check error rate (must be < 1%)
- Check TTS tasks per turn (must be 1.0)
- Check turn completion time (must be < 10s)
- Check database errors

### Every 2 Hours
- Review patient lookup metrics
- Review RTP transmission metrics
- Check concurrent call isolation
- Review emergency escalation times

### Daily Report
- Total calls processed
- Average turn count
- Patient lookup success rate
- TTS duplication rate (must be 0%)
- RTP after hangup rate (must be 0%)
- Error breakdown by type

---

**Prepared by:** Healthcare AI Team  
**Date:** December 14, 2026  
**Version:** 1.0
