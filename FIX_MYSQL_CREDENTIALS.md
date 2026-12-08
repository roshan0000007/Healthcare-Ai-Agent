# MySQL Credentials Fix Guide

## Problem

```
pymysql.err.OperationalError (1045, "Access denied for user 'root'@'localhost' (using password: YES)")
```

The URL encoding is working correctly, but **MySQL is rejecting the password**. This means either:
1. The password in `.env` is incorrect
2. The MySQL `root` user doesn't have that password
3. MySQL user permissions are wrong

---

## Solution: Verify & Set MySQL Credentials

### Step 1: Check if MySQL is Running

**On CentOS 9:**
```bash
sudo systemctl status mysqld
# Or
sudo systemctl status mysql

# If not running, start it:
sudo systemctl start mysqld
sudo systemctl enable mysqld  # Auto-start on boot
```

### Step 2: Test MySQL Connection Directly

**Using MySQL CLI:**
```bash
# Try connecting with the password from .env (Seatech@123)
mysql -h localhost -u root -p

# When prompted for password, enter: Seatech@123
# If this works, you'll see: mysql>
# If it fails, you'll see: "Access denied"
```

**Output Examples:**

✅ **Success:**
```
Enter password: Seatech@123
Welcome to the MySQL monitor...
mysql>
```

❌ **Failure:**
```
Enter password: Seatech@123
ERROR 1045 (28000): Access denied for user 'root'@'localhost' (using password: YES)
```

### Step 3: If Connection Fails

The `root` user either has a different password or no password. Try:

```bash
# Try without password
mysql -h localhost -u root

# If this works, your root user has NO password
# If this also fails, there's another issue
```

### Step 4: Set MySQL Root Password to Seatech@123

If the password doesn't match, set it:

**Option A: If you can connect without password**
```bash
# Connect without password
mysql -h localhost -u root

# Then run this SQL:
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
EXIT;
```

**Option B: If you can't connect at all (CentOS 9 initial setup)**
```bash
# Start MySQL in safe mode
sudo mysqld_safe --skip-grant-tables &

# Connect without password
mysql -u root

# Reset the password
FLUSH PRIVILEGES;
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
EXIT;

# Stop safe mode and restart normally
sudo systemctl restart mysqld
```

**Option C: If you forgot the root password entirely**
```bash
# Stop MySQL
sudo systemctl stop mysqld

# Start in safe mode (skip authentication)
sudo mysqld_safe --skip-grant-tables &

# Connect as root (no password needed)
mysql -u root

# Set new password
FLUSH PRIVILEGES;
ALTER USER 'root'@'localhost' IDENTIFIED BY 'Seatech@123';
FLUSH PRIVILEGES;
EXIT;

# Stop safe mode
sudo killall mysqld

# Restart normally
sudo systemctl restart mysqld
```

### Step 5: Verify Password Works

```bash
# Try connecting with the new password
mysql -h localhost -u root -p

# Enter password: Seatech@123
# Should show: mysql>
```

### Step 6: Create Database (if needed)

If database doesn't exist:
```bash
mysql -h localhost -u root -p -e "CREATE DATABASE apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# When prompted for password: Seatech@123
```

### Step 7: Verify Database Exists

```bash
mysql -h localhost -u root -p -e "SHOW DATABASES;"

# When prompted for password: Seatech@123
# Should show: apolloAi in the list
```

---

## Alternative: Different Credentials

If you want to use **different credentials** (not `Seatech@123`):

### Option 1: Create New MySQL User

```bash
mysql -h localhost -u root -p

# Enter current root password

# Create new user
CREATE USER 'ai_agent'@'localhost' IDENTIFIED BY 'YourPassword123!';
GRANT ALL PRIVILEGES ON apolloAi.* TO 'ai_agent'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

Then update `.env`:
```
DB_USER=ai_agent
DB_PASSWORD=YourPassword123!
```

### Option 2: Use Empty Password (NOT RECOMMENDED for production)

If MySQL `root` has no password, update `.env`:
```
DB_USER=root
DB_PASSWORD=
```

---

## Complete CentOS 9 Setup (Fresh Installation)

If you're starting from scratch:

```bash
# 1. Install MySQL
sudo yum install -y mysql-server mysql-client

