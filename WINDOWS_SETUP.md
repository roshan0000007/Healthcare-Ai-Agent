# Apollo Healthcare AI Agent - Windows Setup Guide

**Platform**: Windows 10/11  
**Python**: 3.12.0+  
**Shell**: PowerShell  
**Status**: ✅ Full Support

---

## Quick Start for Windows (10 Minutes)

### Prerequisites Check
Before starting, make sure you have:
- [ ] Windows 10 or Windows 11
- [ ] Internet connection (for downloads)
- [ ] Administrator access (for some installations)
- [ ] At least 5 GB free disk space

### Step-by-Step Setup

#### Step 1: Download & Install Python 3.12 (3 Minutes)

**Option A: Official Installer (Recommended)**

1. Go to https://www.python.org/downloads/
2. Click "Download Python 3.12.x"
3. Run installer
4. **Important**: Check ✅ "Add Python 3.12 to PATH"
5. Click "Install Now"
6. Wait for completion

**Option B: Chocolatey Package Manager**
```powershell
# If you have Chocolatey installed:
choco install python --version=3.12.0

# Verify:
python --version
```

**Verify Installation:**
```powershell
# Open PowerShell and check:
python --version
# Output: Python 3.12.0 (or similar)

# Check pip:
pip --version
# Output: pip 23.x.x from C:\...\python312
```

#### Step 2: Clone Repository (1 Minute)

```powershell
# Using Git (requires Git for Windows installed)
git clone <repo_url>
cd Apollo-Healthcare

# Or download ZIP and extract manually:
# 1. Click Code → Download ZIP
# 2. Extract to C:\Users\YourUsername\Apollo-Healthcare
# 3. Open PowerShell and navigate: cd C:\Users\YourUsername\Apollo-Healthcare
```

#### Step 3: Create Virtual Environment (1 Minute)

```powershell
# Navigate to project directory
cd Apollo-Healthcare

# Create virtual environment
python -m venv venv_3.12

# Activate virtual environment
.\venv_3.12\Scripts\Activate.ps1

# Your prompt should now show: (venv_3.12) PS>
```

**If activation fails:**
```powershell
# PowerShell execution policy issue?
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# Then try again:
.\venv_3.12\Scripts\Activate.ps1
```

#### Step 4: Upgrade pip & Install Dependencies (3 Minutes)

```powershell
# Make sure virtual environment is active (should show (venv_3.12) in prompt)

# Upgrade pip, setuptools, wheel
python -m pip install --upgrade pip setuptools wheel

# Install all dependencies (this takes 2-3 minutes)
pip install -r requirements.txt

# Verify installation:
python -c "import flask, sqlalchemy, redis, groq; print('✅ All imports OK')"
```

#### Step 5: Configure Environment (2 Minutes)

```powershell
# Copy template
copy .env.example .env

# Open .env in Notepad (or VS Code)
notepad .env

# Or using Notepad++:
# notepad++ .env

# Edit these 5 required fields:
# ARI_URL=http://your-asterisk-ip:8088
# ARI_USER=your-ari-user
# ARI_PASS=your-ari-password
# GROQ_API_KEY=your-groq-api-key
# SARVAM_API_KEY=your-sarvam-api-key
```

#### Step 6: Verify Setup (1 Minute)

```powershell
# Check Python version
python --version

# Run verification script
python scripts\check_ari.py

# Expected output:
# ✅ ARI authenticated successfully
# ✅ Stasis app 'Health_STS' is registered
```

#### Step 7: Run Application (1 Minute)

```powershell
# Start the application
python main.py

# Expected output:
# [INFO] APOLLO HEALTHCARE AI AGENT - INITIALIZATION
# [INFO] ✅ Database connection verified
# [INFO] Starting Flask Server
# [INFO] * Running on http://0.0.0.0:8118

# Keep this window open (Ctrl+C to stop)
```

#### Step 8: Test Live Call

```powershell
# In another PowerShell window:
# 1. Place call to 7971100726
# 2. Follow: docs\CALL_TEST.md
# 3. Hear language selection prompt
# 4. Press DTMF digit (1/2/3)
# 5. Hear greeting in selected language
```

---

## Common Windows Issues & Fixes

### Issue: "python command not found"

**Cause**: Python not in PATH  
**Fix**:
```powershell
# Option 1: Reinstall with "Add Python to PATH" checked
# 1. Go to Control Panel → Programs → Programs and Features
# 2. Find "Python 3.12"
# 3. Click Modify
# 4. Check "Add Python to PATH"
# 5. Click Finish

# Option 2: Verify PATH
# Open Settings → Environment Variables
# Check if Python folder is in Path

# Option 3: Use full path
C:\Users\YourUsername\AppData\Local\Programs\Python\Python312\python.exe --version

# Option 4: Try python3 instead
python3 --version
```

