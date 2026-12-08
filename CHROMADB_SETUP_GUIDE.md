# ChromaDB Setup Guide - Apollo Healthcare AI Agent

## Overview

ChromaDB is used for semantic search of medical tests, packages, and FAQ data. This guide explains how to resolve SQLite version conflicts and configure ChromaDB for optimal performance.

---

## ⚠️ SQLite 3.35.0 Error - Quick Fix

**Error:**
```
RuntimeError: Your system has an unsupported version of sqlite3. 
Chroma requires sqlite3 >= 3.35.0.
```

**Solution:** The system automatically uses **EphemeralClient (in-memory)** which requires NO SQLite at all.

If you still get the error:
1. ✅ **Recommended**: Use EphemeralClient (default) - no changes needed
2. Use HttpClient with remote ChromaDB server
3. Upgrade SQLite on your system

---

## Configuration Modes

### Mode 1: EphemeralClient (IN-MEMORY) - ✅ RECOMMENDED

**What it is:**
- ChromaDB runs entirely in RAM
- Data is NOT persisted to disk
- No SQLite dependency
- Perfect for call session embeddings (data is temporary anyway)

**When to use:**
- Production deployments (no external dependencies)
- Development/testing
- When SQLite version conflicts occur

**Setup:**
```bash
# No setup needed - it's the default!
# Just run:
python main.py
```

**Performance:**
- Fastest option (~1-5ms per query)
- Uses ~100-200MB RAM for full test/package database

**Data persistence:**
- ❌ NOT persisted - resets on app restart
- ✅ OK for call data (temporary embeddings)
- ⚠️ Not suitable if you need permanent embedding storage

**Logs:**
```
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
```

---

### Mode 2: HttpClient (REMOTE SERVER) - Fallback

**What it is:**
- ChromaDB runs as a separate microservice
- Your app connects via HTTP API
- Persistent data storage
- Can be shared across multiple instances

**When to use:**
- Need persistent embeddings across restarts
- Multiple app instances sharing embeddings
- Want separation of concerns

**Setup:**

**Option A: Docker (Recommended)**
```bash
# Install Docker if needed
# Then run ChromaDB server:
docker run -d \
  --name chromadb \
  -p 8000:8000 \
  chromadb/chroma:latest

# Verify it's running:
curl http://localhost:8000/api/v1/heartbeat
# Should return: 1
```

**Option B: Python Package**
```bash
pip install chromadb

# Start server
chroma run --host localhost --port 8000
```

**Configure in .env:**
```env
CHROMADB_HOST=localhost
CHROMADB_PORT=8000
# or remote server:
CHROMADB_HOST=192.168.1.100
CHROMADB_PORT=8000
```

**Logs:**
```
[ChromaDB] ✅ Using HttpClient (localhost:8000)
```

---

### Mode 3: PersistentClient (LOCAL SQLITE) - Last Resort

**What it is:**
- ChromaDB stores data in local SQLite database
- Data persists across restarts
- Requires SQLite 3.35.0+

**When to use:**
- Only if you have SQLite 3.35.0+
- And you don't want external microservices
- And you want persistent embeddings

**Requirements:**
```bash
# Check SQLite version
sqlite3 --version
# Should show >= 3.35.0

# If not, upgrade:
sudo yum update sqlite -y          # CentOS/RHEL
sudo apt-get install sqlite3 -y    # Ubuntu/Debian
```

**Data location:**
```
./chromadb_data/
├── chroma.db
├── index/
└── ...
```

---

## Troubleshooting

### Issue: "unsupported version of sqlite3"

**Root Cause:** Old SQLite version + trying to use PersistentClient

**Solution (pick one):**

**✅ Option 1: Use EphemeralClient (Recommended)**
```bash
# Already the default! Just run:
python main.py

# Check logs:
# [ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
```

**✅ Option 2: Use HttpClient with Docker**
```bash
# Start ChromaDB server separately:
docker run -p 8000:8000 chromadb/chroma

# Then run app:
python main.py

# Check logs:
# [ChromaDB] ✅ Using HttpClient (localhost:8000)
```

**Option 3: Upgrade SQLite (Advanced)**
```bash
# Build from source
cd /tmp
wget https://www.sqlite.org/2023/sqlite-autoconf-3420000.tar.gz
tar xzf sqlite-autoconf-3420000.tar.gz
cd sqlite-autoconf-3420000
./configure --prefix=/usr/local
make
sudo make install

# Update library path
export LD_LIBRARY_PATH=/usr/local/lib:$LD_LIBRARY_PATH

# Verify
/usr/local/bin/sqlite3 --version  # Should be >= 3.35.0
```

---

### Issue: "Could not connect to ChromaDB server"

**Cause:** HttpClient mode but server not running

**Solution:**
```bash
# Check if server is running:
curl http://localhost:8000/api/v1/heartbeat

# If not, start it:
docker run -p 8000:8000 chromadb/chroma

# Or check logs for auto-fallback:
# [ChromaDB] ⚠️ HttpClient failed: ...
# [ChromaDB] ⚠️ Using PersistentClient (requires SQLite 3.35.0+)
```

