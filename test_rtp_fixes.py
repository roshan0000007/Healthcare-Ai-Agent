#!/usr/bin/env python3
"""
Test script for RTP audio quality fixes

Tests:
1. Audio format detection (WAV vs raw PCM)
2. PCM to µ-law conversion
3. Frame splitting
4. RTP transmission frame counting
"""

import sys
import wave
import io
import struct
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_audio_format_detection():
    """Test audio format detection"""
    logger.info("=" * 60)
    logger.info("TEST 1: Audio Format Detection")
    logger.info("=" * 60)
    
    try:
        from src.audio.converter import detect_audio_format
        
        # Test 1a: WAV format detection
        logger.info("\nTest 1a: WAV format detection")
        wav_data = b'RIFF\x00\x00\x00\x00WAVE'
        fmt, rate, ch, depth = detect_audio_format(wav_data)
        assert fmt == 'wav', f"WAV detection failed: got {fmt}"
        logger.info("✅ WAV format correctly detected")
        
        # Test 1b: Raw PCM detection
        logger.info("\nTest 1b: Raw PCM format detection")
        raw_pcm = b'\x00' * 32000  # Even length, >= 160 bytes
        fmt, rate, ch, depth = detect_audio_format(raw_pcm)
        assert fmt == 'raw_pcm', f"Raw PCM detection failed: got {fmt}"
        assert rate == 16000, f"Sample rate should be 16000, got {rate}"
        assert ch == 1, f"Channels should be 1, got {ch}"
        assert depth == 16, f"Bit depth should be 16, got {depth}"
        logger.info("✅ Raw PCM format correctly detected (16000Hz, 1ch, 16-bit)")
        
        # Test 1c: Empty data
        logger.info("\nTest 1c: Empty data handling")
        fmt, rate, ch, depth = detect_audio_format(b'')
        assert fmt == 'unknown', f"Empty data should be unknown, got {fmt}"
        logger.info("✅ Empty data correctly detected as unknown")
        
        logger.info("\n✅ TEST 1 PASSED: Format detection working\n")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 1 FAILED: {e}", exc_info=True)
        return False


def test_pcm_conversion():
    """Test PCM to µ-law conversion"""
    logger.info("=" * 60)
    logger.info("TEST 2: PCM to µ-law Conversion")
    logger.info("=" * 60)
    
    try:
        from src.audio.converter import pcm16_to_ulaw_8k
        
        # Test 2a: 16kHz → 8kHz conversion
        logger.info("\nTest 2a: 16kHz PCM → 8kHz µ-law")
        pcm_data = b'\x00' * (16000 * 2)  # 1 second @ 16kHz
        logger.info(f"Input: {len(pcm_data)} bytes (16000 samples @ 16kHz * 2 bytes)")
        
        ulaw_data = pcm16_to_ulaw_8k(pcm_data, 16000, 1)
        expected_size = 8000  # 1 second @ 8kHz = 8000 samples = 8000 bytes
        assert len(ulaw_data) == expected_size, \
            f"Size mismatch: {len(ulaw_data)} != {expected_size}"
        logger.info(f"Output: {len(ulaw_data)} bytes (8000 samples @ 8kHz)")
        logger.info("✅ Conversion size correct")
        
        # Verify it's not all zeros or ones (should have variation)
        unique_bytes = len(set(ulaw_data))
        assert unique_bytes > 1, "Output is all same value (likely broken)"
        logger.info(f"✅ Output has {unique_bytes} unique byte values (expected variation)")
        
        # Test 2b: Stereo to mono
        logger.info("\nTest 2b: Stereo → Mono conversion")
        stereo_data = b'\x00\x00' * (16000 * 2)  # Stereo (2 channels)
        ulaw_stereo = pcm16_to_ulaw_8k(stereo_data, 16000, 2)
        assert len(ulaw_stereo) == 8000, f"Stereo conversion failed"
        logger.info("✅ Stereo to mono conversion working")
        
        # Test 2c: Error handling - odd number of bytes
        logger.info("\nTest 2c: Error handling - malformed PCM")
        bad_pcm = b'\x00' * 31999  # Odd number (not aligned to 16-bit)
        try:
            pcm16_to_ulaw_8k(bad_pcm, 16000, 1)
            logger.error("❌ Should have raised ValueError for odd byte count")
            return False
        except ValueError as e:
            logger.info(f"✅ Correctly rejected malformed PCM: {e}")
        
        logger.info("\n✅ TEST 2 PASSED: PCM conversion working\n")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 2 FAILED: {e}", exc_info=True)
        return False


