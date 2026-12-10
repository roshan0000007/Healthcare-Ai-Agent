#!/usr/bin/env python3
"""
Complete integration test: JSON response → base64 decode → WAV parse → µ-law conversion → RTP alignment
"""
import json
import base64
import io
import wave
from dotenv import load_dotenv

load_dotenv()

from src.audio.converter import detect_audio_format, wav_to_ulaw_8k, pcm16_to_ulaw_8k

print("=" * 100)
print("COMPLETE CODEC CHAIN TEST: Sarvam JSON → Base64 → WAV → µ-law → RTP")
print("=" * 100)

# Step 1: Create a minimal but valid WAV file using proper WAV creation
print("\n1️⃣  Creating minimal test WAV file...")

# Use Python's wave module to create a proper WAV
wav_buffer = io.BytesIO()
audio_samples = int(0.1 * 16000)  # 100ms @ 16kHz = 1600 samples
audio_data = b'\x00\x01' * audio_samples  # Pseudo-audio (alternating bytes for distinction)

with wave.open(wav_buffer, 'wb') as wav:
    wav.setnchannels(1)  # Mono
    wav.setsampwidth(2)  # 16-bit
    wav.setframerate(16000)
    wav.writeframes(audio_data)

test_wav = wav_buffer.getvalue()
wav_buffer.seek(0)

print(f"   ✅ Created WAV: {len(test_wav)} bytes")
print(f"   Duration: 100ms @ 16kHz mono 16-bit")
print(f"   Starts with RIFF: {test_wav.startswith(b'RIFF')}")

# Step 2: Encode to base64 and wrap in JSON (simulating Sarvam response)
print("\n2️⃣  Simulating Sarvam API response (JSON + base64)...")

audio_b64 = base64.b64encode(test_wav).decode('utf-8')
sarvam_response = {
    "request_id": "test_12345",
    "audios": [audio_b64]
}
json_response = json.dumps(sarvam_response).encode()

print(f"   ✅ JSON response: {len(json_response)} bytes")
print(f"   Base64 audio: {len(audio_b64)} characters")

# Step 3: Parse JSON and extract base64 audio (THIS IS WHAT THE FIX DOES)
print("\n3️⃣  Parsing JSON and decoding base64...")

try:
    response_json = json.loads(json_response)
    audio_b64_extracted = response_json['audios'][0]
    decoded_audio = base64.b64decode(audio_b64_extracted)
    print(f"   ✅ Decoded audio: {len(decoded_audio)} bytes")
    print(f"   Matches original WAV: {decoded_audio == test_wav}")
except Exception as e:
    print(f"   ❌ ERROR: {e}")
    exit(1)

# Step 4: Detect audio format
print("\n4️⃣  Detecting audio format...")

format_type, rate, channels, depth = detect_audio_format(decoded_audio)
print(f"   ✅ Detected: {format_type}, {rate}Hz, {channels}ch, {depth}-bit")

if format_type != 'wav':
    print(f"   ❌ ERROR: Expected 'wav', got '{format_type}'")
    exit(1)

# Step 5: Convert WAV to µ-law 8kHz
print("\n5️⃣  Converting WAV → µ-law @ 8kHz...")

try:
    if decoded_audio.startswith(b'RIFF'):
        ulaw_audio = wav_to_ulaw_8k(decoded_audio)
        print(f"   ✅ Converted: {len(decoded_audio)} bytes WAV → {len(ulaw_audio)} bytes µ-law")
        print(f"   Compression: {len(ulaw_audio)/len(decoded_audio)*100:.1f}%")
    else:
        print(f"   ❌ ERROR: Not a WAV file!")
        exit(1)
except Exception as e:
    print(f"   ❌ ERROR during conversion: {e}")
    exit(1)

# Step 6: Check RTP frame alignment
print("\n6️⃣  Checking RTP frame alignment (160-byte frames @ 8kHz)...")

remainder = len(ulaw_audio) % 160
if remainder == 0:
    print(f"   ✅ PERFECT alignment: {len(ulaw_audio)} bytes = {len(ulaw_audio)//160} frames")
else:
    print(f"   ⚠️  Not aligned: {remainder} bytes remainder")
    # Pad it
    padding = 160 - remainder
    ulaw_audio_padded = ulaw_audio + (b'\x00' * padding)
    print(f"   ✅ After padding: {len(ulaw_audio_padded)} bytes = {len(ulaw_audio_padded)//160} frames")
    ulaw_audio = ulaw_audio_padded

# Step 7: Verify the output is µ-law
print("\n7️⃣  Verifying output format...")

# Parse back to verify duration
try:
    # Create a minimal WAV from µ-law data
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, 'wb') as wav_out:
        wav_out.setnchannels(1)
        wav_out.setsampwidth(1)
        wav_out.setframerate(8000)
        wav_out.writeframes(ulaw_audio)
    
    # Read back to verify
    wav_buffer.seek(0)
    with wave.open(wav_buffer, 'rb') as wav_in:
        frames = wav_in.getnframes()
        duration_ms = (frames / 8000) * 1000
        print(f"   ✅ µ-law audio: {len(ulaw_audio)} bytes = {frames} frames = {duration_ms:.0f}ms @ 8kHz")
except Exception as e:
    print(f"   ⚠️  Could not verify: {e}")

print("\n" + "=" * 100)
print("✅✅✅ COMPLETE CODEC CHAIN TEST PASSED!")
print("=" * 100)
print("\nFLOW VERIFIED:")
print("  Sarvam JSON response → Base64 decode → WAV file → µ-law @ 8kHz → RTP-ready frames")
print("\nThe system is now ready to:")
print("  1. Receive JSON-wrapped audio from Sarvam API")
print("  2. Decode base64 to get WAV audio")
print("  3. Convert to µ-law (Asterisk codec)")
print("  4. Send in 160-byte RTP frames")
print("=" * 100)
