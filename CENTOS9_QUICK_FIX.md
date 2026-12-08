# CentOS 9 - Quick Fix (Copy & Paste)

## ⚡ 2-Minute Fix

### Copy and paste THESE commands:

```bash
# 1. Activate virtual environment
source venv/bin/activate

# 2. Install build tools
sudo yum groupinstall -y "Development Tools"
sudo yum install -y python3.11-devel gcc make

# 3. Upgrade pip
python -m pip install --upgrade pip setuptools wheel

# 4. Clear cache and reinstall
pip cache purge
pip uninstall -y chromadb pysqlite3
pip install --no-cache-dir --force-reinstall pysqlite3==0.5.0
pip install --no-cache-dir chromadb==0.4.24

# 5. Verify
python -c "import pysqlite3; print('✅ SQLite fixed:', pysqlite3.sqlite_version)"

# 6. Run project
python main.py
```

---

## ✅ Expected Output

```
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
✅ ChromaDB collections initialized
🚀 Server running on http://0.0.0.0:8118
```

---

## 🔧 If Still Not Working

```bash
# Option 1: Complete rebuild
source venv/bin/activate
pip install --force-reinstall pysqlite3==0.5.0

# Option 2: Nuclear option
deactivate
rm -rf venv
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

---

## ✅ Quick Verification

```bash
# Test 1
python -c "import pysqlite3; print(pysqlite3.sqlite_version)"
# Should print: 3.44.0 (or >= 3.35.0)

# Test 2
python -c "from src.vector_db import chroma_client; print('OK')"
# Should print: OK

# Test 3
python main.py
# Should start without SQLite errors
```

---

**That's it!** 🎉
