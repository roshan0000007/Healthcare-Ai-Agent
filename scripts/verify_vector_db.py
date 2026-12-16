#!/usr/bin/env python3
"""
Vector Database Verification Script
Checks if ChromaDB collections are populated with healthcare data

Usage:
    python scripts/verify_vector_db.py

This script:
1. Initializes ChromaDB (same as app startup)
2. Checks if collections exist (services, tests, diagnostics, faq, intent_examples, prep_rules)
3. Counts documents in each collection
4. Displays sample data from each collection
5. Tests search functionality with example queries
"""

import sys
import os
import json
import logging
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def verify_vector_db():
    """Main verification function"""
    try:
        logger.info("=" * 70)
        logger.info("🔍 VECTOR DATABASE VERIFICATION SCRIPT")
        logger.info("=" * 70)
        
        # Import after path is set
        from src.vector_db import VectorDatabase
        
        logger.info("\n📊 Step 1: Initialize Vector Database Collections...")
        logger.info("-" * 70)
        
        # Initialize collections (this populates the data)
        VectorDatabase.initialize_collections()
        logger.info("✅ Collections initialized successfully")
        
        # Get the ChromaDB client to query
        import chromadb
        from chromadb.config import Settings
        
        settings = Settings(
            anonymized_telemetry=False,
            allow_reset=True,
            is_persistent=False
        )
        
        chroma_client = chromadb.EphemeralClient(settings=settings)
        
        # List of collections to verify
        collections_to_check = [
            'services',
            'tests', 
            'diagnostics',
            'faq',
            'intent_examples',
            'prep_rules'
        ]
        
        logger.info("\n📋 Step 2: Check Collection Existence and Document Counts...")
        logger.info("-" * 70)
        
        total_documents = 0
        collection_stats = {}
        
        for collection_name in collections_to_check:
            try:
                collection = chroma_client.get_collection(name=collection_name)
                count = collection.count()
                collection_stats[collection_name] = count
                total_documents += count
                
                status = "✅" if count > 0 else "⚠️"
                logger.info(f"{status} Collection '{collection_name}': {count} documents")
                
            except Exception as e:
                logger.warning(f"⚠️ Collection '{collection_name}': Not found or error - {e}")
                collection_stats[collection_name] = 0
        
        logger.info(f"\n📊 Total Documents Across All Collections: {total_documents}")
        
        if total_documents == 0:
            logger.warning("\n❌ WARNING: No documents found in Vector DB!")
            logger.warning("   This could indicate:")
            logger.warning("   1. Collections were not initialized properly")
            logger.warning("   2. Data population failed during initialization")
            logger.warning("\n   Run the app to trigger initialization:")
            logger.warning("   python main.py")
            return False
        
        # Step 3: Display sample data from each collection
        logger.info("\n🔎 Step 3: Display Sample Data from Each Collection...")
        logger.info("-" * 70)
        
        for collection_name in collections_to_check:
            if collection_stats[collection_name] == 0:
                continue
            
            try:
                collection = chroma_client.get_collection(name=collection_name)
                
                # Get first 3 documents
                results = collection.get(limit=3)
                
                logger.info(f"\n📄 Collection: '{collection_name}' (showing 3 samples):")
                logger.info(f"   Count: {collection_stats[collection_name]} total documents")
                
                if results and results.get('documents'):
                    for idx, (doc_id, doc_text, metadata) in enumerate(zip(
                        results.get('ids', []),
                        results.get('documents', []),
                        results.get('metadatas', [])
                    )):
                        logger.info(f"\n   Sample {idx+1}:")
                        logger.info(f"      ID: {doc_id}")
                        
                        # Truncate long documents
                        doc_preview = doc_text[:200] if doc_text else "N/A"
                        if len(doc_text or "") > 200:
                            doc_preview += "..."
                        
                        logger.info(f"      Text: {doc_preview}")
                        
                        if metadata:
                            logger.info(f"      Metadata: {json.dumps(metadata, indent=16)}")
                
            except Exception as e:
                logger.error(f"   Error querying collection '{collection_name}': {e}")
        
        # Step 4: Test search functionality
        logger.info("\n\n🔍 Step 4: Test Search Functionality...")
        logger.info("-" * 70)
        
        test_queries = {
            'services': {
                'query': 'blood test appointment',
                'language': 'en'
            },
            'tests': {
                'query': 'blood sugar diabetes',
                'language': 'en'
            },
            'faq': {
                'query': 'fasting preparation',
                'language': 'en'
            }
        }
        
        for collection_name, test_data in test_queries.items():
            try:
                if collection_stats.get(collection_name, 0) == 0:
                    logger.info(f"\n⏭️  Skipping '{collection_name}' (no data)")
                    continue
                
                collection = chroma_client.get_collection(name=collection_name)
                query = test_data['query']
                language = test_data['language']
                
                logger.info(f"\n🔎 Searching '{collection_name}' for: '{query}'")
                
                results = collection.query(
                    query_texts=[query],
                    n_results=2
                )
                
                if results and results.get('documents'):
                    logger.info(f"   ✅ Found {len(results['documents'][0])} matching documents")
                    
                    for idx, doc in enumerate(results['documents'][0][:2]):
                        doc_preview = doc[:150] if doc else "N/A"
                        if len(doc) > 150:
                            doc_preview += "..."
                        logger.info(f"      [{idx+1}] {doc_preview}")
                
                else:
                    logger.warning(f"   ⚠️  No results found")
                
            except Exception as e:
                logger.error(f"   Error searching '{collection_name}': {e}")
        
        # Step 5: Summary
        logger.info("\n\n" + "=" * 70)
        logger.info("✅ VECTOR DATABASE VERIFICATION COMPLETE")
        logger.info("=" * 70)
        
        logger.info("\n📊 SUMMARY:")
        logger.info(f"   Total Collections: {len(collections_to_check)}")
        logger.info(f"   Collections with Data: {sum(1 for c in collection_stats.values() if c > 0)}")
        logger.info(f"   Total Documents: {total_documents}")
        
        logger.info("\n📍 HOW TO CHECK VECTOR DB DATA (While App is Running):")
        logger.info("-" * 70)
        logger.info("\n1. CHECK IN LOGS during app startup:")
        logger.info("   Look for messages like:")
        logger.info("   '[ChromaDB] ✅ Using BGE-M3 for dense embeddings'")
        logger.info("   '[VectorDB] 📊 Populated tests collection: 115 documents'")
        
        logger.info("\n2. QUERY VECTOR DB PROGRAMMATICALLY:")
        logger.info("   from src.vector_db import VectorDatabase")
        logger.info("   results = VectorDatabase.search_tests('blood sugar', language='en')")
        logger.info("   print(results)  # Will show matching test documents")
        
        logger.info("\n3. CHECK COLLECTION SIZE:")
        logger.info("   Open Python shell:")
        logger.info("   >>> import chromadb")
        logger.info("   >>> client = chromadb.EphemeralClient()")
        logger.info("   >>> collection = client.get_collection(name='tests')")
        logger.info("   >>> print(collection.count())  # Shows number of documents")
        
        logger.info("\n4. USE THIS VERIFICATION SCRIPT:")
        logger.info("   python scripts/verify_vector_db.py")
        
        logger.info("\n📚 WHAT DATA IS STORED IN EACH COLLECTION:")
        logger.info("-" * 70)
        logger.info("\n✓ 'services' Collection:")
        logger.info("  - Healthcare services (doctor appointments, ultrasound, blood tests, etc.)")
        logger.info("  - Contains: service names, descriptions, booking flows")
        logger.info("  - Expected: ~8-10 documents")
        
        logger.info("\n✓ 'tests' Collection:")
        logger.info("  - Blood tests & lab tests (CBC, blood sugar, lipid profile, etc.)")
        logger.info("  - Contains: test names, preparation rules, fasting requirements")
        logger.info("  - Expected: ~40-60 documents")
        
        logger.info("\n✓ 'diagnostics' Collection:")
        logger.info("  - Diagnostic conditions and common health issues")
        logger.info("  - Contains: condition names, recommended tests, symptoms")
        logger.info("  - Expected: ~20-30 documents")
        
        logger.info("\n✓ 'faq' Collection:")
        logger.info("  - Frequently asked questions about healthcare services")
        logger.info("  - Contains: Q&A pairs, preparation guidelines, booking steps")
        logger.info("  - Expected: ~30-40 documents")
        
        logger.info("\n✓ 'intent_examples' Collection:")
        logger.info("  - Example user intents and expected responses")
        logger.info("  - Contains: caller queries, expected bot responses")
        logger.info("  - Expected: ~20-30 documents")
        
        logger.info("\n✓ 'prep_rules' Collection:")
        logger.info("  - Preparation rules for different tests")
        logger.info("  - Contains: test-specific fasting, diet, activity restrictions")
        logger.info("  - Expected: ~15-25 documents")
        
        logger.info("\n" + "=" * 70)
        
        return True
    
    except Exception as e:
        logger.error(f"\n❌ VERIFICATION FAILED: {e}", exc_info=True)
        return False


if __name__ == '__main__':
    success = verify_vector_db()
    sys.exit(0 if success else 1)
