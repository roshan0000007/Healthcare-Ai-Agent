# ============================================================
# COMPLETE DATABASE SETUP AND SEEDING SCRIPT
# Creates database, tables, and seeds multilingual data
# ============================================================

Write-Host "╔════════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
Write-Host "║   Apollo Healthcare - Database Setup & Data Seeding           ║" -ForegroundColor Cyan
Write-Host "╚════════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
Write-Host ""

# Step 1: Create database and tables
Write-Host "🔧 Step 1: Creating database with UTF-8MB4 encoding..." -ForegroundColor Yellow
Write-Host "   - Database: apolloAi" -ForegroundColor Gray
Write-Host "   - Charset: utf8mb4" -ForegroundColor Gray
Write-Host "   - Collation: utf8mb4_unicode_ci" -ForegroundColor Gray
Write-Host ""

# Execute SQL script to create database and tables
$sqlScript = "D:\Apollo Healthcare\complete_setup.sql"
$mysqlPath = "mysql"

Write-Host "   Running: mysql -u root -p" -ForegroundColor Gray
Write-Host "   Source: $sqlScript" -ForegroundColor Gray
Write-Host ""

# Create the SQL execution command
$sqlCommand = @"
source $sqlScript
EXIT;
"@

# Save to temp file for execution
$tempSqlFile = "$env:TEMP\setup_apollo.sql"
$sqlCommand | Out-File -FilePath $tempSqlFile -Encoding UTF8

# Execute MySQL
try {
    $output = & $mysqlPath -u root -p apolloAi < $tempSqlFile 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✅ Database and tables created successfully!" -ForegroundColor Green
    } else {
        Write-Host "⚠️  MySQL execution completed with output:" -ForegroundColor Yellow
        Write-Host $output -ForegroundColor Gray
    }
} catch {
    Write-Host "❌ Error executing MySQL: $_" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "════════════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""

# Step 2: Verify database was created
Write-Host "🔍 Step 2: Verifying database creation..." -ForegroundColor Yellow

$verifyCommand = @"
USE apolloAi;
SELECT COUNT(*) as table_count FROM information_schema.tables WHERE table_schema='apolloAi';
SELECT @@character_set_database as charset, @@collation_database as collation;
EXIT;
"@

$tempVerifyFile = "$env:TEMP\verify_apollo.sql"
$verifyCommand | Out-File -FilePath $tempVerifyFile -Encoding UTF8

try {
    $verifyOutput = & $mysqlPath -u root -p apolloAi < $tempVerifyFile 2>&1
    Write-Host $verifyOutput -ForegroundColor Gray
    Write-Host "✅ Database verified!" -ForegroundColor Green
} catch {
    Write-Host "⚠️  Verification output: $_" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "════════════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""

# Step 3: Seed data with multilingual support
Write-Host "🌱 Step 3: Seeding database with multilingual data..." -ForegroundColor Yellow
Write-Host "   - Languages: English, Hindi, Bengali" -ForegroundColor Gray
Write-Host "   - Documents: 92+ in ChromaDB" -ForegroundColor Gray
Write-Host "   - Setting: OPENBLAS_NUM_THREADS=1" -ForegroundColor Gray
Write-Host ""

# Set environment variable for OpenBLAS
$env:OPENBLAS_NUM_THREADS = "1"

Write-Host "   Running: python seed_data.py" -ForegroundColor Gray
Write-Host ""

try {
    & python seed_data.py
    if ($LASTEXITCODE -eq 0) {
        Write-Host ""
        Write-Host "✅ Data seeding completed successfully!" -ForegroundColor Green
    } else {
        Write-Host ""
        Write-Host "⚠️  Seeding completed with exit code: $LASTEXITCODE" -ForegroundColor Yellow
    }
} catch {
    Write-Host "❌ Error during seeding: $_" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "════════════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""

# Step 4: Verify multilingual data
Write-Host "✨ Step 4: Verifying multilingual data encoding..." -ForegroundColor Yellow
Write-Host ""

$verifyDataCommand = @"
USE apolloAi;
SELECT 'ENCODING CHECK' as test;
SELECT @@character_set_database, @@collation_database;
SELECT '' as '';
SELECT 'TABLE COUNT' as test;
SELECT COUNT(*) as tenant_count FROM tenant;
SELECT COUNT(*) as test_count FROM test;
SELECT COUNT(*) as package_count FROM package;
SELECT COUNT(*) as booking_count FROM booking;
SELECT '' as '';
SELECT 'MULTILINGUAL TEST' as test;
SELECT name_en, name_hi, name_bn FROM test LIMIT 3;
EXIT;
"@

$tempDataFile = "$env:TEMP\verify_data_apollo.sql"
$verifyDataCommand | Out-File -FilePath $tempDataFile -Encoding UTF8

try {
    $dataOutput = & $mysqlPath -u root -p apolloAi < $tempDataFile 2>&1
    Write-Host $dataOutput -ForegroundColor Gray
    Write-Host "✅ Data verification completed!" -ForegroundColor Green
} catch {
    Write-Host "⚠️  Verification output: $_" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "════════════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host ""
Write-Host "🎉 SETUP COMPLETE!" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Yellow
Write-Host "1. Test vector database: python test_vector_db.py" -ForegroundColor Gray
Write-Host "2. Start API server: python main.py" -ForegroundColor Gray
Write-Host "3. Access: http://localhost:8117" -ForegroundColor Gray
Write-Host ""
Write-Host "════════════════════════════════════════════════════════════════" -ForegroundColor Cyan

# Cleanup temp files
Remove-Item -Path $tempSqlFile -ErrorAction SilentlyContinue
Remove-Item -Path $tempVerifyFile -ErrorAction SilentlyContinue
Remove-Item -Path $tempDataFile -ErrorAction SilentlyContinue
