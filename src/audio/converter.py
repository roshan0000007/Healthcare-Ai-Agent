"""
Audio Conversion Pipeline for Voice Agent

ASTERISK 20+ CODEC OPTIMIZATION:
- Support multiple codecs: G.722 (primary), ULAW, ALAW, Linear PCM, OPUS
- G.722 (16000 Hz, wideband) - PRIMARY CODEC for superior audio quality
- Dynamic resampling to match codec requirements
- Proper frame sizing per codec
- CentOS 9 + Asterisk 20+ native support
"""

import io
import wave
import struct
import audioop
import logging
from typing import Optional
from enum import Enum

log = logging.getLogger(__name__)

# Import codec configuration
from ..config import (
    AUDIO_CODEC, AUDIO_SAMPLE_RATE, AUDIO_FRAME_SIZE,
    PRIMARY_CODEC, PRIMARY_SAMPLE_RATE, PRIMARY_FRAME_SIZE,
    FALLBACK_CODEC_1, FALLBACK_SAMPLE_RATE_1, FALLBACK_FRAME_SIZE_1,
    FALLBACK_CODEC_2, FALLBACK_SAMPLE_RATE_2, FALLBACK_FRAME_SIZE_2,
    FALLBACK_CODEC_3, FALLBACK_SAMPLE_RATE_3, FALLBACK_FRAME_SIZE_3,
)

class AudioCodec(Enum):
    """Supported audio codecs for Asterisk 20+"""
    G722 = "g722"              # Wideband (16000 Hz), 320 bytes/frame
    ULAW = "ulaw"              # Narrowband (8000 Hz), 160 bytes/frame
    ALAW = "alaw"              # Narrowband (8000 Hz), 160 bytes/frame
    LINEAR16 = "slin16"        # Uncompressed linear (16000 Hz), 640 bytes/frame
    LINEAR8 = "slin"           # Uncompressed linear (8000 Hz), 160 bytes/frame
    OPUS = "opus"              # Variable bitrate (8-48000 Hz)

def get_codec_config(codec: str) -> dict:
    """
    Get codec configuration including sample rate, frame size, and RTP payload type
    
    Args:
        codec: Codec name ('g722', 'ulaw', 'alaw', 'slin16', 'opus', 'slin')
    
    Returns:
        Dictionary with codec parameters
    """
    codec_configs = {
        'g722': {
            'name': 'G.722',
            'sample_rate': 16000,
            'frame_size': 320,      # 20ms @ 16kHz = 320 bytes
            'bitrate': 64000,
            'rtp_payload': 9,
            'description': 'Wideband (G.722), 16kHz, 64kbps'
        },
        'ulaw': {
            'name': 'G.711 µ-law',
            'sample_rate': 8000,
            'frame_size': 160,      # 20ms @ 8kHz = 160 bytes
            'bitrate': 64000,
            'rtp_payload': 0,
            'description': 'Narrowband (PCMU), 8kHz, 64kbps'
        },
        'alaw': {
            'name': 'G.711 A-law',
            'sample_rate': 8000,
            'frame_size': 160,      # 20ms @ 8kHz = 160 bytes
            'bitrate': 64000,
            'rtp_payload': 8,
            'description': 'Narrowband (PCMA), 8kHz, 64kbps'
        },
        'slin16': {
            'name': 'Linear PCM 16-bit',
            'sample_rate': 16000,
            'frame_size': 640,      # 20ms @ 16kHz = 640 bytes (2 bytes/sample)
            'bitrate': 256000,
            'rtp_payload': 97,
            'description': 'Uncompressed linear, 16kHz, 256kbps'
        },
        'slin': {
            'name': 'Linear PCM 16-bit',
            'sample_rate': 8000,
            'frame_size': 160,      # 20ms @ 8kHz = 160 bytes (2 bytes/sample)
            'bitrate': 128000,
            'rtp_payload': 96,
            'description': 'Uncompressed linear, 8kHz, 128kbps'
        },
        'opus': {
            'name': 'OPUS',
            'sample_rate': 48000,
            'frame_size': 960,      # Variable, 20ms @ 48kHz = 960 samples
            'bitrate': 32000,       # Variable
            'rtp_payload': 111,
            'description': 'Modern, variable bitrate, 8-48kHz'
        }
    }
    
    return codec_configs.get(codec.lower(), codec_configs['g722'])


