"""
Integration Tests: DTMF Language Selection + Personalized Greeting
Tests the complete flow: DTMF → Language Selection → Patient Lookup → Personalized Greeting

PHASE 1 & 3 Testing:
- DTMF digit validation
- Language mapping
- Personalized greeting generation (with patient name)
- Generic greeting generation (without patient name)
- Multilingual support (en, hi, bn)
"""

import pytest
import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


# ============================================================================
# TEST 1: DTMF Language Selection - Basic Digit Validation
# ============================================================================

@pytest.mark.asyncio
async def test_dtmf_digit_1_maps_to_english():
    """TEST 1: DTMF digit 1 should map to English"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Setup
    handler = DTMFLanguageHandler(call_id="test_1", session_manager=None)
    
    # Execute
    result = await handler.validate_and_process_dtmf("1")
    
    # Verify
    assert result.success == True
    assert result.language == LanguageCode.ENGLISH
    assert result.dtmf_digit_received == "1"
    assert result.attempts == 0
    
    logger.info("✅ TEST 1 PASSED: DTMF digit 1 → English")


@pytest.mark.asyncio
async def test_dtmf_digit_2_maps_to_hindi():
    """TEST 2: DTMF digit 2 should map to Hindi"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Setup
    handler = DTMFLanguageHandler(call_id="test_2", session_manager=None)
    
    # Execute
    result = await handler.validate_and_process_dtmf("2")
    
    # Verify
    assert result.success == True
    assert result.language == LanguageCode.HINDI
    assert result.dtmf_digit_received == "2"
    
    logger.info("✅ TEST 2 PASSED: DTMF digit 2 → Hindi")


@pytest.mark.asyncio
async def test_dtmf_digit_3_maps_to_bengali():
    """TEST 3: DTMF digit 3 should map to Bengali"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Setup
    handler = DTMFLanguageHandler(call_id="test_3", session_manager=None)
    
    # Execute
    result = await handler.validate_and_process_dtmf("3")
    
    # Verify
    assert result.success == True
    assert result.language == LanguageCode.BENGALI
    assert result.dtmf_digit_received == "3"
    
    logger.info("✅ TEST 3 PASSED: DTMF digit 3 → Bengali")


@pytest.mark.asyncio
async def test_invalid_dtmf_digit_rejected():
    """TEST 4: Invalid DTMF digit should be rejected"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler
    
    # Setup
    handler = DTMFLanguageHandler(call_id="test_4", session_manager=None)
    
    # Execute
    result = await handler.validate_and_process_dtmf("5")  # Invalid digit
    
    # Verify
    assert result.success == False
    assert result.language is None
    assert result.dtmf_digit_received == "5"
    assert "Invalid" in result.reason
    
    logger.info("✅ TEST 4 PASSED: Invalid DTMF digit rejected")


# ============================================================================
# TEST 5: Personalized Greeting - With Patient Name
# ============================================================================

def test_english_personalized_greeting():
    """TEST 5: English personalized greeting with patient name"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="en",
        patient_name="Rahul",
        is_existing_patient=True
    )
    
    # Verify
    assert "Rahul" in greeting
    assert "Apollo Healthcare" in greeting
    assert "wellness checkup" in greeting
    assert len(greeting) > 50
    
    logger.info("✅ TEST 5 PASSED: English personalized greeting with name")


def test_hindi_personalized_greeting():
    """TEST 6: Hindi personalized greeting with patient name"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="hi",
        patient_name="राहुल",
        is_existing_patient=True
    )
    
    # Verify
    assert "राहुल" in greeting
    assert "Apollo Healthcare" in greeting
    assert "नमस्ते" in greeting
    
    logger.info("✅ TEST 6 PASSED: Hindi personalized greeting with name")


def test_bengali_personalized_greeting():
    """TEST 7: Bengali personalized greeting with patient name"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="bn",
        patient_name="রাহুল",
        is_existing_patient=True
    )
    
    # Verify
    assert "রাহুল" in greeting
    assert "Apollo Healthcare" in greeting
    assert "নমস্কার" in greeting
    
    logger.info("✅ TEST 7 PASSED: Bengali personalized greeting with name")


# ============================================================================
# TEST 8: Generic Greeting - Without Patient Name
# ============================================================================

def test_english_generic_greeting():
    """TEST 8: English generic greeting without patient name"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="en",
        patient_name=None,  # No patient name
        is_existing_patient=False
    )
    
    # Verify
    assert "Hello!" in greeting
    assert "Apollo Healthcare" in greeting
    assert "{" not in greeting  # No template placeholders
    assert len(greeting) > 50
    
    logger.info("✅ TEST 8 PASSED: English generic greeting without name")


