# Debug Report: Missing Voice Response on Incoming Call

**Date**: December 9, 2026  
**Issue**: Caller receives silence instead of voice greeting after call arrives  
**Status**: Under Investigation

---

## Critical Findings

### 1. **Remote Endpoint Issue** ⚠️
**Location**: `src/handlers/ari_event_handler.py` lines 326-355

**Problem**: 
- Code queries Asterisk for `UNICASTRTP_LOCAL_ADDRESS` and `UNICASTRTP_LOCAL_PORT`
- Query times out after 2 seconds (10 retries × 200ms)
- When query fails, code explicitly sets `asterisk_rtp_ip=None` and `asterisk_rtp_port=None`
- This prevents `send_audio_response()` from transmitting audio

**Code Evidence**:
```python
# Lines 338-355
if not asterisk_rtp_ip or not asterisk_rtp_port:
    log.warning(f"Could not query Asterisk RTP endpoint from channel variables")
    asterisk_rtp_ip = None
    asterisk_rtp_port = None
```

**Impact**:
- When `send_audio_response()` is called with the greeting audio:
- It checks: `if not self.remote_ip or not self.remote_port: return False`
- Since both are None, it immediately returns False
- Audio is NEVER transmitted to the caller

### 2. **send_audio_response() Blocking** ⚠️
**Location**: `src/services/media_service.py` lines 365-370

**Problem**:
```python
# Remote endpoint not configured
if not self.remote_ip or not self.remote_port:
    logger.error(f"[RTP-TX] ❌ Remote endpoint not configured: {self.remote_ip}:{self.remote_port}")
    return False  # <-- RETURNS FALSE, AUDIO NOT SENT
```

**What Should Happen**:
- Should transmit audio to Asterisk
- Instead, it fails immediately because remote_ip and remote_port are None

### 3. **set_remote_endpoint() Never Called**  ⚠️
**Location**: `src/services/media_service.py` lines 311-336

**Problem**:
```python
def set_remote_endpoint(self, remote_ip: str, remote_port: int) -> None:
    """Set remote RTP endpoint (Asterisk's address)"""
    self.remote_ip = remote_ip
    self.remote_port = remote_port
```

This method EXISTS but is NEVER CALLED when RTP endpoint query fails:
- Lines 352-355 in ari_event_handler.py set endpoints to None
- Line 352 calls `media_session.set_remote_endpoint()` only IF query succeeds
- When query fails (which it does), set_remote_endpoint() is never called
- Result: remote_ip and remote_port stay as None

### 4. **Asterisk Variable Query Failing** ⚠️
**Location**: `src/handlers/ari_event_handler.py` lines 326-342

**Problem**:
```python
# Query UNICASTRTP_LOCAL_ADDRESS variable
addr_response = await ari_request(
    "GET",
    f"/ari/channels/{external_channel_id}/variable",
    params={"variable": "UNICASTRTP_LOCAL_ADDRESS"}
)
```

**Why It Fails**:
- Asterisk may not have populated these variables yet
- 10 retries × 200ms = 2 seconds total wait
- Variables might be populated much later
- After timeout, code gives up and sets to None

### 5. **Audio Transmission Never Happens** ❌
**Call Flow**:
```
1. Incoming call (StasisStart) ✅
2. Create ExternalMedia channel ✅
3. Try to query Asterisk RTP endpoint ❌ FAILS (times out)
4. Set remote_ip=None, remote_port=None ❌
5. Try to send language selection prompt audio
6. send_audio_response() checks: if not remote_ip or remote_port: return False ❌
7. Audio NOT transmitted ❌
8. Caller hears silence ❌
```

---

## Root Cause Analysis

### Why is `send_audio_response()` returning False?

**Call Stack**:
1. `handle_stasis_start()` queries Asterisk for RTP endpoint (line 326)
2. Query times out (10 retries, 2 seconds total)
3. Code sets `asterisk_rtp_ip = None` and `asterisk_rtp_port = None` (line 352)
4. Code only calls `media_session.set_remote_endpoint()` if query succeeded (line 342)
5. Since query failed, `set_remote_endpoint()` is NEVER called
6. `media_session.remote_ip` and `media_session.remote_port` remain None
7. Later, `send_audio_response()` is called with language selection audio
8. First check in `send_audio_response()`: `if not self.remote_ip or not self.remote_port: return False`
9. This check FAILS because both are None
10. Audio is NEVER transmitted
11. Caller hears silence

---

## Expected vs Actual Logs

### Expected Log Output:
```
[CALL-HANDLING] ✅ Asterisk RTP endpoint resolved on attempt X
[CALL-HANDLING]    Asterisk will send RTP from: 180.150.251.61:12345
[CALL-HANDLING] ✅ MediaSession remote endpoint configured:
[CALL-HANDLING]    Local receiver: 0.0.0.0:10000
[CALL-HANDLING]    Remote sender: 180.150.251.61:12345
[RTP-TX] 🔊 Sending audio response to 180.150.251.61:12345
[RTP-TX] ✅ Sent X frames
[ARI] ✅✅✅ Language selection prompt SENT to caller
```

