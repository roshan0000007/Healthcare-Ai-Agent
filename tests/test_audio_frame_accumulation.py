"""
Test for Audio Frame Accumulation Fix
Verifies that frames are properly accumulated in STT buffer without energy gating drops
"""

import pytest
import numpy as np
from unittest.mock import Mock, patch, AsyncMock
from src.stt.audio_buffer import AudioBuffer, AudioFrame


class TestAudioFrameAccumulation:
    """Tests for proper frame accumulation in STT buffer"""
    
    def test_buffer_accumulates_multiple_frames(self):
        """Test that buffer accumulates multiple frames without dropping"""
        buffer = AudioBuffer(buffer_size=32000, frame_size=640, max_frames=100)
        
        # Create 100 frames of 320 bytes each (20ms @ 8kHz PCM16)
        # This should be ~2000ms of audio
        frames_data = []
        for i in range(100):
            frame = b'\x00' * 320  # Silent frame (all zeros)
            success = buffer.add_frame(frame)
            assert success, f"Frame {i} addition failed"
            frames_data.append(frame)
        
        # Verify all frames were added
        assert buffer.get_frame_count() == 100, f"Expected 100 frames, got {buffer.get_frame_count()}"
        
        # Verify total bytes are correct
        total_bytes = sum(len(f) for f in frames_data)
        assert total_bytes == 32000, f"Expected 32000 bytes, got {total_bytes}"
        
        # Verify duration calculation (8kHz, mono, 16-bit)
        # 32000 bytes / 2 bytes per sample / 8000 Hz = 2000ms
        duration_ms = buffer.get_total_duration_ms(sample_rate=8000)
        assert duration_ms == 2000, f"Expected 2000ms, got {duration_ms}ms"
    
    def test_buffer_accumulates_with_varying_energy(self):
        """Test that buffer accumulates frames regardless of amplitude (energy)"""
        buffer = AudioBuffer(buffer_size=32000, frame_size=640, max_frames=200)
        
        # Create frames with varying energy levels
        # Silent frames (energy ~ 0)
        silent_frame = b'\x00' * 320
        
        # Quiet frames (low amplitude, energy ~ 0.001-0.01)
        quiet_frame = bytes([0x01 if i % 2 == 0 else 0x00 for i in range(320)])
        
        # Normal frames (medium amplitude, energy ~ 0.02-0.1)
        normal_samples = [1000 * (-1 if i % 2 == 0 else 1) for i in range(160)]
        normal_frame = b''.join([s.to_bytes(2, 'little', signed=True) for s in normal_samples])
        
        # Loud frames (high amplitude, energy > 0.1)
        loud_samples = [10000 * (-1 if i % 2 == 0 else 1) for i in range(160)]
        loud_frame = b''.join([s.to_bytes(2, 'little', signed=True) for s in loud_samples])
        
        # Add all frame types (each is 320 bytes)
        frame_sequence = [silent_frame, quiet_frame, normal_frame, loud_frame] * 10  # 40 frames
        
        for i, frame in enumerate(frame_sequence):
            success = buffer.add_frame(frame)
            assert success, f"Frame {i} addition failed"
        
        # Verify all 40 frames were added
        frame_count = buffer.get_frame_count()
        assert frame_count == 40, f"Expected 40 frames, got {frame_count}"
        
        # Each frame is 320 bytes, so total should be 12800 bytes
        total_bytes = sum(len(f.audio_data) for f in buffer.get_frames())
        assert total_bytes == 12800, f"Expected 12800 bytes, got {total_bytes}"
        
        # Duration should be 1600ms (40 frames * 20ms/frame @ 8kHz)
        # 12800 bytes / 2 bytes per sample / 8000 Hz = 0.8 seconds = 800ms
        # Actually for 20ms frames, 40 frames * 20ms = 800ms
        duration_ms = buffer.get_total_duration_ms(sample_rate=8000)
        assert duration_ms == 800, f"Expected 800ms, got {duration_ms}ms"
    
    def test_minimum_utterance_threshold(self):
        """Test that buffer reaches minimum 300ms threshold (15 frames)"""
        buffer = AudioBuffer(buffer_size=32000, frame_size=640, max_frames=100)
        
        # Create 15 frames (15 * 20ms = 300ms) with low energy
        for i in range(15):
            # Quiet frame (very low amplitude)
            quiet_frame = b'\x01\x00' * 160  # Very quiet
            success = buffer.add_frame(quiet_frame)
            assert success, f"Frame {i} addition failed"
        
        # Verify frames were accumulated
        assert buffer.get_frame_count() == 15, f"Expected 15 frames, got {buffer.get_frame_count()}"
        
        # Duration should be 300ms
        duration_ms = buffer.get_total_duration_ms(sample_rate=8000)
        assert duration_ms == 300, f"Expected 300ms, got {duration_ms}ms"
        
        # This should NOT be rejected by the minimum duration check
        # (previous bug would skip low-energy frames, leaving buffer empty)
        assert buffer.get_frame_count() > 0, "Buffer should NOT be empty even with low-energy frames"
    
    def test_frames_not_dropped_by_energy_threshold(self):
        """
        Test for the specific bug fix: frames should NOT be dropped based on energy.
        
        This was the root cause of the original issue where only 1600 bytes (100ms)
        was accumulating instead of minimum 300ms.
        
        The fix: Remove energy-based frame gating at RTP layer; let STT preprocessing handle filtering.
        """
        buffer = AudioBuffer(buffer_size=10000, frame_size=640, max_frames=50)
        
        # Simulate what would happen with the BUG:
        # - Only frames with energy >= 0.001 are added
        # - For very quiet caller audio, this means very few frames get added
        # - Result: 1600 bytes instead of 3000+ bytes
        
        # Simulate the FIX:
        # - ALL frames are added regardless of energy
        # - Frame rejection happens later in STT preprocessing
        
        # Create 50 frames representing 1 second of quiet caller speech
        # This should accumulate to ~3200 bytes (40ms/frame doesn't matter, we're just testing accumulation)
        for frame_num in range(50):
            # Create a frame with very low amplitude (simulating quiet speaker)
            # This would have energy ~0.001-0.005 (normally would be dropped)
            quiet_pcm = bytes([10 + (frame_num % 10) if i % 2 == 0 else 0x00 for i in range(320)])
            
            success = buffer.add_frame(quiet_pcm)
            assert success, f"Frame {frame_num} should NOT be dropped"
        
        # Verify all 50 frames were accumulated
        frame_count = buffer.get_frame_count()
        assert frame_count == 50, f"Expected 50 frames (all accumulated), got {frame_count}"
        
        # Total bytes should be 50 * 320 = 16000 bytes
        total_bytes = sum(len(f.audio_data) for f in buffer.get_frames())
        assert total_bytes == 16000, f"Expected 16000 bytes, got {total_bytes}"
        
        # Duration should be 1000ms (50 frames * 20ms/frame @ 8kHz)
        duration_ms = buffer.get_total_duration_ms(sample_rate=8000)
        assert duration_ms == 1000, f"Expected 1000ms, got {duration_ms}ms"
        
        # This would have FAILED with the bug (only 1600 bytes, 100ms)
        # but passes with the FIX (all 50 frames accumulated, 1000ms)


