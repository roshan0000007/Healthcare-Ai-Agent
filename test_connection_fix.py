#!/usr/bin/env python3
"""
Test MySQL connection with render_as_string(hide_password=False)
Verifies that SQLALCHEMY_DATABASE_URI preserves the password correctly
"""

import os
import sys
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

print("\n" + "="*80)
print("MYSQL CONNECTION TEST - Verifying render_as_string(hide_password=False)")
print("="*80)

# Load environment
load_dotenv()

# Import config
try:
    from src.config import SQLALCHEMY_DATABASE_URI, MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_DATABASE
    print("\n✅ config.py loaded successfully")
except Exception as e:
    print(f"\n❌ Failed to load config.py: {e}")
    sys.exit(1)

print("\n📋 CONNECTION DETAILS:")
print(f"  Host: {MYSQL_HOST}")
print(f"  Port: {MYSQL_PORT}")
print(f"  User: {MYSQL_USER}")
print(f"  Database: {MYSQL_DATABASE}")
print(f"  (Full URI not shown to protect credentials)")

# Test the connection
print("\n" + "-"*80)
print("TEST: Creating SQLAlchemy Engine with SQLALCHEMY_DATABASE_URI")
print("-"*80)

try:
    print(f"\nCreating engine...")
    engine = create_engine(SQLALCHEMY_DATABASE_URI, echo=False, pool_pre_ping=True)
    print(f"✅ Engine created")
    
    print(f"\nTesting connection...")
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1 as test, DATABASE() as db, USER() as user"))
        row = result.fetchone()
        test_value = row[0]
        current_db = row[1]
        current_user = row[2]
        
        print(f"✅ Connection successful!")
        print(f"   Test query result: {test_value}")
        print(f"   Current database: {current_db}")
        print(f"   Current user: {current_user}")
    
    print(f"\n" + "="*80)
    print(f"✅✅✅ MYSQL CONNECTION WORKS ✅✅✅")
    print(f"="*80)
    print(f"\n✅ render_as_string(hide_password=False) works correctly!")
    print(f"✅ SQLALCHEMY_DATABASE_URI preserves actual password")
    print(f"✅ Connection to MySQL successful")
    print(f"✅ Ready for production!")
    
    sys.exit(0)
    
except Exception as e:
    print(f"\n❌ Connection failed: {e}")
    print(f"   Error type: {type(e).__name__}")
    
    if "1045" in str(e) or "Access denied" in str(e):
        print(f"\n   DIAGNOSIS: MySQL rejected the credentials (Error 1045)")
        print(f"   This means:")
        print(f"     1. The MySQL password is incorrect")
        print(f"     2. MySQL 'root' user doesn't have this password")
        print(f"     3. MySQL server accepted connection but rejected auth")
        
        print(f"\n   VERIFY:")
        print(f"     1. Check MySQL root password: mysql -h localhost -u root -pSeatech@123")
        print(f"     2. Check .env has encoded password: DB_PASSWORD=Seatech%40123")
        print(f"     3. Check config.py uses render_as_string(hide_password=False)")
        
    elif "Can't connect" in str(e) or "Connection refused" in str(e):
        print(f"\n   DIAGNOSIS: Can't connect to MySQL server")
        print(f"   This means:")
        print(f"     1. MySQL server is not running")
        print(f"     2. MySQL is not listening on {MYSQL_HOST}:{MYSQL_PORT}")
        
        print(f"\n   VERIFY:")
        print(f"     1. Start MySQL: sudo systemctl start mysqld")
        print(f"     2. Check status: sudo systemctl status mysqld")
        print(f"     3. Check port: netstat -tln | grep 3306")
    
    sys.exit(1)
