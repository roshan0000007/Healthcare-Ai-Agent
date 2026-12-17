# Next Steps - Booking Flow Fix Completion

## Status: 2/5 Fixes Implemented, 3/5 Ready for Application

---

## Immediate Actions Required

### 1. Apply Fix #3 - Database Query (5 minutes)

**File:** `src/services/booking_context_manager.py`

**Lines to modify:** ~590-610

**Current code (FIND):**
```python
popular_tests = db.session.query(Test).filter_by(
    tenant_id=booking_manager.state.tenant_id
).limit(3).all()
```

**New code (REPLACE WITH):**
```python
popular_tests = db.session.query(Test).filter(
    Test.tenant_id == booking_manager.state.tenant_id,
    Test.active == True
).order_by(Test.name_en.asc()).limit(4).all()
```

**Current code (FIND):**
```python
popular_packages = db.session.query(Package).filter_by(
    tenant_id=booking_manager.state.tenant_id
).limit(2).all()
```

**New code (REPLACE WITH):**
```python
popular_packages = db.session.query(Package).filter(
    Package.tenant_id == booking_manager.state.tenant_id,
    Package.active == True
).order_by(Package.name.asc()).limit(3).all()
```

**Current code (FIND):**
```python
services = ['Blood Test', 'CT Scan', 'Ultrasound', 'Senior Care Package']
```

**New code (REPLACE WITH):**
```python
services = ['Blood Sugar (BS)', 'Complete Blood Count (CBC)', 'Thyroid Profile (TSH)', 'Lipid Profile']
```

---

### 2. Add Test Aliases (10 minutes) 

**Option A: Run SQL directly**

```sql
-- Connect to database
USE apollo_healthcare;

-- Add aliases for "Blood Test" to map to popular tests
INSERT INTO test_aliases (test_id, alias, lang) VALUES
  ((SELECT id FROM tests WHERE code='BS' LIMIT 1), 'blood test', 'en'),
  ((SELECT id FROM tests WHERE code='BS' LIMIT 1), 'blood tests', 'en'),
  ((SELECT id FROM tests WHERE code='BS' LIMIT 1), 'blood check', 'en'),
  ((SELECT id FROM tests WHERE code='BS' LIMIT 1), 'routine blood', 'en'),
  ((SELECT id FROM tests WHERE code='CBC' LIMIT 1), 'blood count', 'en'),
  ((SELECT id FROM tests WHERE code='CBC' LIMIT 1), 'cbc test', 'en');

-- Verify
SELECT COUNT(*) FROM test_aliases WHERE alias LIKE 'blood%';
-- Should return: 6
```

**Option B: Update seed_data.py and re-run**

In `seed_data.py`, find the Blood Sugar test definition and add aliases:

```python
{
    'code': 'BS',
    'name_en': 'Blood Sugar',
    'name_hi': 'रक्त शर्करा',
    'name_bn': 'রক্ত শর্করা',
    'price': 500,
    'fasting_required': True,
    'fasting_hours': 8,
    'aliases': [
        ('blood sugar', 'en'),
        ('BS', 'en'),
        ('glucose', 'en'),
        ('blood test', 'en'),           # ← NEW
        ('blood tests', 'en'),          # ← NEW
        ('blood check', 'en'),          # ← NEW
        ('शुगर', 'hi'),
        ('रक्त शर्करा', 'hi'),
        ('blood', 'en'),                # ← NEW (generic fallback)
    ],
    'tat_hours': 24,
    'home_ok': True,
},
```

Then run: `python seed_data.py`

---

### 3. Test the Fix (15 minutes)

**Manual Test:**
```
1. Call the system: Call voice AI number
2. When asked which service, say: "Blood Test"
3. Expected behavior:
   ✓ System suggests services immediately (not repeating same question 3 times)
   ✓ Suggestions include: "Blood Sugar (BS)", "Complete Blood Count (CBC)", "Thyroid Profile (TSH)", etc.
   ✓ Can respond with: "1st", "CBC", "Blood Sugar", "first option", etc.
   ✓ Booking continues smoothly to patient name collection
4. Check logs: Should see "SUGGESTIONS:" entry, not "Question repeated 3 times"
```

**Verification via Logs:**
```bash
# Good logs (after fix):
2026-12-17 13:35:18,478 - [ReceptionistFlow] 💡 Service not recognized - providing service suggestions
2026-12-17 13:35:18,479 - [ReceptionistFlow] ✅ Found 5 service suggestions from Vector DB
2026-12-17 13:35:18,480 - [ReceptionistFlow] ❓ SUGGESTIONS: We offer several services including Blood Sugar (BS), Complete Blood Count (CBC)...

# Bad logs (before fix):
2026-12-17 13:35:18,595 - [ReceptionistFlow] ⚠️  Same question asked 3 times
2026-12-17 13:35:18,595 - [ReceptionistFlow] ❌ Question repeated 3 times! Skipping repetition
```