def wav_to_codec(wav_bytes: bytes, target_codec: str = None) -> bytes:
    """
    Convert WAV bytes to target codec format with dynamic resampling
    
    ASTERISK 20+ OPTIMIZATION:
    - Detects input WAV sample rate (8000 or 16000 Hz)
    - Resamples to target codec requirements
    - Encodes with proper compression
    - Returns frame-aligned audio
    
    Args:
        wav_bytes: Complete WAV file bytes
        target_codec: Target codec ('g722', 'ulaw', 'alaw', 'slin16', etc.)
                     Defaults to AUDIO_CODEC from config
    
    Returns:
        Codec-encoded audio bytes ready for RTP
        
    Raises:
        ValueError: On format validation failures
    """
    if target_codec is None:
        target_codec = AUDIO_CODEC
    
    if not wav_bytes or len(wav_bytes) < 44:
        raise ValueError(f"WAV data too short: {len(wav_bytes)} bytes (minimum 44)")
    
    codec_config = get_codec_config(target_codec)
    target_rate = codec_config['sample_rate']
    
    log.info(f"[CODEC] Converting to {codec_config['name']}: {codec_config['description']}")
    
    try:
        wav_file = io.BytesIO(wav_bytes)
        
        with wave.open(wav_file, 'rb') as wav:
            num_channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            frame_rate = wav.getframerate()
            num_frames = wav.getnframes()
            
            log.info(f"[CODEC] WAV source: channels={num_channels}, width={sample_width}, rate={frame_rate}Hz, frames={num_frames}")
            
            # Validate format
            if num_channels != 1:
                raise ValueError(f"Expected mono (1 channel), got {num_channels}")
            
            if sample_width != 2:
                raise ValueError(f"Expected 16-bit (2 bytes), got {sample_width*8}-bit")
            
            if frame_rate not in (8000, 16000, 32000, 48000):
                raise ValueError(f"Expected 8000, 16000, 32000, or 48000 Hz, got {frame_rate}Hz")
            
            # Read PCM data
            pcm_data = wav.readframes(num_frames)
            if not pcm_data:
                raise ValueError("WAV has no audio frames")
            
            duration_ms = (num_frames / frame_rate) * 1000
            log.info(f"[CODEC] ✅ WAV decoded: {len(pcm_data)} bytes, {duration_ms:.1f}ms @ {frame_rate}Hz")
    
    except wave.Error as e:
        raise ValueError(f"Invalid WAV file: {e}")
    
    # Resample if needed
    if frame_rate != target_rate:
        log.info(f"[CODEC] Resampling {frame_rate}Hz → {target_rate}Hz")
        try:
            pcm_data, _ = audioop.ratecv(pcm_data, 2, 1, frame_rate, target_rate, None)
            log.info(f"[CODEC] ✅ Resampled: {len(pcm_data)} bytes")
        except Exception as e:
            raise ValueError(f"Resample failed: {e}")
    
    # Encode with target codec
    if target_codec.lower() == 'g722':
        return _encode_g722(pcm_data)
    elif target_codec.lower() == 'ulaw':
        return _encode_ulaw(pcm_data)
    elif target_codec.lower() == 'alaw':
        return _encode_alaw(pcm_data)
    elif target_codec.lower() in ('slin16', 'slin'):
        # Linear PCM is not encoded, just return as-is
        return pcm_data
    elif target_codec.lower() == 'opus':
        return _encode_opus(pcm_data, target_rate)
    else:
        raise ValueError(f"Unsupported codec: {target_codec}")


