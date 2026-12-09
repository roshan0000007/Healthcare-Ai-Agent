#!/usr/bin/env python3
"""
Quick test to verify audio playback setup is working
Checks:
1. TTS service initialized
2. DTMF prompts cached
3. Media service ready
4. RTP socket can be created
"""

import sys
import asyncio
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def test_audio_setup():
    """Test all audio components"""
    
    logger.info("=" * 80)
    logger.info("AUDIO PLAYBACK SETUP TEST")
    logger.info("=" * 80)
    
    # Test 1: TTS Service
    logger.info("\n[TEST1] Checking TTS Service...")
    try:
        from src.tts import get_tts_service
        tts_service = get_tts_service()
        if tts_service:
            logger.info("✅ TTS Service initialized")
        else:
            logger.error("❌ TTS Service not initialized")
            return False
    except Exception as e:
        logger.error(f"❌ Error checking TTS: {e}")
        return False
    
    # Test 2: DTMF Prompts
    logger.info("\n[TEST2] Checking DTMF Prompts...")
    try:
        from src.voice.dtmf_prompts import init_dtmf_prompts, get_language_selection_audio, get_cache_stats
        
        logger.info("   Initializing DTMF prompts...")
        result = await init_dtmf_prompts()
        
        if result:
            logger.info("✅ DTMF Prompts initialized")
            
            # Check cache
            stats = get_cache_stats()
            logger.info(f"\n   Cache Statistics:")
            logger.info(f"   - Language selection: {stats['language_selection_cached']}")
            logger.info(f"   - English greeting: {stats['greeting_en_cached']}")
            logger.info(f"   - Hindi greeting: {stats['greeting_hi_cached']}")
            logger.info(f"   - Bengali greeting: {stats['greeting_bn_cached']}")
            logger.info(f"   - Total size: {stats['total_cache_size_mb']} MB")
            
            # Verify language selection specifically
            audio = get_language_selection_audio()
            if audio:
                logger.info(f"✅ Language selection audio cached: {len(audio)} bytes")
            else:
                logger.error("❌ Language selection audio NOT cached")
                return False
        else:
            logger.error("❌ DTMF Prompts initialization failed")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error with DTMF Prompts: {e}", exc_info=True)
        return False
    
    # Test 3: Media Service
    logger.info("\n[TEST3] Checking Media Service...")
    try:
        from src.services.media_service import get_media_service
        from src.services.media_service import MediaConfig
        
        media_service = get_media_service()
        if media_service:
            logger.info("✅ Media Service available")
            
            # Try to create a test session
            test_config = MediaConfig(
                call_id="test_call",
                language="en"
            )
            
            logger.info("   Creating test media session...")
            test_session = await media_service.create_session(test_config)
            
            if test_session:
                logger.info(f"✅ Media Session created")
                logger.info(f"   - Local port: {test_session.local_port}")
                logger.info(f"   - UDP socket: {test_session._udp_socket is not None}")
                
                # Clean up
                await media_service.close_session("test_call")
                logger.info("✅ Test session cleaned up")
            else:
                logger.error("❌ Failed to create test media session")
                return False
        else:
            logger.error("❌ Media Service not available")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error with Media Service: {e}", exc_info=True)
        return False
    
    # Test 4: RTP Conversion
    logger.info("\n[TEST4] Checking RTP Audio Conversion...")
    try:
        from src.transport.rtp import convert_audio_to_rtp_frames
        
        # Create dummy audio (1 second of silence at 16kHz 16-bit)
        import struct
        sample_rate = 16000
        duration = 1  # 1 second
        samples = sample_rate * duration
        
        # Create WAV header + silent audio
        wav_header = bytearray()
        # RIFF header
        wav_header.extend(b'RIFF')
        wav_header.extend(struct.pack('<I', 36 + samples * 2))  # File size - 8
        wav_header.extend(b'WAVE')
        
        # fmt subchunk
        wav_header.extend(b'fmt ')
        wav_header.extend(struct.pack('<I', 16))  # Subchunk1Size
        wav_header.extend(struct.pack('<H', 1))   # AudioFormat (PCM)
        wav_header.extend(struct.pack('<H', 1))   # NumChannels
        wav_header.extend(struct.pack('<I', 16000))  # SampleRate
        wav_header.extend(struct.pack('<I', 32000))  # ByteRate
        wav_header.extend(struct.pack('<H', 2))   # BlockAlign
        wav_header.extend(struct.pack('<H', 16))  # BitsPerSample
        
        # data subchunk
        wav_header.extend(b'data')
        wav_header.extend(struct.pack('<I', samples * 2))
        
        # Silent audio
        silent_audio = wav_header + (b'\x00\x00' * samples)
        
        logger.info(f"   Test audio: {len(silent_audio)} bytes (1 second silence at 16kHz)")
        
        rtp_frames = convert_audio_to_rtp_frames(
            silent_audio,
            frame_size=160,
            is_greeting=False,
            call_id="test"
        )
        
        if rtp_frames:
            logger.info(f"✅ RTP Conversion working: {len(rtp_frames)} frames generated")
            logger.info(f"   - Each frame: 160 bytes payload + 12 bytes RTP header = 172 bytes")
        else:
            logger.error("❌ RTP conversion returned no frames")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error with RTP conversion: {e}", exc_info=True)
        return False
    
    # Test 5: ARI Connection
    logger.info("\n[TEST5] Checking Asterisk ARI Configuration...")
    try:
        from src.config import ASTERISK_IP, ARI_USER, STASIS_APP, MY_PC_IP
        from src.transport.asterisk import _validate_ari_config
        
        logger.info(f"   - Asterisk IP: {ASTERISK_IP}")
        logger.info(f"   - ARI User: {ARI_USER}")
        logger.info(f"   - Stasis App: {STASIS_APP}")
        logger.info(f"   - Python IP: {MY_PC_IP}")
        
        if _validate_ari_config():
            logger.info("✅ ARI configuration valid")
        else:
            logger.error("❌ ARI configuration invalid")
            return False
            
    except Exception as e:
        logger.error(f"❌ Error checking ARI config: {e}")
        return False
    
    logger.info("\n" + "=" * 80)
    logger.info("✅✅✅ ALL TESTS PASSED - AUDIO SETUP IS READY")
    logger.info("=" * 80)
    logger.info("\nNext step: Make a test call to the DID and check logs for:")
    logger.info("  1. [ARI-EVENT] StasisStart")
    logger.info("  2. [RTP-TX-SUCCESS] Audio transmission SUCCESSFUL")
    logger.info("  3. Caller hears language selection prompt")
    logger.info("\nIf you don't see StasisStart, check Asterisk is routing to Stasis app")
    
    return True

if __name__ == "__main__":
    try:
        result = asyncio.run(test_audio_setup())
        sys.exit(0 if result else 1)
    except KeyboardInterrupt:
        logger.info("\n\nTest interrupted")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Test failed with exception: {e}", exc_info=True)
        sys.exit(1)
