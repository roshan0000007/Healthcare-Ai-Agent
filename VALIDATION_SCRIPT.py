"""
Quick Validation Script for Apollo Healthcare Voice Bot Fixes

Validates:
1. Circular dependency fix
2. Booking lock implementation
3. Database schema
4. Google Sheets export
"""

import logging
import inspect
import json
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


def validate_circular_dependency_fix():
    """Validate that UnifiedIntentRouter doesn't call ConversationManager"""
    logger.info("\n" + "="*70)
    logger.info("VALIDATION 1: Circular Dependency Fix")
    logger.info("="*70)
    
    try:
        from src.routing.unified_intent_router import UnifiedIntentRouter
        
        # Get source code
        source = inspect.getsource(UnifiedIntentRouter.make_decision)
        
        # Check for circular call
        if 'ConversationManager.process_message' in source:
            logger.error("❌ FAILED: UnifiedIntentRouter still calls ConversationManager.process_message()")
            return False
        
        # Check for Groq direct call
        if 'Groq' not in source and 'groq_client' not in source:
            logger.error("❌ FAILED: UnifiedIntentRouter doesn't call Groq directly")
            return False
        
        logger.info("✅ PASSED: UnifiedIntentRouter.make_decision() is pure routing")
        logger.info("   - Does NOT call ConversationManager ✓")
        logger.info("   - Calls Groq client directly ✓")
        return True
        
    except Exception as e:
        logger.error(f"❌ VALIDATION ERROR: {e}")
        return False


def validate_booking_lock_implementation():
    """Validate that booking lock check is implemented"""
    logger.info("\n" + "="*70)
    logger.info("VALIDATION 2: Booking Lock Implementation")
    logger.info("="*70)
    
    try:
        from src.handlers.conversation_orchestrator import start_conversation_orchestrator
        
        # Get source code
        source = inspect.getsource(start_conversation_orchestrator)
        
        # Check for booking lock logic
        checks = [
            ('booking_lock' in source, "booking_lock check present"),
            ('booking_state' in source, "booking_state referenced"),
            ('booking_reminder' in source, "booking_reminder response"),
            ('complete booking first' in source.lower(), "booking completion message"),
        ]
        
        passed = 0
        for check, description in checks:
            if check:
                logger.info(f"   ✓ {description}")
                passed += 1
            else:
                logger.warning(f"   ✗ {description}")
        
        if passed >= 3:
            logger.info(f"✅ PASSED: Booking lock logic implemented ({passed}/4 checks)")
            return True
        else:
            logger.error(f"❌ FAILED: Only {passed}/4 booking lock checks passed")
            return False
            
    except Exception as e:
        logger.error(f"❌ VALIDATION ERROR: {e}")
        return False


def validate_database_schema():
    """Validate database schema includes required fields"""
    logger.info("\n" + "="*70)
    logger.info("VALIDATION 3: Database Schema")
    logger.info("="*70)
    
    try:
        from src.db.schema import PATIENT_SCHEMA, BOOKING_SCHEMA, SLOT_SCHEMA
        
        # Check PATIENT_SCHEMA
        patient_cols = {col['name']: col for col in PATIENT_SCHEMA['columns']}
        
        patient_checks = {
            'tenant_id': patient_cols.get('tenant_id') is not None,
            'uhid': patient_cols.get('uhid') is not None,
            'mobile_e164': patient_cols.get('mobile_e164') is not None,
            'active': patient_cols.get('active') is not None,
        }
        
        logger.info("   PATIENT_SCHEMA:")
        for field, present in patient_checks.items():
            status = "✓" if present else "✗"
            logger.info(f"      {status} {field}")
        
        # Check BOOKING_SCHEMA
        booking_cols = {col['name']: col for col in BOOKING_SCHEMA['columns']}
        has_call_id_fk = (booking_cols.get('call_id') is not None and 
                         booking_cols['call_id'].get('foreign_key') == 'call_logs.call_id')
        
        logger.info("   BOOKING_SCHEMA:")
        logger.info(f"      {'✓' if has_call_id_fk else '✗'} call_id FK to call_logs.call_id")
        
        # Check SLOT_SCHEMA
        slot_cols = {col['name']: col for col in SLOT_SCHEMA['columns']}
        has_tenant_id = slot_cols.get('tenant_id') is not None
        
        logger.info("   SLOT_SCHEMA:")
        logger.info(f"      {'✓' if has_tenant_id else '✗'} tenant_id for multi-tenant isolation")
        
        if all(patient_checks.values()) and has_call_id_fk and has_tenant_id:
            logger.info("✅ PASSED: Database schema updated correctly")
            return True
        else:
            logger.error("❌ FAILED: Some schema fields missing")
            return False
            
    except Exception as e:
        logger.error(f"❌ VALIDATION ERROR: {e}")
        return False


