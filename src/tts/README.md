# Text-To-Speech (TTS) Module

## Overview

The TTS module converts LLM-generated text responses to natural speech audio for the caller. It handles:

- **Text Synthesis**: Convert text to speech using Sarvam API
- **Multi-Call Support**: Manage TTS for multiple concurrent calls
- **Multiple Providers**: Sarvam (primary), Google, AWS, Azure (extensible)
- **Multilingual**: Support for multiple Indian languages
- **Voice Selection**: Choose from multiple voices (Priya, Arjun, etc.)
- **Audio Output**: Manage streaming audio and buffers
- **Quality Control**: Confidence scoring, error handling

---

## Architecture

```
LLM Response Text
        ↓
TTSService.convert_response_to_speech()
        ↓
TTSManager.synthesize_response()
        ↓
TTSProcessor.synthesize()
        ↓
Sarvam API
(HTTP POST: text + voice + language parameters)
        ↓
TTSAudio {
  audio_data: WAV bytes,
  duration_ms: 3500,
  processing_time_ms: 250
}
        ↓
AudioOutputBuffer
        ↓
RTP Stream → Caller
```

---

## Module Components

### 1. **tts_config.py** - Configuration
Defines TTS settings and parameters:

```python
from src.tts import TTSConfig, TTSProvider, TTSVoice

config = TTSConfig(
    provider=TTSProvider.SARVAM,
    voice=TTSVoice.PRIYA,
    language='en',
    sample_rate=16000,
    speaking_rate=0.95,  # Slower delivery for clarity (0.5-2.0)
    pitch=0.0,           # Natural pitch (-0.5 to 0.5) - MUST be in this range for Sarvam!
    volume=0.95,         # Slightly lower for natural tone (0.1-2.5)
)
```

**Key Settings**:
- `provider`: Which TTS provider to use
- `voice`: Voice name (Priya, Arjun, Anjali, etc.)
- `language`: Language code (en, hi, bn, etc.)
- `sample_rate`: Audio sample rate (Hz)
- `speaking_rate`: Speed of speech (0.5-2.0, default 0.95 for clarity)
- `pitch`: Pitch adjustment (-0.5 to 0.5 for Sarvam API, default 0.0 = natural)
- `volume`: Output volume (0.1-2.5, default 0.95)

### 2. **audio_output.py** - Output Management
Handles audio output streaming and buffering:

```python
from src.tts import AudioOutput, AudioOutputBuffer

# Create buffer for call
buffer = AudioOutputBuffer(buffer_size=65536)

# Add audio chunks
buffer.add_chunk(audio_data)

# Get complete audio
complete_audio = buffer.get_buffer_data()
```

**Features**:
- Circular buffer for audio output
- Chunk-based audio streaming
- Output statistics and monitoring
- Multi-call stream buffer management

### 3. **tts_processor.py** - Processing
Processes text with different providers:

```python
from src.tts import TTSProcessor

processor = TTSProcessor(config)
result = await processor.synthesize("Hello, how can I help?", language='en', voice='priya')

# Result contains:
# - audio_data: WAV audio bytes
# - duration_ms: Audio duration
# - processing_time_ms: API latency
# - text: Original text
# - voice: Voice used
# - language: Language used
```

**Supported Providers**:
- ✅ Sarvam (implemented, primary)
- 🔧 Google (stub)
- 🔧 AWS (stub)
- 🔧 Azure (stub)

### 4. **tts_manager.py** - Orchestration
Manages TTS for entire call lifecycle:

```python
from src.tts import TTSManager

manager = TTSManager(config)

# Create session
session = manager.create_session(call_id='call-123', language='en', voice='priya')

# Synthesize response
result = await manager.synthesize_response(call_id, "Thank you for calling")

# Get complete audio
audio = manager.get_output_audio(call_id)

# Close session
manager.close_session(call_id)
```

**Session Management**:
- Create/close TTS sessions per call
- Synthesize text responses
- Manage audio output buffers
- Collect statistics

### 5. **tts_service.py** - Service Layer
High-level service for call handlers:

```python
from src.tts import TTSService, get_tts_service

service = get_tts_service()

# Start session
service.start_call_response(call_id, language='en')

# Convert response
result = await service.convert_response_to_speech(call_id, "Here's the information...")

# Get audio
audio_result = service.get_response_audio(call_id)

# End session
service.end_call_response(call_id)
```

