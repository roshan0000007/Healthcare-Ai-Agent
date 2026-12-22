"""
🔥 CHROMADB ↔ LLM INTEGRATION
Direct ChromaDB connection for persistent retrieval and LLM context injection
Handles both ephemeral (in-memory) and persistent (disk) ChromaDB clients
"""

import logging
import os
import json
import asyncio
import time
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import chromadb
from concurrent.futures import ThreadPoolExecutor

# Import config for consistent CHROMA_DB_PATH handling
try:
    from src.config import CHROMA_DB_PATH
except ImportError:
    # Fallback if config not available
    CHROMA_DB_PATH = Path(os.getenv('CHROMA_DB_PATH', './chroma_db')).resolve()

logger = logging.getLogger(__name__)

# ============================================================
# CHROMADB CLIENT INITIALIZATION
# ============================================================

class ChromaDBManager:
    """Manages ChromaDB connections (persistent and ephemeral)"""
    
    # Class variables for singleton pattern
    _persistent_client = None
    _ephemeral_client = None
    _initialized = False
    
    @staticmethod
    def initialize_chromadb(use_persistent: bool = True) -> bool:
        """
        Initialize ChromaDB client using modern PersistentClient API
        
        Args:
            use_persistent: Use persistent disk storage if True, ephemeral (in-memory) if False
        
        Returns:
            bool: True if initialization successful
        """
        try:
            logger.info("\n" + "="*80)
            logger.info("🔥 INITIALIZING CHROMADB")
            logger.info("="*80)
            
            if use_persistent:
                logger.info("\n📁 Attempting persistent ChromaDB (disk-based)...")
                try:
                    # Use modern PersistentClient API (not deprecated Settings)
                    chroma_path = str(CHROMA_DB_PATH)
                    
                    logger.info(f"   Path: {chroma_path}")
                    
                    # Create persistent client - modern API
                    ChromaDBManager._persistent_client = chromadb.PersistentClient(path=chroma_path)
                    
                    logger.info(f"✅ Persistent ChromaDB initialized at: {chroma_path}")
                    logger.info("   Collections will be stored on disk for persistence")
                    
                except Exception as e:
                    logger.warning(f"⚠️ Persistent ChromaDB failed: {e}")
                    logger.info("   Falling back to ephemeral (in-memory) ChromaDB...")
                    use_persistent = False
            
            if not use_persistent:
                logger.info("\n💾 Using ephemeral ChromaDB (in-memory)...")
                try:
                    # Use modern EphemeralClient API (not deprecated Settings)
                    ChromaDBManager._ephemeral_client = chromadb.EphemeralClient()
                    
                    logger.info("✅ Ephemeral ChromaDB initialized (in-memory)")
                    logger.info("   Collections stored in memory, cleared on restart")
                    
                except Exception as e:
                    logger.error(f"❌ Ephemeral ChromaDB failed: {e}")
                    return False
            
            ChromaDBManager._initialized = True
            logger.info("\n✅ ChromaDB initialization complete")
            logger.info("="*80 + "\n")
            return True
        
        except Exception as e:
            logger.error(f"❌ ChromaDB initialization error: {e}", exc_info=True)
            return False
    
    @staticmethod
    def get_client():
        """Get the active ChromaDB client (persistent or ephemeral)"""
        if ChromaDBManager._persistent_client:
            return ChromaDBManager._persistent_client
        elif ChromaDBManager._ephemeral_client:
            return ChromaDBManager._ephemeral_client
        else:
            # Initialize if not already done
            ChromaDBManager.initialize_chromadb(use_persistent=True)
            return ChromaDBManager.get_client()
    
    @staticmethod
    def list_collections() -> List[str]:
        """List all available collections in ChromaDB"""
        try:
            client = ChromaDBManager.get_client()
            collections = client.list_collections()
            collection_names = [col.name for col in collections]
            logger.info(f"[ChromaDB] Available collections: {collection_names}")
            return collection_names
        except Exception as e:
            logger.error(f"[ChromaDB] Error listing collections: {e}")
            return []
    
    @staticmethod
    def get_collection_stats() -> Dict:
        """Get statistics about all collections"""
        try:
            client = ChromaDBManager.get_client()
            collections = client.list_collections()
            
            stats = {}
            for col in collections:
                try:
                    collection = client.get_collection(name=col.name)
                    count = collection.count()
                    stats[col.name] = {
                        'document_count': count,
                        'metadata': col.metadata if hasattr(col, 'metadata') else {}
                    }
                except Exception as e:
                    logger.warning(f"  ⚠️ Error getting stats for {col.name}: {e}")
            
            return stats
        except Exception as e:
            logger.error(f"[ChromaDB] Error getting collection stats: {e}")
            return {}


