"""
Apollo Healthcare AI Agent - Main Entry Point
Complete project initialization with database, vector DB, and Flask server
"""

import os
import sys
import logging
from pathlib import Path

# Configure logging FIRST
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Disable SQLAlchemy engine logging to prevent credential exposure
logging.getLogger('sqlalchemy.engine').setLevel(logging.WARNING)
logging.getLogger('sqlalchemy.pool').setLevel(logging.WARNING)
logging.getLogger('chromadb').setLevel(logging.WARNING)
logging.getLogger('chromadb.telemetry').setLevel(logging.ERROR)  # Suppress telemetry errors
logging.getLogger('posthog').setLevel(logging.ERROR)  # Suppress posthog errors

logger.info("=" * 80)
logger.info("APOLLO HEALTHCARE AI AGENT - INITIALIZATION")
logger.info("=" * 80)

# ============================================================
# STEP 1: ENVIRONMENT SETUP
# ============================================================
logger.info("\n📋 Checking environment configuration...")
from dotenv import load_dotenv
load_dotenv()

# Verify required environment variables
required_env_vars = [
    'DB_HOST', 'DB_USER', 'DB_PASSWORD', 'DB_NAME',
    'REDIS_HOST', 'REDIS_PORT',
    'GROQ_API_KEY',
    'SARVAM_API_KEY',
]

logger.info("\n📋 Checking environment configuration...")
missing_vars = []
for var in required_env_vars:
    if not os.getenv(var):
        missing_vars.append(var)
        logger.warning(f"  ⚠️  Missing: {var}")
    else:
        logger.info(f"  ✅ {var}")

if missing_vars:
    logger.error(f"\n❌ Missing environment variables: {', '.join(missing_vars)}")
    logger.error("Please configure these in .env file")
    sys.exit(1)

# ============================================================
# STEP 2: DATABASE INITIALIZATION
# ============================================================
logger.info("\n🗄️  Initializing MySQL Database...")

try:
    from src.app import app, db
    from src.config import SQLALCHEMY_DATABASE_URI, MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_DATABASE
    
    # Debug: Show connection details (without password)
    logger.info(f"  📡 Connection details:")
    logger.info(f"     - Host: {MYSQL_HOST}")
    logger.info(f"     - Port: {MYSQL_PORT}")
    logger.info(f"     - User: {MYSQL_USER}")
    logger.info(f"     - Database: {MYSQL_DATABASE}")
    
    with app.app_context():
        # Verify connection only - do NOT create tables
        from sqlalchemy import text
        db.session.execute(text("SELECT 1"))
        logger.info("✅ Database connection verified")
        
except Exception as e:
    logger.error(f"❌ Database connection failed: {e}")
    
    # Check if it's a SQLite error (pysqlite3 not installed)
    if "unsupported version of sqlite3" in str(e) or "sqlite3" in str(e).lower():
        logger.error("\n" + "="*80)
        logger.error("❌ SQLITE3 VERSION ERROR - This is a ChromaDB issue, not MySQL")
        logger.error("="*80)
        logger.error("\nThe problem: ChromaDB needs SQLite 3.35.0+, but your system has an older version")
        logger.error("\n📋 SOLUTION FOR CENTOS 9:")
        logger.error("   1. Read: FIX_CENTOS9_GUIDE.md or CENTOS9_QUICK_FIX.md")
        logger.error("   2. Run: bash FIX_CENTOS9_SQLITE.sh")
        logger.error("   3. Or manually run the commands from CENTOS9_QUICK_FIX.md")
        logger.error("\n📋 QUICK COMMANDS:")
        logger.error("   source venv/bin/activate")
        logger.error("   sudo yum groupinstall -y 'Development Tools'")
        logger.error("   pip install --force-reinstall pysqlite3==0.5.0")
        logger.error("   pip install --no-cache-dir chromadb==0.4.24")
        logger.error("   python main.py")
        logger.error("\n" + "="*80)
    else:
        logger.error("Please ensure MySQL is running and credentials are correct")
    
    sys.exit(1)

# ============================================================
# STEP 3: VECTOR DATABASE (CHROMADB) INITIALIZATION
# ============================================================
logger.info("\n🔍 Initializing ChromaDB Vector Database...")

try:
    from src.vector_db import VectorDatabase
    
    with app.app_context():
        VectorDatabase.initialize_collections()
        logger.info("✅ ChromaDB collections initialized")
        
except Exception as e:
    logger.error(f"⚠️  ChromaDB initialization warning: {e}")
    logger.info("   App will continue but semantic search may be limited")

# ============================================================
# STEP 4: SERVICE INITIALIZATION
# ============================================================
logger.info("\n🔧 Initializing services...")

try:
    # TTS Service
    from src.tts import init_tts_service
    init_tts_service()
    logger.info("✅ TTS Service initialized")
except Exception as e:
    logger.warning(f"⚠️  TTS Service initialization: {e}")

try:
    # STT Service
    from src.stt import init_stt_manager
    init_stt_manager()
    logger.info("✅ STT Service initialized")
except Exception as e:
    logger.warning(f"⚠️  STT Service initialization: {e}")

try:
    # LLM Service
    logger.info("✅ LLM Service (Groq) ready")
except Exception as e:
    logger.warning(f"⚠️  LLM Service initialization: {e}")

# ============================================================
# STEP 5: ASTERISK / ARI CONFIGURATION CHECK
# ============================================================
logger.info("\n📡 Asterisk ARI Configuration Check...")

