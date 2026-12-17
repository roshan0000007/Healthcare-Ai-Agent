"""
🔥 CHROMADB ↔ LLM INTEGRATION
Direct ChromaDB connection for persistent retrieval and LLM context injection
Handles both ephemeral (in-memory) and persistent (disk) ChromaDB clients
"""

import logging
import os
import json
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import chromadb
from chromadb.config import Settings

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
        Initialize ChromaDB client
        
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
                    chroma_path = Path("chroma_db")
                    chroma_path.mkdir(exist_ok=True)
                    
                    settings = Settings(
                        chroma_db_impl="duckdb+parquet",
                        persist_directory=str(chroma_path),
                        anonymized_telemetry=False,
                        allow_reset=True,
                    )
                    
                    ChromaDBManager._persistent_client = chromadb.Client(settings=settings)
                    logger.info(f"✅ Persistent ChromaDB initialized at: {chroma_path.absolute()}")
                    logger.info("   Collections will be stored on disk for persistence")
                    
                except Exception as e:
                    logger.warning(f"⚠️ Persistent ChromaDB failed: {e}")
                    logger.info("   Falling back to ephemeral (in-memory) ChromaDB...")
                    use_persistent = False
            
            if not use_persistent:
                logger.info("\n💾 Using ephemeral ChromaDB (in-memory)...")
                try:
                    settings = Settings(
                        anonymized_telemetry=False,
                        allow_reset=True,
                        is_persistent=False
                    )
                    
                    ChromaDBManager._ephemeral_client = chromadb.EphemeralClient(settings=settings)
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
    
    @staticmethod
    def retrieve_by_query(
        query: str,
        language: str = 'en',
        collection_names: Optional[List[str]] = None,
        n_results: int = 5,
    ) -> Dict:
        """
        🔥 MAIN RETRIEVAL FUNCTION
        Retrieves relevant documents from ChromaDB based on query
        Perfect for LLM context injection
        
        Args:
            query: Customer query or question
            language: Language code (en, hi, bn)
            collection_names: Collections to search (default: all relevant ones)
            n_results: Number of results per collection
        
        Returns:
            Dict with retrieved documents organized by collection
        """
        try:
            client = ChromaDBManager.get_client()
            
            # Default collections to search
            if collection_names is None:
                collection_names = ["tests", "packages", "faq", "services"]
            
            logger.info(f"\n[ChromaDB-LLM] 🔍 Retrieving for query: '{query}'")
            logger.info(f"[ChromaDB-LLM]    Language: {language}")
            logger.info(f"[ChromaDB-LLM]    Collections: {collection_names}")
            
            results = {
                'query': query,
                'language': language,
                'retrieved_data': {},
                'total_documents': 0,
            }
            
            for collection_name in collection_names:
                try:
                    collection = client.get_collection(name=collection_name)
                    
                    # Query the collection
                    query_results = collection.query(
                        query_texts=[query],
                        n_results=n_results,
                        where={'language': language} if language else None
                    )
                    
                    if query_results and query_results.get('ids') and len(query_results['ids'][0]) > 0:
                        # Format results
                        docs = []
                        for i, doc_id in enumerate(query_results['ids'][0]):
                            doc_data = {
                                'id': doc_id,
                                'document': query_results['documents'][0][i] if i < len(query_results['documents'][0]) else '',
                                'distance': query_results['distances'][0][i] if 'distances' in query_results and i < len(query_results['distances'][0]) else 0,
                                'metadata': query_results['metadatas'][0][i] if 'metadatas' in query_results and i < len(query_results['metadatas'][0]) else {},
                            }
                            docs.append(doc_data)
                        
                        results['retrieved_data'][collection_name] = docs
                        results['total_documents'] += len(docs)
                        
                        logger.info(f"[ChromaDB-LLM]    ✅ {collection_name}: {len(docs)} documents found")
                    else:
                        results['retrieved_data'][collection_name] = []
                        logger.info(f"[ChromaDB-LLM]    ⚠️ {collection_name}: No documents found")
                
                except Exception as e:
                    logger.warning(f"[ChromaDB-LLM]    ⚠️ Error querying {collection_name}: {e}")
                    results['retrieved_data'][collection_name] = []
            
            logger.info(f"[ChromaDB-LLM] ✅ Total documents retrieved: {results['total_documents']}")
            
            return results
        
        except Exception as e:
            logger.error(f"[ChromaDB-LLM] ❌ Retrieval error: {e}", exc_info=True)
            return {
                'query': query,
                'language': language,
                'retrieved_data': {},
                'total_documents': 0,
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


def retrieve_from_chromadb(query: str, language: str = 'en') -> Dict:
    """Retrieve documents from ChromaDB for a query"""
    return ChromaDBLLMRetriever.retrieve_by_query(
        query=query,
        language=language,
        n_results=5
    )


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
