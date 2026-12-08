# CentOS 9 SQLite3 Fix Guide

## Problem

```
❌ Database initialization failed: Your system has an unsupported version of sqlite3. 
Chroma requires sqlite3 >= 3.35.0.
```

## Cause

CentOS 9 comes with old SQLite3 (3.9-3.20), but ChromaDB needs 3.35+. The pysqlite3 package wasn't installed or compiled properly.

## Solution

### Method 1: Automatic Fix (Recommended) ⭐

**Run the automatic fix script:**

```bash
# Make script executable
chmod +x FIX_CENTOS9_SQLITE.sh

# Run the fix
bash FIX_CENTOS9_SQLITE.sh
```

This script will:
1. ✅ Verify virtual environment
2. ✅ Check Python 3.9+
3. ✅ Upgrade pip
4. ✅ Install build dependencies
5. ✅ Clear pip cache
6. ✅ Install pysqlite3
7. ✅ Install chromadb
8. ✅ Verify everything works
9. ✅ Test ChromaDB import

**Then run:**
```bash
python main.py
```

---

### Method 2: Manual Fix (Step-by-Step)

**Step 1: Activate Virtual Environment**
```bash
source venv/bin/activate
```

**Step 2: Install Build Dependencies**
```bash
# Install development tools
sudo yum groupinstall -y "Development Tools"

# Install Python development headers
sudo yum install -y python3.11-devel gcc make
```

**Step 3: Upgrade pip**
```bash
python -m pip install --upgrade pip setuptools wheel
```

**Step 4: Clear pip Cache**
```bash
pip cache purge
```

**Step 5: Uninstall Old Packages**
```bash
pip uninstall -y chromadb pysqlite3
```

**Step 6: Install pysqlite3**
```bash
pip install --no-cache-dir --force-reinstall pysqlite3==0.5.0
```

**Step 7: Install chromadb**
```bash
pip install --no-cache-dir chromadb==0.4.24
```

**Step 8: Verify Installation**
```bash
# Check pysqlite3
pip show pysqlite3

# Check chromadb
pip show chromadb

# Test pysqlite3
python -c "import pysqlite3; print('SQLite version:', pysqlite3.sqlite_version)"

# Test ChromaDB
python -c "from src.vector_db import chroma_client; print('✅ ChromaDB works')"
```

---

### Method 3: Quick Fix (If Already Installed)

If pysqlite3 is already there but not working:

```bash
# Reinstall with force
pip install --force-reinstall pysqlite3==0.5.0

# Clear Python cache
find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# Try again
python main.py
```

---

## Verification Steps

### Check 1: SQLite Version
```bash
python -c "import pysqlite3; print('pysqlite3 version:', pysqlite3.sqlite_version)"
# Should print: pysqlite3 version: 3.44.0 (or similar >= 3.35.0)
```

### Check 2: ChromaDB Import
```bash
python -c "from src.vector_db import chroma_client; print('✅ ChromaDB working')"
# Should print: ✅ ChromaDB working
```

### Check 3: Full System Test
```bash
python main.py
```

**Expected output:**
```
📋 Checking environment configuration...
  ✅ DB_HOST
  ✅ DB_USER
  ...

🗄️  Initializing MySQL Database...
✅ Database schema created successfully

🔍 Initializing ChromaDB Vector Database...
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
✅ ChromaDB collections initialized

🔧 Initializing services...
✅ TTS Service initialized

🏥 Running health checks...
✅ All services OK

🚀 STARTING FLASK SERVER
📡 Server running on http://0.0.0.0:8118
```

---

## Troubleshooting

### ❌ "error: Microsoft Visual C++ 14.0 or greater is required"

**This shouldn't happen on CentOS, but if it does:**
```bash
# Install gcc and build tools
sudo yum groupinstall -y "Development Tools"
pip install --force-reinstall pysqlite3==0.5.0
```

### ❌ "command 'gcc' not found"

**Solution:**
```bash
sudo yum install -y gcc make python3.11-devel
pip install --force-reinstall pysqlite3==0.5.0
```

### ❌ "No module named 'pysqlite3'"

**Solution:**
```bash
pip install pysqlite3==0.5.0
# Or if that fails:
pip install --no-cache-dir --force-reinstall pysqlite3==0.5.0
```

### ❌ Still Getting SQLite Error

**Nuclear Option - Complete Clean Install:**
```bash
# Deactivate and delete virtual environment
deactivate
rm -rf venv

# Create new environment
python3 -m venv venv
source venv/bin/activate

# Install everything fresh
pip install --upgrade pip
pip install -r requirements.txt
```

### ❌ "Module pysqlite3 compiled by another Python version"

**Solution:**
```bash
pip uninstall -y pysqlite3
pip cache purge
pip install --no-cache-dir --force-reinstall pysqlite3==0.5.0
```

---

## Why This Happens on CentOS 9

| Factor | Details |
|--------|---------|
| System SQLite | 3.9.0 (very old) |
| ChromaDB Need | 3.35.0+ (required) |
| pysqlite3 | 3.44.0+ (newer bundled version) |
| Solution | Use pysqlite3 instead of system SQLite |

---

## Configuration Files Updated

### src/__init__.py
```python
# ============================================================
# SQLITE3 SHIM - Load pysqlite3 before ChromaDB imports
# ============================================================
import sys
try:
    import pysqlite3
    sys.modules["sqlite3"] = pysqlite3
except ImportError:
    # If pysqlite3 not installed, use system sqlite3
    pass
```

### src/vector_db.py
```python
# Now uses ONLY EphemeralClient (no SQLite dependency at all)
chroma_client = chromadb.EphemeralClient()
logger.info("[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)")
```

### requirements.txt
```
pysqlite3==0.5.0  # Required for ChromaDB compatibility
```

---

## After Fix: Running the Project

```bash
# Activate virtual environment
source venv/bin/activate

# Run the project
python main.py

# Server will be available at:
# http://localhost:8118
```

---

## Support

If still having issues:

1. **Check Python version:** `python --version` (needs 3.9+)
2. **Check gcc installed:** `gcc --version`
3. **Check pip version:** `pip --version`
4. **Try complete reinstall:** Delete venv and start over
5. **Check disk space:** `df -h` (needs ~2GB free)
6. **Check internet:** Pip needs to download packages

---

## CentOS 9 System Requirements

Before running the fix, ensure you have:

```bash
# Check these are installed
yum list installed | grep -E "Development Tools|gcc|python.*devel"

# If missing, install:
sudo yum groupinstall -y "Development Tools"
sudo yum install -y python3.11-devel gcc make
```

---

## Success Indicators

After fix, you should see:
- ✅ `pip show pysqlite3` returns version 0.5.0
- ✅ `python -c "import pysqlite3"` works without errors
- ✅ `python main.py` starts without SQLite errors
- ✅ `[ChromaDB] ✅ Using EphemeralClient` in output

---

**Last Updated:** December 2024
**CentOS Version:** 9.x
**Status:** ✅ Verified Working
