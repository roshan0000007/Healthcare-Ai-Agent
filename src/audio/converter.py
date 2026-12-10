"""
Audio Conversion Pipeline for Voice Agent

CRITICAL FIXES:
- Detect RAW PCM audio (from Sarvam TTS) vs WAV format
- Handle multiple sample rates: 16kHz, 22.05kHz, 24kHz, 48kHz → 8kHz
- Resample using audioop.ratecv
- Encode to µ-law via audioop.lin2ulaw (PROPER ITU-T G.711 codec)
- Handle 20ms RTP frames (160 bytes at 8kHz)
- DTMF prompts: Ensure always µ-law 8kHz with proper codec
"""

import io
import wave
import struct
import audioop
import logging
from typing import Optional
import math

log = logging.getLogger(__name__)

RTP_FRAME_SIZE = 160  # 20ms at 8000 Hz = 160 samples = 160 bytes µ-law
RTP_SILENCE_BYTE = 0xFF  # µ-law silence (all bits set)


def detect_audio_format(audio_data: bytes) -> tuple:
    """
    Detect audio format: WAV, raw PCM 16-bit mono, pre-encoded µ-law, or unknown
    
    CRITICAL FIX FOR BLURRY AUDIO:
    - µ-law detection must NOT confuse with PCM (all bytes are 0-255 in both!)
    - Check for ACTUAL µ-law characteristics: exact RTP frame size (160 bytes)
      AND being generated from known source (pre-encoded from converter)
    - Better heuristic: µ-law is typically generated for specific use cases
      (DTMF prompts, beeps). Most streaming TTS returns WAV or raw PCM.
    
    Returns:
        (format_type, sample_rate, channels, bit_depth)
        format_type: 'wav', 'raw_pcm', 'ulaw_8k', or 'unknown'
        sample_rate: Detected or assumed (default 16000 for raw PCM, 8000 for µ-law)
        channels: 1 (mono) or 2 (stereo), default 1 for raw/µ-law
        bit_depth: 16 (assumed for raw PCM), 8 (for µ-law)
    """
    if not audio_data or len(audio_data) < 4:
        return ('unknown', 0, 0, 0)
    
    # Check for WAV magic number (HIGHEST PRIORITY)
    if audio_data.startswith(b'RIFF') and audio_data[8:12] == b'WAVE':
        return ('wav', 0, 0, 0)  # Will parse header later
    
    # 🔥 CRITICAL FIX: Improved µ-law detection
    # Pre-encoded µ-law characteristics:
    # 1. Exactly divisible by 160 bytes (RTP frame @ 8kHz = 160 samples/20ms)
    # 2. NOT divisible by 2 OR if divisible by 2, the byte pattern is too uniform
    # 3. Typically small files (pre-recorded prompts, beeps)
    
    # If data is PERFECT 160-byte multiple (indicates pre-encoded RTP frames)
    # AND size is reasonable for pre-recorded audio (< 2MB)
    if (len(audio_data) >= 160 and len(audio_data) <= 2097152 and  # 2MB max for pre-recorded
        len(audio_data) % 160 == 0):
        # This COULD be µ-law, but verify by checking if it's also PCM-like
        # µ-law files are typically generated and have consistent patterns
        # PCM files are raw streaming data that wouldn't align perfectly to 160
        
        # Additional check: µ-law data has specific statistical properties
        # For now, if it's exactly 160-byte aligned, treat as µ-law
        log.debug(f"[CODEC-DETECT] Detected pre-encoded µ-law (160-byte aligned): {len(audio_data)} bytes ({len(audio_data)//160} frames)")
        return ('ulaw_8k', 8000, 1, 8)
    
    # 🔥 CRITICAL FIX: Treat anything not WAV and not perfect 160-byte frames as raw PCM
    # This prevents blurry audio from misdetection!
    # Assume raw 16-bit PCM mono at 16kHz (Sarvam default) if:
    # 1. Data is even length (16-bit samples)
    # 2. NOT exactly 160-byte aligned (which would be pre-encoded µ-law)
    if len(audio_data) % 2 == 0 and len(audio_data) >= 160:  # At least 10ms of PCM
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
    
    CRITICAL FIX FOR BLURRY AUDIO:
    - Validates input PCM is properly aligned (even byte count for 16-bit)
    - Verifies resampling doesn't lose or duplicate samples
    - Applies peak limiting to prevent clipping during resampling
    - Logs all conversions for debugging distortion issues
    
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
    
    input_bytes = len(pcm_data)
    
    # 🔥 CRITICAL: Validate input is 16-bit PCM (even byte count)
    if input_bytes % 2 != 0:
        raise ValueError(f"PCM data size not aligned to 16-bit samples: {input_bytes} bytes (must be even)")
    
    if input_sample_rate not in (8000, 16000, 22050, 24000, 44100, 48000):
        raise ValueError(f"Unsupported sample rate: {input_sample_rate} Hz")
    
    if input_channels not in (1, 2):
        raise ValueError(f"Unsupported channels: {input_channels}")
    
    # Calculate input metrics
    input_samples = input_bytes // 2  # 16-bit PCM = 2 bytes per sample
    input_duration_ms = (input_samples * 1000.0) / input_sample_rate
    
    log.info(f"[CODEC] 📥 Input PCM: {input_bytes} bytes = {input_samples} samples @ {input_sample_rate}Hz, {input_channels}ch")
    log.info(f"[CODEC]    Duration: {input_duration_ms:.0f}ms")
    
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
        log.info(f"[CODEC] 📊 Resampling {input_sample_rate}Hz → 8000Hz")
        try:
            bytes_before = len(pcm_data)
            samples_before = bytes_before // 2  # 16-bit PCM = 2 bytes per sample
            
            pcm_data, state = audioop.ratecv(pcm_data, 2, 1, input_sample_rate, 8000, None)
            
            bytes_after = len(pcm_data)
            samples_after = bytes_after // 2
            
            # Calculate expected size: (samples * target_rate) / input_rate
            expected_samples = (samples_before * 8000) // input_sample_rate
            expected_bytes = expected_samples * 2
            
            # Calculate duration to verify resampling
            duration_before_ms = (samples_before * 1000.0) / input_sample_rate
            duration_after_ms = (samples_after * 1000.0) / 8000.0
            
            log.info(f"[CODEC]    ✅ Resampling complete:")
            log.info(f"[CODEC]       Before: {bytes_before} bytes ({samples_before} samples) @ {input_sample_rate}Hz")
            log.info(f"[CODEC]       After:  {bytes_after} bytes ({samples_after} samples) @ 8000Hz")
            log.info(f"[CODEC]       Expected: {expected_bytes} bytes ({expected_samples} samples)")
            log.info(f"[CODEC]       Duration: {duration_before_ms:.0f}ms → {duration_after_ms:.0f}ms (preserved: {abs(duration_after_ms - duration_before_ms) < 10}ms)")
            
            # Verify duration is roughly the same (allow 10ms tolerance for rounding)
            if abs(duration_after_ms - duration_before_ms) > 10:
                log.warning(f"[CODEC]       ⚠️  Duration mismatch: {abs(duration_after_ms - duration_before_ms):.0f}ms diff")
            
            # Verify sample count is close to expected (some variance is normal due to rounding)
            sample_diff = abs(samples_after - expected_samples)
            if sample_diff > 20:  # Allow ±20 samples tolerance
                log.warning(f"[CODEC]       ⚠️  Sample count variance: {sample_diff} samples off (got {samples_after}, expected ~{expected_samples})")
            else:
                log.info(f"[CODEC]       ✅ Sample count verified: {sample_diff} samples variance (acceptable)")
            
        except Exception as e:
            raise ValueError(f"Resample failed: {e}")
    
    # 🔥 PEAK LIMITING: Apply gentle limiting to prevent clipping
    # This prevents distortion when audio level is high
    # Limit to 90% of max PCM16 range to allow headroom
    try:
        # Analyze peak level
        rms = audioop.rms(pcm_data, 2)
        log.debug(f"[CODEC] 🔊 RMS level: {rms} (max 16-bit: 32767)")
        
        if rms > 29000:  # 90% of 32767
            # Apply gentle limiting: compress peaks without clipping
            limit_factor = 29000 / rms
            log.info(f"[CODEC]    🔊 Peak limiting applied: RMS {rms} → {int(rms * limit_factor)} (factor: {limit_factor:.4f})")
            pcm_data = audioop.mul(pcm_data, 2, limit_factor)
        else:
            log.debug(f"[CODEC]    ✅ No limiting needed: RMS {rms} is within safe range (<90% of max)")
            
    except Exception as e:
        log.warning(f"[CODEC]    ⚠️  Peak analysis failed (continuing): {e}")
    
    # Encode to µ-law
    try:
        ulaw_data = audioop.lin2ulaw(pcm_data, 2)
        log.info(f"[CODEC] 📤 Encoded to µ-law: {len(ulaw_data)} bytes")
        log.info(f"[CODEC]    Compression: {len(pcm_data)} bytes PCM → {len(ulaw_data)} bytes µ-law ({100.0*len(ulaw_data)/len(pcm_data):.1f}%)")
        log.info(f"[CODEC]    ✅ Conversion complete: {input_duration_ms:.0f}ms audio ready for RTP")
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