# ============================================================
# CHROMADB QUERY ENGINE FOR LLM
# ============================================================

class ChromaDBLLMRetriever:
    """Retrieves data from ChromaDB for LLM context injection"""
    
    # Thread pool for parallel queries (bounded to 4 concurrent queries)
    _thread_pool = ThreadPoolExecutor(max_workers=4)
    _collection_cache: Dict = {}
    
    @staticmethod
    def _query_single_collection(
        client,
        collection_name: str,
        query: str,
        language: str,
        n_results: int,
    ) -> Tuple[str, Dict]:
        """
        Query a single collection (for use in thread pool)
        Returns (collection_name, results)
        """
        try:
            # Cache collection handles (get_collection hits SQLite on every call)
            cache_key = (id(client), collection_name)
            collection = ChromaDBLLMRetriever._collection_cache.get(cache_key)
            if collection is None:
                collection = client.get_collection(name=collection_name)
                ChromaDBLLMRetriever._collection_cache[cache_key] = collection
            
            # Query the collection
            query_results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={'language': language} if language else None
            )
            
            docs = []
            if query_results and query_results.get('ids') and len(query_results['ids'][0]) > 0:
                for i, doc_id in enumerate(query_results['ids'][0]):
                    doc_data = {
                        'id': doc_id,
                        'document': query_results['documents'][0][i] if i < len(query_results['documents'][0]) else '',
                        'distance': query_results['distances'][0][i] if 'distances' in query_results and i < len(query_results['distances'][0]) else 0,
                        'metadata': query_results['metadatas'][0][i] if 'metadatas' in query_results and i < len(query_results['metadatas'][0]) else {},
                    }
                    docs.append(doc_data)
            
            return collection_name, docs
        except Exception as e:
            logger.warning(f"[ChromaDB-LLM] ⚠️ Error querying {collection_name}: {e}")
            return collection_name, []
    
    @staticmethod
    def retrieve_by_query(
        query: str,
        language: str = 'en',
        collection_names: Optional[List[str]] = None,
        n_results: int = 5,
        use_parallel: bool = True,
    ) -> Dict:
        """
        🔥 PARALLELIZED RETRIEVAL FUNCTION
        Retrieves relevant documents from ChromaDB based on query using parallel queries
        Perfect for LLM context injection with minimal latency
        
        Args:
            query: Customer query or question
            language: Language code (en, hi, bn)
            collection_names: Collections to search (default: all relevant ones)
            n_results: Number of results per collection
            use_parallel: Use thread pool for parallel queries (True) or sequential (False)
        
        Returns:
            Dict with retrieved documents organized by collection
        """
        try:
            client = ChromaDBManager.get_client()
            
            # Default collections to search
            if collection_names is None:
                collection_names = ["tests", "packages", "faq", "services"]
            
            retrieval_start = time.time()
            logger.info(f"\n[ChromaDB-LLM] 🔍 Retrieving for query: '{query}'")
            logger.info(f"[ChromaDB-LLM]    Language: {language}")
            logger.info(f"[ChromaDB-LLM]    Collections: {collection_names}")
            logger.info(f"[ChromaDB-LLM]    Parallel mode: {use_parallel}")
            
            results = {
                'query': query,
                'language': language,
                'retrieved_data': {},
                'total_documents': 0,
                'retrieval_time_ms': 0,
            }
            
            if use_parallel:
                # 🔥 PARALLEL RETRIEVAL: Submit all queries to thread pool
                futures = []
                for collection_name in collection_names:
                    future = ChromaDBLLMRetriever._thread_pool.submit(
                        ChromaDBLLMRetriever._query_single_collection,
                        client,
                        collection_name,
                        query,
                        language,
                        n_results,
                    )
                    futures.append(future)
                
                # Collect results as they complete
                for future in futures:
                    try:
                        collection_name, docs = future.result(timeout=5)  # 5s timeout per query
                        results['retrieved_data'][collection_name] = docs
                        results['total_documents'] += len(docs)
                        
                        if docs:
                            logger.info(f"[ChromaDB-LLM]    ✅ {collection_name}: {len(docs)} documents found")
                        else:
                            logger.info(f"[ChromaDB-LLM]    ⚠️ {collection_name}: No documents found")
                    except Exception as e:
                        logger.warning(f"[ChromaDB-LLM]    ⚠️ Error waiting for result: {e}")
            else:
                # Sequential fallback
                for collection_name in collection_names:
                    collection_name, docs = ChromaDBLLMRetriever._query_single_collection(
                        client,
                        collection_name,
                        query,
                        language,
                        n_results,
                    )
                    results['retrieved_data'][collection_name] = docs
                    results['total_documents'] += len(docs)
                    
                    if docs:
                        logger.info(f"[ChromaDB-LLM]    ✅ {collection_name}: {len(docs)} documents found")
                    else:
                        logger.info(f"[ChromaDB-LLM]    ⚠️ {collection_name}: No documents found")
            
            retrieval_time_ms = (time.time() - retrieval_start) * 1000
            results['retrieval_time_ms'] = retrieval_time_ms
            
            logger.info(f"[ChromaDB-LLM] ✅ Total documents retrieved: {results['total_documents']}")
            logger.info(f"[ChromaDB-LLM] ⏱️ Retrieval latency: {retrieval_time_ms:.0f}ms")
            
            return results
        
        except Exception as e:
            logger.error(f"[ChromaDB-LLM] ❌ Retrieval error: {e}", exc_info=True)
            return {
                'query': query,
                'language': language,
                'retrieved_data': {},
                'total_documents': 0,
                'retrieval_time_ms': 0,
                'error': str(e),
            }
    
    @staticmethod
    def build_llm_context_string(retrieval_results: Dict) -> str:
        """
        Build a formatted context string for LLM injection
        
        Args:
            retrieval_results: Output from retrieve_by_query()
        
        Returns:
            Formatted context string ready for system prompt injection
        """
        try:
            context_parts = []
            context_parts.append("🔥 RETRIEVED KNOWLEDGE BASE DATA:\n")
            
            retrieved_data = retrieval_results.get('retrieved_data', {})
            
            # Tests
            if retrieved_data.get('tests'):
                context_parts.append("📋 AVAILABLE TESTS:")
                for test in retrieved_data['tests'][:3]:  # Top 3
                    doc = test.get('document', '')
                    metadata = test.get('metadata', {})
                    name = metadata.get('name', 'Test')
                    distance = test.get('distance', 0)
                    
                    context_parts.append(f"  • {name} (Match: {(1-distance)*100:.0f}%)")
                    if len(doc) > 150:
                        context_parts.append(f"    {doc[:150]}...")
                    else:
                        context_parts.append(f"    {doc}")
            
            # Packages
            if retrieved_data.get('packages'):
                context_parts.append("\n🏥 AVAILABLE PACKAGES:")
                for pkg in retrieved_data['packages'][:3]:
                    doc = pkg.get('document', '')
                    metadata = pkg.get('metadata', {})
                    name = metadata.get('name', 'Package')
                    distance = pkg.get('distance', 0)
                    
                    context_parts.append(f"  • {name} (Match: {(1-distance)*100:.0f}%)")
                    if len(doc) > 150:
                        context_parts.append(f"    {doc[:150]}...")
                    else:
                        context_parts.append(f"    {doc}")
            
            # FAQ
            if retrieved_data.get('faq'):
                context_parts.append("\n❓ RELEVANT FAQ:")
                for faq in retrieved_data['faq'][:2]:
                    doc = faq.get('document', '')
                    distance = faq.get('distance', 0)
                    
                    context_parts.append(f"  • {doc[:200]}... (Match: {(1-distance)*100:.0f}%)")
            
            # Services
            if retrieved_data.get('services'):
                context_parts.append("\n🏥 HEALTHCARE SERVICES:")
                for service in retrieved_data['services'][:2]:
                    doc = service.get('document', '')
                    metadata = service.get('metadata', {})
                    name = metadata.get('name', 'Service')
                    
                    context_parts.append(f"  • {name}")
            
            context_parts.append("\n🔥 USE THIS DATA IN YOUR RESPONSE:")
            context_parts.append("1. Recommend specific tests/packages by name from above")
            context_parts.append("2. Include relevant details from the knowledge base")
            context_parts.append("3. Answer questions using FAQ information")
            context_parts.append("4. NEVER make up data - only use what's retrieved above")
            
            return "\n".join(context_parts)
        
        except Exception as e:
            logger.error(f"[ChromaDB-LLM] Error building context string: {e}")
            return ""
    
    @staticmethod
    def retrieve_and_inject_context(
        query: str,
        language: str = 'en',
        system_prompt: str = "",
    ) -> Tuple[str, Dict]:
        """
        🔥 UNIFIED RETRIEVAL + CONTEXT INJECTION
        Retrieves from ChromaDB and returns updated system prompt
        
        Args:
            query: Customer query
            language: Language code
            system_prompt: Base system prompt to enhance
        
        Returns:
            Tuple of (enhanced_system_prompt, retrieval_results)
        """
        try:
            # Retrieve data
            retrieval_results = ChromaDBLLMRetriever.retrieve_by_query(
                query=query,
                language=language,
                n_results=3
            )
            
            # Build context string
            context_string = ChromaDBLLMRetriever.build_llm_context_string(retrieval_results)
            
            # Inject into system prompt
            enhanced_prompt = system_prompt + "\n\n" + context_string
            
            logger.info(f"[ChromaDB-LLM] ✅ Context injected into system prompt")
            
            return enhanced_prompt, retrieval_results
        
        except Exception as e:
            logger.error(f"[ChromaDB-LLM] Error in retrieve_and_inject_context: {e}")
            return system_prompt, {'error': str(e)}


