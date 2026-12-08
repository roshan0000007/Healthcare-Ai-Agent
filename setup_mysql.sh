#!/bin/bash

echo "========================================"
echo "MySQL Setup for Apollo Healthcare"
echo "Password: Seatech@123"
echo "Database: apolloAi"
echo "========================================"
echo ""

# Function to run MySQL command
run_mysql() {
    local sql="$1"
    local desc="$2"
    echo "▶️  $desc"
    echo "$sql" | mysql -h localhost -u root 2>/dev/null
    if [ $? -eq 0 ]; then
        echo "   ✅ Success"
    else
        return 1
    fi
}

# Step 1: Check if MySQL is running
echo "[STEP 1] Checking MySQL status..."
if ! sudo systemctl is-active --quiet mysqld; then
    echo "⚠️  MySQL not running. Starting..."
    sudo systemctl start mysqld
    sleep 2
    if sudo systemctl is-active --quiet mysqld; then
        echo "✅ MySQL started"
    else
        echo "❌ Failed to start MySQL"
        exit 1
    fi
else
    echo "✅ MySQL is running"
fi

echo ""
echo "[STEP 2] Setting up MySQL root user..."

# Step 2: Try direct connection to set password
SQL="ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';FLUSH PRIVILEGES;"

if echo "$SQL" | mysql -h localhost -u root 2>/dev/null; then
    echo "✅ Password set successfully (root had no password)"
else
    echo "⚠️  Direct setup failed, trying safe mode..."
    
    # Safe mode setup
    echo "   Stopping MySQL..."
    sudo systemctl stop mysqld
    
    echo "   Starting in safe mode..."
    sudo mysqld_safe --skip-grant-tables &
    sleep 3
    
    echo "   Setting password in safe mode..."
    if echo "$SQL" | mysql -h localhost -u root 2>/dev/null; then
        echo "   ✅ Password set in safe mode"
    else
        echo "   ❌ Failed to set password"
        sudo killall mysqld
        exit 1
    fi
    
    echo "   Restarting MySQL normally..."
    sudo killall mysqld
    sudo systemctl restart mysqld
    sleep 2
fi

echo ""
echo "[STEP 3] Creating database..."

# Step 3: Create database
CREATE_DB="CREATE DATABASE IF NOT EXISTS apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
if echo "$CREATE_DB" | mysql -h localhost -u root -pSeatech@123 2>/dev/null; then
    echo "✅ Database apolloAi created"
else
    echo "⚠️  Database may already exist (OK)"
fi

echo ""
echo "[STEP 4] Verifying setup..."

# Step 4: Verify connection with password
if mysql -h localhost -u root -pSeatech@123 -e "SELECT 1;" 2>/dev/null >/dev/null; then
    echo "✅ Connection verified with password"
else
    echo "❌ Connection failed"
    exit 1
fi

# Step 5: Show databases
echo ""
echo "[STEP 5] Showing databases..."
mysql -h localhost -u root -pSeatech@123 -e "SHOW DATABASES;" 2>/dev/null | grep -E "Database|apolloAi"

echo ""
echo "========================================"
echo "✅ MySQL SETUP COMPLETE"
echo "========================================"
echo ""
echo "Credentials:"
echo "  Host: localhost"
echo "  Port: 3306"
echo "  User: root"
echo "  Password: Seatech@123"
echo "  Database: apolloAi"
echo ""
echo "Next steps:"
echo "  1. Test Python connection:"
echo "     python test_encoded_password.py"
echo ""
echo "  2. Run the app:"
echo "     python main.py"
echo ""
