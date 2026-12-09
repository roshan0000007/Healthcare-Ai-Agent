# Apollo Healthcare AI Agent - Python 3.12 Setup Guide

**Status**: ✅ Full Python 3.12 Support  
**Date**: December 9, 2026  
**Compatibility**: Python 3.12.0+  

---

## Quick Start (5 Minutes)

### Windows (PowerShell)

```powershell
# 1. Create Python 3.12 virtual environment
python -m venv venv_3.12
.\venv_3.12\Scripts\Activate.ps1

# 2. Upgrade pip
python -m pip install --upgrade pip setuptools wheel

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your credentials

# 5. Verify setup
python -c "import sys; print(f'Python {sys.version}')"

# 6. Run application
python main.py
```

### Linux/macOS (Bash)

```bash
# 1. Create Python 3.12 virtual environment
python3.12 -m venv venv_3.12
source venv_3.12/bin/activate

# 2. Upgrade pip
python -m pip install --upgrade pip setuptools wheel

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your credentials

# 5. Verify setup
python -c "import sys; print(f'Python {sys.version}')"

# 6. Run application
python main.py
```

---

## Python 3.12 Compatibility Changes

### What Changed in Python 3.12

| Change | Impact | Action |
|--------|--------|--------|
| `distutils` removed | Build tools don't work | Use `setuptools` (default in pip) |
| `asyncio.get_event_loop()` behavior | May return None in threads | Explicitly set event loop |
| `typing` module updates | Old imports fail | Already handled in code |
| Deprecation warnings | Console noise | Safe to ignore |

### No Code Changes Needed!

✅ Our code is already Python 3.12 compatible:
- ✅ Uses `asyncio.new_event_loop()` explicitly
- ✅ Uses `asyncio.set_event_loop()` properly
- ✅ Uses modern typing imports
- ✅ No deprecated features

---

## Detailed Setup Instructions

### Step 1: Install Python 3.12

#### Windows
```powershell
# Option A: Using Windows installer
# Download from https://www.python.org/downloads/
# Run installer, check "Add Python 3.12 to PATH"
# Verify: python --version

# Option B: Using Chocolatey
choco install python --version=3.12.0

# Verify
python --version
# Output: Python 3.12.0 (or similar)
```

#### Linux (Ubuntu/Debian)
```bash
# Install Python 3.12
sudo apt-get update
sudo apt-get install -y python3.12 python3.12-venv python3.12-dev

# Verify
python3.12 --version
# Output: Python 3.12.0 (or similar)
```

#### Linux (CentOS/RHEL)
```bash
# Install development tools
sudo yum groupinstall -y "Development Tools"

# Install Python 3.12
sudo yum install -y python3.12 python3.12-devel

# Verify
python3.12 --version
# Output: Python 3.12.0 (or similar)
```

#### macOS (Homebrew)
```bash
# Install Python 3.12
brew install python@3.12

# Verify
python3.12 --version
# Output: Python 3.12.0 (or similar)
```

### Step 2: Create Virtual Environment

```bash
# Navigate to project directory
cd d:/Apollo\ Healthcare

# Create virtual environment with Python 3.12
python3.12 -m venv venv_3.12

# Activate virtual environment
# Windows:
.\venv_3.12\Scripts\Activate.ps1

# Linux/macOS:
source venv_3.12/bin/activate

# Verify activation (should show venv in prompt)
python --version
# Output: Python 3.12.0 (or similar)
```

### Step 3: Upgrade pip, setuptools, wheel

```bash
# Upgrade pip (required for Python 3.12)
python -m pip install --upgrade pip

# Install wheel and setuptools
pip install --upgrade setuptools wheel

# Verify
pip --version
python -m pip --version
```

### Step 4: Install Dependencies

```bash
# Install all requirements
pip install -r requirements.txt

# This will download and install:
# - Flask 3.0.0
# - SQLAlchemy 2.0.23
# - ChromaDB 0.4.24
# - And 50+ other packages

# If you get build errors, try:
pip install --no-cache-dir -r requirements.txt

# Or install with verbose output to debug:
pip install -r requirements.txt -v
```

### Step 5: Configure Environment

