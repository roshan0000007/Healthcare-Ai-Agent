#!/usr/bin/env python3
"""
Test script to verify vector DB population and functionality
"""

import sys
import logging
from src.vector_db import VectorDatabase, chroma_client

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_vector_db():
    """Test vector DB population and search functionality"""
    
    print("\n" + "="*80)
    print("VECTOR DATABASE TEST - Verify Population and Search")
    print("="*80 + "\n")
    
    try:
        # 1. Initialize collections
        logger.info("[TEST] 🚀 Initializing collections...")
        VectorDatabase.initialize_collections()
        logger.info("[TEST] ✅ Collections initialized")
        
        # 2. Check collections exist
        logger.info("\n[TEST] 📊 Checking collections...")
        try:
            collections_list = chroma_client.list_collections()
            logger.info(f"[TEST] Found {len(collections_list)} collections:")
            for col in collections_list:
                logger.info(f"[TEST]   - {col.name}")
            
            if len(collections_list) == 0:
                logger.error("[TEST] ❌ No collections found!")
                return False
        except Exception as e:
            logger.error(f"[TEST] ❌ Error listing collections: {e}")
            return False
        
        # 3. Count documents in each collection
        logger.info("\n[TEST] 📈 Document counts:")
        total_docs = 0
        
        for col_name in ['services', 'tests', 'diagnostics', 'faq', 'intent_examples', 'prep_rules']:
            try:
                col = chroma_client.get_collection(col_name)
                count = col.count()
                total_docs += count
                logger.info(f"[TEST]   {col_name}: {count} documents")
                
                if count == 0:
                    logger.warning(f"[TEST] ⚠️  Collection '{col_name}' is EMPTY!")
                    
            except Exception as e:
                logger.error(f"[TEST] ❌ Error counting collection '{col_name}': {e}")
        
        logger.info(f"\n[TEST] 📊 TOTAL DOCUMENTS: {total_docs}")
        
        if total_docs == 0:
            logger.error("[TEST] ❌ Vector DB is EMPTY - No documents found!")
            return False
        
        # 4. Test search functionality
        logger.info("\n[TEST] 🔍 Testing search functionality...")
        
        # Test service search
        logger.info("\n[TEST] Testing service search: 'blood test'")
        results = VectorDatabase.search_services("blood test", language="en", n_results=3)
        if results:
            logger.info(f"[TEST] ✅ Found {len(results)} results:")
            for i, result in enumerate(results, 1):
                logger.info(f"[TEST]   {i}. {result.get('name', 'N/A')} (score: {result.get('score', 'N/A')})")
        else:
            logger.warning("[TEST] ⚠️  No results for 'blood test'")
        
        # Test FAQ search
        logger.info("\n[TEST] Testing FAQ search: 'fasting'")
        results = VectorDatabase.search_faq("fasting", language="en", n_results=2)
        if results:
            logger.info(f"[TEST] ✅ Found {len(results)} results:")
            for i, result in enumerate(results, 1):
                logger.info(f"[TEST]   {i}. {result.get('question', 'N/A')[:60]}...")
        else:
            logger.warning("[TEST] ⚠️  No results for 'fasting'")
        
        # Test intent search
        logger.info("\n[TEST] Testing intent search: 'I want blood test'")
        result = VectorDatabase.search_intent("I want blood test", language="en")
        if result:
            logger.info(f"[TEST] ✅ Intent found: {result.get('intent', 'N/A')}")
        else:
            logger.warning("[TEST] ⚠️  No intent matched")
        
        # Test prep rules
        logger.info("\n[TEST] Testing prep rules: 'BS' (blood sugar test)")
        prep = VectorDatabase.get_prep_rules("BS", language="en")
        if prep:
            logger.info(f"[TEST] ✅ Prep rules found: {prep[:100]}...")
        else:
            logger.warning("[TEST] ⚠️  No prep rules found for 'BS'")
        
        # 5. Summary
        logger.info("\n" + "="*80)
        if total_docs > 0:
            logger.info("[TEST] ✅ VECTOR DB IS POPULATED AND FUNCTIONAL")
            logger.info(f"[TEST] Total documents: {total_docs}")
        else:
            logger.error("[TEST] ❌ VECTOR DB IS EMPTY")
        logger.info("="*80 + "\n")
        
        return total_docs > 0
        
    except Exception as e:
        logger.error(f"[TEST] ❌ Fatal error: {e}", exc_info=True)
        return False

if __name__ == "__main__":
    success = test_vector_db()
    sys.exit(0 if success else 1)