def test_hindi_generic_greeting():
    """TEST 9: Hindi generic greeting without patient name"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="hi",
        patient_name=None,
        is_existing_patient=False
    )
    
    # Verify
    assert "नमस्ते!" in greeting
    assert "Apollo Healthcare" in greeting
    assert "{" not in greeting
    
    logger.info("✅ TEST 9 PASSED: Hindi generic greeting without name")


def test_bengali_generic_greeting():
    """TEST 10: Bengali generic greeting without patient name"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="bn",
        patient_name=None,
        is_existing_patient=False
    )
    
    # Verify
    assert "নমস্কার!" in greeting
    assert "Apollo Healthcare" in greeting
    assert "{" not in greeting
    
    logger.info("✅ TEST 10 PASSED: Bengali generic greeting without name")


# ============================================================================
# TEST 11-13: Language Selection Prompt
# ============================================================================

def test_language_selection_prompt_english():
    """TEST 11: Language selection prompt in English"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Execute
    prompt = DTMFLanguageHandler.get_language_selection_prompt_text(LanguageCode.ENGLISH)
    
    # Verify
    assert "Press 1" in prompt
    assert "Press 2" in prompt
    assert "Press 3" in prompt
    assert "English" in prompt
    assert "Hindi" in prompt
    
    logger.info("✅ TEST 11 PASSED: English language selection prompt")


def test_language_selection_prompt_hindi():
    """TEST 12: Language selection prompt in Hindi"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Execute
    prompt = DTMFLanguageHandler.get_language_selection_prompt_text(LanguageCode.HINDI)
    
    # Verify
    assert "1" in prompt
    assert "2" in prompt
    assert "3" in prompt
    assert "दबाएँ" in prompt or "दबाएं" in prompt  # Hindi for "press"
    
    logger.info("✅ TEST 12 PASSED: Hindi language selection prompt")


def test_language_selection_prompt_bengali():
    """TEST 13: Language selection prompt in Bengali"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Execute
    prompt = DTMFLanguageHandler.get_language_selection_prompt_text(LanguageCode.BENGALI)
    
    # Verify
    assert "1" in prompt
    assert "2" in prompt
    assert "3" in prompt
    assert "টিপুন" in prompt  # Bengali for "press"
    
    logger.info("✅ TEST 13 PASSED: Bengali language selection prompt")


# ============================================================================
# TEST 14: Listening Prompt
# ============================================================================

def test_listening_prompt_all_languages():
    """TEST 14: Listening prompts available in all languages"""
    from src.voice.personalized_greeting import get_or_create_greeting_generator
    
    # Setup
    generator = get_or_create_greeting_generator()
    
    # Execute & Verify
    for language in ["en", "hi", "bn"]:
        prompt = generator.get_listening_prompt(language)
        assert len(prompt) > 0
        assert "{" not in prompt  # No template placeholders
        logger.info(f"✅ Listening prompt ({language}): {prompt[:60]}...")
    
    logger.info("✅ TEST 14 PASSED: Listening prompts for all languages")


# ============================================================================
# TEST 15: Default Language Fallback
# ============================================================================

def test_default_language_fallback_on_unknown():
    """TEST 15: Unknown language defaults to English"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute
    greeting = generate_personalized_greeting(
        language="unknown_lang",  # Invalid language
        patient_name="Rahul",
        is_existing_patient=True
    )
    
    # Verify - should return English greeting
    assert "Rahul" in greeting
    assert "Apollo Healthcare" in greeting
    # Should NOT contain non-English text
    assert "नमस्ते" not in greeting
    
    logger.info("✅ TEST 15 PASSED: Unknown language defaults to English")


# ============================================================================
# TEST 16: DTMF Handler State Management
# ============================================================================

@pytest.mark.asyncio
async def test_dtmf_handler_maintains_state():
    """TEST 16: DTMF handler tracks attempt count and language"""
    from src.voice.dtmf_language_handler import DTMFLanguageHandler, LanguageCode
    
    # Setup
    handler = DTMFLanguageHandler(call_id="test_16", session_manager=None)
    
    # Execute - Process valid digit
    result1 = await handler.validate_and_process_dtmf("1")
    assert result1.success == True
    assert result1.attempts == 0
    
    # Verify language is stored
    selected_lang = handler.get_selected_language()
    assert selected_lang == LanguageCode.ENGLISH
    
    logger.info("✅ TEST 16 PASSED: DTMF handler maintains state")


# ============================================================================
# TEST 17: No Template Placeholders in Final Output
# ============================================================================

def test_no_template_placeholders_in_output():
    """TEST 17: Final greeting has no unrendered template placeholders"""
    from src.voice.personalized_greeting import generate_personalized_greeting
    
    # Execute multiple times
    for language in ["en", "hi", "bn"]:
        for patient_name in [None, "Rahul", "राहुल", "রাহুল"]:
            greeting = generate_personalized_greeting(
                language=language,
                patient_name=patient_name,
                is_existing_patient=True
            )
            
            # Verify no template placeholders
            assert "{" not in greeting
            assert "}" not in greeting
            assert len(greeting) > 0
    
    logger.info("✅ TEST 17 PASSED: No template placeholders in output")


# ============================================================================
# HELPER: Run all tests
# ============================================================================

if __name__ == "__main__":
    # Run with: pytest tests/test_dtmf_and_greeting.py -v
    pass
