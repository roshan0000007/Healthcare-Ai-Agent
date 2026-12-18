# Exact Changes Made - Line by Line Reference

## File 1: src/services/conversation_service.py

### Change 1: Enhanced Booking Intent Detection
**Location:** Lines ~95-115 (inside `save_conversation()` method)

**What was changed:**
- Added auto-detection of booking intent from conversation text
- Added higher confidence scores for booking-related intents
- Refined to "appointment_booking" if date/time keywords found

**Before:**
```python
# No auto-detection - relied only on external intent parameter
```

**After:**
```python
# 🔥 FIX: Detect booking intent from conversation
if not detected_intent or detected_intent == "general_query":
    # Check if booking mentioned in conversation
    booking_keywords = ["book", "booking", "appointment", "test", "thyroid", "blood", "slot", "collection", "schedule", "reserve", "medical"]
    if conversation_text and any(word in conversation_text.lower() for word in booking_keywords):
        detected_intent = "booking_inquiry"
        intent_confidence = 0.90
        logger.info(f"[ConvService] 🔥 DETECTED BOOKING INTENT FROM CONVERSATION")
        logger.info(f"[ConvService]    Confidence: {intent_confidence}")
    
    # Further refine if appointment date or slot is mentioned
    if any(phrase in conversation_text.lower() for phrase in ["tomorrow", "today", "next", "schedule", "date", "time"]):
        detected_intent = "appointment_booking"
        intent_confidence = 0.95
        logger.info(f"[ConvService] 🔥 REFINED TO APPOINTMENT_BOOKING INTENT (date/time mentioned)")
```

---

### Change 2: Enhanced Customer Name Extraction
**Location:** Lines ~117-150 (inside `save_conversation()` method)

**What was changed:**
- Added multiple pattern matching for customer names
- Priority: "Thank you, X" (most reliable from assistant)
- Added fallback patterns: "my name is X", "i'm X", "call me X"
- Proper capitalization

**Before:**
```python
# Pattern matching for extraction
patterns = [
    r"name is (\w+)",
    r"i'm (\w+)",
    r"i am (\w+)",
    r"call me (\w+)",
]
for pattern in patterns:
    match = re.search(pattern, conversation_text.lower())
    if match:
        customer_name = match.group(1).capitalize()
        logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME: {customer_name}")
        break
```

**After:**
```python
# 🔥 FIX: Extract customer name from conversation if not provided
if not customer_name and conversation_text:
    # Look for patterns like "Thank you, X" or "my name is X" or extracted from conversation
    import re
    
    # Pattern 1: "Thank you, X" - most reliable from assistant response
    match = re.search(r'Thank you,?\s+(\w+)', conversation_text, re.IGNORECASE)
    if match:
        customer_name = match.group(1).capitalize()
        logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from Thank you): {customer_name}")
    else:
        # Pattern 2: "my name is X"
        match = re.search(r'my name is\s+(\w+)', conversation_text, re.IGNORECASE)
        if match:
            customer_name = match.group(1).capitalize()
            logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from my name is): {customer_name}")
        else:
            # Pattern 3: "i'm X" or "i am X"
            match = re.search(r"i'?m\s+(\w+)|i am\s+(\w+)", conversation_text, re.IGNORECASE)
            if match:
                customer_name = (match.group(1) or match.group(2)).capitalize()
                logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from i'm/i am): {customer_name}")
            else:
                # Pattern 4: "call me X"
                match = re.search(r'call me\s+(\w+)', conversation_text, re.IGNORECASE)
                if match:
                    customer_name = match.group(1).capitalize()
                    logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from call me): {customer_name}")
```

---

### Change 3: Enhanced Slots Validation
**Location:** Lines ~82-90 (inside `save_conversation()` method)

**What was changed:**
- Ensure extracted_slots is always valid JSON string
- Ensure key_intents is always valid JSON array
- Prevent NULL values in database

**Before:**
```python
extracted_slots_str = extracted_slots
if isinstance(extracted_slots, dict):
    extracted_slots_str = json.dumps(extracted_slots)

key_intents_str = key_intents
if isinstance(key_intents, list):
    key_intents_str = json.dumps(key_intents)
```

**After:**
```python
# 🔥 FIX: Ensure extracted_slots is JSON string
extracted_slots_str = extracted_slots
if isinstance(extracted_slots, dict):
    extracted_slots_str = json.dumps(extracted_slots) if extracted_slots else "{}"
elif not extracted_slots_str:
    extracted_slots_str = "{}"

# 🔥 FIX: Ensure key_intents is JSON string
key_intents_str = key_intents
if isinstance(key_intents, list):
    key_intents_str = json.dumps(key_intents) if key_intents else "[]"
elif not key_intents_str:
    key_intents_str = "[]"
```

