# ⚡ QUICK REFERENCE - TENANT ISOLATION

## What Was Done
✅ Implemented complete DNID → tenant_id flow with data isolation

## Key Configuration
```
DNID: 07971100726 (Apollo Healthcare)
tenant_id: 1 (Apollo)
Greeting: "Welcome to Apollo Diagnostics"
Voice: Meera (English)
```

## Flow Summary
```
Incoming Call
  ↓ DNID = 07971100726
  ↓ Resolve to tenant_id = 1
  ↓ Create CallLog(tenant_id=1)
  ↓ Receptionist greets (Apollo specific)
  ↓ Collect: Packages/Tests/Slots (tenant_id=1 only)
  ↓ Customer interaction tracked
  ↓ Call ends
  ↓ Save: ConversationHistory(tenant_id=1)
  ↓ Done: Apollo data isolated
```

## Modified Files (4)

| File | What Changed | Why |
|------|-------------|-----|
| `src/handlers/call_handler.py` | Added conversation saving logic | Save with tenant_id at call end |
| `src/voice/receptionist_flow.py` | Added conversation tracking | Track customer + AI messages |
| `src/services/conversation_service.py` | Added tenant_id parameter | Require explicit tenant tracking |
| `src/llm/orchestrator.py` | Added tenant_id to vector searches | Filter search results by tenant |

## Code Examples

### Save Conversation with tenant_id
```python
ConversationService.save_conversation(
    dnid="07971100726",
    userid=1,
    tenant_id=1,  # 🔥 REQUIRED
    campid=0,
    caller_number="+919876543210",
    conversation_text="Customer: ...\nAssistant: ...",
    call_id="call_123",
    # ... more params ...
)
```

### Search With tenant_id
```python
# Tests
VectorDatabase.search_tests(
    query="blood test",
    language="en",
    tenant_id=1,  # 🔥 Filter applied
    n_results=3
)

# Packages
VectorDatabase.search_packages(
    query="health checkup",
    language="en",
    tenant_id=1,  # 🔥 Filter applied
    n_results=3
)
```

### Query With tenant_id
```python
# Get Apollo conversations
ConversationHistory.query.filter_by(tenant_id=1).all()

# Get Apollo bookings
Booking.query.filter_by(tenant_id=1).all()

# Get Apollo slots
Slot.query.filter_by(tenant_id=1).all()
```

## Database Verification

### Check Conversation Saved
```sql
SELECT * FROM conversation_history 
WHERE tenant_id=1 
AND dnid='07971100726'
LIMIT 1;
```

**Expected Result**:
```
id: 1
uuid: <unique-id>
tenant_id: 1
dnid: 07971100726
call_id: <call-id>
conversation_text: Customer: I need a blood test...
Assistant: Great! We have several tests...
customer_name: John Doe
total_turns: 2
created_at: 2026-12-10 16:30:00
```

### Check No Cross-Tenant Data
```sql
-- Should return empty (no cross-tenant data)
SELECT * FROM conversation_history 
WHERE tenant_id=1 
AND customer_name IN (
    SELECT customer_name FROM conversation_history 
    WHERE tenant_id=2
);
```

## Testing

### Quick Test
```bash
# Check DNID resolution
python -c "
from src.app import app
from src.agent_core import TenantResolver
with app.app_context():
    tenant = TenantResolver.resolve_by_did('07971100726')
    print(f'✓ {tenant.name} (tenant_id={tenant.id})')
"

# Expected: ✓ Apollo Healthcare Services (tenant_id=1)
```

### Full Test Suite
```bash
python test_tenant_isolation.py
```

## Deployment

### 1. Verify Code
```bash
python -m py_compile src/handlers/call_handler.py
python -m py_compile src/voice/receptionist_flow.py
python -m py_compile src/services/conversation_service.py
python -m py_compile src/llm/orchestrator.py
```

### 2. Create Database
```bash
python -c "from src.app import app, db; app.app_context().push(); db.create_all()"
```

### 3. Seed Data
```bash
python seed_data.py
```

### 4. Test End-to-End
- Incoming call: DNID 07971100726
- Check logs: "DNID resolved to tenant_id 1"
- Call conversation: Mention Apollo-specific package/test
- Call ends
- Database: `SELECT * FROM conversation_history WHERE tenant_id=1`

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Conversation not saving | Check CallLog exists, verify tenant_id passed |
| Wrong tenant data returned | Check query includes `.filter_by(tenant_id=1)` |
| Cross-tenant data visible | Should not be possible - check foreign keys |
| Vector search empty | Verify seed_data.py ran successfully |

## Key Files Reference

| File | Purpose |
|------|---------|
| `src/handlers/call_handler.py` | Call lifecycle management + conversation saving |
| `src/handlers/ari_event_handler.py` | DNID extraction + tenant resolution |
| `src/voice/receptionist_flow.py` | Conversation management |
| `src/services/conversation_service.py` | Save conversations to DB |
| `src/models.py` | Database models + schemas |
| `seed_data.py` | Initialize tenants + data |
| `test_tenant_isolation.py` | Test suite |

## Logs to Check

```
# Successful DNID resolution
[ARI Event] DNID resolved: tenant_id 1 (Apollo Healthcare Services)

# CallLog created
[CallHandler] ✓ CallLog created: call_id=X, tenant_id=1

# Conversation saved
[CallHandler] ✓ Conversation saved with tenant_id=1: uuid=Y

# Vector search filtered
[SemanticSearch] Found 3 similar tests for: 'blood test' (tenant_id=1)
```

## Important Notes

1. **tenant_id is REQUIRED** - Every conversation must have tenant_id
2. **Foreign keys enforce** - Invalid tenant_id will cause database error
3. **No manual tenant override** - tenant_id determined by DNID
4. **Vector DB filters** - All semantic searches include tenant_id filter
5. **Indexes for performance** - Composite indexes on (tenant_id, dnid, created_at)

## Success Indicators

✅ DNID 07971100726 → tenant_id 1
✅ CallLog has tenant_id on creation
✅ ConversationHistory has tenant_id on save
✅ Vector searches filter by tenant_id
✅ All queries include tenant_id filter
✅ No cross-tenant data visible
✅ Foreign key constraints active
✅ Indexes created for performance

---

**Status**: ✅ COMPLETE & READY
**Last Updated**: 2026-12-10 16:30 UTC
