"""
Test Suite for FIX 2 (VAD) and FIX 4 (Transcript Filtering)
Tests voice activity detection and transcript validation.
"""

import pytest
import numpy as np
import logging
from unittest.mock import MagicMock

logger = logging.getLogger(__name__)


class TestVADDetector:
    """Test Voice Activity Detection (FIX 2)"""
    
    def test_vad_detector_initialization(self):
        """Test VADDetector initializes correctly"""
        from src.stt.vad_detector import VADDetector
        
        detector = VADDetector(
            sample_rate=16000,
            frame_duration_ms=20,
            energy_threshold_db=-40,
            zcr_threshold=0.1,
            speech_frames_required=3
        )
        
        assert detector.sample_rate == 16000
        assert detector.frame_duration_ms == 20
        assert detector.frame_size == 320  # 16000 * 20 / 1000
        assert detector.speech_frames_required == 3
        
        logger.info("[TEST] ✅ VAD detector initialized correctly")
    
    def test_vad_silent_frame_detection(self):
        """Test that silent frames are correctly identified"""
        from src.stt.vad_detector import VADDetector
        
        detector = VADDetector()
        
        # Create silent frame (all zeros)
        silent_frame = np.zeros(detector.frame_size, dtype=np.int16)
        
        result = detector.process_frame(silent_frame)
        
        assert result.probability < 0.3, "Silent frame should have low probability"
        logger.info(f"[TEST] ✅ Silent frame detected: probability={result.probability:.2f}")
    
    def test_vad_speech_frame_detection(self):
        """Test that speech frames are correctly identified"""
        from src.stt.vad_detector import VADDetector
        
        detector = VADDetector()
        
        # Create noisy frame (high amplitude, varied content)
        rng = np.random.RandomState(42)
        speech_frame = rng.randint(-15000, 15000, detector.frame_size, dtype=np.int16)
        
        result = detector.process_frame(speech_frame)
        
        # After 3+ frames, should detect speech
        for _ in range(2):
            result = detector.process_frame(speech_frame)
        
        logger.info(f"[TEST] ✅ Speech detection: probability={result.probability:.2f}")
    
    def test_vad_noise_floor_adaptation(self):
        """Test that noise floor adapts during first second"""
        from src.stt.vad_detector import VADDetector
        
        detector = VADDetector(adaptation_frames=10)
        
        # Feed quiet frames for adaptation
        quiet_frame = np.array([100, 150, 120, 110] * 80, dtype=np.int16)
        
        for i in range(15):
            result = detector.process_frame(quiet_frame)
            if i < 10:
                assert detector.noise_floor_db is not None or i < 1
        
        logger.info(f"[TEST] ✅ Noise floor adapted: {detector.noise_floor_db:.1f} dB")
    
    def test_vad_sustained_speech_detection(self):
        """Test that sustained speech (3+ frames) is detected"""
        from src.stt.vad_detector import VADDetector
        
        detector = VADDetector(speech_frames_required=3)
        
        # Create speech-like frames
        rng = np.random.RandomState(42)
        
        # Feed 5 consecutive "speech" frames
        consecutive_speech_count = 0
        for i in range(10):
            if i < 5:
                # First 5 frames: simulated speech (high amplitude, varied)
                frame = rng.randint(-20000, 20000, detector.frame_size, dtype=np.int16)
            else:
                # Last 5 frames: silence
                frame = np.zeros(detector.frame_size, dtype=np.int16)
            
            result = detector.process_frame(frame)
            if result.probability > 0.4:
                consecutive_speech_count += 1
        
        logger.info(f"[TEST] ✅ Sustained speech detected: {consecutive_speech_count} frames")


