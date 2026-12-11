"""
Audio Session Management
Manages language selection, locking, and state for individual call sessions
"""

import logging
import asyncio
from typing import Optional, Dict
from datetime import datetime

logger = logging.getLogger(__name__)

# Global dictionary to track audio sessions per call
_audio_sessions: Dict[str, 'AudioSession'] = {}


class AudioSession:
    """
    Manages audio and language state for a single call
    
    Key Features:
    - Language selection and locking
    - Audio input gating (mute/unmute)
    - Session state tracking
    """
    
    def __init__(self, call_id: str, language: str = "en"):
        """
        Initialize audio session for a call
        
        Args:
            call_id: Unique call identifier
            language: Initial language (default: 'en')
        """
        self.call_id = call_id
        self.language = language
        self.language_selected = False
        self.language_locked = False
        self.audio_input_gated = True  # Start with audio input gated (muted)
        self.created_at = datetime.utcnow()
        self.language_selected_at: Optional[datetime] = None
        
        # 🔥 FIX #9: Add asyncio.Lock to prevent race conditions on audio gate changes
        self.audio_gate_lock = asyncio.Lock()
        
        logger.info(f"[AudioSession] Created for {call_id}: language={language}, gated=True")
    
    def select_language(self, language: str) -> bool:
        """
        Select language for the call (can be changed before lock)
        
        Args:
            language: Language code ('en', 'hi', 'bn')
        
        Returns:
            True if successful, False if already locked
        """
        if self.language_locked:
            logger.warning(f"[AudioSession] Cannot change language for {self.call_id}: already locked ({self.language})")
            return False
        
        self.language = language
        self.language_selected = True
        self.language_selected_at = datetime.utcnow()
        
        logger.info(f"[AudioSession] Language selected for {self.call_id}: {language}")
        return True
    
    def lock_call_language(self, language: str) -> bool:
        """
        Lock language for the entire call (cannot be changed after this)
        
        Args:
            language: Language code to lock
        
        Returns:
            True if successful
        """
        if self.language_locked:
            logger.warning(f"[AudioSession] Language already locked for {self.call_id}: {self.language}")
            return False
        
        self.language = language
        self.language_locked = True
        self.language_selected = True
        self.language_selected_at = datetime.utcnow()
        
        # Ungate audio input when language is locked
        self.audio_input_gated = False
        
        logger.info(f"[AudioSession] 🔒 Language LOCKED for {self.call_id}: {language} (audio input unblocked)")
        return True
    
    def unlock_audio_input(self) -> bool:
        """
        Unblock audio input (after language is selected)
        
        Returns:
            True if successful
        """
        if self.audio_input_gated:
            self.audio_input_gated = False
            logger.info(f"[AudioSession] Audio input UNBLOCKED for {self.call_id}")
            return True
        
        logger.debug(f"[AudioSession] Audio input already unblocked for {self.call_id}")
        return True
    
    async def unlock_audio_input_atomic(self) -> bool:
        """
        🔥 FIX #9: Atomically unblock audio input using asyncio.Lock.
        
        Prevents race condition where multiple coroutines (DTMF handler + orchestrator)
        try to unblock audio simultaneously.
        
        Returns:
            True if successful
        """
        async with self.audio_gate_lock:
            if self.audio_input_gated:
                self.audio_input_gated = False
                logger.info(f"[AudioSession] 🔓 Audio input UNBLOCKED (atomic) for {self.call_id}")
                return True
            
            logger.debug(f"[AudioSession] Audio input already unblocked for {self.call_id}")
            return True
    
    def gate_audio_input(self) -> bool:
        """
        Block audio input (before language is selected)
        
        Returns:
            True if successful
        """
        if not self.audio_input_gated:
            self.audio_input_gated = True
            logger.info(f"[AudioSession] Audio input BLOCKED for {self.call_id}")
            return True
        
        logger.debug(f"[AudioSession] Audio input already blocked for {self.call_id}")
        return True
    
    async def gate_audio_input_atomic(self) -> bool:
        """
        🔥 FIX #9: Atomically block audio input using asyncio.Lock.
        
        Prevents race condition during TTS playback.
        
        Returns:
            True if successful
        """
        async with self.audio_gate_lock:
            if not self.audio_input_gated:
                self.audio_input_gated = True
                logger.info(f"[AudioSession] 🔒 Audio input BLOCKED (atomic) for {self.call_id}")
                return True
            
            logger.debug(f"[AudioSession] Audio input already blocked for {self.call_id}")
            return True
    
    def get_state(self) -> dict:
        """
        Get current session state
        
        Returns:
            Dictionary with session state
        """
        return {
            'call_id': self.call_id,
            'language': self.language,
            'language_selected': self.language_selected,
            'language_locked': self.language_locked,
            'audio_input_gated': self.audio_input_gated,
            'created_at': self.created_at.isoformat(),
            'language_selected_at': self.language_selected_at.isoformat() if self.language_selected_at else None,
            'duration_seconds': (datetime.utcnow() - self.created_at).total_seconds()
        }
    
    def __repr__(self) -> str:
        """String representation"""
        status = "🔒 LOCKED" if self.language_locked else ("✅ SELECTED" if self.language_selected else "⏳ PENDING")
        gated = "GATED" if self.audio_input_gated else "OPEN"
        return f"<AudioSession {self.call_id} lang={self.language} {status} audio={gated}>"


