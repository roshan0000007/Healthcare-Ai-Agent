#!/usr/bin/env python3
"""
Debug script to show exactly what configuration is being used
Helps identify mismatches between .env and MySQL password
"""

import os
import sys
from dotenv import load_dotenv
from sqlalchemy import URL

print("\n" + "="*80)
print("MYSQL CONFIGURATION DEBUG")
print("="*80)

# Load environment
load_dotenv()

print("\n" + "-"*80)
print("1. RAW ENVIRONMENT VARIABLES FROM .env")
print("-"*80)

DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '3306')
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'apolloAi')

print(f"\nDB_HOST = {DB_HOST}")
print(f"DB_PORT = {DB_PORT}")
print(f"DB_USER = {DB_USER}")
print(f"DB_PASSWORD = {DB_PASSWORD}")
print(f"DB_NAME = {DB_NAME}")

print("\n" + "-"*80)
print("2. PARSED CONFIGURATION VALUES")
print("-"*80)

MYSQL_HOST = DB_HOST
MYSQL_PORT = int(DB_PORT)
MYSQL_USER = DB_USER
MYSQL_PASSWORD = DB_PASSWORD
MYSQL_DATABASE = DB_NAME

print(f"\nMYSQL_HOST = {MYSQL_HOST} (type: {type(MYSQL_HOST).__name__})")
print(f"MYSQL_PORT = {MYSQL_PORT} (type: {type(MYSQL_PORT).__name__})")
print(f"MYSQL_USER = {MYSQL_USER}")
print(f"MYSQL_PASSWORD = {MYSQL_PASSWORD}")
print(f"  - Length: {len(MYSQL_PASSWORD)} chars")
print(f"  - Encoded: {MYSQL_PASSWORD == 'Seatech%40123'}")
print(f"  - Raw: {MYSQL_PASSWORD == 'Seatech@123'}")
print(f"MYSQL_DATABASE = {MYSQL_DATABASE}")

print("\n" + "-"*80)
print("3. URL.create() ANALYSIS")
print("-"*80)

try:
    db_url = URL.create(
        drivername='mysql+pymysql',
        username=MYSQL_USER,
        password=MYSQL_PASSWORD,
        host=MYSQL_HOST,
        port=MYSQL_PORT,
        database=MYSQL_DATABASE,
        query={'charset': 'utf8mb4'}
    )
    
    print(f"\n✅ URL object created")
    print(f"   Username: {db_url.username}")
    print(f"   Host: {db_url.host}")
    print(f"   Port: {db_url.port}")
    print(f"   Database: {db_url.database}")
    
except Exception as e:
    print(f"\n❌ Failed to create URL: {e}")
    sys.exit(1)

print("\n" + "-"*80)
print("4. STRING RENDERING COMPARISON")
print("-"*80)

str_with_mask = str(db_url)
str_no_mask = db_url.render_as_string(hide_password=False)

print(f"\nstr(db_url) - WITH password masking (WRONG):")
print(f"  {str_with_mask}")
print(f"  ❌ Password shown as: ***")

print(f"\nrender_as_string(hide_password=False) - WITHOUT masking (CORRECT):")
print(f"  {str_no_mask}")
print(f"  ✅ Password preserved")

print("\n" + "-"*80)
print("5. MANUAL CONSTRUCTION COMPARISON")
print("-"*80)

from urllib.parse import quote_plus

# Check if password is already encoded
if "%40" in MYSQL_PASSWORD:
    print(f"\n✅ Password is already encoded: {MYSQL_PASSWORD}")
    manual_uri = f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"
elif "@" in MYSQL_PASSWORD:
    print(f"\n⚠️  Password contains unencoded @: {MYSQL_PASSWORD}")
    encoded = quote_plus(MYSQL_PASSWORD)
    print(f"   Encoded becomes: {encoded}")
    manual_uri = f"mysql+pymysql://{MYSQL_USER}:{encoded}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"
else:
    print(f"\n✅ Password has no special chars: {MYSQL_PASSWORD}")
    manual_uri = f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"

print(f"\nManual construction:")
print(f"  {manual_uri}")

print("\n" + "-"*80)
print("6. COMPARISON")
print("-"*80)

if str_no_mask == manual_uri:
    print(f"\n✅ Both methods produce IDENTICAL URIs")
else:
    print(f"\n⚠️  Methods produce DIFFERENT URIs:")
    print(f"\n   render_as_string():")
    print(f"   {str_no_mask}")
    print(f"\n   Manual:")
    print(f"   {manual_uri}")

print("\n" + "-"*80)
print("7. WHAT MYSQL EXPECTS")
print("-"*80)

if "%40" in MYSQL_PASSWORD:
    actual_password = MYSQL_PASSWORD.replace("%40", "@")
    print(f"\nPassword in .env: {MYSQL_PASSWORD}")
    print(f"Decoded password: {actual_password}")
    print(f"MySQL expects: {actual_password}")
elif "@" in MYSQL_PASSWORD:
    print(f"\nPassword in .env: {MYSQL_PASSWORD}")
    print(f"Decoded password: {MYSQL_PASSWORD}")
    print(f"MySQL expects: {MYSQL_PASSWORD}")
else:
    print(f"\nPassword in .env: {MYSQL_PASSWORD}")
    print(f"Decoded password: {MYSQL_PASSWORD}")
    print(f"MySQL expects: {MYSQL_PASSWORD}")

print("\n" + "-"*80)
print("8. TEST CONNECTION STRING")
print("-"*80)

print(f"\nTo test manually, run:")
print(f"  mysql -h {MYSQL_HOST} -u {MYSQL_USER} -p{MYSQL_PASSWORD.replace('%40', '@')}")
print(f"\nOr with prompt:")
print(f"  mysql -h {MYSQL_HOST} -u {MYSQL_USER} -p")
print(f"  Enter password: {MYSQL_PASSWORD.replace('%40', '@')}")

print("\n" + "="*80)
print("END DEBUG")
print("="*80 + "\n")
