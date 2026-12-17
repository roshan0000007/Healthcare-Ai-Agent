# Booking Workflow Integration Guide

## Quick Start: How to Use the New Components

### 1. In ReceptionistFlow (receptionist_flow.py)

```python
from src.core.booking_workflow_manager import BookingWorkflowManager
from src.core.response_deduplication_guard import ResponseDeduplicationGuard
from src.services.booking_conversation_logger import BookingConversationLogger

class ReceptionistFlow:
    def __init__(self, call_id: str, language: str = "en", tenant_id: int = 1):
        self.call_id = call_id
        self.language = language
        self.tenant_id = tenant_id
        
        # 🔥 NEW: Initialize booking workflow manager
        self.booking_manager = BookingWorkflowManager(call_id, language)
        
    async def process_customer_response(self, response_text: str) -> Optional[str]:
        """Process customer input with booking workflow guards"""
        
        # Detect booking intent
        is_booking_intent = self._detect_booking_intent(response_text)
        
        if is_booking_intent and not self.booking_manager.workflow_guard.state.value == "active":
            # 🔥 ACTIVATE BOOKING WORKFLOW LOCK
            self.booking_manager.activate_booking()
            logger.info(f"[ReceptionistFlow] 🔒 Booking workflow locked")
        
        # Check if we're in booking workflow
        if self.booking_manager.workflow_guard.state.value == "active":
            # We're in booking mode - only booking responses allowed
            
            # Process the booking turn
            success, field_name, result = BookingWorkflowOrchestrator.process_caller_response(
                self.booking_manager.booking_state,  # BookingStateManager instance
                response_text
            )
            
            # Log the conversation turn
            BookingConversationLogger.log_booking_turn(
                call_id=self.call_id,
                turn_number=self.turn_count,
                caller_text=response_text,
                agent_text=agent_response,
                query_type="booking_field_collection",
                language=self.language,
                extracted_field=field_name if success else None,
                extracted_value=result.get('value') if success else None,
                validation_passed=success
            )
            
            # If booking complete
            if self.booking_manager.workflow_guard.state.value == "complete":
                # Log completion
                BookingConversationLogger.log_booking_complete(
                    call_id=self.call_id,
                    booking_id=booking_id,
                    booking_ref=booking_ref,
                    booking_summary={...}
                )
                
                # Generate and send completion message
                completion_msg = BookingConfirmationGenerator.generate_confirmation(...)
                
                # Mark completion
                self.booking_manager.mark_booking_complete(booking_ref)
                
                # NO MORE RESPONSES ALLOWED - message already sent
                return completion_msg
        
        else:
            # Not in booking - proceed with normal LLM conversation
            # But responses are NOT blocked
            return await normal_llm_response(response_text)
```

### 2. In BookingWorkflowOrchestrator (booking_workflow_orchestrator.py)

