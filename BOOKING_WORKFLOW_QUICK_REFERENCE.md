# Booking Workflow - Quick Reference Card

## 🔥 Problem → Solution Map

| Problem | Solution | File | Key Class |
|---------|----------|------|-----------|
| Same response repeats | BookingWorkflowGuard locks workflow | `src/core/booking_workflow_guard.py` | `BookingWorkflowGuard` |
| Questions repeat identically | ResponseDeduplicationGuard tracks | `src/core/response_deduplication_guard.py` | `ResponseDeduplicationGuard` |
| Response leaks outside booking | WorkflowGuard filters by state | `src/core/booking_workflow_guard.py` | `should_allow_response()` |
| Conversation history lost | BookingConversationLogger saves | `src/services/booking_conversation_logger.py` | `BookingConversationLogger` |
| Booking not in Google Sheets | GoogleSheetsBookingExporter exports | `src/services/google_sheets_booking_exporter.py` | `GoogleSheetsBookingExporter` |

---

## 🎯 Integration Steps (Copy-Paste Ready)

### Step 1: Initialize Manager
```python
from src.core.booking_workflow_manager import BookingWorkflowManager

booking_mgr = BookingWorkflowManager(call_id="call_123", language="en")
```

### Step 2: Activate on Booking Intent
```python
if detect_booking_intent(customer_input):
    booking_mgr.activate_booking()
```

### Step 3: Check Response Allowed
```python
allowed, reason = booking_mgr.should_allow_response("booking_question")
if not allowed:
    return error_response
```

### Step 4: Record Turn
```python
booking_mgr.record_booking_turn("selected_service", "Blood Test")
```

### Step 5: Log Conversation
```python
from src.services.booking_conversation_logger import BookingConversationLogger

BookingConversationLogger.log_booking_turn(
    call_id="call_123",
    turn_number=turn,
    caller_text=response,
    agent_text=agent_response,
    query_type="booking_field",
    language="en"
)
```

### Step 6: Mark Complete
```python
booking_mgr.mark_booking_complete("APL-1-ABC123")
```

---

## 📊 State Machine

```
INACTIVE → ACTIVE → CONFIRMING → COMPLETE
                        ↓
                    ABANDONED
```

**Transitions**:
- `INACTIVE` → `ACTIVE`: `booking_mgr.activate_booking()`
- `ACTIVE` → `CONFIRMING`: `booking_mgr.mark_confirming()` (optional)
- `ACTIVE/CONFIRMING` → `COMPLETE`: `booking_mgr.mark_booking_complete(ref)`
- ANY → `ABANDONED`: `booking_mgr.mark_booking_abandoned(reason)`

---

## 🛡️ Response Type Allowed Matrix

| State | booking_question | general_info | greeting | booking_complete |
|-------|------------------|--------------|----------|------------------|
| INACTIVE | ✅ | ✅ | ✅ | ❌ |
| ACTIVE | ✅ | ❌ | ❌ | ❌ |
| CONFIRMING | ✅ | ❌ | ❌ | ❌ |
| COMPLETE | ❌ | ❌ | ❌ | ✅ |
| ABANDONED | ❌ | ❌ | ❌ | ❌ |

---

## 📝 Logging Locations

### BookingWorkflowGuard Logs
```
[BookingGuard] 🔒 BOOKING WORKFLOW ACTIVATED
[BookingGuard] 📝 Turn 1/30 - Field: selected_service
[BookingGuard] ✅✅✅ BOOKING WORKFLOW COMPLETED - Booking Ref: APL-1-ABC123
```

### ResponseDeduplicationGuard Logs
```
[DedupeGuard] 📝 Question recorded - Field: selected_service, Attempt: 1
[DedupeGuard] ⚠️  Response failed extraction - Clarifications: 1/3
[DedupeGuard] 🚨 ESCALATION REQUIRED - Max clarification attempts exceeded
```

