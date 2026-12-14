"""
Asterisk ARI Integration Module
Handles Asterisk REST Interface operations and WebSocket event streaming

PHASE 2 FIXES:
- Split ARI_URL (REST) and ARI_WS_URL (WebSocket)
- ari_request returns None on errors, never {}
- create_bridge returns real ID, not fake name
- create_external_media requires port > 0, never fabricates channel
- DTMF prompts NO LONGER initialized in WebSocket connect handler
- Events dispatched asynchronously with asyncio.create_task
- Reconnection logging only after actual disconnection

URGENT FIX:
- Added ExternalMedia readiness tracking to prevent race conditions
- Added per-call channel ID mapping to track caller vs ExternalMedia
- Wait for ExternalMedia StasisStart before adding to bridge
"""

import asyncio
import json
import logging
import time
from typing import Optional, Dict, Any, Callable
import aiohttp

from ..config import (
    ARI_URL, ARI_WS_URL, ARI_USER, ARI_PASS, STASIS_APP, ASTERISK_IP,
    RTP_START_PORT, RTP_END_PORT, MY_PC_IP, ARI_HTTP_TIMEOUT_S, ARI_CONNECT_RETRY_MAX_S
)

# Setup logging
log = logging.getLogger(__name__)

_ari_session: Optional[aiohttp.ClientSession] = None
_ari_ws_session: Optional[aiohttp.ClientSession] = None
_port_lock: Optional[asyncio.Lock] = None
_ws_connection: Optional[aiohttp.ClientWebSocketResponse] = None
_event_handlers: Dict[str, Callable] = {}
_ws_task: Optional[asyncio.Task] = None
_session_initialized: bool = False
_pending_tasks: set = set()

# URGENT FIX: Track ExternalMedia readiness to prevent race conditions
_external_media_ready: Dict[str, asyncio.Event] = {}  # call_id -> Event
_call_channel_mapping: Dict[str, Dict[str, str]] = {}  # call_id -> {caller_id, external_id}
_mapping_lock = asyncio.Lock()

_available_ports = set(range(RTP_START_PORT, RTP_END_PORT + 1, 2))
_quarantined_ports: Dict[int, float] = {}


def _validate_ari_config() -> bool:
    """
    Validate ARI configuration at startup
    
    Returns:
        True if all required ARI config is present and valid, False otherwise
    """
    errors = []
    
    # Check required config variables
    if not ARI_URL:
        errors.append("ARI_URL is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ ARI_URL: {ARI_URL}")
    
    if not ARI_WS_URL:
        errors.append("ARI_WS_URL is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ ARI_WS_URL: {ARI_WS_URL}")
    
    if not ARI_USER:
        errors.append("ARI_USER is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ ARI_USER: {ARI_USER}")
    
    if not ARI_PASS:
        errors.append("ARI_PASS is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ ARI_PASS: (configured)")
    
    if not STASIS_APP:
        errors.append("STASIS_APP is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ STASIS_APP: {STASIS_APP}")
    
    if not ASTERISK_IP:
        errors.append("ASTERISK_IP is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ ASTERISK_IP: {ASTERISK_IP}")
    
    if not MY_PC_IP:
        errors.append("MY_PC_IP is not set")
    else:
        log.info(f"[ARI-CONFIG] ✓ MY_PC_IP: {MY_PC_IP}")
    
    # Check RTP port range
    if RTP_START_PORT >= RTP_END_PORT:
        errors.append(f"Invalid RTP port range: {RTP_START_PORT}-{RTP_END_PORT}")
    else:
        log.info(f"[ARI-CONFIG] ✓ RTP port range: {RTP_START_PORT}-{RTP_END_PORT}")
    
    # Check ARI timeouts
    if ARI_HTTP_TIMEOUT_S <= 0:
        errors.append(f"Invalid ARI_HTTP_TIMEOUT_S: {ARI_HTTP_TIMEOUT_S}")
    else:
        log.info(f"[ARI-CONFIG] ✓ ARI_HTTP_TIMEOUT_S: {ARI_HTTP_TIMEOUT_S}s")
    
    if ARI_CONNECT_RETRY_MAX_S <= 0:
        errors.append(f"Invalid ARI_CONNECT_RETRY_MAX_S: {ARI_CONNECT_RETRY_MAX_S}")
    else:
        log.info(f"[ARI-CONFIG] ✓ ARI_CONNECT_RETRY_MAX_S: {ARI_CONNECT_RETRY_MAX_S}s")
    
    if errors:
        log.error("[ARI-CONFIG] ❌ Configuration validation FAILED:")
        for error in errors:
            log.error(f"[ARI-CONFIG]    - {error}")
        return False
    else:
        log.info("[ARI-CONFIG] ✅ All ARI configuration variables validated successfully")
        return True