```python
from src.core.booking_workflow_manager import BookingWorkflowManager, BookingWorkflowValidator
from src.services.booking_conversation_logger import BookingConversationLogger
from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter

@staticmethod
def process_caller_response(
    manager: BookingStateManager,
    caller_response: str,
    workflow_mgr: Optional[BookingWorkflowManager] = None,
) -> Tuple[bool, Dict[str, Any]]:
    """
    Process caller response in booking context
    """
    
    # 🔥 NEW: Validate field sequence using workflow manager
    if workflow_mgr:
        current_field = manager.get_current_field()
        next_field = manager.get_next_field_to_collect()
        
        valid, error = BookingWorkflowValidator.validate_field_collection_sequence(
            current_field=current_field,
            next_field=next_field,
            is_new_patient=manager.state.is_new_patient
        )
        
        if not valid:
            logger.error(f"Invalid field sequence: {error}")
            return False, next_field, {'error': error}
    
    # Extract field value
    field_value = BookingContextManager.extract_field_from_response(
        manager, caller_response, manager.state.language
    )
    
    if field_value is None:
        # 🔥 NEW: Track extraction failure
        if workflow_mgr:
            should_escalate = workflow_mgr.check_extraction_failure(next_field)
            if should_escalate:
                logger.warning(f"Escalating to human")
                return False, next_field, {'escalate_to_human': True}
        
        return False, next_field, {'error': f'{next_field}_not_extracted'}
    
    # Store collected value
    manager.collect_response(next_field, field_value, confidence=0.95)
    
    # 🔥 NEW: Track turn
    if workflow_mgr:
        workflow_mgr.record_booking_turn(next_field, field_value)
    
    return True, next_field, {'field': next_field, 'value': field_value}

@staticmethod
def confirm_and_persist_booking(manager: BookingStateManager) -> Tuple[bool, Optional[str], Dict]:
    """
    Confirm booking and persist to database with Google Sheets export
    """
    
    # Validate all fields
    if not manager.mark_complete():
        return False, None, {'error': f"Missing fields: {manager.state.missing_fields}"}
    
    # Persist to database
    result = BookingPersistenceService.persist_complete_booking(
        tenant_id=manager.state.tenant_id,
        call_id=manager.state.call_id,
        # ... all booking details ...
    )
    
    if not result.success:
        return False, None, {'error': f"Booking failed: {result.error}"}
    
    manager.state.booking_ref = result.booking_ref
    
    # 🔥 NEW: Export to Google Sheets (async, non-blocking)
    BookingWorkflowOrchestrator._export_to_google_sheets_async(
        result.to_dict() if hasattr(result, 'to_dict') else result.details,
        manager
    )
    
    logger.info(f"✅ Booking persisted and Google Sheets export triggered")
    logger.info(f"   Booking Ref: {result.booking_ref}")
    
    return True, result.booking_ref, result.details
```

### 3. Response Type Validation

```python
# When about to send ANY response, validate it's allowed
from src.core.booking_workflow_manager import BookingWorkflowManager

booking_mgr = BookingWorkflowManager.get_or_create(call_id)

# Check if response type allowed
allowed, reason = booking_mgr.should_allow_response("booking_question")

if not allowed:
    logger.warning(f"Response blocked: {reason}")
    # Return silence or error message instead
    return error_response

# Response is allowed, proceed
await synthesize_and_send(response_text, response_type)
```

---

## Component Integration Map

```
ReceptionistFlow
├─ Detects booking intent
├─ Activates BookingWorkflowManager
│  ├─ Activates BookingWorkflowGuard
│  └─ Initializes ResponseDeduplicationGuard
│
├─ For each turn:
│  ├─ Check BookingWorkflowGuard.should_allow_response()
│  ├─ Process with BookingWorkflowOrchestrator
│  ├─ Track with ResponseDeduplicationGuard
│  └─ Log with BookingConversationLogger
│
└─ On completion:
   ├─ Call BookingWorkflowOrchestrator.confirm_and_persist_booking()
   │  ├─ Save to database
   │  └─ Trigger GoogleSheetsBookingExporter (async)
   ├─ Update BookingWorkflowGuard state to COMPLETE
   ├─ Send booking confirmation
   └─ Cleanup and end call
```

---

## Key Integration Points

### 1. Intent Detection → Booking Activation

```python
# In conversation_orchestrator.py or early_intent_classifier.py
booking_keywords = {
    'en': ['book', 'appointment', 'schedule', 'test', 'package', 'want', 'need'],
    'hi': ['बुक', 'अपॉइंटमेंट', 'टेस्ट', 'चाहते'],
    'bn': ['বুক', 'অ্যাপয়েন্টমেন্ট', 'পরীক্ষা']
}

if any(kw in customer_input.lower() for kw in booking_keywords.get(language)):
    # Activate booking workflow
    booking_mgr.activate_booking()
    # Now ALL responses must be booking-related until completion
```

### 2. Field Extraction → Response Deduplication