---

### Issue: High RAM usage with EphemeralClient

**Cause:** Entire vector DB loaded in memory

**Solution:**

**Option 1: Accept it** (100-200MB is normal for full test/package DB)

**Option 2: Use HttpClient** (distributes load to separate service)

**Option 3: Reduce collections:**
```python
# In src/vector_db.py, comment out unused collections:
# VectorDatabase._get_or_create_collection("faq")  # Can be disabled
# VectorDatabase._get_or_create_collection("prep_rules")  # Optional
```

---

## Performance Comparison

| Mode | Speed | RAM | Persistence | Setup | External Deps |
|------|-------|-----|-------------|-------|---------------|
| EphemeralClient | ⚡⚡⚡ Fast | 100-200MB | ❌ No | ✅ None | ❌ None |
| HttpClient | ⚡⚡ Medium | ~50MB app | ✅ Yes | 1 cmd | ✅ Docker/Server |
| PersistentClient | ⚡ Slow | ~20MB app | ✅ Yes | ✅ None | ⚠️ SQLite 3.35+ |

---

## Recommended Setup by Environment

### Development
```bash
# Use EphemeralClient (fastest for local dev)
python main.py
# Logs: [ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
```

### Production - Single Server
```bash
# Option A: EphemeralClient (simplest)
python main.py

# Option B: HttpClient + Docker (if persistent embeddings needed)
docker run -d -p 8000:8000 chromadb/chroma
python main.py
```

### Production - Multiple Servers
```bash
# Use HttpClient with centralized ChromaDB server
# Server 1: ChromaDB
docker run -d -p 8000:8000 chromadb/chroma

# Servers 2-N: Apollo AI Agents
# Set in .env:
CHROMADB_HOST=chromadb-server.internal
CHROMADB_PORT=8000

python main.py  # On each server
```

---

## Logging Output

**What you should see on startup:**

**Success - EphemeralClient:**
```
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
[ChromaDB] ✅ Using HttpClient (localhost:8000)
✓ ChromaDB collections initialized
```

**Success - HttpClient:**
```
[ChromaDB] ⚠️ EphemeralClient failed: ...
[ChromaDB] ✅ Using HttpClient (localhost:8000)
✓ ChromaDB collections initialized
```

**Warning - Fallback to PersistentClient:**
```
[ChromaDB] ⚠️ EphemeralClient failed: ...
[ChromaDB] ⚠️ HttpClient failed: ...
[ChromaDB] ⚠️ Using PersistentClient (requires SQLite 3.35.0+)
✓ ChromaDB collections initialized
```

**Error - All modes failed:**
```
[ChromaDB] ❌ All ChromaDB clients failed: RuntimeError: Your system has an unsupported version of sqlite3...
ChromaDB initialization failed. Options:
1. Upgrade SQLite: sudo yum update sqlite -y
2. Use remote ChromaDB: set CHROMADB_HOST/CHROMADB_PORT
3. See: https://docs.trychroma.com/troubleshooting#sqlite
```

---

## Configuration Reference

### .env Settings

```env
# ============================================================
# CHROMADB CONFIGURATION
# ============================================================

# HttpClient fallback settings (only used if EphemeralClient fails)
CHROMADB_HOST=localhost
CHROMADB_PORT=8000

# Optional: Force specific mode
# Values: auto (default), ephemeral, http, persistent
# CHROMADB_MODE=ephemeral
```

### Code Files Modified

**src/vector_db.py** - Client initialization with priority logic
```python
# Lines 13-43: ChromaDB client initialization
# Priority: EphemeralClient > HttpClient > PersistentClient
```

**src/config.py** - Configuration loading
```python
# Lines 187-191: CHROMADB_HOST and CHROMADB_PORT settings
```

---

## FAQ

**Q: Will I lose data if app restarts with EphemeralClient?**
A: Yes, embeddings are lost. But that's OK because they're recreated on startup from the MySQL database. Test/package data never leaves MySQL.

**Q: Which mode should I use for production?**
A: EphemeralClient (default) is recommended. It has zero external dependencies and is the fastest. If you need persistent embeddings, use HttpClient with Docker.

**Q: Can I switch modes without code changes?**
A: Yes! The fallback logic tries all three modes automatically. Just adjust CHROMADB_HOST/PORT in .env or run separate ChromaDB server.

**Q: How much disk space does ChromaDB need?**
A: ~50-100MB for persistent storage (HttpClient/PersistentClient). EphemeralClient uses only RAM (100-200MB).

**Q: Is ChromaDB required?**
A: Yes, for semantic search. But it fails gracefully - if all modes fail, app still starts (search just won't work optimally).

---

## Additional Resources

- [ChromaDB Documentation](https://docs.trychroma.com/)
- [SQLite Downloads](https://www.sqlite.org/download.html)
- [Docker ChromaDB](https://hub.docker.com/r/chromadb/chroma)
- [Apollo Healthcare Docs](./README.md)

---

**Last Updated:** December 2024
**Python Version:** 3.9+
**ChromaDB Version:** 0.4.24
