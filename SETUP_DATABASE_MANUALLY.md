# Manual Database Setup Guide

## ⚠️ Important Change

**main.py NO LONGER automatically creates tables or loads seed data.**

You must set up the database manually before running the application.

---

## Quick Start (3 steps)

### Step 1: Create Database Tables

```bash
python -c "from src.app import app, db; app.app_context().push(); db.create_all()"
```

**Expected output:**
```
(no output = success)
```

### Step 2: Load Seed Data (Optional)

```bash
python seed_data.py
```

**Expected output:**
```
Seeding database...
✅ Seed data loaded successfully
```

### Step 3: Run the Application

```bash
python main.py
```

**Expected output:**
```
════════════════════════════════════════════════════════════════════════════════
APOLLO HEALTHCARE AI AGENT - INITIALIZATION
════════════════════════════════════════════════════════════════════════════════

📋 Checking environment configuration...
✅ DB_HOST
✅ DB_USER
✅ DB_PASSWORD
✅ DB_NAME
✅ REDIS_HOST
✅ REDIS_PORT
✅ GROQ_API_KEY
✅ SARVAM_API_KEY

🗄️  Initializing MySQL Database...
✅ Database connection verified

🔍 Initializing ChromaDB Vector Database...
✅ ChromaDB collections initialized

🔧 Initializing services...
✅ TTS Service initialized
✅ STT Service initialized
✅ LLM Service (Groq) ready

🏥 Running health checks...
  Health Check Results:
    ✅ MySQL: OK
    ✅ Redis: OK
    ✅ ChromaDB: OK
    ✅ GROQ: OK

════════════════════════════════════════════════════════════════════════════════
🚀 STARTING FLASK SERVER
════════════════════════════════════════════════════════════════════════════════
```

---

## Detailed Steps

### 1. Create Database Tables

**Option A: Python Script** (Recommended)
```bash
python -c "
from src.app import app, db
print('Creating database tables...')
app.app_context().push()
db.create_all()
print('✅ Tables created successfully')
"
```

**Option B: Interactive Python**
```bash
python
>>> from src.app import app, db
>>> app.app_context().push()
>>> db.create_all()
>>> print('✅ Done')
>>> exit()
```

**Option C: Using Flask CLI**
```bash
flask shell
>>> db.create_all()
>>> exit()
```

### 2. Verify Tables Created

```bash
# Connect to MySQL
mysql -h localhost -u root -pSeatech@123 apolloAi

# In MySQL, run:
SHOW TABLES;
```

**Expected output:**
```
+---------------------+
| Tables_in_apolloAi  |
+---------------------+
| tenants             |
| tests               |
| patients            |
| call_logs           |
| leads               |
| (other tables)      |
+---------------------+
```

### 3. Load Seed Data (Optional)

**Option A: Run Seed Script**
```bash
python seed_data.py
```

**Option B: Run as Module**
```bash
python -m seed_data
```

**Option C: Manual Python**
```bash
python -c "
from seed_data import seed_database
seed_database()
print('✅ Seed data loaded')
"
```

### 4. Verify Data Loaded

```bash
python -c "
from src.app import app, db
from src.models import Tenant, Test, Patient

app.app_context().push()

tenants = db.session.query(Tenant).count()
tests = db.session.query(Test).count()
patients = db.session.query(Patient).count()

print(f'📊 Database Status:')
print(f'   Tenants: {tenants}')
print(f'   Tests: {tests}')
print(f'   Patients: {patients}')
"
```

**Expected output:**
```
📊 Database Status:
   Tenants: 2
   Tests: 7
   Patients: 5
```

### 5. Run Application

```bash
python main.py
```

---

## First Time Setup Checklist

- [ ] MySQL running: `sudo systemctl status mysqld`
- [ ] Database exists: `mysql -u root -pSeatech@123 -e "SHOW DATABASES;" | grep apolloAi`
- [ ] Tables created: `python -c "from src.app import app, db; app.app_context().push(); db.create_all()"`
- [ ] (Optional) Seed data loaded: `python seed_data.py`
- [ ] Connection test passes: `python test_connection_fix.py`
- [ ] App starts: `python main.py`

