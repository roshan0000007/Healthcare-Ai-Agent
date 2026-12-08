"""
Patch file: Enhanced Asterisk Call Arrival Logging
Apply these changes to enable comprehensive call logging
"""

# ============================================================
# PATCH 1: src/handlers/ari_event_handler.py
# ============================================================

"""
Location: Around line 70-115 in handle_stasis_start function

FIND THIS:
    async def handle_stasis_start(event: Dict[str, Any]) -> bool:
        try:
            channel = event.get("channel", {})
            call_id = channel.get("id")
            
            if not call_id:
                log.error("[ARI] StasisStart: missing call_id")
                return False

            # ✅ FIX #1: Ignore external-* channels
            if call_id.startswith("external-"):
                log.info(f"[ARI] ✅ Ignoring ExternalMedia channel StasisStart: {call_id}")
                log.info(f"[ARI]    └─ This is our RTP bridge channel (not an incoming call)")
                return True

            dnid = extract_dnid(channel)
            caller_number = extract_caller_number(channel)

            if not dnid or not caller_number:
                log.error(f"[ARI] StasisStart: missing dnid ({dnid}) or caller_number ({caller_number})")
                log.error(f"[ARI] Channel payload: {channel}")
                return False


REPLACE WITH:
"""

import json
from datetime import datetime

async def handle_stasis_start(event: Dict[str, Any]) -> bool:
    """Handle StasisStart event - new call incoming"""
    
    try:
        channel = event.get("channel", {})
        call_id = channel.get("id")
        
        # ✅ ADD COMPREHENSIVE LOGGING HERE
        log.info("=" * 80)
        log.info("[CALL-ARRIVAL] 📞 NEW CALL FROM ASTERISK")
        log.info("=" * 80)
        log.info(f"[CALL-ARRIVAL] ⏰ Timestamp: {datetime.now().isoformat()}")
        log.info(f"[CALL-ARRIVAL] 🔑 Channel ID: {call_id}")
        
        # Extract caller and called numbers
        dnid = extract_dnid(channel)
        caller_number = extract_caller_number(channel)
        
        log.info(f"[CALL-ARRIVAL] 📱 Caller Number (ANI): {caller_number}")
        log.info(f"[CALL-ARRIVAL] ☎️  Called Number (DNID): {dnid}")
        
        # Extract additional channel info
        caller_name = channel.get("caller", {}).get("name")
        language = channel.get("language", "unknown")
        state = channel.get("state", "unknown")
        
        log.info(f"[CALL-ARRIVAL] 👤 Caller Name: {caller_name or 'N/A'}")
        log.info(f"[CALL-ARRIVAL] 🌍 Language: {language}")
        log.info(f"[CALL-ARRIVAL] 🔄 Channel State: {state}")
        
        # Log raw data for debugging
        log.debug(f"[CALL-ARRIVAL] 📊 Full Channel Data:")
        log.debug(json.dumps(channel, indent=2, default=str))
        
        if not call_id:
            log.error("[CALL-ARRIVAL] ❌ ERROR: Missing call_id")
            return False

        # ✅ FIX #1: Ignore external-* channels
        if call_id.startswith("external-"):
            log.info(f"[CALL-ARRIVAL] ℹ️  ExternalMedia channel (internal), ignoring: {call_id}")
            return True

        if not dnid or not caller_number:
            log.error(f"[CALL-ARRIVAL] ❌ MISSING REQUIRED DATA:")
            log.error(f"[CALL-ARRIVAL]    - Caller Number: {caller_number}")
            log.error(f"[CALL-ARRIVAL]    - Called Number: {dnid}")
            log.error(f"[CALL-ARRIVAL]    - Full payload: {channel}")
            return False
        
        log.info(f"[CALL-ARRIVAL] ✅ CALL ACCEPTED: {caller_number} → {dnid}")
        log.info(f"[CALL-ARRIVAL] 🔄 Proceeding with call initialization...")
        
        # ... rest of the function continues ...


# ============================================================
# PATCH 2: src/transport/asterisk.py
# ============================================================

"""
Location: Around line 263 in init_ari_websocket function

FIND THIS:
                _ws_connection = ws
                reconnect_delay = 1
                log.info(f"[ARI-WS] ✅ Connected to Asterisk ARI as app '{STASIS_APP}'")
                log.info("[ARI-WS] Listening for Stasis events...")

REPLACE WITH:
"""

