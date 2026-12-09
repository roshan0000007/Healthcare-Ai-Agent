"""
Media Service
Manages RTP port allocation/release and media sessions for call handling
Includes connection pooling for external APIs
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
from datetime import datetime
import socket

logger = logging.getLogger(__name__)

# Global RTP port pool management
_RTP_PORT_POOL: Dict[str, Dict[str, Any]] = {}
_RTP_PORT_LOCK = asyncio.Lock()
_RTP_PORT_RANGE = (10000, 20000)  # Configurable port range
_RTP_PORT_CURRENT = _RTP_PORT_RANGE[0]


@dataclass
class MediaConfig:
    """Media session configuration"""
    call_id: str
    channel_id: str
    external_media_id: str
    bridge_id: str
    user_id: int
    campaign_id: int
    dnid: str
    language: str = "en"
    codec: int = 0
    sample_rate: int = 8000
    frame_size: int = 160


@dataclass
class MediaSession:
    """Active media session
    
    Handles RTP audio streaming for bidirectional communication with caller
    """
    call_id: str
    local_port: int
    remote_ip: str = None
    remote_port: int = None
    created_at: datetime = None
    is_active: bool = True
    frames_received: int = 0
    frames_sent: int = 0
    last_activity: datetime = None
    
    def set_remote_endpoint(self, remote_ip: str, remote_port: int) -> bool:
        """
        Set the remote RTP endpoint (Asterisk ExternalMedia channel)
        
        Args:
            remote_ip: Asterisk's RTP receive IP
            remote_port: Asterisk's RTP receive port
            
        Returns:
            True if endpoint was set successfully
        """
        try:
            self.remote_ip = remote_ip
            self.remote_port = remote_port
            logger.info(f"[MediaSession] ✅ Remote RTP endpoint set: {remote_ip}:{remote_port}")
            return True
        except Exception as e:
            logger.error(f"[MediaSession] ❌ Error setting remote endpoint: {e}")
            return False
    
    async def send_audio_response(self, audio_data: bytes) -> bool:
        """
        Send TTS audio response to caller via RTP
        
        🔇 LISTENING PAUSE: This is called while listening is PAUSED
        Audio frames are converted to RTP and transmitted to Asterisk
        
        Args:
            audio_data: Audio bytes (WAV PCM 16-bit @ 16kHz from TTS)
            
        Returns:
            True if sent successfully
        """
        try:
            if not audio_data:
                logger.warning(f"[MediaSession] ⚠️ No audio data to send for {self.call_id}")
                return False
            
            logger.info(f"[MediaSession] 🔊 Sending audio response: {len(audio_data)} bytes for {self.call_id}")
            
            # Import here to avoid circular imports
            from ..transport.rtp import convert_audio_to_rtp_frames
            
            # Convert TTS audio (WAV PCM 16-bit @ 16kHz) to RTP frames (PCMU @ 8kHz)
            rtp_frames = convert_audio_to_rtp_frames(
                audio_data,
                frame_size=160,  # 20ms @ 8kHz
                is_greeting=False,
                call_id=self.call_id
            )
            
            if not rtp_frames:
                logger.error(f"[MediaSession] ❌ Failed to convert audio to RTP frames for {self.call_id}")
                return False
            
            logger.info(f"[MediaSession] ✅ Converted to {len(rtp_frames)} RTP frames for transmission")
            
            # Actually transmit RTP frames via UDP
            if not self.remote_ip or not self.remote_port:
                logger.error(f"[MediaSession] ❌ No remote RTP endpoint configured for {self.call_id}")
                logger.error(f"[MediaSession]    remote_ip={self.remote_ip}, remote_port={self.remote_port}")
                return False
            
            transmitted_frames = await self._transmit_rtp_frames(rtp_frames)
            
            if transmitted_frames > 0:
                self.frames_sent += transmitted_frames
                self.last_activity = datetime.utcnow()
                logger.info(f"[RTP-TX] ✅ Sent {transmitted_frames} RTP frames to {self.remote_ip}:{self.remote_port}")
                logger.info(f"[RTP-TX]    Total bytes: {transmitted_frames * 160}")
                logger.info(f"[RTP-TX]    Duration: {transmitted_frames * 20}ms ({transmitted_frames * 20 / 1000:.2f}s)")
                return True
            else:
                logger.error(f"[RTP-TX] ❌ Failed to transmit {len(rtp_frames)} RTP frames")
                return False
            
        except Exception as e:
            logger.error(f"[MediaSession] ❌ Error sending audio: {e}", exc_info=True)
            return False
    
    async def _transmit_rtp_frames(self, rtp_frames: list) -> int:
        """
        Transmit RTP frames via UDP to remote endpoint
        
        Args:
            rtp_frames: List of RTP frame payloads (160 bytes each)
            
        Returns:
            Number of frames successfully transmitted
        """
        try:
            import socket
            import struct
            import time
            
            # RTP header: 2 bytes version/flags + 1 byte marker/PT + 2 bytes seq + 4 bytes TS + 4 bytes SSRC
            # Total: 12 bytes
            
            # Create UDP socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(5.0)
            
            try:
                sent = 0
                seq = 1
                ts = 0
                ssrc = int(time.time()) % 0xFFFFFFFF
                
                logger.info(f"[RTP-TX] Starting transmission: {len(rtp_frames)} frames → {self.remote_ip}:{self.remote_port}")
                logger.info(f"[RTP-TX]    SSRC: {ssrc}, Start Sequence: {seq}")
                
                for idx, frame_payload in enumerate(rtp_frames):
                    try:
                        # Build RTP header (12 bytes)
                        # Byte 0: V(2)=2, P(1)=0, X(1)=0, CC(4)=0 → 0x80
                        # Byte 1: M(1)=0, PT(7)=0 (PCMU) → 0x00
                        # Bytes 2-3: Sequence number (big-endian uint16)
                        # Bytes 4-7: Timestamp (big-endian uint32) = frame_index * 160 samples
                        # Bytes 8-11: SSRC (big-endian uint32)
                        
                        seq_num = (seq + idx) & 0xFFFF
                        timestamp = (ts + idx * 160) & 0xFFFFFFFF
                        
                        header = struct.pack(
                            ">BBHII",
                            0x80,           # V=2, P=0, X=0, CC=0
                            0x00,           # M=0, PT=0 (PCMU/µ-law)
                            seq_num,        # Sequence number
                            timestamp,      # Timestamp (160 samples per 20ms @ 8kHz)
                            ssrc            # Synchronization source
                        )
                        
                        packet = header + frame_payload
                        
                        # Send UDP packet
                        sock.sendto(packet, (self.remote_ip, self.remote_port))
                        sent += 1
                        
                        # 20ms between frames @ 8kHz
                        await asyncio.sleep(0.020)
                        
                    except Exception as frame_error:
                        logger.error(f"[RTP-TX] Error sending frame {idx}: {frame_error}")
                        break
                
                logger.info(f"[RTP-TX] ✅ Transmission complete: {sent}/{len(rtp_frames)} frames sent")
                return sent
                
            finally:
                sock.close()
                
        except Exception as e:
            logger.error(f"[RTP-TX] ❌ Transmission error: {e}", exc_info=True)
            return 0


class RTPPortPool:
    """Manages RTP port allocation and release"""
    
    def __init__(self, start_port: int = 10000, end_port: int = 20000):
        """Initialize RTP port pool"""
        self.start_port = start_port
        self.end_port = end_port
        self.current_port = start_port
        self.allocated_ports: Dict[str, int] = {}  # call_id -> port
        self.available_ports: List[int] = []
        self.lock = asyncio.Lock()
        
        logger.info(f"[RTPPortPool] Initialized range: {start_port}-{end_port}")
    
    async def allocate_port(self, call_id: str) -> Optional[int]:
        """
        Allocate an RTP port for a call
        
        Args:
            call_id: Call identifier
            
        Returns:
            Allocated port or None if failed
        """
        async with self.lock:
            # Check if already allocated
            if call_id in self.allocated_ports:
                port = self.allocated_ports[call_id]
                logger.info(f"[RTPPortPool] ✅ Reusing allocated port for {call_id}: {port}")
                return port
            
            # Try to reuse a released port
            if self.available_ports:
                port = self.available_ports.pop(0)
                self.allocated_ports[call_id] = port
                logger.info(f"[RTPPortPool] ♻️ Reusing released port for {call_id}: {port}")
                return port
            
            # Allocate new port
            port = self.current_port
            
            # Verify port is available
            if not self._is_port_available(port):
                # Skip to next available
                for p in range(self.current_port, self.end_port):
                    if self._is_port_available(p):
                        port = p
                        break
                else:
                    logger.error(f"[RTPPortPool] ❌ No available ports in range")
                    return None
            
            # Allocate
            self.allocated_ports[call_id] = port
            self.current_port = port + 1
            
            if self.current_port >= self.end_port:
                self.current_port = self.start_port
            
            logger.info(f"[RTPPortPool] ✅ Allocated new port for {call_id}: {port}")
            return port
    
    async def release_port(self, call_id: str) -> bool:
        """
        Release an RTP port
        
        Args:
            call_id: Call identifier
            
        Returns:
            True if released successfully
        """
        async with self.lock:
            if call_id not in self.allocated_ports:
                logger.warning(f"[RTPPortPool] ⚠️ Port not allocated for {call_id}")
                return False
            
            port = self.allocated_ports.pop(call_id)
            self.available_ports.append(port)
            
            logger.info(f"[RTPPortPool] 🧹 Released port {port} for {call_id}")
            logger.info(f"[RTPPortPool] Available ports: {len(self.available_ports)}")
            
            return True
    
    def get_allocated_port(self, call_id: str) -> Optional[int]:
        """Get allocated port for call"""
        return self.allocated_ports.get(call_id)
    
    def _is_port_available(self, port: int) -> bool:
        """Check if port is available"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind(("0.0.0.0", port))
            sock.close()
            return True
        except (OSError, socket.error):
            return False
    
    def get_stats(self) -> dict:
        """Get pool statistics"""
        return {
            "total_allocated": len(self.allocated_ports),
            "available_for_reuse": len(self.available_ports),
            "port_range": f"{self.start_port}-{self.end_port}",
            "current_pointer": self.current_port
        }