### GoogleSheetsBookingExporter Logs
```
[GSheetsExport] 📤 Exporting booking to Google Sheets
[GSheetsExport] ✅ Successfully exported to Google Sheets
[GSheetsExport] ❌ Failed to export after retries
```

### BookingConversationLogger Logs
```
[BookingLogger] 📝 Turn logged - Turn: 5, Type: service_selection
[BookingLogger] ✅ Booking completion logged - Booking ID: 42
[BookingLogger] ⚠️  Booking abandoned - Reason: timeout
```

---

## 🔍 Debug Checklist

**Is booking workflow activating?**
```bash
grep "BOOKING WORKFLOW ACTIVATED" logs/*.log
# If nothing found → booking intent not detected
```

**Are responses being filtered?**
```bash
grep "should_allow_response" logs/*.log
# Should show TRUE for booking_question, FALSE for others
```

**Are questions getting alternative wording?**
```bash
grep "DedupeGuard" logs/*.log | grep "Attempt: 2"
# Should show different question text on second attempt
```

**Is conversation being logged?**
```bash
grep "BookingLogger.*Turn logged" logs/*.log
# Should show one entry per turn
```

**Is Google Sheets export happening?**
```bash
grep "GSheetsExport" logs/*.log
# Should show export attempt and success/failure
```

---

## ⚡ Common Patterns

### Pattern 1: Complete Booking
```python
booking_mgr = BookingWorkflowManager(call_id)
booking_mgr.activate_booking()

# Collect fields...
booking_mgr.record_booking_turn("field1", value1)
booking_mgr.record_booking_turn("field2", value2)

# Persist
BookingWorkflowOrchestrator.confirm_and_persist_booking(manager)

# Mark complete
booking_mgr.mark_booking_complete("APL-1-XYZ")
```

### Pattern 2: Block Non-Booking Response
```python
allowed, reason = booking_mgr.should_allow_response("general_info")
if not allowed:
    logger.warning(f"Blocked: {reason}")
    return None  # Don't send response
```

### Pattern 3: Handle Extraction Failure
```python
if not extraction_success:
    should_escalate = booking_mgr.check_extraction_failure(field_name)
    if should_escalate:
        # Transfer to human
        return transfer_to_human()
    else:
        # Retry with alternative wording
        alt = dedup_guard.get_alternative_wording(field_name, attempt+1)
        return ask_question(alt)
```

### Pattern 4: Log Complete Conversation
```python
for turn in booking_turns:
    BookingConversationLogger.log_booking_turn(
        call_id=call_id,
        turn_number=turn['num'],
        caller_text=turn['caller'],
        agent_text=turn['agent'],
        query_type=turn['type'],
        language=language
    )
```

---

## 📋 Configuration

### .env Variables Needed
```bash
GOOGLE_SHEETS_WEBHOOK_URL=
GOOGLE_APPLICATION_CREDENTIALS=
GOOGLE_SHEET_ID=
GOOGLE_SHEET_TAB=Bookings
```

### Database Tables Used
```
✅ call_logs (existing)
✅ call_turns (existing)
✅ bookings (existing)
```

### No New Migrations Required
All tables already exist in schema.

---

## 🧪 Quick Test

```bash
# Run all tests
pytest tests/test_booking_workflow_integration.py -v

# Run specific test class
pytest tests/test_booking_workflow_integration.py::TestBookingWorkflowGuard -v

# Run with output
pytest tests/test_booking_workflow_integration.py -v -s
```

---

## 📞 Support Matrix

| Issue | Check | Solution |
|-------|-------|----------|
| Same response repeating | Logs for "BOOKING WORKFLOW ACTIVATED" | Verify booking intent detection |
| Questions repeat | Logs for "DedupeGuard" entries | Verify dedup guard initialized |
| Response not blocked | Check "should_allow_response" calls | Verify check before sending |
| Booking not in Sheets | Logs for "GSheetsExport" | Verify webhook URL in .env |
| Conversation not in DB | Logs for "BookingLogger" | Verify logger called on each turn |

