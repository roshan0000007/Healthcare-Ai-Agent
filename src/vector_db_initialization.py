"""
🔥 COMPREHENSIVE VECTOR DATABASE INITIALIZATION
Loads all healthcare data from MySQL into ChromaDB with embeddings
Enables LLM to process queries using both vector DB (semantic) and MySQL (relational) data
"""

import logging
import numpy as np
from typing import List, Dict, Optional
from src.vector_db import VectorDatabase, chroma_client, embedding_model, bm25_indexes
from src.models import db, Tenant, Test, Package, Booking, Lead
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

class VectorDatabaseInitializer:
    """Initializes ChromaDB with all healthcare data from MySQL"""
    
    @staticmethod
    def initialize_all_collections() -> bool:
        """
        🔥 MAIN INITIALIZATION FLOW
        1. Create all collections
        2. Load tests from MySQL
        3. Load packages from MySQL
        4. Load FAQ data
        5. Build BM25 indexes
        
        Returns:
            bool: True if successful
        """
        try:
            logger.info("\n" + "=" * 80)
            logger.info("🚀 VECTOR DATABASE INITIALIZATION")
            logger.info("=" * 80)
            
            # Step 1: Initialize base collections
            logger.info("\n📦 Step 1: Creating base collections...")
            VectorDatabaseInitializer._create_base_collections()
            
            # Step 2: Load tests from MySQL
            logger.info("\n📚 Step 2: Loading tests from MySQL...")
            test_count = VectorDatabaseInitializer._load_tests_from_mysql()
            
            # Step 3: Load packages from MySQL
            logger.info("\n📦 Step 3: Loading packages from MySQL...")
            package_count = VectorDatabaseInitializer._load_packages_from_mysql()
            
            # Step 4: Load FAQ data
            logger.info("\n❓ Step 4: Loading FAQ data...")
            faq_count = VectorDatabaseInitializer._load_faq_data()
            
            # Step 5: Load services and diagnostics
            logger.info("\n🏥 Step 5: Loading healthcare services...")
            service_count = VectorDatabaseInitializer._load_healthcare_services()
            
            # Step 6: Load intent examples
            logger.info("\n🎯 Step 6: Loading intent examples...")
            intent_count = VectorDatabaseInitializer._load_intent_examples()
            
            # Step 7: Load preparation rules
            logger.info("\n📋 Step 7: Loading preparation rules...")
            prep_count = VectorDatabaseInitializer._load_prep_rules()
            
            logger.info("\n" + "=" * 80)
            logger.info("✅ VECTOR DATABASE INITIALIZATION COMPLETE")
            logger.info("=" * 80)
            logger.info(f"  📊 Summary:")
            logger.info(f"     • Tests: {test_count}")
            logger.info(f"     • Packages: {package_count}")
            logger.info(f"     • FAQs: {faq_count}")
            logger.info(f"     • Services: {service_count}")
            logger.info(f"     • Intents: {intent_count}")
            logger.info(f"     • Prep Rules: {prep_count}")
            logger.info(f"     • TOTAL: {test_count + package_count + faq_count + service_count + intent_count + prep_count}")
            logger.info("=" * 80 + "\n")
            
            return True
        
        except Exception as e:
            logger.error(f"❌ Vector Database Initialization Failed: {e}", exc_info=True)
            return False
    
    @staticmethod
    def _create_base_collections() -> None:
        """Create all ChromaDB collections with proper metadata"""
        collections_to_create = [
            ('tests', {'hnsw:space': 'cosine'}),
            ('packages', {'hnsw:space': 'cosine'}),
            ('services', {'hnsw:space': 'cosine'}),
            ('faq', {'hnsw:space': 'cosine'}),
            ('intent_examples', {'hnsw:space': 'cosine'}),
            ('prep_rules', {'hnsw:space': 'cosine'}),
            ('diagnostics', {'hnsw:space': 'cosine'}),
            ('safe_replies', {'hnsw:space': 'cosine'}),
        ]
        
        for col_name, metadata in collections_to_create:
            try:
                chroma_client.get_or_create_collection(
                    name=col_name,
                    metadata=metadata
                )
                logger.info(f"  ✅ Collection '{col_name}' created")
            except Exception as e:
                logger.warning(f"  ⚠️  Collection '{col_name}' error: {e}")
    
    @staticmethod
    def _load_tests_from_mysql() -> int:
        """Load all tests from MySQL and populate vector DB"""
        try:
            from src.app import app
            
            with app.app_context():
                tests = Test.query.all()
                
                if not tests:
                    logger.warning("  ⚠️  No tests found in MySQL")
                    return 0
                
                collection = chroma_client.get_collection("tests")
                
                test_count = 0
                for test in tests:
                    try:
                        for language in ['en', 'hi', 'bn']:
                            # Get test name and description based on language
                            if language == 'en':
                                name = getattr(test, 'name_en', 'Test')
                                desc = getattr(test, 'description_en', '')
                            elif language == 'hi':
                                name = getattr(test, 'name_hi', getattr(test, 'name_en', 'Test'))
                                desc = getattr(test, 'description_hi', '')
                            else:  # bn
                                name = getattr(test, 'name_bn', getattr(test, 'name_en', 'Test'))
                                desc = getattr(test, 'description_bn', '')
                            
                            # Build document text
                            text = f"{name}. {desc}. Code: {test.code}. Fasting: {test.fasting_hours if getattr(test, 'fasting_hours', None) else 'Not Required'}."
                            
                            # Get embeddings
                            embeddings = VectorDatabaseInitializer._get_embeddings([text])
                            
                            # Add to collection
                            collection.add(
                                ids=[f"test_{test.id}_{language}"],
                                documents=[text],
                                embeddings=embeddings.tolist() if embeddings is not None else None,
                                metadatas=[{
                                    'type': 'test',
                                    'test_id': test.id,
                                    'code': test.code,
                                    'name': name,
                                    'language': language,
                                    'tenant_id': getattr(test, 'tenant_id', 1),
                                    'fasting_required': getattr(test, 'fasting_hours', 0) > 0,
                                }]
                            )
                            test_count += 1
                    
                    except Exception as e:
                        logger.warning(f"  ⚠️  Error loading test {test.id}: {e}")
                        continue
                
                # Build BM25 index
                all_docs = [f"{t.name_en}. {getattr(t, 'description_en', '')}" for t in tests]
                VectorDatabase._build_bm25_index(all_docs, "tests")
                
                logger.info(f"  ✅ Loaded {test_count} tests (multilingual)")
                return test_count
        
        except Exception as e:
            logger.error(f"  ❌ Error loading tests: {e}")
            return 0
    
    @staticmethod
    def _load_packages_from_mysql() -> int:
        """Load all packages from MySQL and populate vector DB"""
        try:
            from src.app import app
            
            with app.app_context():
                packages = Package.query.all()
                
                if not packages:
                    logger.warning("  ⚠️  No packages found in MySQL")
                    return 0
                
                collection = chroma_client.get_collection("packages")
                
                package_count = 0
                for package in packages:
                    try:
                        for language in ['en', 'hi', 'bn']:
                            # Get package description based on language
                            if language == 'en':
                                desc = getattr(package, 'desc_en', 'Package')
                            elif language == 'hi':
                                desc = getattr(package, 'desc_hi', getattr(package, 'desc_en', 'Package'))
                            else:  # bn
                                desc = getattr(package, 'desc_bn', getattr(package, 'desc_en', 'Package'))
                            
                            # Build document text
                            text = f"{package.name}. {desc}. Price: {package.price}."
                            
                            # Get embeddings
                            embeddings = VectorDatabaseInitializer._get_embeddings([text])
                            
                            # Add to collection
                            collection.add(
                                ids=[f"package_{package.id}_{language}"],
                                documents=[text],
                                embeddings=embeddings.tolist() if embeddings is not None else None,
                                metadatas=[{
                                    'type': 'package',
                                    'package_id': package.id,
                                    'code': package.code,
                                    'name': package.name,
                                    'price': float(package.price),
                                    'language': language,
                                    'tenant_id': getattr(package, 'tenant_id', 1),
                                }]
                            )
                            package_count += 1
                    
                    except Exception as e:
                        logger.warning(f"  ⚠️  Error loading package {package.id}: {e}")
                        continue
                
                # Build BM25 index
                all_docs = [f"{p.name}. {getattr(p, 'desc_en', '')}" for p in packages]
                VectorDatabase._build_bm25_index(all_docs, "packages")
                
                logger.info(f"  ✅ Loaded {package_count} packages (multilingual)")
                return package_count
        
        except Exception as e:
            logger.error(f"  ❌ Error loading packages: {e}")
            return 0
    
    @staticmethod
    def _load_faq_data() -> int:
        """Load FAQ data with multilingual support"""
        try:
            from src.vector_db import FAQ_DATA
            
            collection = chroma_client.get_collection("faq")
            faq_count = 0
            all_docs = []
            
            for idx, faq in enumerate(FAQ_DATA):
                try:
                    language = faq.get('language', 'en')
                    q_key = f"question_{language}"
                    a_key = f"answer_{language}"
                    
                    if q_key in faq and a_key in faq:
                        text = f"{faq[q_key]} {faq[a_key]}"
                        all_docs.append(text)
                        
                        # Get embeddings
                        embeddings = VectorDatabaseInitializer._get_embeddings([text])
                        
                        collection.add(
                            ids=[f"faq_{idx}_{language}"],
                            documents=[text],
                            embeddings=embeddings.tolist() if embeddings is not None else None,
                            metadatas=[{
                                'type': 'faq',
                                'category': faq.get('category', 'general'),
                                'language': language,
                            }]
                        )
                        faq_count += 1
                
                except Exception as e:
                    logger.warning(f"  ⚠️  Error loading FAQ {idx}: {e}")
                    continue
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "faq")
            
            logger.info(f"  ✅ Loaded {faq_count} FAQ documents")
            return faq_count
        
        except Exception as e:
            logger.error(f"  ❌ Error loading FAQ: {e}")
            return 0
    
    @staticmethod
    def _load_healthcare_services() -> int:
        """Load healthcare services data"""
        try:
            from src.vector_db import HEALTHCARE_SERVICES
            
            collection = chroma_client.get_collection("services")
            service_count = 0
            all_docs = []
            
            for service_id, service_data in HEALTHCARE_SERVICES.items():
                try:
                    for language in ['en', 'hi', 'bn']:
                        name_key = f"name_{language}"
                        desc_key = f"description_{language}"
                        
                        name = service_data.get(name_key, 'Service')
                        desc = service_data.get(desc_key, '')
                        
                        text = f"{name}. {desc}"
                        all_docs.append(text)
                        
                        # Get embeddings
                        embeddings = VectorDatabaseInitializer._get_embeddings([text])
                        
                        collection.add(
                            ids=[f"service_{service_id}_{language}"],
                            documents=[text],
                            embeddings=embeddings.tolist() if embeddings is not None else None,
                            metadatas=[{
                                'type': 'service',
                                'service_id': service_id,
                                'name': name,
                                'language': language,
                            }]
                        )
                        service_count += 1
                
                except Exception as e:
                    logger.warning(f"  ⚠️  Error loading service {service_id}: {e}")
                    continue
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "services")
            
            logger.info(f"  ✅ Loaded {service_count} healthcare services (multilingual)")
            return service_count
        
        except Exception as e:
            logger.error(f"  ❌ Error loading healthcare services: {e}")
            return 0
    
    @staticmethod
    def _load_intent_examples() -> int:
        """Load intent examples for NLU"""
        try:
            from src.vector_db import INTENT_EXAMPLES
            
            collection = chroma_client.get_collection("intent_examples")
            intent_count = 0
            all_docs = []
            
            for idx, example in enumerate(INTENT_EXAMPLES):
                try:
                    language = example.get('language', 'en')
                    text_key = f"text_{language}"
                    
                    if text_key in example:
                        text = example[text_key]
                        all_docs.append(text)
                        
                        # Get embeddings
                        embeddings = VectorDatabaseInitializer._get_embeddings([text])
                        
                        collection.add(
                            ids=[f"intent_{idx}_{language}"],
                            documents=[text],
                            embeddings=embeddings.tolist() if embeddings is not None else None,
                            metadatas=[{
                                'type': 'intent',
                                'intent': example.get('intent', 'general'),
                                'service': example.get('service', 'general_info'),
                                'language': language,
                            }]
                        )
                        intent_count += 1
                
                except Exception as e:
                    logger.warning(f"  ⚠️  Error loading intent example {idx}: {e}")
                    continue
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "intent_examples")
            
            logger.info(f"  ✅ Loaded {intent_count} intent examples")
            return intent_count
        
        except Exception as e:
            logger.error(f"  ❌ Error loading intent examples: {e}")
            return 0
    
    @staticmethod
    def _load_prep_rules() -> int:
        """Load test preparation rules"""
        try:
            collection = chroma_client.get_collection("prep_rules")
            prep_count = 0
            all_docs = []
            
            # Sample preparation rules (extend as needed)
            prep_rules = [
                {
                    'code': 'BS',
                    'rule_en': 'Blood Sugar (Fasting): 8-10 hours fasting required. No food or drinks except water.',
                    'rule_hi': 'ब्लड शुगर (खाली पेट): 8-10 घंटे का उपवास आवश्यक। पानी को छोड़कर कोई खाना या पानीय न लें।',
                    'rule_bn': 'রক্ত শর্করা (ফাস্টিং): 8-10 ঘন্টা উপবাস প্রয়োজন। জল ছাড়া খাবার বা পানীয় না করুন।',
                },
                {
                    'code': 'LIPID',
                    'rule_en': 'Lipid Profile: 10-12 hours fasting required. No food or drinks.',
                    'rule_hi': 'लिपिड प्रोफाइल: 10-12 घंटे का उपवास आवश्यक।',
                    'rule_bn': 'লিপিড প্রোফাইল: 10-12 ঘন্টা উপবাস প্রয়োজন।',
                },
                {
                    'code': 'CBC',
                    'rule_en': 'CBC Test: No fasting required. Regular morning collection recommended.',
                    'rule_hi': 'सीबीसी टेस्ट: उपवास की आवश्यकता नहीं। नियमित सुबह संग्रह की सिफारिश।',
                    'rule_bn': 'CBC পরীক্ষা: উপবাস প্রয়োজন নেই। নিয়মিত সকালের সংগ্রহ সুপারিশ করা হয়।',
                },
                {
                    'code': 'TSH',
                    'rule_en': 'Thyroid Profile: Early morning collection recommended. No fasting required.',
                    'rule_hi': 'थायराइड प्रोफाइल: सुबह जल्दी संग्रह की सिफारिश। उपवास की आवश्यकता नहीं।',
                    'rule_bn': 'থাইরয়েড প্রোফাইল: সকালে তাড়াতাড়ি সংগ্রহ সুপারিশ করা হয়। উপবাস প্রয়োজন নেই।',
                },
            ]
            
            for rule in prep_rules:
                try:
                    for language in ['en', 'hi', 'bn']:
                        rule_key = f"rule_{language}"
                        if rule_key in rule:
                            text = rule[rule_key]
                            all_docs.append(text)
                            
                            # Get embeddings
                            embeddings = VectorDatabaseInitializer._get_embeddings([text])
                            
                            collection.add(
                                ids=[f"prep_{rule['code']}_{language}"],
                                documents=[text],
                                embeddings=embeddings.tolist() if embeddings is not None else None,
                                metadatas=[{
                                    'type': 'prep_rule',
                                    'test_code': rule['code'],
                                    'language': language,
                                }]
                            )
                            prep_count += 1
                
                except Exception as e:
                    logger.warning(f"  ⚠️  Error loading prep rule {rule['code']}: {e}")
                    continue
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "prep_rules")
            
            logger.info(f"  ✅ Loaded {prep_count} preparation rules")
            return prep_count
        
        except Exception as e:
            logger.error(f"  ❌ Error loading preparation rules: {e}")
            return 0
    
    @staticmethod
    def _get_embeddings(texts: List[str]) -> Optional[np.ndarray]:
        """Get embeddings using sentence-transformers (multilingual)"""
        try:
            if embedding_model is None:
                logger.warning("  ⚠️  Embedding model not loaded")
                return np.zeros((len(texts), 384))
            
            embeddings = embedding_model.encode(
                texts,
                show_progress_bar=False,
                convert_to_numpy=True
            )
            return embeddings
        
        except Exception as e:
            logger.warning(f"  ⚠️  Embedding error: {e}")
            return np.zeros((len(texts), 384))