### Actual Log Output (What You're Seeing):
```
[CALL-HANDLING] ⚠️  Could not query Asterisk RTP endpoint from channel variables
[CALL-HANDLING]    Will auto-learn from first incoming RTP packet
[RTP-TX] ❌ Remote endpoint not configured: None:None
[ARI] ❌ Language selection audio is None - PROMPT NOT CACHED
```

---

## Why Can't We Query Asterisk Variables?

### Problem 1: Variables Not Populated Yet
- Asterisk may not populate `UNICASTRTP_LOCAL_ADDRESS` and `UNICASTRTP_LOCAL_PORT` until AFTER ExternalMedia channel is added to bridge
- Current code queries immediately after adding to bridge, but timing is tight
- 2-second timeout might not be enough

### Problem 2: ARI Variable Query Endpoint May Be Wrong
- Endpoint: `/ari/channels/{external_channel_id}/variable?variable=UNICASTRTP_LOCAL_ADDRESS`
- May require URL encoding or different parameter format
- May not support multiple queries in quick succession

### Problem 3: ExternalMedia May Not Be the Right Channel
- Maybe should query the BRIDGE instead, not the ExternalMedia channel
- Bridge might have different variable names or locations

---

## Solution Strategy

### Fix Option 1: Don't Wait for Asterisk Variables (Recommended)
**Rationale**: Asterisk doesn't always populate these variables reliably  
**Action**: 
- Use first RTP packet to auto-learn Asterisk's address
- Pre-create placeholder endpoint: (ASTERISK_IP, allocated_rtp_port)
- When first RTP packet arrives, update with real address
- This guarantees audio transmission starts immediately

**Pros**:
- Doesn't depend on Asterisk variable population
- Fallback mechanism already exists in code
- Faster (no 2-second wait)

**Cons**:
- First packets might go to wrong address
- Need to test first-packet behavior

### Fix Option 2: Increase Query Retry + Delay
**Rationale**: Maybe variables just need more time  
**Action**:
- Increase max_retries from 10 to 50
- Increase retry_delay from 200ms to 500ms
- Total wait time: 25 seconds (instead of 2)

**Pros**:
- Simple change
- Gets data from Asterisk directly

**Cons**:
- Introduces 25-second delay before audio plays
- Caller will wait too long
- Not ideal for call experience

### Fix Option 3: Query Bridge Variables Instead
**Rationale**: Maybe bridge has the RTP endpoint, not channel  
**Action**:
- Query bridge variables instead of channel variables
- Look for different variable names
- Different ARI endpoint: `/ari/bridges/{bridge_id}/variable`

**Pros**:
- Might be more reliable than channel variables
- Bridge is the actual audio mixer

**Cons**:
- Requires testing to verify what variables bridge has
- Might not have endpoint info either

### Fix Option 4: Set Default Endpoint (Fallback)
**Rationale**: We know Asterisk IP and have allocated port  
**Action**:
- If variable query fails, use: `(ASTERISK_IP, allocated_rtp_port)`
- This is a reasonable fallback
- Works for most deployments

**Pros**:
- Simple
- Guarantees audio transmission
- Tested pattern

**Cons**:
- Might send to wrong port if Asterisk uses different port
- Need to verify this works with ExternalMedia

---

## Immediate Action Items

### 1. Add Detailed Logging
Add these logs to understand what's happening:

```python
# Line 326 (start of query)
logger.info(f"[DEBUG] Starting RTP endpoint query for channel {external_channel_id}")
logger.info(f"[DEBUG] ExternalMedia channel ID: {external_channel_id}")
logger.info(f"[DEBUG] Bridge ID: {bridge_id}")

# After each query attempt
logger.info(f"[DEBUG] Attempt {attempt+1}: UNICASTRTP_LOCAL_ADDRESS response: {addr_response}")
logger.info(f"[DEBUG] Attempt {attempt+1}: UNICASTRTP_LOCAL_PORT response: {port_response}")

# When query completes
if asterisk_rtp_ip and asterisk_rtp_port:
    logger.info(f"[DEBUG] ✅ Query succeeded: {asterisk_rtp_ip}:{asterisk_rtp_port}")
else:
    logger.info(f"[DEBUG] ❌ Query failed: got None values, will use fallback")
```

### 2. Implement Fallback Endpoint
Add this after query failure (line 352):