async def init_ari_session():
    """
    Initialize the ARI HTTP session and register event handlers
    Idempotent: safe to call multiple times, returns existing session if already initialized
    
    STEP 2 FIX:
    - Call register_default_handlers() AFTER HTTP session created
    - BEFORE WebSocket task starts
    - Handlers must exist before first event arrives
    """
    global _ari_session, _port_lock, _session_initialized
    
    # Already initialized
    if _session_initialized and _ari_session and not _ari_session.closed:
        log.debug("[ARI] HTTP Session already initialized")
        return _ari_session
    
    try:
        # Validate configuration first
        if not _validate_ari_config():
            raise RuntimeError("ARI configuration validation failed")
        
        _ari_session = aiohttp.ClientSession()
        _port_lock = asyncio.Lock()
        _session_initialized = True
        
        log.info(f"[ARI] ✅ HTTP Session initialized: {ARI_URL}")
        log.info(f"[ARI]    Auth: {ARI_USER}@{ASTERISK_IP}:8088")
        log.info(f"[ARI]    Stasis App: {STASIS_APP}")
        log.info(f"[ARI]    HTTP Timeout: {ARI_HTTP_TIMEOUT_S}s")
        log.info(f"[ARI]    Ready for bridge/ExternalMedia operations")
        
        # STEP 2: Register handlers BEFORE WebSocket connects
        await register_default_handlers()
        
        return _ari_session
    except Exception as e:
        log.error(f"[ARI] ❌ HTTP Session initialization failed: {e}")
        _session_initialized = False
        raise


async def close_ari_session():
    """Close the ARI session and WebSocket connections"""
    global _ari_session, _ari_ws_session, _ws_connection, _ws_task, _session_initialized

    log.info("[ARI] Starting clean shutdown...")

    if _ws_task:
        log.info("[ARI] Cancelling WebSocket task...")
        _ws_task.cancel()
        try:
            await asyncio.wait_for(_ws_task, timeout=2.0)
        except asyncio.CancelledError:
            log.info("[ARI] WebSocket task cancelled successfully")
        except asyncio.TimeoutError:
            log.warning("[ARI] WebSocket task cancellation timed out")
        except Exception as e:
            log.warning(f"[ARI] Error waiting for WebSocket task: {e}")
        _ws_task = None

    if _ws_connection:
        try:
            log.info("[ARI] Closing WebSocket connection...")
            await _ws_connection.close()
            log.info("[ARI] WebSocket connection closed")
        except Exception as e:
            log.warning(f"[ARI] Error closing WebSocket: {e}")
        _ws_connection = None

    if _ari_ws_session:
        try:
            log.info("[ARI] Closing WebSocket session...")
            await _ari_ws_session.close()
            log.info("[ARI] WebSocket session closed")
        except Exception as e:
            log.warning(f"[ARI] Error closing WebSocket session: {e}")
        _ari_ws_session = None

    if _ari_session:
        try:
            log.info("[ARI] Closing HTTP session...")
            await _ari_session.close()
            log.info("[ARI] HTTP session closed")
        except Exception as e:
            log.warning(f"[ARI] Error closing HTTP session: {e}")
        _ari_session = None

    _session_initialized = False
    log.info("[ARI] Shutdown complete - all sessions closed")


