#!/usr/bin/env python3
"""
Quick test to verify Sarvam API TTS is working with correct pitch parameter
"""
import asyncio
import os
import sys

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from src.tts.tts_config import TTSConfig
from src.tts.tts_processor import TTSProcessor

async def test_sarvam():
    """Test Sarvam API call with fixed pitch parameter"""
    
    print("=" * 80)
    print("🧪 TESTING SARVAM API TTS FIX")
    print("=" * 80)
    
    # Create config
    config = TTSConfig()
    
    print(f"\n📋 Configuration:")
    print(f"   Provider: {config.provider}")
    print(f"   API Key: {config.api_key[:20]}..." if config.api_key else "   API Key: NOT SET ❌")
    print(f"   Pitch: {config.pitch} (valid range: -0.5 to 0.5)")
    print(f"   Speaking Rate: {config.speaking_rate} (valid range: 0.5 to 2.0)")
    print(f"   Volume: {config.volume} (valid range: 0.1 to 2.5)")
    
    if not config.api_key:
        print("\n❌ ERROR: SARVAM_API_KEY not set in environment!")
        return False
    
    # Initialize TTS processor
    print("\n🚀 Initializing TTS Processor...")
    processor = TTSProcessor(config)
    await processor.initialize()
    print("✅ TTS Processor initialized")
    
    try:
        # Test English prompt
        print("\n🎙️ Test 1: Synthesizing English prompt...")
        result_en = await processor.synthesize(
            "Please press 1 for English, 2 for Hindi, or 3 for Bengali",
            language="en"
        )
        
        if result_en:
            print(f"✅ ENGLISH SUCCESS: Got {len(result_en.audio_data)} bytes of audio")
            print(f"   Duration: {result_en.duration_ms:.0f}ms")
            print(f"   Sample Rate: {result_en.sample_rate}Hz")
        else:
            print("❌ ENGLISH FAILED: No audio returned")
            return False
        
        # Test Hindi prompt
        print("\n🎙️ Test 2: Synthesizing Hindi prompt...")
        result_hi = await processor.synthesize(
            "कृपया English के लिए 1, Hindi के लिए 2, या Bengali के लिए 3 दबाएं",
            language="hi"
        )
        
        if result_hi:
            print(f"✅ HINDI SUCCESS: Got {len(result_hi.audio_data)} bytes of audio")
            print(f"   Duration: {result_hi.duration_ms:.0f}ms")
            print(f"   Sample Rate: {result_hi.sample_rate}Hz")
        else:
            print("❌ HINDI FAILED: No audio returned")
            return False
        
        # Test Bengali prompt
        print("\n🎙️ Test 3: Synthesizing Bengali prompt...")
        result_bn = await processor.synthesize(
            "English এর জন্য 1, Bengali এর জন্য 2, বা Odia এর জন্য 3 চাপুন",
            language="bn"
        )
        
        if result_bn:
            print(f"✅ BENGALI SUCCESS: Got {len(result_bn.audio_data)} bytes of audio")
            print(f"   Duration: {result_bn.duration_ms:.0f}ms")
            print(f"   Sample Rate: {result_bn.sample_rate}Hz")
        else:
            print("❌ BENGALI FAILED: No audio returned")
            return False
        
        print("\n" + "=" * 80)
        print("✅✅✅ ALL TESTS PASSED - SARVAM API IS WORKING!")
        print("=" * 80)
        return True
        
    except Exception as e:
        print(f"\n❌ ERROR during testing: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        print("\n🔌 Closing TTS Processor...")
        await processor.close()
        print("✅ Closed")

if __name__ == "__main__":
    success = asyncio.run(test_sarvam())
    sys.exit(0 if success else 1)