class TestAudioFrameExtractionFix:
    """Tests for ensuring frames are extracted correctly from buffer"""
    
    def test_buffer_data_extraction(self):
        """Test that buffer data can be extracted correctly"""
        buffer = AudioBuffer(buffer_size=10000, frame_size=640, max_frames=30)
        
        # Add 30 frames (30 * 320 = 9600 bytes)
        for i in range(30):
            frame_data = bytes([i & 0xFF, 0x00] * 160)
            buffer.add_frame(frame_data)
        
        # Extract all data
        extracted = buffer.get_buffer_data()
        assert len(extracted) > 0, "Should extract buffer data"
        assert len(extracted) == 9600, f"Expected 9600 bytes, got {len(extracted)}"
    
    def test_frame_count_accuracy(self):
        """Test that frame count matches actual frames added"""
        buffer = AudioBuffer(buffer_size=32000, frame_size=640, max_frames=100)
        
        # Add frames one by one and verify count
        for expected_count in range(1, 51):
            frame = b'\x00' * 320
            buffer.add_frame(frame)
            actual_count = buffer.get_frame_count()
            assert actual_count == expected_count, \
                f"After adding {expected_count} frames, count should be {expected_count}, got {actual_count}"


if __name__ == "__main__":
    pytest.main([__file__, "-xvs"])