# ============================================================
# HELPER FUNCTIONS FOR DIRECT USE
# ============================================================

def initialize_chromadb() -> bool:
    """Initialize ChromaDB with persistent storage"""
    return ChromaDBManager.initialize_chromadb(use_persistent=True)


# ------------------------------------------------------------
# Intent → collections (voice latency: query only what the turn needs)
# ------------------------------------------------------------
_PACKAGE_WORDS = ('package', 'packages', 'checkup', 'check-up', 'check up', 'full body', 'combo',
                  'health check', 'पैकेज', 'चेकअप', 'हेल्थ चेक', 'প্যাকেজ', 'চেকআপ')
_FAQ_WORDS = ('fasting', 'fast', 'empty stomach', 'timing', 'open', 'close', 'hours', 'report',
              'home collection', 'home', 'sample', 'address', 'location', 'where', 'parking',
              'payment', 'insurance', 'prescription', 'prepare', 'preparation',
              'उपवास', 'खाली पेट', 'समय', 'रिपोर्ट', 'घर', 'पता', 'कहां', 'कहाँ', 'तैयारी',
              'উপবাস', 'সময়', 'রিপোর্ট', 'বাড়ি', 'ঠিকানা')
_SERVICE_WORDS = ('doctor', 'opd', 'consult', 'specialist', 'ultrasound', 'usg', 'sonography',
                  'x-ray', 'xray', 'ct', 'mri', 'scan', 'ecg', 'echo', 'admission', 'ipd',
                  'डॉक्टर', 'ओपीडी', 'अल्ट्रासाउंड', 'एक्स-रे', 'एक्सरे', 'स्कैन', 'एमआरआई',
                  'ডাক্তার', 'আল্ট্রাসাউন্ড', 'এক্স-রে', 'স্ক্যান')