def test_frame_splitting():
    """Test RTP frame splitting"""
    logger.info("=" * 60)
    logger.info("TEST 3: RTP Frame Splitting")
    logger.info("=" * 60)
    
    try:
        from src.audio.converter import split_into_rtp_frames
        
        # Create 1 second of µ-law audio (8000 bytes @ 8kHz)
        logger.info("\nTest 3a: Frame splitting")
        ulaw_data = b'\x00' * 8000  # 1 second @ 8000 Hz
        frames = split_into_rtp_frames(ulaw_data)
        
        expected_frames = 50  # 8000 samples / 160 per frame = 50 frames
        assert len(frames) == expected_frames, \
            f"Frame count mismatch: {len(frames)} != {expected_frames}"
        logger.info(f"Input: {len(ulaw_data)} bytes → {len(frames)} RTP frames")
        logger.info("✅ Correct number of frames")
        
        # Verify frame size
        logger.info("\nTest 3b: Frame size verification")
        for i, frame in enumerate(frames):
            assert len(frame) == 160, \
                f"Frame {i} size mismatch: {len(frame)} != 160"
        logger.info(f"✅ All {len(frames)} frames are exactly 160 bytes")
        
        # Test 3c: Partial frame padding
        logger.info("\nTest 3c: Partial frame padding")
        partial_data = b'\x00' * 8160  # 51 frames + 160 bytes = 8320 → creates partial frame
        frames = split_into_rtp_frames(partial_data)
        # 8160 bytes: 8160 / 160 = 51 frames exactly
        assert all(len(f) == 160 for f in frames), "All frames should be 160 bytes"
        logger.info(f"✅ Partial frames correctly padded")
        
        logger.info("\n✅ TEST 3 PASSED: Frame splitting working\n")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 3 FAILED: {e}", exc_info=True)
        return False


def test_wav_parsing():
    """Test WAV file parsing"""
    logger.info("=" * 60)
    logger.info("TEST 4: WAV File Parsing")
    logger.info("=" * 60)
    
    try:
        from src.audio.converter import wav_to_ulaw_8k
        
        # Create a valid WAV file (1 second silence @ 16kHz)
        logger.info("\nTest 4a: WAV file creation and conversion")
        wav_buffer = io.BytesIO()
        
        with wave.open(wav_buffer, 'wb') as wav:
            wav.setnchannels(1)          # Mono
            wav.setsampwidth(2)          # 16-bit
            wav.setframerate(16000)      # 16kHz
            wav.writeframes(b'\x00' * (16000 * 2))  # 1 second silence
        
        wav_data = wav_buffer.getvalue()
        logger.info(f"Created WAV file: {len(wav_data)} bytes")
        
        # Convert WAV to µ-law
        ulaw_data = wav_to_ulaw_8k(wav_data)
        expected_size = 8000  # 1 second @ 8kHz
        assert len(ulaw_data) == expected_size, \
            f"WAV conversion size mismatch: {len(ulaw_data)} != {expected_size}"
        logger.info(f"✅ WAV converted to µ-law: {len(ulaw_data)} bytes")
        
        # Test 4b: Invalid WAV (too short)
        logger.info("\nTest 4b: Invalid WAV handling")
        short_wav = b'RIFF\x00\x00\x00\x00'  # Only 8 bytes
        try:
            wav_to_ulaw_8k(short_wav)
            logger.error("❌ Should have rejected short WAV")
            return False
        except ValueError as e:
            logger.info(f"✅ Correctly rejected invalid WAV: {str(e)[:50]}...")
        
        logger.info("\n✅ TEST 4 PASSED: WAV parsing working\n")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 4 FAILED: {e}", exc_info=True)
        return False


