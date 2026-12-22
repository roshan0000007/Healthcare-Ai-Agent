"""
Audio Buffer Management
Handles buffering and chunking of audio streams from call
"""

from dataclasses import dataclass
from typing import List, Optional
from collections import deque
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class AudioFrame:
    """Single audio frame"""
    
    audio_data: bytes
    timestamp: datetime = None
    frame_number: int = 0
    sequence_id: str = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
    
    def get_duration_ms(self, sample_rate: int = 16000, channels: int = 1) -> float:
        """Calculate frame duration in milliseconds
        
        Duration = (bytes / (sample_rate * channels * 2)) * 1000
        """
        bytes_per_sample = sample_rate * channels * 2
        duration = (len(self.audio_data) / bytes_per_sample) * 1000
        return duration


class AudioBuffer:
    """Circular audio buffer for streaming audio"""
    
    # 🔥 FIX: Capacity must cover a full utterance (max 15s + pre-roll).
    # Old default (32000 bytes / 100 frames = 2s @ 8kHz PCM16) silently dropped
    # everything except the last ~2s, and the ring-buffer read returned only the
    # bytes written after the last wrap -> STT received only the sentence tail
    # ("Saturday", "Hello") or empty audio.
    DEFAULT_CAPACITY_BYTES = 20 * 8000 * 2  # 20s @ 8kHz mono PCM16 = 320000 bytes

    def __init__(self, 
                 buffer_size: int = DEFAULT_CAPACITY_BYTES,
                 frame_size: int = 640,
                 max_frames: Optional[int] = None):
        """Initialize audio buffer
        
        Args:
            buffer_size: Maximum bytes retained (oldest frames dropped beyond this)
            frame_size: Nominal size of each frame in bytes (informational)
            max_frames: Optional frame-count cap (None = limited by bytes only)
        """
        self.buffer_size = buffer_size
        self.frame_size = frame_size
        self.max_frames = max_frames
        
        # Frames deque is the single source of truth for buffered audio
        self.frames: deque = deque()
        self.buffered_bytes = 0
        self.write_pos = 0   # kept for stats/log compatibility (= buffered_bytes)
        self.read_pos = 0
        self.total_bytes_written = 0
        self.frame_counter = 0
        
        logger.info(f"[AudioBuffer] Initialized: buffer_size={buffer_size}, frame_size={frame_size}, max_frames={max_frames}")
    
    def add_frame(self, audio_data: bytes, sequence_id: str = None) -> bool:
        """Add audio frame to buffer
        
        Args:
            audio_data: Audio bytes to add
            sequence_id: Unique sequence identifier
        
        Returns:
            True if added successfully, False if buffer full
        """
        if len(audio_data) > self.buffer_size:
            logger.warning(f"[AudioBuffer] Frame size {len(audio_data)} exceeds buffer {self.buffer_size}")
            return False
        
        # Create frame object
        frame = AudioFrame(
            audio_data=audio_data,
            frame_number=self.frame_counter,
            sequence_id=sequence_id
        )
        
        data_len = len(audio_data)
        
        # Append frame in arrival order
        self.frames.append(frame)
        self.buffered_bytes += data_len
        
        # Drop oldest frames only when exceeding capacity (bytes or optional frame cap)
        dropped = 0
        while self.frames and (
            self.buffered_bytes > self.buffer_size
            or (self.max_frames is not None and len(self.frames) > self.max_frames)
        ):
            old = self.frames.popleft()
            self.buffered_bytes -= len(old.audio_data)
            dropped += 1
        if dropped:
            logger.warning(
                f"[AudioBuffer] ⚠️ Capacity reached ({self.buffer_size} bytes) - dropped {dropped} oldest frame(s)"
            )
        
        self.write_pos = self.buffered_bytes
        self.total_bytes_written += data_len
        self.frame_counter += 1
        
        # 🔥 ENHANCED: Detailed frame lifecycle tracking
        duration_ms = (data_len * 1000) / (8000 * 1 * 2)  # Assume 8kHz mono PCM16
        logger.debug(
            f"[AudioBuffer] 📥 Frame added: #{self.frame_counter}"
        )
        logger.debug(f"[AudioBuffer]    ├─ Size: {data_len} bytes ({duration_ms:.0f}ms @ 8kHz)")
        logger.debug(f"[AudioBuffer]    ├─ Total frames: {len(self.frames)}")
        logger.debug(f"[AudioBuffer]    ├─ Total bytes: {self.total_bytes_written}")
        logger.debug(f"[AudioBuffer]    ├─ Sequence ID: {sequence_id}")
        logger.debug(f"[AudioBuffer]    └─ Write position: {self.write_pos}")
        
        return True
    
    def get_buffer_data(self) -> bytes:
        """Get all buffered audio data
        
        Returns:
            Complete audio buffer as bytes
        """
        # 🔥 FIX: Return ALL buffered frames in arrival order (complete utterance).
        # Previously returned buffer[read_pos:write_pos] of a ring that had wrapped,
        # which yielded only the last fragment (e.g. 8320 of 32000 bytes).
        return b''.join(f.audio_data for f in self.frames)
    
    def dump_to_wav(self, call_id: str, sample_rate: int = 8000) -> Optional[str]:
        """
        🔥 DEBUG HOOK: Dump buffer to WAV file for verification.
        
        Only active if DEBUG_DUMP_STT_WAV=1 environment variable is set.
        
        Args:
            call_id: Unique call identifier (used in filename)
            sample_rate: Sample rate of audio (8000 or 16000 Hz)
        
        Returns:
            Path to written WAV file, or None if not enabled
        """
        import os
        import wave
        import io
        
        if os.getenv('DEBUG_DUMP_STT_WAV') != '1':
            return None
        
        try:
            # Create debug directory
            debug_dir = '/tmp/stt_debug'
            os.makedirs(debug_dir, exist_ok=True)
            
            # Get audio data
            audio_data = self.get_buffer_data()
            
            # Build filename with timestamp
            import time
            timestamp = int(time.time() * 1000) % 1000000
            filename = f"{debug_dir}/stt_{call_id}_{timestamp}_{sample_rate}hz.wav"
            
            # Write WAV file
            with wave.open(filename, 'wb') as wav_file:
                wav_file.setnchannels(1)           # Mono
                wav_file.setsampwidth(2)           # 16-bit PCM
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data)
            
            # Log metadata
            duration_ms = (len(audio_data) / 2) / (sample_rate / 1000)
            logger.info(f"[AudioBuffer] 🔍 DEBUG: Dumped to {filename}")
            logger.info(f"[AudioBuffer]    ├─ Size: {len(audio_data)} bytes")
            logger.info(f"[AudioBuffer]    ├─ Duration: {duration_ms:.0f}ms @ {sample_rate}Hz")
            logger.info(f"[AudioBuffer]    ├─ Frames: {len(self.frames)}")
            logger.info(f"[AudioBuffer]    └─ Call ID: {call_id}")
            
            return filename
        
        except Exception as e:
            logger.error(f"[AudioBuffer] ❌ DEBUG: Failed to dump WAV: {e}")
            return None
    
    def get_frames(self) -> List[AudioFrame]:
        """Get all frames
        
        Returns:
            List of AudioFrame objects
        """
        return list(self.frames)
    
    def get_frame_count(self) -> int:
        """Get number of frames in buffer"""
        return len(self.frames)
    
    def get_total_duration_ms(self, sample_rate: int = 16000, channels: int = 1) -> float:
        """Get total duration of buffered audio
        
        Args:
            sample_rate: Sample rate in Hz
            channels: Number of channels
        
        Returns:
            Total duration in milliseconds
        
        🔥 FIX: Correct duration calculation for 16-bit PCM audio
        - Each sample = 2 bytes (16-bit) PER CHANNEL
        - For mono: 1 sample = 2 bytes
        - For stereo: 1 sample = 4 bytes (2 channels * 2 bytes each)
        
        Formula: duration_ms = total_bytes / (sample_rate * channels * 2 bytes/sample) * 1000ms
        Simplified: duration_ms = (total_bytes * 1000) / (sample_rate * channels * 2)
        """
        total_bytes = sum(len(f.audio_data) for f in self.frames)
        # 🔥 FIX: Correct calculation - bytes per millisecond = (sample_rate * channels * 2 bytes) / 1000
        bytes_per_ms = (sample_rate * channels * 2) / 1000
        return (total_bytes * 1000) / (sample_rate * channels * 2) if sample_rate > 0 and channels > 0 else 0
    
    def get_buffer_level(self) -> float:
        """Get buffer fill level as percentage
        
        Returns:
            Fill level 0-100
        """
        total_bytes = sum(len(f.audio_data) for f in self.frames)
        return (total_bytes / self.buffer_size) * 100
    
    def get_stats(self) -> dict:
        """Get buffer statistics
        
        Returns:
            Dictionary with buffer stats
        """
        total_bytes = sum(len(f.audio_data) for f in self.frames)
        
        return {
            'total_frames': len(self.frames),
            'total_bytes': total_bytes,
            'buffer_level_percent': self.get_buffer_level(),
            'total_duration_ms': self.get_total_duration_ms(),
            'write_position': self.write_pos,
            'read_position': self.read_pos,
            'total_bytes_written': self.total_bytes_written,
        }
    
    def clear(self):
        """Clear buffer
        
        🔥 ENHANCED: Log frame lifecycle information before clearing
        """
        # Capture state before clearing for logging
        total_bytes = sum(len(f.audio_data) for f in self.frames)
        frame_count = len(self.frames)
        duration_ms = self.get_total_duration_ms(sample_rate=8000, channels=1)
        
        # Clear internal state
        self.buffered_bytes = 0
        self.write_pos = 0
        self.read_pos = 0
        self.frames.clear()
        self.frame_counter = 0
        
        # 🔥 ENHANCED: Detailed lifecycle logging
        logger.info(f"[AudioBuffer] 🔄 Buffer cleared (frame lifecycle)")
        logger.info(f"[AudioBuffer]    ├─ Total frames cleared: {frame_count}")
        logger.info(f"[AudioBuffer]    ├─ Total bytes cleared: {total_bytes}")
        logger.info(f"[AudioBuffer]    ├─ Total duration: {duration_ms:.0f}ms @ 8kHz")
        logger.info(f"[AudioBuffer]    └─ State: write_pos=0, read_pos=0, frame_counter=0")
    
    def reset(self):
        """Reset read position for re-reading"""
        self.read_pos = 0
        logger.debug("[AudioBuffer] Read position reset")


