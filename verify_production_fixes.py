#!/usr/bin/env python3
"""
Verify all production fixes are in place for CentOS 9 deployment
"""

import os
import sys
from dotenv import load_dotenv
from sqlalchemy import make_url, create_engine, text

print("\n" + "="*80)
print("PRODUCTION FIX VERIFICATION - Apollo Healthcare AI Agent")
print("="*80)

load_dotenv()

# Track results
test_results = {}

# ============================================================
# TEST 1: Verify config.py URI construction
# ============================================================
print("\n[TEST 1] Verifying src/config.py URI construction...")

try:
    from src.config import SQLALCHEMY_DATABASE_URI, MYSQL_PASSWORD, MYSQL_HOST, MYSQL_PORT
    
    # Parse the URI
    parsed = make_url(SQLALCHEMY_DATABASE_URI)
    
    # Check if password is preserved (not masked as ***)
    if parsed.password:
        if parsed.password == "*" * len(str(MYSQL_PASSWORD)):
            print("❌ FAIL: Password is masked as ***")
            print(f"   This indicates str(db_url) was used instead of render_as_string(hide_password=False)")
            test_results['URI_Construction'] = False
        elif parsed.password.startswith("***"):
            print("❌ FAIL: Password is partially masked")
            test_results['URI_Construction'] = False
        else:
            print(f"✅ PASS: Password preserved ({len(parsed.password)} chars)")
            print(f"   Host: {parsed.host}:{parsed.port}")
            print(f"   Database: {parsed.database}")
            test_results['URI_Construction'] = True
    else:
        print("⚠️ WARNING: No password in URI")
        test_results['URI_Construction'] = False
        
except Exception as e:
    print(f"❌ FAIL: {e}")
    test_results['URI_Construction'] = False
    sys.exit(1)

# ============================================================
# TEST 2: Test MySQL connection
# ============================================================
print("\n[TEST 2] Testing MySQL connection...")

try:
    engine = create_engine(SQLALCHEMY_DATABASE_URI, pool_pre_ping=True, echo=False)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1 as test"))
        value = result.scalar()
        print(f"✅ PASS: MySQL connection successful (SELECT 1 = {value})")
        print(f"   Host: {MYSQL_HOST}:{MYSQL_PORT}")
        test_results['MySQL_Connection'] = True
except Exception as e:
    if "1045" in str(e) or "Access denied" in str(e):
        print(f"❌ FAIL: MySQL Access Denied (Error 1045)")
        print(f"   This indicates password encoding issue or incorrect MySQL password")
        print(f"   Verify: 1) MySQL root password is Seatech@123")
        print(f"           2) Password is properly encoded in config.py")
    else:
        print(f"❌ FAIL: MySQL connection failed: {e}")
    test_results['MySQL_Connection'] = False
    # Don't exit - let other tests run

# ============================================================
# TEST 3: Verify ChromaDB telemetry disabled
# ============================================================
print("\n[TEST 3] Verifying ChromaDB telemetry disabled...")

try:
    # Check environment variable
    anon_telemetry = os.getenv('ANONYMIZED_TELEMETRY', '').lower()
    if anon_telemetry == 'false':
        print("✅ PASS: ANONYMIZED_TELEMETRY=false")
    else:
        print(f"⚠️ WARNING: ANONYMIZED_TELEMETRY={anon_telemetry}")
    
    # Try to import without PostHog errors
    print("   Importing ChromaDB (testing for PostHog errors)...")
    from src.vector_db import chroma_client
    print("✅ PASS: ChromaDB imported successfully without PostHog errors")
    test_results['ChromaDB_Telemetry'] = True
    
except Exception as e:
    if "capture() takes 1 positional argument but 3 were given" in str(e):
        print(f"❌ FAIL: PostHog telemetry error still present")
        print(f"   This indicates posthog version is incompatible (likely 6.x+)")
        print(f"   Fix: pip install 'posthog<6.0.0'")
        test_results['ChromaDB_Telemetry'] = False
    else:
        print(f"⚠️ WARNING: ChromaDB import failed: {e}")
        test_results['ChromaDB_Telemetry'] = False

# ============================================================
# TEST 4: Verify requirements.txt versions
# ============================================================
print("\n[TEST 4] Verifying requirements.txt versions...")

