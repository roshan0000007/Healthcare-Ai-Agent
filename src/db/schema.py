"""
Database Schema Definition
Defines all 14 database tables for AI Agent backend
"""

# ============================================================
# TABLE SCHEMAS
# ============================================================

TENANT_SCHEMA = {
    'table': 'tenants',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'name', 'type': 'VARCHAR(255)', 'nullable': False},
        {'name': 'did', 'type': 'VARCHAR(50)', 'unique': True, 'nullable': False},
        {'name': 'greeting_en', 'type': 'TEXT'},
        {'name': 'greeting_hi', 'type': 'TEXT'},
        {'name': 'greeting_bn', 'type': 'TEXT'},
        {'name': 'closing_en', 'type': 'TEXT'},
        {'name': 'closing_hi', 'type': 'TEXT'},
        {'name': 'closing_bn', 'type': 'TEXT'},
        {'name': 'status', 'type': 'VARCHAR(20)', 'default': 'active'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
        {'name': 'updated_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Multi-tenant configuration for Apollo and Suraksha'
}

TEST_SCHEMA = {
    'table': 'tests',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id'},
        {'name': 'code', 'type': 'VARCHAR(50)', 'nullable': False},
        {'name': 'name_en', 'type': 'VARCHAR(255)', 'nullable': False},
        {'name': 'name_hi', 'type': 'VARCHAR(255)'},
        {'name': 'name_bn', 'type': 'VARCHAR(255)'},
        {'name': 'price', 'type': 'DECIMAL(10,2)', 'nullable': False},
        {'name': 'fasting_required', 'type': 'BOOLEAN', 'default': False},
        {'name': 'fasting_hours', 'type': 'INTEGER'},
        {'name': 'prep_instructions_en', 'type': 'TEXT'},
        {'name': 'prep_instructions_hi', 'type': 'TEXT'},
        {'name': 'prep_instructions_bn', 'type': 'TEXT'},
        {'name': 'collection_type', 'type': 'VARCHAR(50)', 'default': 'blood'},
        {'name': 'active', 'type': 'BOOLEAN', 'default': True},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Blood test catalog with multilingual support'
}

TEST_ALIAS_SCHEMA = {
    'table': 'test_aliases',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'test_id', 'type': 'INTEGER', 'foreign_key': 'tests.id'},
        {'name': 'alias_en', 'type': 'VARCHAR(255)'},
        {'name': 'alias_hi', 'type': 'VARCHAR(255)'},
        {'name': 'alias_bn', 'type': 'VARCHAR(255)'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Test name variations and aliases (e.g., "sugar ki janch" → Blood Sugar)'
}

TEST_RELATION_SCHEMA = {
    'table': 'test_relations',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'test_id', 'type': 'INTEGER', 'foreign_key': 'tests.id'},
        {'name': 'related_test_id', 'type': 'INTEGER', 'foreign_key': 'tests.id'},
        {'name': 'relation_type', 'type': 'VARCHAR(50)'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Test recommendations and relationships'
}

PACKAGE_SCHEMA = {
    'table': 'packages',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id'},
        {'name': 'code', 'type': 'VARCHAR(50)', 'nullable': False},
        {'name': 'name_en', 'type': 'VARCHAR(255)', 'nullable': False},
        {'name': 'name_hi', 'type': 'VARCHAR(255)'},
        {'name': 'name_bn', 'type': 'VARCHAR(255)'},
        {'name': 'description_en', 'type': 'TEXT'},
        {'name': 'description_hi', 'type': 'TEXT'},
        {'name': 'description_bn', 'type': 'TEXT'},
        {'name': 'price', 'type': 'DECIMAL(10,2)', 'nullable': False},
        {'name': 'recommended_for_en', 'type': 'VARCHAR(255)'},
        {'name': 'recommended_for_hi', 'type': 'VARCHAR(255)'},
        {'name': 'recommended_for_bn', 'type': 'VARCHAR(255)'},
        {'name': 'service_type', 'type': 'ENUM(\'pathology\',\'radiology\',\'imaging\',\'general_info\',\'other\')', 'default': '\'pathology\''},
        {'name': 'active', 'type': 'BOOLEAN', 'default': True},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Test packages (Executive, Super, Regal, etc.)'
}

PACKAGE_ITEM_SCHEMA = {
    'table': 'package_items',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'package_id', 'type': 'INTEGER', 'foreign_key': 'packages.id'},
        {'name': 'test_id', 'type': 'INTEGER', 'foreign_key': 'tests.id'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Tests included in each package'
}

SLOT_SCHEMA = {
    'table': 'slots',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id'},
        {'name': 'slot_date', 'type': 'DATE', 'nullable': False},
        {'name': 'slot_time', 'type': 'TIME', 'nullable': False},
        {'name': 'collection_type', 'type': 'VARCHAR(50)'},
        {'name': 'available_count', 'type': 'INTEGER', 'default': 10},
        {'name': 'booked_count', 'type': 'INTEGER', 'default': 0},
        {'name': 'active', 'type': 'BOOLEAN', 'default': True},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Available booking time slots'
}

PATIENT_SCHEMA = {
    'table': 'patients',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id', 'nullable': False},  # 🔥 ADDED for multi-tenant isolation
        {'name': 'uhid', 'type': 'VARCHAR(50)', 'unique': True},  # 🔥 ADDED patient unique ID
        {'name': 'phone', 'type': 'VARCHAR(20)', 'nullable': False},  # Legacy field (kept for backward compat)
        {'name': 'mobile_e164', 'type': 'VARCHAR(20)'},  # 🔥 ADDED E164 format phone for standardization
        {'name': 'name', 'type': 'VARCHAR(255)', 'nullable': False},
        {'name': 'age', 'type': 'INTEGER'},
        {'name': 'gender', 'type': 'CHAR(1)'},
        {'name': 'email', 'type': 'VARCHAR(255)'},
        {'name': 'address', 'type': 'TEXT'},
        {'name': 'pin_code', 'type': 'VARCHAR(10)'},
        {'name': 'city', 'type': 'VARCHAR(100)'},
        {'name': 'active', 'type': 'BOOLEAN', 'default': True},  # 🔥 ADDED for soft delete
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
        {'name': 'updated_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Patient records with multi-tenant isolation'
}

CALL_LOG_SCHEMA = {
    'table': 'call_logs',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'call_id', 'type': 'VARCHAR(100)', 'unique': True, 'nullable': False},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id'},
        {'name': 'phone', 'type': 'VARCHAR(20)'},
        {'name': 'language', 'type': 'VARCHAR(10)', 'default': 'en'},
        {'name': 'status', 'type': 'VARCHAR(20)', 'default': 'initiated'},
        {'name': 'duration_seconds', 'type': 'INTEGER'},
        {'name': 'conversation_text', 'type': 'TEXT'},  # 🔥 PHASE 10: Store complete conversation from greeting to hangup
        {'name': 'notes', 'type': 'TEXT'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
        {'name': 'ended_at', 'type': 'TIMESTAMP'},
    ],
    'description': 'Call history and logs'
}

BOOKING_SCHEMA = {
    'table': 'bookings',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'booking_ref', 'type': 'VARCHAR(50)', 'unique': True, 'nullable': False},
        {'name': 'tenant_id', 'type': 'INTEGER', 'foreign_key': 'tenants.id'},
        {'name': 'call_id', 'type': 'VARCHAR(100)', 'foreign_key': 'call_logs.call_id'},
        {'name': 'patient_id', 'type': 'INTEGER', 'foreign_key': 'patients.id'},
        {'name': 'collection_mode', 'type': 'VARCHAR(20)', 'default': 'center'},
        {'name': 'collection_address', 'type': 'TEXT'},
        {'name': 'collection_pin', 'type': 'VARCHAR(10)'},
        {'name': 'slot_id', 'type': 'INTEGER', 'foreign_key': 'slots.id'},
        {'name': 'total_amount', 'type': 'DECIMAL(10,2)'},
        {'name': 'status', 'type': 'VARCHAR(20)', 'default': 'confirmed'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
        {'name': 'updated_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Booking records'
}

BOOKING_ITEM_SCHEMA = {
    'table': 'booking_items',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'booking_id', 'type': 'INTEGER', 'foreign_key': 'bookings.id'},
        {'name': 'test_id', 'type': 'INTEGER', 'foreign_key': 'tests.id'},
        {'name': 'package_id', 'type': 'INTEGER', 'foreign_key': 'packages.id'},
        {'name': 'amount', 'type': 'DECIMAL(10,2)'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Individual tests/packages in each booking'
}

KNOWLEDGE_BASE_SCHEMA = {
    'table': 'knowledge_base',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'title_en', 'type': 'VARCHAR(255)'},
        {'name': 'title_hi', 'type': 'VARCHAR(255)'},
        {'name': 'title_bn', 'type': 'VARCHAR(255)'},
        {'name': 'content_en', 'type': 'LONGTEXT'},
        {'name': 'content_hi', 'type': 'LONGTEXT'},
        {'name': 'content_bn', 'type': 'LONGTEXT'},
        {'name': 'category', 'type': 'VARCHAR(50)'},
        {'name': 'embedding', 'type': 'JSON'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Healthcare knowledge base for vector search'
}

CONVERSATION_SCHEMA = {
    'table': 'conversation',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'call_id', 'type': 'VARCHAR(100)', 'foreign_key': 'call_log.call_id'},
        {'name': 'turn_number', 'type': 'INTEGER'},
        {'name': 'user_input', 'type': 'TEXT'},
        {'name': 'agent_response', 'type': 'TEXT'},
        {'name': 'intent', 'type': 'VARCHAR(50)'},
        {'name': 'language', 'type': 'VARCHAR(10)'},
        {'name': 'created_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'Conversation history for each call'
}

CONFIGURATION_SCHEMA = {
    'table': 'configuration',
    'columns': [
        {'name': 'id', 'type': 'INTEGER', 'primary_key': True},
        {'name': 'key', 'type': 'VARCHAR(255)', 'unique': True, 'nullable': False},
        {'name': 'value', 'type': 'LONGTEXT'},
        {'name': 'description', 'type': 'TEXT'},
        {'name': 'updated_at', 'type': 'TIMESTAMP', 'default': 'CURRENT_TIMESTAMP'},
    ],
    'description': 'System configuration and settings'
}

# ============================================================
# ALL SCHEMAS
# ============================================================
ALL_SCHEMAS = [
    TENANT_SCHEMA,
    TEST_SCHEMA,
    TEST_ALIAS_SCHEMA,
    TEST_RELATION_SCHEMA,
    PACKAGE_SCHEMA,
    PACKAGE_ITEM_SCHEMA,
    SLOT_SCHEMA,
    PATIENT_SCHEMA,
    CALL_LOG_SCHEMA,
    BOOKING_SCHEMA,
    BOOKING_ITEM_SCHEMA,
    KNOWLEDGE_BASE_SCHEMA,
    CONVERSATION_SCHEMA,
    CONFIGURATION_SCHEMA,
]

def get_create_table_sql(schema):
    """Generate CREATE TABLE SQL from schema"""
    table_name = schema['table']
    columns = schema['columns']
    
    sql_parts = [f"CREATE TABLE IF NOT EXISTS {table_name} ("]
    
    for col in columns:
        col_def = f"  {col['name']} {col['type']}"
        
        if col.get('primary_key'):
            col_def += " PRIMARY KEY AUTO_INCREMENT"
        elif col.get('unique'):
            col_def += " UNIQUE"
            
        if not col.get('nullable', True):
            col_def += " NOT NULL"
        elif col.get('nullable') == False:
            col_def += " NOT NULL"
            
        if 'default' in col:
            col_def += f" DEFAULT {col['default']}"
            
        if col.get('foreign_key'):
            col_def += f" REFERENCES {col['foreign_key']}"
            
        sql_parts.append(col_def + ",")
    
    sql_parts[-1] = sql_parts[-1].rstrip(',')
    sql_parts.append(");")
    
    return "\n".join(sql_parts)

def get_all_tables_info():
    """Get information about all tables"""
    return {schema['table']: schema['description'] for schema in ALL_SCHEMAS}