class MySQLToVectorDBSync:
    """Syncs MySQL data into Vector Database for real-time updates"""
    
    @staticmethod
    def sync_all_data() -> Dict:
        """
        🔥 SYNC FUNCTION: Real-time synchronization of MySQL data to Vector DB
        Call this during app startup or periodically to keep vector DB updated
        
        Returns:
            Dict with sync statistics
        """
        try:
            from src.app import app
            
            logger.info("\n" + "=" * 80)
            logger.info("🔄 MYSQL ↔ VECTOR DB SYNCHRONIZATION")
            logger.info("=" * 80)
            
            sync_stats = {
                'tests_synced': 0,
                'packages_synced': 0,
                'tests_errors': 0,
                'packages_errors': 0,
                'timestamp': str(__import__('datetime').datetime.now()),
            }
            
            with app.app_context():
                # Sync tests
                logger.info("\n📚 Syncing Tests from MySQL → Vector DB...")
                try:
                    tests = Test.query.all()
                    for test in tests:
                        try:
                            MySQLToVectorDBSync._sync_test_to_vector_db(test)
                            sync_stats['tests_synced'] += 1
                        except Exception as e:
                            sync_stats['tests_errors'] += 1
                            logger.warning(f"  ⚠️ Error syncing test {test.id}: {e}")
                    
                    logger.info(f"  ✅ Synced {sync_stats['tests_synced']} tests")
                except Exception as e:
                    logger.error(f"  ❌ Error during test sync: {e}")
                
                # Sync packages
                logger.info("\n📦 Syncing Packages from MySQL → Vector DB...")
                try:
                    packages = Package.query.all()
                    for package in packages:
                        try:
                            MySQLToVectorDBSync._sync_package_to_vector_db(package)
                            sync_stats['packages_synced'] += 1
                        except Exception as e:
                            sync_stats['packages_errors'] += 1
                            logger.warning(f"  ⚠️ Error syncing package {package.id}: {e}")
                    
                    logger.info(f"  ✅ Synced {sync_stats['packages_synced']} packages")
                except Exception as e:
                    logger.error(f"  ❌ Error during package sync: {e}")
            
            logger.info("\n" + "=" * 80)
            logger.info("✅ SYNC COMPLETE")
            logger.info("=" * 80)
            logger.info(f"  📊 Summary:")
            logger.info(f"     • Tests synced: {sync_stats['tests_synced']}")
            logger.info(f"     • Packages synced: {sync_stats['packages_synced']}")
            if sync_stats['tests_errors'] > 0:
                logger.warning(f"     • Test errors: {sync_stats['tests_errors']}")
            if sync_stats['packages_errors'] > 0:
                logger.warning(f"     • Package errors: {sync_stats['packages_errors']}")
            logger.info("=" * 80 + "\n")
            
            return sync_stats
        
        except Exception as e:
            logger.error(f"❌ Sync failed: {e}", exc_info=True)
            return {'error': str(e)}
    
    @staticmethod
    def _sync_test_to_vector_db(test) -> None:
        """Sync a single test to vector DB"""
        collection = chroma_client.get_collection("tests")
        
        for language in ['en', 'hi', 'bn']:
            # Get test name and description - use getattr for safe access
            if language == 'en':
                name = getattr(test, 'name_en', 'Test')
                desc = getattr(test, 'description_en', '')
            elif language == 'hi':
                name = getattr(test, 'name_hi', getattr(test, 'name_en', 'Test'))
                desc = getattr(test, 'description_hi', '')
            else:
                name = getattr(test, 'name_bn', getattr(test, 'name_en', 'Test'))
                desc = getattr(test, 'description_bn', '')
            
            text = f"{name}. {desc}. Code: {getattr(test, 'code', 'N/A')}."
            embeddings = VectorDatabaseInitializer._get_embeddings([text])
            
            collection.upsert(
                ids=[f"test_{test.id}_{language}"],
                documents=[text],
                embeddings=embeddings.tolist() if embeddings is not None else None,
                metadatas=[{
                    'type': 'test',
                    'test_id': test.id,
                    'code': getattr(test, 'code', 'N/A'),
                    'name': name,
                    'language': language,
                    'tenant_id': getattr(test, 'tenant_id', 1),
                }]
            )
    
    @staticmethod
    def _sync_package_to_vector_db(package) -> None:
        """Sync a single package to vector DB"""
        collection = chroma_client.get_collection("packages")
        
        for language in ['en', 'hi', 'bn']:
            # Get package description - use getattr for safe access
            if language == 'en':
                desc = getattr(package, 'desc_en', 'Package')
            elif language == 'hi':
                desc = getattr(package, 'desc_hi', getattr(package, 'desc_en', 'Package'))
            else:
                desc = getattr(package, 'desc_bn', getattr(package, 'desc_en', 'Package'))
            
            text = f"{getattr(package, 'name', 'Package')}. {desc}. Price: {getattr(package, 'price', 'N/A')}."
            embeddings = VectorDatabaseInitializer._get_embeddings([text])
            
            collection.upsert(
                ids=[f"package_{package.id}_{language}"],
                documents=[text],
                embeddings=embeddings.tolist() if embeddings is not None else None,
                metadatas=[{
                    'type': 'package',
                    'package_id': package.id,
                    'code': getattr(package, 'code', 'N/A'),
                    'name': getattr(package, 'name', 'Package'),
                    'price': float(getattr(package, 'price', 0)),
                    'language': language,
                    'tenant_id': getattr(package, 'tenant_id', 1),
                }]
            )
    
    @staticmethod
    def sync_test(test_id: int) -> bool:
        """Sync a specific test by ID"""
        try:
            from src.app import app
            
            with app.app_context():
                test = Test.query.get(test_id)
                if test:
                    MySQLToVectorDBSync._sync_test_to_vector_db(test)
                    logger.info(f"✅ Test {test_id} synced to vector DB")
                    return True
                else:
                    logger.warning(f"⚠️ Test {test_id} not found in MySQL")
                    return False
        except Exception as e:
            logger.error(f"❌ Error syncing test {test_id}: {e}")
            return False
    
    @staticmethod
    def sync_package(package_id: int) -> bool:
        """Sync a specific package by ID"""
        try:
            from src.app import app
            
            with app.app_context():
                package = Package.query.get(package_id)
                if package:
                    MySQLToVectorDBSync._sync_package_to_vector_db(package)
                    logger.info(f"✅ Package {package_id} synced to vector DB")
                    return True
                else:
                    logger.warning(f"⚠️ Package {package_id} not found in MySQL")
                    return False
        except Exception as e:
            logger.error(f"❌ Error syncing package {package_id}: {e}")
            return False