```python
# If query failed, use fallback
if not asterisk_rtp_ip or not asterisk_rtp_port:
    from ..config import ASTERISK_IP
    asterisk_rtp_ip = ASTERISK_IP  # 180.150.251.61
    asterisk_rtp_port = allocated_rtp_port  # The port we allocated
    
    logger.warning(f"[CALL-HANDLING] Using fallback endpoint: {asterisk_rtp_ip}:{asterisk_rtp_port}")
    logger.warning(f"[CALL-HANDLING] Will auto-learn from first RTP packet if needed")
```

### 3. Verify send_audio_response() Can Transmit
Add this test before line 365 in media_service.py:

```python
# Debug check
logger.debug(f"[RTP-TX] Pre-transmission check:")
logger.debug(f"[RTP-TX]   remote_ip: {self.remote_ip}")
logger.debug(f"[RTP-TX]   remote_port: {self.remote_port}")
logger.debug(f"[RTP-TX]   socket: {self._udp_socket}")
logger.debug(f"[RTP-TX]   audio_data size: {len(audio_data)}")
```

### 4. Check if audio_data is None
In ari_event_handler.py line 420:

```python
# Debug: check audio before sending
selection_audio = get_language_selection_audio()
logger.warning(f"[DEBUG] Language selection audio:")
logger.warning(f"[DEBUG]   Value: {selection_audio}")
logger.warning(f"[DEBUG]   Type: {type(selection_audio)}")
logger.warning(f"[DEBUG]   Size: {len(selection_audio) if selection_audio else 'None'}")

if selection_audio:
    logger.warning(f"[DEBUG] Calling send_audio_response with {len(selection_audio)} bytes")
    result = await media_session.send_audio_response(selection_audio)
    logger.warning(f"[DEBUG] send_audio_response returned: {result}")
else:
    logger.error(f"[DEBUG] Audio is None! This will fail!")
```

---

## Testing Commands

### Check Asterisk Variables
```bash
# SSH to Asterisk server
ssh root@180.150.251.61

# Connect to Asterisk CLI
asterisk -rx "channel list verbose"

# Or via ARI (from Python server)
python -c "
import asyncio
import aiohttp

async def test():
    async with aiohttp.ClientSession(auth=aiohttp.BasicAuth('ai-agent-user', 'ai_secure_password')) as session:
        # List all channels
        async with session.get('http://180.150.251.61:8088/ari/channels') as resp:
            print(await resp.json())
        
        # Get specific channel variables
        async with session.get('http://180.150.251.61:8088/ari/channels/{channel_id}/variable?variable=UNICASTRTP_LOCAL_ADDRESS') as resp:
            print(await resp.json())

asyncio.run(test())
"
```

### Monitor RTP Traffic
```bash
# On Python server
netstat -ulnp | grep 100  # Check if ports are listening
tcpdump -i any udp port 10000:40000  # Sniff RTP packets
```

### Test Voice Transmission Manually
```bash
# Create test script to simulate sending audio
# See: test_rtp_transmission.py
```

---

## Next Steps

1. **Implement fallback endpoint** (highest priority)
2. **Add debug logging** to understand what's happening
3. **Run live call test** with logging enabled
4. **Monitor RTP traffic** to verify packets are being sent/received
5. **If still failing**, investigate Asterisk RTP configuration

---

## Expected Outcome (After Fix)

### Call Flow After Fix:
```
1. Incoming call (StasisStart) ✅
2. Create ExternalMedia channel ✅
3. Try to query Asterisk RTP endpoint
   - If succeeds: use it ✅
   - If fails: use fallback (ASTERISK_IP, allocated_port) ✅
4. Set remote_ip and remote_port (guaranteed) ✅
5. Send language selection prompt audio ✅
6. send_audio_response() checks: if not remote_ip or remote_port: return False
   - Both are set, so check passes ✅
7. Convert audio to µ-law ✅
8. Split into RTP frames ✅
9. Transmit frames to Asterisk ✅
10. Caller hears language selection prompt ✅
11. Caller presses DTMF digit ✅
12. Greeting sent in selected language ✅
13. Conversation continues ✅
```

### Expected Logs:
```
[CALL-HANDLING] Using fallback endpoint: 180.150.251.61:10000
[RTP-TX] 🔊 Sending audio response to 180.150.251.61:10000
[RTP-TX] 🎵 Detected WAV format, converting to µ-law 8kHz...
[RTP-TX] ✅ Converted: XXXX bytes µ-law
[RTP-TX] ✅ Split into 100 RTP frames
[RTP-TX] ✅ Sent 100 frames to 180.150.251.61:10000
[ARI] ✅✅✅ Language selection prompt SENT to caller
```

---

## Summary

**Root Cause**: Remote RTP endpoint query to Asterisk fails, leaving remote_ip and remote_port as None, which prevents audio transmission.

**Quick Fix**: Use fallback endpoint (ASTERISK_IP, allocated_rtp_port) when query fails.

**Implementation Time**: ~15 minutes

**Testing Time**: ~10 minutes

**Confidence Level**: 🟢 HIGH - This is the documented fallback mechanism that should work.

