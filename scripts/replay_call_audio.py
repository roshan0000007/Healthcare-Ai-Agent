"""
Call Audio Replay Script

Replays synthetic call audio through the STT pipeline for testing:
- Simulates RTP audio frames at 8kHz
- Sends through audio buffer → noise pipeline → STT processor
- Logs all stages: sample rates, VAD, resampling, transcription
- Verifies end-to-end flow works correctly

Usage:
    python scripts/replay_call_audio.py --scenario simple_greeting
    python scripts/replay_call_audio.py --scenario with_background_noise
    python scripts/replay_call_audio.py --scenario echo_detection

Scenarios:
1. simple_greeting: Clean speech "Hello, I'd like to book an appointment"
2. with_background_noise: Same speech with background noise overlay
3. echo_detection: TTS followed by echo during listening window
4. fast_response: Quick "Yes" response < 300ms (should reject)
5. silence: Pure silence (should reject with VAD < 0.60)
"""

import asyncio
import logging
import numpy as np
import io
import wave
import argparse
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))


class CallAudioReplay:
    """Replays synthetic call audio through STT pipeline"""
    
    def __init__(self, scenario: str = "simple_greeting"):
        self.scenario = scenario
        self.sample_rate = 8000  # RTP rate
        self.call_id = f"replay_{scenario}"
    
    def generate_speech_audio(self, duration_ms: int = 2000, freq_range=(200, 400)) -> bytes:
        """Generate speech-like audio (FM modulated sine wave)"""
        num_samples = int(self.sample_rate * duration_ms / 1000)
        t = np.arange(num_samples) / self.sample_rate
        
        # Frequency modulation for speech-like effect
        min_freq, max_freq = freq_range
        carrier_freq = (min_freq + max_freq) / 2
        mod_freq = 5  # 5Hz modulation
        
        frequency = carrier_freq + (max_freq - min_freq) / 2 * np.sin(2 * np.pi * mod_freq * t)
        waveform = 0.1 * np.sin(2 * np.pi * frequency * t)
        
        # Envelope (attack, sustain, release)
        attack_samples = int(0.05 * self.sample_rate)
        release_samples = int(0.1 * self.sample_rate)
        envelope = np.ones(num_samples)
        envelope[:attack_samples] = np.linspace(0, 1, attack_samples)
        envelope[-release_samples:] = np.linspace(1, 0, release_samples)
        
        waveform = waveform * envelope
        
        # Convert to int16
        audio_int16 = np.clip(waveform * 32767, -32768, 32767).astype(np.int16)
        return audio_int16.tobytes()
    
    def generate_background_noise(self, duration_ms: int = 2000) -> bytes:
        """Generate background noise (pink noise)"""
        num_samples = int(self.sample_rate * duration_ms / 1000)
        
        # Simple pink noise approximation using filtered white noise
        white = np.random.randn(num_samples)
        pink = np.cumsum(white) / 100  # Rough pink noise filter
        pink = pink / np.max(np.abs(pink))  # Normalize
        
        audio_int16 = np.clip(pink * 32767 * 0.02, -32768, 32767).astype(np.int16)
        return audio_int16.tobytes()
    
    def mix_audio(self, audio1: bytes, audio2: bytes, ratio: float = 0.5) -> bytes:
        """Mix two audio streams"""
        samples1 = np.frombuffer(audio1, dtype=np.int16).astype(np.float32) / 32768.0
        samples2 = np.frombuffer(audio2, dtype=np.int16).astype(np.float32) / 32768.0
        
        # Pad to same length
        max_len = max(len(samples1), len(samples2))
        if len(samples1) < max_len:
            samples1 = np.pad(samples1, (0, max_len - len(samples1)))
        if len(samples2) < max_len:
            samples2 = np.pad(samples2, (0, max_len - len(samples2)))
        
        mixed = ratio * samples1 + (1 - ratio) * samples2
        mixed = np.clip(mixed, -1, 1)
        
        audio_int16 = (mixed * 32767).astype(np.int16)
        return audio_int16.tobytes()
    
    def scenario_simple_greeting(self) -> bytes:
        """Scenario 1: Clean speech"""
        logger.info("\n" + "="*70)
        logger.info("SCENARIO 1: Simple Greeting (Clean Speech)")
        logger.info("="*70)
        logger.info("Description: 'Hello, I'd like to book an appointment'")
        logger.info("Duration: 2 seconds")
        logger.info("Noise: None")
        
        audio = self.generate_speech_audio(duration_ms=2000, freq_range=(200, 400))
        
        logger.info(f"Generated: {len(audio)} bytes @ {self.sample_rate}kHz")
        return audio
    
    def scenario_with_background_noise(self) -> bytes:
        """Scenario 2: Speech with background noise"""
        logger.info("\n" + "="*70)
        logger.info("SCENARIO 2: With Background Noise")
        logger.info("="*70)
        logger.info("Description: Speech overlaid with background noise (cafe)")
        logger.info("Duration: 2 seconds")
        logger.info("Noise: Pink noise at -20dB relative to speech")
        
        speech = self.generate_speech_audio(duration_ms=2000, freq_range=(200, 400))
        noise = self.generate_background_noise(duration_ms=2000)
        
        mixed = self.mix_audio(speech, noise, ratio=0.9)  # 90% speech, 10% noise
        
        logger.info(f"Generated: {len(mixed)} bytes @ {self.sample_rate}kHz")
        return mixed
    
    def scenario_echo_detection(self) -> bytes:
        """Scenario 3: TTS followed by echo"""
        logger.info("\n" + "="*70)
        logger.info("SCENARIO 3: Echo Detection (TTS Leakage)")
        logger.info("="*70)
        logger.info("Description: TTS audio played, then echo detected during listening")
        logger.info("Duration: 1s TTS + 500ms silence + 500ms echo")
        logger.info("Echo: TTS audio reflection at 70% amplitude")
        
        # TTS-like audio
        tts_audio = self.generate_speech_audio(duration_ms=1000, freq_range=(300, 600))
        
        # Silence gap (Asterisk processing)
        silence = bytes(int(0.5 * self.sample_rate) * 2)
        
        # Echo (attenuated TTS reflection)
        echo_samples = np.frombuffer(tts_audio, dtype=np.int16).astype(np.float32) / 32768.0
        echo_samples = echo_samples * 0.7  # 70% amplitude
        echo_audio = np.clip(echo_samples * 32767, -32768, 32767).astype(np.int16)
        echo_audio = echo_audio.tobytes()
        
        # Pad echo to 500ms
        echo_audio = echo_audio + bytes(int(0.5 * self.sample_rate) * 2 - len(echo_audio))
        
        combined = tts_audio + silence + echo_audio
        
        logger.info(f"Generated: {len(combined)} bytes @ {self.sample_rate}kHz")
        logger.info(f"  - TTS: 1000ms")
        logger.info(f"  - Silence: 500ms")
        logger.info(f"  - Echo: 500ms @ 0.7 amplitude")
        
        return combined
    
    def scenario_fast_response(self) -> bytes:
        """Scenario 4: Too-short response (<300ms)"""
        logger.info("\n" + "="*70)
        logger.info("SCENARIO 4: Fast Response (< 300ms)")
        logger.info("="*70)
        logger.info("Description: Quick response 'Yes' (should be rejected)")
        logger.info("Duration: 100ms")
        logger.info("Noise: None")
        logger.info("Expected: REJECT (< 300ms minimum)")
        
        audio = self.generate_speech_audio(duration_ms=100, freq_range=(200, 400))
        
        logger.info(f"Generated: {len(audio)} bytes @ {self.sample_rate}kHz")
        return audio
    
    def scenario_silence(self) -> bytes:
        """Scenario 5: Pure silence"""
        logger.info("\n" + "="*70)
        logger.info("SCENARIO 5: Pure Silence")
        logger.info("="*70)
        logger.info("Description: No audio input (should be rejected)")
        logger.info("Duration: 2 seconds")
        logger.info("Noise: None")
        logger.info("Expected: REJECT (VAD < 0.60)")
        
        audio = bytes(int(2.0 * self.sample_rate) * 2)
        
        logger.info(f"Generated: {len(audio)} bytes @ {self.sample_rate}kHz")
        return audio
    
    async def process_audio(self, audio_data: bytes):
        """Process audio through STT pipeline"""
        logger.info("\n" + "="*70)
        logger.info("STT PIPELINE PROCESSING")
        logger.info("="*70)
        
        try:
            from src.stt.audio_buffer import AudioBuffer
            from src.stt.stt_processor import STTProcessor, STTProcessorConfig
            from src.config import RTP_SAMPLE_RATE, STT_SAMPLE_RATE
            
            # Create buffer
            buffer = AudioBuffer(buffer_size=max(32000, len(audio_data) + 1000))
            buffer.add_frame(audio_data)
            
            logger.info(f"Input audio: {len(audio_data)} bytes @ {RTP_SAMPLE_RATE}kHz")
            logger.info(f"Buffer: {len(audio_data)} bytes added")
            
            # Create processor
            config = STTProcessorConfig(language="en")
            processor = STTProcessor(config=config)
            
            # Process
            result = await processor.process_buffer(buffer)
            
            if result:
                logger.info(f"\n✅ Transcription successful:")
                logger.info(f"   Text: '{result.text}'")
                logger.info(f"   Confidence: {result.confidence:.2f}")
                logger.info(f"   Processing time: {result.processing_time_ms:.0f}ms")
            else:
                logger.warning(f"\n⚠️ No transcription result (NULL or empty)")
            
            return result
            
        except Exception as e:
            logger.error(f"\n❌ Processing failed: {e}", exc_info=True)
            return None
    
    async def run(self):
        """Run the scenario"""
        logger.info("\n\n")
        logger.info("╔" + "="*68 + "╗")
        logger.info("║" + " "*20 + "CALL AUDIO REPLAY SCRIPT" + " "*24 + "║")
        logger.info("╚" + "="*68 + "╝")
        
        # Generate audio for scenario
        if self.scenario == "simple_greeting":
            audio = self.scenario_simple_greeting()
        elif self.scenario == "with_background_noise":
            audio = self.scenario_with_background_noise()
        elif self.scenario == "echo_detection":
            audio = self.scenario_echo_detection()
        elif self.scenario == "fast_response":
            audio = self.scenario_fast_response()
        elif self.scenario == "silence":
            audio = self.scenario_silence()
        else:
            logger.error(f"Unknown scenario: {self.scenario}")
            return False
        
        # Process through pipeline
        result = await self.process_audio(audio)
        
        logger.info("\n" + "="*70)
        logger.info("REPLAY COMPLETE")
        logger.info("="*70 + "\n")
        
        return result is not None


async def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Replay call audio through STT pipeline"
    )
    parser.add_argument(
        "--scenario",
        choices=["simple_greeting", "with_background_noise", "echo_detection", "fast_response", "silence"],
        default="simple_greeting",
        help="Audio scenario to replay"
    )
    
    args = parser.parse_args()
    
    # Set up logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run replay
    replay = CallAudioReplay(scenario=args.scenario)
    success = await replay.run()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    asyncio.run(main())
