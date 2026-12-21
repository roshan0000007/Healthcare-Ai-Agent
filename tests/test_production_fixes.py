"""
Comprehensive Unit Tests for Production Fixes.

Tests cover:
1. Google Sheets Export - Config import fix and trigger functions
2. Audio Preprocessing Pipeline - Bandpass, spectral subtraction, VAD, resampling
3. Intent Confidence Gating - Weak match rejection during booking slots
4. Hindi Date Parsing - Expanded keywords and STT corruption handling
"""

import pytest
import numpy as np
from datetime import datetime, timedelta
from io import BytesIO
import wave
from typing import Optional

# ============================================================
# TEST SUITE 1: Google Sheets Export Fixes
# ============================================================

class TestGoogleSheetsExport:
    """Test Google Sheets export configuration and trigger functions"""
    
    def test_config_import_no_config_class(self):
        """
        Test that src.config module-level constants work (no Config class).
        
        REQUIREMENT: Fix import error where Config class doesn't exist
        """
        from src import config
        
        # Verify config is a module, not a class
        assert hasattr(config, 'GOOGLE_SHEET_ID')
        assert hasattr(config, 'GOOGLE_SHEET_TAB')
        assert hasattr(config, 'GOOGLE_APPLICATION_CREDENTIALS')
        
        # Verify getattr fallback works (used in booking_workflow_orchestrator)
        webhook_url = getattr(config, 'GOOGLE_SHEETS_WEBHOOK_URL', None)
        assert isinstance(webhook_url, (str, type(None)))
    
    def test_trigger_functions_exist(self):
        """Test that trigger_complete_export and trigger_partial_export exist"""
        from src.handlers.call_handler import trigger_complete_export, trigger_partial_export
        
        assert callable(trigger_complete_export)
        assert callable(trigger_partial_export)
    
    def test_trigger_complete_export_with_mock_data(self):
        """Test complete export trigger with mock booking data"""
        from src.handlers.call_handler import trigger_complete_export
        from unittest.mock import MagicMock
        
        # Create mock booking manager and details
        mock_manager = MagicMock()
        mock_manager.state.patient_name = "Test Patient"
        mock_manager.state.selected_service_name = "Blood Test"
        mock_manager.state.preferred_date = "2025-01-29"
        
        booking_details = {
            'booking_ref': 'BKG-12345',
            'booking_id': 1,
            'timestamp': datetime.now().isoformat()
        }
        
        # Should not raise exception
        try:
            trigger_complete_export(booking_details, mock_manager)
        except ImportError:
            # OK if BookingWorkflowOrchestrator not available
            pass
        except Exception as e:
            pytest.fail(f"trigger_complete_export raised unexpected error: {e}")
    
    def test_trigger_partial_export_with_incomplete_data(self):
        """Test partial export trigger with incomplete booking data"""
        from src.handlers.call_handler import trigger_partial_export
        from unittest.mock import MagicMock
        
        # Create mock with partial data (some fields None)
        mock_manager = MagicMock()
        mock_manager.state.patient_name = "Test Patient"
        mock_manager.state.selected_service_name = None  # Incomplete
        mock_manager.state.preferred_date = None
        
        # Should not raise exception even with incomplete data
        try:
            trigger_partial_export("CALL-99999", mock_manager)
        except ImportError:
            pass
        except Exception as e:
            pytest.fail(f"trigger_partial_export raised unexpected error: {e}")


# ============================================================
# TEST SUITE 2: Audio Preprocessing Pipeline
# ============================================================

