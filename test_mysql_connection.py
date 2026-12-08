#!/usr/bin/env python3
"""
Test MySQL connection with special character password encoding
Helps diagnose connection issues with passwords like Seatech@123
"""

import os
import sys
from urllib.parse import quote_plus
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

print("\n" + "="*80)
print("MYSQL CONNECTION TEST - Special Character Password Handling")
print("="*80)

# Load environment
load_dotenv()

# Get credentials from .env
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'apolloAi')

print("\n📋 CREDENTIALS FROM .ENV:")
print(f"  Host: {DB_HOST}")
print(f"  Port: {DB_PORT}")
print(f"  User: {DB_USER}")
print(f"  Database: {DB_NAME}")
print(f"  Password: {'*' * len(DB_PASSWORD)} (length: {len(DB_PASSWORD)})")

# Check for special characters
special_chars = set()
for char in DB_PASSWORD:
    if char not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789':
        special_chars.add(char)

if special_chars:
    print(f"  ⚠️  Special characters detected: {', '.join(sorted(special_chars))}")
else:
    print(f"  ✅ No special characters in password")

# Test 1: Encoding
print("\n" + "-"*80)
print("TEST 1: Password Encoding")
print("-"*80)

ENCODED_USER = quote_plus(DB_USER)
ENCODED_PASSWORD = quote_plus(DB_PASSWORD)

print(f"\nOriginal password: {DB_PASSWORD}")
print(f"Encoded password:  {ENCODED_PASSWORD}")

if DB_PASSWORD != ENCODED_PASSWORD:
    print(f"✅ Password was encoded (special chars found)")
else:
    print(f"✅ Password has no special chars (no encoding needed)")

# Test 2: URL Construction
print("\n" + "-"*80)
print("TEST 2: URL Construction Methods")
print("-"*80)

try:
    print("\n[Method 1] Using SQLAlchemy URL.create():")
    db_url = URL.create(
        drivername='mysql+pymysql',
        username=ENCODED_USER,
        password=ENCODED_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        query={'charset': 'utf8mb4'}
    )
    uri_sqlalchemy = str(db_url)
    print(f"  Generated: {uri_sqlalchemy}")
    print(f"  ✅ URL.create() successful")
except Exception as e:
    print(f"  ❌ Error: {e}")
    uri_sqlalchemy = None

try:
    print("\n[Method 2] Manual f-string construction:")
    uri_manual = f'mysql+pymysql://{ENCODED_USER}:{ENCODED_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4'
    print(f"  Generated: {uri_manual}")
    print(f"  ✅ Manual construction successful")
except Exception as e:
    print(f"  ❌ Error: {e}")
    uri_manual = None

# Verify both methods produce same result
if uri_sqlalchemy and uri_manual:
    if uri_sqlalchemy == uri_manual:
        print(f"\n  ✅ Both methods produce identical URIs")
    else:
        print(f"\n  ⚠️  Methods produce different URIs:")
        print(f"     SQLAlchemy: {uri_sqlalchemy}")
        print(f"     Manual:     {uri_manual}")

# Test 3: MySQL Connection
print("\n" + "-"*80)
print("TEST 3: MySQL Connection Test")
print("-"*80)

if uri_sqlalchemy:
    print(f"\nAttempting to connect with SQLAlchemy URL.create() method...")
    try:
        # Create engine (don't pool connections for this test)
        engine = create_engine(uri_sqlalchemy, echo=False, pool_pre_ping=True)
        
        # Test connection
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1 as test"))
            print(f"  ✅ Connection successful!")
            print(f"  Query result: {result.fetchone()}")
            
        print(f"\n✅✅✅ MYSQL CONNECTION WORKS ✅✅✅")
        
    except Exception as e:
        print(f"  ❌ Connection failed: {e}")
        print(f"  Error type: {type(e).__name__}")
        
        # Diagnosis
        if "Access denied" in str(e):
            print(f"\n  DIAGNOSIS: MySQL rejected the credentials")
            print(f"  Possible causes:")
            print(f"    1. Wrong MySQL password")
            print(f"    2. MySQL user 'root' has no password (and you provided one)")
            print(f"    3. MySQL user 'root' doesn't have permissions on '{DB_NAME}' database")
            print(f"    4. MySQL server not running")
            
            print(f"\n  SOLUTIONS:")
            print(f"    1. Verify MySQL is running: sudo systemctl status mysqld")
            print(f"    2. Test connection manually: mysql -h {DB_HOST} -u {DB_USER} -p")
            print(f"    3. Check if database exists: mysql -u {DB_USER} -p -e 'SHOW DATABASES;'")
            print(f"    4. Check MySQL user permissions: SELECT User,Host FROM mysql.user;")
            
        elif "Can't connect" in str(e) or "Connection refused" in str(e):
            print(f"\n  DIAGNOSIS: Can't connect to MySQL server")
            print(f"  Possible causes:")
            print(f"    1. MySQL server not running")
            print(f"    2. Wrong host: {DB_HOST}")
            print(f"    3. Wrong port: {DB_PORT}")
            
            print(f"\n  SOLUTIONS:")
            print(f"    1. Start MySQL: sudo systemctl start mysqld")
            print(f"    2. Check status: sudo systemctl status mysqld")
            print(f"    3. Verify port: netstat -tln | grep 3306")
        else:
            print(f"\n  DIAGNOSIS: Other error - check the message above")

# Test 4: Show what config.py will use
print("\n" + "-"*80)
print("TEST 4: What config.py Will Use")
print("-"*80)

try:
    from src.config import SQLALCHEMY_DATABASE_URI, MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_DATABASE
    print(f"\n✅ config.py loaded successfully")
    print(f"  Host: {MYSQL_HOST}")
    print(f"  Port: {MYSQL_PORT}")
    print(f"  User: {MYSQL_USER}")
    print(f"  Database: {MYSQL_DATABASE}")
    print(f"  URI type: {type(SQLALCHEMY_DATABASE_URI)}")
    print(f"  (Full URI not shown to protect credentials)")
except Exception as e:
    print(f"\n❌ Failed to load config.py: {e}")

print("\n" + "="*80)
print("TEST COMPLETE")
print("="*80 + "\n")
