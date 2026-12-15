"""
ChromaDB vector database integration for semantic search
"""

import chromadb
import logging
from typing import List, Dict, Optional
from src.config import CHROMADB_HOST, CHROMADB_PORT

logger = logging.getLogger(__name__)

# Initialize ChromaDB client (using new API)
# Priority: EphemeralClient (in-memory) ONLY - NO SQLITE DEPENDENCY
# This solves "unsupported version of sqlite3" errors completely

logger.info("[ChromaDB] 🚀 Initializing ChromaDB client...")

try:
    # Use ONLY ephemeral client (in-memory, no SQLite dependency)
    # This is the most reliable option for all environments
    # Disable telemetry to prevent posthog capture() log noise
    from chromadb.config import Settings
    
    settings = Settings(
        anonymized_telemetry=False,  # Disable telemetry
        allow_reset=True,
        is_persistent=False
    )
    
    chroma_client = chromadb.EphemeralClient(settings=settings)
    logger.info("[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)")
    logger.info("[ChromaDB] ✅ Telemetry disabled")
    
except Exception as e:
    logger.error(f"[ChromaDB] ❌ EphemeralClient failed: {e}")
    logger.error(f"[ChromaDB] ❌ ChromaDB initialization failed completely")
    logger.error("[ChromaDB] ❌ This is a critical error - ChromaDB must work")
    logger.error("[ChromaDB]")
    logger.error("[ChromaDB] SOLUTIONS:")
    logger.error("[ChromaDB] 1. Reinstall dependencies: pip install --upgrade --force-reinstall chromadb pysqlite3")
    logger.error("[ChromaDB] 2. Check Python version: python --version (should be 3.9+)")
    logger.error("[ChromaDB] 3. Clear pip cache: pip cache purge && pip install -r requirements.txt")
    logger.error("[ChromaDB] 4. For CentOS 9, run: sudo yum install python3.11-devel gcc -y")
    logger.error("[ChromaDB]")
    raise RuntimeError(
        "CRITICAL: ChromaDB EphemeralClient initialization failed. "
        "Please follow the solutions above and try again."
    )

# FAQ Knowledge Base
FAQ_DATA = [
    {
        'question_en': 'What is blood sugar fasting test?',
        'answer_en': 'Fasting blood sugar test measures glucose levels after 8-12 hours of fasting.',
        'category': 'tests',
        'language': 'en',
    },
    {
        'question_en': 'How should I prepare for blood tests?',
        'answer_en': 'Wear comfortable clothes, drink plenty of water, and come early. Fasting may be required for some tests.',
        'category': 'preparation',
        'language': 'en',
    },
    {
        'question_en': 'Can I get home collection?',
        'answer_en': 'Yes, home collection is available in selected areas. Please mention your location.',
        'category': 'booking',
        'language': 'en',
    },
    {
        'question_hi': 'खाली पेट ब्लड शुगर टेस्ट क्या है?',
        'answer_hi': 'खाली पेट ब्लड शुगर टेस्ट 8-12 घंटे के उपवास के बाद ग्लूकोज स्तर को मापता है।',
        'category': 'tests',
        'language': 'hi',
    },
    {
        'question_hi': 'ब्लड टेस्ट के लिए मैं कैसे तैयारी करूं?',
        'answer_hi': 'आरामदायक कपड़े पहनें, खूब पानी पिएं, और जल्दी आएं। कुछ टेस्ट के लिए उपवास की जरूरत हो सकती है।',
        'category': 'preparation',
        'language': 'hi',
    },
    {
        'question_bn': 'রক্ত পরীক্ষার জন্য কীভাবে প্রস্তুত হওয়া উচিত?',
        'answer_bn': 'আরামদায়ক পোশাক পরুন, প্রচুর পানি পান এবং তাড়াতাড়ি আসুন।',
        'category': 'preparation',
        'language': 'bn',
    }
]

