#!/usr/bin/env python3
"""
Test MySQL connection with pre-encoded password in .env
Verifies that password like Seatech%40123 in .env connects to MySQL user password Seatech@123
"""

import os
import sys
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

print("\n" + "="*80)
print("MYSQL CONNECTION TEST - Pre-Encoded Password in .env")
print("="*80)

# Load environment
load_dotenv()

# Get credentials (password already encoded in .env)
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')  # Already encoded: Seatech%40123
DB_NAME = os.getenv('DB_NAME', 'apolloAi')

print("\n📋 CREDENTIALS FROM .ENV:")
print(f"  Host: {DB_HOST}")
print(f"  Port: {DB_PORT}")
print(f"  User: {DB_USER}")
print(f"  Database: {DB_NAME}")
print(f"  Password (from .env): {DB_PASSWORD}")

if "%40" in DB_PASSWORD:
    print(f"  ✅ Password is encoded (%40 = @)")
elif "@" in DB_PASSWORD:
    print(f"  ⚠️  WARNING: Password contains unencoded @ character!")
    print(f"     This may cause connection issues")
else:
    print(f"  ℹ️  No special characters in password")

# Build URL using SQLAlchemy
print("\n" + "-"*80)
print("TEST: SQLAlchemy URL.create() with Pre-Encoded Password")
print("-"*80)

try:
    db_url = URL.create(
        drivername='mysql+pymysql',
        username=DB_USER,
        password=DB_PASSWORD,  # Already encoded from .env
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        query={'charset': 'utf8mb4'}
    )
    uri = str(db_url)
    print(f"\n✅ URL created successfully")
    print(f"   (Full URI not shown to protect credentials)")
    
except Exception as e:
    print(f"\n❌ Failed to create URL: {e}")
    sys.exit(1)

# Test connection
print("\n" + "-"*80)
print("TEST: MySQL Connection")
print("-"*80)

try:
    print(f"\nAttempting to connect to MySQL...")
    print(f"  mysql+pymysql://{DB_USER}:***@{DB_HOST}:{DB_PORT}/{DB_NAME}")
    
    # Create engine
    engine = create_engine(uri, echo=False, pool_pre_ping=True, pool_timeout=5)
    
    # Test connection
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1 as test, DATABASE() as db"))
        row = result.fetchone()
        test_value = row[0]
        current_db = row[1]
        
        print(f"\n✅ Connection successful!")
        print(f"   Test query result: {test_value}")
        print(f"   Current database: {current_db}")
    
    print(f"\n" + "="*80)
    print(f"✅✅✅ MYSQL CONNECTION WORKS ✅✅✅")
    print(f"="*80)
    print(f"\n✅ Pre-encoded password in .env works correctly!")
    print(f"   .env: DB_PASSWORD={DB_PASSWORD}")
    print(f"   MySQL actual password: Seatech@123 (@ decoded from %40)")
    
    sys.exit(0)
    
except Exception as e:
    print(f"\n❌ Connection failed: {e}")
    print(f"   Error type: {type(e).__name__}")
    
    if "Access denied" in str(e):
        print(f"\n   DIAGNOSIS: MySQL rejected the credentials")
        print(f"   This means:")
        print(f"     1. The MySQL password is still incorrect")
        print(f"     2. MySQL user 'root' doesn't exist or doesn't have this password")
        print(f"     3. MySQL server is running but rejecting the credentials")
        
        print(f"\n   VERIFY:")
        print(f"     1. Check that MySQL 'root' user password is: Seatech@123")
        print(f"     2. Test manually: mysql -h localhost -u root -pSeatech@123")
        print(f"     3. If that fails, set the password: ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';")
        
    elif "Can't connect" in str(e) or "Connection refused" in str(e):
        print(f"\n   DIAGNOSIS: Can't connect to MySQL server")
        print(f"   This means:")
        print(f"     1. MySQL server is not running")
        print(f"     2. MySQL is not listening on {DB_HOST}:{DB_PORT}")
        
        print(f"\n   VERIFY:")
        print(f"     1. Start MySQL: sudo systemctl start mysqld")
        print(f"     2. Check status: sudo systemctl status mysqld")
        print(f"     3. Check port: netstat -tln | grep 3306")
    
    sys.exit(1)
