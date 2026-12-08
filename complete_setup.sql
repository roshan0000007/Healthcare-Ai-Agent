-- ============================================================
-- COMPLETE DATABASE SETUP
-- Creates database, tables, and proper UTF-8 encoding
-- ============================================================

-- Step 1: Drop existing database if exists
DROP DATABASE IF EXISTS apolloAi;

-- Step 2: Create database with UTF-8 encoding
CREATE DATABASE apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Step 3: Use the database
USE apolloAi;

-- Step 4: Create all tables with proper encoding

CREATE TABLE tenant (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(255) NOT NULL,
  did VARCHAR(50) UNIQUE NOT NULL,
  greeting_en TEXT,
  greeting_hi TEXT,
  greeting_bn TEXT,
  closing_en TEXT,
  closing_hi TEXT,
  closing_bn TEXT,
  status VARCHAR(20) DEFAULT 'active',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE test (
  id INT PRIMARY KEY AUTO_INCREMENT,
  tenant_id INT NOT NULL,
  code VARCHAR(50) NOT NULL,
  name_en VARCHAR(255) NOT NULL,
  name_hi VARCHAR(255),
  name_bn VARCHAR(255),
  price DECIMAL(10,2) NOT NULL,
  sample_type VARCHAR(50),
  fasting_hours INT,
  prep_en TEXT,
  prep_hi TEXT,
  prep_bn TEXT,
  tat_hours INT,
  home_ok BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tenant_id) REFERENCES tenant(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE test_alias (
  id INT PRIMARY KEY AUTO_INCREMENT,
  test_id INT NOT NULL,
  alias VARCHAR(255),
  lang VARCHAR(10),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (test_id) REFERENCES test(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE test_relation (
  id INT PRIMARY KEY AUTO_INCREMENT,
  test_id INT NOT NULL,
  related_test_id INT,
  relation_type VARCHAR(50),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (test_id) REFERENCES test(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE package (
  id INT PRIMARY KEY AUTO_INCREMENT,
  tenant_id INT NOT NULL,
  code VARCHAR(50) NOT NULL,
  name VARCHAR(255) NOT NULL,
  description_en TEXT,
  description_hi TEXT,
  description_bn TEXT,
  price DECIMAL(10,2) NOT NULL,
  recommended_en VARCHAR(255),
  recommended_hi VARCHAR(255),
  recommended_bn VARCHAR(255),
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tenant_id) REFERENCES tenant(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE package_item (
  id INT PRIMARY KEY AUTO_INCREMENT,
  package_id INT NOT NULL,
  test_id INT,
  item_name_en VARCHAR(255),
  item_name_hi VARCHAR(255),
  item_name_bn VARCHAR(255),
  item_type VARCHAR(50),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (package_id) REFERENCES package(id) ON DELETE CASCADE,
  FOREIGN KEY (test_id) REFERENCES test(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE slot (
  id INT PRIMARY KEY AUTO_INCREMENT,
  tenant_id INT NOT NULL,
  date DATE NOT NULL,
  start TIME NOT NULL,
  end TIME NOT NULL,
  mode VARCHAR(50),
  capacity INT DEFAULT 10,
  booked INT DEFAULT 0,
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tenant_id) REFERENCES tenant(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE patient (
  id INT PRIMARY KEY AUTO_INCREMENT,
  tenant_id INT,
  uhid VARCHAR(50),
  name VARCHAR(255) NOT NULL,
  mobile_e164 VARCHAR(20),
  age INT,
  gender CHAR(1),
  email VARCHAR(255),
  address TEXT,
  pin_code VARCHAR(10),
  city VARCHAR(100),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE call_log (
  id INT PRIMARY KEY AUTO_INCREMENT,
  call_id VARCHAR(100) UNIQUE NOT NULL,
  tenant_id INT,
  phone VARCHAR(20),
  language VARCHAR(10) DEFAULT 'en',
  status VARCHAR(20) DEFAULT 'initiated',
  duration_seconds INT,
  notes TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  ended_at TIMESTAMP NULL,
  FOREIGN KEY (tenant_id) REFERENCES tenant(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE booking (
  id INT PRIMARY KEY AUTO_INCREMENT,
  booking_ref VARCHAR(50) UNIQUE NOT NULL,
  tenant_id INT,
  call_id VARCHAR(100),
  patient_id INT,
  collection_mode VARCHAR(20) DEFAULT 'center',
  collection_address TEXT,
  collection_pin VARCHAR(10),
  slot_id INT,
  total_amount DECIMAL(10,2),
  status VARCHAR(20) DEFAULT 'confirmed',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tenant_id) REFERENCES tenant(id),
  FOREIGN KEY (patient_id) REFERENCES patient(id),
  FOREIGN KEY (slot_id) REFERENCES slot(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE booking_item (
  id INT PRIMARY KEY AUTO_INCREMENT,
  booking_id INT NOT NULL,
  test_id INT,
  package_id INT,
  amount DECIMAL(10,2),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (booking_id) REFERENCES booking(id) ON DELETE CASCADE,
  FOREIGN KEY (test_id) REFERENCES test(id) ON DELETE SET NULL,
  FOREIGN KEY (package_id) REFERENCES package(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE knowledge_base (
  id INT PRIMARY KEY AUTO_INCREMENT,
  title_en VARCHAR(255),
  title_hi VARCHAR(255),
  title_bn VARCHAR(255),
  content_en LONGTEXT,
  content_hi LONGTEXT,
  content_bn LONGTEXT,
  category VARCHAR(50),
  embedding JSON,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE conversation (
  id INT PRIMARY KEY AUTO_INCREMENT,
  call_id VARCHAR(100),
  turn_number INT,
  user_input TEXT,
  agent_response TEXT,
  intent VARCHAR(50),
  language VARCHAR(10),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (call_id) REFERENCES call_log(call_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE configuration (
  id INT PRIMARY KEY AUTO_INCREMENT,
  `key` VARCHAR(255) UNIQUE NOT NULL,
  `value` LONGTEXT,
  description TEXT,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Step 5: Verify database is created with correct encoding
SELECT @@character_set_database as 'Database Charset', @@collation_database as 'Database Collation';

-- Step 6: Verify all tables exist
SHOW TABLES;

-- ============================================================
-- Database is now ready for data seeding
-- Next step: python seed_data.py
-- ============================================================
