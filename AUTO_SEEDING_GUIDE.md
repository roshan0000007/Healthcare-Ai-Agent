# Auto-Seeding Guide - Apollo Healthcare

## Overview

The `main.py` file has been updated to **automatically create tables and seed data** on first run. No manual database setup needed!

---

## How It Works

### Flow Diagram

```
1. python main.py runs
   ↓
2. Check environment variables
   ↓
3. Create all database tables (if not exist)
   ↓
4. Initialize ChromaDB collections
   ↓
5. Check if database is empty
   ├─ YES: Automatically run seed_database()
   │       - Creates tenants (Apollo, Suraksha)
   │       - Creates all tests (CBC, TSH, BS, HBA1C, LIPID, KFT, LFT)
   │       - Creates test aliases (search keywords)
   │       - Creates packages (ProHealth Super, Executive, etc)
   │       - Creates package items (tests in packages)
   │       - Creates slots (appointment availability)
   │       - Creates demo patients (5 patients)
   │       - Seeds ChromaDB with documents
   │
   └─ NO: Skip seeding (data already exists)
   ↓
6. Initialize services (TTS, STT, LLM)
   ↓
7. Run health checks
   ↓
8. Start Flask server on port 8118
```

---

## First Run - What Happens

### Expected Output (First Time)

```
📋 Checking environment configuration...
  ✅ DB_HOST
  ✅ DB_USER
  ...all checks pass...

🗄️  Initializing MySQL Database...
✅ Database schema created successfully
✅ Database connection verified

🔍 Initializing ChromaDB Vector Database...
[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)
✅ ChromaDB collections initialized

🌱 Checking and seeding database...
  📊 Current data:
     - Tenants: 0
     - Tests: 0
     - Patients: 0

  🔄 Database is empty. Running seed_database()...
  ⏳ Creating tables and seeding data (this may take 30 seconds)...
  
  ✓ Database seeding completed successfully!
  
  Sample credentials:
  - Apollo DID: 1800-123-4567
  - Suraksha DID: 1800-567-8901

  📊 After seeding:
     - Tenants: 2
     - Tests: 7
     - Patients: 5
  ✅ Seed data loaded successfully!

🔧 Initializing services...
✅ TTS Service initialized
✅ STT Service initialized

🏥 Running health checks...
✅ All services OK

🚀 STARTING FLASK SERVER
📡 Server running on http://0.0.0.0:8118
```

---

## Subsequent Runs - What Happens

### Expected Output (After First Run)

```
📋 Checking environment configuration...
  ✅ All variables configured

🗄️  Initializing MySQL Database...
✅ Database schema created successfully

🌱 Checking and seeding database...
  📊 Current data:
     - Tenants: 2
     - Tests: 7
     - Patients: 5
  ✅ Seed data already exists - skipping re-seeding

🔧 Initializing services...
✅ All services initialized

🏥 Running health checks...
✅ All services OK

🚀 STARTING FLASK SERVER
📡 Server running on http://0.0.0.0:8118
```

---

## What Gets Seeded

### 1. Tenants (2)
- **Apollo Healthcare Services** (DID: 1800-123-4567)
- **Suraksha Diagnostics** (DID: 1800-567-8901)

### 2. Tests (7)
- Complete Blood Count (CBC)
- Thyroid Stimulating Hormone (TSH)
- Blood Sugar (BS)
- Hemoglobin A1c (HBA1C)
- Lipid Profile (LIPID)
- Kidney Function Test (KFT)
- Liver Function Test (LFT)

### 3. Test Aliases (15+)
Search keywords in English, Hindi, Bengali:
- "blood sugar", "BS", "glucose", "शर्करा", "রক্ত শর্করা"
- "thyroid", "TSH", "थायराइड", "থাইরয়েড"
- etc.

### 4. Packages (5)
- ProHealth Super (₹7,400)
- ProHealth Executive (₹9,200)
- ProHealth Heart Program (₹7,900)
- ProHealth Regal (₹15,000)
- Child Health Check (₹2,800)

### 5. Package Items (9+)
Tests included in each package

### 6. Slots (8)
Appointment availability for 2 days

### 7. Demo Patients (5)
- Rajesh Kumar (+919876543210)
- Priya Singh (+919876543211)
- Amit Patel (+919876543212)
- Sneha Sharma (+919876543213)
- Vikas Gupta (+919876543214)

### 8. Vector Database Documents
- Test documents (English, Hindi, Bengali)
- Package documents (English, Hindi, Bengali)
- FAQ documents
- Preparation rules
- Intent examples
- Safe replies

---

## Code Changes

### main.py - Auto-Seeding Logic

```python
# Check if database is empty
if tenant_count == 0 or test_count == 0 or patient_count == 0:
    logger.info("🔄 Database is empty. Running seed_database()...")
    
    from seed_data import seed_database
    seed_database()  # ← Automatically runs!
    
    logger.info("✅ Seed data loaded successfully!")
else:
    logger.info("✅ Seed data already exists - skipping re-seeding")
```

### Key Features