async def ari_request(method: str, path: str, payload: Optional[Dict] = None,
                       params: Optional[Dict] = None) -> Optional[Dict[str, Any]]:
    """
    Make an ARI API request
    
    PHASE 2 FIXES:
    - Returns None on any non-2xx error (never returns {} on failure)
    - Returns {} ONLY for 204 No Content (success with empty body)
    - Logs HTTP status and response body (truncated to 300 chars)
    - Uses ARI_URL (REST base, not WebSocket URL)
    - Respects configured timeout
    - Query params are sent as params, not JSON body
    
    Args:
        method: HTTP method (GET, POST, PUT, DELETE)
        path: API path (e.g., "/ari/bridges")
        payload: JSON body for POST/PUT
        params: Query parameters
    
    Returns:
        Parsed JSON dict on 2xx (or {} for 204)
        None on any error (non-2xx or exception)
    """
    global _ari_session
    
    # Ensure session is initialized
    if not _ari_session or _ari_session.closed:
        try:
            await init_ari_session()
        except Exception as e:
            log.error(f"[ARI] Failed to initialize HTTP session: {e}")
            return None

    try:
        url = f"{ARI_URL}{path}"
        auth = aiohttp.BasicAuth(ARI_USER, ARI_PASS)
        timeout = aiohttp.ClientTimeout(total=ARI_HTTP_TIMEOUT_S)

        async with _ari_session.request(
            method, url,
            json=payload,
            params=params,
            auth=auth,
            timeout=timeout
        ) as resp:
            if resp.status in (200, 201):
                # Success with content
                try:
                    return await resp.json()
                except:
                    return {}

            elif resp.status == 204:
                # Success with no content
                log.debug(f"[ARI] {method} {path} → 204 No Content")
                return {}

            else:
                # Error case: log and return None
                try:
                    body = await resp.text()
                except:
                    body = "(no response body)"
                
                # Truncate long response bodies
                body_display = body[:300] if len(body) > 300 else body
                log.error(f"[ARI] {method} {path} → HTTP {resp.status}: {body_display}")
                return None

    except asyncio.TimeoutError:
        log.error(f"[ARI] Timeout: {method} {path} (>{ARI_HTTP_TIMEOUT_S}s)")
        return None
    except Exception as e:
        log.error(f"[ARI] Exception {method} {path}: {e}")
        return None


async def init_ari_websocket():
    """
    Initialize ARI WebSocket connection to Asterisk
    This creates a persistent connection that listens for Stasis app events
    
    PHASE 2 FIX:
    - Does NOT synthesize DTMF prompts here (move to startup task)
    - Dispatch events asynchronously with asyncio.create_task
    - Only log "Reconnecting" when connection actually dropped
    """
    global _ari_ws_session, _ws_task
    try:
        _ari_ws_session = aiohttp.ClientSession()
        _ws_task = asyncio.create_task(_websocket_event_loop())
        log.info("[ARI-WS] WebSocket task started (background)")
        return True
    except Exception as e:
        log.error(f"[ARI-WS] WebSocket initialization failed: {e}")
        if _ari_ws_session:
            await _ari_ws_session.close()
            _ari_ws_session = None
        return False


async def _websocket_event_loop():
    """
    Main event loop for ARI WebSocket connection
    Handles reconnection and event processing with proper shutdown
    
    PHASE 2 FIXES:
    - Dispatch events with asyncio.create_task to avoid blocking
    - Log reconnection only after actual disconnection
    - Log real close code and reason
    """
    global _ws_connection, _ari_ws_session

    reconnect_delay = 1
    max_reconnect_delay = ARI_CONNECT_RETRY_MAX_S
    was_connected = False

    while True:
        try:
            auth = aiohttp.BasicAuth(ARI_USER, ARI_PASS)

            log.info(f"[ARI-WS] Connecting to {ARI_WS_URL} as app '{STASIS_APP}'...")

            async with _ari_ws_session.ws_connect(
                ARI_WS_URL,
                auth=auth,
                params={
                    "app": STASIS_APP,
                    "subscriptions": ["channel:*"]
                },
                heartbeat=30,
                timeout=aiohttp.ClientTimeout(total=None)
            ) as ws:
                _ws_connection = ws
                reconnect_delay = 1
                was_connected = True
                log.info(f"[ARI-WS] ✅ Connected to Asterisk ARI as app '{STASIS_APP}'")
                log.info("[ARI-WS] Listening for Stasis events...")
                
                # Log connection details
                log.info("=" * 80)
                log.info(f"[ASTERISK-CONNECTION] ===== ASTERISK ARI WEBSOCKET CONNECTED =====")
                log.info("=" * 80)
                log.info(f"[ASTERISK-CONNECTION] Stasis App: {STASIS_APP}")
                log.info(f"[ASTERISK-CONNECTION] Asterisk Server: {ASTERISK_IP}:8088")
                log.info(f"[ASTERISK-CONNECTION] Subscriptions: channel:* (all channel events)")
                log.info(f"[ASTERISK-CONNECTION] Status: Ready to receive calls")
                log.info(f"[RTP-CONFIG] Audio Transport: {MY_PC_IP}:{RTP_START_PORT}-{RTP_END_PORT}")
                log.info(f"[RTP-CONFIG] Codec: ULAW (G.711 µ-law), 8000 Hz, 160 bytes/frame")
                log.info("=" * 80)

                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        try:
                            event = json.loads(msg.data)
                            # Dispatch asynchronously to avoid blocking
                            asyncio.create_task(_dispatch_event(event))
                        except json.JSONDecodeError as e:
                            log.warning(f"[ARI-WS] JSON decode error: {e}")

                    elif msg.type == aiohttp.WSMsgType.ERROR:
                        error = ws.exception()
                        log.error(f"[ARI-WS] WebSocket error: {type(error).__name__}: {error}")
                        break

                    elif msg.type == aiohttp.WSMsgType.CLOSED:
                        close_code = ws.close_code
                        close_reason = getattr(ws, 'close_reason', 'unknown')
                        log.warning(f"[ARI-WS] WebSocket closed by server (code={close_code}, reason={close_reason})")
                        break

        except asyncio.CancelledError:
            log.info("[ARI-WS] WebSocket connection cancelled - SHUTTING DOWN")
            if _ws_connection:
                try:
                    await _ws_connection.close()
                except:
                    pass
                _ws_connection = None
            break

        except Exception as e:
            log.error(f"[ARI-WS] Connection error: {e}")
            if _ws_connection:
                try:
                    await _ws_connection.close()
                except:
                    pass
                _ws_connection = None

        # Reconnect logic: only log if we were previously connected
        if was_connected:
            log.warning(f"[ARI-WS] Connection lost. Reconnecting in {reconnect_delay}s...")
            try:
                await asyncio.sleep(reconnect_delay)
            except asyncio.CancelledError:
                log.info("[ARI-WS] Reconnection cancelled - SHUTTING DOWN")
                break
            reconnect_delay = min(reconnect_delay * 2, max_reconnect_delay)

    log.info("[ARI-WS] WebSocket event loop FINISHED")