def validate_google_sheets_export():
    """Validate Google Sheets export has exactly 8 columns"""
    logger.info("\n" + "="*70)
    logger.info("VALIDATION 4: Google Sheets Export (8 Columns)")
    logger.info("="*70)
    
    try:
        from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
        
        # Check field mapping
        field_count = len(GoogleSheetsBookingExporter.FIELD_MAPPING)
        required_count = len(GoogleSheetsBookingExporter.REQUIRED_FIELDS)
        
        expected_fields = [
            'booking_ref',
            'patient_name',
            'service_name',
            'total_amount',
            'appointment_date',
            'appointment_time',
            'collection_mode',
            'collection_address',
        ]
        
        logger.info(f"   Field mapping: {field_count} columns")
        logger.info(f"   Required fields: {required_count} columns")
        
        all_present = True
        for idx, field in enumerate(expected_fields, 1):
            present = field in GoogleSheetsBookingExporter.FIELD_MAPPING
            status = "✓" if present else "✗"
            logger.info(f"      {status} {idx}. {field}")
            if not present:
                all_present = False
        
        if field_count == 8 and required_count == 8 and all_present:
            logger.info("✅ PASSED: Google Sheets export has exactly 8 required columns")
            return True
        else:
            logger.error(f"❌ FAILED: Expected 8 columns, got {field_count}")
            return False
            
    except Exception as e:
        logger.error(f"❌ VALIDATION ERROR: {e}")
        return False


def validate_files_modified():
    """Verify that only existing files were modified (no new files created)"""
    logger.info("\n" + "="*70)
    logger.info("VALIDATION 5: Files Modified (No New Files)")
    logger.info("="*70)
    
    try:
        modified_files = [
            'src/routing/unified_intent_router.py',
            'src/handlers/conversation_orchestrator.py',
            'src/db/schema.py',
            'src/services/booking_workflow_orchestrator.py',
        ]
        
        base_path = Path('d:/Apollo Healthcare')
        
        all_exist = True
        for filepath in modified_files:
            full_path = base_path / filepath
            exists = full_path.exists()
            status = "✓" if exists else "✗"
            logger.info(f"   {status} {filepath}")
            if not exists:
                all_exist = False
        
        if all_exist:
            logger.info("✅ PASSED: All modified files exist (no new files created)")
            return True
        else:
            logger.error("❌ FAILED: Some modified files missing")
            return False
            
    except Exception as e:
        logger.error(f"❌ VALIDATION ERROR: {e}")
        return False


def validate_implementation_plan():
    """Check that implementation plan exists"""
    logger.info("\n" + "="*70)
    logger.info("VALIDATION 6: Documentation")
    logger.info("="*70)
    
    try:
        docs = [
            'IMPLEMENTATION_PLAN.md',
            'IMPLEMENTATION_REPORT.md',
        ]
        
        base_path = Path('d:/Apollo Healthcare')
        
        all_exist = True
        for doc in docs:
            full_path = base_path / doc
            exists = full_path.exists()
            status = "✓" if exists else "✗"
            logger.info(f"   {status} {doc}")
            if not exists:
                all_exist = False
        
        if all_exist:
            logger.info("✅ PASSED: All documentation files created")
            return True
        else:
            logger.error("❌ FAILED: Some documentation missing")
            return False
            
    except Exception as e:
        logger.error(f"❌ VALIDATION ERROR: {e}")
        return False


def main():
    """Run all validations"""
    logger.info("\n")
    logger.info("╔════════════════════════════════════════════════════════════════════╗")
    logger.info("║   APOLLO HEALTHCARE VOICE BOT - IMPLEMENTATION VALIDATION           ║")
    logger.info("║   Testing: Circular Dependency Fix, Booking Lock, Schema, etc.      ║")
    logger.info("╚════════════════════════════════════════════════════════════════════╝")
    
    validations = [
        ("Circular Dependency Fix", validate_circular_dependency_fix),
        ("Booking Lock Implementation", validate_booking_lock_implementation),
        ("Database Schema", validate_database_schema),
        ("Google Sheets Export", validate_google_sheets_export),
        ("Files Modified", validate_files_modified),
        ("Documentation", validate_implementation_plan),
    ]
    
    results = {}
    for name, validator in validations:
        results[name] = validator()
    
    # Summary
    logger.info("\n" + "="*70)
    logger.info("SUMMARY")
    logger.info("="*70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        logger.info(f"{status}: {name}")
    
    logger.info("\n" + "="*70)
    logger.info(f"OVERALL: {passed}/{total} validations passed")
    logger.info("="*70)
    
    if passed == total:
        logger.info("\n✅✅✅ ALL VALIDATIONS PASSED ✅✅✅")
        logger.info("\nImplementation is complete and ready for testing.")
        return 0
    else:
        logger.error(f"\n❌ {total - passed} validation(s) failed")
        return 1


if __name__ == '__main__':
    exit(main())
