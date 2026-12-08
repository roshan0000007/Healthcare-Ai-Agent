#!/bin/bash

##############################################################################
# APOLLO HEALTHCARE - SETUP VERIFICATION SCRIPT
# 
# This script verifies that everything is set up correctly and ready to run
#
# Usage: bash VERIFY_SETUP.sh
##############################################################################

set +e  # Don't exit on error - we want to show all checks

echo "================================================================================"
echo "APOLLO HEALTHCARE - SETUP VERIFICATION"
echo "================================================================================"
echo ""

CHECKS_PASSED=0
CHECKS_FAILED=0

# Color codes
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Helper functions
pass() {
    echo -e "${GREEN}✅${NC} $1"
    ((CHECKS_PASSED++))
}

fail() {
    echo -e "${RED}❌${NC} $1"
    ((CHECKS_FAILED++))
}

warn() {
    echo -e "${YELLOW}⚠️ ${NC} $1"
}

# ============================================================
# CHECK 1: Python Version
# ============================================================
echo "1️⃣  Checking Python..."
PYTHON_VERSION=$(python --version 2>&1 | awk '{print $2}')
if [[ $PYTHON_VERSION > "3.8" ]]; then
    pass "Python $PYTHON_VERSION (required >= 3.9)"
else
    fail "Python $PYTHON_VERSION (required >= 3.9)"
fi
echo ""

# ============================================================
# CHECK 2: Virtual Environment
# ============================================================
echo "2️⃣  Checking Virtual Environment..."
if [ -n "$VIRTUAL_ENV" ]; then
    pass "Virtual environment active: $VIRTUAL_ENV"
else
    fail "Virtual environment NOT active"
    warn "Run: source venv/bin/activate"
fi
echo ""

# ============================================================
# CHECK 3: Required Packages
# ============================================================
echo "3️⃣  Checking Required Packages..."

# Check Flask
if python -c "import flask" 2>/dev/null; then
    pass "Flask installed"
else
    fail "Flask NOT installed"
fi

# Check SQLAlchemy
if python -c "import sqlalchemy" 2>/dev/null; then
    pass "SQLAlchemy installed"
else
    fail "SQLAlchemy NOT installed"
fi

# Check ChromaDB
if python -c "import chromadb" 2>/dev/null; then
    pass "ChromaDB installed"
else
    fail "ChromaDB NOT installed"
fi

# Check pysqlite3
if python -c "import pysqlite3; print(pysqlite3.sqlite_version)" 2>/dev/null; then
    SQLITE_VERSION=$(python -c "import pysqlite3; print(pysqlite3.sqlite_version)" 2>/dev/null)
    if [[ $SQLITE_VERSION > "3.34" ]]; then
        pass "pysqlite3 installed (SQLite $SQLITE_VERSION)"
    else
        warn "pysqlite3 installed but SQLite version $SQLITE_VERSION (need >= 3.35.0)"
    fi
else
    fail "pysqlite3 NOT installed"
fi

# Check Redis
if python -c "import redis" 2>/dev/null; then
    pass "Redis client installed"
else
    fail "Redis client NOT installed"
fi

echo ""

# ============================================================
# CHECK 4: Environment Variables
# ============================================================
echo "4️⃣  Checking Environment Variables (.env)..."

# Check .env exists
if [ -f ".env" ]; then
    pass ".env file exists"
    
    # Check required variables
    for var in DB_HOST DB_USER DB_PASSWORD DB_NAME GROQ_API_KEY SARVAM_API_KEY; do
        if grep -q "^$var=" .env; then
            pass "  $var configured"
        else
            fail "  $var NOT configured"
        fi
    done
else
    fail ".env file NOT found"
    warn "Copy .env.example or create .env with required variables"
fi
echo ""

# ============================================================
# CHECK 5: MySQL Connection
# ============================================================
echo "5️⃣  Checking MySQL..."

if python -c "from src.config import SQLALCHEMY_DATABASE_URI; print('OK')" 2>/dev/null; then
    pass "Database configuration loaded"
else
    fail "Database configuration error"
fi

# Try to connect
if python -c "
from src.app import app, db
from sqlalchemy import text
with app.app_context():
    db.session.execute(text('SELECT 1'))
    print('OK')
" 2>/dev/null; then
    pass "MySQL connection verified"