```python
# In booking_context_manager.py
@staticmethod
def extract_field_from_response(
    booking_manager,
    caller_response,
    language,
    dedup_guard=None  # Pass the guard
):
    # Try to extract
    field_value = extract_value(caller_response, booking_manager.get_next_field_to_collect())
    
    if field_value is None:
        # Failed extraction
        if dedup_guard:
            dedup_guard.record_failed_response(caller_response, reason="extraction_failed")
            
            # Should we try again with different wording?
            if dedup_guard.field_attempt_count < 3:
                alt_wording = dedup_guard.get_alternative_wording(field_name, dedup_guard.field_attempt_count + 1)
                # Ask again with alternative wording
            else:
                # Escalate to human
                return {'escalate_to_human': True}
    
    return field_value
```

### 3. Booking Completion → Google Sheets Export

```python
# In booking_workflow_orchestrator.py
def _export_to_google_sheets_async(booking_details, manager):
    """Background export - doesn't block response"""
    
    def export_in_background():
        # Prepare data
        export_data = GoogleSheetsBookingExporter.prepare_booking_export_data(
            booking_details=booking_details,
            manager=manager
        )
        
        # Create exporter
        exporter = GoogleSheetsBookingExporter(
            webhook_url=Config.GOOGLE_SHEETS_WEBHOOK_URL
        )
        
        # Export (async)
        loop = asyncio.new_event_loop()
        success = loop.run_until_complete(exporter.export_booking(export_data))
        
        if success:
            logger.info(f"✅ Booked in Google Sheets: {booking_details['booking_ref']}")
        else:
            logger.warning(f"⚠️ Failed to export to Google Sheets")
    
    # Start in background thread
    thread = Thread(target=export_in_background, daemon=True)
    thread.start()
```

---

## Testing Your Integration

### Unit Tests
```bash
pytest tests/test_booking_workflow_integration.py -v
```

### Manual Integration Test

1. **Booking Happy Path**
   ```
   Input: "I want to book a blood test"
   ✅ Workflow locks
   ✅ Questions asked sequentially
   ✅ Each turn logged
   ✅ Booking saved to DB
   ✅ Exported to Google Sheets
   ✅ Only completion message sent
   ```

2. **Repeated Question Prevention**
   ```
   Input: "I want a blood test"
   System: "Which blood test?"
   Input: "not sure" (invalid)
   System: (Alternative wording) "We offer basic panel, complete panel..."
   ✅ Different wording used
   ✅ Not exact same question
   ```

3. **Response Blocking**
   ```
   During active booking:
   - Try to send "general_info" → BLOCKED ❌
   - Try to send "booking_question" → ALLOWED ✅
   - Try to send "greeting" → BLOCKED ❌
   ```

4. **Google Sheets Export**
   ```
   After booking completes:
   - Check Google Sheet
   ✅ New row appears with booking data
   ✅ All fields populated
   ✅ Date/time formatted correctly
   ✅ Amount calculated correctly
   ```

---

## Configuration Checklist

- [ ] Google Sheets webhook URL set in .env
- [ ] Database migrations run (call_logs, call_turns tables exist)
- [ ] Redis connection configured
- [ ] Booking fields defined in BookingStateManager
- [ ] Service matching configured
- [ ] Slot query service working
- [ ] TTS service functional

---

## Monitoring & Alerts

### Key Metrics to Track
1. **Booking Success Rate**: Completed bookings / Initiated bookings
2. **Abandonment Rate**: Abandoned bookings / Initiated bookings
3. **Escalation Rate**: Escalations to human / Field collection attempts
4. **Google Sheets Sync**: Failed exports vs successful exports
5. **Conversation Turns**: Average turns per booking, max turns reached count

### Logs to Monitor
```bash
# Watch for booking workflow issues
tail -f logs/*.log | grep "BookingGuard\|DedupeGuard\|GSheetsExport"

# Count successful bookings per hour
grep "BOOKING WORKFLOW COMPLETED" logs/*.log | wc -l

# Find escalations
grep "ESCALATION REQUIRED" logs/*.log

# Check export failures
grep "Failed to export to Google Sheets" logs/*.log
```