def _create_task_done_callback(task: asyncio.Task, event_type: str, event: Dict[str, Any]):
    """
    Callback for when a handler task completes
    
    Logs success/error and removes task from tracking set
    Surfaces any exceptions from the handler
    """
    def callback(completed_task):
        # Remove from pending tasks set
        _pending_tasks.discard(completed_task)
        
        # Check if task was cancelled
        if completed_task.cancelled():
            log.info(f"[ARI-EVENT] ⚠️  Task cancelled for {event_type}")
            return
        
        # Check if task raised an exception
        exception = completed_task.exception()
        if exception:
            channel_id = event.get("channel", {}).get("id", "unknown")
            log.error(f"[ARI-EVENT] ❌ EXCEPTION in {event_type} handler for {channel_id}", exc_info=exception)
            return
        
        # Success
        channel_id = event.get("channel", {}).get("id", "unknown")
        log.info(f"[ARI-EVENT] {event_type} completed for {channel_id}")
    
    return callback


async def _dispatch_event(event: Dict[str, Any]):
    """
    Dispatch ARI events to registered handlers with proper error handling
    
    STEP 3 & 4 FIX:
    - Log EVERY event at INFO level (not debug)
    - Look up handler in _event_handlers dict
    - If no handler: log WARNING with registered types list
    - If handler exists: create task and track it
    - Attach done callback to surface exceptions
    - On success: log at INFO
    - On error: log at ERROR with traceback
    - Never swallow exceptions
    """
    try:
        event_type = event.get("type")
        channel_id = event.get("channel", {}).get("id", "unknown")
        
        # Log EVERY event at INFO level
        log.info(f"[ARI-EVENT] received {event_type} channel={channel_id}")
        
        # Look up handler
        handler = _event_handlers.get(event_type)
        
        if handler is None:
            # No handler registered for this event type
            # 🔥 SUPPRESS NOISE: ChannelVarset is non-critical and fires frequently
            if event_type == 'ChannelVarset':
                log.debug(f"[ARI-EVENT] Ignoring {event_type} (no handler needed)")
                return
            
            registered_types = sorted(_event_handlers.keys()) if _event_handlers else []
            log.warning(f"[ARI-EVENT] No handler for {event_type} (registered: {registered_types})")
            return
        
        # Create task and keep strong reference
        task = asyncio.create_task(handler(event))
        _pending_tasks.add(task)
        
        # Attach done callback to surface exceptions
        callback = _create_task_done_callback(task, event_type, event)
        task.add_done_callback(callback)

    except Exception as e:
        log.error(f"[ARI-WS] Event dispatch error", exc_info=e)


