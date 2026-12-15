"""
Prompt Cache Manager

Pre-renders fixed bot phrases (opener, re-prompt, closing) per tenant, language, and voice
into 8 kHz µ-law audio files. Invalidates cache on content hash change.

Purpose: Eliminate TTS latency for fixed phrases during live calls by using cached audio.
Target: <100 ms cache lookup vs 1.5–2 s TTS synthesis.
"""

import hashlib
import json
import logging
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Dict, List
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class CachedPrompt:
    """Single cached prompt entry"""
    tenant_id: int
    language: str
    voice: str
    phrase_key: str  # e.g., "opener", "re_prompt", "closing"
    text: str
    audio_path: str  # Path to .µlaw file
    content_hash: str  # SHA256 of text
    created_at: str  # ISO timestamp
    duration_ms: int  # Audio duration


class PromptCacheManager:
    """Manages pre-rendered prompt audio cache"""

    # Fixed phrases keyed by phrase_key
    PHRASE_TEMPLATES = {
        "en": {
            "opener": "Welcome to Apollo Healthcare.",
            "menu": "Press 1 for English, 2 for Hindi, 3 for Bengali.",
            "re_prompt": "I didn't hear that. Can you repeat?",
            "closing": "Thank you. Your booking is confirmed.",
            "reroute": "Let me connect you with our reception team.",
            "desk_offer": "One moment, I'll transfer you to our team.",
            "thinking": "One moment please.",
            "error_fallback": "I'm having trouble processing that. Can you repeat?"
        },
        "hi": {
            "opener": "Apollo Healthcare में आपका स्वागत है।",
            "menu": "English के लिए 1, Hindi के लिए 2, Bengali के लिए 3 दबाएं।",
            "re_prompt": "मुझे सुनाई नहीं दिया। क्या आप दोबारा बता सकते हैं?",
            "closing": "धन्यवाद। आपकी बुकिंग की पुष्टि हो गई है।",
            "reroute": "मैं आपको हमारी रिसेप्शन टीम से जुड़वा देती हूँ।",
            "desk_offer": "एक पल, मैं आपको हमारी टीम को ट्रांसफर कर देती हूँ।",
            "thinking": "एक पल प्रतीक्षा करें।",
            "error_fallback": "मुझे इसे प्रोसेस करने में परेशानी हो रही है। क्या आप दोबारा बता सकते हैं?"
        },
        "bn": {
            "opener": "Apollo Healthcare-এ আপনাকে স্বাগতম।",
            "menu": "English-এর জন্য 1, Hindi-এর জন্য 2, Bengali-এর জন্য 3 চাপুন।",
            "re_prompt": "আমি শুনতে পাইনি। আপনি কি আবার বলতে পারেন?",
            "closing": "ধন্যবাদ। আপনার বুকিং নিশ্চিত করা হয়েছে।",
            "reroute": "আমাকে আপনাকে আমাদের রিসেপশন টিমের সাথে সংযুক্ত করতে দিন।",
            "desk_offer": "এক মুহূর্ত, আমি আপনাকে আমাদের টিমে স্থানান্তর করব।",
            "thinking": "এক মুহূর্ত অনুগ্রহ করুন।",
            "error_fallback": "আমি এটি প্রক্রিয়া করতে সমস্যা পাচ্ছি। আপনি কি আবার বলতে পারেন?"
        }
    }

    def __init__(self, cache_dir: str = "/tmp/apollo_prompt_cache", tts_manager=None):
        """
        Initialize cache manager

        Args:
            cache_dir: Directory to store cached audio files
            tts_manager: TTSManager instance for synthesis
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.tts_manager = tts_manager
        self.metadata_file = self.cache_dir / "cache_metadata.json"
        self.cache_index: Dict[str, CachedPrompt] = {}
        
        logger.info(f"[PromptCache] Initialized with cache_dir: {self.cache_dir}")
        
        # Load existing cache metadata
        self._load_metadata()

    def _load_metadata(self):
        """Load cache metadata from disk"""
        try:
            if self.metadata_file.exists():
                with open(self.metadata_file, 'r') as f:
                    data = json.load(f)
                    for key, entry in data.items():
                        self.cache_index[key] = CachedPrompt(**entry)
                logger.info(f"[PromptCache] Loaded {len(self.cache_index)} cached prompts")
            else:
                logger.info(f"[PromptCache] No existing cache metadata found")
        except Exception as e:
            logger.warning(f"[PromptCache] Failed to load metadata: {e}")
            self.cache_index = {}

    def _save_metadata(self):
        """Save cache metadata to disk"""
        try:
            with open(self.metadata_file, 'w') as f:
                data = {k: asdict(v) for k, v in self.cache_index.items()}
                json.dump(data, f, indent=2)
            logger.info(f"[PromptCache] Saved metadata for {len(self.cache_index)} prompts")
        except Exception as e:
            logger.error(f"[PromptCache] Failed to save metadata: {e}")

    def _get_cache_key(self, tenant_id: int, language: str, voice: str, phrase_key: str) -> str:
        """Generate cache key"""
        return f"{tenant_id}_{language}_{voice}_{phrase_key}"

    def _compute_hash(self, text: str) -> str:
        """Compute SHA256 hash of text"""
        return hashlib.sha256(text.encode()).hexdigest()

    def get_cached_audio(self, tenant_id: int, language: str, voice: str, phrase_key: str) -> Optional[bytes]:
        """
        Get cached audio for a phrase

        Args:
            tenant_id: Tenant ID
            language: Language code (en, hi, bn)
            voice: Voice name (shubh, arjun)
            phrase_key: Phrase key (opener, re_prompt, etc.)

        Returns:
            Audio bytes (µ-law @ 8kHz) or None if not cached
        """
        cache_key = self._get_cache_key(tenant_id, language, voice, phrase_key)
        
        if cache_key not in self.cache_index:
            logger.debug(f"[PromptCache] Cache miss: {cache_key}")
            return None
        
        cached = self.cache_index[cache_key]
        
        # Check if file exists
        if not os.path.exists(cached.audio_path):
            logger.warning(f"[PromptCache] Cache file missing: {cached.audio_path}")
            del self.cache_index[cache_key]
            return None
        
        try:
            with open(cached.audio_path, 'rb') as f:
                audio_bytes = f.read()
            logger.debug(f"[PromptCache] Cache hit: {cache_key} ({len(audio_bytes)} bytes)")
            return audio_bytes
        except Exception as e:
            logger.error(f"[PromptCache] Failed to read cache file: {e}")
            return None

    async def cache_prompt(self, tenant_id: int, language: str, voice: str, phrase_key: str, 
                          text: str, audio_data: bytes, duration_ms: int) -> bool:
        """
        Cache a prompt with its pre-rendered audio

        Args:
            tenant_id: Tenant ID
            language: Language code
            voice: Voice name
            phrase_key: Phrase key
            text: Original text
            audio_data: Pre-rendered audio (µ-law @ 8kHz)
            duration_ms: Audio duration

        Returns:
            True if cached successfully
        """
        cache_key = self._get_cache_key(tenant_id, language, voice, phrase_key)
        content_hash = self._compute_hash(text)
        
        # Generate audio filename
        audio_filename = f"{cache_key}.ulaw"
        audio_path = str(self.cache_dir / audio_filename)
        
        try:
            # Write audio file
            with open(audio_path, 'wb') as f:
                f.write(audio_data)
            
            # Update cache index
            cached = CachedPrompt(
                tenant_id=tenant_id,
                language=language,
                voice=voice,
                phrase_key=phrase_key,
                text=text,
                audio_path=audio_path,
                content_hash=content_hash,
                created_at=datetime.utcnow().isoformat(),
                duration_ms=duration_ms
            )
            self.cache_index[cache_key] = cached
            
            # Save metadata
            self._save_metadata()
            
            logger.info(f"[PromptCache] Cached {cache_key}: {len(audio_data)} bytes, {duration_ms}ms")
            return True
        
        except Exception as e:
            logger.error(f"[PromptCache] Failed to cache prompt: {e}")
            return False

    async def invalidate_cache_for_tenant(self, tenant_id: int) -> int:
        """
        Invalidate all cached prompts for a tenant (after greeting/prompt update)

        Args:
            tenant_id: Tenant ID

        Returns:
            Number of invalidated entries
        """
        keys_to_delete = [k for k in self.cache_index.keys() if k.startswith(f"{tenant_id}_")]
        
        for key in keys_to_delete:
            cached = self.cache_index[key]
            try:
                os.remove(cached.audio_path)
                logger.debug(f"[PromptCache] Deleted cache file: {cached.audio_path}")
            except Exception as e:
                logger.warning(f"[PromptCache] Failed to delete cache file: {e}")
            
            del self.cache_index[key]
        
        self._save_metadata()
        logger.info(f"[PromptCache] Invalidated {len(keys_to_delete)} prompts for tenant {tenant_id}")
        return len(keys_to_delete)

    async def build_cache_for_tenant(self, tenant_id: int, languages: List[str] = None, 
                                    voices: List[str] = None) -> Dict[str, bool]:
        """
        Pre-render and cache all fixed phrases for a tenant

        Args:
            tenant_id: Tenant ID
            languages: Languages to cache (default: en, hi, bn)
            voices: Voices to cache (default: shubh)

        Returns:
            Dictionary of cache_key → success
        """
        if not self.tts_manager:
            logger.error("[PromptCache] TTS manager not available, cannot build cache")
            return {}
        
        languages = languages or ["en", "hi", "bn"]
        voices = voices or ["shubh"]
        
        results = {}
        
        for language in languages:
            if language not in self.PHRASE_TEMPLATES:
                logger.warning(f"[PromptCache] Unknown language: {language}")
                continue
            
            phrases = self.PHRASE_TEMPLATES[language]
            
            for voice in voices:
                for phrase_key, text in phrases.items():
                    cache_key = self._get_cache_key(tenant_id, language, voice, phrase_key)
                    
                    # Check if already cached with same content
                    if cache_key in self.cache_index:
                        content_hash = self._compute_hash(text)
                        if self.cache_index[cache_key].content_hash == content_hash:
                            logger.debug(f"[PromptCache] {cache_key} already cached with same content")
                            results[cache_key] = True
                            continue
                    
                    # Synthesize
                    try:
                        result = await self.tts_manager.synthesize_response(
                            call_id=f"cache_build_{tenant_id}",
                            text=text,
                            language=language,
                            voice=voice
                        )
                        
                        if result and result.audio_data:
                            # Cache the audio
                            cached = await self.cache_prompt(
                                tenant_id=tenant_id,
                                language=language,
                                voice=voice,
                                phrase_key=phrase_key,
                                text=text,
                                audio_data=result.audio_data,
                                duration_ms=result.duration_ms
                            )
                            results[cache_key] = cached
                            logger.info(f"[PromptCache] ✅ Built cache: {cache_key}")
                        else:
                            logger.error(f"[PromptCache] ❌ TTS failed for {cache_key}")
                            results[cache_key] = False
                    
                    except Exception as e:
                        logger.error(f"[PromptCache] ❌ Error building cache for {cache_key}: {e}")
                        results[cache_key] = False
        
        logger.info(f"[PromptCache] Build complete: {sum(results.values())}/{len(results)} success")
        return results

    def get_cache_stats(self, tenant_id: int = None) -> Dict:
        """Get cache statistics"""
        if tenant_id:
            entries = [v for k, v in self.cache_index.items() if k.startswith(f"{tenant_id}_")]
        else:
            entries = list(self.cache_index.values())
        
        total_bytes = sum(os.path.getsize(e.audio_path) for e in entries if os.path.exists(e.audio_path))
        
        return {
            "tenant_id": tenant_id,
            "total_entries": len(entries),
            "total_bytes": total_bytes,
            "total_mb": round(total_bytes / (1024 * 1024), 2),
            "entries": [asdict(e) for e in entries]
        }


# Global instance
_prompt_cache_manager: Optional[PromptCacheManager] = None


def get_prompt_cache_manager() -> PromptCacheManager:
    """Get or create global cache manager"""
    global _prompt_cache_manager
    
    if _prompt_cache_manager is None:
        _prompt_cache_manager = PromptCacheManager()
    
    return _prompt_cache_manager


def init_prompt_cache_manager(tts_manager) -> PromptCacheManager:
    """Initialize global cache manager with TTS manager"""
    global _prompt_cache_manager
    
    _prompt_cache_manager = PromptCacheManager(tts_manager=tts_manager)
    return _prompt_cache_manager
