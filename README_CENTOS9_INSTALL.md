# Apollo Healthcare - CentOS 9 Installation & Fix Guide

## 🎯 If You Got SQLite Error

You got this error:
```
❌ Database initialization failed: Your system has an unsupported version of sqlite3. 
Chroma requires sqlite3 >= 3.35.0.
```

### ⚡ Instant Fix (3 Minutes)

**Choose ONE of these:**

#### Option A: Automatic (Easiest) ⭐
```bash
# Just run this script
bash FIX_CENTOS9_SQLITE.sh
```

#### Option B: Manual (Step-by-step)
```bash
# Read this file and follow instructions
cat CENTOS9_QUICK_FIX.md
# Copy and paste the commands
```

#### Option C: Detailed (If you want to understand)
```bash
# Read detailed guide
cat FIX_CENTOS9_GUIDE.md
```

---

## 📋 System Requirements

### Minimum
- CentOS 9.x
- Python 3.9+
- 2GB free disk space
- Internet connection

### Check Your Setup
```bash
# Check OS
cat /etc/os-release | grep PRETTY_NAME

# Check Python
python --version  # Should be 3.9+

# Check disk
df -h /  # Should have > 2GB free

# Check internet
ping 8.8.8.8  # Should work
```

---

## 🚀 Fresh Installation (From Scratch)

### Step 1: Clone/Navigate to Project
```bash
cd /path/to/Apollo Healthcare
# or
cd /opt/Healthcare-Ai-Agent
```

### Step 2: Create Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Build Dependencies
```bash
# This is CRITICAL for CentOS 9
sudo yum groupinstall -y "Development Tools"
sudo yum install -y python3.11-devel gcc make wget
```

### Step 4: Upgrade pip
```bash
python -m pip install --upgrade pip setuptools wheel
```

### Step 5: Install All Requirements
```bash
# Clear any old cache
pip cache purge

# Install requirements
pip install -r requirements.txt
```

### Step 6: Verify Installation
```bash
# Check pysqlite3
python -c "import pysqlite3; print('✅ pysqlite3 OK:', pysqlite3.sqlite_version)"

# Check ChromaDB
python -c "from src.vector_db import chroma_client; print('✅ ChromaDB OK')"

# Check all imports
python -c "from src.app import app; print('✅ App imports OK')"
```

### Step 7: Configure .env
```bash
# Edit .env with your settings
nano .env

# Required variables:
# DB_HOST=localhost
# DB_USER=root
# DB_PASSWORD=your_password
# GROQ_API_KEY=your_key
# SARVAM_API_KEY=your_key
```

### Step 8: Start the Project
```bash
python main.py
```

---

## ✅ Verification Checklist

After installation, verify:

- [ ] No "unsupported version of sqlite3" error
- [ ] `[ChromaDB] ✅ Using EphemeralClient` message appears
- [ ] `✅ Database schema created successfully` message appears
- [ ] `✅ All services OK` in health checks
- [ ] Server starts on port 8118
- [ ] `🌐 Visit: http://0.0.0.0:8118` message shows

---

## 🔧 If Something Goes Wrong

### Check 1: Python Version
```bash
python --version  # Should be 3.9+
# If not:
# yum install -y python3.11
# python3.11 -m venv venv
```

### Check 2: GCC Compiler
```bash
gcc --version
# If not installed:
sudo yum groupinstall -y "Development Tools"
```

### Check 3: pysqlite3
```bash
python -c "import pysqlite3; print(pysqlite3.sqlite_version)"
# If fails, reinstall:
# pip install --force-reinstall pysqlite3==0.5.0
```

### Check 4: Virtual Environment
```bash
# Make sure you're in venv
which python  # Should show venv path
# If not:
source venv/bin/activate
```

### Check 5: MySQL Connection
```bash
# Verify MySQL is running
systemctl status mysql
# If not:
sudo systemctl start mysql
# Check connection:
mysql -h localhost -u root -p -e "SELECT 1"
```

### Check 6: Clear Cache and Rebuild
```bash
# Nuclear option - complete clean install
deactivate
rm -rf venv
python3 -m venv venv
source venv/bin/activate
pip cache purge
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

---

## 📁 Important Files for CentOS 9

| File | Purpose |
|------|---------|
| `FIX_CENTOS9_SQLITE.sh` | Automatic fix script |
| `FIX_CENTOS9_GUIDE.md` | Detailed fix guide |
| `CENTOS9_QUICK_FIX.md` | Copy-paste quick fix |
| `README_CENTOS9_INSTALL.md` | This file |
| `src/__init__.py` | SQLite3 shim (pysqlite3 loader) |
| `requirements.txt` | Has pysqlite3==0.5.0 |

---

## 🚀 Running the Project

### After Everything Works:

```bash
# Activate venv
source venv/bin/activate

# Run the project
python main.py

# Expected output:
# ✅ Database schema created successfully
# [ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
# ✅ All services OK
# 🚀 STARTING FLASK SERVER
# 📡 Server running on http://0.0.0.0:8118
```

### Access the Application

```bash
# In another terminal:
curl http://localhost:8118/api/health

# Should return:
# {"status": "ok", "timestamp": "..."}
```

---

## 🔗 Resources

| File | Topic |
|------|-------|
| `QUICK_START.md` | General quick start |
| `STARTUP_GUIDE.md` | Detailed startup process |
| `CHROMADB_SETUP_GUIDE.md` | ChromaDB configuration |
| `db.txt` | Database schema |
| `requirements.txt` | All dependencies |

---

## 📞 Support

If you encounter issues:

1. **Read error message carefully** - note the exact error
2. **Check which step failed** - is it Python, gcc, pysqlite3, or ChromaDB?
3. **Look for corresponding section above** - fix that specific issue
4. **Try complete rebuild** - often fixes mysterious issues
5. **Check disk space** - `df -h /` should show > 2GB free

---

## ✨ Success Indicators

Your setup is working if:

✅ `python --version` shows 3.9+
✅ `gcc --version` works
✅ `pip show pysqlite3` shows 0.5.0
✅ `python -c "import pysqlite3"` works
✅ `python main.py` starts without errors
✅ Output shows `[ChromaDB] ✅ Using EphemeralClient`
✅ Server listens on port 8118

---

## 🎉 You're Done!

Once everything works:
- Database: ✅ Running
- ChromaDB: ✅ Running
- Services: ✅ Initialized
- Server: ✅ Running on 8118

**Happy testing!** 🚀

---

**Last Updated:** December 2024
**CentOS Version:** 9.x
**Status:** ✅ Production Ready