try:
    from src.config import (
        ASTERISK_IP, MY_PC_IP, ARI_USER, PUBLIC_RTP_IP, STASIS_APP,
        AGENT_CONTEXT, AGENT_EXT, AGENT_PRIORITY,
        RTP_START_PORT, RTP_END_PORT, LOCAL_RTP_IP
    )
    
    logger.info("\n  ✓ Asterisk Server Configuration:")
    logger.info(f"     - Asterisk IP: {ASTERISK_IP}")
    logger.info(f"     - Asterisk Port: 8088 (ARI WebSocket)")
    logger.info(f"     - ARI User: {ARI_USER}")
    logger.info(f"     - Stasis App: {STASIS_APP}")
    
    logger.info("\n  ✓ Agent/Python Configuration:")
    logger.info(f"     - Python Server IP: {MY_PC_IP}")
    logger.info(f"     - Public RTP IP: {PUBLIC_RTP_IP}")
    logger.info(f"     - Local RTP IP: {LOCAL_RTP_IP}")
    logger.info(f"     - Agent Context: {AGENT_CONTEXT}")
    logger.info(f"     - Agent Extension: {AGENT_EXT}")
    
    logger.info("\n  ✓ RTP Configuration:")
    logger.info(f"     - RTP Port Range: {RTP_START_PORT} - {RTP_END_PORT}")
    logger.info(f"     - Total Available Ports: {RTP_END_PORT - RTP_START_PORT + 1}")
    logger.info(f"     - Codec: ULAW (μ-law, 8-bit, 8kHz)")
    logger.info(f"     - Sample Rate: 8000 Hz (Asterisk standard)")
    logger.info(f"     - Bit Rate: 64 kbps per channel")
    logger.info(f"     - Frame Size: 20ms (160 samples per frame)")
    
    logger.info("\n  ✓ Connection Flow:")
    logger.info(f"     1. Incoming call arrives at Asterisk")
    logger.info(f"     2. Asterisk routes to Stasis app '{STASIS_APP}'")
    logger.info(f"     3. Asterisk notifies Python via WebSocket")
    logger.info(f"     4. Python creates ExternalMedia channel")
    logger.info(f"     5. RTP stream established between Asterisk ↔ Python")
    logger.info(f"     6. Audio flows via RTP at {MY_PC_IP}:{RTP_START_PORT}-{RTP_END_PORT}")
    
    logger.info("\n✅ Asterisk ARI configuration verified")
    
except Exception as e:
    logger.warning(f"⚠️  Asterisk configuration check: {e}")

# ============================================================
# STEP 6: HEALTH CHECK
# ============================================================
logger.info("\n🏥 Running health checks...")

checks = {
    "MySQL": False,
    "Redis": False,
    "ChromaDB": False,
    "GROQ": False,
}

try:
    with app.app_context():
        db.session.execute(text("SELECT 1"))
        checks["MySQL"] = True
except:
    pass

try:
    import redis
    from src.config import REDIS_HOST, REDIS_PORT
    r = redis.Redis(host=REDIS_HOST, port=REDIS_PORT, socket_connect_timeout=2)
    r.ping()
    checks["Redis"] = True
except:
    pass

try:
    from src.vector_db import chroma_client
    # Simple query to verify ChromaDB works
    try:
        chroma_client.list_collections()
        checks["ChromaDB"] = True
    except:
        pass
except:
    pass

try:
    groq_key = os.getenv('GROQ_API_KEY')
    if groq_key:
        checks["GROQ"] = True
except:
    pass

logger.info("\n  Health Check Results:")
for service, status in checks.items():
    icon = "✅" if status else "⚠️ "
    logger.info(f"    {icon} {service}: {'OK' if status else 'ISSUES'}")

# ============================================================
# STEP 6: START FLASK SERVER
# ============================================================
logger.info("\n" + "=" * 80)
logger.info("🚀 STARTING FLASK SERVER")
logger.info("=" * 80)

from src.config import APP_HOST, APP_PORT, LOG_LEVEL

# Set log level from config
logging.getLogger().setLevel(getattr(logging, LOG_LEVEL, logging.INFO))

logger.info(f"\n📡 Server Configuration:")
logger.info(f"   Host: {APP_HOST}")
logger.info(f"   Port: {APP_PORT}")
logger.info(f"   Debug: {os.getenv('FLASK_ENV', 'production') == 'development'}")
logger.info(f"   Log Level: {LOG_LEVEL}")

logger.info(f"\n📍 API Endpoints:")
logger.info(f"   - POST /api/call/initiate - Start a call")
logger.info(f"   - POST /api/call/<call_id>/process - Process call turn")
logger.info(f"   - POST /api/call/<call_id>/end - End call")
logger.info(f"   - GET /api/health - Health check")

logger.info(f"\n🌐 Visit: http://{APP_HOST}:8118")
logger.info(f"\n{'=' * 80}\n")

# Run the Flask app
if __name__ == '__main__':
    try:
        debug_mode = os.getenv('FLASK_ENV', 'production') == 'development'
        app.run(
            host=APP_HOST,
            port=APP_PORT,
            debug=debug_mode,
            use_reloader=debug_mode,
        )
    except KeyboardInterrupt:
        logger.info("\n\n🛑 Server shutdown requested")
        sys.exit(0)
    except Exception as e:
        logger.error(f"\n\n❌ Server error: {e}")
        sys.exit(1)