---

## Usage in Call Flow

### Integration with CallHandler

```python
from src.tts import get_tts_service

class CallHandler:
    async def on_call_start(self, call_id, user_id, dnid, caller_number):
        """Initialize TTS when call starts"""
        
        tts_service = get_tts_service()
        
        # Determine language from caller info
        language = self._detect_language(caller_number) or 'en'
        
        # Start TTS
        result = tts_service.start_call_response(call_id, language)
        
        if result['success']:
            logger.info(f"✅ TTS started for {call_id}")
    
    async def on_llm_response(self, call_id, response_text):
        """Convert LLM response to speech"""
        
        tts_service = get_tts_service()
        
        # Synthesize response
        result = await tts_service.convert_response_to_speech(call_id, response_text)
        
        if result['success']:
            # Get audio and stream to caller
            audio_data = result['audio_data']
            duration_ms = result['duration_ms']
            
            # Stream audio to RTP
            await self.stream_audio_to_caller(call_id, audio_data)
            
            # Wait for audio to complete
            await asyncio.sleep(duration_ms / 1000)
    
    async def on_call_end(self, call_id):
        """Finalize TTS when call ends"""
        
        tts_service = get_tts_service()
        
        # Get stats
        stats = tts_service.get_call_stats(call_id)
        
        # End TTS session
        result = tts_service.end_call_response(call_id)
        
        if result['success']:
            logger.info(f"✅ TTS session ended for {call_id}")
```

---

## Configuration (.env)

```
# Text-To-Speech (TTS)
TTS_PROVIDER=sarvam
SARVAM_API_KEY=sk_xxx
SARVAM_TTS_MODEL=bulbul:v3
SARVAM_DEFAULT_VOICE=priya
TTS_SAMPLE_RATE=16000
TTS_SPEAKING_RATE=0.95       # Slower for clarity (0.5-2.0)
TTS_PITCH=0.0                # Natural pitch (-0.5 to 0.5) ⚠️ CRITICAL: Sarvam rejects values outside this range!
TTS_VOLUME=0.95              # Slightly lower for natural tone (0.1-2.5)
```

---

## API Reference

### TTSService (High-Level)

```python
# Start response session
start_call_response(call_id, language=None, voice=None) → dict

# Convert response to speech
convert_response_to_speech(call_id, text, language=None, voice=None) → dict

# Batch convert
convert_responses_batch(call_id, texts, language=None, voice=None) → dict

# Get audio
get_response_audio(call_id) → dict

# Get stats
get_call_stats(call_id) → dict

# End session
end_call_response(call_id) → dict

# System stats
get_system_stats() → dict
```

### TTSManager (Low-Level)

```python
# Session management
create_session(call_id, language=None, voice=None) → CallTTSSession
get_session(call_id) → CallTTSSession
close_session(call_id) → bool
cleanup_session(call_id) → None

# Synthesis
synthesize_response(call_id, text, language=None, voice=None) → Optional[TTSAudio]
synthesize_batch(call_id, texts, language=None, voice=None) → List[Optional[TTSAudio]]

# Audio output
get_output_audio(call_id) → Optional[bytes]

# Statistics
get_session_stats(call_id) → dict
get_all_sessions_stats() → dict
get_active_session_count() → int
```

---

## Data Flow During Call

```
LLM Processing
  ↓
Agent.generate_response()
  → "Thank you, I've booked your appointment"
  ↓
CallHandler.on_llm_response()
  ↓
TTSService.convert_response_to_speech()
  ├─ call_id: "call-123"
  ├─ text: "Thank you, I've booked..."
  └─ language: "en"
  ↓
TTSManager.synthesize_response()
  ↓
TTSProcessor.synthesize()
  ↓
Sarvam API
  ├─ Request: {text, voice, language, speaking_rate, pitch}
  ├─ HTTP POST to https://api.sarvam.ai/text-to-speech
  └─ Response: WAV audio bytes
  ↓
TTSAudio {
  audio_data: b'...' (WAV bytes),
  duration_ms: 3500,
  processing_time_ms: 250,
  text: "Thank you, I've booked..."
}
  ↓
AudioOutputBuffer (accumulate audio)
  ↓
Stream to RTP → Caller Hears: "Thank you, I've booked your appointment"
```

