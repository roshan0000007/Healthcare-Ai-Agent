#!/usr/bin/env python3
"""
Test Event Dispatch - Verify ARI event handler registration and dispatch works

STEP 7: Verify the event path end-to-end without needing a live call

Tests:
1. Handler registration - verify all 3 handlers exist after register_default_handlers()
2. Event dispatch - verify event is dispatched to handler within 1 second
3. Missing handler - verify WARNING logged when no handler for event type
4. Handler exception - verify ERROR with traceback logged when handler raises
"""

import sys
import asyncio
import logging
from unittest.mock import AsyncMock, patch, MagicMock
from pathlib import Path

# Configure logging to capture test output
logging.basicConfig(
    level=logging.DEBUG,
    format='%(levelname)-8s %(name)-30s %(message)s'
)
log = logging.getLogger(__name__)

# Add parent directories to path so we can import src
repo_root = Path(__file__).parent.parent
sys.path.insert(0, str(repo_root))

def test_1_handler_registration():
    """Test 1: Verify all 3 handlers are registered after register_default_handlers()"""
    log.info("=" * 80)
    log.info("TEST 1: Handler Registration")
    log.info("=" * 80)
    
    try:
        # Import and check _event_handlers before registration
        from src.transport.asterisk import _event_handlers, register_default_handlers
        
        # Clear any existing handlers
        _event_handlers.clear()
        log.info(f"Cleared existing handlers, count: {len(_event_handlers)}")
        
        # Run registration (this is async, so we need an event loop)
        async def run_registration():
            await register_default_handlers()
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_registration())
        loop.close()
        
        # Verify all 3 are registered
        required_types = ["StasisStart", "StasisEnd", "ChannelDtmfReceived"]
        registered = list(_event_handlers.keys())
        sorted_registered = sorted(registered)
        
        log.info(f"Registered handlers: {sorted_registered}")
        
        missing = [t for t in required_types if t not in _event_handlers]
        if missing:
            log.error(f"❌ TEST 1 FAILED: Missing handlers: {missing}")
            return False
        
        if len(_event_handlers) != 3:
            log.error(f"❌ TEST 1 FAILED: Expected 3 handlers, got {len(_event_handlers)}")
            return False
        
        log.info(f"✅ TEST 1 PASSED: All 3 handlers registered")
        return True
        
    except Exception as e:
        log.error(f"❌ TEST 1 FAILED with exception: {e}", exc_info=True)
        return False


def test_2_event_dispatch():
    """Test 2: Verify event is dispatched to handler within 1 second"""
    log.info("\n" + "=" * 80)
    log.info("TEST 2: Event Dispatch")
    log.info("=" * 80)
    
    try:
        from src.transport.asterisk import _dispatch_event, _event_handlers, register_event_handler
        
        # Clear handlers
        _event_handlers.clear()
        
        # Create a mock handler that records the call
        call_record = {"called": False, "event": None}
        
        async def mock_handler(event):
            call_record["called"] = True
            call_record["event"] = event
            return True
        
        # Register the mock handler
        register_event_handler("TestEvent", mock_handler)
        log.info(f"Registered test handler")
        
        # Create a test event
        test_event = {
            "type": "TestEvent",
            "channel": {
                "id": "test-1",
                "caller": {"number": "5551234567"}
            }
        }
        
        # Dispatch the event
        async def run_dispatch():
            await _dispatch_event(test_event)
            # Give the task a moment to execute
            await asyncio.sleep(0.5)
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_dispatch())
        loop.close()
        
        # Verify the handler was called
        if not call_record["called"]:
            log.error(f"❌ TEST 2 FAILED: Handler was not called")
            return False
        
        if call_record["event"] != test_event:
            log.error(f"❌ TEST 2 FAILED: Event data mismatch")
            return False
        
        log.info(f"✅ TEST 2 PASSED: Event dispatched to handler")
        return True
        
    except Exception as e:
        log.error(f"❌ TEST 2 FAILED with exception: {e}", exc_info=True)
        return False


