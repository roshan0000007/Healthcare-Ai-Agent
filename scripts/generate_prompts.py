#!/usr/bin/env python3
"""
Generate cached audio prompts for the voice agent
Offline pre-synthesis of language selection and greeting prompts

PHASE 4: Prompts are synthesized ONCE at startup, never during calls
"""

import os
import sys
import json
import asyncio
import hashlib
import logging
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


async def generate_prompts():
    """
    Generate language selection prompt and greeting prompts
    
    Output:
    - prompts/language_selection.ulaw (cached)
    - prompts/greeting_en.ulaw (cached)
    - prompts/greeting_hi.ulaw (cached)
    - prompts/greeting_bn.ulaw (cached)
    - prompts/manifest.json (checksums for cache validation)
    """
    from src.config import SARVAM_API_KEY, SARVAM_TTS_MODEL, SARVAM_DEFAULT_VOICE
    from src.audio.converter import wav_to_ulaw_8k, duration_seconds
    
    if not SARVAM_API_KEY:
        log.error("❌ SARVAM_API_KEY not configured in .env")
        return False
    
    # Prompt texts
    prompts = {
        'language_selection': {
            'text': 'Please select your language. Press 1 for English. Press 2 for Hindi. Press 3 for Bengali.',
            'lang': 'en'
        },
        'greeting_en': {
            'text': 'Hello! Welcome to Apollo Healthcare. I am your healthcare assistant. How can I help you today?',
            'lang': 'en'
        },
        'greeting_hi': {
            'text': 'नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है। मैं आपका स्वास्थ्य सहायक हूँ। आज आपकी कैसे मदद कर सकता हूँ?',
            'lang': 'hi'
        },
        'greeting_bn': {
            'text': 'স্বাগতম অ্যাপোলো হেলথকেয়ারে। আমি আপনার স্বাস্থ্য সহায়ক। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
            'lang': 'bn'
        }
    }
    
    # Create prompts directory
    prompts_dir = Path('prompts')
    prompts_dir.mkdir(exist_ok=True)
    log.info(f"[PROMPTS] Output directory: {prompts_dir.absolute()}")
    
    manifest = {
        'version': '1.0',
        'generated_at': datetime.utcnow().isoformat(),
        'model': SARVAM_TTS_MODEL,
        'sample_rate': 8000,
        'codec': 'µ-law',
        'prompts': {}
    }
    
    # Synthesize each prompt
    for prompt_name, prompt_data in prompts.items():
        log.info(f"\n[PROMPTS] Synthesizing: {prompt_name}")
        log.info(f"[PROMPTS] Text: {prompt_data['text'][:60]}...")
        log.info(f"[PROMPTS] Language: {prompt_data['lang']}")
        
        try:
            from sarvam import Client
            
            client = Client(api_key=SARVAM_API_KEY)
            
            # Call Sarvam TTS API
            response = await client.text_to_speech(
                inputs=[prompt_data['text']],
                target_language_code=prompt_data['lang'],
                model=SARVAM_TTS_MODEL,
                speaker_name='priya' if prompt_data['lang'] == 'en' else 'priya',
                pitch=1.0,
                pace=1.0,
                loudness=1.0
            )
            
            if not response or 'outputs' not in response or not response['outputs']:
                log.error(f"[PROMPTS] ❌ No response from Sarvam API for {prompt_name}")
                return False
            
            # Response contains 'audios' list with base64-encoded audio
            audio_outputs = response.get('outputs', [])
            if not audio_outputs:
                log.error(f"[PROMPTS] ❌ No audio outputs from Sarvam for {prompt_name}")
                return False
            
            # First output is the synthesized audio (base64)
            audio_base64 = audio_outputs[0].get('audios', [None])[0]
            if not audio_base64:
                log.error(f"[PROMPTS] ❌ No audio data in response for {prompt_name}")
                return False
            
            # Decode base64 to WAV bytes
            import base64
            wav_bytes = base64.b64decode(audio_base64)
            log.info(f"[PROMPTS] ✅ Synthesized: {len(wav_bytes)} bytes of WAV audio")
            
            # Convert to µ-law 8kHz
            ulaw_bytes = wav_to_ulaw_8k(wav_bytes)
            log.info(f"[PROMPTS] ✅ Converted: {len(ulaw_bytes)} bytes of µ-law @ 8kHz")
            
            # Save to file
            output_file = prompts_dir / f"{prompt_name}.ulaw"
            with open(output_file, 'wb') as f:
                f.write(ulaw_bytes)
            
            duration_sec = duration_seconds(ulaw_bytes)
            log.info(f"[PROMPTS] ✅ Saved: {output_file} ({duration_sec:.1f}s audio)")
            
            # Add to manifest
            checksum = hashlib.sha256(prompt_data['text'].encode()).hexdigest()
            manifest['prompts'][prompt_name] = {
                'text_hash': checksum,
                'file': f"{prompt_name}.ulaw",
                'size_bytes': len(ulaw_bytes),
                'duration_seconds': duration_sec,
                'language': prompt_data['lang']
            }
            
        except Exception as e:
            log.error(f"[PROMPTS] ❌ Error synthesizing {prompt_name}: {e}", exc_info=True)
            return False
    
    # Save manifest
    manifest_file = prompts_dir / 'manifest.json'
    with open(manifest_file, 'w') as f:
        json.dump(manifest, f, indent=2)
    
    log.info(f"\n[PROMPTS] ✅ Manifest saved: {manifest_file}")
    log.info(f"[PROMPTS] Generated {len(manifest['prompts'])} prompts successfully")
    
    return True


if __name__ == '__main__':
    try:
        success = asyncio.run(generate_prompts())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        log.info("Interrupted")
        sys.exit(1)
    except Exception as e:
        log.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
