"""
Resource Tracker for Call Lifecycle
Tracks and cleans up allocated resources (RTP ports, media sessions, etc.)
"""

import logging
from typing import Dict, Set, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# PHASE 5: Resource tracking for cleanup
# Maps call_id -> allocated resources
_RESOURCE_REGISTRY: Dict[str, Dict[str, any]] = {}


def register_rtp_port(call_id: str, rtp_port: int, ip: str = "0.0.0.0") -> None:
    """
    Register an allocated RTP port for a call
    
    Args:
        call_id: Call identifier
        rtp_port: RTP port number allocated
        ip: IP address listening on
    """
    if call_id not in _RESOURCE_REGISTRY:
        _RESOURCE_REGISTRY[call_id] = {
            'rtp_ports': [],
            'media_sessions': [],
            'bridges': [],
            'created_at': datetime.utcnow().isoformat(),
        }
    
    _RESOURCE_REGISTRY[call_id]['rtp_ports'].append({
        'port': rtp_port,
        'ip': ip,
        'allocated_at': datetime.utcnow().isoformat(),
    })
    
    logger.info(f"[ResourceTracker] 📍 Registered RTP port: {call_id} → {ip}:{rtp_port}")


def register_media_session(call_id: str, session_id: str, external_media_id: str = None) -> None:
    """
    Register a media session for a call
    
    Args:
        call_id: Call identifier
        session_id: Media session identifier
        external_media_id: External media channel ID (from ARI)
    """
    if call_id not in _RESOURCE_REGISTRY:
        _RESOURCE_REGISTRY[call_id] = {
            'rtp_ports': [],
            'media_sessions': [],
            'bridges': [],
            'created_at': datetime.utcnow().isoformat(),
        }
    
    _RESOURCE_REGISTRY[call_id]['media_sessions'].append({
        'session_id': session_id,
        'external_media_id': external_media_id,
        'allocated_at': datetime.utcnow().isoformat(),
    })
    
    logger.info(f"[ResourceTracker] 🎙️ Registered media session: {call_id} → {session_id}")


def register_bridge(call_id: str, bridge_id: str) -> None:
    """
    Register a bridge created for a call
    
    Args:
        call_id: Call identifier
        bridge_id: Bridge identifier
    """
    if call_id not in _RESOURCE_REGISTRY:
        _RESOURCE_REGISTRY[call_id] = {
            'rtp_ports': [],
            'media_sessions': [],
            'bridges': [],
            'created_at': datetime.utcnow().isoformat(),
        }
    
    _RESOURCE_REGISTRY[call_id]['bridges'].append({
        'bridge_id': bridge_id,
        'allocated_at': datetime.utcnow().isoformat(),
    })
    
    logger.info(f"[ResourceTracker] 🌉 Registered bridge: {call_id} → {bridge_id}")


def get_resources(call_id: str) -> Optional[Dict[str, any]]:
    """
    Get all registered resources for a call
    
    Args:
        call_id: Call identifier
        
    Returns:
        Resource dictionary or None
    """
    return _RESOURCE_REGISTRY.get(call_id)


def clear_resources(call_id: str) -> bool:
    """
    Clear all resources for a call (should be called after cleanup)
    
    Args:
        call_id: Call identifier
        
    Returns:
        True if resources were cleared
    """
    if call_id in _RESOURCE_REGISTRY:
        resources = _RESOURCE_REGISTRY[call_id]
        
        # Log what was cleaned up
        rtp_count = len(resources.get('rtp_ports', []))
        session_count = len(resources.get('media_sessions', []))
        bridge_count = len(resources.get('bridges', []))
        
        logger.info(f"[ResourceTracker] 🧹 Clearing resources for {call_id}")
        logger.info(f"[ResourceTracker]    RTP ports: {rtp_count}")
        logger.info(f"[ResourceTracker]    Media sessions: {session_count}")
        logger.info(f"[ResourceTracker]    Bridges: {bridge_count}")
        
        del _RESOURCE_REGISTRY[call_id]
        return True
    
    return False


def cleanup_all() -> None:
    """
    Force cleanup of all registered resources (emergency cleanup)
    """
    logger.warning(f"[ResourceTracker] 🚨 Emergency cleanup: clearing {len(_RESOURCE_REGISTRY)} calls")
    
    for call_id in list(_RESOURCE_REGISTRY.keys()):
        clear_resources(call_id)
    
    logger.warning(f"[ResourceTracker] ✅ Emergency cleanup complete")
