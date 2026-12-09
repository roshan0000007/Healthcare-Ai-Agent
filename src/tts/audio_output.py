"""
Audio Output Management
Handles audio streaming and output buffering for TTS
"""

from dataclasses import dataclass
from typing import Optional, List
from collections import deque
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class AudioOutput:
    """Single audio output chunk"""
    
    audio_data: bytes
    timestamp: datetime = None
    chunk_number: int = 0
    is_final: bool = False
    sequence_id: str = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.utcnow()
    
    def get_duration_ms(self, sample_rate: int = 16000, channels: int = 1) -> float:
        """Calculate audio duration in milliseconds
        
        Duration = (bytes / (sample_rate * channels * 2)) * 1000
        """
        bytes_per_sample = sample_rate * channels * 2
        duration = (len(self.audio_data) / bytes_per_sample) * 1000
        return duration


class AudioOutputBuffer:
    """Buffer for TTS audio output"""
    
    def __init__(self, 
                 buffer_size: int = 65536,
                 max_chunks: int = 1000):
        """Initialize audio output buffer
        
        🔧 LARGE PAYLOAD SUPPORT:
        - Increased buffer_size to handle large TTS responses (400KB-600KB+)
        - Tracks chunks separately for streaming
        - Supports mono 16-bit audio up to 10+ seconds
        
        Args:
            buffer_size: Total buffer size in bytes (default 2MB for large TTS)
            max_chunks: Maximum chunks to keep (default 1000)
        """
        # 🔧 FIX: Increase from 64KB to 2MB to handle large TTS payloads
        # Typical greeting/prompt: 400KB-600KB for 15-20 seconds of audio
        self.buffer_size = max(buffer_size, 2097152)  # At least 2MB
        self.max_chunks = max_chunks
        
        self.buffer = bytearray(self.buffer_size)
        self.write_pos = 0
        self.read_pos = 0
        self.chunks: deque = deque(maxlen=max_chunks)
        self.total_bytes_written = 0
        self.chunk_counter = 0
        
        logger.info(f"[AudioOutputBuffer] Initialized: buffer_size={self.buffer_size} bytes ({self.buffer_size/1024/1024:.1f}MB), max_chunks={max_chunks}")
    
    def add_chunk(self, audio_data: bytes, is_final: bool = False, sequence_id: str = None) -> bool:
        """Add audio chunk to output buffer
        
        🔧 ROBUST CHUNKING:
        - Accepts chunks larger than buffer (streams them)
        - Splits oversized chunks into smaller pieces
        - Maintains order and completeness
        
        Args:
            audio_data: Audio bytes (can be larger than buffer_size)
            is_final: Whether this is the final chunk
            sequence_id: Optional sequence ID
        
        Returns:
            True if added successfully
        """
        if not audio_data:
            return True  # Empty chunk is OK
        
        # 🔧 FIX: Instead of rejecting, split large chunks into smaller pieces
        chunk_size = self.buffer_size // 4  # Split into 4 pieces max
        
        if len(audio_data) > chunk_size:
            logger.debug(f"[AudioOutputBuffer] 🔄 Large chunk detected: {len(audio_data)} bytes, splitting...")
            
            # Split into multiple chunks
            for i in range(0, len(audio_data), chunk_size):
                sub_chunk = audio_data[i:i+chunk_size]
                is_last_sub = (i + chunk_size >= len(audio_data))
                is_sub_final = is_final and is_last_sub
                
                # Recursively add sub-chunks
                if not self._add_chunk_to_buffer(sub_chunk, is_sub_final, sequence_id):
                    logger.warning(f"[AudioOutputBuffer] ⚠️ Failed to add sub-chunk {i//chunk_size}")
                    return False
            
            logger.info(f"[AudioOutputBuffer] ✅ Large chunk added in {(len(audio_data) + chunk_size - 1) // chunk_size} pieces")
            return True
        else:
            return self._add_chunk_to_buffer(audio_data, is_final, sequence_id)
    
    def _add_chunk_to_buffer(self, audio_data: bytes, is_final: bool, sequence_id: str) -> bool:
        """Internal method to add a chunk to the circular buffer
        
        Args:
            audio_data: Audio bytes (should be <= buffer_size/4)
            is_final: Whether this is the final chunk
            sequence_id: Optional sequence ID
            
        Returns:
            True if added successfully
        """
        if len(audio_data) > self.buffer_size:
            logger.error(f"[AudioOutputBuffer] ❌ Chunk size {len(audio_data)} still exceeds max buffer {self.buffer_size}")
            return False
        
        # Create output object
        output = AudioOutput(
            audio_data=audio_data,
            chunk_number=self.chunk_counter,
            is_final=is_final,
            sequence_id=sequence_id
        )
        
        # Add to deque
        self.chunks.append(output)
        
        # Write to circular buffer
        data_len = len(audio_data)
        
        # Handle wrap-around
        if self.write_pos + data_len >= self.buffer_size:
            remaining = self.buffer_size - self.write_pos
            self.buffer[self.write_pos:] = audio_data[:remaining]
            self.buffer[:data_len - remaining] = audio_data[remaining:]
            self.write_pos = data_len - remaining
        else:
            self.buffer[self.write_pos:self.write_pos + data_len] = audio_data
            self.write_pos += data_len
        
        self.total_bytes_written += data_len
        self.chunk_counter += 1
        
        logger.debug(f"[AudioOutputBuffer] Added chunk {self.chunk_counter}: {data_len} bytes, final={is_final}")
        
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
    
    def get_chunks(self) -> List[AudioOutput]:
        """Get all chunks
        
        Returns:
            List of AudioOutput objects
        """
        return list(self.chunks)
    
    def get_chunk_count(self) -> int:
        """Get number of chunks in buffer"""
        return len(self.chunks)
    
    def get_total_duration_ms(self, sample_rate: int = 16000, channels: int = 1) -> float:
        """Get total duration of buffered audio
        
        Args:
            sample_rate: Sample rate in Hz
            channels: Number of channels
        
        Returns:
            Total duration in milliseconds
        """
        total_bytes = sum(len(c.audio_data) for c in self.chunks)
        bytes_per_ms = (sample_rate * channels * 2) / 1000
        return total_bytes / bytes_per_ms if bytes_per_ms > 0 else 0
    
    def get_buffer_level(self) -> float:
        """Get buffer fill level as percentage
        
        Returns:
            Fill level 0-100
        """
        total_bytes = sum(len(c.audio_data) for c in self.chunks)
        return (total_bytes / self.buffer_size) * 100
    
    def get_stats(self) -> dict:
        """Get buffer statistics
        
        Returns:
            Dictionary with buffer stats
        """
        total_bytes = sum(len(c.audio_data) for c in self.chunks)
        
        return {
            'total_chunks': len(self.chunks),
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
        self.chunks.clear()
        self.chunk_counter = 0
        logger.info("[AudioOutputBuffer] Buffer cleared")
    
    def reset(self):
        """Reset read position"""
        self.read_pos = 0
        logger.debug("[AudioOutputBuffer] Read position reset")


class AudioOutputStreamBuffer:
    """Multi-call audio output buffer manager"""
    
    def __init__(self, max_buffers: int = 100):
        """Initialize output stream buffer manager
        
        Args:
            max_buffers: Maximum number of concurrent buffers
        """
        self.buffers: dict = {}  # call_id -> AudioOutputBuffer
        self.max_buffers = max_buffers
        logger.info(f"[AudioOutputStreamBuffer] Initialized: max_buffers={max_buffers}")
    
    def create_buffer(self, call_id: str, 
                     buffer_size: int = 65536) -> AudioOutputBuffer:
        """Create audio output buffer for call
        
        Args:
            call_id: Unique call identifier
            buffer_size: Buffer size in bytes
        
        Returns:
            AudioOutputBuffer instance
        """
        if call_id in self.buffers:
            logger.warning(f"[AudioOutputStreamBuffer] Buffer already exists for {call_id}")
            return self.buffers[call_id]
        
        if len(self.buffers) >= self.max_buffers:
            logger.error(f"[AudioOutputStreamBuffer] Max buffers ({self.max_buffers}) reached")
            return None
        
        buffer = AudioOutputBuffer(buffer_size)
        self.buffers[call_id] = buffer
        
        logger.info(f"[AudioOutputStreamBuffer] Created buffer for {call_id}")
        
        return buffer
    
    def get_buffer(self, call_id: str) -> Optional[AudioOutputBuffer]:
        """Get output buffer for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            AudioOutputBuffer or None if not found
        """
        return self.buffers.get(call_id)
    
    def add_chunk(self, call_id: str, audio_data: bytes, is_final: bool = False, sequence_id: str = None) -> bool:
        """Add chunk to call output buffer
        
        Args:
            call_id: Unique call identifier
            audio_data: Audio bytes
            is_final: Whether this is final chunk
            sequence_id: Optional sequence ID
        
        Returns:
            True if added, False otherwise
        """
        buffer = self.get_buffer(call_id)
        if not buffer:
            logger.warning(f"[AudioOutputStreamBuffer] No buffer found for {call_id}")
            return False
        
        return buffer.add_chunk(audio_data, is_final, sequence_id)
    
    def delete_buffer(self, call_id: str) -> bool:
        """Delete output buffer for call
        
        Args:
            call_id: Unique call identifier
        
        Returns:
            True if deleted, False if not found
        """
        if call_id in self.buffers:
            del self.buffers[call_id]
            logger.info(f"[AudioOutputStreamBuffer] Deleted buffer for {call_id}")
            return True
        
        return False
    
    def get_buffer_count(self) -> int:
        """Get number of active output buffers"""
        return len(self.buffers)
    
    def cleanup_inactive(self, timeout_seconds: int = 3600):
        """Clean up inactive output buffers
        
        Args:
            timeout_seconds: Timeout in seconds
        """
        from datetime import datetime, timedelta
        
        threshold = datetime.utcnow() - timedelta(seconds=timeout_seconds)
        inactive = []
        
        for call_id, buffer in self.buffers.items():
            if buffer.chunks and buffer.chunks[0].timestamp < threshold:
                inactive.append(call_id)
        
        for call_id in inactive:
            self.delete_buffer(call_id)
            logger.info(f"[AudioOutputStreamBuffer] Cleaned up inactive buffer: {call_id}")
        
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
_output_stream_buffer: Optional[AudioOutputStreamBuffer] = None


def get_audio_output_stream_buffer() -> AudioOutputStreamBuffer:
    """Get global audio output stream buffer instance"""
    global _output_stream_buffer
    
    if _output_stream_buffer is None:
        _output_stream_buffer = AudioOutputStreamBuffer()
    
    return _output_stream_buffer


def init_audio_output_stream_buffer(max_buffers: int = 100) -> AudioOutputStreamBuffer:
    """Initialize global audio output stream buffer
    
    Args:
        max_buffers: Maximum number of concurrent buffers
    
    Returns:
        AudioOutputStreamBuffer instance
    """
    global _output_stream_buffer
    _output_stream_buffer = AudioOutputStreamBuffer(max_buffers)
    return _output_stream_buffer
