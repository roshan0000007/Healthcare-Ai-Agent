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
import time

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
@dataclass
class MediaSession:
    """Active media session
    
    Handles RTP audio streaming for bidirectional communication with caller
    Maintains a persistent UDP socket for both RTP transmission and reception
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
    
    # UDP socket for bidirectional RTP
    _udp_socket: socket.socket = None
    _rtp_receiver_task: asyncio.Task = None
    _listen_task: asyncio.Task = None
    
    async def initialize_rtp_socket(self) -> bool:
        """
        Initialize persistent UDP socket for RTP I/O
        Binds to 0.0.0.0:local_port to listen for incoming RTP from Asterisk
        
        Returns:
            True if socket initialized successfully
        """
        try:
            import socket
            
            self._udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            
            # Bind to receive RTP from Asterisk
            self._udp_socket.bind(("0.0.0.0", self.local_port))
            self._udp_socket.setblocking(False)  # Non-blocking for async operations
            
            logger.info(f"[RTP-SOCKET] ✅ UDP socket bound on 0.0.0.0:{self.local_port}")
            logger.info(f"[RTP-SOCKET]    Call ID: {self.call_id}")
            logger.info(f"[RTP-SOCKET]    Ready to receive RTP packets from Asterisk")
            
            return True
            
        except Exception as e:
            logger.error(f"[RTP-SOCKET] ❌ Failed to initialize UDP socket: {e}")
            return False
    
    async def start_rtp_receiver(self) -> bool:
        """
        Start background task to receive RTP packets from Asterisk
        Decodes µ-law frames and passes to STT/AudioSession
        
        Returns:
            True if receiver started successfully
        """
        try:
            if not self._udp_socket:
                logger.error(f"[RTP-RX] ❌ UDP socket not initialized for {self.call_id}")
                return False
            
            # Create and start receiver task
            self._rtp_receiver_task = asyncio.create_task(self._receive_rtp_loop())
            
            logger.info(f"[RTP-RX] ✅ RTP receiver started for {self.call_id}")
            logger.info(f"[RTP-RX]    Listening on 0.0.0.0:{self.local_port}")
            
            return True
            
        except Exception as e:
            logger.error(f"[RTP-RX] ❌ Failed to start RTP receiver: {e}")
            return False
    
    async def _receive_rtp_loop(self) -> None:
        """
        Continuously receive RTP packets from Asterisk
        Decodes µ-law frames and updates remote endpoint on first packet
        """
        try:
            import struct
            
            logger.info(f"[RTP-RX-LOOP] 🔁 RTP receiver loop started for {self.call_id}")
            
            packets_received = 0
            first_packet = True
            
            while self.is_active and self._udp_socket:
                try:
                    # Non-blocking receive with timeout
                    data, addr = self._udp_socket.recvfrom(4096)
                    
                    if len(data) < 12:
                        logger.warning(f"[RTP-RX] ⚠️  Packet too short: {len(data)} bytes")
                        continue
                    
                    # Learn Asterisk's RTP address from first packet
                    if first_packet and addr[0] and addr[1]:
                        learned_ip = addr[0]
                        learned_port = addr[1]
                        
                        if not self.remote_ip or self.remote_ip != learned_ip:
                            logger.info(f"[RTP-RX] 📡 Learned Asterisk RTP address: {learned_ip}:{learned_port}")
                            self.remote_ip = learned_ip
                            self.remote_port = learned_port
                            first_packet = False
                    
                    # Parse RTP header (12 bytes)
                    # Bytes 0-1: V(2), P(1), X(1), CC(4), M(1), PT(7)
                    # Bytes 2-3: Sequence number
                    # Bytes 4-7: Timestamp
                    # Bytes 8-11: SSRC
                    
                    try:
                        v_flags, m_pt, seq, ts, ssrc = struct.unpack(">BBHII", data[:12])
                        payload = data[12:]
                        
                        packets_received += 1
                        
                        # Decode µ-law to PCM (if PT=0)
                        pt = m_pt & 0x7F
                        if pt == 0:  # PCMU (µ-law)
                            pcm_frame = self._decode_ulaw(payload)
                            
                            if pcm_frame:
                                self.frames_received += 1
                                self.last_activity = datetime.utcnow()
                                
                                # Queue frame for STT processing
                                await self._queue_incoming_frame(pcm_frame)
                                
                                if packets_received % 50 == 0:  # Log every 50 packets
                                    logger.debug(f"[RTP-RX] 📊 Received {packets_received} packets, {self.frames_received} decoded frames")
                        
                    except struct.error as se:
                        logger.warning(f"[RTP-RX] ⚠️  Failed to parse RTP header: {se}")
                        continue
                    
                except BlockingIOError:
                    # No data available on non-blocking socket
                    await asyncio.sleep(0.001)  # Sleep briefly to avoid busy loop
                    
                except Exception as e:
                    logger.error(f"[RTP-RX] ❌ Error in receive loop: {e}")
                    await asyncio.sleep(0.1)
            
            logger.info(f"[RTP-RX-LOOP] ⏹️  RTP receiver loop ended for {self.call_id}")
            logger.info(f"[RTP-RX-LOOP]    Total packets received: {packets_received}")
            logger.info(f"[RTP-RX-LOOP]    Total frames decoded: {self.frames_received}")
            
        except Exception as e:
            logger.error(f"[RTP-RX-LOOP] ❌ Exception in RTP receiver: {e}", exc_info=True)
    
    def _decode_ulaw(self, ulaw_frame: bytes) -> Optional[bytes]:
        """
        Decode µ-law frame to 16-bit PCM @ 8kHz
        
        CRITICAL FIX: Proper sample_width parameter for 16-bit output
        - Input: 160 bytes µ-law (8-bit samples)
        - Output: 320 bytes PCM16 (16-bit = 2 bytes per sample)
        - Duration: 20ms @ 8kHz (160 samples)
        
        Args:
            ulaw_frame: µ-law encoded frame (160 bytes @ 8kHz)
            
        Returns:
            PCM 16-bit frame (320 bytes) or None on error
        """
        try:
            import struct
            
            if len(ulaw_frame) != 160:
                logger.warning(f"[CODEC-RX] ⚠️  Unexpected µ-law frame size: {len(ulaw_frame)} (expected 160)")
            
            # 🔥 CRITICAL FIX: Use sample_width=2 for 16-bit output!
            # audioop.ulaw2lin(data, sample_width) where:
            # - data: µ-law bytes (1 byte per sample)
            # - sample_width: Output bytes per sample (2 for 16-bit PCM)
            # Result: Input 160 bytes → Output 320 bytes (160 samples * 2 bytes each)
            
            try:
                import audioop
                logger.debug(f"[CODEC-RX] 📥 Decoding µ-law: 160 bytes input")
                pcm_frame = audioop.ulaw2lin(ulaw_frame, 2)  # ✅ sample_width=2 for 16-bit
                logger.debug(f"[CODEC-RX] ✅ Decoded to PCM16: {len(pcm_frame)} bytes output")
                return pcm_frame
            except Exception as audioop_error:
                logger.warning(f"[CODEC-RX] ⚠️  audioop decoding failed: {audioop_error}, using fallback")
                # Fallback: manual decoding
                logger.debug(f"[CODEC-RX] Using fallback µ-law→PCM16 decoding")
                
                pcm_data = bytearray()
                for byte in ulaw_frame:
                    # Simple µ-law to PCM conversion
                    sample = self._ulaw_to_pcm(byte)
                    pcm_data.extend(struct.pack('<h', sample))  # 16-bit little-endian
                
                result = bytes(pcm_data)
                logger.debug(f"[CODEC-RX] ✅ Fallback decoded: {len(result)} bytes")
                return result
        
        except Exception as e:
            logger.error(f"[CODEC-RX] ❌ Error decoding µ-law: {e}", exc_info=True)
            return None
    
    def _ulaw_to_pcm(self, ulaw_byte: int) -> int:
        """
        Convert single µ-law byte to 16-bit PCM sample
        (Standard G.711 µ-law decoder)
        """
        ulaw_byte = ~ulaw_byte & 0xFF
        
        exp = (ulaw_byte & 0x70) >> 4
        mant = ulaw_byte & 0x0F
        
        sample = (mant << (exp + 3)) + (0x80 << exp) - 4
        
        if ulaw_byte & 0x80:
            return -sample
        else:
            return sample
    
    async def _queue_incoming_frame(self, pcm_frame: bytes) -> None:
        """
        Queue decoded PCM frame for STT processing
        
        PHASE 2 FIX: Enforce language selection gating - only queue frames after DTMF digit selects language
        PHASE 3 FIX: Queue frames to STT manager (not AudioSession) for transcription
        PHASE 4 FIX: Echo guard - drop frames during TTS playback echo window
        
        🔥 FIX: CRITICAL - Queue ALL frames without energy gating during listening phase
        - Previously: Frames with energy < 0.001 were SKIPPED (dropped completely)
        - Issue: This prevented low-energy caller speech from reaching buffer
        - Solution: Queue all frames to buffer; let STT preprocessing/VAD handle noise filtering
        - Benefit: Caller audio no longer lost to premature filtering
        
        🔥 PHASE 4 FIX: Echo guard prevents TTS leakage
        - After TTS playback, RTP may contain echo for 300ms
        - Analyze frame energy and drop suspected echo frames
        - Log energy ratio for debugging TTS leakage patterns
        
        Args:
            pcm_frame: 16-bit PCM frame (320 bytes = 20ms @ 8kHz)
        """
        try:
            # Import AudioSession here to avoid circular imports
            from ..voice.audio_session import get_audio_session
            from ..core.echo_guard import get_or_create_echo_guard
            
            # PHASE 2: Check language gating first
            audio_session = await get_audio_session(self.call_id)
            if audio_session:
                if audio_session.audio_input_gated:
                    logger.debug(f"[RTP-RX] ⏳ Frame gated (audio_input_gated=True, waiting for greeting to complete)")
                    return  # Drop frame, don't queue to STT
            else:
                logger.warning(f"[RTP-RX] ⚠️  No audio session for {self.call_id}, frame dropped")
                return
            
            # 🔥 PHASE 4 FIX: Echo guard check - drop frames during TTS echo window
            echo_guard = get_or_create_echo_guard(self.call_id)
            if echo_guard.should_drop_frame(self.call_id, pcm_frame, sample_rate=8000):
                # Frame dropped due to echo detection
                return
            
            # PHASE 3 FIX: Queue frame to STT manager for transcription
            from ..stt import get_stt_manager
            stt_manager = get_stt_manager()
            
            # 🔥 CRITICAL FIX: Queue ALL frames without premature filtering
            # Previous bug: Frames with energy < 0.001 were silently SKIPPED
            # This caused valid caller speech to be lost if it was recorded at lower amplitude
            # 
            # NEW: Queue all frames to buffer.  Filtering happens later in STT preprocessing:
            # 1. Noise cancellation pipeline (bandpass filter, spectral subtraction)
            # 2. VAD (voice activity detection) with pre-roll buffer
            # 3. Confidence gating (reject low-confidence transcriptions)
            #
            # This ensures no caller audio is lost during frame reception
            
            if stt_manager:
                success = stt_manager.add_audio_frame(self.call_id, pcm_frame)
                if success:
                    self.frames_received += 1
                    if self.frames_received % 50 == 0:  # Log periodically
                        logger.debug(f"[RTP-RX] ✓ Frame {self.frames_received} queued to STT buffer")
                else:
                    logger.warning(f"[RTP-RX] ⚠️  Failed to queue frame to STT (buffer may be full)")
            else:
                logger.warning(f"[RTP-RX] ⚠️  STT manager not available for {self.call_id}")
        
        except Exception as e:
            logger.error(f"[RTP-RX] ❌ Failed to queue frame: {e}", exc_info=True)
    
    async def cleanup(self) -> None:
        """
        Clean up RTP socket and receiver task when call ends
        """
        try:
            self.is_active = False
            
            # Stop RTP receiver task
            if self._rtp_receiver_task:
                try:
                    self._rtp_receiver_task.cancel()
                    await self._rtp_receiver_task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.warning(f"[RTP-CLEANUP] ⚠️  Error cancelling receiver task: {e}")
                
                self._rtp_receiver_task = None
            
            # Close UDP socket
            if self._udp_socket:
                try:
                    self._udp_socket.close()
                    logger.info(f"[RTP-CLEANUP] ✅ UDP socket closed for {self.call_id}")
                except Exception as e:
                    logger.warning(f"[RTP-CLEANUP] ⚠️  Error closing socket: {e}")
                
                self._udp_socket = None
            
            logger.info(f"[RTP-CLEANUP] ✅ Session cleanup complete for {self.call_id}")
            logger.info(f"[RTP-CLEANUP]    Frames sent: {self.frames_sent}")
            logger.info(f"[RTP-CLEANUP]    Frames received: {self.frames_received}")
            
        except Exception as e:
            logger.error(f"[RTP-CLEANUP] ❌ Cleanup error: {e}", exc_info=True)
    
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
            logger.warning(f"[RTP-ENDPOINT] 🔧 Setting remote endpoint for {self.call_id}")
            logger.warning(f"[RTP-ENDPOINT]    Old: remote_ip={self.remote_ip}, remote_port={self.remote_port}")
            logger.warning(f"[RTP-ENDPOINT]    New: remote_ip={remote_ip}, remote_port={remote_port}")
            
            self.remote_ip = remote_ip
            self.remote_port = remote_port
            
            logger.warning(f"[RTP-ENDPOINT] ✅ Remote endpoint SET for {self.call_id}")
            logger.warning(f"[RTP-ENDPOINT]    Local receiver: 0.0.0.0:{self.local_port}")
            logger.warning(f"[RTP-ENDPOINT]    Remote sender: {remote_ip}:{remote_port}")
            logger.warning(f"[RTP-ENDPOINT]    Bidirectional RTP ready")
            return True
        except Exception as e:
            logger.error(f"[RTP-ENDPOINT] ❌ Error setting remote endpoint: {e}")
            return False
    
    async def _wait_for_remote_endpoint(self, timeout_seconds: float = 2.5) -> bool:
        """
        Wait for Asterisk's ExternalMedia RTP endpoint to be established
        
        PHASE 3 FIX: Increased timeout from 1.5s to 2.5s for better reliability
        - Asterisk ExternalMedia channel initialization: ~200-500ms
        - Bridge join operation: ~100-300ms  
        - First RTP packet transmission: ~50-200ms
        - Total typical: ~350-1000ms
        - Safety margin: 2.5s timeout ensures we don't fail prematurely
        
        CRITICAL FIX FOR MISSING DTMF MENU:
        - After StasisStart, ExternalMedia channel takes ~200-500ms to initialize
        - Remote IP/Port are populated when first RTP packet is received
        - System was sending DTMF menu before endpoint was ready, causing silent failure
        - This polls for endpoint readiness before transmitting audio
        
        Args:
            timeout_seconds: Max seconds to wait (default 2.5s)
            
        Returns:
            True if endpoint ready, False on timeout
        """
        import time
        
        start_time = time.monotonic()
        poll_interval = 0.05  # 50ms polls
        attempt = 0
        
        while (time.monotonic() - start_time) < timeout_seconds:
            attempt += 1
            
            if self.remote_ip and self.remote_port:
                elapsed_ms = (time.monotonic() - start_time) * 1000
                logger.info(f"[RTP-ENDPOINT-WAIT] ✅ Endpoint ready on attempt {attempt} after {elapsed_ms:.0f}ms")
                logger.info(f"[RTP-ENDPOINT-WAIT]    Asterisk RTP: {self.remote_ip}:{self.remote_port}")
                return True
            
            if attempt == 1:
                logger.info(f"[RTP-ENDPOINT-WAIT] ⏳ Waiting for Asterisk ExternalMedia endpoint...")
                logger.info(f"[RTP-ENDPOINT-WAIT]    Currently: {self.remote_ip}:{self.remote_port}")
            
            await asyncio.sleep(poll_interval)
        
        # Timeout reached
        elapsed_ms = (time.monotonic() - start_time) * 1000
        logger.error(f"[RTP-ENDPOINT-WAIT] ❌ Endpoint not ready after {elapsed_ms:.0f}ms ({attempt} attempts)")
        logger.error(f"[RTP-ENDPOINT-WAIT]    Remote IP: {self.remote_ip}")
        logger.error(f"[RTP-ENDPOINT-WAIT]    Remote Port: {self.remote_port}")
        logger.error(f"[RTP-ENDPOINT-WAIT]    Cannot send audio - Asterisk not responding")
        return False
    
    async def send_audio_response(self, audio_data: bytes, post_wait_ms: int = 50) -> bool:
        """
        Send TTS audio response to caller via RTP
        
        PHASE 4 FIX:
        - Accept either WAV bytes or pre-encoded µ-law
        - Use wav_to_ulaw_8k converter for WAV
        - Maintain RTP stream state (sequence, timestamp, SSRC)
        - Pace frames at 20ms with monotonic clock
        - Return False if no remote endpoint
        
        CRITICAL: Wait for remote endpoint to be ready before sending (fixes missing DTMF menu)
        
        Args:
            audio_data: Audio bytes (WAV PCM 16-bit or µ-law pre-encoded)
            
        Returns:
            True if sent successfully
        """
        try:
            if not audio_data:
                logger.error(f"[RTP-TX] ❌ No audio data to send for {self.call_id}")
                return False
            
            # Ensure socket is initialized
            if not self._udp_socket:
                logger.error(f"[RTP-TX] ❌ UDP socket not initialized for {self.call_id}")
                return False
            
            # Debug logging for endpoint state
            logger.info(f"[RTP-TX] 📊 Transmission pre-check for {self.call_id}:")
            logger.info(f"[RTP-TX]    Remote IP: {self.remote_ip}")
            logger.info(f"[RTP-TX]    Remote Port: {self.remote_port}")
            logger.info(f"[RTP-TX]    Audio Size: {len(audio_data)} bytes")
            logger.info(f"[RTP-TX]    Socket Status: {'OK' if self._udp_socket else 'NOT INITIALIZED'}")
            
            # 🔥 DIAGNOSTIC: Voice flow debugging
            logger.info(f"[RTP-TX] [VOICE-DEBUG] send_audio_response called:")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - audio_data_len: {len(audio_data)}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - audio_starts_with_RIFF: {audio_data.startswith(b'RIFF')}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - remote_endpoint_configured: {bool(self.remote_ip and self.remote_port)}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - udp_socket_initialized: {bool(self._udp_socket)}")
            
            # 🔥 CRITICAL FIX: Wait for Asterisk ExternalMedia endpoint to be ready
            # This fixes the missing DTMF menu issue (sending before endpoint initialized)
            if not self.remote_ip or not self.remote_port:
                logger.info(f"[RTP-TX] ⏳ Remote endpoint not ready yet, waiting...")
                endpoint_ready = await self._wait_for_remote_endpoint(timeout_seconds=2.5)
                
                if not endpoint_ready:
                    logger.error(f"[RTP-TX] ❌ Remote endpoint not ready after timeout")
                    logger.error(f"[RTP-TX]    Call ID: {self.call_id}")
                    logger.error(f"[RTP-TX]    Cannot send DTMF menu or any audio without Asterisk RTP endpoint")
                    return False
            
            logger.info(f"[RTP-TX] ✅ Remote endpoint ready: {self.remote_ip}:{self.remote_port}")
            
            logger.info(f"[RTP-TX] 🔊 Sending audio response to {self.remote_ip}:{self.remote_port}")
            
            # 🔥 DEBUG: Log what we're about to send
            logger.info(f"[RTP-TX] 📊 Audio debug info:")
            logger.info(f"[RTP-TX]    Size: {len(audio_data)} bytes")
            logger.info(f"[RTP-TX]    First 50 bytes (hex): {audio_data[:50].hex()}")
            logger.info(f"[RTP-TX]    Starts with RIFF: {audio_data.startswith(b'RIFF')}")
            logger.info(f"[RTP-TX]    Divisible by 160: {len(audio_data) % 160 == 0}")
            logger.info(f"[RTP-TX]    Size <= 2MB: {len(audio_data) <= 2097152}")
            
            # 🔥 CRITICAL FIX: Detect and handle both WAV and raw PCM
            # Sarvam TTS may return:
            # 1. WAV file (starts with b'RIFF')
            # 2. Raw 16-bit PCM (no RIFF header)
            # Treating raw PCM as µ-law causes distorted audio (beeps, blur)
            
            if audio_data.startswith(b'RIFF'):
                # WAV format: parse header and extract PCM
                logger.info(f"[RTP-TX] 🎵 Detected WAV format, parsing header and converting to µ-law 8kHz...")
                try:
                    import io
                    import wave as wave_module
                    
                    # Parse WAV header to get actual sample rate
                    wav_file = io.BytesIO(audio_data)
                    with wave_module.open(wav_file, 'rb') as wav:
                        num_channels = wav.getnchannels()
                        sample_width = wav.getsampwidth()
                        frame_rate = wav.getframerate()
                        num_frames = wav.getnframes()
                        
                        logger.info(f"[RTP-TX]    WAV Header: {num_channels}ch, {sample_width*8}bit, {frame_rate}Hz, {num_frames} frames")
                        logger.info(f"[RTP-TX]    WAV Duration: {(num_frames/frame_rate)*1000:.0f}ms")
                    
                    from ..audio.converter import wav_to_ulaw_8k
                    ulaw_data = wav_to_ulaw_8k(audio_data)
                    
                    logger.info(f"[RTP-TX] ✅ Converted WAV: {len(audio_data)} bytes WAV → {len(ulaw_data)} bytes µ-law @ 8kHz")
                    
                except ValueError as e:
                    logger.error(f"[RTP-TX] ❌ WAV conversion failed: {e}")
                    logger.error(f"[RTP-TX]    Cannot proceed - audio format validation failed")
                    return False
                except Exception as e:
                    logger.error(f"[RTP-TX] ❌ Unexpected error during WAV conversion: {e}", exc_info=True)
                    return False
            elif len(audio_data) > 0 and len(audio_data) % 160 == 0 and len(audio_data) <= 2097152:
                # 🔥 CRITICAL FIX: Check if already µ-law encoded audio (160-byte RTP frames @ 8kHz)
                # Pre-encoded µ-law characteristics:
                # 1. Data size exactly divisible by 160 (20ms @ 8kHz RTP frame size)
                # 2. Reasonable size for pre-recorded audio (< 2MB)
                # 3. DO NOT use byte-range check - all(0 <= b <= 0xFF) is ALWAYS true for PCM too!
                logger.info(f"[RTP-TX] 🎵 Detected pre-encoded µ-law audio ({len(audio_data)} bytes, {len(audio_data)//160} frames)")
                logger.info(f"[RTP-TX]    Skipping conversion - audio already µ-law @ 8kHz")
                ulaw_data = audio_data  # Use as-is
            else:
                # Raw PCM detected (from Sarvam TTS or similar provider)
                # Must convert to µ-law, NOT treat as pre-encoded µ-law!
                logger.info(f"[RTP-TX] 🎵 Detected raw PCM audio ({len(audio_data)} bytes), converting to µ-law 8kHz...")
                try:
                    from ..audio.converter import pcm16_to_ulaw_8k
                    # Assume Sarvam defaults: 16000 Hz, 1 channel (mono), 16-bit
                    # If this fails, it means data is not valid PCM
                    ulaw_data = pcm16_to_ulaw_8k(audio_data, input_sample_rate=16000, input_channels=1)
                    
                    logger.info(f"[RTP-TX] ✅ Converted raw PCM: {len(audio_data)} bytes @ 16kHz → {len(ulaw_data)} bytes µ-law @ 8kHz")
                    logger.info(f"[RTP-TX]    Compression ratio: {len(audio_data)/len(ulaw_data):.2f}x")
                    
                except ValueError as e:
                    logger.error(f"[RTP-TX] ❌ PCM conversion failed: {e}")
                    logger.error(f"[RTP-TX]    Data size: {len(audio_data)} bytes")
                    logger.error(f"[RTP-TX]    Expected: even multiple of 2 (16-bit samples), >= 160 bytes (10ms)")
                    return False
                except Exception as e:
                    logger.error(f"[RTP-TX] ❌ Unexpected error during PCM conversion: {e}", exc_info=True)
                    return False
            
            # Split into 20ms frames (160 bytes each at 8kHz µ-law)
            from ..audio.converter import split_into_rtp_frames
            rtp_frames = split_into_rtp_frames(ulaw_data)
            logger.info(f"[RTP-TX] ✅ Split into {len(rtp_frames)} RTP frames (160 bytes each)")
            
            # Transmit frames and track count
            transmitted_frames = await self._transmit_rtp_frames(rtp_frames)
            
            if transmitted_frames > 0:
                # 🔥 CRITICAL FIX: Properly increment frames_sent counter
                self.frames_sent += transmitted_frames
                self.last_activity = datetime.utcnow()
                logger.info(f"[RTP-TX] ✅ Successfully sent {transmitted_frames} frames")
                logger.info(f"[RTP-TX]    Total frames sent in session: {self.frames_sent}")
                
                # 🔥 PHASE 4 FIX: Mark TTS end for echo guard
                from ..core.echo_guard import get_or_create_echo_guard
                echo_guard = get_or_create_echo_guard(self.call_id)
                
                # Calculate TTS duration from frames
                tts_duration_ms = transmitted_frames * 20  # 20ms per frame @ 8kHz
                
                # Mark TTS end time for echo guard
                echo_guard.mark_tts_end(
                    response_id=self.call_id,
                    tts_end_ms=time.time(),
                    duration_ms=tts_duration_ms
                )
                
                logger.info(f"[EchoGuard] 🎙️ TTS transmission marked: {tts_duration_ms:.0f}ms audio sent")
                
                # 🔥 PHASE 9 FIX: Minimal wait for natural conversation flow
                # Instead of waiting for COMPLETE playback (26-30 seconds!), just wait for initial transmission + minimal buffer
                # This allows caller to start speaking while audio is still playing (natural overlap)
                # Asterisk handles mixing seamlessly
                
                # Minimal wait: just ensure RTP transmission is done + small buffer for Asterisk to queue audio
                # 50ms is enough for Asterisk to receive and start streaming
                # post_wait_ms=0 for intermediate sentence chunks → next chunk starts on the
                # very next 20ms slot (no audible gap between sentences)
                min_wait_ms = max(0, int(post_wait_ms))
                
                logger.info(f"[RTP-TX] ⏱️ CONVERSATION FLOW OPTIMIZATION:")
                logger.info(f"[RTP-TX]    ├─ Transmitted frames: {transmitted_frames}")
                logger.info(f"[RTP-TX]    ├─ Playback duration: {transmitted_frames * 20}ms (async in background)")
                logger.info(f"[RTP-TX]    ├─ Minimal gate lock: {min_wait_ms}ms")
                logger.info(f"[RTP-TX]    └─ Caller can speak immediately after (natural overlap)")
                
                # 🔥 CRITICAL: Use MINIMAL wait instead of full playback wait
                # Caller should be able to start speaking immediately while TTS is still playing
                # This creates natural conversation feel (like talking to real person)
                logger.info(f"[RTP-TX] ⏳ Minimal wait {min_wait_ms}ms for transmission acknowledgment...")
                import asyncio
                if min_wait_ms:
                    await asyncio.sleep(min_wait_ms / 1000.0)
                
                logger.info(f"[RTP-TX] ✅ Transmission complete - listening gate released immediately (fluent conversation)")
                logger.info(f"[RTP-TX] ℹ️  TTS audio continues streaming in background while caller speaks (natural overlap)")
                logger.info(f"[RTP-TX] 🎯 BEFORE: Waited {transmitted_frames * 20}ms (blocking call) = unnatural chatbot feel")
                logger.info(f"[RTP-TX] 🎯 AFTER:  Wait {min_wait_ms}ms (async) = real agent feel ⚡")
                return True
            else:
                logger.error(f"[RTP-TX] ❌ Failed to transmit frames (0 sent)")
                return False
            
        except Exception as e:
            logger.error(f"[RTP-TX] ❌ Exception: {e}", exc_info=True)
            return False
    
    async def _transmit_rtp_frames(self, rtp_frames: list) -> int:
        """
        Transmit RTP frames via UDP socket to remote endpoint
        
        CRITICAL FIXES:
        - Maintain RTP stream state (sequence, timestamp, SSRC)
        - Pace frames at 20ms using monotonic clock
        - Verify UDP socket is functional
        - Properly handle transmission errors
        - Track frames actually sent (not attempted)
        
        Args:
            rtp_frames: List of 160-byte RTP frame payloads (µ-law)
            
        Returns:
            Number of frames successfully transmitted
        """
        try:
            import struct
            import time
            
            # Verify socket and endpoint are ready
            if not self._udp_socket:
                logger.error(f"[RTP-TX] ❌ UDP socket not initialized")
                return 0
            
            if not self.remote_ip or not self.remote_port:
                logger.error(f"[RTP-TX] ❌ Remote endpoint not configured: {self.remote_ip}:{self.remote_port}")
                return 0
            
            if not rtp_frames:
                logger.error(f"[RTP-TX] ❌ No frames to transmit")
                return 0
            
            sent = 0
            seq = self.rtp_sequence if hasattr(self, 'rtp_sequence') else 1
            ts = self.rtp_timestamp if hasattr(self, 'rtp_timestamp') else 0
            ssrc = self.rtp_ssrc if hasattr(self, 'rtp_ssrc') else int(time.time()) % 0xFFFFFFFF
            
            logger.info(f"[RTP-TX] 🚀 Starting transmission of {len(rtp_frames)} frames")
            logger.info(f"[RTP-TX]    Remote: {self.remote_ip}:{self.remote_port}")
            logger.info(f"[RTP-TX]    RTP State: seq={seq}, ts={ts}, SSRC={ssrc}")
            
            # 🔥 DIAGNOSTIC: Voice flow debugging
            logger.info(f"[RTP-TX] [VOICE-DEBUG] _transmit_rtp_frames started:")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - num_frames: {len(rtp_frames)}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - first_frame_size: {len(rtp_frames[0]) if rtp_frames else 0}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - destination: {self.remote_ip}:{self.remote_port}")
            
            # Steady 20ms pacing across back-to-back chunks: if this transmission starts right
            # after the previous one, continue on the same frame clock instead of restarting it
            now_mono = time.monotonic()
            next_due = getattr(self, '_next_frame_due', None)
            if next_due is not None and 0 <= (next_due - now_mono) <= 0.1:
                frame_start_time = next_due
            else:
                frame_start_time = now_mono
            bytes_transmitted = 0
            
            for idx, frame_payload in enumerate(rtp_frames):
                try:
                    # Verify frame is correct size (160 bytes for µ-law)
                    if len(frame_payload) != 160:
                        logger.warning(f"[RTP-TX] ⚠️  Frame {idx} size mismatch: {len(frame_payload)} bytes (expected 160)")
                        # Pad if too small
                        if len(frame_payload) < 160:
                            frame_payload = frame_payload + b'\xff' * (160 - len(frame_payload))
                        # Truncate if too large
                        elif len(frame_payload) > 160:
                            frame_payload = frame_payload[:160]
                    
                    # Calculate timing for this frame (20ms per frame)
                    frame_time = frame_start_time + (idx * 0.020)
                    wait_time = frame_time - time.monotonic()
                    
                    if wait_time > 0:
                        await asyncio.sleep(wait_time)
                    
                    # Build RTP header (12 bytes)
                    seq_num = (seq + idx) & 0xFFFF
                    timestamp = (ts + idx * 160) & 0xFFFFFFFF
                    
                    header = struct.pack(
                        ">BBHII",
                        0x80,           # V=2, P=0, X=0, CC=0
                        0x00,           # M=0, PT=0 (PCMU/µ-law, RFC 3551)
                        seq_num,        # Sequence number (increments per frame)
                        timestamp,      # Timestamp (increments by 160 per frame @ 8kHz)
                        ssrc            # Synchronization source
                    )
                    
                    packet = header + frame_payload  # 12 + 160 = 172 bytes total
                    
                    # 🔥 CRITICAL: Send via UDP socket
                    try:
                        bytes_sent = self._udp_socket.sendto(packet, (self.remote_ip, self.remote_port))
                        if idx == 0:
                            # ⏱️ wall-clock time of frame 0 (used for per-turn latency report)
                            self.last_first_frame_ts = time.time()
                        if bytes_sent == len(packet):
                            sent += 1
                            bytes_transmitted += bytes_sent
                            # 🔥 DIAGNOSTIC: Log first few frames for verification
                            if idx < 3:
                                logger.info(f"[RTP-TX] [VOICE-DEBUG] Frame {idx} sent successfully: {bytes_sent} bytes")
                        else:
                            logger.warning(f"[RTP-TX] ⚠️  Frame {idx}: sent {bytes_sent}/{len(packet)} bytes")
                            sent += 1  # Count as sent even if partial
                    except OSError as e:
                        logger.error(f"[RTP-TX] ❌ UDP send failed on frame {idx}: {e}")
                        logger.error(f"[RTP-TX] [VOICE-DEBUG] Socket send error details:")
                        logger.error(f"[RTP-TX] [VOICE-DEBUG]  - errno: {e.errno}")
                        logger.error(f"[RTP-TX] [VOICE-DEBUG]  - strerror: {e.strerror}")
                        # Continue with next frame, don't break
                        continue
                    
                except Exception as e:
                    logger.error(f"[RTP-TX] Error processing frame {idx}: {e}")
                    continue  # Try next frame
            
            # Update state for next transmission
            self._next_frame_due = frame_start_time + len(rtp_frames) * 0.020
            self.rtp_sequence = (seq + len(rtp_frames)) & 0xFFFF
            self.rtp_timestamp = (ts + len(rtp_frames) * 160) & 0xFFFFFFFF
            
            logger.info(f"[RTP-TX] ✅ Transmission complete: {sent}/{len(rtp_frames)} frames sent")
            logger.info(f"[RTP-TX]    Bytes transmitted: {bytes_transmitted}")
            logger.info(f"[RTP-TX]    New RTP state: seq={self.rtp_sequence}, ts={self.rtp_timestamp}")
            
            # 🔥 DIAGNOSTIC: Voice flow debugging
            logger.info(f"[RTP-TX] [VOICE-DEBUG] _transmit_rtp_frames completed:")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - frames_sent: {sent}/{len(rtp_frames)}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - bytes_transmitted: {bytes_transmitted}")
            logger.info(f"[RTP-TX] [VOICE-DEBUG]  - transmission_success: {sent > 0}")
            
            return sent
            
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
            
            # Initialize persistent UDP socket for RTP I/O
            socket_initialized = await session.initialize_rtp_socket()
            if not socket_initialized:
                logger.error(f"[MediaService] Failed to initialize RTP socket for {config.call_id}")
                return None
            
            # Start RTP receiver to capture incoming audio from caller
            receiver_started = await session.start_rtp_receiver()
            if not receiver_started:
                logger.warning(f"[MediaService] ⚠️  Failed to start RTP receiver for {config.call_id}, continuing...")
            
            async with self.lock:
                self.sessions[config.call_id] = session
            
            logger.info(f"[MediaService] ✅ Media session created for {config.call_id}")
            logger.info(f"[MediaService]    RTP Port: {rtp_port} (bidirectional)")
            logger.info(f"[MediaService]    Language: {config.language}")
            logger.info(f"[MediaService]    Status: Ready for TTS TX and caller RX")
            
            return session
        
        except Exception as e:
            logger.error(f"[MediaService] Error creating session: {e}")
            return None
    
    async def allocate_rtp_port(self, call_id: str = None) -> Optional[int]:
        """
        Allocate an RTP port for a call
        
        PHASE 5 FIX: Register allocated port with resource tracker for cleanup
        
        Args:
            call_id: Optional call ID for tracking (can be generated)
            
        Returns:
            Allocated port number or None if failed
        """
        if not call_id:
            # Generate temporary ID for port allocation
            import uuid
            call_id = f"temp_{uuid.uuid4().hex[:8]}"
        
        try:
            port = await self.port_pool.allocate_port(call_id)
            if port:
                logger.info(f"[MediaService] ✅ RTP port allocated: {port} for {call_id}")
                
                # PHASE 5 FIX: Register port with resource tracker for lifecycle tracking
                try:
                    from ..services.resource_tracker import register_rtp_port
                    from ..config import MY_PC_IP
                    register_rtp_port(call_id, port, MY_PC_IP)
                except Exception as e:
                    logger.warning(f"[MediaService] ⚠️ Could not register port with resource tracker: {e}")
            else:
                logger.error(f"[MediaService] ❌ Failed to allocate RTP port for {call_id}")
            return port
        except Exception as e:
            logger.error(f"[MediaService] Error allocating RTP port: {e}")
            return None
    
    async def release_rtp_port(self, call_id: str) -> bool:
        """
        Release an RTP port allocation
        
        Args:
            call_id: Call ID associated with the port
            
        Returns:
            True if released successfully
        """
        try:
            result = await self.port_pool.release_port(call_id)
            if result:
                logger.info(f"[MediaService] ✅ RTP port released for {call_id}")
            else:
                logger.warning(f"[MediaService] ⚠️  Could not release port for {call_id}")
            return result
        except Exception as e:
            logger.error(f"[MediaService] Error releasing RTP port: {e}")
            return False
    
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
        
        PHASE 5 FIX: Clear resource tracker after cleanup to prevent memory leaks
        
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
            
            # PHASE 5 FIX: Clear resource tracker entry for this call
            try:
                from ..services.resource_tracker import clear_resources
                clear_resources(call_id)
            except Exception as e:
                logger.warning(f"[MediaService] ⚠️ Could not clear resource tracker: {e}")
            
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
                    # Clean up RTP socket and receiver
                    await session.cleanup()
                    session.is_active = False
                    del self.sessions[call_id]
            
            # Release RTP port
            await self.port_pool.release_port(call_id)
            
            logger.info(f"[MediaService] Session closed and cleaned up: {call_id}")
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
