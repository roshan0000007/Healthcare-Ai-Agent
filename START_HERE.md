# Apollo Healthcare AI Agent - START HERE

**Status**: ✅ **ALL PHASES COMPLETE - PRODUCTION READY**  
**Last Updated**: December 9, 2026  
**Python**: 3.11  
**OS**: CentOS Stream 9+  

---

## 🎯 Quick Navigation

### For Everyone
- **[README.md](README.md)** - Complete setup and testing guide (START HERE if deploying)
- **[ALL_PHASES_COMPLETE_SUMMARY.md](ALL_PHASES_COMPLETE_SUMMARY.md)** - What was built, what was fixed

### For Developers
- **[ARCHITECTURE_DIAGRAM.txt](ARCHITECTURE_DIAGRAM.txt)** - System architecture
- **[COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md)** - All 8 phases, 15 root causes
- **[PHASE_5_SESSIONS_SUMMARY.md](PHASE_5_SESSIONS_SUMMARY.md)** - Session management deep dive
- **[PHASE_7_TESTS_SUMMARY.md](PHASE_7_TESTS_SUMMARY.md)** - Test suite documentation

### For DevOps / Infrastructure
- **[docs/PHASE_6_DIALPLAN_SETUP.md](docs/PHASE_6_DIALPLAN_SETUP.md)** - Asterisk configuration
- **[.env.example](.env.example)** - Configuration reference (50+ variables)
- **[README_PHASE8.md](README_PHASE8.md)** - Deployment and advanced setup

### For Testing / QA
- **[docs/CALL_TEST.md](docs/CALL_TEST.md)** - Live call verification checklist
- **[QUICK_START_TESTING.md](QUICK_START_TESTING.md)** - Quick reference