---

## Troubleshooting

### "No such table" Error

**Cause:** Database tables not created

**Fix:**
```bash
python -c "from src.app import app, db; app.app_context().push(); db.create_all()"
```

### "Access denied" Error

**Cause:** MySQL password incorrect or MySQL not running

**Fix:**
```bash
# Check MySQL is running
sudo systemctl status mysqld

# If not, start it
sudo systemctl start mysqld

# Test connection
mysql -h localhost -u root -pSeatech@123 -e "SELECT 1;"
```

### "Database doesn't exist" Error

**Cause:** apolloAi database not created

**Fix:**
```bash
mysql -h localhost -u root -pSeatech@123 -e "CREATE DATABASE apolloAi CHARACTER SET utf8mb4;"
```

### "No seed data showing"

**Cause:** Seed data not loaded

**Fix:**
```bash
python seed_data.py
```

### App starts but database is empty

**Cause:** Seed data not loaded (this is normal)

**Fix:** Run `python seed_data.py` if you want sample data

---

## Automation Script

**Create `setup_database.sh`:**

```bash
#!/bin/bash

echo "================================"
echo "Apollo Healthcare - Database Setup"
echo "================================"

echo ""
echo "1. Creating database tables..."
python -c "
from src.app import app, db
app.app_context().push()
db.create_all()
print('✅ Tables created')
" || { echo "❌ Failed to create tables"; exit 1; }

echo ""
echo "2. Loading seed data..."
python seed_data.py || { echo "❌ Failed to load seed data"; exit 1; }

echo ""
echo "3. Verifying setup..."
python -c "
from src.app import app, db
from src.models import Tenant, Test, Patient

app.app_context().push()
tenants = db.session.query(Tenant).count()
tests = db.session.query(Test).count()
patients = db.session.query(Patient).count()

print(f'✅ Database ready:')
print(f'   Tenants: {tenants}')
print(f'   Tests: {tests}')
print(f'   Patients: {patients}')
" || { echo "❌ Verification failed"; exit 1; }

echo ""
echo "================================"
echo "✅ Database setup complete!"
echo "================================"
echo ""
echo "Next: python main.py"
```

**Run it:**
```bash
chmod +x setup_database.sh
bash setup_database.sh
```

---

## CI/CD Pipeline Integration

### GitHub Actions Example

```yaml
- name: Setup Database
  run: |
    python -c "from src.app import app, db; app.app_context().push(); db.create_all()"
    python seed_data.py
    
- name: Run Tests
  run: pytest

- name: Start App
  run: python main.py &
```

### Docker Example

```dockerfile
# In Dockerfile
RUN python -c "from src.app import app, db; app.app_context().push(); db.create_all()" && \
    python seed_data.py

CMD ["python", "main.py"]
```

---

## Environment Variables

Make sure your `.env` file has:

```
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=Seatech@123
DB_NAME=apolloAi
```

---

## Production Deployment

### Pre-Deployment Checklist

```bash
# 1. Create database
mysql -h prod-db.example.com -u prod_user -p -e "CREATE DATABASE apolloAi;"

# 2. Create tables
export DB_HOST=prod-db.example.com
export DB_USER=prod_user
export DB_PASSWORD=your_secure_password
python -c "from src.app import app, db; app.app_context().push(); db.create_all()"

# 3. Load production seed data (if needed)
python seed_data.py

# 4. Test connection
python test_connection_fix.py

# 5. Run app
python main.py
```

---

## References

- **main.py**: Application startup (no longer creates DB)
- **seed_data.py**: Manual seed data loader
- **src/app.py**: Flask application and database setup
- **src/models.py**: Database models (defines table structure)
- **.env**: Configuration file (must have DB credentials)

---

**Status**: ✅ Database must be manually set up
**Last Updated**: December 2024
**Breaking Change**: Yes - main.py no longer creates tables
**Migration**: See "Quick Start" section above
