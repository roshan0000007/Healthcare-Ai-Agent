# Database Module

Database initialization, schema definition, and utility functions for AI Agent backend.

## Overview

This module handles all database-related operations including:
- Table schema definitions (14 tables)
- Database initialization
- Utility functions for database operations
- Data validation

## Files

### `__init__.py`
Package initialization file for the database module.

### `schema.py`
Defines all database table schemas:
- **tenant** - Multi-tenant configuration
- **test** - Blood test catalog
- **test_alias** - Test name variations
- **test_relation** - Test relationships
- **package** - Test packages
- **package_item** - Package contents
- **slot** - Booking slots
- **patient** - Patient records
- **call_log** - Call history
- **booking** - Booking records
- **booking_item** - Booking items
- **knowledge_base** - Healthcare knowledge
- **conversation** - Chat history
- **configuration** - System settings

### `utils.py`
Utility functions:
- Phone/PIN validation
- Booking reference generation
- Amount calculation
- Slot management
- Fasting requirements
- Status descriptions

### `init_db.py`
Database initialization functions:
- `init_database()` - Create all tables
- `drop_database()` - Drop all tables
- `reset_database()` - Drop and recreate
- `verify_database()` - Check database integrity
- `get_table_info()` - Get table statistics

## Table Schemas

### 1. Tenant (Multi-Tenant)
```sql
id (PRIMARY KEY)
name
did (DID number)
greeting_en, greeting_hi, greeting_bn
closing_en, closing_hi, closing_bn
status
created_at, updated_at
```

### 2. Test (Blood Test Catalog)
```sql
id (PRIMARY KEY)
tenant_id (FOREIGN KEY)
code
name_en, name_hi, name_bn
price
fasting_required, fasting_hours
prep_instructions_en, prep_instructions_hi, prep_instructions_bn
collection_type
active
created_at
```

### 3. Test Alias (Name Variations)
```sql
id (PRIMARY KEY)
test_id (FOREIGN KEY)
alias_en, alias_hi, alias_bn
created_at
```

### 4. Test Relation (Recommendations)
```sql
id (PRIMARY KEY)
test_id (FOREIGN KEY)
related_test_id (FOREIGN KEY)
relation_type
created_at
```

### 5. Package (Test Packages)
```sql
id (PRIMARY KEY)
tenant_id (FOREIGN KEY)
code
name_en, name_hi, name_bn
description_en, description_hi, description_bn
price
recommended_for_en, recommended_for_hi, recommended_for_bn
active
created_at
```

### 6. Package Item (Package Contents)
```sql
id (PRIMARY KEY)
package_id (FOREIGN KEY)
test_id (FOREIGN KEY)
created_at
```

### 7. Slot (Booking Slots)
```sql
id (PRIMARY KEY)
tenant_id (FOREIGN KEY)
slot_date
slot_time
collection_type
available_count
booked_count
active
created_at
```

### 8. Patient (Patient Records)
```sql
id (PRIMARY KEY)
phone (UNIQUE)
name
age
gender
email
address
pin_code
city
created_at, updated_at
```

### 9. Call Log (Call History)
```sql
id (PRIMARY KEY)
call_id (UNIQUE)
tenant_id (FOREIGN KEY)
phone
language
status
duration_seconds
notes
created_at
ended_at
```

### 10. Booking (Booking Records)
```sql
id (PRIMARY KEY)
booking_ref (UNIQUE)
tenant_id (FOREIGN KEY)
call_id (FOREIGN KEY)
patient_id (FOREIGN KEY)
collection_mode
collection_address
collection_pin
slot_id (FOREIGN KEY)
total_amount
status
created_at, updated_at
```

### 11. Booking Item (Booking Items)
```sql
id (PRIMARY KEY)
booking_id (FOREIGN KEY)
test_id (FOREIGN KEY)
package_id (FOREIGN KEY)
amount
created_at
```

### 12. Knowledge Base (Healthcare Knowledge)
```sql
id (PRIMARY KEY)
title_en, title_hi, title_bn
content_en, content_hi, content_bn
category
embedding (JSON)
created_at
```

### 13. Conversation (Chat History)
```sql
id (PRIMARY KEY)
call_id (FOREIGN KEY)
turn_number
user_input
agent_response
intent
language
created_at
```

### 14. Configuration (System Settings)
```sql
id (PRIMARY KEY)
key (UNIQUE)
value
description
updated_at
```

## Usage

### Initialize Database

```python
from src.app import app, db
from src.db.init_db import init_database

init_database(app, db)
```

### Verify Database

```python
from src.db.init_db import verify_database

status = verify_database(app, db)
print(status)
```

### Use Utilities

```python
from src.db.utils import (
    generate_booking_reference,
    validate_phone_number,
    calculate_booking_amount,
    get_slot_dates
)

# Generate booking ref
ref = generate_booking_reference(tenant_id=1)

# Validate phone
is_valid = validate_phone_number("9876543210")

# Calculate amount
total = calculate_booking_amount([{'price': 350}, {'price': 500}])

# Get available dates
dates = get_slot_dates(days_ahead=30)
```

## Database Connection

Connection string format:
```
mysql+pymysql://user:password@host:port/database
```

Default (from .env):
```
mysql+pymysql://root:Seatech@123@localhost:3306/apolloAi
```

## Multilingual Support

All text fields support 3 languages:
- **_en** - English
- **_hi** - Hindi (Devanagari)
- **_bn** - Bengali

## Key Features

✓ 14 comprehensive tables
✓ Multi-tenant support
✓ Multilingual content
✓ Relationship management
✓ Vector search ready (knowledge_base)
✓ Audit timestamps (created_at, updated_at)
✓ Foreign key constraints
✓ Automatic validation

## Best Practices

1. Always validate data before inserting
2. Use provided utility functions for formatting
3. Check availability before updating critical records
4. Maintain referential integrity
5. Use transactions for complex operations
6. Regular backups of database

## Troubleshooting

### "Table already exists"
- Clear existing database: `reset_database(app, db)`

### "Foreign key constraint failed"
- Ensure parent record exists before adding child
- Check cascade delete settings

### "Connection refused"
- Verify MySQL is running
- Check connection string in .env
- Verify host and port

## Statistics

| Component | Count |
|-----------|-------|
| Tables | 14 |
| Relationships | 20+ |
| Languages | 3 |
| Tenants | 2 |
| Supported Tests | 50+ |
| Packages | 5+ |

## Version

- **Version:** 1.0.0
- **Last Updated:** January 2024
- **Status:** Production Ready

---

**Database Module Documentation**