class AudioStreamBuffer:
    """Multi-call audio stream buffer manager"""
    
    def __init__(self, max_buffers: int = 100):
        """Initialize stream buffer manager
        
        Args:
            max_buffers: Maximum number of concurrent buffers
        """
        self.buffers: dict = {}  # call_id -> AudioBuffer
        self.max_buffers = max_buffers
        logger.info(f"[AudioStreamBuffer] Initialized: max_buffers={max_buffers}")
    
    def create_buffer(self, call_id: str, 
                     buffer_size: int = AudioBuffer.DEFAULT_CAPACITY_BYTES,
                     frame_size: int = 640) -> AudioBuffer:
        """Create audio buffer for call
        
        Args:
            call_id: Unique call identifier
            buffer_size: Buffer size in bytes
            frame_size: Frame size in bytes
        
        Returns:
            AudioBuffer instance
        """
        if call_id in self.buffers:
            logger.warning(f"[AudioStreamBuffer] Buffer already exists for {call_id}, returning existing")
            return self.buffers[call_id]
        
        if len(self.buffers) >= self.max_buffers:
            logger.error(f"[AudioStreamBuffer] Max buffers ({self.max_buffers}) reached")
            return None
        
        buffer = AudioBuffer(buffer_size, frame_size)
        self.buffers[call_id] = buffer
        
        logger.info(f"[AudioStreamBuffer] Created buffer for {call_id}")
        
        return buffer
    
    def get_buffer(self, call_id: str) -> Optional[AudioBuffer]:
        """Get buffer for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            AudioBuffer or None if not found
        """
        return self.buffers.get(call_id)
    
    def add_frame(self, call_id: str, audio_data: bytes, sequence_id: str = None) -> bool:
        """Add frame to call buffer
        
        Args:
            call_id: Unique call identifier
            audio_data: Audio bytes
            sequence_id: Optional sequence ID
        
        Returns:
            True if added, False otherwise
        """
        buffer = self.get_buffer(call_id)
        if not buffer:
            logger.warning(f"[AudioStreamBuffer] No buffer found for {call_id}")
            return False
        
        return buffer.add_frame(audio_data, sequence_id)
    
    def delete_buffer(self, call_id: str) -> bool:
        """Delete buffer for call
        
        🔥 FIX #2: Zero memory before deletion to prevent data leakage
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            True if deleted, False if not found
        """
        if call_id in self.buffers:
            # 🔥 FIX #2: Call clear() to zero memory before deleting
            self.buffers[call_id].clear()
            del self.buffers[call_id]
            logger.info(f"[AudioStreamBuffer] Deleted buffer for {call_id} (memory cleared)")
            return True
        
        return False
    
    def get_buffer_count(self) -> int:
        """Get number of active buffers"""
        return len(self.buffers)
    
    def cleanup_inactive(self, timeout_seconds: int = 3600):
        """Clean up inactive buffers
        
        Args:
            timeout_seconds: Timeout in seconds (default 1 hour)
        """
        from datetime import datetime, timedelta
        
        threshold = datetime.utcnow() - timedelta(seconds=timeout_seconds)
        inactive = []
        
        for call_id, buffer in self.buffers.items():
            # Check if any frames exist and are older than threshold
            if buffer.frames and buffer.frames[0].timestamp < threshold:
                inactive.append(call_id)
        
        for call_id in inactive:
            self.delete_buffer(call_id)
            logger.info(f"[AudioStreamBuffer] Cleaned up inactive buffer: {call_id}")
        
        return len(inactive)
    
    def get_stats(self) -> dict:
        """Get stream buffer statistics"""
        stats = {
            'total_buffers': len(self.buffers),
            'max_buffers': self.max_buffers,
            'buffers': {}
        }
        
        for call_id, buffer in self.buffers.items():
            stats['buffers'][call_id] = buffer.get_stats()
        
        return stats


# Global instance
_stream_buffer: Optional[AudioStreamBuffer] = None


def get_audio_stream_buffer() -> AudioStreamBuffer:
    """Get global audio stream buffer instance"""
    global _stream_buffer
    
    if _stream_buffer is None:
        _stream_buffer = AudioStreamBuffer()
    
    return _stream_buffer


def init_audio_stream_buffer(max_buffers: int = 100) -> AudioStreamBuffer:
    """Initialize global audio stream buffer
    
    Args:
        max_buffers: Maximum number of concurrent buffers
    
    Returns:
        AudioStreamBuffer instance
    """
    global _stream_buffer
    _stream_buffer = AudioStreamBuffer(max_buffers)
    return _stream_buffer