# Preparation Rules
PREP_RULES = [
    {
        'rule_en': 'Blood Sugar (BS): 8-10 hours fasting required. Avoid food and drinks except water.',
        'rule_hi': 'ब्लड शुगर (BS): 8-10 घंटे का उपवास आवश्यक है। पानी को छोड़कर खाना और पानीय पदार्थ न लें।',
        'rule_bn': 'রক্ত শর্করা (BS): 8-10 ঘন্টা উপবাস প্রয়োজন। জল ছাড়া খাবার এবং পানীয় এড়িয়ে চলুন।',
        'test_code': 'BS',
        'category': 'fasting',
    },
    {
        'rule_en': 'Lipid Profile: 10 hours fasting required. No food or drinks except water.',
        'rule_hi': 'लिपिड प्रोफाइल: 10 घंटे का उपवास आवश्यक है। पानी को छोड़कर कोई भोजन या पानीय न लें।',
        'rule_bn': 'লিপিড প্রোফাইল: 10 ঘন্টা উপবাস প্রয়োজন। জল ছাড়া খাবার বা পানীয় না করুন।',
        'test_code': 'LIPID',
        'category': 'fasting',
    },
    {
        'rule_en': 'CBC Test: No fasting required. Regular morning collection recommended.',
        'rule_hi': 'सीबीसी टेस्ट: उपवास की आवश्यकता नहीं। नियमित सुबह संग्रह की सिफारिश की जाती है।',
        'rule_bn': 'CBC পরীক্ষা: উপবাস প্রয়োজন নেই। নিয়মিত সকালের সংগ্রহ সুপারিশ করা হয়।',
        'test_code': 'CBC',
        'category': 'general',
    },
    {
        'rule_en': 'TSH Test: Early morning blood collection recommended. No fasting required.',
        'rule_hi': 'TSH टेस्ट: सुबह जल्दी रक्त संग्रह की सिफारिश की जाती है। उपवास की आवश्यकता नहीं।',
        'rule_bn': 'TSH পরীক্ষা: সকালে তাড়াতাড়ি রক্ত সংগ্রহ সুপারিশ করা হয়। উপবাস প্রয়োজন নেই।',
        'test_code': 'TSH',
        'category': 'general',
    },
]

# Intent Examples for NLU
INTENT_EXAMPLES = [
    {
        'text_en': 'I want to book blood sugar test',
        'intent': 'book_test',
        'language': 'en',
        'test_code': 'BS',
    },
    {
        'text_en': 'Show me available slots',
        'intent': 'check_slots',
        'language': 'en',
    },
    {
        'text_en': 'What are your packages?',
        'intent': 'list_packages',
        'language': 'en',
    },
    {
        'text_en': 'Tell me about thyroid test',
        'intent': 'test_info',
        'language': 'en',
        'test_code': 'TSH',
    },
    {
        'text_en': 'I need home collection',
        'intent': 'home_collection',
        'language': 'en',
    },
    {
        'text_hi': 'मुझे ब्लड शुगर टेस्ट बुक करना है',
        'intent': 'book_test',
        'language': 'hi',
        'test_code': 'BS',
    },
    {
        'text_hi': 'उपलब्ध स्लॉट दिखाएं',
        'intent': 'check_slots',
        'language': 'hi',
    },
    {
        'text_hi': 'आपके पैकेज क्या हैं?',
        'intent': 'list_packages',
        'language': 'hi',
    },
    {
        'text_bn': 'আমি ব্লাড শুগার টেস্ট বুক করতে চাই',
        'intent': 'book_test',
        'language': 'bn',
        'test_code': 'BS',
    },
    {
        'text_bn': 'উপলব্ধ স্লট দেখান',
        'intent': 'check_slots',
        'language': 'bn',
    }
]

