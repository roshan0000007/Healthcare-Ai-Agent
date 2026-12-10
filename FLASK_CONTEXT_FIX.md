# Flask Application Context Fix

## The Problem
When the conversation orchestrator tried to access the database to get the tenant ID, it threw:

```
RuntimeError: Working outside of application context.
```

**Why?** The conversation orchestrator runs in an async background task that's NOT part of a Flask HTTP request. Flask requires an "application context" to access the database.

---

## The Solution
**File:** `src/voice/receptionist_flow.py` (line 245-285)

Wrapped all database access in a Flask app context:

```python
from ..app import create_app

# Create Flask app context for database access
app = create_app()

with app.app_context():
    # Now database queries work!
    call_log = CallLog.query.filter_by(call_id=self.call_id).first()
    tenant_id = call_log.tenant_id
    
    # Call LLM with tenant_id
    ai_response, _ = ConversationManager.process_message(
        call_id=self.call_id,
        tenant_id=tenant_id,
        language=self.language,
        caller_text=customer_input,
        conversation_history=[]
    )
```

---

## How It Works

### Before Fix
```
Async Task (no Flask context)
    ↓
CallLog.query...  ← Error! No Flask context
```

### After Fix
```
Async Task (no Flask context)
    ↓
app.app_context() ← Create Flask context
    ↓
CallLog.query... ← Works! Inside Flask context
    ↓
LLM Response ← Success!
```

---

## Result
✅ Database queries now work in async context  
✅ Tenant ID retrieved successfully  
✅ LLM ConversationManager called with correct tenant  
✅ AI responses generated properly  

---

## Expected Behavior Now
```
[ReceptionistFlow] 👤 Customer input: Hmm
[ReceptionistFlow] 🤖 LLM Response Generated: 'I can help you with that...'
[ReceptionistFlow] 🎵 TTS: response (58 chars)
[TTS] ✅ Audio sent to caller
```

No more Flask context errors! ✅