def register_event_handler(event_type: str, handler: Callable):
    """
    Register a handler for a specific ARI event type (idempotent)
    
    Args:
        event_type: e.g., "StasisStart", "StasisEnd", "ChannelDtmfReceived"
        handler: async callable that receives the event dict
    """
    if event_type in _event_handlers:
        log.warning(f"[ARI-WS] ⚠️  Handler already registered for {event_type}, replacing")
    
    _event_handlers[event_type] = handler
    log.info(f"[ARI-WS] Handler registered for event type: {event_type}")


# URGENT FIX: Helper functions for ExternalMedia readiness tracking
async def mark_external_media_ready(call_id: str, external_channel_id: str):
    """Mark ExternalMedia channel as ready (StasisStart received)"""
    async with _mapping_lock:
        if call_id not in _external_media_ready:
            _external_media_ready[call_id] = asyncio.Event()
        _external_media_ready[call_id].set()
    log.info(f"[ARI-EXTERNAL] ✅ ExternalMedia marked ready for {call_id}: {external_channel_id}")


async def wait_external_media_ready(call_id: str, timeout_seconds: int = 5) -> bool:
    """Wait for ExternalMedia to become ready (StasisStart event received)"""
    try:
        if call_id not in _external_media_ready:
            async with _mapping_lock:
                if call_id not in _external_media_ready:
                    _external_media_ready[call_id] = asyncio.Event()
        
        log.info(f"[ARI-EXTERNAL] ⏳ Waiting for ExternalMedia StasisStart for {call_id}...")
        await asyncio.wait_for(_external_media_ready[call_id].wait(), timeout=timeout_seconds)
        log.info(f"[ARI-EXTERNAL] ✅ ExternalMedia is ready for {call_id}")
        return True
    except asyncio.TimeoutError:
        log.error(f"[ARI-EXTERNAL] ❌ Timeout waiting for ExternalMedia StasisStart after {timeout_seconds}s for {call_id}")
        return False


async def register_call_channels(call_id: str, caller_channel_id: str, external_channel_id: str):
    """Register the caller and ExternalMedia channel IDs for a call"""
    async with _mapping_lock:
        _call_channel_mapping[call_id] = {
            'caller': caller_channel_id,
            'external': external_channel_id
        }
    log.info(f"[ARI-EXTERNAL] 📍 Registered channels for {call_id}: caller={caller_channel_id}, external={external_channel_id}")


async def get_caller_channel(call_id: str) -> Optional[str]:
    """Get the caller channel ID for a call"""
    async with _mapping_lock:
        mapping = _call_channel_mapping.get(call_id)
        return mapping.get('caller') if mapping else None


async def get_external_channel(call_id: str) -> Optional[str]:
    """Get the ExternalMedia channel ID for a call"""
    async with _mapping_lock:
        mapping = _call_channel_mapping.get(call_id)
        return mapping.get('external') if mapping else None


async def cleanup_call_mapping(call_id: str):
    """Clean up call channel mapping"""
    async with _mapping_lock:
        _call_channel_mapping.pop(call_id, None)
        _external_media_ready.pop(call_id, None)
    log.info(f"[ARI-EXTERNAL] 🗑️ Cleaned up mappings for {call_id}")