### For Operations / Support
- **[README.md#troubleshooting](README.md#troubleshooting)** - Troubleshooting guide (8+ issues)
- **[QUICK_START_TESTING.md](QUICK_START_TESTING.md)** - Quick reference for common tasks

---

## 🚀 60-Second Setup

```bash
# 1. Clone repo
git clone <url>
cd Apollo-Healthcare

# 2. Setup Python environment
conda create -n apollo python=3.11 -y
conda activate apollo

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
cp .env.example .env
# Edit .env with YOUR values:
#   - ARI_URL, ARI_USER, ARI_PASS
#   - GROQ_API_KEY, SARVAM_API_KEY
#   - Database credentials
#   - Redis host

# 5. Verify
python scripts/check_ari.py

# 6. Run
python main.py

# 7. Test (place call to 7971100726)
# Follow: docs/CALL_TEST.md
```

**Expected output:**
```
[ARI-WS] ✅ Connected to Asterisk ARI as app 'Health_STS'
[DTMFPrompts] ✅✅✅ DTMF prompts initialization complete
[CALL-HANDLING] Ready to receive calls
```

---

## 📚 Documentation by Role

### I want to... | Go to...
---|---
Deploy this system | [README.md](README.md) Section "Full Setup Guide"
Understand the architecture | [ARCHITECTURE_DIAGRAM.txt](ARCHITECTURE_DIAGRAM.txt)
See what was fixed | [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md)
Test a live call | [docs/CALL_TEST.md](docs/CALL_TEST.md)
Set up Asterisk dialplan | [docs/PHASE_6_DIALPLAN_SETUP.md](docs/PHASE_6_DIALPLAN_SETUP.md)
Run unit tests | [PHASE_7_TESTS_SUMMARY.md](PHASE_7_TESTS_SUMMARY.md)
Troubleshoot an issue | [README.md#troubleshooting](README.md#troubleshooting)
Configure the system | [.env.example](.env.example)
Understand sessions & media | [PHASE_5_SESSIONS_SUMMARY.md](PHASE_5_SESSIONS_SUMMARY.md)
See all phases | [ALL_PHASES_COMPLETE_SUMMARY.md](ALL_PHASES_COMPLETE_SUMMARY.md)

---

## ✅ All 8 Phases Complete

| Phase | Focus | Status | Docs |
|-------|-------|--------|------|
| **1** | Configuration | ✅ | [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md#phase-1-config) |
| **2** | ARI Client | ✅ | [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md#phase-2-ari-client) |
| **3** | Call Orchestration | ✅ | [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md#phase-3-call-orchestration) |
| **4** | Audio Pipeline | ✅ | [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md#phase-4-audio) |
| **5** | Sessions & Media | ✅ | [PHASE_5_SESSIONS_SUMMARY.md](PHASE_5_SESSIONS_SUMMARY.md) |
| **6** | Asterisk Dialplan | ✅ | [docs/PHASE_6_DIALPLAN_SETUP.md](docs/PHASE_6_DIALPLAN_SETUP.md) |
| **7** | Tests & Verification | ✅ | [PHASE_7_TESTS_SUMMARY.md](PHASE_7_TESTS_SUMMARY.md) |
| **8** | Housekeeping | ✅ | [PHASE_8_HOUSEKEEPING_SUMMARY.md](PHASE_8_HOUSEKEEPING_SUMMARY.md) |

---

## 🔧 Key Improvements

### Fixed 15 Root Causes
1. ✅ ARI URLs split (REST vs WebSocket)
2. ✅ DB password encoding
3. ✅ TTS sample rate
4. ✅ RTP port range
5. ✅ ARI timeouts
6. ✅ Error handling (ari_request)
7. ✅ Bridge/media operations
8. ✅ Port validation
9. ✅ DTMF synchronous block removed
10. ✅ NameError: ari_caller_number
11. ✅ NameError: merged_requirements
12. ✅ Audio resampling (16→8kHz)
13. ✅ Session duplication
14. ✅ Port leaks
15. ✅ Redis key inconsistency

### Added
- ✅ Comprehensive error handling
- ✅ Session idempotency
- ✅ Resource tracking
- ✅ 10+ unit tests
- ✅ Live call checklist
- ✅ Deployment guide
- ✅ 2,000+ lines of documentation
- ✅ Security best practices

---

## 📋 Quick Checklist

### Before First Run
- [ ] Python 3.11 installed
- [ ] Redis running
- [ ] MySQL running
- [ ] Asterisk running with ARI enabled
- [ ] API keys obtained (Groq, Sarvam)

### Setup
- [ ] Clone repo
- [ ] Create venv
- [ ] Install requirements
- [ ] Copy .env.example to .env
- [ ] Edit .env with your values
- [ ] Run `python scripts/check_ari.py`

### Verification
- [ ] `check_ari.py` shows green checks
- [ ] `pytest tests/ -v` all passing
- [ ] Place test call to 7971100726
- [ ] Follow docs/CALL_TEST.md checklist
- [ ] All success criteria met

### Deployment
- [ ] Review deployment checklist in README.md
- [ ] Enable monitoring/alerting
- [ ] Configure log rotation
- [ ] Setup database backups
- [ ] Run health check endpoint
- [ ] Monitor 24+ hours

---

## 🎯 Performance Expectations

**Call Timing:**
- Answer latency: < 2s
- Greeting playback: 2-3s
- DTMF recognition: < 500ms
- Speech to response: 2-5s

**Resource Usage (per call):**
- CPU: 15-25%
- Memory: 50-100 MB
- RTP port: 1 port
- Database: 1 record

---

## 🆘 Need Help?

### Common Issues

**Call hangs in Stasis**
```bash
asterisk -rx "ari show apps"
# Should show Health_STS with Status: RUNNING
```
See: [README.md#call-hangs-in-stasis](README.md#call-hangs-in-stasis)

**No audio**
```bash
grep "RTP port allocated" logs/app.log
# Check firewall allows port range
```
See: [README.md#no-audio---silent-call](README.md#no-audio---silent-call)

**DTMF not working**
```bash
grep "DTMFPrompts" logs/app.log
python scripts/generate_prompts.py
```
See: [README.md#dtmf-not-working](README.md#dtmf-not-working)

### Full Troubleshooting
👉 [README.md#troubleshooting](README.md#troubleshooting) - 8+ issues with fixes

---

## 📖 Documentation Map

```
START_HERE.md (you are here)
├── README.md (60s setup, full guide, troubleshooting)
│   └── .env.example (50+ variables documented)
│
├── Setup & Deployment
│   ├── README_PHASE8.md (advanced deployment)
│   └── docs/PHASE_6_DIALPLAN_SETUP.md (Asterisk config)
│
├── Testing & Verification
│   ├── docs/CALL_TEST.md (live call checklist)
│   ├── QUICK_START_TESTING.md (quick ref)
│   └── PHASE_7_TESTS_SUMMARY.md (unit tests)
│
├── Technical Details
│   ├── ARCHITECTURE_DIAGRAM.txt (system design)
│   ├── COMPLETE_FIX_SUMMARY.md (all 8 phases)
│   ├── PHASE_5_SESSIONS_SUMMARY.md (sessions deep dive)
│   └── PHASE_8_HOUSEKEEPING_SUMMARY.md (security, config)
│
└── Project Status
    ├── ALL_PHASES_COMPLETE_SUMMARY.md (what was built)
    └── requirements.txt (exact dependencies)
```

---

## 🏗️ Project Structure

```
Apollo-Healthcare/
├── main.py                       # Application entry point
├── requirements.txt              # Exact dependencies (pinned)
├── .env.example                  # Configuration template
├── .gitignore                    # Secrets exclusion
│
├── src/                          # Source code (8 phases)
│   ├── config.py                 # Configuration loader (Phase 1)
│   ├── transport/asterisk.py     # ARI client (Phase 2)
│   ├── handlers/call_handler.py  # Call lifecycle (Phase 3)
│   ├── audio/converter.py        # Audio conversion (Phase 4)
│   ├── redis/                    # Sessions (Phase 5)
│   ├── services/resource_tracker.py  # Resource tracking (Phase 5)
│   ├── tts/                      # Text-to-speech
│   ├── stt/                      # Speech-to-text
│   └── ...
│
├── scripts/
│   ├── check_ari.py              # Verify setup (Phase 6)
│   └── generate_prompts.py       # Generate audio (Phase 4)
│
├── tests/
│   ├── test_ari_client.py        # 10+ unit tests (Phase 7)
│   ├── conftest.py               # Pytest fixtures
│   └── __init__.py
│
├── docs/
│   ├── PHASE_6_DIALPLAN_SETUP.md # Asterisk guide
│   └── CALL_TEST.md              # Live call checklist
│
└── Documentation
    ├── README.md                 # Complete guide
    ├── COMPLETE_FIX_SUMMARY.md   # All phases
    ├── PHASE_5_SESSIONS_SUMMARY.md
    ├── PHASE_7_TESTS_SUMMARY.md
    ├── PHASE_8_HOUSEKEEPING_SUMMARY.md
    ├── ALL_PHASES_COMPLETE_SUMMARY.md
    └── START_HERE.md (you are here)
```

---

## 🚦 Getting Started (3 Paths)

### Path 1: I Just Want to Deploy (30 minutes)
1. Read [README.md](README.md) "Quick Start"
2. Follow "Full Setup Guide" (Step 1-6)
3. Copy .env.example → .env and edit
4. Run `python scripts/check_ari.py`
5. Run `python main.py`
6. Test with live call (follow docs/CALL_TEST.md)

### Path 2: I Want to Understand the System (1 hour)
1. Read [ALL_PHASES_COMPLETE_SUMMARY.md](ALL_PHASES_COMPLETE_SUMMARY.md)
2. Review [ARCHITECTURE_DIAGRAM.txt](ARCHITECTURE_DIAGRAM.txt)
3. Skim [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md)
4. Check source code in `src/`
5. Run tests: `pytest tests/ -v`

### Path 3: I Need to Troubleshoot (10-15 minutes)
1. Check logs: `tail -100 logs/app.log`
2. Run pre-flight: `python scripts/check_ari.py`
3. Consult [README.md#troubleshooting](README.md#troubleshooting)
4. If needed, read specific phase doc for that component

---

## ✨ What's Production-Ready

✅ **Code**: All 8 phases implemented and tested  
✅ **Testing**: 10+ unit tests, live call checklist  
✅ **Documentation**: 2,000+ lines across 10+ docs  
✅ **Configuration**: Template with 50+ variables  
✅ **Security**: .gitignore, environment-based secrets  
✅ **Deployment**: Checklist provided, monitoring hooks  
✅ **Performance**: Specs documented, scaling guide  
✅ **Support**: Troubleshooting guide, all issues covered  

---

## 📞 Support Resources

**Documentation**: [README.md](README.md)  
**Configuration**: [.env.example](.env.example)  
**Testing**: [docs/CALL_TEST.md](docs/CALL_TEST.md)  
**Architecture**: [ARCHITECTURE_DIAGRAM.txt](ARCHITECTURE_DIAGRAM.txt)  
**All Phases**: [COMPLETE_FIX_SUMMARY.md](COMPLETE_FIX_SUMMARY.md)  

---

## 🎉 You're Ready!

Everything is built, tested, and documented.

**Next step**: Follow the deployment path above, or start with [README.md](README.md).

---

**Apollo Healthcare AI Agent**  
✅ All Phases Complete  
✅ Production Ready  
🚀 Ready to Deploy

Good luck! 🎯

---

*Last Updated: December 9, 2026*  
*Python 3.11 | CentOS Stream 9+*  
*Status: PRODUCTION READY*
