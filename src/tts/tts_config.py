"""
TTS Configuration
Defines TTS provider settings, voice parameters, and audio output formats
"""

import os
from enum import Enum
from dataclasses import dataclass
from typing import Optional, List, Dict


class TTSProvider(str, Enum):
    """Supported TTS providers"""
    SARVAM = "sarvam"
    GOOGLE = "google"
    AWS = "aws"
    AZURE = "azure"
    ELEVENLABS = "elevenlabs"


class TTSVoice(str, Enum):
    """Supported TTS voices (Sarvam)"""
    PRIYA = "priya"           # Female, friendly, natural
    ARJUN = "arjun"          # Male, professional
    ANJALI = "anjali"        # Female, calm
    VIKRAM = "vikram"        # Male, energetic
    MEERA = "meera"          # Female, formal
    ROHAN = "rohan"          # Male, casual


@dataclass
class TTSConfig:
    """TTS configuration"""
    
    # Provider settings
    provider: TTSProvider = TTSProvider.SARVAM
    api_key: Optional[str] = None
    
    # Voice settings - Aggressive Natural Agent (Fast, Confident, Real)
    voice: str = "priya"              # Female receptionist voice (friendly, professional)
    language: str = "en"              # Language code
    speaking_rate: float = 1.3        # 🔥 30% faster for natural agent (1.3x speed) (0.5 to 2.0)
    pitch: float = 0.15               # 🔥 Higher pitch for energetic, confident tone (+15%) (range: -0.5 to 0.5)
    volume: float = 1.2               # 🔥 20% louder for confident, prominent delivery (0.1 to 2.5)
    
    # Audio output settings
    sample_rate: int = 16000          # Hz (16000 for telephony)
    channels: int = 1                 # Mono
    audio_format: str = "wav"         # Format (wav, mp3, pcm)
    bit_depth: int = 16               # Bits per sample
    
    # Processing settings
    enable_ssml: bool = False          # Support SSML markup
    max_text_length: int = 500         # Max characters per request
    timeout_seconds: int = 30          # API timeout
    max_retries: int = 3               # Retry attempts
    
    # Multilingual support
    language_detection: bool = False   # Auto-detect language
    supported_languages: List[str] = None
    
    # Voice mapping per language - Healthcare Receptionist Voices
    voice_mapping: Dict[str, str] = None
    
    # Audio streaming
    enable_streaming: bool = True      # Stream audio chunks
    chunk_size: int = 1024            # Chunk size in bytes
    
    # 🏥 Healthcare Receptionist Settings
    warmth_enabled: bool = True        # Natural, warm tone
    pause_between_sentences: float = 0.3  # Natural pauses for clarity
    emphasis_enabled: bool = True      # Emphasize important words
    
    def __post_init__(self):
        """Initialize default values"""
        if self.supported_languages is None:
            self.supported_languages = [
                'en',      # English
                'hi',      # Hindi
                'bn',      # Bengali
                'ta',      # Tamil
                'te',      # Telugu
                'ml',      # Malayalam
                'kn',      # Kannada
                'mr',      # Marathi
                'gu',      # Gujarati
            ]
        
        if self.voice_mapping is None:
            # 🏥 Healthcare Receptionist Voice Mapping
            self.voice_mapping = {
                'en': 'priya',    # English - warm, professional female
                'hi': 'priya',    # Hindi - friendly, professional
                'bn': 'priya',    # Bengali - warm, clear
                'ta': 'priya',    # Tamil - friendly tone
                'te': 'priya',    # Telugu - professional
                'ml': 'priya',    # Malayalam - warm, natural
                'kn': 'priya',    # Kannada - friendly
                'mr': 'priya',    # Marathi - professional
                'gu': 'priya',    # Gujarati - warm tone
            }
        
        # Set API key from environment if not provided
        if not self.api_key:
            if self.provider == TTSProvider.SARVAM:
                self.api_key = os.getenv('SARVAM_API_KEY') or os.getenv('TTS_API_KEY')
            elif self.provider == TTSProvider.GOOGLE:
                self.api_key = os.getenv('GOOGLE_TTS_API_KEY')
            elif self.provider == TTSProvider.AWS:
                self.api_key = os.getenv('AWS_ACCESS_KEY_ID')
            elif self.provider == TTSProvider.AZURE:
                self.api_key = os.getenv('AZURE_SPEECH_KEY')
    
    def get_frame_size(self) -> int:
        """Get audio frame size in bytes for 20ms frames
        
        Formula: sample_rate * channels * (bit_depth/8) * (frame_duration_ms/1000)
        """
        frame_duration_ms = 20
        frame_size = int(self.sample_rate * self.channels * (self.bit_depth / 8) * (frame_duration_ms / 1000))
        return frame_size
    
    def to_dict(self) -> dict:
        """Convert config to dictionary"""
        return {
            'provider': self.provider.value,
            'voice': self.voice,
            'language': self.language,
            'sample_rate': self.sample_rate,
            'channels': self.channels,
            'audio_format': self.audio_format,
            'speaking_rate': self.speaking_rate,
            'pitch': self.pitch,
        }