async def register_default_handlers():
    """
    Register the three critical event handlers for Stasis app
    
    This function:
    - Imports route_ari_event (avoid circular imports at module load)
    - Registers StasisStart, StasisEnd, ChannelDtmfReceived
    - Verifies all three handlers exist after registration
    - Logs the sorted list of registered handlers
    - Raises RuntimeError if any handler is missing
    
    Call this BEFORE the WebSocket connects to ensure handlers are ready
    
    Raises:
        RuntimeError: If any required handler fails to register
    """
    try:
        # Import here to avoid circular import at module load time
        from ..handlers.ari_event_handler import route_ari_event
        
        # Register the three critical event types
        # Each is a small async wrapper that calls route_ari_event
        
        async def handle_stasis_start(event: Dict[str, Any]) -> bool:
            return await route_ari_event("StasisStart", event)
        
        async def handle_stasis_end(event: Dict[str, Any]) -> bool:
            return await route_ari_event("StasisEnd", event)
        
        async def handle_channel_dtmf_received(event: Dict[str, Any]) -> bool:
            return await route_ari_event("ChannelDtmfReceived", event)
        
        async def handle_channel_state_change(event: Dict[str, Any]) -> bool:
            """
            Handle ChannelStateChange events to extract RTP endpoint from ExternalMedia
            
            When ExternalMedia channel is added to bridge, Asterisk sends ChannelStateChange
            with remote_ip and remote_port information. This passes that to media_service.
            """
            try:
                channel = event.get("channel", {})
                channel_id = channel.get("id", "unknown")
                
                # Extract the actual call_id from external-<call_id>
                if channel_id.startswith("external-"):
                    actual_call_id = channel_id[9:]  # Remove "external-" prefix
                    
                    # Check if channel has RTP information
                    if "remote_ip" in channel and "remote_port" in channel:
                        remote_ip = channel.get("remote_ip")
                        remote_port = channel.get("remote_port")
                        
                        log.info(f"[RTP-ENDPOINT] 📡 ExternalMedia RTP endpoint discovered:")
                        log.info(f"[RTP-ENDPOINT]    Channel: {channel_id}")
                        log.info(f"[RTP-ENDPOINT]    Call ID: {actual_call_id}")
                        log.info(f"[RTP-ENDPOINT]    Remote: {remote_ip}:{remote_port}")
                        
                        # Notify media_service of the RTP endpoint
                        from ..services.media_service import get_media_service
                        media_service = get_media_service()
                        if media_service:
                            media_session = await media_service.get_session(actual_call_id)
                            if media_session:
                                media_session.set_remote_endpoint(remote_ip, remote_port)
                                log.info(f"[RTP-ENDPOINT] ✅ Media session updated with RTP endpoint")
                            else:
                                log.warning(f"[RTP-ENDPOINT] ⚠️  Media session not found for {actual_call_id}")
                        else:
                            log.warning(f"[RTP-ENDPOINT] ⚠️  Media service not available")
                    
                    return True
            except Exception as e:
                log.error(f"[RTP-ENDPOINT] Error handling ChannelStateChange: {e}", exc_info=True)
            
            return False
        
        register_event_handler("StasisStart", handle_stasis_start)
        register_event_handler("StasisEnd", handle_stasis_end)
        register_event_handler("ChannelDtmfReceived", handle_channel_dtmf_received)
        register_event_handler("ChannelStateChange", handle_channel_state_change)
        
        # Verify all three are registered
        required_types = ["StasisStart", "StasisEnd", "ChannelDtmfReceived"]
        missing = [t for t in required_types if t not in _event_handlers]
        
        if missing:
            raise RuntimeError(f"[ARI-WS] ❌ Handler registration failed - missing: {missing}")
        
        # Log sorted list of registered handlers
        sorted_handlers = sorted(_event_handlers.keys())
        log.info(f"[ARI-WS] Handlers registered: {sorted_handlers}")
        
    except RuntimeError as e:
        log.error(str(e))
        raise
    except Exception as e:
        log.error(f"[ARI-WS] ❌ Failed to register default handlers: {e}", exc_info=True)
        raise


async def send_ari_command(channel_id: str, command: str, params: Optional[Dict] = None) -> tuple[bool, Dict[str, Any]]:
    """
    Send an ARI command to a channel
    
    Returns:
        tuple: (success: bool, response: Dict)
        - success=True only if HTTP status is 2xx
        - success=False for any other status
    """
    if not _ari_session or _ari_session.closed:
        log.error("[ARI] HTTP Session not initialized")
        return False, {}

    try:
        url = f"{ARI_URL}/ari/channels/{channel_id}/{command}"
        auth = aiohttp.BasicAuth(ARI_USER, ARI_PASS)
        timeout = aiohttp.ClientTimeout(total=ARI_HTTP_TIMEOUT_S)

        async with _ari_session.request(
            "POST", url,
            json=params,
            auth=auth,
            timeout=timeout
        ) as resp:
            log.debug(f"[ARI] POST /ari/channels/{channel_id}/{command} → {resp.status}")

            response_body = ""
            try:
                if resp.content_type == 'application/json':
                    response_body = await resp.json()
                else:
                    response_body = await resp.text()
            except:
                pass

            if 200 <= resp.status < 300:
                log.debug(f"[ARI] {command} succeeded on {channel_id}")
                return True, response_body if isinstance(response_body, dict) else {}

            error_msg = ""
            if isinstance(response_body, dict):
                error_msg = response_body.get("message", str(response_body))
            else:
                error_msg = str(response_body)

            log.error(f"[ARI] {command} FAILED on {channel_id}: HTTP {resp.status} - {error_msg}")
            return False, {"error": error_msg, "status": resp.status}

    except asyncio.TimeoutError:
        log.error(f"[ARI] {command} timeout on {channel_id}")
        return False, {"error": "timeout"}
    except Exception as e:
        log.error(f"[ARI] {command} exception on {channel_id}: {e}")
        return False, {"error": str(e)}