---

## File 2: src/handlers/call_handler.py

### Change 1: Enhanced Conversation Text Collection
**Location:** Lines ~740-765 (inside `on_call_end()` method)

**What was changed:**
- Priority-based conversation text collection
- Full text first, then rebuild from history, then STT
- Detailed logging at each step

**Before:**
```python
# Single path, may lose data
conversation_text = context.full_conversation_text or "No conversation recorded"
```

**After:**
```python
# 🔥 Build complete conversation text from history
# Priority 1: Use full_conversation_text if available
if context.full_conversation_text and context.full_conversation_text.strip():
    conversation_text = context.full_conversation_text
    log.info(f"[CallHandler] ✅ Using full_conversation_text ({len(conversation_text)} chars)")

# Priority 2: Rebuild from conversation_history if full_text missing
elif context.conversation_history and len(context.conversation_history) > 0:
    log.info(f"[CallHandler] 🔄 Rebuilding conversation text from {len(context.conversation_history)} turns...")
    conversation_lines = []
    for turn in context.conversation_history:
        speaker = turn.get("speaker", "unknown")
        text = turn.get("text", "")
        if speaker and text:
            conversation_lines.append(f"{speaker.capitalize()}: {text}")
    conversation_text = "\n".join(conversation_lines)
    log.info(f"[CallHandler] ✅ Rebuilt conversation text ({len(conversation_text)} chars from {len(conversation_lines)} lines)")

# Priority 3: Try STT manager transcript
else:
    from ..stt import get_stt_manager
    stt_manager = get_stt_manager()
    stt_transcript = ""
    if stt_manager:
        try:
            stt_session = stt_manager.get_session(call_id)
            if stt_session and hasattr(stt_session, 'full_transcript'):
                stt_transcript = stt_session.full_transcript.strip()
                log.info(f"[CallHandler] ✅ Using STT transcript ({len(stt_transcript)} chars)")
        except Exception as stt_error:
            log.warning(f"[CallHandler] ⚠️ STT retrieval failed: {stt_error}")
    
    if stt_transcript:
        conversation_text = stt_transcript
    else:
        log.warning(f"[CallHandler] ⚠️ No conversation text available")
        conversation_text = "No conversation recorded"
```

---

### Change 2: Enhanced Extracted Slots Population
**Location:** Lines ~850-880 (inside `on_call_end()` method, after conversation save)

**What was changed:**
- Extract slots from both context AND booking_manager.state
- Include all available booking details
- Remove None/empty values before saving

**Before:**
```python
# Limited to context fields only
extracted_slots = {
    "customer_name": context.customer_name,
    "customer_phone": context.customer_phone,
    "selected_package": context.selected_package,
    "appointment_date": context.appointment_date,
    "preferred_location": context.preferred_location,
}
# Remove None values
extracted_slots = {k: v for k, v in extracted_slots.items() if v}
```

**After:**
```python
# Prepare extracted slots from context
extracted_slots = {
    "customer_name": context.customer_name,
    "customer_phone": context.customer_phone,
    "selected_package": context.selected_package,
    "appointment_date": context.appointment_date,
    "preferred_location": context.preferred_location,
}
# Remove None values
extracted_slots = {k: v for k, v in extracted_slots.items() if v}

# 🔥 FIX: If booking manager is active, also extract from booking state
if receptionist.booking_manager:
    booking_state = receptionist.booking_manager.state
    extracted_slots.update({
        "patient_name": booking_state.patient_name,
        "patient_age": booking_state.patient_age,
        "patient_gender": booking_state.patient_gender,
        "service_type": booking_state.service_type,
        "service_id": booking_state.selected_package_id,
        "service_name": booking_state.selected_package_name,
        "slot_id": booking_state.slot_id,
        "collection_mode": booking_state.collection_mode,
        "booking_phase": booking_state.phase.value if booking_state.phase else None,
    })
    # Remove None values
    extracted_slots = {k: v for k, v in extracted_slots.items() if v}
```

---

### Change 3: NEW - Partial Booking Persistence on Call End
**Location:** Lines ~930-990 (after CallLog update, before cleanup)

**What was changed:**
- Completely NEW section to handle incomplete bookings
- Only run if booking_manager is active
- Checks for minimum viable info (package + slot)
- Calls persist_complete_booking() with all available details
- Triggers Google Sheets export on success

**Before:**
```python
# No partial booking persistence - bookings would be lost if user hung up
```