✅ **Automatic**: No manual commands needed
✅ **Idempotent**: Won't re-seed if data already exists
✅ **Smart**: Checks all 3 key tables (Tenants, Tests, Patients)
✅ **Logging**: Shows what's happening in real-time
✅ **Error Handling**: Graceful fallback if seeding fails
✅ **Fast**: Only runs once (first startup)
✅ **Complete**: Includes ChromaDB seeding too

---

## Manual Override

### Force Re-seeding (Delete and Re-seed)

If you want to clear and re-seed:

```bash
# Option 1: Clear database via MySQL
mysql -h localhost -u root -p apolloAi -e "
  TRUNCATE TABLE patients;
  TRUNCATE TABLE booking_items;
  TRUNCATE TABLE bookings;
  TRUNCATE TABLE slots;
  TRUNCATE TABLE package_items;
  TRUNCATE TABLE packages;
  TRUNCATE TABLE test_aliases;
  TRUNCATE TABLE tests;
  TRUNCATE TABLE tenants;
"

# Then run:
python main.py
# Will re-seed automatically
```

### Manual Seed Without Auto-Seed

```bash
# Run seed_data.py directly
python seed_data.py

# Or
python -m seed_data
```

---

## Database Verification

### Check Tables Created

```bash
mysql -h localhost -u root -p apolloAi -e "SHOW TABLES;"
```

Expected output:
```
Tables_in_apolloAi
booking_items
bookings
call_logs
call_turns
escalations
leads
patients
test_aliases
tests
test_relations
packages
package_items
slots
conversation_history
tenants
```

### Check Seed Data

```bash
# Check tenants
mysql -h localhost -u root -p apolloAi -e "SELECT id, name FROM tenants;"

# Check tests
mysql -h localhost -u root -p apolloAi -e "SELECT id, code, name_en FROM tests;"

# Check patients
mysql -h localhost -u root -p apolloAi -e "SELECT id, uhid, name, mobile_e164 FROM patients;"
```

---

## Troubleshooting

### ❌ Seeding Failed - "Error seeding database"

**Solution:**
```bash
# Check MySQL is running
systemctl status mysql

# Check database exists
mysql -h localhost -u root -p -e "SHOW DATABASES;" | grep apolloAi

# Verify credentials in .env
cat .env | grep DB_

# Try manual seed
python seed_data.py

# If error persists, check error details:
tail -100 app.log | grep -E "ERROR|error"
```

### ❌ "No module named 'seed_data'"

**Solution:**
```bash
# Make sure you're in the project root
cd /path/to/Apollo Healthcare

# Check seed_data.py exists
ls -la seed_data.py

# Run with full path
python ./seed_data.py
```

### ❌ Seeding Takes Too Long

**Info:**
- ChromaDB seeding takes 30-60 seconds (normal)
- First run will be slower
- Subsequent runs skip seeding (fast startup)

### ❌ Partial Seeding - Some Data Missing

**Solution:**
```bash
# Check what was seeded
mysql -h localhost -u root -p apolloAi -e "
  SELECT 
    'Tenants' as table_name, COUNT(*) as count FROM tenants
  UNION ALL
  SELECT 'Tests', COUNT(*) FROM tests
  UNION ALL
  SELECT 'Patients', COUNT(*) FROM patients
  UNION ALL
  SELECT 'Packages', COUNT(*) FROM packages;
"

# If counts are wrong, re-seed
python seed_data.py
```

---

## Performance Notes

| Step | Time | Notes |
|------|------|-------|
| Table creation | 1-2s | First run only |
| Test insert | 2-3s | 7 tests with aliases |
| Package insert | 1s | 5 packages |
| Patient insert | <1s | 5 demo patients |
| ChromaDB seed | 30-60s | Most time (generating embeddings) |
| **Total (first run)** | **~45-70s** | Only happens once |
| **Total (subsequent)** | **~10-15s** | Skips seeding |

---

## Seed Data Files

| File | Purpose |
|------|---------|
| `seed_data.py` | Python script with seed_database() function |
| `db.txt` | SQL schema reference (documentation only) |
| `main.py` | Auto-runs seed_data.py if needed |

---

## Environment Variables Used

Seeding uses these variables from `.env`:

```env
# Database
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=apolloAi

# ChromaDB
CHROMADB_HOST=localhost
CHROMADB_PORT=8000
```

---

## Success Checklist

After first run, verify:

- [ ] No "Error seeding database" message
- [ ] Database shows "✅ Seed data loaded successfully!"
- [ ] Shows: "Tenants: 2, Tests: 7, Patients: 5"
- [ ] ChromaDB shows "✅ Using EphemeralClient"
- [ ] Server starts on port 8118
- [ ] MySQL tables all created
- [ ] Can query patients table

---

## What's Next

After seeding completes:

1. ✅ Database is ready
2. ✅ Tables are created
3. ✅ Seed data is loaded
4. ✅ ChromaDB is populated
5. 📞 Ready to receive calls
6. 💬 Ready for conversations

**Start testing:** `curl http://localhost:8118/api/health`

---

## Related Documentation

- `QUICK_START.md` - Quick start guide
- `STARTUP_GUIDE.md` - Detailed startup process
- `db.txt` - Database schema reference
- `seed_data.py` - Seed data script

---

**Last Updated:** December 2024
**Status:** ✅ Fully Automated
