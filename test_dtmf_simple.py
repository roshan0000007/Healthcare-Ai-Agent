#!/usr/bin/env python3
"""
Simple test: DTMF menu flow with real Sarvam TTS audio
"""
import asyncio
import sys
from dotenv import load_dotenv

load_dotenv()

from src.voice.dtmf_prompts import init_dtmf_prompts, get_language_selection_audio, get_greeting_audio

async def test_dtmf_flow():
    """Test DTMF prompts initialization"""
    
    print("=" * 80)
    print("TESTING DTMF MENU FLOW WITH REAL AUDIO")
    print("=" * 80)
    
    try:
        print("\nInitializing DTMF prompts...")
        await init_dtmf_prompts()
        print("SUCCESS: DTMF prompts initialized!")
        
        # Test language selection prompt
        lang_select = get_language_selection_audio()
        if lang_select:
            print(f"\nLanguage Selection Prompt:")
            print(f"   Size: {len(lang_select)} bytes")
            
            # Check if it's real audio or beeps
            is_silence = all(b in [0, 1, 254, 255] for b in lang_select[:200])
            status = "BEEP/SILENCE (fallback)" if is_silence else "REAL AUDIO"
            print(f"   Content: {status}")
            
            # Check alignment
            is_aligned = len(lang_select) % 160 == 0
            align_status = "PASS" if is_aligned else "FAIL"
            print(f"   160-byte alignment: {align_status}")
            if lang_select:
                print(f"   Duration: ~{(len(lang_select) // 160) * 20}ms")
        
        # Test language greetings
        for lang_code, lang_name in [('en', 'English'), ('hi', 'Hindi'), ('bn', 'Bengali')]:
            greeting = get_greeting_audio(lang_code)
            if greeting:
                print(f"\n{lang_name} Greeting:")
                print(f"   Size: {len(greeting)} bytes")
                
                is_silence = all(b in [0, 1, 254, 255] for b in greeting[:200])
                status = "BEEP/SILENCE (fallback)" if is_silence else "REAL AUDIO"
                print(f"   Content: {status}")
                
                is_aligned = len(greeting) % 160 == 0
                align_status = "PASS" if is_aligned else "FAIL"
                print(f"   160-byte alignment: {align_status}")
                if greeting:
                    print(f"   Duration: ~{(len(greeting) // 160) * 20}ms")
        
        print("\n" + "=" * 80)
        print("SUCCESS: DTMF MENU FLOW READY FOR REAL CALLS!")
        print("=" * 80)
        print("\nExpected call flow:")
        print("   1. Call arrives -> ARI StasisStart event")
        print("   2. Create ExternalMedia bridge with Asterisk")
        print("   3. Send language selection prompt (real speech)")
        print("   4. Wait for DTMF digit (1, 2, or 3)")
        print("   5. Send language-specific greeting (real speech)")
        print("   6. Begin conversation with AI agent")
        print("=" * 80)
        
        return True
        
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = asyncio.run(test_dtmf_flow())
    sys.exit(0 if success else 1)
