"""
Audio Conversion Pipeline for Voice Agent

CRITICAL FIXES:
- Detect RAW PCM audio (from Sarvam TTS) vs WAV format
- Handle multiple sample rates: 16kHz, 22.05kHz, 24kHz, 48kHz → 8kHz
- Resample using audioop.ratecv
- Encode to µ-law via audioop.lin2ulaw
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


def detect_audio_format(audio_data: bytes) -> tuple:
    """
    Detect audio format: WAV, raw PCM 16-bit mono, or unknown
    
    Returns:
        (format_type, sample_rate, channels, bit_depth)
        format_type: 'wav', 'raw_pcm', or 'unknown'
        sample_rate: Detected or assumed (default 16000 for raw PCM)
        channels: 1 (mono) or 2 (stereo), default 1 for raw
        bit_depth: 16 (assumed for raw PCM)
    """
    if not audio_data or len(audio_data) < 4:
        return ('unknown', 0, 0, 0)
    
    # Check for WAV magic number
    if audio_data.startswith(b'RIFF') and audio_data[8:12] == b'WAVE':
        return ('wav', 0, 0, 0)  # Will parse header later
    
    # Heuristic: if data looks like PCM (reasonable size, even length for 16-bit)
    # Assume raw 16-bit PCM mono at 16kHz (Sarvam default)
    if len(audio_data) % 2 == 0 and len(audio_data) >= 160:  # At least 10ms
        return ('raw_pcm', 16000, 1, 16)  # Assume 16kHz mono 16-bit
    
    return ('unknown', 0, 0, 0)


def pcm16_to_ulaw_8k(pcm_data: bytes, input_sample_rate: int = 16000, 
                      input_channels: int = 1) -> bytes:
    """
    Convert raw 16-bit PCM to µ-law at 8000 Hz
    
    CRITICAL: Handles multiple input sample rates from TTS providers:
    - Sarvam: 16000 Hz (default)
    - Google: 24000 Hz, 48000 Hz
    - AWS: 16000 Hz, 22050 Hz
    
    PEAK LIMITING: Applies gentle limiting to prevent clipping/distortion
    during resampling when input sample rate differs from output.
    
    Args:
        pcm_data: Raw 16-bit PCM audio (little-endian or native)
        input_sample_rate: Input sample rate (Hz)
        input_channels: 1 (mono) or 2 (stereo)
    
    Returns:
        µ-law encoded audio at 8000 Hz, mono
        
    Raises:
        ValueError: On invalid format
    """
    if not pcm_data:
        raise ValueError("No PCM data to convert")
    
    if len(pcm_data) % 2 != 0:
        raise ValueError(f"PCM data size not aligned to 16-bit samples: {len(pcm_data)} bytes")
    
    if input_sample_rate not in (8000, 16000, 22050, 24000, 44100, 48000):
        raise ValueError(f"Unsupported sample rate: {input_sample_rate} Hz")
    
    if input_channels not in (1, 2):
        raise ValueError(f"Unsupported channels: {input_channels}")
    
    log.info(f"[CODEC] Converting raw PCM: {len(pcm_data)} bytes, {input_sample_rate}Hz, {input_channels}ch → 8000Hz mono µ-law")
    
    # If stereo, convert to mono (mix channels)
    if input_channels == 2:
        log.info(f"[CODEC] Converting stereo → mono")
        try:
            pcm_data = audioop.tomono(pcm_data, 2, 1, 1)  # 1=left channel weight, 1=right weight (mix equally)
            log.info(f"[CODEC]    Stereo to mono: {len(pcm_data)} bytes")
        except Exception as e:
            raise ValueError(f"Stereo to mono conversion failed: {e}")
    
    # Resample to 8000 Hz if needed
    if input_sample_rate != 8000:
        log.info(f"[CODEC] Resampling {input_sample_rate}Hz → 8000Hz")
        try:
            pcm_data, state = audioop.ratecv(pcm_data, 2, 1, input_sample_rate, 8000, None)
            original_duration_ms = (len(pcm_data) * 1000 / 2) / input_sample_rate  # Before resample
            new_duration_ms = (len(pcm_data) * 1000 / 2) / 8000  # After resample
            log.info(f"[CODEC]    Resampling complete: {len(pcm_data)} bytes, ratio maintained")
        except Exception as e:
            raise ValueError(f"Resample failed: {e}")
    
    # 🔥 PEAK LIMITING: Apply gentle limiting to prevent clipping
    # This prevents distortion when audio level is high
    # Limit to 90% of max PCM16 range to allow headroom
    try:
        # Analyze peak level
        rms = audioop.rms(pcm_data, 2)
        log.debug(f"[CODEC] RMS level: {rms} (max 16-bit: 32767)")
        
        if rms > 29000:  # 90% of 32767
            # Apply gentle limiting: compress peaks without clipping
            limit_factor = 29000 / rms
            log.info(f"[CODEC] 🔊 Peak limiting applied: RMS {rms} → {int(rms * limit_factor)} (factor: {limit_factor:.3f})")
            pcm_data = audioop.mul(pcm_data, 2, limit_factor)
        else:
            log.debug(f"[CODEC] No limiting needed: RMS {rms} is within safe range")
            
    except Exception as e:
        log.warning(f"[CODEC] ⚠️  Peak analysis failed (continuing): {e}")
    
    # Encode to µ-law
    try:
        ulaw_data = audioop.lin2ulaw(pcm_data, 2)
        log.info(f"[CODEC] ✅ Encoded to µ-law: {len(ulaw_data)} bytes")
        log.info(f"[CODEC]    Compression: {len(pcm_data)} → {len(ulaw_data)} bytes ({100*len(ulaw_data)/len(pcm_data):.1f}%)")
        return ulaw_data
    except Exception as e:
        raise ValueError(f"µ-law encoding failed: {e}")


def wav_to_ulaw_8k(wav_bytes: bytes) -> bytes:
    """
    Convert WAV or raw PCM bytes to µ-law encoded audio at 8000 Hz
    
    CRITICAL FIX:
    - Detects both WAV (RIFF header) and raw PCM (from Sarvam TTS)
    - Handles multiple sample rates: 8000, 16000, 22050, 24000, 44100, 48000 Hz
    - Resamples to 8000 Hz if needed
    - Encodes to µ-law via audioop.lin2ulaw
    - Returns µ-law bytes ready for RTP
    
    Args:
        wav_bytes: WAV file bytes OR raw 16-bit PCM audio
        
    Returns:
        µ-law encoded audio (8-bit, 8000 Hz)
        
    Raises:
        ValueError: On format validation failures
    """
    if not wav_bytes or len(wav_bytes) < 4:
        raise ValueError(f"Audio data too short: {len(wav_bytes) if wav_bytes else 0} bytes")
    
    # Detect format
    format_type, hint_rate, hint_ch, hint_depth = detect_audio_format(wav_bytes)
    
    log.info(f"[CODEC-INPUT] Detected format: {format_type} ({len(wav_bytes)} bytes)")
    
    if format_type == 'wav':
        # Parse WAV header and extract PCM
        try:
            wav_file = io.BytesIO(wav_bytes)
            
            with wave.open(wav_file, 'rb') as wav:
                num_channels = wav.getnchannels()
                sample_width = wav.getsampwidth()
                frame_rate = wav.getframerate()
                num_frames = wav.getnframes()
                
                log.info(f"[CODEC-INPUT] WAV header: channels={num_channels}, width={sample_width}, rate={frame_rate}Hz, frames={num_frames}")
                
                # Validate format
                if num_channels not in (1, 2):
                    raise ValueError(f"Expected mono (1) or stereo (2), got {num_channels}")
                
                if sample_width != 2:
                    raise ValueError(f"Expected 16-bit (2 bytes), got {sample_width*8}-bit")
                
                if frame_rate not in (8000, 16000, 22050, 24000, 44100, 48000):
                    raise ValueError(f"Unsupported sample rate: {frame_rate}Hz")
                
                # Read PCM data
                pcm_data = wav.readframes(num_frames)
                if not pcm_data:
                    raise ValueError("WAV has no audio frames")
                
                duration_ms = (num_frames / frame_rate) * 1000
                log.info(f"[CODEC-INPUT] ✅ WAV decoded: {len(pcm_data)} bytes, {duration_ms:.0f}ms @ {frame_rate}Hz")
                
                # Convert PCM to µ-law
                return pcm16_to_ulaw_8k(pcm_data, frame_rate, num_channels)
        
        except wave.Error as e:
            raise ValueError(f"Invalid WAV file: {e}")
    
    elif format_type == 'raw_pcm':
        # Raw 16-bit PCM (assume 16kHz mono from Sarvam)
        log.info(f"[CODEC-INPUT] ✅ Detected raw PCM: assuming 16000Hz, 1ch, 16-bit")
        return pcm16_to_ulaw_8k(wav_bytes, input_sample_rate=16000, input_channels=1)
    
    else:
        # Try to treat as raw PCM and infer parameters
        log.warning(f"[CODEC-INPUT] ⚠️  Unknown format, trying raw PCM conversion...")
        try:
            return pcm16_to_ulaw_8k(wav_bytes, input_sample_rate=16000, input_channels=1)
        except ValueError as e:
            raise ValueError(f"Could not parse audio: not WAV, not valid PCM: {e}")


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