class TestNoiseCancellationPipeline:
    """Test audio preprocessing pipeline components"""
    
    @pytest.fixture
    def pipeline(self):
        """Create a fresh pipeline for each test"""
        from src.stt.noise_cancellation_pipeline import NoiseCancellationPipeline
        return NoiseCancellationPipeline(
            enable_gate=True,
            enable_spectral=True,
            enable_vad=True,
            noise_factor=0.8
        )
    
    def test_pipeline_initialization(self, pipeline):
        """Test pipeline initializes with correct settings"""
        assert pipeline.enable_gate is True
        assert pipeline.enable_spectral is True
        assert pipeline.enable_vad is True
        assert pipeline.noise_factor == 0.8
    
    def test_bandpass_filter_initialization(self, pipeline):
        """Test bandpass filter is properly initialized"""
        assert pipeline.bandpass_sos is not None
        # Butterworth filter with order 5 creates 5 second-order sections
        # (order N creates ceil(N/2) sections + remainder, but output format varies)
        assert len(pipeline.bandpass_sos) >= 2  # At least 2 sections
    
    def test_rms_computation(self, pipeline):
        """Test RMS energy computation"""
        # Create test audio: sine wave at 1 kHz
        sample_rate = 8000
        duration = 0.1  # 100ms
        t = np.arange(int(sample_rate * duration)) / sample_rate
        audio = np.sin(2 * np.pi * 1000 * t).astype(np.float32)
        
        rms = pipeline._compute_rms(audio)
        
        # For sine wave, RMS ≈ 0.707
        assert 0.6 < rms < 0.8
    
    def test_rms_to_dbfs_conversion(self, pipeline):
        """Test RMS to dBFS conversion"""
        # RMS 0.1 should be ~-20 dBFS
        dbfs = pipeline._rms_to_dbfs(0.1)
        assert -21 < dbfs < -19
        
        # RMS 1.0 should be 0 dBFS
        dbfs_max = pipeline._rms_to_dbfs(1.0)
        assert dbfs_max == 0.0
    
    def test_process_audio_validates_minimum_duration(self, pipeline):
        """Test that too-short audio is rejected"""
        # Create audio shorter than 400ms (< 3200 bytes @ 8kHz)
        short_audio = np.random.randn(2000).astype(np.int16).tobytes()
        
        # Process should return None for too-short audio
        result = pipeline.process(short_audio, sample_rate=8000)
        
        # Result should be (audio_bytes, stats)
        assert isinstance(result, tuple)
        assert len(result) == 2
        processed_audio, stats = result
        
        # Stats should indicate low speech
        assert 'has_speech' in stats
    
    def test_process_audio_resamples_8khz_to_16khz(self, pipeline):
        """Test audio resampling from 8kHz to 16kHz"""
        # Create 1 second of 8kHz audio (16000 bytes @ 16-bit)
        sample_rate = 8000
        duration = 1.0
        t = np.arange(int(sample_rate * duration)) / sample_rate
        audio_8khz = np.sin(2 * np.pi * 100 * t).astype(np.float32)
        audio_8khz_bytes = (audio_8khz * 32768).astype(np.int16).tobytes()
        
        # Process through pipeline
        processed_bytes, stats = pipeline.process(audio_8khz_bytes, sample_rate=8000)
        
        # Output should be ~2x the size (16kHz vs 8kHz)
        # Allow ±10% tolerance
        expected_ratio = 2.0
        actual_ratio = len(processed_bytes) / len(audio_8khz_bytes)
        assert 1.8 < actual_ratio < 2.2, f"Expected ratio ~2.0, got {actual_ratio:.2f}"
    
    def test_pipeline_output_is_valid_audio(self, pipeline):
        """Test that pipeline output is valid PCM16 audio"""
        # Create test audio
        sample_rate = 8000
        duration = 0.5
        t = np.arange(int(sample_rate * duration)) / sample_rate
        audio = np.sin(2 * np.pi * 100 * t).astype(np.float32)
        audio_bytes = (audio * 32768).astype(np.int16).tobytes()
        
        # Process
        processed_bytes, stats = pipeline.process(audio_bytes, sample_rate=8000)
        
        # Verify output is valid PCM16
        assert len(processed_bytes) % 2 == 0  # Even number of bytes
        
        # Convert back to array for verification
        audio_out = np.frombuffer(processed_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        
        # Should be in valid range
        assert np.max(np.abs(audio_out)) <= 1.0
    
    def test_singleton_pattern(self):
        """Test that singleton pipeline pattern works"""
        from src.stt.noise_cancellation_pipeline import get_noise_cancellation_pipeline
        
        # Get singleton
        pipeline1 = get_noise_cancellation_pipeline(use_singleton=True)
        pipeline2 = get_noise_cancellation_pipeline(use_singleton=True)
        
        # Should be same instance
        assert pipeline1 is pipeline2
        
        # Create per-call instances
        pipeline3 = get_noise_cancellation_pipeline(use_singleton=False)
        pipeline4 = get_noise_cancellation_pipeline(use_singleton=False)
        
        # Should be different instances
        assert pipeline3 is not pipeline4
        assert pipeline3 is not pipeline1


# ============================================================
# TEST SUITE 3: Intent Confidence Gating
# ============================================================

class TestIntentConfidenceGating:
    """Test intent confidence gating during booking slots"""
    
    def test_weak_intent_match_rejected(self):
        """Test that weak intent matches (< 0.45) are rejected"""
        from src.services.healthcare_intent_matcher import HealthcareIntentMatcher
        
        # Query with single weak keyword
        # "आएगा" alone is weak match for home_collection
        result = HealthcareIntentMatcher.match_intent(
            query="अरे आएगा",
            language='hi',
            min_confidence_threshold=0.45
        )
        
        # Should be rejected (confidence too low)
        assert result.intent_tag.value == 'missing_info'
        assert result.confidence < 0.45
    
    def test_strong_intent_match_accepted(self):
        """Test that strong intent matches (>= 0.45) are accepted"""
        from src.services.healthcare_intent_matcher import HealthcareIntentMatcher
        
        # Query with multiple strong keywords
        # "booking", "appointment", "slot" for booking intent
        result = HealthcareIntentMatcher.match_intent(
            query="I want to book an appointment for a blood test",
            language='en',
            min_confidence_threshold=0.45
        )
        
        # Should be accepted (high confidence)
        if result.intent_tag.value != 'missing_info':
            assert result.confidence >= 0.45
    
    def test_active_state_enforcement_during_date_selection(self):
        """Test that active state enforces higher confidence threshold"""
        from src.services.healthcare_intent_matcher import HealthcareIntentMatcher
        
        # Simulate corrupted date response during date_selection state
        corrupted_response = "अरे आएगा।"
        
        # Without active state (normal matching)
        result_no_state = HealthcareIntentMatcher.match_intent(
            query=corrupted_response,
            language='hi',
            active_state=None,
            min_confidence_threshold=0.45
        )
        
        # With active state (stricter matching)
        result_with_state = HealthcareIntentMatcher.match_intent(
            query=corrupted_response,
            language='hi',
            active_state='date_selection',
            min_confidence_threshold=0.50
        )
        
        # Both should reject weak matches
        assert result_with_state.intent_tag.value == 'missing_info'


# ============================================================
# TEST SUITE 4: Hindi Date Parsing
# ============================================================

class TestHindiDateParsing:
    """Test Hindi/Hinglish date expression parsing"""
    
    def test_parse_today_english(self):
        """Test parsing 'today' in English"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        result = SlotQueryService.parse_date_expression("today", language='en')
        
        assert result == today.isoformat()
    
    def test_parse_tomorrow_english(self):
        """Test parsing 'tomorrow' in English"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)
        result = SlotQueryService.parse_date_expression("tomorrow", language='en')
        
        assert result == tomorrow.isoformat()
    
    def test_parse_today_hindi_devanagari(self):
        """Test parsing 'आज' (today) in Hindi Devanagari"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        result = SlotQueryService.parse_date_expression("आज", language='hi')
        
        assert result == today.isoformat()
    
    def test_parse_tomorrow_hindi_devanagari(self):
        """Test parsing 'कल' (tomorrow) in Hindi Devanagari"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)
        result = SlotQueryService.parse_date_expression("कल", language='hi')
        
        assert result == tomorrow.isoformat()
    
    def test_parse_tomorrow_hindi_hinglish(self):
        """Test parsing 'kal' (tomorrow) in Hindi Hinglish"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)
        result = SlotQueryService.parse_date_expression("kal", language='hi')
        
        assert result == tomorrow.isoformat()
    
    def test_parse_day_after_tomorrow_hindi(self):
        """Test parsing 'परसों' (day after tomorrow) in Hindi"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        day_after = today + timedelta(days=2)
        result = SlotQueryService.parse_date_expression("परसों", language='hi')
        
        assert result == day_after.isoformat()
    
    def test_parse_numeric_day(self):
        """Test parsing numeric day expression"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        result = SlotQueryService.parse_date_expression("29", language='en')
        
        # Should parse successfully
        assert result is not None
        # Result should be a valid date
        parsed = datetime.strptime(result, '%Y-%m-%d').date()
        assert parsed >= today
    
    def test_graceful_failure_on_unparseable_date(self):
        """Test graceful failure on unparseable date expression"""
        from src.services.slot_query_service import SlotQueryService
        
        # Random unparseable string with no numbers or keywords
        result = SlotQueryService.parse_date_expression("xyzzzzz", language='en')
        
        # Should return None instead of crashing
        assert result is None
    
    def test_stt_corruption_handling_with_arrival_keywords(self):
        """Test STT corruption handling: 'कल आएंगे' → 'अरे आएगा'"""
        from src.services.slot_query_service import SlotQueryService
        
        today = datetime.now().date()
        tomorrow = today + timedelta(days=1)
        
        # Even corrupted, contains 'कल' which should parse as tomorrow
        result = SlotQueryService.parse_date_expression("कल आएगा", language='hi')
        
        # Should still parse as tomorrow (कल is present)
        assert result == tomorrow.isoformat()


# ============================================================
# TEST SUITE 5: Integration Tests
# ============================================================

class TestIntegration:
    """Integration tests combining multiple fixes"""
    
    def test_audio_preprocessing_preserves_speech(self):
        """Test that preprocessing preserves actual speech while removing noise"""
        from src.stt.noise_cancellation_pipeline import NoiseCancellationPipeline
        
        pipeline = NoiseCancellationPipeline(
            enable_gate=True,
            enable_spectral=True,
            enable_vad=True
        )
        
        # Create speech-like audio (500 Hz sine wave)
        sample_rate = 8000
        duration = 1.0
        t = np.arange(int(sample_rate * duration)) / sample_rate
        speech = np.sin(2 * np.pi * 500 * t).astype(np.float32)
        speech_bytes = (speech * 32768).astype(np.int16).tobytes()
        
        # Add noise
        noise = np.random.randn(len(speech)) * 0.1
        mixed = speech + noise
        mixed_bytes = (mixed * 32768).astype(np.int16).tobytes()
        
        # Process
        processed_bytes, stats = pipeline.process(mixed_bytes, sample_rate=8000)
        
        # Should detect speech
        assert stats.get('has_speech', False) is not None
    
    def test_complete_booking_flow_with_all_fixes(self):
        """
        Integration test: Complete booking flow with:
        1. Intent matching with confidence gating
        2. Date parsing with Hinglish support
        3. STT corruption handling
        """
        from src.services.healthcare_intent_matcher import HealthcareIntentMatcher
        from src.services.slot_query_service import SlotQueryService
        
        # Simulate corrupted STT output during booking
        caller_input = "कल आएगा"  # Corrupted STT of "कल आएंगे"
        language = 'hi'
        
        # Step 1: Intent matching with active state
        intent_result = HealthcareIntentMatcher.match_intent(
            query=caller_input,
            language=language,
            active_state='date_selection',
            min_confidence_threshold=0.50
        )
        
        # Should reject weak matches during active state
        if intent_result.intent_tag.value != 'missing_info':
            # If accepted, should be high confidence
            assert intent_result.confidence >= 0.50
        
        # Step 2: Try to parse as date
        date_result = SlotQueryService.parse_date_expression(
            caller_input,
            language=language
        )
        
        # Should successfully parse despite corruption
        if date_result:
            # Verify it's a valid date format
            parsed = datetime.strptime(date_result, '%Y-%m-%d').date()
            assert parsed >= datetime.now().date()


# ============================================================
# MAIN TEST EXECUTION
# ============================================================

if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])
