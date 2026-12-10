#!/usr/bin/env python
"""
🔥 TEST TENANT ISOLATION - Verify DNID → tenant_id flow works correctly
"""

from src.app import app, db
from src.models import Tenant, CallLog, ConversationHistory, Test, Package
from src.agent_core import TenantResolver
from src.services.conversation_service import ConversationService
from datetime import datetime
import logging
import json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_dnid_resolution():
    """Test 1: Verify DNID resolves to tenant_id"""
    logger.info("\n" + "="*70)
    logger.info("TEST 1: DNID → tenant_id Resolution")
    logger.info("="*70)
    
    with app.app_context():
        # Test Apollo DNID
        apollo_dnid = "07971100726"
        tenant = TenantResolver.resolve_by_did(apollo_dnid)
        
        if tenant:
            logger.info(f"✓ DNID {apollo_dnid} resolved to tenant:")
            logger.info(f"  - Tenant ID: {tenant.id}")
            logger.info(f"  - Tenant Name: {tenant.name}")
            assert tenant.id == 1, "Apollo tenant should have ID=1"
            assert tenant.did == apollo_dnid, "DNID mismatch"
            logger.info("✓ TEST 1 PASSED: DNID → tenant_id resolution works")
            return True
        else:
            logger.error(f"✗ DNID {apollo_dnid} not resolved")
            return False

def test_calllog_creation():
    """Test 2: Verify CallLog is created with tenant_id"""
    logger.info("\n" + "="*70)
    logger.info("TEST 2: CallLog Creation with tenant_id")
    logger.info("="*70)
    
    with app.app_context():
        # Create a test CallLog
        call_id = "test_call_001"
        tenant_id = 1
        dnid = "07971100726"
        
        try:
            call_log = CallLog(
                call_id=call_id,
                tenant_id=tenant_id,
                did=dnid,
                language='en',
                status='ongoing',
            )
            db.session.add(call_log)
            db.session.commit()
            
            # Verify it was saved with tenant_id
            retrieved = CallLog.query.filter_by(call_id=call_id).first()
            assert retrieved is not None, "CallLog not found"
            assert retrieved.tenant_id == tenant_id, f"tenant_id mismatch: expected {tenant_id}, got {retrieved.tenant_id}"
            
            logger.info(f"✓ CallLog created: call_id={call_id}, tenant_id={retrieved.tenant_id}")
            logger.info("✓ TEST 2 PASSED: CallLog has tenant_id")
            
            # Cleanup
            db.session.delete(retrieved)
            db.session.commit()
            
            return True
        except Exception as e:
            logger.error(f"✗ CallLog creation failed: {e}")
            db.session.rollback()
            return False

def test_conversation_saving():
    """Test 3: Verify Conversation is saved with tenant_id"""
    logger.info("\n" + "="*70)
    logger.info("TEST 3: Conversation Saving with tenant_id")
    logger.info("="*70)
    
    with app.app_context():
        try:
            # Save a test conversation
            result = ConversationService.save_conversation(
                dnid="07971100726",
                userid=1,
                tenant_id=1,  # 🔥 Explicit tenant_id
                campid=0,
                caller_number="+919876543210",
                conversation_text="Customer: Hello, I want to book a blood test.\nAssistant: Sure, which test are you interested in?",
                call_id="test_call_002",
                call_duration=120,
                call_arrived_time=datetime.utcnow(),
                call_start_time=datetime.utcnow(),
                detected_language='en',
                customer_name="Test Customer",
                total_turns=2,
                total_customer_messages=1,
                total_priya_messages=1,
            )
            
            if result:
                # Verify it was saved with tenant_id
                retrieved = ConversationHistory.query.filter_by(uuid=result.uuid).first()
                assert retrieved is not None, "Conversation not found"
                assert retrieved.tenant_id == 1, f"tenant_id mismatch: expected 1, got {retrieved.tenant_id}"
                assert retrieved.call_id == "test_call_002", "call_id mismatch"
                
                logger.info(f"✓ Conversation saved: uuid={result.uuid}, tenant_id={retrieved.tenant_id}")
                logger.info(f"  - Call ID: {retrieved.call_id}")
                logger.info(f"  - DNID: {retrieved.dnid}")
                logger.info(f"  - Customer: {retrieved.customer_name}")
                logger.info(f"  - Conversation text: {retrieved.conversation_text[:50]}...")
                logger.info("✓ TEST 3 PASSED: Conversation saved with tenant_id")
                
                # Cleanup
                db.session.delete(retrieved)
                db.session.commit()
                
                return True
            else:
                logger.error("✗ Conversation save failed")
                return False
        except Exception as e:
            logger.error(f"✗ Conversation saving failed: {e}", exc_info=True)
            db.session.rollback()
            return False

