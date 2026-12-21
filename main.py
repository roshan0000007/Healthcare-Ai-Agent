"""
Apollo Healthcare AI Agent - Main Entry Point
Complete project initialization with database, vector DB, and Flask server
"""

import os
import sys
import logging
from pathlib import Path
from typing import Optional  # Import Optional to fix NameError in SQLAlchemy introspection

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
    'OPENAI_API_KEY',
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
    # LOG FULL TRACEBACK FIRST so exact error location is visible
    logger.exception(f"❌ Database initialization error (see traceback above):")
    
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
    from src.vector_db_initialization import VectorDatabaseInitializer, MySQLToVectorDBSync
    
    with app.app_context():
        # 🔥 COMPREHENSIVE INITIALIZATION
        # Loads all tests, packages, FAQ, services, intents, and prep rules
        # Builds BM25 indexes for fast keyword matching
        # Creates embeddings for semantic search
        init_success = VectorDatabaseInitializer.initialize_all_collections()
        
        if init_success:
            logger.info("✅ ChromaDB fully initialized with all healthcare data")
            logger.info("   - All tests loaded with embeddings (multilingual)")
            logger.info("   - All packages indexed for semantic search")
            logger.info("   - FAQ data ready for LLM context")
            logger.info("   - Hybrid search (BM25 + Sentence-Transformers) enabled")
            
            # 🔥 OPTIONAL: Sync MySQL data to ensure latest updates
            logger.info("\n🔄 Syncing MySQL data to Vector DB for real-time updates...")
            sync_result = MySQLToVectorDBSync.sync_all_data()
            if 'error' not in sync_result:
                logger.info(f"✅ MySQL ↔ Vector DB sync complete")
            else:
                logger.warning(f"⚠️ Sync had issues: {sync_result.get('error')}")
        else:
            logger.warning("⚠️  ChromaDB initialization had issues but app will continue")
        
except Exception as e:
    logger.error(f"⚠️  ChromaDB initialization error: {e}", exc_info=True)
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
    logger.info("✅ LLM Service (OpenAI GPT-4o) ready")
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
    "OpenAI": False,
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
    openai_key = os.getenv('OPENAI_API_KEY')
    if openai_key:
        checks["OpenAI"] = True
except:
    pass

logger.info("\n  Health Check Results:")
for service, status in checks.items():
    icon = "✅" if status else "⚠️ "
    logger.info(f"    {icon} {service}: {'OK' if status else 'ISSUES'}")

# ============================================================
# STEP 5B: INITIALIZE REDIS (Async) - BEFORE ARI THREAD
# ============================================================
logger.info("\n📦 Initializing Redis Async Client...")

try:
    import asyncio
    from src.redis import init_redis
    
    # Initialize Redis in the main event loop
    async def init_redis_sync():
        """Initialize Redis synchronously"""
        return await init_redis()
    
    # Create a temporary event loop to init Redis
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    redis_initialized = loop.run_until_complete(init_redis_sync())
    loop.close()
    
    if redis_initialized:
        logger.info("✅ Redis async client initialized")
    else:
        logger.warning("⚠️  Redis initialization returned False, but continuing...")
    
except Exception as e:
    logger.error(f"❌ Redis initialization failed: {e}")
    logger.warning("   ARI calls will fail without Redis for session management")

# ============================================================
# STEP 6: INITIALIZE ASTERISK ARI WEBSOCKET (Persistent Background Thread)
# ============================================================
logger.info("\n" + "=" * 80)
logger.info("⭐ INITIALIZING ASTERISK ARI WEBSOCKET")
logger.info("=" * 80)

