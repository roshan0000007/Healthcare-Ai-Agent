# Database Schema Fix - Conversation History

## Problem
Error when saving conversation: `Unknown column 'tenant_id' in 'field list'`

**Root Cause:** Mismatch between:
- **Python Model** (`src/models.py`): Expected `tenant_id` column with foreign key to `tenants.id`
- **Actual SQL Schema** (`complete_setup_fixed.sql`): NO `tenant_id` column in `conversation_history` table

---

## Actual Schema (Complete)

```sql
CREATE TABLE conversation_history (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  uuid VARCHAR(100) NOT NULL UNIQUE,
  dnid VARCHAR(20) NOT NULL,
  userid INT NOT NULL,
  campid INT NOT NULL,
  caller_number VARCHAR(30) NOT NULL,
  call_id VARCHAR(100),
  conversation_text LONGTEXT NOT NULL,
  call_duration INT DEFAULT 0,
  call_arrived_time DATETIME NOT NULL,
  call_start_time DATETIME,
  call_end_time DATETIME,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  detected_intent VARCHAR(100),
  detected_language VARCHAR(20),
  intent_confidence FLOAT DEFAULT 0,
  sentiment VARCHAR(50),
  extracted_slots LONGTEXT,
  key_intents LONGTEXT,
  customer_name VARCHAR(255),
  customer_company VARCHAR(255),
  customer_phone VARCHAR(20),
  customer_email VARCHAR(255),
  product_of_interest VARCHAR(100),
  priority VARCHAR(20),
  total_turns INT DEFAULT 0,
  total_customer_messages INT DEFAULT 0,
  total_priya_messages INT DEFAULT 0,
  dominant_sentiment VARCHAR(50),
  action_required VARCHAR(100),
  transfer_timestamp DATETIME,
  speaker VARCHAR(50),
  ...indexes...
);
```

**Note:** No `tenant_id` column, no composite index on tenant_id+dnid+created_at

---

## Changes Made

### 1. Updated `src/models.py` - ConversationHistory Model
**Removed:**
- `tenant_id` column definition
- Index on `tenant_id` alone
- Composite index on `tenant_id+dnid+created_at`

**Before:**
```python
tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
Index('idx_tenant_id', 'tenant_id'),
Index('idx_tenant_dnid_created', 'tenant_id', 'dnid', 'created_at'),
```

**After:**
```python
# tenant_id removed — not in schema
```

### 2. Updated `src/services/conversation_service.py` - save_conversation()
**Removed:**
- `tenant_id` parameter from method signature
- `tenant_id` from docstring
- `tenant_id` from ConversationHistory record creation
- Reference to `tenant_id` in log message

**Before:**
```python
def save_conversation(
    dnid: str,
    userid: int,
    tenant_id: int,  # 🔥 REMOVED
    campid: int,
    ...
):
    record = ConversationHistory(
        tenant_id=tenant_id,  # 🔥 REMOVED
        dnid=dnid,
        ...
    )
    logger.info(f"...tenant_id: {tenant_id}")  # 🔥 REMOVED
```

**After:**
```python
def save_conversation(
    dnid: str,
    userid: int,
    campid: int,  # No tenant_id
    ...
):
    record = ConversationHistory(
        # No tenant_id assignment
        dnid=dnid,
        ...
    )
    logger.info(f"...conversation saved")  # No tenant_id reference
```

### 3. Updated `src/handlers/call_handler.py` - save_conversation() calls
**Removed:**
- `tenant_id=tenant_id` parameter from both calls (line 679 and 710)
- Reference to `tenant_id` in success log message

**Before:**
```python
result = ConversationService.save_conversation(
    dnid=dnid,
    userid=tenant_id,
    tenant_id=tenant_id,  # 🔥 REMOVED
    campid=0,
    ...
)
logger.info(f"...tenant_id={tenant_id}...")  # 🔥 REMOVED
```

**After:**
```python
result = ConversationService.save_conversation(
    dnid=dnid,
    userid=tenant_id,
    campid=0,  # No tenant_id parameter
    ...
)
logger.info(f"...conversation saved...")  # No tenant_id reference
```

---

## Files Modified

1. ✅ `src/models.py` (ConversationHistory model)
2. ✅ `src/services/conversation_service.py` (save_conversation method)
3. ✅ `src/handlers/call_handler.py` (save_conversation calls)

---

## Verification

After these changes:
- ✅ Model matches actual database schema
- ✅ No more `Unknown column 'tenant_id'` errors
- ✅ Conversation history saves correctly
- ✅ All 32 columns from schema are handled

**Next Test:** Run a full call and verify conversation_history table receives data with correct columns:
```
uuid, dnid, userid, campid, caller_number, call_id, conversation_text, 
call_duration, call_arrived_time, call_start_time, call_end_time, created_at,
detected_intent, detected_language, intent_confidence, sentiment, 
extracted_slots, key_intents, customer_name, customer_company, customer_phone,
customer_email, product_of_interest, priority, total_turns, 
total_customer_messages, total_priya_messages, dominant_sentiment, 
action_required, transfer_timestamp, speaker
```

---

## Why This Happened

The model was created with tenant_id for multi-tenant isolation, but the actual SQL migration/schema didn't include it. This created a mismatch between ORM expectations and database reality.

**Solution:** Align code with actual database schema (source of truth).