_TEST_WORDS = ('test', 'blood', 'cbc', 'sugar', 'thyroid', 'tsh', 'lipid', 'cholesterol', 'lft',
               'kft', 'liver', 'kidney', 'vitamin', 'hba1c', 'urine', 'dengue', 'malaria',
               'टेस्ट', 'जांच', 'जाँच', 'ब्लड', 'रक्त', 'शुगर', 'थायराइड', 'विटामिन', 'किडनी', 'लीवर',
               'টেস্ট', 'পরীক্ষা', 'রক্ত', 'থাইরয়েড')

# Cosine distance (collections use hnsw:space=cosine): 0 = identical, 1 = unrelated, >1 = opposite.
# all-MiniLM-L6-v2 is English-centric, so Hindi/Bengali distances run higher → looser cut-off.
RAG_MAX_DISTANCE_EN = float(os.getenv('RAG_MAX_DISTANCE_EN', 0.75))
RAG_MAX_DISTANCE_INDIC = float(os.getenv('RAG_MAX_DISTANCE_INDIC', 0.95))


def _has_word(text: str, words) -> bool:
    import re
    for w in words:
        if w.isascii():
            if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text):
                return True
        elif w in text:
            return True
    return False


def select_collections_for_query(query: str) -> Tuple[List[str], str]:
    """
    Pick the ChromaDB collections a voice turn actually needs.
    
    Returns (collections, primary_collection). The first entry is the primary
    collection: its top hit is always kept so a vague query like
    "Tell me your package" still gets the package list.
    """
    text = (query or '').lower()
    picked: List[str] = []
    if _has_word(text, _PACKAGE_WORDS):
        picked.append('packages')
    if _has_word(text, _SERVICE_WORDS):
        picked.append('services')
    if _has_word(text, _TEST_WORDS) and 'packages' not in picked:
        picked.append('tests')
    if _has_word(text, _FAQ_WORDS):
        picked.append('faq')
    if not picked:
        # Unknown intent: broad but shallow
        return ['packages', 'tests', 'faq'], ''
    return picked[:2], picked[0]