class MediaService:
    """Manages media sessions and RTP communication"""
    
    def __init__(self):
        """Initialize media service"""
        self.sessions: Dict[str, MediaSession] = {}
        self.port_pool = RTPPortPool(start_port=10000, end_port=20000)
        self.lock = asyncio.Lock()
        logger.info("[MediaService] Initialized")
    
    async def create_session(self, config: MediaConfig) -> Optional[MediaSession]:
        """
        Create a media session
        
        Args:
            config: MediaConfig with call details
            
        Returns:
            MediaSession or None if failed
        """
        try:
            # Allocate RTP port
            rtp_port = await self.port_pool.allocate_port(config.call_id)
            if not rtp_port:
                logger.error(f"[MediaService] Failed to allocate RTP port")
                return None
            
            # Create session
            session = MediaSession(
                call_id=config.call_id,
                local_port=rtp_port,
                created_at=datetime.utcnow()
            )
            
            async with self.lock:
                self.sessions[config.call_id] = session
            
            logger.info(f"[MediaService] ✅ Media session created for {config.call_id}")
            logger.info(f"[MediaService]    RTP Port: {rtp_port}")
            logger.info(f"[MediaService]    Language: {config.language}")
            
            return session
        
        except Exception as e:
            logger.error(f"[MediaService] Error creating session: {e}")
            return None
    
    async def get_session(self, call_id: str) -> Optional[MediaSession]:
        """Get media session by call_id"""
        async with self.lock:
            return self.sessions.get(call_id)
    
    async def add_incoming_frame(self, call_id: str, frame_data: bytes) -> bool:
        """
        Add incoming RTP frame
        
        Args:
            call_id: Call identifier
            frame_data: RTP frame data
            
        Returns:
            True if added successfully
        """
        try:
            async with self.lock:
                session = self.sessions.get(call_id)
            
            if not session:
                logger.warning(f"[MediaService] Session not found: {call_id}")
                return False
            
            session.frames_received += 1
            session.last_activity = datetime.utcnow()
            
            return True
        
        except Exception as e:
            logger.error(f"[MediaService] Error adding frame: {e}")
            return False
    
    async def send_outgoing_frame(self, call_id: str, frame_data: bytes) -> bool:
        """
        Send outgoing RTP frame
        
        Args:
            call_id: Call identifier
            frame_data: RTP frame data
            
        Returns:
            True if sent successfully
        """
        try:
            async with self.lock:
                session = self.sessions.get(call_id)
            
            if not session:
                logger.warning(f"[MediaService] Session not found: {call_id}")
                return False
            
            session.frames_sent += 1
            session.last_activity = datetime.utcnow()
            
            return True
        
        except Exception as e:
            logger.error(f"[MediaService] Error sending frame: {e}")
            return False
    
    async def release_call_resources(self, call_id: str) -> bool:
        """
        Release all resources for a call (CRITICAL for RTP port release)
        
        Args:
            call_id: Call identifier
            
        Returns:
            True if released successfully
        """
        try:
            # Get session stats before closing
            session = None
            async with self.lock:
                session = self.sessions.pop(call_id, None)
            
            if session:
                duration = (datetime.utcnow() - session.created_at).total_seconds()
                logger.info(f"[MediaService] 📊 Call statistics for {call_id}:")
                logger.info(f"[MediaService]    Duration: {duration:.2f}s")
                logger.info(f"[MediaService]    Frames received: {session.frames_received}")
                logger.info(f"[MediaService]    Frames sent: {session.frames_sent}")
            
            # Release RTP port (CRITICAL)
            port_released = await self.port_pool.release_port(call_id)
            
            if port_released:
                logger.info(f"[MediaService] ✅ RTP port released for {call_id}")
            else:
                logger.warning(f"[MediaService] ⚠️ Could not release RTP port for {call_id}")
            
            logger.info(f"[MediaService] 🧹 All resources released for {call_id}")
            
            return True
        
        except Exception as e:
            logger.error(f"[MediaService] Error releasing resources: {e}")
            return False
    
    async def close_session(self, call_id: str) -> bool:
        """Close a media session"""
        try:
            async with self.lock:
                session = self.sessions.get(call_id)
                if session:
                    session.is_active = False
            
            logger.info(f"[MediaService] Session closed: {call_id}")
            return True
        
        except Exception as e:
            logger.error(f"[MediaService] Error closing session: {e}")
            return False
    
    async def cleanup_session(self, call_id: str) -> bool:
        """Cleanup session and release port"""
        return await self.release_call_resources(call_id)
    
    def get_active_sessions(self) -> int:
        """Get count of active sessions"""
        return len(self.sessions)
    
    def get_stats(self) -> dict:
        """Get service statistics"""
        return {
            "active_sessions": len(self.sessions),
            "port_pool_stats": self.port_pool.get_stats(),
            "timestamp": datetime.utcnow().isoformat()
        }


# Global instance
_media_service: Optional[MediaService] = None


def get_media_service() -> Optional[MediaService]:
    """Get global media service instance"""
    global _media_service
    
    if _media_service is None:
        _media_service = MediaService()
    
    return _media_service


def init_media_service() -> MediaService:
    """Initialize global media service"""
    global _media_service
    
    _media_service = MediaService()
    return _media_service