---

## 🚀 Deployment Commands

### Compile Check
```bash
python -m py_compile src/core/booking_workflow_guard.py
python -m py_compile src/core/response_deduplication_guard.py
python -m py_compile src/core/booking_workflow_manager.py
python -m py_compile src/services/booking_conversation_logger.py
python -m py_compile src/services/google_sheets_booking_exporter.py
```

### Run Tests
```bash
pytest tests/test_booking_workflow_integration.py -v --tb=short
```

### Check Imports
```python
from src.core.booking_workflow_guard import BookingWorkflowGuard
from src.core.response_deduplication_guard import ResponseDeduplicationGuard
from src.core.booking_workflow_manager import BookingWorkflowManager
from src.services.booking_conversation_logger import BookingConversationLogger
from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
```

---

## 📈 Monitoring

### Key Metrics
```
Bookings completed: SELECT COUNT(*) FROM bookings WHERE status='confirmed' AND created_at > NOW() - INTERVAL '1 hour'
Bookings abandoned: SELECT COUNT(*) FROM booking_logs WHERE status='abandoned'
Google Sheets exports: grep "Successfully exported" logs/*.log | wc -l
```

### Key Logs to Watch
```
grep "BOOKING WORKFLOW" logs/*.log          # Workflow state changes
grep "should_allow_response.*False" logs/*.log  # Blocked responses
grep "ESCALATION REQUIRED" logs/*.log       # Human escalations
grep "GSheetsExport.*Failed" logs/*.log     # Export failures
```

---

## 🎯 Success Indicators

✅ **All Good When**:
- Logs show "BOOKING WORKFLOW ACTIVATED" for each booking
- No logs show "should_allow_response.*False" for legitimate bookings
- Google Sheets updates after each booking
- call_turns table has entries for each conversation turn
- Completion message plays once and stops

❌ **Problem When**:
- Same response repeating
- Same question asked with identical wording
- Booking not appearing in Google Sheets
- call_turns table empty
- Multiple completion messages

---

## 📚 Documentation

| Document | Purpose |
|----------|---------|
| BOOKING_WORKFLOW_FIX_VERIFICATION.md | Architecture, diagrams, verification |
| BOOKING_WORKFLOW_INTEGRATION_GUIDE.md | Integration steps, code examples |
| PHASE_17_BOOKING_WORKFLOW_FIX_SUMMARY.md | Complete summary, all details |
| BOOKING_WORKFLOW_QUICK_REFERENCE.md | This file - quick lookup |

---

## ⏱️ Time Estimates

| Task | Time |
|------|------|
| Understanding components | 15 min (read guide) |
| Integration | 30 min (copy patterns) |
| Testing | 20 min (run tests) |
| Deployment | 10 min (checklist) |
| **Total** | **~75 minutes** |

---

## 🔗 Key Files at a Glance

```
src/core/
├─ booking_workflow_guard.py        (Locks workflow)
├─ response_deduplication_guard.py   (Prevents repetition)
└─ booking_workflow_manager.py       (Unified interface)

src/services/
├─ booking_conversation_logger.py    (Saves history)
├─ google_sheets_booking_exporter.py (Exports data)
└─ booking_workflow_orchestrator.py  (Updated with export)

tests/
└─ test_booking_workflow_integration.py (20+ tests)

Documentation/
├─ BOOKING_WORKFLOW_FIX_VERIFICATION.md
├─ BOOKING_WORKFLOW_INTEGRATION_GUIDE.md
├─ PHASE_17_BOOKING_WORKFLOW_FIX_SUMMARY.md
└─ BOOKING_WORKFLOW_QUICK_REFERENCE.md (this file)
```

---

**Everything you need to know on one page. For details, see the full guides.**

**Status: ✅ PRODUCTION READY**