def filter_retrieval_by_distance(results: Dict, language: str, primary: str = '',
                                 max_per_collection: int = 3) -> Dict:
    """Drop low/negative matches; keep the primary collection's best hit regardless."""
    max_dist = RAG_MAX_DISTANCE_EN if language == 'en' else RAG_MAX_DISTANCE_INDIC
    data = results.get('retrieved_data', {}) or {}
    total = 0
    dropped = 0
    for name, docs in list(data.items()):
        docs = sorted(docs or [], key=lambda d: d.get('distance', 1.0))
        kept = [d for d in docs if d.get('distance', 1.0) <= max_dist]
        if not kept and name == primary and docs:
            kept = docs[:min(max_per_collection, len(docs))]
        kept = kept[:max_per_collection]
        dropped += len(docs) - len(kept)
        data[name] = kept
        total += len(kept)
    results['retrieved_data'] = data
    results['total_documents'] = total
    results['filtered_out'] = dropped
    results['max_distance'] = max_dist
    return results


def retrieve_from_chromadb(query: str, language: str = 'en',
                           collection_names: Optional[List[str]] = None,
                           n_results: Optional[int] = None) -> Dict:
    """
    Retrieve documents from ChromaDB for a voice turn.
    
    - Only the collections the query needs (see select_collections_for_query)
    - top_k 3 for targeted queries, 2 for broad ones (was 5 × 4 collections = 20 docs)
    - Low-similarity documents filtered out before prompt building
    """
    primary = ''
    if collection_names is None:
        collection_names, primary = select_collections_for_query(query)
    if n_results is None:
        n_results = 3 if primary else 2
    results = ChromaDBLLMRetriever.retrieve_by_query(
        query=query,
        language=language,
        collection_names=collection_names,
        n_results=n_results,
    )
    results = filter_retrieval_by_distance(results, language, primary, max_per_collection=n_results)
    results['primary_collection'] = primary
    results['collections'] = collection_names
    logger.info(f"[ChromaDB-LLM] 🎯 Collections={collection_names} primary={primary or '-'} "
                f"top_k={n_results} kept={results['total_documents']} "
                f"filtered_out={results.get('filtered_out', 0)} (max_dist={results.get('max_distance')})")
    return results


def get_chromadb_context_for_llm(query: str, language: str = 'en', system_prompt: str = "") -> Tuple[str, Dict]:
    """Get enhanced system prompt with ChromaDB context"""
    return ChromaDBLLMRetriever.retrieve_and_inject_context(
        query=query,
        language=language,
        system_prompt=system_prompt
    )


def show_chromadb_status() -> Dict:
    """Show ChromaDB status and collection statistics"""
    logger.info("\n" + "="*80)
    logger.info("📊 CHROMADB STATUS REPORT")
    logger.info("="*80)
    
    collections = ChromaDBManager.list_collections()
    stats = ChromaDBManager.get_collection_stats()
    
    logger.info(f"\n✅ Collections found: {len(collections)}")
    for col_name, col_stats in stats.items():
        doc_count = col_stats.get('document_count', 0)
        logger.info(f"   • {col_name}: {doc_count} documents")
    
    logger.info("\n" + "="*80)
    
    return {
        'collections': collections,
        'statistics': stats,
        'total_collections': len(collections),
    }
