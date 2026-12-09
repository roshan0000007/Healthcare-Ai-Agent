"""
Audio Conversion Pipeline for Voice Agent

PHASE 4 FIXES:
- Implement wav_to_ulaw_8k() - single converter for all audio
- Remove custom normalization and compression (use audioop only)
- Parse WAV headers with wave module
- Resample from 16kHz→8kHz using audioop.ratecv
- Encode with audioop.lin2ulaw
- Handle 20ms RTP frames (160 bytes at 8kHz)
"""

import io
import wave
import struct
import audioop
import logging
from typing import Optional

log = logging.getLogger(__name__)

RTP_FRAME_SIZE = 160  # 20ms at 8000 Hz = 160 samples = 160 bytes µ-law
RTP_SILENCE_BYTE = 0xFF  # µ-law silence (all bits set)


def wav_to_ulaw_8k(wav_bytes: bytes) -> bytes:
    """
    Convert WAV bytes to µ-law encoded audio at 8000 Hz
    
    PHASE 4 FIX:
    - Parse WAV header with wave module (require 16-bit mono PCM)
    - Detect and handle both 8000 and 16000 Hz sample rates
    - Resample from 16kHz→8kHz if needed using audioop.ratecv
    - Encode with audioop.lin2ulaw (no custom normalization)
    - Return µ-law bytes ready for RTP
    
    Args:
        wav_bytes: Complete WAV file bytes
        
    Returns:
        µ-law encoded audio (8-bit, 8000 Hz)
        
    Raises:
        ValueError: On format validation failures (clear errors, never guesses)
    """
    if not wav_bytes or len(wav_bytes) < 44:
        raise ValueError(f"WAV data too short: {len(wav_bytes)} bytes (minimum 44)")
    
    try:
        wav_file = io.BytesIO(wav_bytes)
        
        with wave.open(wav_file, 'rb') as wav:
            num_channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            frame_rate = wav.getframerate()
            num_frames = wav.getnframes()
            
            log.info(f"[AUDIO] WAV header: channels={num_channels}, width={sample_width}, rate={frame_rate}Hz, frames={num_frames}")
            
            # Validate format
            if num_channels != 1:
                raise ValueError(f"Expected mono (1 channel), got {num_channels}")
            
            if sample_width != 2:
                raise ValueError(f"Expected 16-bit (2 bytes), got {sample_width*8}-bit")
            
            if frame_rate not in (8000, 16000):
                raise ValueError(f"Expected 8000 or 16000 Hz, got {frame_rate}Hz")
            
            # Read PCM data
            pcm_data = wav.readframes(num_frames)
            if not pcm_data:
                raise ValueError("WAV has no audio frames")
            
            duration_ms = (num_frames / frame_rate) * 1000
            log.info(f"[AUDIO] ✅ WAV decoded: {len(pcm_data)} bytes, {duration_ms:.1f}ms @ {frame_rate}Hz")
    
    except wave.Error as e:
        raise ValueError(f"Invalid WAV file: {e}")
    
    # Resample 16kHz → 8kHz if needed
    if frame_rate == 16000:
        log.info(f"[AUDIO] Resampling 16kHz → 8kHz")
        try:
            # audioop.ratecv(data, width, nchannels, inrate, outrate, state)
            # Returns (converted_data, new_state)
            pcm_data, _ = audioop.ratecv(pcm_data, 2, 1, 16000, 8000, None)
            log.info(f"[AUDIO] ✅ Resampled: {len(pcm_data)} bytes")
        except Exception as e:
            raise ValueError(f"Resample failed: {e}")
    
    # Encode to µ-law
    try:
        # audioop.lin2ulaw(data, width) - encodes 16-bit PCM to 8-bit µ-law
        ulaw_data = audioop.lin2ulaw(pcm_data, 2)
        log.info(f"[AUDIO] ✅ Encoded µ-law: {len(ulaw_data)} bytes")
        return ulaw_data
    except Exception as e:
        raise ValueError(f"µ-law encoding failed: {e}")


def split_into_rtp_frames(audio_data: bytes, frame_size: int = RTP_FRAME_SIZE) -> list:
    """
    Split audio into 20ms RTP frames (160 bytes each at 8kHz)
    
    Args:
        audio_data: µ-law encoded audio
        frame_size: Bytes per frame (default 160 for 20ms @ 8kHz)
        
    Returns:
        List of frame bytes, last frame padded with 0xFF (silence) if needed
    """
    frames = []
    for i in range(0, len(audio_data), frame_size):
        frame = audio_data[i:i+frame_size]
        
        # Pad last frame if needed
        if len(frame) < frame_size:
            frame = frame + (RTP_SILENCE_BYTE.to_bytes(1, 'big') * (frame_size - len(frame)))
        
        frames.append(frame)
    
    return frames


def duration_seconds(audio_bytes: bytes, sample_rate: int = 8000) -> float:
    """
    Calculate audio duration in seconds
    
    Args:
        audio_bytes: µ-law encoded audio (1 byte = 1 sample @ 8kHz)
        sample_rate: Sample rate in Hz (default 8000)
        
    Returns:
        Duration in seconds
    """
    if sample_rate <= 0:
        return 0.0
    return len(audio_bytes) / sample_rate
