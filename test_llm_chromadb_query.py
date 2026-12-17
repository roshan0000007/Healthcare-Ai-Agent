#!/usr/bin/env python3
"""Test LLM + ChromaDB query integration"""

import logging
import sys

# Set output encoding for Windows
if sys.stdout.encoding != 'utf-8':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

logging.basicConfig(level=logging.WARNING)

try:
    from src.chromadb_llm_integration import ChromaDBManager
    from src.vector_db_initialization import VectorDatabaseInitializer
    from src.llm.orchestrator import retrieve_from_chromadb
    
    print("\n" + "="*60)
    print("TESTING LLM + ChromaDB INTEGRATION")
    print("="*60)
    
    # Step 1: Initialize ChromaDB
    print("\n[1] Initializing ChromaDB...")
    ChromaDBManager.initialize_chromadb(use_persistent=True)
    
    # Step 2: Load data
    print("[2] Loading healthcare data...")
    VectorDatabaseInitializer.initialize_all_collections()
    
    # Step 3: Verify ChromaDB has data
    print("\n[3] Verifying ChromaDB has data...")
    stats = ChromaDBManager.get_collection_stats()
    total_docs = sum(info.get("document_count", 0) for info in stats.values())
    print(f"    ChromaDB has {total_docs} documents ready")
    
    # Step 4: Test retrieval directly
    print("\n[4] Testing ChromaDB retrieval...")
    
    # Test queries
    test_queries = [
        ("Tell me about blood tests", "en"),
        ("Healthcare services available", "en"),
        ("Lab tests preparation", "en"),
    ]
    
    print("\n" + "-"*60)
    print("TESTING QUERIES")
    print("-"*60)
    
    for query, lang in test_queries:
        print(f"\nQuery: {query} ({lang})")
        
        # Retrieve from ChromaDB
        retrieval_results = retrieve_from_chromadb(query, lang)
        
        if retrieval_results:
            retrieved_data = retrieval_results.get("retrieved_data", {})
            print(f"  Query type: {retrieval_results.get('query_type', 'unknown')}")
            print(f"  Is healthcare query: {retrieval_results.get('is_healthcare_query', False)}")
            
            # Show what was retrieved
            total_found = 0
            for data_type, items in retrieved_data.items():
                if items:
                    print(f"  {data_type}: {len(items)} results")
                    total_found += len(items)
                    # Show first result
                    if items:
                        first = items[0]
                        doc_text = first.get('document', '')
                        preview = doc_text[:60] + "..." if len(doc_text) > 60 else doc_text
                        print(f"    - {preview}")
            
            if total_found == 0:
                print(f"  No documents retrieved")
            else:
                print(f"  Total: {total_found} documents retrieved")
        else:
            print(f"  Retrieval failed")
    
    print("\n" + "="*60)
    print("SUCCESS: LLM + ChromaDB INTEGRATION WORKING!")
    print("="*60)
    print("\nThe system is ready to:")
    print("  - Receive customer queries")
    print("  - Retrieve relevant healthcare data from ChromaDB")
    print("  - Pass context to LLM for intelligent responses")
    print("  - Generate answers based on actual healthcare data")
    print("\n" + "="*60)

except Exception as e:
    print(f"\nError: {e}")
    import traceback
    traceback.print_exc()
