-- ============================================================
-- COMPLETE DATABASE SETUP (FIXED TABLE NAMES)
-- Creates database with PLURALIZED table names matching SQLAlchemy models
-- ============================================================

-- Step 1: Drop existing database
DROP DATABASE IF EXISTS apolloAi;

-- Step 2: Create database with UTF-8 encoding
CREATE DATABASE apolloAi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Step 3: Use the database
USE apolloAi;

-- Step 4: Create all tables with CORRECT (pluralized) names and UTF-8 encoding

CREATE TABLE tenants (
  id INT PRIMARY KEY AUTO_INCREMENT,
  name VARCHAR(255) NOT NULL,
  did VARCHAR(50) UNIQUE NOT NULL,
  greeting_en TEXT,
  greeting_hi TEXT,
  greeting_bn TEXT,
  closing_en TEXT,
  closing_hi TEXT,
  closing_bn TEXT,
  voice_en VARCHAR(50),
  voice_hi VARCHAR(50),
  voice_bn VARCHAR(50),
  home_collection_json JSON,
  hours_json JSON,
  status VARCHAR(20) DEFAULT 'active',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE tests (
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
  FOREIGN KEY (tenant_id) REFERENCES tenants(id),
  INDEX idx_tenant_code (tenant_id, code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE test_aliases (
  id INT PRIMARY KEY AUTO_INCREMENT,
  test_id INT NOT NULL,
  alias VARCHAR(255),
  lang VARCHAR(10),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE,
  INDEX idx_alias (alias, lang)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE test_relations (
  id INT PRIMARY KEY AUTO_INCREMENT,
  test_id INT NOT NULL,
  related_test_id INT,
  relation_type VARCHAR(50),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE packages (
  id INT PRIMARY KEY AUTO_INCREMENT,
  tenant_id INT NOT NULL,
  code VARCHAR(50) NOT NULL,
  name VARCHAR(255) NOT NULL,
  desc_en TEXT,
  desc_hi TEXT,
  desc_bn TEXT,
  price DECIMAL(10,2) NOT NULL,
  recommended_en VARCHAR(255),
  recommended_hi VARCHAR(255),
  recommended_bn VARCHAR(255),
  min_age INT DEFAULT 0,
  max_age INT DEFAULT 150,
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (tenant_id) REFERENCES tenants(id),
  INDEX idx_tenant_code (tenant_id, code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE package_items (
  id INT PRIMARY KEY AUTO_INCREMENT,
  package_id INT NOT NULL,
  test_id INT,
  item_name_en VARCHAR(255),
  item_name_hi VARCHAR(255),
  item_name_bn VARCHAR(255),
  item_type VARCHAR(50),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (package_id) REFERENCES packages(id) ON DELETE CASCADE,
  FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE SET NULL,
  INDEX idx_package_id (package_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE slots (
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
  FOREIGN KEY (tenant_id) REFERENCES tenants(id),
  INDEX idx_tenant_date (tenant_id, date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE patients (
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
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_mobile (mobile_e164)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE call_logs (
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
  INDEX idx_call_id (call_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE bookings (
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
  FOREIGN KEY (tenant_id) REFERENCES tenants(id),
  FOREIGN KEY (patient_id) REFERENCES patients(id),
  FOREIGN KEY (slot_id) REFERENCES slots(id),
  INDEX idx_call_id (call_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE booking_items (
  id INT PRIMARY KEY AUTO_INCREMENT,
  booking_id INT NOT NULL,
  test_id INT,
  package_id INT,
  amount DECIMAL(10,2),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE,
  FOREIGN KEY (test_id) REFERENCES tests(id) ON DELETE SET NULL,
  FOREIGN KEY (package_id) REFERENCES packages(id) ON DELETE SET NULL,
  INDEX idx_booking_id (booking_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE call_turns (
  id INT PRIMARY KEY AUTO_INCREMENT,
  call_id VARCHAR(100),
  turn_number INT,
  user_input TEXT,
  agent_response TEXT,
  intent VARCHAR(50),
  language VARCHAR(10),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_call_id (call_id)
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
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE configuration (
  id INT PRIMARY KEY AUTO_INCREMENT,
  `key` VARCHAR(255) UNIQUE NOT NULL,
  `value` LONGTEXT,
  description TEXT,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE leads (
  id INT PRIMARY KEY AUTO_INCREMENT,
  tenant_id INT,
  call_id VARCHAR(100),
  patient_id INT,
  phone VARCHAR(20),
  name VARCHAR(255),
  age INT,
  gender VARCHAR(10),
  package_id INT,
  status VARCHAR(50) DEFAULT 'pending',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_tenant_status (tenant_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE escalations (
  id INT PRIMARY KEY AUTO_INCREMENT,
  call_id VARCHAR(100),
  tenant_id INT,
  reason VARCHAR(255),
  status VARCHAR(50),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_call_id (call_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Step 5: Verify database is created with correct encoding
SELECT @@character_set_database as 'Database Charset', @@collation_database as 'Database Collation';

-- Step 6: Verify all tables exist
SHOW TABLES;

-- ============================================================
-- CREATE CONVERSATION HISTORY TABLE
-- ============================================================

CREATE TABLE IF NOT EXISTS conversation_history (
  id BIGINT PRIMARY KEY AUTO_INCREMENT,
  uuid VARCHAR(100) COLLATE utf8mb4_unicode_ci NOT NULL UNIQUE,
  dnid VARCHAR(20) COLLATE utf8mb4_unicode_ci NOT NULL,
  userid INT NOT NULL,
  campid INT NOT NULL,
  caller_number VARCHAR(30) COLLATE utf8mb4_unicode_ci NOT NULL,
  call_id VARCHAR(100) COLLATE utf8mb4_unicode_ci,
  conversation_text LONGTEXT COLLATE utf8mb4_unicode_ci NOT NULL,
  call_duration INT DEFAULT 0,
  call_arrived_time DATETIME NOT NULL,
  call_start_time DATETIME,
  call_end_time DATETIME,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  detected_intent VARCHAR(100) COLLATE utf8mb4_unicode_ci,
  detected_language VARCHAR(20) COLLATE utf8mb4_unicode_ci,
  intent_confidence FLOAT DEFAULT 0,
  sentiment VARCHAR(50) COLLATE utf8mb4_unicode_ci,
  extracted_slots LONGTEXT COLLATE utf8mb4_unicode_ci,
  key_intents LONGTEXT COLLATE utf8mb4_unicode_ci,
  customer_name VARCHAR(255) COLLATE utf8mb4_unicode_ci,
  customer_company VARCHAR(255) COLLATE utf8mb4_unicode_ci,
  customer_phone VARCHAR(20) COLLATE utf8mb4_unicode_ci,
  customer_email VARCHAR(255) COLLATE utf8mb4_unicode_ci,
  product_of_interest VARCHAR(100) COLLATE utf8mb4_unicode_ci,
  priority VARCHAR(20) COLLATE utf8mb4_unicode_ci,
  total_turns INT DEFAULT 0,
  total_customer_messages INT DEFAULT 0,
  total_priya_messages INT DEFAULT 0,
  dominant_sentiment VARCHAR(50) COLLATE utf8mb4_unicode_ci,
  action_required VARCHAR(100) COLLATE utf8mb4_unicode_ci,
  transfer_timestamp DATETIME,
  speaker VARCHAR(50) COLLATE utf8mb4_unicode_ci,
  
  KEY idx_uuid (uuid),
  KEY idx_dnid (dnid),
  KEY idx_userid (userid),
  KEY idx_campid (campid),
  KEY idx_caller_number (caller_number),
  KEY idx_call_id (call_id),
  KEY idx_detected_intent (detected_intent),
  KEY idx_sentiment (sentiment),
  KEY idx_product_of_interest (product_of_interest),
  KEY idx_customer_email (customer_email),
  KEY idx_priority (priority),
  KEY idx_action_required (action_required),
  KEY idx_dominant_sentiment (dominant_sentiment),
  KEY idx_transfer_timestamp (transfer_timestamp),
  KEY idx_created_at (created_at),
  KEY idx_dnid_created (dnid, created_at),
  KEY idx_call_id_created (call_id, created_at),
  KEY idx_customer_phone_created (customer_phone, created_at)
  
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================
-- Database is now ready for data seeding
-- Next step: python seed_data.py
-- ============================================================