def _encode_ulaw(pcm_data: bytes) -> bytes:
    """
    Encode 16-bit PCM to µ-law (G.711)
    
    Args:
        pcm_data: 16-bit PCM audio
        
    Returns:
        µ-law encoded audio (8-bit)
    """
    try:
        ulaw_data = audioop.lin2ulaw(pcm_data, 2)
        log.info(f"[CODEC-TX] ✅ Encoded µ-law: {len(ulaw_data)} bytes")
        return ulaw_data
    except Exception as e:
        raise ValueError(f"µ-law encoding failed: {e}")


def _encode_alaw(pcm_data: bytes) -> bytes:
    """
    Encode 16-bit PCM to A-law (G.711)
    
    Args:
        pcm_data: 16-bit PCM audio
        
    Returns:
        A-law encoded audio (8-bit)
    """
    try:
        alaw_data = audioop.lin2alaw(pcm_data, 2)
        log.info(f"[CODEC-TX] ✅ Encoded A-law: {len(alaw_data)} bytes")
        return alaw_data
    except Exception as e:
        raise ValueError(f"A-law encoding failed: {e}")


def _encode_g722(pcm_data: bytes) -> bytes:
    """
    Encode 16-bit PCM 16kHz to G.722 wideband codec
    
    G.722 encoding requires libg722 or similar codec library.
    For now, return raw PCM as G.722 requires external library.
    In production, integrate with:
    - ffmpeg (subprocess call)
    - libsndfile + g722
    - Asterisk codec modules
    
    Args:
        pcm_data: 16-bit PCM audio at 16kHz
        
    Returns:
        G.722 encoded audio (8-bit)
    """
    try:
        import subprocess
        
        # Attempt to encode using ffmpeg if available
        if _has_ffmpeg():
            log.info(f"[CODEC-TX] 🎵 Encoding G.722 with ffmpeg...")
            result = subprocess.run(
                [
                    'ffmpeg', '-f', 's16le', '-ar', '16000', '-ac', '1',
                    '-i', 'pipe:0',
                    '-c:a', 'adpcm_g722',
                    '-f', 'adpcm_g722',
                    'pipe:1'
                ],
                input=pcm_data,
                capture_output=True,
                timeout=5
            )
            
            if result.returncode == 0:
                log.info(f"[CODEC-TX] ✅ Encoded G.722: {len(result.stdout)} bytes")
                return result.stdout
            else:
                log.warning(f"[CODEC-TX] ⚠️  ffmpeg failed: {result.stderr.decode()}")
        
        # Fallback: Use raw PCM (not ideal but preserves audio quality)
        log.warning(f"[CODEC-TX] ⚠️  G.722 library not available, using raw linear PCM")
        log.warning(f"[CODEC-TX]    Install ffmpeg: apt-get install ffmpeg (CentOS 9)")
        return pcm_data
        
    except Exception as e:
        log.warning(f"[CODEC-TX] ⚠️  G.722 encoding error: {e}")
        log.warning(f"[CODEC-TX]    Falling back to raw linear PCM")
        return pcm_data


def _encode_opus(pcm_data: bytes, sample_rate: int) -> bytes:
    """
    Encode PCM to OPUS codec
    
    OPUS requires external library (libopusenc).
    This is a placeholder - requires proper integration.
    
    Args:
        pcm_data: PCM audio
        sample_rate: Input sample rate
        
    Returns:
        OPUS encoded audio
    """
    try:
        import subprocess
        
        if _has_ffmpeg():
            log.info(f"[CODEC-TX] 🎵 Encoding OPUS with ffmpeg...")
            result = subprocess.run(
                [
                    'ffmpeg', '-f', 's16le', '-ar', str(sample_rate), '-ac', '1',
                    '-i', 'pipe:0',
                    '-c:a', 'libopus',
                    '-b:a', '32k',
                    '-f', 'opus',
                    'pipe:1'
                ],
                input=pcm_data,
                capture_output=True,
                timeout=5
            )
            
            if result.returncode == 0:
                log.info(f"[CODEC-TX] ✅ Encoded OPUS: {len(result.stdout)} bytes")
                return result.stdout
        
        # Fallback
        log.warning(f"[CODEC-TX] ⚠️  OPUS encoding not available, using raw PCM")
        return pcm_data
        
    except Exception as e:
        log.warning(f"[CODEC-TX] ⚠️  OPUS encoding error: {e}")
        return pcm_data