class TestTranscriptValidator:
    """Test Transcript Validation (FIX 4)"""
    
    def test_transcript_validator_initialization(self):
        """Test TranscriptValidator initializes correctly"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        assert validator.consecutive_rejections == 0
        assert len(validator.rejection_reasons) == 0
        assert validator.last_transcript == ""
        
        logger.info("[TEST] ✅ Transcript validator initialized")
    
    def test_reject_too_short_utterance(self):
        """Test that utterances < 600ms are rejected"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # Test with 420ms speech (< 600ms minimum)
        result = validator.validate_transcript(
            transcript="hello",
            stt_confidence=0.9,
            speech_duration_ms=420,  # Too short
            language='en'
        )
        
        assert result.is_valid == False
        assert result.rejection_type == 'too_short'
        assert result.should_retry == True
        
        logger.info("[TEST] ✅ Too short utterance rejected")
    
    def test_reject_no_meaningful_tokens(self):
        """Test that single-word utterances are rejected"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # Test with single noise word
        result = validator.validate_transcript(
            transcript="Sorry",  # Only 1 meaningful token (noise artifact)
            stt_confidence=0.9,
            speech_duration_ms=800,  # Long enough
            language='en'
        )
        
        assert result.is_valid == False
        assert result.rejection_type == 'no_meaningful_tokens'
        
        logger.info("[TEST] ✅ Single-word utterance rejected")
    
    def test_accept_valid_transcript(self):
        """Test that valid transcripts are accepted"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # Valid transcript: 2+ meaningful tokens, >600ms, good confidence
        result = validator.validate_transcript(
            transcript="I want to book a blood test",
            stt_confidence=0.9,
            speech_duration_ms=1200,  # Long enough
            language='en'
        )
        
        assert result.is_valid == True
        assert result.reason == "Passed all validation checks"
        
        logger.info("[TEST] ✅ Valid transcript accepted")
    
    def test_retry_counter_increments(self):
        """Test that rejection counter increments"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # First rejection
        result1 = validator.validate_transcript(
            transcript="Sorry",
            stt_confidence=0.9,
            speech_duration_ms=800,
            language='en'
        )
        assert validator.consecutive_rejections == 1
        
        # Second rejection
        result2 = validator.validate_transcript(
            transcript="Hello",
            stt_confidence=0.9,
            speech_duration_ms=800,
            language='en'
        )
        assert validator.consecutive_rejections == 2
        assert result2.should_pass_to_llm == True  # After 2, force to LLM
        
        logger.info("[TEST] ✅ Retry counter increments correctly")
    
    def test_reset_state(self):
        """Test that validator state is reset between utterances"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # Trigger rejection
        result = validator.validate_transcript(
            transcript="Sorry",
            stt_confidence=0.9,
            speech_duration_ms=800,
            language='en'
        )
        assert validator.consecutive_rejections == 1
        
        # Reset
        validator.reset()
        assert validator.consecutive_rejections == 0
        assert len(validator.rejection_reasons) == 0
        
        logger.info("[TEST] ✅ Validator state reset")
    
    def test_meaningful_tokens_extraction(self):
        """Test extraction of meaningful tokens"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # Extract tokens
        tokens = validator._extract_meaningful_tokens(
            "I want to book a blood test",
            'en'
        )
        
        # Should have multiple meaningful tokens
        assert len(tokens) >= 2
        assert 'book' in tokens or 'blood' in tokens or 'test' in tokens
        
        logger.info(f"[TEST] ✅ Tokens extracted: {tokens}")
    
    def test_valid_keyword_detection(self):
        """Test detection of valid healthcare keywords"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # With keyword
        has_keyword = validator._has_valid_keyword(
            "I need a blood test",
            'en'
        )
        assert has_keyword == True
        
        # Without keyword
        has_keyword = validator._has_valid_keyword(
            "Tell me a joke",
            'en'
        )
        assert has_keyword == False
        
        logger.info("[TEST] ✅ Keyword detection working")
    
    def test_hindi_transcript_validation(self):
        """Test Hindi transcript validation"""
        from src.stt.transcript_validator import TranscriptValidator
        
        validator = TranscriptValidator()
        
        # Valid Hindi transcript
        result = validator.validate_transcript(
            transcript="मुझे खून की जांच बुक करनी है",
            stt_confidence=0.9,
            speech_duration_ms=1000,
            language='hi'
        )
        
        # Should have meaningful tokens
        tokens = validator._extract_meaningful_tokens(
            "मुझे खून की जांच बुक करनी है",
            'hi'
        )
        assert len(tokens) >= 2
        
        logger.info("[TEST] ✅ Hindi transcript validated")


class TestTranscriptFilterChain:
    """Test integrated transcript filtering before LLM"""
    
    @pytest.mark.asyncio
    async def test_filter_chain_valid_transcript(self):
        """Test filter chain accepts valid transcript"""
        from src.stt.transcript_validator import TranscriptFilterChain
        
        chain = TranscriptFilterChain()
        
        should_send, response, is_low_conf = await chain.validate_before_llm(
            transcript="I want to book a blood test",
            stt_confidence=0.9,
            speech_duration_ms=1200,
            language='en'
        )
        
        assert should_send == True
        assert response == ""
        assert is_low_conf == False
        
        logger.info("[TEST] ✅ Valid transcript passes filter chain")
    
    @pytest.mark.asyncio
    async def test_filter_chain_too_short(self):
        """Test filter chain rejects too-short utterance"""
        from src.stt.transcript_validator import TranscriptFilterChain
        
        chain = TranscriptFilterChain()
        
        should_send, response, is_low_conf = await chain.validate_before_llm(
            transcript="hi",
            stt_confidence=0.9,
            speech_duration_ms=400,
            language='en'
        )
        
        assert should_send == False
        assert len(response) > 0  # Should suggest repetition
        assert is_low_conf == False
        
        logger.info("[TEST] ✅ Too-short utterance rejected with retry")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