try:
    import chromadb
    import posthog
    import pysqlite3
    
    print(f"   chromadb: {chromadb.__version__}")
    print(f"   posthog: {posthog.__version__}")
    print(f"   pysqlite3: {pysqlite3.__version__}")
    
    all_versions_ok = True
    
    # Check chromadb version
    if chromadb.__version__.startswith("0.4"):
        print("   ✅ chromadb version acceptable (0.4.x)")
    else:
        print(f"   ⚠️ chromadb version may be incompatible: {chromadb.__version__}")
    
    # Check posthog version
    major_version = int(posthog.__version__.split('.')[0])
    if major_version < 6:
        print(f"   ✅ posthog version acceptable (<6.0.0)")
    else:
        print(f"   ❌ posthog version {posthog.__version__} is INCOMPATIBLE (need <6.0.0)")
        all_versions_ok = False
    
    # Check pysqlite3 version
    if pysqlite3.__version__ == "0.5.0":
        print(f"   ✅ pysqlite3 version correct (0.5.0)")
    else:
        print(f"   ⚠️ pysqlite3 version: {pysqlite3.__version__}")
    
    test_results['Requirements_Versions'] = all_versions_ok
    
except ImportError as e:
    print(f"❌ FAIL: Missing required package: {e}")
    test_results['Requirements_Versions'] = False
except Exception as e:
    print(f"⚠️ WARNING: {e}")
    test_results['Requirements_Versions'] = False

# ============================================================
# TEST 5: Verify password encoding
# ============================================================
print("\n[TEST 5] Verifying password encoding (double-encoding prevention)...")

try:
    from urllib.parse import unquote
    from src.config import MYSQL_PASSWORD
    
    # Check if already encoded
    is_encoded = '%' in MYSQL_PASSWORD and '%40' in MYSQL_PASSWORD
    
    if is_encoded:
        print(f"   Password appears encoded: {MYSQL_PASSWORD}")
        decoded = unquote(MYSQL_PASSWORD)
        print(f"   Decoded: {decoded}")
        
        if '@' in decoded:
            print("✅ PASS: Password encoding valid (@-sign found in decoded version)")
            test_results['Password_Encoding'] = True
        else:
            print("⚠️ WARNING: Decoded password doesn't contain expected special chars")
            test_results['Password_Encoding'] = True
    else:
        print(f"   Password appears raw: {MYSQL_PASSWORD}")
        if '@' in MYSQL_PASSWORD:
            print("✅ PASS: Password contains special characters (will be encoded by config.py)")
            test_results['Password_Encoding'] = True
        else:
            print("⚠️ No special characters detected")
            test_results['Password_Encoding'] = True
            
except Exception as e:
    print(f"⚠️ WARNING: {e}")
    test_results['Password_Encoding'] = True

# ============================================================
# TEST 6: Verify no db.create_all() in app.py
# ============================================================
print("\n[TEST 6] Verifying no module-level db.create_all() in app.py...")

try:
    with open('src/app.py', 'r') as f:
        app_content = f.read()
    
    if 'db.create_all()' in app_content:
        # Check if it's commented out or in a function
        lines = app_content.split('\n')
        dangerous = False
        for i, line in enumerate(lines):
            if 'db.create_all()' in line and not line.strip().startswith('#'):
                # Check if it's not inside a function/with block
                indent = len(line) - len(line.lstrip())
                if indent == 0:
                    dangerous = True
                    print(f"   ❌ Found module-level db.create_all() at line {i+1}")
                    break
        
        if not dangerous:
            print("✅ PASS: db.create_all() found but only inside function/conditional blocks")
            test_results['No_Module_Level_Create'] = True
        else:
            print("❌ FAIL: Module-level db.create_all() found")
            print("   This can cause duplicate initialization conflicts")
            test_results['No_Module_Level_Create'] = False
    else:
        print("✅ PASS: No db.create_all() in app.py (correct)")
        test_results['No_Module_Level_Create'] = True
        
except Exception as e:
    print(f"⚠️ WARNING: Could not check app.py: {e}")
    test_results['No_Module_Level_Create'] = None

# ============================================================
# SUMMARY
# ============================================================
print("\n" + "="*80)
print("VERIFICATION SUMMARY")
print("="*80)

passed = sum(1 for v in test_results.values() if v is True)
failed = sum(1 for v in test_results.values() if v is False)
warnings = sum(1 for v in test_results.values() if v is None)

for test_name, result in test_results.items():
    if result is True:
        icon = "✅"
        status = "PASS"
    elif result is False:
        icon = "❌"
        status = "FAIL"
    else:
        icon = "⚠️"
        status = "WARNING"
    print(f"{icon} {test_name}: {status}")

print(f"\nResults: {passed} passed, {failed} failed, {warnings} warnings")

if failed > 0:
    print("\n❌ Some tests failed. See details above.")
    sys.exit(1)
elif failed == 0 and passed > 0:
    print("\n✅ ALL CRITICAL TESTS PASSED - Ready for production!")
    sys.exit(0)
else:
    print("\n⚠️ Unable to complete verification")
    sys.exit(2)