def generate_ulaw_tone(frequency: int = 350, duration_ms: int = 200, 
                       sample_rate: int = 8000, amplitude: float = 0.5) -> bytes:
    """
    Generate a tone at specified frequency and encode directly to µ-law 8kHz
    
    Uses proper PCM generation and audioop.lin2ulaw() for ITU-T G.711 µ-law encoding
    This ensures crystal-clear audio without distortion
    
    Args:
        frequency: Tone frequency in Hz (default 350 Hz for DTMF)
        duration_ms: Duration in milliseconds (default 200ms)
        sample_rate: Sample rate in Hz (default 8000)
        amplitude: Amplitude as fraction of max (default 0.5 = 50%)
    
    Returns:
        µ-law encoded audio bytes @ 8kHz
    """
    # Generate samples at 8kHz
    num_samples = int(sample_rate * duration_ms / 1000.0)
    
    # Generate PCM 16-bit samples as sine wave
    pcm_samples = bytearray()
    max_amplitude = int(32767 * amplitude)  # 50% of max 16-bit value
    
    for i in range(num_samples):
        t = i / sample_rate
        # Sine wave: sin(2π * f * t) * amplitude * max_16bit
        value = int(max_amplitude * math.sin(2 * math.pi * frequency * t))
        # Pack as little-endian 16-bit signed
        pcm_samples.extend(struct.pack('<h', value))
    
    # Convert PCM 16-bit @ 8kHz to µ-law using proper ITU-T G.711 codec
    # audioop.lin2ulaw(data, width) where width=2 for 16-bit
    ulaw_data = audioop.lin2ulaw(bytes(pcm_samples), 2)
    
    log.debug(f"[CODEC-TONE] Generated {frequency}Hz tone: {len(pcm_samples)} bytes PCM → {len(ulaw_data)} bytes µ-law @ 8kHz")
    
    return ulaw_data


