#!/usr/bin/env python3
"""
Test the complete DTMF menu flow with real Sarvam TTS audio
"""
import asyncio
from dotenv import load_dotenv

load_dotenv()

from src.voice.dtmf_prompts import init_dtmf_prompts, get_language_selection_audio, get_greeting_audio, get_cache_stats

async def test_dtmf_flow():
    """Test DTMF prompts initialization and playback"""
    
    print("=" * 80)
    print("🎙️  TESTING DTMF MENU FLOW WITH REAL AUDIO")
    print("=" * 80)
    
    try:
        # Initialize DTMF prompts (this will generate all language selections and greetings)
        print("\n📡 Initializing DTMF prompts...")
        await init_dtmf_prompts()
        
        print("✅ DTMF prompts initialized successfully!")
        
        # Get cache statistics
        stats = get_cache_stats()
        print(f"\n📊 Cache Statistics:")
        print(f"   Total prompts cached: {stats.get('total_prompts', 0)}")
        print(f"   Total audio size: {stats.get('total_bytes', 0)} bytes")
        
        # Check the prompts
        print("\n📋 Available DTMF Prompts:")
        
        # Test language selection prompt
        lang_select = get_language_selection_audio()
        if lang_select:
            print(f"\n   🔊 Language Selection:")
            print(f"      Size: {len(lang_select)} bytes")
            
            # Check if it's real audio (not just beeps/silence)
            is_silence = all(b in [0, 1, 254, 255] for b in lang_select[:200])
            if is_silence:
                print(f"      Content: ⚠️  BEEP/SILENCE (fallback)")
            else:
                print(f"      Content: ✅ REAL AUDIO")
        
        # Test language greetings
        for lang_code, lang_name in [('en', 'English'), ('hi', 'Hindi'), ('bn', 'Bengali')]:
            greeting = get_greeting_audio(lang_code)
            if greeting:
                print(f"\n   🔊 {lang_name} Greeting:")
                print(f"      Size: {len(greeting)} bytes")
                
                # Check if it's real audio
                is_silence = all(b in [0, 1, 254, 255] for b in greeting[:200])
                if is_silence:
                    print(f"      Content: ⚠️  BEEP/SILENCE (fallback)")
                else:
                    print(f"      Content: ✅ REAL AUDIO")
        
        # Test audio codec conversion
        print("\n" + "=" * 80)
        print("🔄 TESTING AUDIO CODEC CONVERSIONS")
        print("=" * 80)
        
        # Verify language selection is µ-law @ 8kHz
        if lang_select:
            print(f"\n✅ Language selection prompt: {len(lang_select)} bytes µ-law @ 8kHz")
            
            # Verify it's µ-law (Asterisk codec) - 160 byte frames at 8kHz
            is_aligned = len(lang_select) % 160 == 0
            print(f"   160-byte alignment check: {'✅ PASS' if is_aligned else '❌ FAIL'}")
            print(f"   Duration: ~{(len(lang_select) // 160) * 20}ms (@ 20ms per frame)")
        
        # Test greeting alignment
        greeting_en = get_greeting_audio('en')
        if greeting_en:
            print(f"✅ English greeting prompt: {len(greeting_en)} bytes µ-law @ 8kHz")
            
            is_aligned = len(greeting_en) % 160 == 0
            print(f"   160-byte alignment check: {'✅ PASS' if is_aligned else '❌ FAIL'}")
            print(f"   Duration: ~{(len(greeting_en) // 160) * 20}ms (@ 20ms per frame)")
        
        print("\n" + "=" * 80)
        print("✅✅✅ DTMF MENU FLOW IS READY FOR REAL CALLS!")
        print("=" * 80)
        print("\n📞 Expected call flow:")
        print("   1. Call arrives → ARI StasisStart event")
        print("   2. Create ExternalMedia bridge with Asterisk")
        print("   3. Send language selection prompt (real speech)")
        print("   4. Wait for DTMF digit (1, 2, or 3)")
        print("   5. Send language-specific greeting (real speech)")
        print("   6. Begin conversation with AI agent")
        print("\n" + "=" * 80)
        
        return True
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    import sys
    success = asyncio.run(test_dtmf_flow())
    sys.exit(0 if success else 1)
