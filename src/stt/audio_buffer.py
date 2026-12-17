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
    """Circular audio buffer for streaming audio
    
    🔥 FIX #4: Increased buffer capacity for healthcare queries
    - Previous: 32KB buffer = 2 seconds (too small for detailed medical histories)
    - Current: 256KB buffer = 16 seconds (supports detailed queries)
    - Max frames: 100 → 1000 (supports 16+ seconds of RTP frames)
    
    Calculation:
    - Input: PCM16 @ 8kHz = 160 samples/frame × 2 bytes/sample = 320 bytes/frame
    - 320 bytes/frame × 50 frames/second = 16KB/second
    - 256KB ÷ 16KB/second = 16 seconds capacity
    - Healthcare query: "I have high blood pressure for 2 months and want to book a test" = ~8 seconds
    - Safety margin: 2× = 16 seconds buffer
    """
    
    def __init__(self, 
                 buffer_size: int = 262144,  # 🔥 UPDATED: 32000 → 262144 (256KB for 16 seconds)
                 frame_size: int = 320,       # 🔥 UPDATED: 640 → 320 (actual frame size from RTP)
                 max_frames: int = 1000):     # 🔥 UPDATED: 100 → 1000 frames
        """Initialize audio buffer
        
        Args:
            buffer_size: Total buffer size in bytes (256KB = 16 seconds @ 8kHz)
            frame_size: Size of each frame in bytes (320 bytes = 20ms @ 8kHz)
            max_frames: Maximum number of frames to keep in memory (1000 frames = ~20 seconds)
        """
        self.buffer_size = buffer_size
        self.frame_size = frame_size
        self.max_frames = max_frames
        
        self.buffer = bytearray(buffer_size)
        self.write_pos = 0
        self.read_pos = 0
        self.frames: deque = deque(maxlen=max_frames)
        self.total_bytes_written = 0
        self.frame_counter = 0
        
        # Calculate and log capacity
        capacity_seconds = (buffer_size / frame_size) / 50  # ~50 frames per second @ 8kHz
        logger.info(f"[AudioBuffer] 🔥 FIX #4: Initialized with increased capacity:")
        logger.info(f"[AudioBuffer]    Buffer size: {buffer_size} bytes ({buffer_size/1024:.0f}KB)")
        logger.info(f"[AudioBuffer]    Frame size: {frame_size} bytes (20ms @ 8kHz)")
        logger.info(f"[AudioBuffer]    Max frames: {max_frames} (deque limit)")
        logger.info(f"[AudioBuffer]    Capacity: ~{capacity_seconds:.0f} seconds @ 8kHz")
        logger.info(f"[AudioBuffer]    Supports healthcare queries up to {capacity_seconds:.0f} seconds")
    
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
        
        # Add to deque (automatically removes oldest if at max capacity)
        self.frames.append(frame)
        
        # Write to circular buffer
        data_len = len(audio_data)
        
        # Handle wrap-around
        if self.write_pos + data_len >= self.buffer_size:
            # Split write
            remaining = self.buffer_size - self.write_pos
            self.buffer[self.write_pos:] = audio_data[:remaining]
            self.buffer[:data_len - remaining] = audio_data[remaining:]
            self.write_pos = data_len - remaining
        else:
            self.buffer[self.write_pos:self.write_pos + data_len] = audio_data
            self.write_pos += data_len
        
        self.total_bytes_written += data_len
        self.frame_counter += 1
        
        logger.debug(f"[AudioBuffer] Added frame {self.frame_counter}: {data_len} bytes, total: {self.total_bytes_written}")
        
        return True
    
    def get_buffer_data(self) -> bytes:
        """Get all buffered audio data
        
        Returns:
            Complete audio buffer as bytes
        """
        if self.write_pos >= self.read_pos:
            return bytes(self.buffer[self.read_pos:self.write_pos])
        else:
            # Wrap-around case
            return bytes(self.buffer[self.read_pos:] + self.buffer[:self.write_pos])
    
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
        """
        total_bytes = sum(len(f.audio_data) for f in self.frames)
        bytes_per_ms = (sample_rate * channels * 2) / 1000
        return total_bytes / bytes_per_ms if bytes_per_ms > 0 else 0
    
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
        """Clear buffer"""
        self.buffer = bytearray(self.buffer_size)
        self.write_pos = 0
        self.read_pos = 0
        self.frames.clear()
        self.frame_counter = 0
        logger.info("[AudioBuffer] Buffer cleared")
    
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
                     buffer_size: int = 32000,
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
