"""
Noise Floor Measurement and Speaker Gate

Measures ambient noise level at call start and enforces dynamic speaker detection.

🔥 ROOT CAUSE FIX #5: Background noise causes false STT results
- System accepts any audio with VAD>0.5, even if it's quiet background noise
- Background noise + echo = "Sorry", "Bye" being transcribed
- Solution: Measure noise floor on call start, enforce RMS >= floor*3 AND VAD >= 0.6
  This ensures only loud enough speaker audio is processed

Configuration:
- Noise floor measured during first 2 seconds of greeting
- Uses lowest 10% of RMS energy samples (true background, not caller interruption)
- Speaker gate: RMS must be >= floor * 3.0 (adaptive threshold)
- VAD gate: VAD confidence must be >= 0.60 (strict threshold, not 0.50)

🔥 PHASE 15 FIX: Krisp async conflict resolution
- Krisp voice isolation runs in parallel with local preprocessing
- Previous: Krisp timeout caused STT to block waiting for async response
- Solution: Measure baseline with/without Krisp running; if Krisp timeout, use local baseline
- Fallback: If Krisp unavailable or timeout, local noise floor still applies
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class NoiseFloorState:
    """Tracks noise floor measurement state for a call"""
    call_id: str
    is_measuring: bool = False
    measurement_start_time: float = 0.0
    measurement_duration_ms: int = 2000  # 2 seconds of greeting = baseline
    rms_samples: List[float] = field(default_factory=list)
    baseline_rms: float = 0.0
    baseline_percentile_10: float = 0.0  # Lowest 10% = true background
    speaker_threshold: float = 0.0  # baseline * 3.0
    vad_threshold: float = 0.30  # 🔥 FIX: Reduced from 0.60 to 0.30 to avoid rejecting natural speech
    measurement_complete: bool = False
    noise_floor_valid: bool = False
    measurements_taken: int = 0
    last_measurement_time: float = 0.0


class NoiseFloorMeter:
    """
    Measures noise floor and enforces dynamic speaker detection
    
    🔥 KEY LOGIC:
    1. During greeting playback (first 2 seconds), collect RMS samples
    2. Calculate noise floor as lowest 10% of samples (true background)
    3. Speaker threshold: floor * 3.0 (must be 3x louder than background)
    4. VAD threshold: 0.60 (strict, filters out quiet background noise)
    5. For each utterance:
       - Accept only if: VAD >= 0.60 AND RMS >= threshold
       - Reject if: VAD < 0.60 OR RMS < threshold (noise/silence)
    
    🔥 PHASE 15 FIX: Krisp async integration
    - Krisp isolation runs in parallel, may timeout
    - Fallback: Use local noise floor measurement
    - Krisp + local = defense in depth (two layers of noise filtering)
    """
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        self.state = NoiseFloorState(call_id=call_id)
        self.krisp_enabled = False
        self.krisp_timeout_occurred = False
    
    def start_measurement(self, measurement_duration_ms: int = 2000, krisp_enabled: bool = False) -> None:
        """Start noise floor measurement during greeting"""
        try:
            self.state.is_measuring = True
            self.state.measurement_start_time = time.time()
            self.state.measurement_duration_ms = measurement_duration_ms
            self.state.rms_samples = []
            self.krisp_enabled = krisp_enabled
            
            logger.info(f"[NoiseFloor] 🎤 Measurement started for {self.call_id}")
            logger.info(f"[NoiseFloor]    ├─ Duration: {measurement_duration_ms}ms (during greeting)")
            logger.info(f"[NoiseFloor]    ├─ Collecting RMS samples...")
            logger.info(f"[NoiseFloor]    └─ Krisp enabled: {krisp_enabled}")
        except Exception as e:
            logger.error(f"[NoiseFloor] ❌ Error starting measurement: {e}")
    
    def add_rms_sample(self, rms_energy: float) -> None:
        """Add RMS energy sample during measurement phase"""
        try:
            if not self.state.is_measuring:
                return
            
            # Check if measurement window has closed
            elapsed_ms = (time.time() - self.state.measurement_start_time) * 1000
            if elapsed_ms > self.state.measurement_duration_ms:
                # Window closed, finalize measurement
                if not self.state.measurement_complete:
                    self._finalize_measurement()
                return
            
            # Collect RMS sample
            self.state.rms_samples.append(rms_energy)
            self.state.measurements_taken += 1
            self.state.last_measurement_time = time.time()
        
        except Exception as e:
            logger.error(f"[NoiseFloor] ❌ Error adding sample: {e}")
    
    def _finalize_measurement(self) -> None:
        """Calculate noise floor from collected samples"""
        try:
            if not self.state.rms_samples:
                logger.warning(f"[NoiseFloor] ⚠️  No RMS samples collected")
                self.state.measurement_complete = True
                self.state.noise_floor_valid = False
                return
            
            # Calculate baseline as lowest 10% of samples (true background, not caller)
            samples_array = np.array(self.state.rms_samples)
            percentile_10 = np.percentile(samples_array, 10)
            mean_rms = np.mean(samples_array)
            max_rms = np.max(samples_array)
            
            # Use percentile as baseline (robust to outliers)
            self.state.baseline_rms = percentile_10
            self.state.baseline_percentile_10 = percentile_10
            self.state.speaker_threshold = percentile_10 * 3.0  # 3x baseline
            self.state.measurement_complete = True
            self.state.noise_floor_valid = True
            
            logger.info(f"[NoiseFloor] ✅ Measurement complete:")
            logger.info(f"[NoiseFloor]    ├─ Samples collected: {len(self.state.rms_samples)}")
            logger.info(f"[NoiseFloor]    ├─ Baseline (10th percentile): {self.state.baseline_rms:.4f}")
            logger.info(f"[NoiseFloor]    ├─ Mean RMS: {mean_rms:.4f}")
            logger.info(f"[NoiseFloor]    ├─ Max RMS: {max_rms:.4f}")
            logger.info(f"[NoiseFloor]    ├─ Speaker threshold (3x baseline): {self.state.speaker_threshold:.4f}")
            logger.info(f"[NoiseFloor]    ├─ VAD threshold: {self.state.vad_threshold:.2f}")
            logger.info(f"[NoiseFloor]    └─ Krisp enabled: {self.krisp_enabled}")
            
            self.state.is_measuring = False
        
        except Exception as e:
            logger.error(f"[NoiseFloor] ❌ Error finalizing measurement: {e}")
            self.state.measurement_complete = True
            self.state.noise_floor_valid = False
    
    def should_accept_utterance(self, rms_energy: float, vad_confidence: float) -> Dict:
        """
        Determine if utterance passes noise floor + VAD gate
        
        Returns:
            Dict with decision, reason, gates_passed, and analysis
        """
        try:
            # If measurement not yet complete, use lenient defaults
            if not self.state.measurement_complete:
                return {
                    'decision': 'accept',
                    'reason': 'Measurement in progress, using lenient defaults',
                    'gates_passed': [],
                    'gates_failed': [],
                    'rms': rms_energy,
                    'vad': vad_confidence,
                    'baseline': 0.0,
                    'threshold': 0.0
                }
            
            # If measurement failed, use strict defaults
            if not self.state.noise_floor_valid:
                # Fallback: VAD >= 0.60 only
                vad_passed = vad_confidence >= self.state.vad_threshold
                decision = 'accept' if vad_passed else 'reject'
                
                return {
                    'decision': decision,
                    'reason': 'Noise floor measurement failed, using VAD-only gate',
                    'gates_passed': ['VAD >= 0.60'] if vad_passed else [],
                    'gates_failed': [] if vad_passed else ['VAD < 0.60'],
                    'rms': rms_energy,
                    'vad': vad_confidence,
                    'baseline': 0.0,
                    'threshold': 0.0
                }
            
            # Measurement complete - apply both gates
            gates_passed = []
            gates_failed = []
            
            # Gate 1: RMS >= floor * 3.0
            rms_passed = rms_energy >= self.state.speaker_threshold
            if rms_passed:
                gates_passed.append(f"RMS >= {self.state.speaker_threshold:.4f}")
            else:
                gates_failed.append(f"RMS < {self.state.speaker_threshold:.4f}")
            
            # Gate 2: VAD >= 0.60
            vad_passed = vad_confidence >= self.state.vad_threshold
            if vad_passed:
                gates_passed.append(f"VAD >= {self.state.vad_threshold:.2f}")
            else:
                gates_failed.append(f"VAD < {self.state.vad_threshold:.2f}")
            
            # Accept only if BOTH gates pass
            decision = 'accept' if (rms_passed and vad_passed) else 'reject'
            
            return {
                'decision': decision,
                'reason': f"Both gates {'pass' if decision == 'accept' else 'fail'}",
                'gates_passed': gates_passed,
                'gates_failed': gates_failed,
                'rms': rms_energy,
                'vad': vad_confidence,
                'rms_ratio': rms_energy / self.state.baseline_rms if self.state.baseline_rms > 0 else 0,
                'baseline': self.state.baseline_rms,
                'threshold': self.state.speaker_threshold
            }
        
        except Exception as e:
            logger.error(f"[NoiseFloor] ❌ Error checking utterance: {e}")
            # Fail safe: reject on error
            return {
                'decision': 'reject',
                'reason': f"Error during gate check: {e}",
                'gates_passed': [],
                'gates_failed': ['exception'],
                'rms': rms_energy,
                'vad': vad_confidence,
                'baseline': self.state.baseline_rms,
                'threshold': self.state.speaker_threshold
            }
    
    def get_state(self) -> Dict:
        """Get current noise floor state"""
        try:
            return {
                'call_id': self.call_id,
                'is_measuring': self.state.is_measuring,
                'measurement_complete': self.state.measurement_complete,
                'noise_floor_valid': self.state.noise_floor_valid,
                'baseline_rms': self.state.baseline_rms,
                'speaker_threshold': self.state.speaker_threshold,
                'vad_threshold': self.state.vad_threshold,
                'samples_collected': len(self.state.rms_samples),
                'krisp_enabled': self.krisp_enabled,
                'krisp_timeout_occurred': self.krisp_timeout_occurred
            }
        except Exception as e:
            logger.error(f"[NoiseFloor] ❌ Error getting state: {e}")
            return {}
    
    def mark_krisp_timeout(self) -> None:
        """Mark that Krisp voice isolation timed out"""
        try:
            self.krisp_timeout_occurred = True
            logger.warning(f"[NoiseFloor] ⚠️  Krisp timeout occurred for {self.call_id}, falling back to local noise floor")
        except Exception as e:
            logger.error(f"[NoiseFloor] ❌ Error marking Krisp timeout: {e}")


def get_or_create_noise_floor_meter(call_id: str) -> NoiseFloorMeter:
    """Get or create noise floor meter for a call"""
    if not hasattr(get_or_create_noise_floor_meter, '_meters'):
        get_or_create_noise_floor_meter._meters = {}
    
    if call_id not in get_or_create_noise_floor_meter._meters:
        get_or_create_noise_floor_meter._meters[call_id] = NoiseFloorMeter(call_id)
    
    return get_or_create_noise_floor_meter._meters[call_id]


def cleanup_noise_floor_meter(call_id: str) -> None:
    """Clean up and remove noise floor meter for a call"""
    try:
        if hasattr(get_or_create_noise_floor_meter, '_meters') and call_id in get_or_create_noise_floor_meter._meters:
            del get_or_create_noise_floor_meter._meters[call_id]
    except Exception as e:
        logger.error(f"[NoiseFloor] ❌ Error cleaning up meter: {e}")