async def answer_channel(channel_id: str) -> bool:
    """Answer an incoming channel"""
    try:
        success, response = await send_ari_command(channel_id, "answer")
        if success:
            log.info(f"[ARI] ✅ Channel answered: {channel_id}")
            return True
        else:
            error_msg = response.get("error", "unknown error")
            log.error(f"[ARI] ❌ Answer FAILED on {channel_id}: {error_msg}")
            return False
    except Exception as e:
        log.error(f"[ARI] ❌ Answer exception on {channel_id}: {e}")
        return False


async def hangup_channel(channel_id: str, reason: str = "normal") -> bool:
    """
    Hangup a channel with idempotent behavior
    404 is EXPECTED if channel already hung up - treat as success
    """
    try:
        success, response = await send_ari_command(channel_id, "hangup")
        if success:
            log.info(f"[ARI] ✅ Channel hung up: {channel_id} (reason={reason})")
            return True
        else:
            error_msg = response.get("error", "unknown error")
            if "404" in str(error_msg) or "not found" in str(error_msg).lower():
                log.debug(f"[ARI] ✅ Channel already disconnected: {channel_id} (expected 404)")
                return True
            else:
                log.error(f"[ARI] ❌ Hangup FAILED on {channel_id}: {error_msg}")
                return False
    except Exception as e:
        log.error(f"[ARI] ❌ Hangup exception on {channel_id}: {e}")
        return False


async def create_bridge(bridge_type: str = "mixing") -> Optional[str]:
    """
    Create an Asterisk bridge for mixing audio
    
    PHASE 2 FIX:
    - Returns real bridge ID from response["id"]
    - Returns None on any error (never returns fake bridge name as ID)
    - Logs error details on failure
    
    Returns:
        Bridge ID if successful, None otherwise
    """
    try:
        bridge_data = {
            "type": bridge_type,
            "name": f"ai-bridge-{int(time.time() * 1000)}"
        }

        log.info(f"[ARI-BRIDGE] Creating {bridge_type} bridge: {bridge_data['name']}")

        response = await ari_request("POST", "/ari/bridges", payload=bridge_data)

        if response is None:
            log.error(f"[ARI-BRIDGE] ❌ Failed to create bridge: ARI request returned None")
            return None
        
        if "id" in response:
            bridge_id = response["id"]
            log.info(f"[ARI-BRIDGE] ✅ Successfully created bridge: {bridge_id}")
            return bridge_id
        else:
            log.error(f"[ARI-BRIDGE] ❌ Failed to create bridge: response has no 'id' field")
            log.error(f"[ARI-BRIDGE] Response keys: {list(response.keys()) if isinstance(response, dict) else 'not a dict'}")
            return None

    except Exception as e:
        log.error(f"[ARI-BRIDGE] ❌ Bridge creation exception: {e}")
        return None


async def get_bridge(bridge_id: str) -> Optional[Dict[str, Any]]:
    """Get bridge information"""
    try:
        response = await ari_request("GET", f"/ari/bridges/{bridge_id}")
        if response is None:
            log.debug(f"[ARI-BRIDGE] Bridge not found: {bridge_id}")
            return None
        return response
    except Exception as e:
        log.error(f"[ARI-BRIDGE] Error fetching bridge: {e}")
        return None


async def add_channel_to_bridge(bridge_id: str, channel_id: str, role: str = "participant") -> bool:
    """
    Add a channel to a bridge
    
    PHASE 2 FIX:
    - Returns True only when ari_request returns a non-None response
    - Returns False for None (error)
    - Uses query parameters as per ARI docs
    
    Returns:
        True if successful, False otherwise
    """
    try:
        # ARI docs: addChannel uses query parameters, not body
        response = await ari_request(
            "POST", 
            f"/ari/bridges/{bridge_id}/addChannel",
            params={
                "channel": channel_id,
                "role": role
            }
        )

        if response is not None:
            log.info(f"[ARI-BRIDGE] ✅ Added channel to bridge: {channel_id} → {bridge_id}")
            return True
        else:
            log.error(f"[ARI-BRIDGE] ❌ Failed to add channel to bridge")
            return False

    except Exception as e:
        log.error(f"[ARI-BRIDGE] ❌ add_channel_to_bridge exception: {e}")
        return False