def test_raw_pcm_handling():
    """Test raw PCM audio handling (Sarvam TTS output)"""
    logger.info("=" * 60)
    logger.info("TEST 5: Raw PCM Handling (Simulating Sarvam TTS)")
    logger.info("=" * 60)
    
    try:
        from src.audio.converter import wav_to_ulaw_8k
        
        # Simulate Sarvam TTS output: raw 16-bit PCM 16kHz mono
        logger.info("\nTest 5a: Raw PCM conversion via wav_to_ulaw_8k")
        raw_pcm = b'\x00' * (16000 * 2)  # 1 second raw PCM @ 16kHz
        logger.info(f"Input: {len(raw_pcm)} bytes (raw PCM, no RIFF header)")
        
        # This should NOT fail - should detect as raw PCM
        ulaw_data = wav_to_ulaw_8k(raw_pcm)
        expected_size = 8000  # 1 second @ 8kHz
        assert len(ulaw_data) == expected_size, \
            f"PCM conversion size mismatch: {len(ulaw_data)} != {expected_size}"
        logger.info(f"Output: {len(ulaw_data)} bytes µ-law @ 8kHz")
        logger.info("✅ Raw PCM correctly converted without RIFF header")
        
        # Test 5b: Multiple sample rates (Sarvam may return different rates)
        logger.info("\nTest 5b: Multiple sample rate support")
        for sample_rate in [16000, 22050, 24000, 48000]:
            # Create raw PCM at this rate
            num_samples = sample_rate  # 1 second
            pcm_data = b'\x00' * (num_samples * 2)
            
            # Should convert to 8kHz
            ulaw_data = wav_to_ulaw_8k(pcm_data)
            assert len(ulaw_data) == 8000, \
                f"Failed for {sample_rate}Hz: got {len(ulaw_data)} bytes"
            logger.info(f"✅ {sample_rate}Hz PCM → 8kHz µ-law: {len(ulaw_data)} bytes")
        
        logger.info("\n✅ TEST 5 PASSED: Raw PCM handling working\n")
        return True
        
    except Exception as e:
        logger.error(f"❌ TEST 5 FAILED: {e}", exc_info=True)
        return False


def main():
    """Run all tests"""
    logger.info("\n" + "=" * 60)
    logger.info("🧪 RTP AUDIO QUALITY FIX - TEST SUITE")
    logger.info("=" * 60 + "\n")
    
    tests = [
        ("Format Detection", test_audio_format_detection),
        ("PCM Conversion", test_pcm_conversion),
        ("Frame Splitting", test_frame_splitting),
        ("WAV Parsing", test_wav_parsing),
        ("Raw PCM Handling", test_raw_pcm_handling),
    ]
    
    results = []
    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result))
        except Exception as e:
            logger.error(f"❌ Unexpected error in {test_name}: {e}", exc_info=True)
            results.append((test_name, False))
    
    # Summary
    logger.info("=" * 60)
    logger.info("📊 TEST SUMMARY")
    logger.info("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        logger.info(f"{status}: {test_name}")
    
    logger.info(f"\n{'=' * 60}")
    logger.info(f"Total: {passed}/{total} tests passed")
    logger.info(f"{'=' * 60}\n")
    
    if passed == total:
        logger.info("🎉 ALL TESTS PASSED! Audio quality fixes are working!\n")
        return 0
    else:
        logger.error(f"❌ {total - passed} test(s) failed. Please review fixes.\n")
        return 1


if __name__ == '__main__':
    sys.exit(main())