else
    fail "MySQL NOT running or credentials incorrect"
    warn "  Start MySQL: systemctl start mysql"
    warn "  Check credentials in .env"
fi
echo ""

# ============================================================
# CHECK 6: ChromaDB
# ============================================================
echo "6️⃣  Checking ChromaDB..."

if python -c "from src.vector_db import chroma_client; print('OK')" 2>/dev/null; then
    pass "ChromaDB client initialized"
else
    fail "ChromaDB initialization failed"
    warn "  Run: bash FIX_CENTOS9_SQLITE.sh (CentOS 9)"
fi
echo ""

# ============================================================
# CHECK 7: Source Code
# ============================================================
echo "7️⃣  Checking Source Code..."

FILES=(
    "main.py"
    "seed_data.py"
    "requirements.txt"
    "src/__init__.py"
    "src/app.py"
    "src/config.py"
    "src/models.py"
    "src/vector_db.py"
)

for file in "${FILES[@]}"; do
    if [ -f "$file" ]; then
        pass "  $file exists"
    else
        fail "  $file NOT found"
    fi
done
echo ""

# ============================================================
# CHECK 8: Database Tables
# ============================================================
echo "8️⃣  Checking Database Tables..."

# Try to query tables
TABLES=$(python -c "
from src.app import app
from src.models import *
with app.app_context():
    try:
        from sqlalchemy import text
        result = app.db.session.execute(text('SHOW TABLES'))
        tables = [row[0] for row in result]
        print(','.join(tables))
    except:
        print('ERROR')
" 2>/dev/null)

if [ "$TABLES" != "ERROR" ] && [ -n "$TABLES" ]; then
    TABLE_COUNT=$(echo $TABLES | tr ',' '\n' | wc -l)
    pass "Database has $TABLE_COUNT tables"
    warn "  Tables: $TABLES"
else
    fail "Cannot read database tables"
    warn "  Run: python main.py (will create tables)"
fi
echo ""

# ============================================================
# CHECK 9: Seed Data
# ============================================================
echo "9️⃣  Checking Seed Data..."

SEED_CHECK=$(python -c "
from src.app import app
from src.models import Tenant, Test, Patient
with app.app_context():
    tenants = app.db.session.query(Tenant).count()
    tests = app.db.session.query(Test).count()
    patients = app.db.session.query(Patient).count()
    print(f'{tenants},{tests},{patients}')
" 2>/dev/null)

if [ -n "$SEED_CHECK" ]; then
    IFS=',' read -r TENANTS TESTS PATIENTS <<< "$SEED_CHECK"
    if [ "$TENANTS" -gt 0 ] && [ "$TESTS" -gt 0 ]; then
        pass "Seed data exists (Tenants: $TENANTS, Tests: $TESTS, Patients: $PATIENTS)"
    else
        warn "Seed data NOT loaded yet"
        warn "  Run: python main.py (will auto-seed)"
    fi
else
    fail "Cannot read seed data"
fi
echo ""

# ============================================================
# CHECK 10: Port Availability
# ============================================================
echo "🔟 Checking Port 8118..."

if netstat -tuln 2>/dev/null | grep -q ":8118 "; then
    warn "Port 8118 already in use"
    warn "  Stop the other process or use different port"
else
    pass "Port 8118 is available"
fi
echo ""

# ============================================================
# SUMMARY
# ============================================================
echo "================================================================================"
echo "SUMMARY"
echo "================================================================================"
echo -e "✅ Passed: $CHECKS_PASSED"
echo -e "❌ Failed: $CHECKS_FAILED"
echo ""

if [ $CHECKS_FAILED -eq 0 ]; then
    echo -e "${GREEN}🎉 ALL CHECKS PASSED! Ready to run:${NC}"
    echo "   python main.py"
else
    echo -e "${RED}⚠️  Some checks failed. Please fix issues above.${NC}"
    echo ""
    echo "Common fixes:"
    echo "1. Activate venv: source venv/bin/activate"
    echo "2. Install packages: pip install -r requirements.txt"
    echo "3. Start MySQL: systemctl start mysql"
    echo "4. Configure .env: nano .env"
    echo "5. Fix SQLite (CentOS 9): bash FIX_CENTOS9_SQLITE.sh"
fi

echo "================================================================================"