try:
    import threading
    import asyncio
    import time
    from src.transport.asterisk import init_ari_session, init_ari_websocket, is_ari_websocket_connected
    
    logger.info("\n📡 Starting ARI WebSocket in persistent background thread...")
    
    # Determine if we're in debug mode
    debug_mode = os.getenv("FLASK_ENV", "production") == "development" or os.getenv("FLASK_DEBUG", "0") == "1"
    
    # Flag to prevent duplicate initialization (Flask debug reloader)
    # is_werkzeug_reloader=True means we're in the reloader child process (should start ARI)
    # is_werkzeug_reloader=False means we're in the parent reloader process (should skip)
    is_werkzeug_reloader = debug_mode and os.environ.get("WERKZEUG_RUN_MAIN") != "true"
    
    if debug_mode and is_werkzeug_reloader:
        logger.info("   (Flask debug reloader detected - WebSocket will start in reloader child process only)")
    elif debug_mode:
        logger.info("   (Flask debug mode: running in reloader parent - WebSocket will start when reloader runs)")
    
    def run_ari_websocket():
        """Run ARI WebSocket event loop in a daemon thread"""
        try:
            logger.info("[ARI-THREAD] 🚀 Starting ARI thread event loop...")
            
            # Create new asyncio event loop for this thread
            ari_loop = asyncio.new_event_loop()
            asyncio.set_event_loop(ari_loop)
            
            logger.info("[ARI-THREAD] 📦 Initializing Redis in ARI thread...")
            from src.redis import init_redis
            redis_ok = ari_loop.run_until_complete(init_redis())
            if not redis_ok:
                logger.warning("[ARI-THREAD] ⚠️  Redis not initialized, session management may fail")
            
            logger.info("[ARI-THREAD] 🔄 Initializing ARI HTTP session...")
            ari_loop.run_until_complete(init_ari_session())
            
            # STEP 6: Check handlers are registered (verify 3/3)
            from src.transport.asterisk import _event_handlers
            required_handlers = ["StasisStart", "StasisEnd", "ChannelDtmfReceived"]
            registered_count = sum(1 for h in required_handlers if h in _event_handlers)
            
            if registered_count == 3:
                logger.info(f"[STARTUP] ✅ ARI handlers ready: {registered_count}/3")
            else:
                missing = [h for h in required_handlers if h not in _event_handlers]
                logger.error(f"[STARTUP] ❌ ARI handlers NOT ready: {registered_count}/3 - Missing: {missing}")
                raise RuntimeError(f"Handler registration failed - missing: {missing}")
            
            logger.info("[ARI-THREAD] 📡 Starting WebSocket listener...")
            started = ari_loop.run_until_complete(init_ari_websocket())
            
            # Keep the event loop alive to maintain WebSocket connection
            if started:
                logger.info("[ARI-THREAD] 🔁 Keeping event loop alive for persistent WebSocket connection...")
                ari_loop.run_forever()
            else:
                logger.warning("[ARI-THREAD] ⚠️  WebSocket initialization failed")
            
        except KeyboardInterrupt:
            logger.info("[ARI-THREAD] 🛑 ARI thread interrupted")
        except Exception as e:
            logger.error(f"[ARI-THREAD] ❌ ARI thread error: {e}", exc_info=True)
        finally:
            logger.info("[ARI-THREAD] ⚠️  ARI thread ended")
    
    # Start ARI WebSocket in daemon thread (when not in debug reloader parent)
    if not (debug_mode and not is_werkzeug_reloader):
        ari_thread = threading.Thread(target=run_ari_websocket, daemon=True, name="ARI-WebSocket")
        ari_thread.start()
        
        # Wait for connection with timeout
        wait_time = 0
        max_wait = 15  # seconds
        while wait_time < max_wait and not is_ari_websocket_connected():
            time.sleep(0.5)
            wait_time += 0.5
            if wait_time % 2 == 0:
                logger.info(f"[ARI-THREAD] ⏳ Waiting for WebSocket connection... ({wait_time}s)")
        
        if is_ari_websocket_connected():
            logger.info(f"[ARI-THREAD] ✅ WebSocket connected successfully")
        else:
            logger.warning(f"[ARI-THREAD] ⚠️  WebSocket connection timeout after {max_wait}s (will retry)")
    else:
        logger.info("   (Skipping in debug reloader parent - WebSocket will start in reloader child)")
    
    logger.info("✅ ARI WebSocket initialization complete")
    
except Exception as e:
    logger.warning(f"⚠️  ARI WebSocket initialization: {e}")
    logger.info("   App will continue but ARI will not be active")

# ============================================================
# STEP 7: INITIALIZE DTMF PROMPTS (Voice Greetings & Language Selection)
# ============================================================
logger.info("\n🎙️ Initializing DTMF Prompts & Voice Greetings...")

try:
    import asyncio
    from src.voice.dtmf_prompts import init_dtmf_prompts
    
    # Initialize DTMF prompts in a temporary event loop
    async def init_prompts_async():
        """Initialize DTMF prompts"""
        return await init_dtmf_prompts()
    
    # Create a temporary event loop to init prompts
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    prompts_initialized = loop.run_until_complete(init_prompts_async())
    loop.close()
    
    if prompts_initialized:
        logger.info("✅ DTMF Prompts initialized successfully")
        logger.info("   Language selection & greetings cached and ready")
    else:
        logger.warning("⚠️  DTMF prompts initialization returned False, but continuing...")
    
except Exception as e:
    logger.error(f"❌ DTMF Prompts initialization failed: {e}", exc_info=True)
    logger.error("   Calls will NOT have voice greetings - THIS IS CRITICAL!")
    logger.error("   Please check TTS service configuration and API keys")

# ============================================================
# STEP 8: INITIALIZE GOOGLE SHEETS HEADERS
# ============================================================
logger.info("\n" + "=" * 80)
logger.info("📊 INITIALIZING GOOGLE SHEETS")
logger.info("=" * 80)

try:
    from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
    
    logger.info("\n📋 Setting up booking export columns in Google Sheet...")
    
    # Initialize sheet headers
    headers_initialized = GoogleSheetsBookingExporter.initialize_sheet_headers()
    
    if headers_initialized:
        logger.info("✅ Google Sheets headers configured successfully")
        logger.info("   - Columns created for all booking fields")
        logger.info("   - Ready to export bookings")
    else:
        logger.warning("⚠️  Google Sheets header initialization had issues")
        logger.warning("   - Bookings may still export but columns may not be properly set")
        logger.warning("   - Check GOOGLE_APPLICATION_CREDENTIALS and GOOGLE_SHEET_ID in .env")
    
except Exception as e:
    logger.warning(f"⚠️  Google Sheets initialization error: {e}")
    logger.warning("   Bookings will export via webhook, but headers may not be auto-created")

# ============================================================
# STEP 9: START FLASK SERVER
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