# Safe Replies for Agent
SAFE_REPLIES = [
    {
        'scenario': 'greeting',
        'reply_en': 'Welcome to Apollo Healthcare. How can I help you today?',
        'reply_hi': 'अपोलो स्वास्थ्यसेवा में आपका स्वागत है। आज मैं आपकी कैसे मदद कर सकता हूँ?',
        'reply_bn': 'Apollo স্বাস্থ্যসেবায় স্বাগতম। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
    },
    {
        'scenario': 'unknown_test',
        'reply_en': 'I did not find that test. Would you like to know about our available tests?',
        'reply_hi': 'मुझे वह टेस्ट नहीं मिला। क्या आप हमारे उपलब्ध टेस्ट के बारे में जानना चाहेंगे?',
        'reply_bn': 'আমি সেই পরীক্ষা খুঁজে পাইনি। আপনি কি আমাদের উপলব্ধ পরীক্ষা সম্পর্কে জানতে চান?',
    },
    {
        'scenario': 'invalid_phone',
        'reply_en': 'Please provide a valid mobile number. It should be a 10-digit number.',
        'reply_hi': 'कृपया एक वैध मोबाइल नंबर प्रदान करें। यह एक 10 अंकों की संख्या होनी चाहिए।',
        'reply_bn': 'অনুগ্রহ করে একটি বৈধ মোবাইল নম্বর প্রদান করুন। এটি 10 অঙ্কের সংখ্যা হওয়া উচিত।',
    },
    {
        'scenario': 'confirm_booking',
        'reply_en': 'Your booking is confirmed. Your booking reference is {ref}. You will receive an SMS shortly.',
        'reply_hi': 'आपकी बुकिंग की पुष्टि हो गई है। आपका बुकिंग संदर्भ {ref} है।',
        'reply_bn': 'আপনার বুকিং নিশ্চিত হয়েছে। আপনার বুকিং রেফারেন্স {ref}।',
    },
]