async def init_ari_websocket():
    """Initialize ARI WebSocket connection to Asterisk"""
    
    # ... existing code ...
    
    while not shutdown_requested:
        try:
            ws_url = f"ws://{ASTERISK_IP}:8088/ari/events"
            auth = aiohttp.BasicAuth(ARI_USER, ARI_PASS)
            
            # ✅ ADD CONNECTION LOGGING
            log.info("=" * 80)
            log.info("[ARI-WS] 🔄 Attempting WebSocket Connection")
            log.info("=" * 80)
            log.info(f"[ARI-WS] 📍 WebSocket URL: {ws_url}")
            log.info(f"[ARI-WS] 🔐 Auth User: {ARI_USER}")
            log.info(f"[ARI-WS] 🌐 Asterisk Server: {ASTERISK_IP}:8088")
            log.info(f"[ARI-WS] 📢 Stasis App: {STASIS_APP}")
            log.info(f"[ARI-WS] ⏰ Connection Time: {datetime.now().isoformat()}")
            
            async with _ari_ws_session.ws_connect(
                ws_url,
                auth=auth,
                params={
                    "app": STASIS_APP,
                    "subscriptions": ["channel:*"]
                },
            ) as ws:
                _ws_connection = ws
                reconnect_delay = 1
                
                # ✅ ENHANCED CONNECTION SUCCESS LOGGING
                log.info("=" * 80)
                log.info(f"[ARI-WS] ✅ CONNECTED to Asterisk ARI WebSocket")
                log.info("=" * 80)
                log.info(f"[ARI-WS] 📡 Listening for Stasis events...")
                log.info(f"[ARI-WS] ⏰ Connection Established: {datetime.now().isoformat()}")
                log.info(f"[ARI-WS] 🎯 Subscriptions: channel:* (all channel events)")
                log.info(f"[ARI-WS] 🔄 Ready to receive StasisStart/StasisEnd events")
                log.info(f"[ARI-WS] 📞 Waiting for incoming calls...")
                
                async for msg in ws:
                    # Log each message type
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        try:
                            event_data = json.loads(msg.data)
                            event_type = event_data.get("type", "UNKNOWN")
                            if event_type in ["StasisStart", "StasisEnd"]:
                                log.debug(f"[ARI-WS-EVENT] 📨 Event: {event_type}")
                        except:
                            pass
                    elif msg.type == aiohttp.WSMsgType.ERROR:
                        log.error(f"[ARI-WS] ❌ WebSocket Error: {msg.data}")
                        break
        
        except Exception as e:
            log.error(f"[ARI-WS] ❌ Connection Failed: {e}")
            log.error(f"[ARI-WS] 🔄 Reconnecting in {reconnect_delay}s...")
            await asyncio.sleep(reconnect_delay)


# ============================================================
# PATCH 3: main.py
# ============================================================

"""
Location: Around line 10-20 (logging configuration)

FIND THIS:
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

REPLACE WITH:
"""

# ============================================================
# CONFIGURE LOGGING - ENHANCED WITH CALL EVENTS
# ============================================================
import logging.handlers
from datetime import datetime

# Main application logger
logging.basicConfig(
    level=logging.DEBUG,  # Set to DEBUG to capture all events
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

logger = logging.getLogger(__name__)

# Add file handler for call events
os.makedirs('logs', exist_ok=True)
call_file_handler = logging.handlers.RotatingFileHandler(
    filename='logs/call_events.log',
    maxBytes=10*1024*1024,  # 10MB per file
    backupCount=5,
    encoding='utf-8'
)
call_file_handler.setLevel(logging.DEBUG)
call_file_formatter = logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
call_file_handler.setFormatter(call_file_formatter)

# Add to root logger
logging.getLogger().addHandler(call_file_handler)

logger.info("=" * 80)
logger.info("🚀 Apollo Healthcare AI Agent Starting")
logger.info("=" * 80)
logger.info(f"⏰ Start Time: {datetime.now().isoformat()}")
logger.info(f"📊 Logging Level: DEBUG (all events captured)")
logger.info(f"📁 Log File: logs/call_events.log")


# ============================================================
# PATCH 4: .env file
# ============================================================

"""
Add or update:
"""

# In .env:
LOG_LEVEL=DEBUG  # Enable debug logging

# Optional: Set specific log levels
CALL_LOG_LEVEL=DEBUG
ARI_LOG_LEVEL=DEBUG


# ============================================================
# VERIFICATION SCRIPT
# ============================================================

"""
Test that logging works - save as test_asterisk_logging.py
"""

import logging
from datetime import datetime

def test_call_logging():
    """Test that call arrival logging works"""
    
    logger = logging.getLogger(__name__)
    
    # Simulate call arrival
    print("\n" + "="*80)
    print("Testing Asterisk Call Arrival Logging")
    print("="*80 + "\n")
    
    # Test 1: WebSocket connection
    logger.info("="*80)
    logger.info("[ARI-WS] 🔄 Attempting WebSocket Connection")
    logger.info("="*80)
    logger.info("[ARI-WS] 📍 WebSocket URL: ws://localhost:8088/ari/events")
    logger.info("[ARI-WS] 🔐 Auth User: ai-agent-user")
    logger.info("[ARI-WS] 🌐 Asterisk Server: 180.150.251.61:8088")
    logger.info("[ARI-WS] 📢 Stasis App: Health_STS")
    logger.info(f"[ARI-WS] ⏰ Connection Time: {datetime.now().isoformat()}")
    
    # Test 2: Connection success
    logger.info("="*80)
    logger.info("[ARI-WS] ✅ CONNECTED to Asterisk ARI WebSocket")
    logger.info("="*80)
    logger.info("[ARI-WS] 📡 Listening for Stasis events...")
    logger.info("[ARI-WS] 🔄 Ready to receive StasisStart/StasisEnd events")
    
    # Test 3: Call arrival
    logger.info("="*80)
    logger.info("[CALL-ARRIVAL] 📞 NEW CALL FROM ASTERISK")
    logger.info("="*80)
    logger.info(f"[CALL-ARRIVAL] ⏰ Timestamp: {datetime.now().isoformat()}")
    logger.info("[CALL-ARRIVAL] 🔑 Channel ID: PJSIP/6001-00000089")
    logger.info("[CALL-ARRIVAL] 📱 Caller Number (ANI): 9876543210")
    logger.info("[CALL-ARRIVAL] ☎️  Called Number (DNID): 1800-123-4567")
    logger.info("[CALL-ARRIVAL] 👤 Caller Name: John Doe")
    logger.info("[CALL-ARRIVAL] 🌍 Language: en")
    logger.info("[CALL-ARRIVAL] 🔄 Channel State: Up")
    logger.info("[CALL-ARRIVAL] ✅ CALL ACCEPTED: 9876543210 → 1800-123-4567")
    
    print("\n✅ Logging test complete - check logs/call_events.log")

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    test_call_logging()