---

## Troubleshooting Guide

### Problem: Same response repeating
**Solution**: Verify booking workflow is activating
```python
# Check logs for:
[BookingGuard] 🔒 BOOKING WORKFLOW ACTIVATED
# If not present, booking intent not detected
```

### Problem: Questions asked with identical wording
**Solution**: Verify ResponseDeduplicationGuard is tracking
```python
# Check logs for:
[DedupeGuard] 📝 Question recorded
# If not present, guard not being called
```

### Problem: Booking not appearing in Google Sheets
**Solution**: Verify export is triggered
```python
# Check logs for:
[BookingOrch] 🚀 Background Google Sheets export thread started
# If not present, _export_to_google_sheets_async not called

# Check webhook logs:
POST /webhook - Status 200
# If not 200, webhook failing
```

### Problem: Conversation not in database
**Solution**: Verify logger is called
```python
# Check logs for:
[BookingLogger] 📝 Turn logged
# If not present, logger not being called
```

---

## Example: Complete Integration Flow

```python
# 1. Customer calls
call_id = "call_20261217_001"
language = "en"

# 2. Initialize receptionist with booking manager
receptionist = ReceptionistFlow(call_id, language)
booking_mgr = BookingWorkflowManager(call_id, language)

# 3. Customer: "I want to book a blood test"
response1 = await receptionist.process_customer_response(
    "I want to book a blood test"
)
# 🔥 Booking detected
# booking_mgr.activate_booking()
# WorkflowGuard state: ACTIVE
# Response: "Great! Which blood test would you like?"

# 4. Customer: "Basic panel"
response2 = await receptionist.process_customer_response("basic panel")
# ✅ Service extracted
# 📝 Logged to call_turns table
# Response: "Perfect! What date would you prefer?"

# 5. Customer: "December 20"
response3 = await receptionist.process_customer_response("december 20")
# ✅ Date extracted
# Response: "What time?"

# 6. Customer: "10 AM"
response4 = await receptionist.process_customer_response("10 am")
# ✅ Time extracted
# Response: "Home or center?"

# 7. Customer: "Center"
response5 = await receptionist.process_customer_response("center")
# ✅ Collection mode selected
# 🛡️ All fields collected
# BookingWorkflowOrchestrator.confirm_and_persist_booking()
#   ├─ Save to bookings table
#   ├─ Save patient record
#   ├─ Reserve slot
#   ├─ Trigger Google Sheets export (async)
#   └─ Return booking reference

# WorkflowGuard state: COMPLETE
# Response: "Your booking is confirmed! Reference: APL-1-ABC123"

# 8. Try to send another response
allowed, reason = booking_mgr.should_allow_response("general_info")
# ❌ Blocked! Reason: "booking_workflow_locked"

# 9. Call ends
booking_mgr.cleanup()
# 🧹 Final logs written
# ✅ Google Sheets export completed (in background)
```

---

## Migration Path

If you have existing bookings in legacy format:

```python
# In a migration script
from src.services.booking_conversation_logger import BookingConversationLogger

# For each legacy booking, recreate the conversation history
for call_id, turns in legacy_calls.items():
    for turn in turns:
        BookingConversationLogger.log_booking_turn(
            call_id=call_id,
            turn_number=turn['turn_num'],
            caller_text=turn['caller'],
            agent_text=turn['agent'],
            query_type=turn['type'],
            language=turn['language']
        )
    
    # Export to Google Sheets
    # ... (if needed)
```

---

## Support & Questions

For issues or questions:
1. Check BOOKING_WORKFLOW_FIX_VERIFICATION.md for detailed explanation
2. Review tests in tests/test_booking_workflow_integration.py
3. Check component source code for inline documentation
4. Monitor logs for error messages with [Component] prefix

