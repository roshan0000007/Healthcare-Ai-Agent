#!/usr/bin/env python3
"""Quick check of TTS config"""

from src.tts.tts_config import get_default_tts_config

config = get_default_tts_config()
print("[CHECK] Default TTS Config:")
print(f"  pitch: {config.pitch} (should be 0.0, range: -0.5 to 0.5)")
print(f"  speaking_rate: {config.speaking_rate}")
print(f"  volume: {config.volume}")

if config.pitch == 0.0:
    print("✅ Config is correct!")
else:
    print(f"❌ Config is wrong! Pitch is {config.pitch}, should be 0.0")