### Issue: "ExecutionPolicy" error when activating venv

**Cause**: PowerShell execution policy blocks script  
**Fix**:
```powershell
# Option 1: Set execution policy (one-time)
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# Option 2: Use cmd.exe instead
cmd.exe
cd Apollo-Healthcare
venv_3.12\Scripts\activate.bat

# Option 3: Use PowerShell with bypass
powershell -ExecutionPolicy Bypass -NoProfile -Command ".\venv_3.12\Scripts\Activate.ps1"
```

### Issue: "pip install fails with error"

**Common causes and fixes**:
```powershell
# 1. Upgrade pip first
python -m pip install --upgrade pip

# 2. Use --no-cache-dir flag
pip install --no-cache-dir -r requirements.txt

# 3. Install one-by-one to find problem
pip install flask
pip install sqlalchemy
pip install -r requirements.txt

# 4. If C++ build tools needed
# Download: https://visualstudio.microsoft.com/visual-cpp-build-tools/
```

### Issue: "sqlite3 version too old"

**Cause**: ChromaDB needs SQLite 3.35.0+  
**Fix**:
```powershell
# Windows usually has this built-in, but try:
pip install --force-reinstall pysqlite3==0.5.0

# If that doesn't work, use conda instead:
conda create -n apollo python=3.12
conda activate apollo
pip install -r requirements.txt
```

### Issue: "MySQL connection failed"

**Cause**: MySQL not running or wrong credentials  
**Fix**:
```powershell
# Check MySQL is running
# Windows Services (Ctrl+Shift+Esc) → MySQL80 (or similar) should be "Running"

# Or start from Services:
# 1. Press Windows+R
# 2. Type: services.msc
# 3. Find MySQL service
# 4. Right-click → Start

# Test connection
python -c "import mysql.connector; conn = mysql.connector.connect(host='localhost', user='root', password='your-password'); print('✅ MySQL OK')"

# Verify .env credentials:
notepad .env
# Check: DB_HOST, DB_USER, DB_PASSWORD, DB_NAME
```

### Issue: "Redis connection failed"

**Cause**: Redis not running  
**Fix**:
```powershell
# Option 1: Use Windows Subsystem for Linux (WSL)
# In PowerShell (as admin):
wsl --install
wsl
sudo apt-get install redis-server
redis-server

# Option 2: Use Memurai (Windows Redis port)
# Download from https://github.com/microsoftarchive/redis/releases

# Option 3: Use Docker
# Install Docker Desktop
# Run: docker run -d -p 6379:6379 redis:latest

# Test Redis
python -c "import redis; r = redis.Redis(); r.ping(); print('✅ Redis OK')"
```

### Issue: "Visual C++ build tools missing"

**Cause**: Some packages need compilation  
**Fix**:
```powershell
# Option 1: Install Visual C++ Build Tools
# Download from: https://visualstudio.microsoft.com/visual-cpp-build-tools/

# Option 2: Use pre-built wheels
pip install --only-binary :all: -r requirements.txt

# Option 3: Try again with newer pip
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Issue: "ModuleNotFoundError when running main.py"

**Cause**: Virtual environment not activated  
**Fix**:
```powershell
# Check if venv is activated (should show (venv_3.12) in prompt)
# If not:
.\venv_3.12\Scripts\Activate.ps1

# Then run:
python main.py
```

---

## Advanced Windows Setup

### Using Conda Instead of venv

```powershell
# Install Miniconda from: https://docs.conda.io/projects/miniconda/

# Create environment
conda create -n apollo python=3.12

# Activate
conda activate apollo

# Install dependencies
pip install -r requirements.txt
```

### Using Docker on Windows

```powershell
# Install Docker Desktop for Windows
# Download from: https://www.docker.com/products/docker-desktop

# Create Dockerfile (already provided or create one)
# Build image
docker build -t apollo-healthcare .

# Run container
docker run -p 8118:8118 --env-file .env apollo-healthcare
```

### Setting Up Automatic Startup

```powershell
# Create a batch file: start-apollo.bat
@echo off
cd C:\Users\YourUsername\Apollo-Healthcare
call venv_3.12\Scripts\activate.bat
python main.py
pause

# Create Task Scheduler job:
# 1. Press Windows+R → taskschd.msc
# 2. Create Basic Task → Name: "Apollo Healthcare"
# 3. Trigger: At logon
# 4. Action: Start program → start-apollo.bat
# 5. Check "Run with highest privileges"
```

### Using VS Code

```powershell
# Install VS Code: https://code.visualstudio.com/

# Open project in VS Code
code .