def test_3_missing_handler():
    """Test 3: Verify WARNING logged when no handler for event type"""
    log.info("\n" + "=" * 80)
    log.info("TEST 3: Missing Handler Logging")
    log.info("=" * 80)
    
    try:
        from src.transport.asterisk import _dispatch_event, _event_handlers
        
        # Clear handlers
        _event_handlers.clear()
        
        # Create a test event with no registered handler
        test_event = {
            "type": "UnregisteredEventType",
            "channel": {"id": "test-1"}
        }
        
        # Capture logs
        import io
        log_capture = io.StringIO()
        handler = logging.StreamHandler(log_capture)
        handler.setLevel(logging.WARNING)
        logging.getLogger("src.transport.asterisk").addHandler(handler)
        
        # Dispatch the event
        async def run_dispatch():
            await _dispatch_event(test_event)
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_dispatch())
        loop.close()
        
        # Check if WARNING was logged
        log_output = log_capture.getvalue()
        logging.getLogger("src.transport.asterisk").removeHandler(handler)
        
        if "No handler for UnregisteredEventType" not in log_output:
            log.warning(f"Log output: {log_output}")
            log.error(f"❌ TEST 3 FAILED: Expected WARNING not found in logs")
            return False
        
        log.info(f"✅ TEST 3 PASSED: WARNING logged for missing handler")
        return True
        
    except Exception as e:
        log.error(f"❌ TEST 3 FAILED with exception: {e}", exc_info=True)
        return False


def test_4_handler_exception():
    """Test 4: Verify ERROR with traceback logged when handler raises"""
    log.info("\n" + "=" * 80)
    log.info("TEST 4: Handler Exception Logging")
    log.info("=" * 80)
    
    try:
        from src.transport.asterisk import _dispatch_event, _event_handlers, register_event_handler
        
        # Clear handlers
        _event_handlers.clear()
        
        # Create a mock handler that raises
        async def failing_handler(event):
            raise ValueError("Test exception from handler")
        
        # Register the failing handler
        register_event_handler("FailingEvent", failing_handler)
        log.info(f"Registered failing handler")
        
        # Create a test event
        test_event = {
            "type": "FailingEvent",
            "channel": {"id": "test-1"}
        }
        
        # Capture logs
        import io
        log_capture = io.StringIO()
        handler = logging.StreamHandler(log_capture)
        handler.setLevel(logging.ERROR)
        logging.getLogger("src.transport.asterisk").addHandler(handler)
        
        # Dispatch the event
        async def run_dispatch():
            await _dispatch_event(test_event)
            # Give the task time to execute and call the done callback
            await asyncio.sleep(0.5)
        
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(run_dispatch())
        loop.close()
        
        # Check if ERROR was logged
        log_output = log_capture.getvalue()
        logging.getLogger("src.transport.asterisk").removeHandler(handler)
        
        if "EXCEPTION in FailingEvent handler" not in log_output:
            log.warning(f"Log output: {log_output}")
            log.error(f"❌ TEST 4 FAILED: Expected ERROR with exception not found in logs")
            return False
        
        log.info(f"✅ TEST 4 PASSED: ERROR logged for handler exception")
        return True
        
    except Exception as e:
        log.error(f"❌ TEST 4 FAILED with exception: {e}", exc_info=True)
        return False


def main():
    """Run all tests"""
    log.info("\n" + "=" * 80)
    log.info("TESTING ARI EVENT DISPATCH PIPELINE")
    log.info("=" * 80)
    
    results = []
    
    # Run tests
    results.append(("Handler Registration", test_1_handler_registration()))
    results.append(("Event Dispatch", test_2_event_dispatch()))
    results.append(("Missing Handler Logging", test_3_missing_handler()))
    results.append(("Handler Exception Logging", test_4_handler_exception()))
    
    # Print summary
    log.info("\n" + "=" * 80)
    log.info("TEST SUMMARY")
    log.info("=" * 80)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        log.info(f"{status}: {test_name}")
    
    log.info(f"\nTotal: {passed}/{total} passed")
    log.info("=" * 80)
    
    # Exit with appropriate code
    if passed == total:
        log.info("\n✅ ALL TESTS PASSED")
        return 0
    else:
        log.error(f"\n❌ {total - passed} TEST(S) FAILED")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
