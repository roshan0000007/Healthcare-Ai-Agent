"""
STT Configuration
Defines STT provider settings and audio parameters
"""

import os
from enum import Enum
from dataclasses import dataclass
from typing import Optional


class STTProvider(str, Enum):
    """Supported STT providers"""
    SARVAM = "sarvam"
    GOOGLE = "google"
    AWS = "aws"
    AZURE = "azure"
    GROQ = "groq"


@dataclass
class STTConfig:
    """STT configuration"""
    
    # Provider settings
    provider: STTProvider = STTProvider.SARVAM
    api_key: Optional[str] = None
    
    # Model settings
    model: str = "saaras:v3"
    language: str = "en"
    sample_rate: int = 16000
    channels: int = 1
    
    # Audio settings
    audio_format: str = "wav"
    frame_duration_ms: int = 20
    buffer_size: int = 32000
    
    # Processing settings
    enable_vad: bool = True  # Voice Activity Detection
    vad_threshold: float = 0.5
    min_speech_duration_ms: int = 100
    max_silence_duration_ms: int = 500
    
    # Request settings
    timeout_seconds: int = 30
    max_retries: int = 3
    enable_interim_results: bool = True
    
    # Multilingual support
    language_detection: bool = True
    supported_languages: list = None
    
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
        
        # Set API key from environment if not provided
        if not self.api_key:
            if self.provider == STTProvider.SARVAM:
                self.api_key = os.getenv('SARVAM_API_KEY') or os.getenv('STT_API_KEY')
            elif self.provider == STTProvider.GOOGLE:
                self.api_key = os.getenv('GOOGLE_SPEECH_API_KEY')
            elif self.provider == STTProvider.AWS:
                self.api_key = os.getenv('AWS_ACCESS_KEY_ID')
            elif self.provider == STTProvider.AZURE:
                self.api_key = os.getenv('AZURE_SPEECH_KEY')
    
    def get_frame_size(self) -> int:
        """Get audio frame size in bytes
        
        Formula: sample_rate * channels * 2 (bytes per sample) * (frame_duration_ms / 1000)
        """
        return int(self.sample_rate * self.channels * 2 * (self.frame_duration_ms / 1000))
    
    def to_dict(self) -> dict:
        """Convert config to dictionary"""
        return {
            'provider': self.provider.value,
            'model': self.model,
            'language': self.language,
            'sample_rate': self.sample_rate,
            'channels': self.channels,
            'audio_format': self.audio_format,
            'frame_duration_ms': self.frame_duration_ms,
            'enable_vad': self.enable_vad,
            'enable_interim_results': self.enable_interim_results,
            'language_detection': self.language_detection,
        }


def get_default_stt_config(provider: STTProvider = None, language: str = 'en') -> STTConfig:
    """Get default STT configuration
    
    Args:
        provider: STT provider (defaults to SARVAM)
        language: Language code (defaults to 'en')
    
    Returns:
        STTConfig with defaults
    """
    if provider is None:
        provider_env = os.getenv('STT_PROVIDER', 'sarvam').lower()
        provider = STTProvider(provider_env)
    
    config = STTConfig(
        provider=provider,
        language=language,
        model=os.getenv('SARVAM_STT_MODEL', 'saaras:v3') if provider == STTProvider.SARVAM else 'default',
        sample_rate=int(os.getenv('STT_SAMPLE_RATE', '16000')),
        enable_vad=os.getenv('STT_VAD_ENABLED', 'true').lower() == 'true',
    )
    
    return config