# Select Python 3.12 interpreter:
# 1. Ctrl+Shift+P
# 2. "Python: Select Interpreter"
# 3. Choose ".\venv_3.12\Scripts\python.exe"

# Run in integrated terminal:
# Ctrl+`
# python main.py
```

---

## Windows System Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| OS | Windows 10 Build 19041+ | Windows 11 |
| RAM | 2 GB | 4-8 GB |
| Disk | 500 MB | 2-5 GB |
| Python | 3.12.0 | 3.12.1+ |
| pip | 23.0+ | Latest |

---

## Verifying Windows Installation

### Complete Checklist

```powershell
# 1. Check Python version
python --version
# Expected: Python 3.12.x

# 2. Check pip version
pip --version
# Expected: pip 23.x.x

# 3. Check virtual environment
Get-Command python
# Expected: path\to\venv_3.12\Scripts\python.exe

# 4. Check imports
python -c "
import flask, sqlalchemy, redis, numpy, librosa
print('✅ All imports OK')
"

# 5. Run application
python main.py
# Wait for Flask startup, then Ctrl+C
```

### Detailed Health Check

```powershell
# Full diagnostic
python -c "
import sys
import platform

print(f'Python: {sys.version}')
print(f'Platform: {platform.platform()}')
print(f'Executable: {sys.executable}')
print(f'Path: {sys.path[:2]}')

# Test imports
packages = ['flask', 'sqlalchemy', 'redis', 'numpy', 'groq', 'chromadb']
for pkg in packages:
    try:
        __import__(pkg)
        print(f'✅ {pkg}')
    except ImportError as e:
        print(f'❌ {pkg}: {e}')
"
```

---

## Running on Windows Server

If running on Windows Server (2016, 2019, 2022):

```powershell
# 1. Install Python 3.12 from https://www.python.org/downloads/
# 2. Set up virtual environment (same as above)
# 3. Run as Service using NSSM:

# Download NSSM: https://nssm.cc/download
# Extract to C:\Program Files\nssm

# Install as service:
C:\Program Files\nssm\win64\nssm.exe install ApolloHealthcare `
  C:\Users\YourUsername\Apollo-Healthcare\venv_3.12\Scripts\python.exe `
  C:\Users\YourUsername\Apollo-Healthcare\main.py

# Start service:
sc start ApolloHealthcare

# Check status:
sc query ApolloHealthcare
```

---

## Support & Troubleshooting

### Where to Find Help

1. **This Guide**: WINDOWS_SETUP.md (you are here)
2. **General Setup**: README.md
3. **Python 3.12**: PYTHON_3_12_SETUP.md
4. **Testing**: docs\CALL_TEST.md
5. **Configuration**: .env.example

### Quick Commands Reference

```powershell
# Check Python
python --version

# Activate venv
.\venv_3.12\Scripts\Activate.ps1

# Deactivate venv
deactivate

# View dependencies
pip list

# Update package
pip install --upgrade <package-name>

# Reinstall requirements
pip install --force-reinstall -r requirements.txt

# Run tests
pytest tests\ -v

# Run health check
python scripts\check_ari.py

# Run application
python main.py

# Stop application
Ctrl+C
```

---

## Next Steps After Setup

1. ✅ Verify setup with `python scripts\check_ari.py`
2. ✅ Run application with `python main.py`
3. ✅ Place live test call to 7971100726
4. ✅ Follow `docs\CALL_TEST.md` for verification
5. ✅ Monitor logs for any errors
6. ✅ Configure Asterisk dialplan (see docs\PHASE_6_DIALPLAN_SETUP.md)

---

## Windows-Specific Best Practices

### 1. Keep Virtual Environment Safe
```powershell
# Don't modify venv files directly
# Don't share venv across projects
# Delete and recreate if corrupted
```

### 2. Use UNC Paths for Network Shares
```powershell
# Instead of: Z:\Apollo-Healthcare
# Use: \\server\share\Apollo-Healthcare
```

### 3. Set Environment Variables Permanently
```powershell
# Instead of editing .env each time
# Set Windows environment variables:
# 1. Settings → System → Environment Variables
# 2. Add: DB_HOST, DB_USER, DB_PASSWORD, etc.
```

### 4. Use Long Path Support
```powershell
# If paths exceed 260 characters:
# Registry: HKLM\SYSTEM\CurrentControlSet\Control\FileSystem
# Set LongPathsEnabled to 1
```

---

## Conclusion

You should now have Apollo Healthcare AI Agent running on Windows with Python 3.12!

```powershell
# Ready? Start here:
.\venv_3.12\Scripts\Activate.ps1
python main.py
```

For issues, check **Troubleshooting** section above.

---

**Setup Date**: December 9, 2026  
**Platform**: Windows 10/11  
**Python**: 3.12.0+  
**Status**: ✅ READY

