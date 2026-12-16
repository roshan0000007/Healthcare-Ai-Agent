@echo off
REM ============================================================
REM COMPLETE DATABASE SETUP AND SEEDING SCRIPT
REM Creates database, tables, and seeds multilingual data
REM ============================================================

setlocal enabledelayedexpansion

cls
echo.
echo ╔════════════════════════════════════════════════════════════════╗
echo ║   Apollo Healthcare - Database Setup ^& Data Seeding           ║
echo ╚════════════════════════════════════════════════════════════════╝
echo.

REM Step 1: Create database and tables
echo 🔧 Step 1: Creating database with UTF-8MB4 encoding...
echo    - Database: apolloAi
echo    - Charset: utf8mb4
echo    - Collation: utf8mb4_unicode_ci
echo.
echo    Running: mysql -u root -p apolloAi
echo.

mysql -u root -p apolloAi < complete_setup.sql

if %errorlevel% equ 0 (
    echo ✅ Database and tables created successfully!
) else (
    echo ❌ Error creating database: %errorlevel%
    pause
    exit /b 1
)

echo.
echo ════════════════════════════════════════════════════════════════
echo.

REM Step 2: Seed data with multilingual support
echo 🌱 Step 2: Seeding database with multilingual data...
echo    - Languages: English, Hindi, Bengali
echo    - Documents: 92+ in ChromaDB
echo    - Setting: OPENBLAS_NUM_THREADS=1
echo.

set OPENBLAS_NUM_THREADS=1

echo    Running: python seed_data.py
echo.

python seed_data.py

if %errorlevel% equ 0 (
    echo.
    echo ✅ Data seeding completed successfully!
) else (
    echo.
    echo ⚠️  Seeding completed with exit code: %errorlevel%
)

echo.
echo ════════════════════════════════════════════════════════════════
echo.

REM Step 3: Verify multilingual data
echo ✨ Step 3: Verifying multilingual data encoding...
echo.

(
echo USE apolloAi;
echo SELECT CONCAT(@@character_set_database, ' / ', @@collation_database) as 'Charset / Collation';
echo SELECT COUNT(*) as 'Tenant Count' FROM tenant;
echo SELECT COUNT(*) as 'Test Count' FROM test;
echo SELECT COUNT(*) as 'Package Count' FROM package;
echo SELECT COUNT(*) as 'Booking Count' FROM booking;
echo SELECT name_en, name_hi, name_bn FROM test LIMIT 3;
) | mysql -u root -p apolloAi

echo.
echo ════════════════════════════════════════════════════════════════
echo.
echo 🎉 SETUP COMPLETE!
echo.
echo Next steps:
echo 1. Test vector database: python test_vector_db.py
echo 2. Start API server: python main.py
echo 3. Access: http://localhost:8117
echo.
echo ════════════════════════════════════════════════════════════════
echo.

pause