def _has_ffmpeg() -> bool:
    """Check if ffmpeg is available"""
    try:
        import subprocess
        result = subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=2)
        return result.returncode == 0
    except:
        return False


# Backward compatibility
def wav_to_ulaw_8k(wav_bytes: bytes) -> bytes:
    """
    Backward compatibility wrapper for WAV to µ-law conversion
    
    Args:
        wav_bytes: WAV file bytes
        
    Returns:
        µ-law encoded audio
    """
    return wav_to_codec(wav_bytes, 'ulaw')


def split_into_rtp_frames(audio_data: bytes, codec: str = None, frame_size: int = None) -> list:
    """
    Split audio into codec-specific RTP frames
    
    ASTERISK 20+ OPTIMIZATION:
    - Automatic frame size detection from codec
    - Support for all codecs: G.722, ULAW, ALAW, Linear PCM, OPUS
    - Proper padding with silence frames
    
    Args:
        audio_data: Encoded audio data
        codec: Codec type ('g722', 'ulaw', 'alaw', 'slin16', etc.)
               Defaults to AUDIO_CODEC
        frame_size: Override frame size in bytes
                   Defaults to codec frame size
    
    Returns:
        List of frame bytes, last frame padded if needed
    """
    if codec is None:
        codec = AUDIO_CODEC
    
    if frame_size is None:
        codec_config = get_codec_config(codec)
        frame_size = codec_config['frame_size']
    
    # Get silence frame for padding
    if codec.lower() == 'g722' or codec.lower() == 'slin16':
        silence_byte = b'\x00'  # Zero for linear codecs
    elif codec.lower() == 'alaw':
        silence_byte = b'\x55'  # A-law silence
    else:
        silence_byte = b'\xff'  # µ-law silence (default)
    
    frames = []
    for i in range(0, len(audio_data), frame_size):
        frame = audio_data[i:i+frame_size]
        
        # Pad last frame if needed
        if len(frame) < frame_size:
            frame = frame + (silence_byte * (frame_size - len(frame)))
        
        frames.append(frame)
    
    log.debug(f"[CODEC] Split into {len(frames)} RTP frames ({frame_size} bytes each for {codec})")
    return frames


def duration_seconds(audio_bytes: bytes, codec: str = None, sample_rate: int = None) -> float:
    """
    Calculate audio duration in seconds
    
    ASTERISK 20+ OPTIMIZATION:
    - Automatic sample rate detection from codec
    - Support for all codec types
    
    Args:
        audio_bytes: Encoded audio
        codec: Codec type ('g722', 'ulaw', 'alaw', 'slin16', etc.)
               Defaults to AUDIO_CODEC
        sample_rate: Override sample rate in Hz
                    Defaults to codec sample rate
    
    Returns:
        Duration in seconds
    """
    if codec is None:
        codec = AUDIO_CODEC
    
    if sample_rate is None:
        codec_config = get_codec_config(codec)
        sample_rate = codec_config['sample_rate']
    
    if sample_rate <= 0:
        return 0.0
    
    # For compressed codecs, frame size is not 1:1 with samples
    if codec.lower() in ('g722', 'ulaw', 'alaw'):
        # 1 byte = 1 sample for compressed codecs at 8-16kHz
        num_samples = len(audio_bytes)
    else:
        # Linear PCM: 2 bytes per sample
        num_samples = len(audio_bytes) // 2
    
    return num_samples / sample_rate