class VectorDatabaseQueryEngine:
    """LLM-friendly query engine for vector DB and MySQL"""
    
    @staticmethod
    def search_knowledge_base(
        query: str,
        language: str = 'en',
        tenant_id: int = 1,
    ) -> Dict:
        """
        🔥 UNIFIED SEARCH: Combines vector DB (semantic) + MySQL (relational)
        Perfect for LLM context injection
        """
        result = {
            'query': query,
            'language': language,
            'tests': [],
            'packages': [],
            'faqs': [],
            'services': [],
        }
        
        try:
            # 1. Semantic search in vector DB
            logger.debug(f"[QueryEngine] Searching knowledge base for: '{query}'")
            
            # Search tests
            test_results = VectorDatabase.search_tests(
                query=query,
                language=language,
                n_results=3
            )
            result['tests'] = test_results
            
            # Search packages
            package_results = VectorDatabase.search_packages(
                query=query,
                language=language,
                n_results=3
            )
            result['packages'] = package_results
            
            # Search FAQ
            faq_results = VectorDatabase._hybrid_search(
                query=query,
                collection_name="faq",
                bm25_weight=0.4,
                semantic_weight=0.6,
                n_results=3
            )
            result['faqs'] = faq_results
            
            # Search services
            service_results = VectorDatabase._hybrid_search(
                query=query,
                collection_name="services",
                bm25_weight=0.3,
                semantic_weight=0.7,
                n_results=3
            )
            result['services'] = service_results
            
            logger.debug(f"[QueryEngine] Found: {len(test_results)} tests, {len(package_results)} packages, {len(faq_results)} FAQs, {len(service_results)} services")
            
            return result
        
        except Exception as e:
            logger.error(f"[QueryEngine] Error searching knowledge base: {e}")
            return result
    
    @staticmethod
    def get_llm_context(
        query: str,
        language: str = 'en',
        tenant_id: int = 1,
    ) -> str:
        """
        Generate LLM context string from vector DB search results
        """
        search_results = VectorDatabaseQueryEngine.search_knowledge_base(
            query=query,
            language=language,
            tenant_id=tenant_id
        )
        
        context_parts = []
        
        # Add test information
        if search_results['tests']:
            context_parts.append("**Available Tests:**")
            for test in search_results['tests'][:2]:
                context_parts.append(f"- {test.get('name', 'Test')}: {test.get('description', '')}")
        
        # Add package information
        if search_results['packages']:
            context_parts.append("\n**Available Packages:**")
            for pkg in search_results['packages'][:2]:
                context_parts.append(f"- {pkg.get('name', 'Package')}: {pkg.get('score', 0):.2f} confidence")
        
        # Add FAQ information
        if search_results['faqs']:
            context_parts.append("\n**FAQ Information:**")
            for faq in search_results['faqs'][:1]:
                context_parts.append(f"- {faq.get('document', '')}")
        
        return "\n".join(context_parts)