---

## Validation Checklist

After applying all fixes, test:

- [ ] "Blood Test" query doesn't repeat 3 times
- [ ] Service suggestions appear
- [ ] Suggestions include popular tests with codes (BS, CBC, TSH)
- [ ] Caller can select by number ("1st", "first", "second")
- [ ] Caller can select by name ("Blood Sugar", "CBC")
- [ ] Booking continues smoothly
- [ ] Works in Hindi and Bengali too
- [ ] Database fallback works if Vector DB is empty
- [ ] Hardcoded fallback works if database is empty
- [ ] No human escalation for generic "Blood Test" queries

---

## Key Files Modified

✅ **Already Modified:**
- `src/voice/receptionist_flow.py` - Suggestion handling with fallback

📝 **Need to Modify:**
- `src/services/booking_context_manager.py` - Database query improvement
- `seed_data.py` or database directly - Add test aliases

---

## Troubleshooting

**Issue: "Blood Test" still repeats 3 times**
```
Cause: receptionist_flow.py changes not loaded (server not restarted)
Fix: Restart Python application / uvicorn / gunicorn
```

**Issue: Suggestions say "Let me connect you with our team"**
```
Cause: Vector DB returning empty AND database suggestions failing
Fix: Check database connection, verify tests exist in database
Solution: Apply Fix #3 (database query) first
```

**Issue: Suggestions don't include any tests**
```
Cause: No tests in database OR database error
Fix: Run seed_data.py to populate database
Verify: SELECT COUNT(*) FROM tests; # Should be >0
```

**Issue: "Blood Test" matches wrong test**
```
Cause: Alias mapping incorrect
Fix: Check test_aliases table
Verify: SELECT * FROM test_aliases WHERE alias='blood test';
        Should match test code 'BS' (Blood Sugar), not others
```

---

## Performance Notes

- **Vector DB search:** 200-400ms (async, doesn't block caller)
- **Database fallback:** 50-100ms (simple query)
- **Suggestion generation:** 100-200ms (string formatting)
- **Total:** <1 second (acceptable, hidden during synthesis)

---

## Rollback Instructions

If critical issue occurs:

1. **Quick Revert:**
   ```bash
   git checkout HEAD -- src/voice/receptionist_flow.py
   git checkout HEAD -- src/services/booking_context_manager.py
   systemctl restart apollo-healthcare  # or your service
   ```

2. **Partial Revert (keep database improvements):**
   ```bash
   git checkout HEAD -- src/voice/receptionist_flow.py
   # Keep booking_context_manager.py changes (they're safe)
   ```

3. **Full Investigation:**
   - Check logs: `tail -f /var/log/apollo/app.log`
   - Search for errors: `grep -i error /var/log/apollo/app.log`
   - Check Redis: `redis-cli ping` (should return PONG)
   - Check database: `mysql -u [user] -p[pass] apollo_healthcare -e "SELECT COUNT(*) FROM tests;"`

---

## Success Indicators

✅ Fix is working when:

1. Logs show "SUGGESTIONS:" entry instead of "Question repeated 3 times"
2. Caller hears list of services (via TTS)
3. Booking progresses after service selection
4. No unnecessary human escalation
5. All test cases pass (see Validation Checklist above)

---

## Questions Before Proceeding

1. **Should we keep "blood test" alias permanent or dynamic?**
   - Recommend: Permanent (easier to manage, faster)

2. **What if Vector DB still doesn't work?**
   - That's OK! Database fallback handles it
   - Add logging to investigate Vector DB separately

3. **Should we add "blood" generic alias to ALL tests?**
   - No! That causes matching ambiguity
   - Suggestions solve this better

4. **Are there performance risks?**
   - No! All operations are fast (<1s total)
   - Suggestions are generated async during TTS synthesis

5. **What about other generic queries like "health checkup"?**
   - Same fix applies! This architecture handles all generic terms
   - Consider adding more broad aliases in future

---

## Timeline

- **Now:** Apply Fix #3 (5 min)
- **Next:** Add test aliases via SQL or seed_data (10 min)
- **Then:** Manual testing (15 min)
- **Finally:** Monitor logs for 24 hours
- **Total:** ~30 minutes for complete fix

---

## Contact & Support

If issues arise:

1. Check logs first (see troubleshooting section)
2. Verify database connection
3. Run seed_data.py to repopulate
4. Restart application
5. Test again

For questions about implementation: See `BOOKING_FLOW_ANALYSIS.md` for detailed technical background.