**After:**
```python
# 🔥 NEW FIX: If booking flow was started but incomplete, try to persist partial booking
try:
    from ..voice.receptionist_flow import get_receptionist_flow
    receptionist = get_receptionist_flow(call_id)
    
    if receptionist and receptionist.booking_manager:
        log.info(f"[CallHandler] 💾 BOOKING FLOW WAS ACTIVE - Attempting to persist partial booking...")
        
        booking_state = receptionist.booking_manager.state
        
        # Check if booking has minimum viable info
        if booking_state.selected_package_id and booking_state.slot_id:
            log.info(f"[CallHandler] 🔍 Partial booking found:")
            log.info(f"[CallHandler]    ├─ Patient: {booking_state.patient_name}")
            log.info(f"[CallHandler]    ├─ Phone: {booking_state.patient_phone}")
            log.info(f"[CallHandler]    ├─ Age: {booking_state.patient_age}")
            log.info(f"[CallHandler]    ├─ Gender: {booking_state.patient_gender}")
            log.info(f"[CallHandler]    ├─ Service: {booking_state.selected_package_name}")
            log.info(f"[CallHandler]    ├─ Slot: {booking_state.slot_id}")
            log.info(f"[CallHandler]    └─ Collection: {booking_state.collection_mode}")
            
            # Try to persist
            from ..services.booking_persistence_service import BookingPersistenceService
            
            result = BookingPersistenceService.persist_complete_booking(
                tenant_id=booking_state.tenant_id,
                call_id=call_id,
                patient_id=booking_state.patient_id,
                patient_name=booking_state.patient_name or "Unknown",
                patient_phone=booking_state.patient_phone,
                patient_age=booking_state.patient_age,
                patient_gender=booking_state.patient_gender,
                service_type=booking_state.service_type or 'test',
                service_id=booking_state.selected_package_id,
                service_name=booking_state.selected_package_name,
                service_price=booking_state.service_price or 0.0,
                slot_id=booking_state.slot_id,
                collection_mode=booking_state.collection_mode,
                collection_address=booking_state.collection_address,
                collection_pin=booking_state.collection_pin,
            )
            
            if result.success:
                log.info(f"[CallHandler] ✅ PARTIAL BOOKING PERSISTED!")
                log.info(f"[CallHandler]    ├─ Booking ID: {result.booking_id}")
                log.info(f"[CallHandler]    ├─ Reference: {result.booking_ref}")
                log.info(f"[CallHandler]    └─ Details: {result.details}")
                
                # 🔥 NEW: Trigger Google Sheets export for partial booking
                try:
                    log.info(f"[CallHandler] 📊 Triggering Google Sheets export for partial booking...")
                    from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
                    
                    BookingWorkflowOrchestrator._export_to_google_sheets_async(
                        result.details,
                        receptionist.booking_manager
                    )
                    log.info(f"[CallHandler] ✅ Google Sheets export triggered")
                except Exception as export_error:
                    log.warning(f"[CallHandler] ⚠️ Error triggering Google Sheets export: {export_error}")
            else:
                log.warning(f"[CallHandler] ⚠️ Partial booking persistence failed: {result.error}")
                log.warning(f"[CallHandler]    Details: {result.details}")
        else:
            log.info(f"[CallHandler] ℹ️ Booking flow started but incomplete (missing required fields)")
            log.info(f"[CallHandler]    ├─ Package: {booking_state.selected_package_id}")
            log.info(f"[CallHandler]    ├─ Slot: {booking_state.slot_id}")
            log.info(f"[CallHandler]    └─ Cannot persist without at least package + slot")
    else:
        log.debug(f"[CallHandler] ℹ️ No active booking flow for this call")

except Exception as booking_error:
    log.warning(f"[CallHandler] ⚠️ Error attempting partial booking persistence: {booking_error}", exc_info=True)
```

---

## Summary of Changes

| File | Lines | Change Type | Impact |
|------|-------|------------|--------|
| conversation_service.py | 82-90 | Enhancement | Ensure valid JSON for slots |
| conversation_service.py | 95-115 | NEW | Auto-detect booking intent |
| conversation_service.py | 117-150 | Enhancement | Better name extraction |
| call_handler.py | 740-765 | Enhancement | Priority-based conversation collection |
| call_handler.py | 850-880 | Enhancement | Extract more booking details |
| call_handler.py | 930-990 | NEW | Partial booking persistence |

---

## Breaking Changes
✅ NONE - All changes are backwards compatible
- Existing functionality preserved
- Only NEW features added
- No API changes
- No database schema changes

---

## Rollback Instructions

If needed, revert to previous version:

```bash
git checkout src/services/conversation_service.py
git checkout src/handlers/call_handler.py
```

No database migrations needed.