async def create_external_media(call_id: str, rtp_ip: str, rtp_port: int, formats: str = "ulaw") -> Optional[Dict[str, Any]]:
    """
    Create an ExternalMedia channel for real-time RTP streaming
    
    PHASE 2 FIX:
    - Requires rtp_port > 0 (refuses port 0)
    - Returns response with "id" field on success
    - Returns None on any error (never fabricates a channel)
    - Uses query parameters as per ARI docs
    
    Args:
        call_id: Call ID (for unique identification)
        rtp_ip: Local RTP IP (where we receive/send audio)
        rtp_port: Local RTP port (must be > 0, allocated by caller)
        formats: Audio format ("ulaw", "alaw", "slin", "slin16")
    
    Returns:
        ExternalMedia response with channel_id, or None if failed
    """
    if rtp_port <= 0:
        log.error(f"[ARI-EXTERNAL-MEDIA] ❌ Invalid RTP port: {rtp_port} (must be > 0)")
        return None

    try:
        external_host = f"{rtp_ip}:{rtp_port}"
        channel_id = f"external-{call_id}"
        
        log.info(f"[ARI-EXTERNAL-MEDIA] Creating ExternalMedia channel for call: {call_id}")
        log.info(f"[ARI-EXTERNAL-MEDIA]    RTP Endpoint: {external_host}")
        log.info(f"[ARI-EXTERNAL-MEDIA]    Format: {formats}")
        log.info(f"[ARI-EXTERNAL-MEDIA]    Channel ID: {channel_id}")

        # ARI docs: externalMedia uses query parameters
        response = await ari_request(
            "POST",
            "/ari/channels/externalMedia",
            params={
                "app": STASIS_APP,
                "external_host": external_host,
                "format": formats,
                "channelId": channel_id
            }
        )

        if response is None:
            log.error(f"[ARI-EXTERNAL-MEDIA] ❌ Failed to create ExternalMedia: ARI request returned None")
            return None
        
        if "id" in response:
            channel_id_from_response = response["id"]
            log.info(f"[ARI-EXTERNAL-MEDIA] ✅ Successfully created: {channel_id_from_response}")
            return response
        else:
            log.error(f"[ARI-EXTERNAL-MEDIA] ❌ Failed: response has no 'id' field")
            log.error(f"[ARI-EXTERNAL-MEDIA] Response keys: {list(response.keys()) if isinstance(response, dict) else 'not a dict'}")
            return None

    except Exception as e:
        log.error(f"[ARI-EXTERNAL-MEDIA] ❌ Exception: {e}")
        return None


async def get_channel_variable(channel_id: str, name: str) -> Optional[str]:
    """Get a channel variable value"""
    try:
        response = await ari_request("GET", f"/ari/channels/{channel_id}/variable", params={"variable": name})
        if response is None:
            log.debug(f"[ARI] Variable not found: {channel_id}.{name}")
            return None
        return response.get("value")
    except Exception as e:
        log.error(f"[ARI] Error fetching variable: {e}")
        return None


async def delete_bridge(bridge_id: str) -> bool:
    """Delete a bridge (idempotent: 404 counts as success)"""
    try:
        response = await ari_request("DELETE", f"/ari/bridges/{bridge_id}")
        
        # 204 or other success = response is {}
        if response is not None or response == {}:
            log.info(f"[ARI-BRIDGE] ✅ Deleted bridge: {bridge_id}")
            return True
        else:
            # Only None indicates an error response
            log.warning(f"[ARI-BRIDGE] Bridge deletion failed: {bridge_id}")
            return False
    except Exception as e:
        log.error(f"[ARI-BRIDGE] Error deleting bridge: {e}")
        return False


async def allocate_rtp_port() -> Optional[int]:
    """Allocate an RTP port"""
    global _available_ports, _port_lock

    async with _port_lock:
        if _available_ports:
            port = _available_ports.pop()
            log.info(f"[RTP] Port allocated: {port} (available: {len(_available_ports)})")
            return port

        log.warning("[RTP] No ports available")
        return None


async def release_rtp_port(port: int):
    """Release an RTP port"""
    global _available_ports, _port_lock

    async with _port_lock:
        if port not in _available_ports:
            _available_ports.add(port)
            log.info(f"[RTP] Port released: {port} (available: {len(_available_ports)})")
        else:
            log.debug(f"[RTP] Port already in pool: {port}")


def get_ari_session() -> Optional[aiohttp.ClientSession]:
    """Get the global ARI HTTP session"""
    return _ari_session


def is_ari_websocket_connected() -> bool:
    """Check if WebSocket is connected"""
    global _ws_connection
    if _ws_connection is None:
        return False
    
    try:
        return not _ws_connection.closed
    except (AttributeError, AttributeError):
        try:
            return not _ws_connection.is_closed()
        except:
            return False
