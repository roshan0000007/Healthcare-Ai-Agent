# Setup MySQL Password - Complete Guide

## Current Status

✅ **URL Encoding:** Working correctly
- Password in .env: `Seatech%40123` (encoded)
- Decoded by PyMySQL as: `Seatech@123`

❌ **MySQL Authentication:** Failing
- MySQL is rejecting the credentials
- This means MySQL 'root' user doesn't have password `Seatech@123`

---

## Solution: Set MySQL Root Password

You need to ensure MySQL 'root' user has password `Seatech@123`. Follow these steps:

### Step 1: Connect to MySQL (without password if needed)

**Option A: If root has no password (most common on new installs)**
```bash
mysql -h localhost -u root
```

**Option B: If you know the current root password**
```bash
mysql -h localhost -u root -p
# Enter the current password when prompted
```

**Option C: If you forgot the password (CentOS 9)**
```bash
# Stop MySQL
sudo systemctl stop mysqld

# Start in safe mode (skip authentication)
sudo mysqld_safe --skip-grant-tables &

# Connect without password
mysql -u root

# In MySQL, run:
FLUSH PRIVILEGES;

# Then set new password (see Step 2)
```

### Step 2: Set the Root Password to Seatech@123

**Once connected to MySQL (you should see `mysql>` prompt), run:**

```sql
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
EXIT;
```

**Example session:**
```
$ mysql -h localhost -u root
Welcome to the MySQL monitor...
Type 'help; or '\h' for help. Type '\c' to clear the current input statement.

mysql> ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
Query OK, 0 rows affected (0.00 sec)

mysql> FLUSH PRIVILEGES;
Query OK, 0 rows affected (0.00 sec)

mysql> EXIT;
Bye
```

### Step 3: Verify the Password Works

```bash
# Test connecting with new password
mysql -h localhost -u root -pSeatech@123

# Should show: mysql> prompt
# If it fails: "Access denied" - then password didn't set correctly
```

### Step 4: Create the Database (if needed)

```bash
# While connected or with this one-liner:
mysql -h localhost -u root -pSeatech@123 -e "CREATE DATABASE IF NOT EXISTS apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

### Step 5: Test the Python Connection

```bash
cd /path/to/Apollo Healthcare
python test_encoded_password.py

# Should show: ✅✅✅ MYSQL CONNECTION WORKS ✅✅✅
```

---

## Windows Users (CentOS 9 on WSL)

If running on Windows with WSL/CentOS:

```bash
# 1. Start WSL
# From Windows PowerShell:
wsl -d CentOS

# 2. Inside WSL, start MySQL
sudo systemctl start mysqld

# 3. Connect and set password
mysql -h localhost -u root

# 4. Run the SQL commands from Step 2
```

---

## If Still Having Issues

### Check What Happened

```bash
# Check if MySQL is running
sudo systemctl status mysqld

# Check MySQL port
netstat -tln | grep 3306

# Try connecting
mysql -h localhost -u root

# Try with explicit no-password
mysql -h localhost -u root --protocol=tcp
```

### Reset MySQL Completely (Nuclear Option)

⚠️ **WARNING: This will reset all MySQL data**

```bash
# BACKUP first if you have important data!

# Stop MySQL
sudo systemctl stop mysqld

# Uninstall
sudo yum remove -y mysql-server mysql-client

# Reinstall
sudo yum install -y mysql-server mysql-client

# Start
sudo systemctl start mysqld

# Connect without password (new install has no password)
mysql -h localhost -u root

# Set password
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
EXIT;

# Test
mysql -h localhost -u root -pSeatech@123
```

---

## CentOS 9 Initial Setup (Fresh Installation)

If you're starting from scratch:

```bash
#!/bin/bash

# 1. Install MySQL
sudo yum install -y mysql-server mysql-client

# 2. Start MySQL
sudo systemctl start mysqld
sudo systemctl enable mysqld

# 3. Connect without password (new installs don't have one)
# Note: We'll do this via SQL file to automate

# Create a temporary SQL file
cat > /tmp/setup_mysql.sql << 'EOF'
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
CREATE DATABASE IF NOT EXISTS apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
EXIT;
EOF

# 4. Run the SQL commands
mysql -h localhost -u root < /tmp/setup_mysql.sql

# 5. Verify
mysql -h localhost -u root -pSeatech@123 -e "SHOW DATABASES;"

# Should show apolloAi in the list
```

---

## Automated Fix Script

Create and run this script:

**File: `fix_mysql.sh`**

```bash
#!/bin/bash

echo "========================================"
echo "MySQL Setup for Apollo Healthcare"
echo "========================================"

# Check if MySQL is running
if ! sudo systemctl is-active --quiet mysqld; then
    echo "Starting MySQL..."
    sudo systemctl start mysqld
    sleep 2
fi

# Create SQL commands file
SQLFILE="/tmp/setup_apollo_mysql.sql"
cat > "$SQLFILE" << 'EOSQL'
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
CREATE DATABASE IF NOT EXISTS apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
EOSQL

# Try to execute with current root password (might be empty)
echo "Setting MySQL root password..."
mysql -h localhost -u root < "$SQLFILE" 2>/dev/null

# If that failed, try with safe mode
if [ $? -ne 0 ]; then
    echo "Attempting safe mode reset..."
    sudo systemctl stop mysqld
    sudo mysqld_safe --skip-grant-tables &
    sleep 3
    mysql -h localhost -u root < "$SQLFILE"
    sudo killall mysqld
    sudo systemctl restart mysqld
fi

# Verify
echo ""
echo "Verifying connection..."
mysql -h localhost -u root -pSeatech@123 -e "SELECT 'Success!' as status;"

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ MySQL setup complete!"
    echo "✅ Root password: Seatech@123"
    echo "✅ Database: apolloAi"
else
    echo ""
    echo "❌ MySQL setup failed"
    exit 1
fi

rm "$SQLFILE"
```

**Run it:**
```bash
chmod +x fix_mysql.sh
bash fix_mysql.sh
```

---

## Verify Everything

After setup, run:

```bash
# 1. Test Python connection
python test_encoded_password.py
# Should show: ✅✅✅ MYSQL CONNECTION WORKS ✅✅✅

# 2. Run the app
python main.py
# Should show: ✅ Database connection verified

# 3. Check database was created
mysql -h localhost -u root -pSeatech@123 -e "SHOW DATABASES;"
# Should show: apolloAi
```

---

## Summary

| Step | Command | Expected Output |
|------|---------|-----------------|
| **1. Connect** | `mysql -h localhost -u root` | `mysql>` prompt |
| **2. Set password** | `ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';` | `Query OK` |
| **3. Flush** | `FLUSH PRIVILEGES;` | `Query OK` |
| **4. Test** | `mysql -h localhost -u root -pSeatech@123 -e "SELECT 1;"` | `1` |
| **5. Run app** | `python main.py` | `✅ Database initialized` |

---

**Note:** The `.env` file already has:
```
DB_PASSWORD=Seatech%40123
REDIS_PASSWORD=Seatech%40123
```

These are URL-encoded. When connecting, the system will decode them to `Seatech@123` automatically.

---

**Last Updated:** December 2024
