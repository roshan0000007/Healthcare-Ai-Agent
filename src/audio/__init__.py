"""Audio processing module"""
from .converter import wav_to_ulaw_8k, split_into_rtp_frames, duration_seconds

__all__ = ['wav_to_ulaw_8k', 'split_into_rtp_frames', 'duration_seconds']