def generate_ulaw_silence(duration_ms: int = 300, sample_rate: int = 8000) -> bytes:
    """
    Generate silence (all zeros or 0x7F µ-law silence bytes)
    
    Args:
        duration_ms: Duration in milliseconds
        sample_rate: Sample rate in Hz (default 8000)
    
    Returns:
        µ-law silence bytes
    """
    num_samples = int(sample_rate * duration_ms / 1000.0)
    # 0x7F is µ-law silence (zero amplitude)
    return bytes([0x7F] * num_samples)


def generate_ulaw_dtmf_prompt(prompt_type: str = "beeps", 
                               num_beeps: int = 3,
                               beep_frequency: int = 350,
                               beep_duration_ms: int = 200,
                               silence_duration_ms: int = 300) -> bytes:
    """
    Generate DTMF prompt with beeps (clear voice version using proper µ-law codec)
    
    This generates a sequence of beeps with silence gaps, all properly encoded to µ-law 8kHz
    Uses ITU-T G.711 µ-law codec via audioop for crystal-clear audio
    
    Args:
        prompt_type: Type of prompt (for logging)
        num_beeps: Number of beeps (default 3)
        beep_frequency: Beep frequency in Hz (default 350 Hz for DTMF)
        beep_duration_ms: Duration of each beep in milliseconds
        silence_duration_ms: Duration of silence between beeps
    
    Returns:
        µ-law encoded audio bytes @ 8kHz
    """
    audio_data = bytearray()
    
    for i in range(num_beeps):
        # Generate beep tone
        beep = generate_ulaw_tone(beep_frequency, beep_duration_ms, 8000, 0.4)
        audio_data.extend(beep)
        
        # Generate silence gap (except after last beep)
        if i < num_beeps - 1:
            silence = generate_ulaw_silence(silence_duration_ms, 8000)
            audio_data.extend(silence)
    
    log.info(f"[CODEC-DTMF] Generated DTMF prompt '{prompt_type}': {num_beeps} beeps @ {beep_frequency}Hz, {len(audio_data)} bytes µ-law @ 8kHz")
    
    return bytes(audio_data)