async def create_audio_session(call_id: str, language: str = "en") -> AudioSession:
    """
    Create a new audio session for a call
    
    Args:
        call_id: Unique call identifier
        language: Initial language
    
    Returns:
        AudioSession instance
    """
    global _audio_sessions
    
    session = AudioSession(call_id, language)
    _audio_sessions[call_id] = session
    
    logger.info(f"[AudioSession] 📝 Session created: {call_id}")
    return session


async def get_audio_session(call_id: str) -> Optional[AudioSession]:
    """
    Get audio session for a call
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        AudioSession instance or None if not found
    """
    global _audio_sessions
    
    session = _audio_sessions.get(call_id)
    
    if not session:
        logger.debug(f"[AudioSession] ⚠️ Session not found: {call_id}")
    
    return session


async def delete_audio_session(call_id: str) -> bool:
    """
    Delete audio session for a call (cleanup)
    
    Args:
        call_id: Unique call identifier
    
    Returns:
        True if deleted, False if not found
    """
    global _audio_sessions
    
    if call_id in _audio_sessions:
        del _audio_sessions[call_id]
        logger.info(f"[AudioSession] 🧹 Session deleted: {call_id}")
        return True
    
    logger.warning(f"[AudioSession] ⚠️ Session not found for deletion: {call_id}")
    return False


def get_all_sessions() -> Dict[str, AudioSession]:
    """
    Get all active audio sessions
    
    Returns:
        Dictionary of all sessions
    """
    global _audio_sessions
    return _audio_sessions.copy()


def get_session_count() -> int:
    """
    Get count of active audio sessions
    
    Returns:
        Number of active sessions
    """
    global _audio_sessions
    return len(_audio_sessions)


def get_sessions_summary() -> dict:
    """
    Get summary of all active sessions
    
    Returns:
        Summary dictionary
    """
    global _audio_sessions
    
    total_sessions = len(_audio_sessions)
    locked_sessions = sum(1 for s in _audio_sessions.values() if s.language_locked)
    selected_sessions = sum(1 for s in _audio_sessions.values() if s.language_selected)
    pending_sessions = total_sessions - selected_sessions
    
    language_counts = {}
    for session in _audio_sessions.values():
        lang = session.language
        language_counts[lang] = language_counts.get(lang, 0) + 1
    
    return {
        'total_active_sessions': total_sessions,
        'language_locked': locked_sessions,
        'language_selected': selected_sessions,
        'language_pending': pending_sessions,
        'languages': language_counts
    }