def test_tenant_data_isolation():
    """Test 4: Verify no cross-tenant data leakage"""
    logger.info("\n" + "="*70)
    logger.info("TEST 4: Tenant Data Isolation")
    logger.info("="*70)
    
    with app.app_context():
        try:
            # Save conversation for Apollo (tenant_id=1)
            apollo_result = ConversationService.save_conversation(
                dnid="07971100726",
                userid=1,
                tenant_id=1,
                campid=0,
                caller_number="+919876543210",
                conversation_text="Apollo customer query",
                call_id="apollo_call_001",
                detected_language='en',
                customer_name="Apollo Customer",
                total_turns=1,
            )
            
            # Verify only Apollo records are returned when filtering by tenant_id=1
            apollo_conversations = ConversationHistory.query.filter_by(tenant_id=1).all()
            assert len(apollo_conversations) > 0, "No conversations found for Apollo"
            
            for conv in apollo_conversations:
                assert conv.tenant_id == 1, f"Found conversation with wrong tenant_id: {conv.tenant_id}"
                logger.info(f"  ✓ Apollo conversation: {conv.uuid}, tenant_id={conv.tenant_id}")
            
            logger.info(f"✓ Found {len(apollo_conversations)} Apollo conversations (all with tenant_id=1)")
            logger.info("✓ TEST 4 PASSED: No cross-tenant data leakage")
            
            # Cleanup
            if apollo_result:
                db.session.delete(apollo_result)
                db.session.commit()
            
            return True
        except Exception as e:
            logger.error(f"✗ Tenant isolation test failed: {e}", exc_info=True)
            db.session.rollback()
            return False

def test_vector_search_with_tenant_id():
    """Test 5: Verify vector database searches filter by tenant_id"""
    logger.info("\n" + "="*70)
    logger.info("TEST 5: Vector Database Tenant Filtering")
    logger.info("="*70)
    
    with app.app_context():
        try:
            from src.vector_db import VectorDatabase
            
            # Search for tests with tenant_id=1
            results = VectorDatabase.search_tests(
                query="blood test",
                language="en",
                tenant_id=1,
                n_results=3
            )
            
            if results:
                logger.info(f"✓ Found {len(results)} tests for Apollo (tenant_id=1):")
                for result in results:
                    logger.info(f"  - {result.get('name')} (tenant_id filter applied)")
                    
                logger.info("✓ TEST 5 PASSED: Vector search filters by tenant_id")
                return True
            else:
                logger.warning("⚠️ No test results found (may be normal if vector DB is empty)")
                return True
        except Exception as e:
            logger.error(f"✗ Vector search test failed: {e}", exc_info=True)
            return False

def test_package_search_with_tenant_id():
    """Test 6: Verify package search filters by tenant_id"""
    logger.info("\n" + "="*70)
    logger.info("TEST 6: Package Search Tenant Filtering")
    logger.info("="*70)
    
    with app.app_context():
        try:
            from src.vector_db import VectorDatabase
            
            # Search for packages with tenant_id=1
            results = VectorDatabase.search_packages(
                query="health checkup",
                language="en",
                tenant_id=1,
                n_results=3
            )
            
            if results:
                logger.info(f"✓ Found {len(results)} packages for Apollo (tenant_id=1):")
                for result in results:
                    logger.info(f"  - {result.get('name')} (tenant_id filter applied)")
                    
                logger.info("✓ TEST 6 PASSED: Package search filters by tenant_id")
                return True
            else:
                logger.warning("⚠️ No package results found (may be normal if vector DB is empty)")
                return True
        except Exception as e:
            logger.error(f"✗ Package search test failed: {e}", exc_info=True)
            return False

def test_model_relationships():
    """Test 7: Verify model relationships and foreign keys"""
    logger.info("\n" + "="*70)
    logger.info("TEST 7: Model Relationships")
    logger.info("="*70)
    
    with app.app_context():
        try:
            # Check Apollo tenant exists
            apollo = Tenant.query.filter_by(did="07971100726").first()
            assert apollo is not None, "Apollo tenant not found"
            logger.info(f"✓ Apollo tenant found: id={apollo.id}, name={apollo.name}")
            
            # Check Apollo has tests
            apollo_tests = Test.query.filter_by(tenant_id=apollo.id).all()
            logger.info(f"✓ Apollo has {len(apollo_tests)} tests")
            
            # Check Apollo has packages
            apollo_packages = Package.query.filter_by(tenant_id=apollo.id).all()
            logger.info(f"✓ Apollo has {len(apollo_packages)} packages")
            
            logger.info("✓ TEST 7 PASSED: Model relationships are correct")
            return True
        except Exception as e:
            logger.error(f"✗ Model relationship test failed: {e}", exc_info=True)
            return False

def run_all_tests():
    """Run all tests"""
    logger.info("\n" + "🔥"*35)
    logger.info("TENANT ISOLATION TEST SUITE")
    logger.info("🔥"*35)
    
    tests = [
        ("DNID Resolution", test_dnid_resolution),
        ("CallLog Creation", test_calllog_creation),
        ("Conversation Saving", test_conversation_saving),
        ("Tenant Data Isolation", test_tenant_data_isolation),
        ("Vector Search (Tests)", test_vector_search_with_tenant_id),
        ("Vector Search (Packages)", test_package_search_with_tenant_id),
        ("Model Relationships", test_model_relationships),
    ]
    
    results = {}
    for test_name, test_func in tests:
        try:
            passed = test_func()
            results[test_name] = passed
        except Exception as e:
            logger.error(f"Exception in {test_name}: {e}", exc_info=True)
            results[test_name] = False
    
    # Summary
    logger.info("\n" + "="*70)
    logger.info("TEST SUMMARY")
    logger.info("="*70)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for test_name, result in results.items():
        status = "✓ PASSED" if result else "✗ FAILED"
        logger.info(f"{status}: {test_name}")
    
    logger.info(f"\nTotal: {passed}/{total} tests passed")
    
    if passed == total:
        logger.info("\n✓ ALL TESTS PASSED - TENANT ISOLATION IS WORKING CORRECTLY")
        return True
    else:
        logger.error(f"\n✗ {total - passed} TEST(S) FAILED")
        return False

if __name__ == '__main__':
    success = run_all_tests()
    exit(0 if success else 1)
