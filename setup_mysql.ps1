# PowerShell script to setup MySQL for Apollo Healthcare
# Run as: powershell -ExecutionPolicy Bypass -File setup_mysql.ps1

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "MySQL Setup for Apollo Healthcare" -ForegroundColor Cyan
Write-Host "Password: Seatech@123" -ForegroundColor Green
Write-Host "Database: apolloAi" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Function to run MySQL command
function Run-MySQL {
    param(
        [string]$SQL,
        [string]$Description
    )
    
    Write-Host "▶️  $Description"
    
    # Create temp file for SQL
    $tempSql = New-TemporaryFile
    Set-Content -Path $tempSql -Value $SQL
    
    # Run MySQL
    try {
        $output = & mysql -h localhost -u root -pSeatech@123 @($tempSql) 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "   ✅ Success" -ForegroundColor Green
            Remove-Item $tempSql
            return $true
        } else {
            Remove-Item $tempSql
            return $false
        }
    } catch {
        Remove-Item $tempSql
        return $false
    }
}

# Check if MySQL is accessible
Write-Host "[STEP 1] Checking MySQL connection..." -ForegroundColor Cyan
try {
    $result = & mysql -h localhost -u root -e "SELECT 1;" 2>&1
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✅ MySQL is running (no password)" -ForegroundColor Green
        $needsPassword = $false
    } else {
        Write-Host "⚠️  MySQL connection check failed" -ForegroundColor Yellow
        $needsPassword = $true
    }
} catch {
    Write-Host "❌ MySQL not found or not running" -ForegroundColor Red
    Write-Host "Please ensure MySQL is installed and running" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "[STEP 2] Setting up MySQL root user..." -ForegroundColor Cyan

# Create SQL file
$sqlFile = "$env:TEMP\setup_apollo.sql"
@"
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
CREATE DATABASE IF NOT EXISTS apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
"@ | Out-File -FilePath $sqlFile -Encoding ASCII

# Try to run setup
try {
    & mysql -h localhost -u root @($sqlFile) 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "✅ Password set successfully" -ForegroundColor Green
    } else {
        Write-Host "⚠️  Setup may need safe mode" -ForegroundColor Yellow
    }
} catch {
    Write-Host "⚠️  Could not run setup script" -ForegroundColor Yellow
}

# Remove temp file
Remove-Item $sqlFile -Force -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "[STEP 3] Verifying setup..." -ForegroundColor Cyan

# Test connection with password
$maxRetries = 3
$retryCount = 0
$connected = $false

while ($retryCount -lt $maxRetries -and -not $connected) {
    try {
        $result = & mysql -h localhost -u root -pSeatech@123 -e "SELECT 1;" 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "✅ Connection verified with password" -ForegroundColor Green
            $connected = $true
        } else {
            $retryCount++
            if ($retryCount -lt $maxRetries) {
                Write-Host "   Retrying..." -ForegroundColor Yellow
                Start-Sleep -Seconds 2
            }
        }
    } catch {
        $retryCount++
        if ($retryCount -lt $maxRetries) {
            Write-Host "   Retrying..." -ForegroundColor Yellow
            Start-Sleep -Seconds 2
        }
    }
}

if (-not $connected) {
    Write-Host "❌ Connection failed" -ForegroundColor Red
    Write-Host ""
    Write-Host "Troubleshooting:" -ForegroundColor Yellow
    Write-Host "1. Ensure MySQL is running" -ForegroundColor Yellow
    Write-Host "2. Check MySQL is accessible: mysql -h localhost -u root" -ForegroundColor Yellow
    Write-Host "3. Manually set password: ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "[STEP 4] Showing databases..." -ForegroundColor Cyan

try {
    & mysql -h localhost -u root -pSeatech@123 -e "SHOW DATABASES;" 2>&1 | Select-String "apolloAi|Database"
    Write-Host "✅ Database check complete" -ForegroundColor Green
} catch {
    Write-Host "⚠️  Could not list databases" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "✅ MySQL SETUP COMPLETE" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Credentials:" -ForegroundColor Cyan
Write-Host "  Host: localhost" -ForegroundColor Gray
Write-Host "  Port: 3306" -ForegroundColor Gray
Write-Host "  User: root" -ForegroundColor Gray
Write-Host "  Password: Seatech@123" -ForegroundColor Green
Write-Host "  Database: apolloAi" -ForegroundColor Gray
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Test Python connection:" -ForegroundColor Gray
Write-Host "     python test_encoded_password.py" -ForegroundColor Green
Write-Host ""
Write-Host "  2. Run the app:" -ForegroundColor Gray
Write-Host "     python main.py" -ForegroundColor Green
Write-Host ""
