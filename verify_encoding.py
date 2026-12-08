#!/usr/bin/env python3
"""
Verify that quote_plus encoding is working correctly in config.py
"""

import os
from dotenv import load_dotenv
from urllib.parse import quote_plus

print("\n" + "="*80)
print("VERIFY QUOTE_PLUS ENCODING")
print("="*80)

# Load environment
load_dotenv()

# Get raw password from .env
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
print(f"\n1. Raw password from .env: {DB_PASSWORD}")
print(f"   Type: {type(DB_PASSWORD).__name__}")
print(f"   Length: {len(DB_PASSWORD)}")

# Apply quote_plus
encoded = quote_plus(str(DB_PASSWORD))
print(f"\n2. After quote_plus(): {encoded}")
print(f"   Type: {type(encoded).__name__}")
print(f"   Length: {len(encoded)}")

# Check if encoding happened
if encoded != DB_PASSWORD:
    print(f"\n✅ Encoding applied successfully")
    print(f"   {DB_PASSWORD} → {encoded}")
else:
    print(f"\n✅ No encoding needed (no special chars)")

# Build final URI
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '3306')
DB_USER = os.getenv('DB_USER', 'root')
DB_NAME = os.getenv('DB_NAME', 'apolloAi')

SQLALCHEMY_DATABASE_URI = f"mysql+pymysql://{DB_USER}:{encoded}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"

print(f"\n3. Final SQLALCHEMY_DATABASE_URI:")
print(f"   {SQLALCHEMY_DATABASE_URI}")

# Verify it matches what config.py would generate
print(f"\n4. Import from config.py and compare:")
try:
    from src.config import SQLALCHEMY_DATABASE_URI as config_uri
    print(f"   config.py URI: {config_uri}")
    
    if config_uri == SQLALCHEMY_DATABASE_URI:
        print(f"   ✅ MATCH - config.py generates correct URI")
    else:
        print(f"   ⚠️  MISMATCH:")
        print(f"   Expected: {SQLALCHEMY_DATABASE_URI}")
        print(f"   Got:      {config_uri}")
except Exception as e:
    print(f"   ❌ Error importing config: {e}")

print("\n" + "="*80)
print("END VERIFICATION")
print("="*80 + "\n")