class VectorDatabase:
    """Manages vector database operations"""
    
    @staticmethod
    def initialize_collections() -> None:
        """Initialize ChromaDB collections"""
        try:
            VectorDatabase._get_or_create_collection("tests")
            VectorDatabase._get_or_create_collection("packages")
            VectorDatabase._get_or_create_collection("prep_rules")
            VectorDatabase._get_or_create_collection("faq")
            VectorDatabase._get_or_create_collection("intent_examples")
            VectorDatabase._get_or_create_collection("safe_replies")
            
            logger.info("✓ ChromaDB collections initialized")
        except Exception as e:
            logger.error(f"ChromaDB initialization error: {e}")
    
    @staticmethod
    def _get_or_create_collection(name: str):
        """Get or create a collection"""
        try:
            return chroma_client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"}
            )
        except Exception as e:
            logger.warning(f"Could not get/create collection {name}: {e}")
            return None
    
    @staticmethod
    def add_test_document(
        test_id: int,
        test_code: str,
        name: str,
        description: str,
        aliases: List[str],
        language: str,
        tenant_id: int,
    ) -> None:
        """Add test document to vector DB"""
        try:
            collection = chroma_client.get_collection("tests")
            
            doc_id = f"test_{test_id}_{language}"
            text = f"{name}. {description}. Also known as: {', '.join(aliases)}"
            
            collection.add(
                ids=[doc_id],
                documents=[text],
                metadatas=[{
                    "test_id": test_id,
                    "test_code": test_code,
                    "language": language,
                    "tenant_id": tenant_id,
                    "type": "test",
                }],
            )
        except Exception as e:
            logger.error(f"Error adding test document: {e}")
    
    @staticmethod
    def search_tests(
        query: str,
        language: str,
        tenant_id: int,
        n_results: int = 5,
    ) -> List[Dict]:
        """Search for tests using semantic similarity"""
        try:
            collection = chroma_client.get_collection("tests")
            
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={
                    "$and": [
                        {"language": {"$eq": language}},
                        {"tenant_id": {"$eq": tenant_id}},
                    ]
                },
            )
            
            if not results or not results.get('ids'):
                return []
            
            matches = []
            for i, doc_id in enumerate(results['ids'][0]):
                matches.append({
                    'test_id': results['metadatas'][0][i]['test_id'],
                    'test_code': results['metadatas'][0][i]['test_code'],
                    'distance': results['distances'][0][i] if 'distances' in results else 0,
                    'score': 1 - (results['distances'][0][i] if 'distances' in results else 0),
                })
            
            return matches
        except Exception as e:
            logger.error(f"Error searching tests: {e}")
            return []
    
    @staticmethod
    def add_package_document(
        package_id: int,
        package_code: str,
        name: str,
        description: str,
        language: str,
        tenant_id: int,
    ) -> None:
        """Add package document to vector DB"""
        try:
            collection = chroma_client.get_collection("packages")
            
            doc_id = f"package_{package_id}_{language}"
            
            collection.add(
                ids=[doc_id],
                documents=[description],
                metadatas=[{
                    "package_id": package_id,
                    "package_code": package_code,
                    "name": name,
                    "language": language,
                    "tenant_id": tenant_id,
                    "type": "package",
                }],
            )
        except Exception as e:
            logger.error(f"Error adding package document: {e}")
    
    @staticmethod
    def search_packages(
        query: str,
        language: str,
        tenant_id: int,
        n_results: int = 5,
    ) -> List[Dict]:
        """Search for packages using semantic similarity"""
        try:
            collection = chroma_client.get_collection("packages")
            
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={
                    "$and": [
                        {"language": {"$eq": language}},
                        {"tenant_id": {"$eq": tenant_id}},
                    ]
                },
            )
            
            if not results or not results.get('ids'):
                return []
            
            matches = []
            for i, doc_id in enumerate(results['ids'][0]):
                matches.append({
                    'package_id': results['metadatas'][0][i]['package_id'],
                    'package_code': results['metadatas'][0][i]['package_code'],
                    'name': results['metadatas'][0][i]['name'],
                    'score': 1 - (results['distances'][0][i] if 'distances' in results else 0),
                })
            
            return matches
        except Exception as e:
            logger.error(f"Error searching packages: {e}")
            return []

    @staticmethod
    def _add_faq_documents() -> None:
        """Add FAQ documents to vector DB"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="faq",
                metadata={"hnsw:space": "cosine"}
            )
            
            for idx, faq in enumerate(FAQ_DATA):
                question_key = f"question_{faq['language']}"
                answer_key = f"answer_{faq['language']}"
                
                if question_key in faq:
                    doc_id = f"faq_{idx}_{faq['language']}"
                    text = f"{faq[question_key]} {faq[answer_key]}"
                    
                    collection.add(
                        ids=[doc_id],
                        documents=[text],
                        metadatas=[{
                            'type': 'faq',
                            'category': faq.get('category'),
                            'language': faq['language'],
                        }],
                    )
            
            logger.info(f"✓ Added {len(FAQ_DATA)} FAQ documents to vector DB")
        except Exception as e:
            logger.error(f"Error adding FAQ documents: {e}")

    @staticmethod
    def _add_prep_rules() -> None:
        """Add preparation rules to vector DB"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="prep_rules",
                metadata={"hnsw:space": "cosine"}
            )
            
            for idx, rule in enumerate(PREP_RULES):
                for lang in ['en', 'hi', 'bn']:
                    rule_key = f"rule_{lang}"
                    if rule_key in rule:
                        doc_id = f"prep_{idx}_{lang}"
                        
                        collection.add(
                            ids=[doc_id],
                            documents=[rule[rule_key]],
                            metadatas=[{
                                'type': 'prep_rule',
                                'test_code': rule.get('test_code'),
                                'category': rule.get('category'),
                                'language': lang,
                            }],
                        )
            
            logger.info(f"✓ Added {len(PREP_RULES) * 3} preparation rules to vector DB")
        except Exception as e:
            logger.error(f"Error adding prep rules: {e}")

    @staticmethod
    def _add_intent_examples() -> None:
        """Add intent examples for NLU to vector DB"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="intent_examples",
                metadata={"hnsw:space": "cosine"}
            )
            
            for idx, example in enumerate(INTENT_EXAMPLES):
                text_key = f"text_{example['language']}"
                if text_key in example:
                    doc_id = f"intent_{idx}_{example['language']}"
                    
                    collection.add(
                        ids=[doc_id],
                        documents=[example[text_key]],
                        metadatas=[{
                            'type': 'intent_example',
                            'intent': example.get('intent'),
                            'test_code': example.get('test_code'),
                            'language': example['language'],
                        }],
                    )
            
            logger.info(f"✓ Added {len(INTENT_EXAMPLES)} intent examples to vector DB")
        except Exception as e:
            logger.error(f"Error adding intent examples: {e}")

    @staticmethod
    def _add_safe_replies() -> None:
        """Add safe replies for agent responses to vector DB"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="safe_replies",
                metadata={"hnsw:space": "cosine"}
            )
            
            for idx, reply in enumerate(SAFE_REPLIES):
                for lang in ['en', 'hi', 'bn']:
                    reply_key = f"reply_{lang}"
                    if reply_key in reply:
                        doc_id = f"reply_{idx}_{lang}"
                        
                        collection.add(
                            ids=[doc_id],
                            documents=[reply[reply_key]],
                            metadatas=[{
                                'type': 'safe_reply',
                                'scenario': reply.get('scenario'),
                                'language': lang,
                            }],
                        )
            
            logger.info(f"✓ Added {len(SAFE_REPLIES) * 3} safe replies to vector DB")
        except Exception as e:
            logger.error(f"Error adding safe replies: {e}")

    @staticmethod
    def search_faq(query: str, language: str, n_results: int = 3) -> List[Dict]:
        """Search FAQ documents"""
        try:
            collection = chroma_client.get_collection("faq")
            
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={"language": {"$eq": language}},
            )
            
            if not results or not results.get('ids'):
                return []
            
            matches = []
            for i, doc_id in enumerate(results['ids'][0]):
                matches.append({
                    'category': results['metadatas'][0][i].get('category'),
                    'score': 1 - (results['distances'][0][i] if 'distances' in results else 0),
                })
            
            return matches
        except Exception as e:
            logger.error(f"Error searching FAQ: {e}")
            return []

    @staticmethod
    def search_prep_rules(test_code: str, language: str, n_results: int = 1) -> List[Dict]:
        """Search preparation rules for a test"""
        try:
            collection = chroma_client.get_collection("prep_rules")
            
            results = collection.query(
                query_texts=[f"{test_code} preparation"],
                n_results=n_results,
                where={
                    "$and": [
                        {"language": {"$eq": language}},
                        {"test_code": {"$eq": test_code}},
                    ]
                },
            )
            
            if not results or not results.get('ids'):
                return []
            
            return results
        except Exception as e:
            logger.error(f"Error searching prep rules: {e}")
            return []

    @staticmethod
    def search_intent(user_input: str, language: str, n_results: int = 3) -> List[Dict]:
        """Search for similar intents"""
        try:
            collection = chroma_client.get_collection("intent_examples")
            
            results = collection.query(
                query_texts=[user_input],
                n_results=n_results,
                where={"language": {"$eq": language}},
            )
            
            if not results or not results.get('ids'):
                return []
            
            matches = []
            for i, doc_id in enumerate(results['ids'][0]):
                matches.append({
                    'intent': results['metadatas'][0][i].get('intent'),
                    'score': 1 - (results['distances'][0][i] if 'distances' in results else 0),
                    'test_code': results['metadatas'][0][i].get('test_code'),
                })
            
            return matches
        except Exception as e:
            logger.error(f"Error searching intents: {e}")
            return []

    @staticmethod
    def get_safe_reply(scenario: str, language: str) -> Optional[str]:
        """Get a safe reply for a scenario"""
        try:
            collection = chroma_client.get_collection("safe_replies")
            
            results = collection.query(
                query_texts=[scenario],
                n_results=1,
                where={
                    "$and": [
                        {"language": {"$eq": language}},
                        {"scenario": {"$eq": scenario}},
                    ]
                },
            )
            
            if results and results.get('documents'):
                return results['documents'][0][0]
            
            return None
        except Exception as e:
            logger.error(f"Error getting safe reply: {e}")
            return None

    @staticmethod
    def semantic_search(
        query: str,
        collection_names: Optional[List[str]] = None,
        language: str = 'en',
        tenant_id: Optional[int] = None,
        n_results: int = 5,
    ) -> List[Dict]:
        """
        🔥 UNIFIED SEMANTIC SEARCH across multiple collections
        Perfect for LLM queries - searches all relevant data at once
        
        Args:
            query: User query or question
            collection_names: List of collections to search (default: all)
            language: Language code ('en', 'hi', 'bn')
            tenant_id: Optional tenant ID filter
            n_results: Number of results per collection
        
        Returns:
            Combined ranked results with metadata
        """
        if collection_names is None:
            collection_names = ["tests", "packages", "faq"]
        
        all_results = []
        
        for collection_name in collection_names:
            try:
                collection = chroma_client.get_collection(collection_name)
                
                # Build where filter
                where_filter = {"language": {"$eq": language}}
                if tenant_id is not None and collection_name in ["tests", "packages"]:
                    where_filter = {
                        "$and": [
                            {"language": {"$eq": language}},
                            {"tenant_id": {"$eq": tenant_id}},
                        ]
                    }
                
                results = collection.query(
                    query_texts=[query],
                    n_results=n_results,
                    where=where_filter if isinstance(where_filter, dict) and len(where_filter) > 1 or (isinstance(where_filter, dict) and len(where_filter) == 1 and "$and" not in where_filter) else None if collection_name not in ["tests", "packages"] else where_filter,
                )
                
                if results and results.get('ids') and len(results['ids']) > 0:
                    for i, doc_id in enumerate(results['ids'][0]):
                        metadata = results['metadatas'][0][i] if i < len(results['metadatas'][0]) else {}
                        score = 1 - (results['distances'][0][i] if 'distances' in results and i < len(results['distances'][0]) else 0)
                        
                        all_results.append({
                            'collection': collection_name,
                            'doc_id': doc_id,
                            'score': score,
                            'document': results['documents'][0][i] if i < len(results['documents'][0]) else '',
                            'metadata': metadata,
                        })
            
            except Exception as e:
                logger.warning(f"Error searching {collection_name}: {e}")
                continue
        
        # Sort by score (descending)
        all_results.sort(key=lambda x: x['score'], reverse=True)
        
        return all_results[:n_results * 2]  # Return top results across all collections

    @staticmethod
    def search_knowledge_base(
        query: str,
        language: str = 'en',
        tenant_id: Optional[int] = None,
    ) -> Dict:
        """
        🔥 LLM-FRIENDLY KNOWLEDGE BASE SEARCH
        Returns structured data perfect for LLM context injection
        
        Args:
            query: User question or intent
            language: Language code
            tenant_id: Tenant ID for filtering
        
        Returns:
            Dict with organized results:
            {
                'tests': [...],
                'packages': [...],
                'faqs': [...],
                'general_info': '...',
            }
        """
        result = {
            'query': query,
            'language': language,
            'tests': [],
            'packages': [],
            'faqs': [],
        }
        
        try:
            # Search tests
            test_results = VectorDatabase.search_tests(
                query=query,
                language=language,
                tenant_id=tenant_id if tenant_id else 1,
                n_results=3,
            )
            result['tests'] = test_results
            
            # Search packages
            package_results = VectorDatabase.search_packages(
                query=query,
                language=language,
                tenant_id=tenant_id if tenant_id else 1,
                n_results=3,
            )
            result['packages'] = package_results
            
            # Search FAQs
            faq_results = VectorDatabase.search_faq(
                query=query,
                language=language,
                n_results=3,
            )
            result['faqs'] = faq_results
            
            return result
        
        except Exception as e:
            logger.error(f"Error in knowledge base search: {e}")
            return result
