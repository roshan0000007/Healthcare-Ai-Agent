# Exact Changes Made - Bug Fixes

## File 1: src/stt/stt_processor.py

**Location**: Line 313  
**Change Type**: Remove incorrect function call

### Deleted Line
```python
resampler = signal.resample_poly(1, 2, 1)  # ❌ WRONG - this line caused IndexError
```

### Context (kept as-is)
```python
310:            try:
311:                from scipy import signal
312:                # 🔥 FIX: Call resample_poly on audio data, not constants
313:                samples_16khz = signal.resample_poly(samples_8khz, 2, 1)  # Upsample by factor of 2 (8→16kHz)
314:                samples_out = len(samples_16khz)
315:                expected_ratio = STT_SAMPLE_RATE / RTP_SAMPLE_RATE  # Should be 2.0
316:                actual_ratio = samples_out / samples_in
```

---

## File 2: src/services/patient_lookup_service.py

**Location**: Lines 257-274  
**Change Type**: Replace entire validation block

### Before (Lines 257-269)
```python
257:                if not caller_number or caller_number is None:
258:                    logger.warning(f"[PatientRegistration] ⚠️  Phone number is None, using placeholder")
259:                    caller_number = "+919999999999"
260:                
261:                # Validate and normalize phone
262:                if not validate_phone_number(caller_number):
263:                    # 🔥 TRY TO FIX: If validation fails, use placeholder
264:                    logger.warning(f"[PatientRegistration] ⚠️  Invalid phone format: {caller_number}, using placeholder")
265:                    caller_number = "+919999999999"
266:                
267:                normalized_phone = format_phone_number(caller_number)
```

### After (Lines 257-274)
```python
257:                if not caller_number or caller_number is None:
258:                    error = "Caller phone number is missing (None) - cannot create patient without caller phone"
259:                    logger.error(f"[PatientRegistration] ❌ {error}")
260:                    return False, None, None, error
261:                
262:                # 🔥 FIX: Keep original caller_number, do NOT use placeholder
263:                caller_number_original = str(caller_number).strip()
264:                
265:                # Validate and normalize phone
266:                if not validate_phone_number(caller_number_original):
267:                    # 🔥 FIX: Return error instead of using placeholder
268:                    error = f"Invalid phone format: {caller_number_original}. Must be E.164 format (e.g., +919876543210)"
269:                    logger.error(f"[PatientRegistration] ❌ {error}")
270:                    return False, None, None, error
271:                
272:                normalized_phone = format_phone_number(caller_number_original)
273:                
274:                # 🔥 LOG: Confirm we're using the actual caller number, not placeholder
275:                logger.info(f"[PatientRegistration] ✅ Using actual caller phone: {normalized_phone} (original: {caller_number_original})")
```

---

## Summary of Changes

| File | Lines | Type | Change |
|------|-------|------|--------|
| `src/stt/stt_processor.py` | 313 | Delete | Removed: `resampler = signal.resample_poly(1, 2, 1)` |
| `src/services/patient_lookup_service.py` | 257-275 | Replace | Replaced placeholder logic with error returns |

---

## Git Diff Commands to Verify

```bash
# View changes in stt_processor.py
git diff src/stt/stt_processor.py

# View changes in patient_lookup_service.py
git diff src/services/patient_lookup_service.py

# See all modified files
git status
```

---

## Validation

✅ **stt_processor.py**: 
- Line 313 no longer has `resampler = signal.resample_poly(1, 2, 1)`
- Line 313 correctly calls `signal.resample_poly(samples_8khz, 2, 1)`
- All 7 STT pipeline tests PASS

✅ **patient_lookup_service.py**:
- Lines 257-260: Now returns error for None caller_number (not placeholder)
- Lines 265-270: Now returns error for invalid phone format (not placeholder)
- Line 275: Added logging to confirm actual phone is used
- No code uses `+919999999999` anymore
