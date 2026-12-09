#!/usr/bin/env python3
"""
PHASE 7: Check ARI connectivity and Health_STS app registration

This script verifies that:
1. Asterisk ARI REST API is reachable
2. Health_STS Stasis app is registered and listening
3. Authentication credentials work
"""

import os
import sys
import asyncio
import aiohttp
import logging
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)


async def check_ari_connection():
    """
    Verify ARI REST endpoint is reachable and authenticated
    """
    from src.config import ARI_URL, ARI_USER, ARI_PASS
    
    if not ARI_USER or not ARI_PASS:
        log.error("❌ ARI_USER or ARI_PASS not set in .env")
        return False
    
    log.info(f"[CHECK] Testing ARI connection to {ARI_URL}")
    
    try:
        auth = aiohttp.BasicAuth(ARI_USER, ARI_PASS)
        
        async with aiohttp.ClientSession() as session:
            # Test endpoint: GET /ari/asterisk/info
            async with session.get(
                f"{ARI_URL}/ari/asterisk/info",
                auth=auth,
                timeout=aiohttp.ClientTimeout(total=5)
            ) as resp:
                if resp.status == 200:
                    info = await resp.json()
                    log.info(f"✅ ARI authenticated successfully")
                    log.info(f"   Asterisk version: {info.get('system', {}).get('version', 'unknown')}")
                    return True
                else:
                    body = await resp.text()
                    log.error(f"❌ ARI returned HTTP {resp.status}: {body}")
                    return False
    
    except asyncio.TimeoutError:
        log.error(f"❌ ARI connection timeout (is Asterisk running?)")
        return False
    except Exception as e:
        log.error(f"❌ ARI connection failed: {e}")
        return False


async def check_stasis_app():
    """
    Verify Health_STS Stasis app is registered and listening
    """
    from src.config import ARI_URL, ARI_USER, ARI_PASS, STASIS_APP
    
    log.info(f"[CHECK] Checking for Stasis app: {STASIS_APP}")
    
    try:
        auth = aiohttp.BasicAuth(ARI_USER, ARI_PASS)
        
        async with aiohttp.ClientSession() as session:
            # Get all applications: GET /ari/applications
            async with session.get(
                f"{ARI_URL}/ari/applications",
                auth=auth,
                timeout=aiohttp.ClientTimeout(total=5)
            ) as resp:
                if resp.status != 200:
                    body = await resp.text()
                    log.error(f"❌ Failed to list apps: HTTP {resp.status} - {body}")
                    return False
                
                apps = await resp.json()
                
                # Look for Health_STS
                app_names = [app.get('name') for app in apps]
                
                if STASIS_APP in app_names:
                    # Find the app details
                    for app in apps:
                        if app.get('name') == STASIS_APP:
                            log.info(f"✅ Stasis app '{STASIS_APP}' is registered and listening")
                            log.info(f"   Subscriptions: {app.get('channel_ids', [])}")
                            return True
                else:
                    log.error(f"❌ Stasis app '{STASIS_APP}' NOT found")
                    log.error(f"   Available apps: {app_names if app_names else 'NONE'}")
                    log.error(f"   Make sure main.py is running with the Python ARI handler")
                    return False
    
    except asyncio.TimeoutError:
        log.error(f"❌ ARI request timeout")
        return False
    except Exception as e:
        log.error(f"❌ Failed to check Stasis app: {e}")
        return False


async def check_dialplan():
    """
    Verify 7971100726 is routed to Health_STS in dialplan
    (This is informational only - requires CLI access)
    """
    log.info(f"[CHECK] Dialplan verification (requires SSH to Asterisk server)")
    log.info(f"   Run on Asterisk server:")
    log.info(f"   asterisk -rx \"dialplan show teststs-ai | grep 797\"")
    log.info(f"   Should show: 7971100726 → Stasis(Health_STS,7971100726)")
    return None  # Informational only


async def main():
    """Run all checks"""
    log.info("=" * 80)
    log.info("APOLLO HEALTHCARE - ARI CONFIGURATION CHECK")
    log.info("=" * 80)
    
    results = {}
    
    # Check 1: ARI Connection
    log.info("\n[1/3] Testing ARI REST API connection...")
    results['ari_connection'] = await check_ari_connection()
    
    # Check 2: Stasis App
    log.info("\n[2/3] Checking Stasis app registration...")
    results['stasis_app'] = await check_stasis_app()
    
    # Check 3: Dialplan (informational)
    log.info("\n[3/3] Dialplan configuration (informational)...")
    await check_dialplan()
    
    # Summary
    log.info("\n" + "=" * 80)
    log.info("SUMMARY")
    log.info("=" * 80)
    
    all_ok = all(v for k, v in results.items() if v is not None)
    
    for check, result in results.items():
        if result is None:
            status = "ℹ️ "
        elif result:
            status = "✅ "
        else:
            status = "❌ "
        
        check_name = check.replace('_', ' ').title()
        log.info(f"{status} {check_name}")
    
    if all_ok:
        log.info("\n✅ All checks passed! ARI is configured correctly.")
        log.info("You can now make test calls to 7971100726.")
        return 0
    else:
        log.error("\n❌ Some checks failed. See errors above.")
        log.error("\nTroubleshooting:")
        log.error("1. Verify .env has correct ARI_USER, ARI_PASS, ASTERISK_IP")
        log.error("2. Verify Asterisk is running (asterisk -r)")
        log.error("3. Verify Python main.py is running with ARI handler")
        log.error("4. Check Asterisk logs: asterisk -rvvv")
        return 1


if __name__ == '__main__':
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        log.info("\nInterrupted")
        sys.exit(1)
    except Exception as e:
        log.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