# 2. Start MySQL
sudo systemctl start mysqld
sudo systemctl enable mysqld

# 3. Secure MySQL (optional but recommended)
sudo mysql_secure_installation
# Follow prompts:
# - Set root password: Seatech@123
# - Remove anonymous users: Y
# - Disable remote root login: Y
# - Remove test database: Y
# - Reload privilege tables: Y

# 4. Connect to verify
mysql -h localhost -u root -p
# Enter password: Seatech@123
# Should show: mysql>

# 5. Create database
mysql -h localhost -u root -p -e "CREATE DATABASE apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
# Enter password: Seatech@123

# 6. Exit
exit
```

---

## Test After Fix

```bash
# 1. Run the connection test
python test_mysql_connection.py

# Should now show: ✅ MYSQL CONNECTION WORKS

# 2. Run the app
python main.py

# Should show:
# 🗄️  Initializing MySQL Database...
# ✅ Database schema created successfully
# ✅ Database connection verified
```

---

## Troubleshooting Commands

### Check MySQL Status
```bash
sudo systemctl status mysqld
ps aux | grep mysql
```

### Check MySQL Port
```bash
netstat -tln | grep 3306
# Or
sudo lsof -i :3306
```

### Check MySQL Logs
```bash
sudo tail -50 /var/log/mysql/error.log
# Or
sudo journalctl -u mysqld -n 50
```

### Stop/Start MySQL
```bash
sudo systemctl stop mysqld
sudo systemctl start mysqld
sudo systemctl restart mysqld
```

### Connect Directly
```bash
# With password from .env (Seatech@123)
mysql -h localhost -u root -pSeatech@123 apolloAi

# With prompt for password
mysql -h localhost -u root -p apolloAi
```

### Check User Permissions
```bash
# Connect first
mysql -h localhost -u root -p

# Then run:
SELECT User, Host, authentication_string FROM mysql.user WHERE User='root';

# See all users:
SELECT User, Host FROM mysql.user;

# Exit
EXIT;
```

---

## Security Notes

✅ **Best Practices:**
- Use strong password: `Seatech@123` ✅ (has @ + number)
- Create separate DB user (not root) for application
- Use environment variables for credentials (not hardcoded)
- Keep `.env` file in .gitignore
- Rotate passwords regularly

❌ **Avoid:**
- Empty root password
- Root user for application connections
- Hardcoding credentials in code
- Storing real `.env` in version control

---

## If Still Having Issues

Run diagnostics:
```bash
# 1. Test encoding
python -c "
from urllib.parse import quote_plus
pwd = 'Seatech@123'
print(f'Original: {pwd}')
print(f'Encoded: {quote_plus(pwd)}')
"

# 2. Test MySQL directly
mysql -h localhost -u root -pSeatech@123 -e "SELECT 1;"

# 3. Check config loads
python -c "from src.config import MYSQL_HOST, MYSQL_PORT, MYSQL_USER; print(f'Host: {MYSQL_HOST}, Port: {MYSQL_PORT}, User: {MYSQL_USER}')"

# 4. Test connection
python test_mysql_connection.py

# 5. Check detailed logs
python main.py 2>&1 | head -100
```

---

## Summary

| Step | Command | Expected Result |
|------|---------|-----------------|
| **1. Check MySQL running** | `sudo systemctl status mysqld` | Active (running) |
| **2. Test connection** | `mysql -h localhost -u root -pSeatech@123` | `mysql>` prompt |
| **3. Create database** | `mysql -h localhost -u root -pSeatech@123 -e "CREATE DATABASE apolloAi"` | No error |
| **4. Test app connection** | `python test_mysql_connection.py` | ✅ MYSQL CONNECTION WORKS |
| **5. Run app** | `python main.py` | ✅ Database initialized |

---

**Last Updated:** December 2024
**Status:** Ready to fix