---

## Supported Voices

| Voice | Gender | Tone | Best For |
|-------|--------|------|----------|
| Priya | Female | Friendly, Natural | General purpose (default) |
| Arjun | Male | Professional | Business, formal |
| Anjali | Female | Calm | Support, care |
| Vikram | Male | Energetic | Sales, promotions |
| Meera | Female | Formal | Official announcements |
| Rohan | Male | Casual | Informal, friendly |

---

## Multilingual Support

| Language | Code | Region |
|----------|------|--------|
| English | en | India (en-IN) |
| Hindi | hi | India (hi-IN) |
| Bengali | bn | India (bn-IN) |
| Tamil | ta | India (ta-IN) |
| Telugu | te | India (te-IN) |
| Malayalam | ml | India (ml-IN) |
| Kannada | kn | India (kn-IN) |
| Marathi | mr | India (mr-IN) |
| Gujarati | gu | India (gu-IN) |

**Usage**:
```python
# English response
await service.convert_response_to_speech(call_id, "Hello", language='en')

# Hindi response
await service.convert_response_to_speech(call_id, "नमस्ते", language='hi')

# Bengali response
await service.convert_response_to_speech(call_id, "নমস্কার", language='bn')
```

---

## Performance

### Latency
- Sarvam API: 100-500ms (depends on text length)
- End-to-end: < 1 second per response
- Network: Included in Sarvam time

### Throughput
- Single processor: ~3 concurrent requests
- Batch processor: ~10 concurrent (with max_concurrent=3)
- Scale with multiple instances: Linear

### Audio Quality
- Sample rate: 16000 Hz (telephony standard)
- Channels: Mono (1)
- Bit depth: 16 bits
- Format: WAV

### Resource Usage
- Per-call buffer: ~65KB
- Per-call session: ~5KB
- Per 100 calls: ~7MB total

---

## Error Handling

```python
# Non-blocking error handling
try:
    result = await service.convert_response_to_speech(call_id, text)
except Exception as e:
    # Log error but continue call
    logger.error(f"TTS error: {e}")
    # Fallback: Use pre-recorded audio or repeat request
```

---

## Monitoring & Statistics

```python
# Get system stats
stats = service.get_system_stats()

print(f"Active calls: {stats['active_calls']}")
print(f"Total sessions: {stats['stats']['total_sessions']}")

# Get per-call stats
call_stats = service.get_call_stats(call_id)
print(f"Total audio: {call_stats['stats']['total_audio_bytes']} bytes")
print(f"Total duration: {call_stats['stats']['total_audio_duration_ms']}ms")
print(f"Avg processing: {call_stats['stats']['avg_processing_time_ms']}ms")
```

---

## Testing

```python
# Simple test
import asyncio
from src.tts import get_tts_service

async def test():
    service = get_tts_service()
    await service.initialize()
    
    # Start session
    service.start_call_response('test-call', 'en')
    
    # Synthesize
    result = await service.convert_response_to_speech(
        'test-call',
        "Hello, this is a test"
    )
    
    if result['success']:
        print(f"✅ Audio: {result['audio_size_bytes']} bytes, {result['duration_ms']:.0f}ms")
    
    # End
    service.end_call_response('test-call')
    await service.close()

asyncio.run(test())
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No TTS service" | Call `init_tts_service()` in app startup |
| API errors | Check SARVAM_API_KEY in .env |
| Slow response | Sarvam API latency is normal (100-500ms) |
| Wrong language | Specify language in `start_call_response()` |
| Wrong voice | Check voice name and language compatibility |
| Audio quality | Verify sample_rate is 16000, bit_depth is 16 |

---

## Future Enhancements

- [ ] Real-time partial audio streaming
- [ ] Speaker emotion/style selection
- [ ] SSML markup support
- [ ] Speech rate control per word
- [ ] Audio caching for repeated phrases
- [ ] Multi-speaker support
- [ ] Background music/ambience
- [ ] Audio quality profiles

---

**Version**: 1.0  
**Status**: ✅ Production Ready  
**Last Updated**: 2024-12-06