def get_default_tts_config(provider: TTSProvider = None, language: str = 'en', voice: str = None) -> TTSConfig:
    """Get default TTS configuration
    
    Args:
        provider: TTS provider (defaults to SARVAM)
        language: Language code (defaults to 'en')
        voice: Voice name (defaults from language)
    
    Returns:
        TTSConfig with defaults
    """
    if provider is None:
        provider_env = os.getenv('TTS_PROVIDER', 'sarvam').lower()
        try:
            provider = TTSProvider(provider_env)
        except ValueError:
            provider = TTSProvider.SARVAM
    
    # Determine voice
    if voice is None:
        # Get voice from environment or use default
        voice_env = os.getenv('SARVAM_DEFAULT_VOICE', 'priya')
        voice = voice_env
    
    # Read and validate pitch parameter
    pitch_env = os.getenv('TTS_PITCH', '0.0')
    try:
        pitch_val = float(pitch_env)
        # Validate pitch is in Sarvam API range: -0.5 to 0.5
        if pitch_val < -0.5 or pitch_val > 0.5:
            print(f"[TTSConfig] WARNING: TTS_PITCH={pitch_val} is outside valid range (-0.5 to 0.5), clamping to 0.0")
            pitch_val = 0.0
    except ValueError:
        print(f"[TTSConfig] WARNING: TTS_PITCH='{pitch_env}' is not a valid float, using 0.0")
        pitch_val = 0.0
    
    config = TTSConfig(
        provider=provider,
        language=language,
        voice=voice,
        api_key=os.getenv('SARVAM_API_KEY') or os.getenv('TTS_API_KEY'),
        sample_rate=int(os.getenv('TTS_SAMPLE_RATE', '16000')),
        speaking_rate=float(os.getenv('TTS_SPEAKING_RATE', '1.3')),   # 🔥 1.3x speed (30% faster)
        pitch=pitch_val if pitch_val != 0.0 else 0.15,                # 🔥 +15% by default
        volume=float(os.getenv('TTS_VOLUME', '1.2')),                 # 🔥 1.2 (20% louder)
    )
    
    return config


def get_voice_for_language(language: str) -> str:
    """Get appropriate voice for language
    
    Args:
        language: Language code
    
    Returns:
        Voice name
    """
    voice_map = {
        'en': 'priya',    # English
        'hi': 'priya',    # Hindi  
        'bn': 'priya',    # Bengali
        'ta': 'priya',    # Tamil
        'te': 'priya',    # Telugu
        'ml': 'priya',    # Malayalam
        'kn': 'priya',    # Kannada
        'mr': 'priya',    # Marathi
        'gu': 'priya',    # Gujarati
    }
    
    return voice_map.get(language.lower(), 'priya')
