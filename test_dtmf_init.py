#!/usr/bin/env python3
"""
Test DTMF Prompts Initialization
Standalone script to test if DTMF prompts can be initialized
"""

import os
import sys
import asyncio
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment
from dotenv import load_dotenv
load_dotenv()

async def test_dtmf_init():
    """Test DTMF prompts initialization"""
    logger.info("=" * 80)
    logger.info("TESTING DTMF PROMPTS INITIALIZATION")
    logger.info("=" * 80)
    
    try:
        # Test 1: Check if TTS service is available
        logger.info("\n1️⃣ Checking TTS Service...")
        from src.tts import get_tts_service, init_tts_service
        
        init_tts_service()
        tts_service = get_tts_service()
        
        if tts_service:
            logger.info("   ✅ TTS Service initialized")
        else:
            logger.error("   ❌ TTS Service not initialized")
            return False
        
        # Test 2: Check DTMF prompts initialization
        logger.info("\n2️⃣ Initializing DTMF Prompts...")
        from src.voice.dtmf_prompts import init_dtmf_prompts, get_language_selection_audio
        
        result = await init_dtmf_prompts()
        logger.info(f"   init_dtmf_prompts() returned: {result}")
        
        # Test 3: Check if prompts were cached
        logger.info("\n3️⃣ Checking Cached Prompts...")
        lang_selection_audio = get_language_selection_audio()
        
        if lang_selection_audio:
            logger.info(f"   ✅ Language selection prompt cached: {len(lang_selection_audio)} bytes")
        else:
            logger.error("   ❌ Language selection prompt NOT cached!")
            return False
        
        logger.info("\n" + "=" * 80)
        logger.info("✅ ALL TESTS PASSED - DTMF PROMPTS READY")
        logger.info("=" * 80)
        return True
        
    except Exception as e:
        logger.error(f"\n❌ ERROR: {e}", exc_info=True)
        return False

if __name__ == '__main__':
    try:
        result = asyncio.run(test_dtmf_init())
        sys.exit(0 if result else 1)
    except KeyboardInterrupt:
        logger.info("\nInterrupted")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
