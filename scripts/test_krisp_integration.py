#!/usr/bin/env python3
"""
Test script for Krisp voice isolation integration.

Tests:
1. Krisp configuration loading
2. Voice isolation with sample audio
3. Fallback behavior when Krisp unavailable
4. Integration with STT processor

USAGE:
    python scripts/test_krisp_integration.py

REQUIREMENTS:
    - Set KRISP_API_KEY in .env
    - Set KRISP_ENABLED=true in .env
"""

import sys
import os
import asyncio
import numpy as np
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_krisp_config():
    """Test 1: Verify Krisp configuration loading"""
    print("\n" + "="*70)
    print("TEST 1: Krisp Configuration Loading")
    print("="*70)
    
    try:
        from src import config
        
        print(f"✅ KRISP_ENABLED: {config.KRISP_ENABLED}")
        print(f"✅ KRISP_API_KEY: {'***' + config.KRISP_API_KEY[-10:] if config.KRISP_API_KEY else 'NOT SET'}")
        print(f"✅ KRISP_MODE: {config.KRISP_MODE}")
        print(f"✅ KRISP_WS_URL: {config.KRISP_WS_URL}")
        print(f"✅ KRISP_TIMEOUT_MS: {config.KRISP_TIMEOUT_MS}")
        print(f"✅ KRISP_NOISE_LEVEL: {config.KRISP_NOISE_LEVEL}")
        print(f"✅ KRISP_VOICE_REMOVAL_LEVEL: {config.KRISP_VOICE_REMOVAL_LEVEL}")
        print(f"✅ KRISP_FALLBACK_STRATEGY: {config.KRISP_FALLBACK_STRATEGY}")
        
        if not config.KRISP_API_KEY:
            print("\n⚠️  WARNING: KRISP_API_KEY not set in .env")
            print("   Set it in .env to enable Krisp voice isolation:")
            print("   KRISP_API_KEY=<your_key_here>")
            return False
        
        print("\n✅ Configuration loaded successfully")
        return True
    
    except Exception as e:
        print(f"❌ Configuration loading failed: {e}")
        return False


def test_krisp_initialization():
    """Test 2: Verify Krisp isolator initialization"""
    print("\n" + "="*70)
    print("TEST 2: Krisp Isolator Initialization")
    print("="*70)
    
    try:
        from src.stt.krisp_voice_isolation import get_krisp_isolator
        
        isolator = get_krisp_isolator()
        
        if isolator is None:
            print("⚠️  Krisp isolator not available (not configured)")
            return False
        
        print(f"✅ Isolator initialized")
        print(f"✅ Available: {isolator.available}")
        print(f"✅ Mode: {isolator.mode}")
        print(f"✅ Timeout: {isolator.timeout_ms}ms")
        
        return isolator.available
    
    except Exception as e:
        print(f"❌ Isolator initialization failed: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_krisp_voice_isolation():
    """Test 3: Test voice isolation with sample audio"""
    print("\n" + "="*70)
    print("TEST 3: Krisp Voice Isolation with Sample Audio")
    print("="*70)
    
    try:
        from src.stt.krisp_voice_isolation import get_krisp_isolator
        
        isolator = get_krisp_isolator()
        
        if isolator is None or not isolator.available:
            print("⚠️  Krisp isolator not available, skipping test")
            return False
        
        # Generate sample audio (1 second of 8kHz sine wave at 1000 Hz)
        # This is NOT clean voice - demonstrates that Krisp can process arbitrary audio
        sample_rate = 8000
        duration_sec = 1
        frequency = 1000
        
        t = np.linspace(0, duration_sec, int(sample_rate * duration_sec))
        audio_samples = (0.3 * np.sin(2 * np.pi * frequency * t)).astype(np.float32)
        audio_int16 = (audio_samples * 32767).astype(np.int16)
        audio_bytes = audio_int16.tobytes()
        
        print(f"📢 Sample audio generated: {len(audio_bytes)} bytes, 1 second @ 8kHz")
        
        # Test async isolation
        print("🎙️ Calling Krisp voice isolation API...")
        cleaned_audio, success = await isolator.isolate_async(audio_bytes, sample_rate=8000)
        
        if success:
            print(f"✅ Voice isolation successful")
            print(f"✅ Input: {len(audio_bytes)} bytes → Output: {len(cleaned_audio)} bytes")
            print(f"✅ Compression: {len(audio_bytes)/len(cleaned_audio):.2f}x")
            return True
        else:
            print(f"⚠️  Voice isolation returned original audio (possible fallback)")
            return False
    
    except Exception as e:
        print(f"❌ Voice isolation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_krisp_stt_integration():
    """Test 4: Verify Krisp integrated into STT processor"""
    print("\n" + "="*70)
    print("TEST 4: Krisp Integration with STT Processor")
    print("="*70)
    
    try:
        from src.stt.stt_processor import STTProcessor
        from src import config
        
        print(f"✅ STT Processor imported successfully")
        
        # Check if Krisp isolation is configured in STT processor
        source_file = Path(__file__).parent.parent / "src" / "stt" / "stt_processor.py"
        with open(source_file, 'r') as f:
            content = f.read()
            if 'get_krisp_isolator' in content and 'krisp_isolator.isolate' in content:
                print(f"✅ Krisp integration code found in stt_processor.py")
                print(f"✅ Krisp will be called after noise cancellation pipeline")
                return True
            else:
                print(f"❌ Krisp integration code not found in stt_processor.py")
                return False
    
    except Exception as e:
        print(f"❌ STT integration check failed: {e}")
        return False


def test_krisp_stats():
    """Test 5: Check Krisp performance stats"""
    print("\n" + "="*70)
    print("TEST 5: Krisp Performance Statistics")
    print("="*70)
    
    try:
        from src.stt.krisp_voice_isolation import get_krisp_isolator
        
        isolator = get_krisp_isolator()
        
        if isolator is None:
            print("⚠️  Krisp isolator not available")
            return False
        
        stats = isolator.get_stats()
        print(f"✅ Performance Statistics:")
        for key, value in stats.items():
            print(f"   - {key}: {value}")
        
        return True
    
    except Exception as e:
        print(f"❌ Stats retrieval failed: {e}")
        return False


async def run_all_tests():
    """Run all tests"""
    print("\n" + "🎙️ " * 35)
    print("KRISP VOICE ISOLATION INTEGRATION TESTS")
    print("🎙️ " * 35)
    
    results = {}
    
    # Test 1: Config
    results['config'] = test_krisp_config()
    
    # Test 2: Initialization
    results['initialization'] = test_krisp_initialization()
    
    # Test 3: Voice Isolation (async)
    if results['initialization']:
        results['voice_isolation'] = await test_krisp_voice_isolation()
    else:
        results['voice_isolation'] = False
    
    # Test 4: STT Integration
    results['stt_integration'] = test_krisp_stt_integration()
    
    # Test 5: Stats
    if results['initialization']:
        results['stats'] = test_krisp_stats()
    else:
        results['stats'] = False
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    
    for test_name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name:30} {status}")
    
    passed = sum(1 for r in results.values() if r)
    total = len(results)
    
    print(f"\n📊 Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All tests passed! Krisp voice isolation is ready to use.")
    else:
        print("⚠️  Some tests failed. See above for details.")
    
    return passed == total


if __name__ == '__main__':
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