```bash
# Copy template
cp .env.example .env

# Edit with your values (5 required fields):
# DB_HOST=your-mysql-host
# DB_USER=your-db-user
# DB_PASSWORD=your-password
# GROQ_API_KEY=your-groq-key
# SARVAM_API_KEY=your-sarvam-key
```

### Step 6: Verify Installation

```bash
# Check Python version
python --version
# Output: Python 3.12.x

# Check imports
python -c "import flask, sqlalchemy, chromadb, redis, groq; print('✅ All imports OK')"

# Check environment
python -c "import sys; print(f'Python: {sys.version}'); print(f'Executable: {sys.executable}')"

# Run health check
python scripts/check_ari.py
```

### Step 7: Run Application

```bash
# Start the application
python main.py

# Expected output:
# [INFO] APOLLO HEALTHCARE AI AGENT - INITIALIZATION
# [INFO] Checking environment configuration...
# [INFO] Initializing MySQL Database...
# [INFO] ✅ Database connection verified
# [INFO] Starting Flask Server
# [INFO] * Running on http://0.0.0.0:8118
```

---

## Troubleshooting Python 3.12 Setup

### Issue 1: "ModuleNotFoundError: No module named 'distutils'"

**Cause**: Python 3.12 removed `distutils`  
**Solution**: 
```bash
# This is usually handled automatically by pip
# If you get this error, try:
pip install --upgrade setuptools
pip install -r requirements.txt --no-cache-dir
```

### Issue 2: "No module named '_ctypes'" (Linux)

**Cause**: Missing libffi development files  
**Solution**:
```bash
# Ubuntu/Debian
sudo apt-get install -y libffi-dev

# CentOS/RHEL
sudo yum install -y libffi-devel

# Then reinstall Python 3.12 or rebuild virtual environment
```

### Issue 3: "error: Microsoft Visual C++ 14.0 is required" (Windows)

**Cause**: Missing C++ build tools  
**Solution**:
```powershell
# Option A: Download from Microsoft
# https://visualstudio.microsoft.com/visual-cpp-build-tools/

# Option B: Use pre-built wheels (usually works)
pip install --only-binary :all: -r requirements.txt

# Option C: Use conda (easier)
conda create -n apollo python=3.12
conda activate apollo
pip install -r requirements.txt
```

### Issue 4: "sqlite3 version too old for ChromaDB"

**Cause**: System SQLite < 3.35.0  
**Solution**:
```bash
# Windows (usually not an issue)
pip install --force-reinstall pysqlite3==0.5.0

# Linux - upgrade SQLite or use pysqlite3
pip install --force-reinstall pysqlite3==0.5.0
pip install --no-cache-dir chromadb==0.4.24

# CentOS 9 specific
bash FIX_CENTOS9_SQLITE.sh
```

### Issue 5: "Failed to build mysql-connector-python"

**Cause**: Missing MySQL development files or C++ compiler  
**Solution**:
```bash
# Ubuntu/Debian
sudo apt-get install -y libmysqlclient-dev

# CentOS/RHEL
sudo yum install -y mysql-devel

# macOS
brew install mysql

# Then try again
pip install -r requirements.txt
```

### Issue 6: "asyncio.get_event_loop() deprecated"

**Cause**: Python 3.12 behavior change  
**Status**: ✅ Already fixed in our code  
**What was done**: 
- Explicit `asyncio.new_event_loop()` calls
- Explicit `asyncio.set_event_loop()` calls
- No `asyncio.get_event_loop()` in main paths

### Issue 7: "DeprecationWarning about asyncio" on startup

**Cause**: Third-party libraries using old asyncio patterns  
**Solution**: Safe to ignore - non-fatal
```bash
# Or suppress deprecation warnings
export PYTHONWARNINGS=ignore::DeprecationWarning
python main.py
```

---

## Verifying Python 3.12 Installation

### Complete Verification Checklist

```bash
# 1. Check Python version
python --version
# Expected: Python 3.12.x

# 2. Check virtual environment
which python  # or 'where python' on Windows
# Expected: path/to/venv_3.12/...

# 3. Check key imports
python -c "
import flask
import sqlalchemy
import chromadb
import redis
import numpy
import librosa
print('✅ All major imports successful')
"

# 4. Check async support
python -c "
import asyncio
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)
print('✅ Asyncio works correctly')
"

# 5. Check database
python scripts/check_ari.py

# 6. Run unit tests
pytest tests/ -v

# 7. Full application startup
python main.py
# Wait for Flask to start
# Press Ctrl+C to stop
```

---

## Performance Notes for Python 3.12

### Improvements
- **Faster startup**: ~15% faster than 3.11
- **Better error messages**: More helpful tracebacks
- **Improved async**: More efficient event loop
- **Type checking**: Faster with PEP 684 optimizations

### No Breaking Changes
✅ All code from Python 3.11 runs on Python 3.12  
✅ All existing tests pass  
✅ All dependencies are compatible  

---

## Conda Setup (Alternative)

If you prefer Conda to pip:

```bash
# Create conda environment with Python 3.12
conda create -n apollo python=3.12

# Activate environment
conda activate apollo

# Install pip packages
pip install -r requirements.txt

# Or use conda where possible
conda install -c conda-forge \
  flask sqlalchemy redis numpy librosa scipy

# Then pip for remaining
pip install -r requirements.txt
```

---

## Docker Setup (Alternative)

If you use Docker:

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    libffi-dev \
    libmysqlclient-dev \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python packages
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Run application
CMD ["python", "main.py"]
```

Build and run:
```bash
docker build -t apollo-healthcare .
docker run -p 8118:8118 --env-file .env apollo-healthcare
```

---

## System Requirements Summary

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| Python | 3.12.0 | 3.12.0+ |
| RAM | 2 GB | 4-8 GB |
| Disk | 500 MB | 2-5 GB |
| MySQL | 5.7 | 8.0+ |
| Redis | 5.0 | 7.0+ |
| Asterisk | 16 | 18-20 |
| OS | Any | Linux/macOS/Windows |

---

## Migration from Python 3.11 to 3.12

If you're upgrading from Python 3.11:

```bash
# 1. Backup current environment
cp -r venv_3.11 venv_3.11_backup

# 2. Create new Python 3.12 environment
python3.12 -m venv venv_3.12

# 3. Activate new environment
source venv_3.12/bin/activate

# 4. Install requirements
pip install -r requirements.txt

# 5. Run tests to verify
pytest tests/ -v

# 6. If all passes, delete old environment
rm -rf venv_3.11
```

---

## Support & Help

### Documentation
- Quick Start: This file (top section)
- Full Setup: README.md
- Troubleshooting: This file (troubleshooting section)
- Architecture: ARCHITECTURE_DIAGRAM.txt

### Common Checks
```bash
# Verify everything works
python scripts/check_ari.py

# Run tests
pytest tests/ -v

# Check version
python --version

# Check virtual environment
which python
```

---

## Key Python 3.12 Features (Nice to Have)

### PEP 701: Syntactic Sugar for f-strings
```python
# Python 3.12 allows nested f-strings
name = "World"
message = f"Hello {f"{name.upper()}"}"  # Now allowed!
```

### PEP 698: Override Decorator
```python
from typing import override

class Parent:
    def method(self): pass

class Child(Parent):
    @override
    def method(self): pass  # Type checker ensures parent exists
```

### Better Error Messages
```python
# Python 3.11:
# AttributeError: 'dict' object has no attribute 'items'

# Python 3.12:
# AttributeError: 'dict' object has no attribute 'items'.
# Did you mean: 'get' or 'keys' or 'values'?
```

---

## Final Checklist

- [ ] Python 3.12.0+ installed
- [ ] Virtual environment created
- [ ] pip, setuptools, wheel upgraded
- [ ] requirements.txt installed
- [ ] .env configured with 5 required variables
- [ ] Python version verified
- [ ] All imports successful
- [ ] Asyncio working correctly
- [ ] Database connection verified
- [ ] ARI WebSocket connected
- [ ] Application running on port 8118
- [ ] Live call test passed

---

## Conclusion

**Apollo Healthcare AI Agent is fully compatible with Python 3.12.0+**

You're ready to deploy!

```bash
# Ready to go?
python main.py
```

---

**Setup Date**: December 9, 2026  
**Python Version**: 3.12.0+  
**Status**: ✅ READY FOR PRODUCTION

