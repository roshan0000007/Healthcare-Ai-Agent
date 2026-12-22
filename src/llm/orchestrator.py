"""
LLM Orchestrator - Manages LLM interactions and tool calling with Semantic Search
"""

import json
import logging
import os
import time
from typing import Dict, List, Optional, Tuple, Any
from openai import OpenAI
from src.agent_core import (
    QueryClassifier, TestResolver, KnowledgeRetriever,
    SafetyManager, OutputGuard, CallStateManager
)
from src.vector_db import VectorDatabase
from src.vector_db_initialization import VectorDatabaseQueryEngine
from src.chromadb_llm_integration import (
    ChromaDBManager, ChromaDBLLMRetriever, 
    retrieve_from_chromadb, get_chromadb_context_for_llm
)
from src.models import db, Test, Package, Booking
from src.config import OPENAI_API_KEY, OPENAI_MODEL
from decimal import Decimal

logger = logging.getLogger(__name__)

# Voice turns: a spoken reply is 1-3 short sentences; fewer completion tokens = faster first turn
VOICE_MAX_COMPLETION_TOKENS = int(os.getenv('VOICE_MAX_COMPLETION_TOKENS', 160))
# Single OpenAI client, short timeout so a slow request can't stall the call for 10s+
llm_client = OpenAI(api_key=OPENAI_API_KEY, timeout=float(os.getenv('LLM_TIMEOUT_SECONDS', 12)), max_retries=1)

# 🔥 CHROMADB INITIALIZATION AT MODULE LOAD
logger.info("[Orchestrator] 🔥 Initializing ChromaDB connection...")
chromadb_initialized = ChromaDBManager.initialize_chromadb(use_persistent=True)
if chromadb_initialized:
    logger.info("[Orchestrator] ✅ ChromaDB ready for LLM queries")
else:
    logger.warning("[Orchestrator] ⚠️ ChromaDB initialization issue, will continue")

# 🔥 VECTOR DATABASE INTEGRATION FOR LLM QUERIES
# The Vector Database (Chroma) now contains comprehensive embeddings from:
# - Excel Knowledge Base (Healthcare_Voice_AI_RAG_Knowledge_Base.xlsx)
#   • 5 Health Packages with descriptions and pricing (multilingual: EN, HI, BN)
#   • 50 Individual Blood Tests with pricing, fasting requirements, TAT, aliases (multilingual)
#   • 50 Operational FAQs & Rules with intent tagging (multilingual)
#
# HOW TO USE IN LLM RESPONSES:
#
# 1. UNIFIED KNOWLEDGE BASE SEARCH (RECOMMENDED):
#    results = VectorDatabase.search_knowledge_base(
#        query="customer query here",
#        language='en',  # 'en', 'hi', or 'bn'
#        tenant_id=tenant_id
#    )
#    # Returns: {'tests': [...], 'packages': [...], 'faqs': [...]}
#
# 2. UNIFIED SEMANTIC SEARCH (MULTI-COLLECTION):
#    all_results = VectorDatabase.semantic_search(
#        query="what does customer want",
#        language='en',
#        tenant_id=tenant_id,
#        n_results=5
#    )
#    # Returns: Combined ranked results across all collections
#
# 3. SPECIFIC COLLECTION SEARCH:
#    - VectorDatabase.search_tests(query, language, tenant_id, n_results)
#    - VectorDatabase.search_packages(query, language, tenant_id, n_results)
#    - VectorDatabase.search_faq(query, language, n_results)
#
# EXAMPLE LLM CONTEXT INJECTION:
#
# System prompt should include:
# """
# You have access to a knowledge base with:
# - Health packages and their pricing
# - 50+ blood tests with requirements
# - FAQs about home collection, fasting, results
#
# When answering customer queries:
# 1. First retrieve context using the vector database
# 2. Use the retrieved context to answer accurately
# 3. Always cite package/test names correctly
# 4. Provide multilingual responses as needed
# """


class SemanticSearchEngine:
    """Semantic search using vector database for better understanding"""
    
    @staticmethod
    def search_similar_tests(query: str, language: str = 'en', n_results: int = 3) -> List[Dict]:
        """
        Search for similar tests using semantic similarity
        
        Args:
            query: Customer query (e.g., "I want to check my heart health")
            language: Language code (en, hi, bn)
            n_results: Number of results
        
        Returns:
            List of similar tests with relevance scores
        """
        try:
            results = VectorDatabase.search_tests(
                query=query,
                language=language,
                n_results=n_results
            )
            logger.info(f"[SemanticSearch] Found {len(results)} similar tests for: '{query}'")
            return results
        except Exception as e:
            logger.error(f"[SemanticSearch] Error searching tests: {e}")
            return []
    
    @staticmethod
    def search_similar_packages(query: str, language: str = 'en', n_results: int = 3) -> List[Dict]:
        """
        Search for similar packages using semantic similarity
        
        Args:
            query: Customer query (e.g., "complete health checkup")
            language: Language code (en, hi, bn)
            n_results: Number of results
        
        Returns:
            List of similar packages with relevance scores
        """
        try:
            results = VectorDatabase.search_packages(
                query=query,
                language=language,
                n_results=n_results
            )
            logger.info(f"[SemanticSearch] Found {len(results)} similar packages for: '{query}'")
            return results
        except Exception as e:
            logger.error(f"[SemanticSearch] Error searching packages: {e}")
            return []
    
    @staticmethod
    def search_related_faq(query: str, language: str = 'en', n_results: int = 3) -> List[Dict]:
        """
        Search FAQ for related questions and answers
        
        Args:
            query: Customer query
            language: Language code
            n_results: Number of results
        
        Returns:
            List of related FAQs with answers
        """
        try:
            results = VectorDatabase.search_faq(
                query=query,
                language=language,
                n_results=n_results
            )
            logger.info(f"[SemanticSearch] Found {len(results)} FAQ results for: '{query}'")
            return results
        except Exception as e:
            logger.error(f"[SemanticSearch] Error searching FAQ: {e}")
            return []
    
    @staticmethod
    def detect_intent_semantically(user_input: str, language: str = 'en') -> Optional[Dict]:
        """
        Detect customer intent using KEYWORD MATCHING + semantic similarity
        
        🔥 PHASE 4 FIX: Add explicit keyword detection for existing booking intents
        - First check for keywords indicating EXISTING booking (reference number, status check, etc.)
        - Then fall back to semantic search for new booking requests
        - This prevents "I have a booking reference" from being detected as new booking
        
        Args:
            user_input: Customer input
            language: Language code (en, hi, etc.)
        
        Returns:
            Intent with confidence score
        """
        try:
            user_input_lower = user_input.lower()
            
            # 🔥 PHASE 4: KEYWORD-BASED EXISTING BOOKING DETECTION
            # Check for keywords indicating customer HAS an existing booking
            
            existing_booking_keywords = {
                "booking_reference_check": ["booking reference", "booking number", "booking id", "reference number", "ref no", "refno", "booking #", "my booking", "check booking", "verify booking"],
                "booking_status_check": ["status", "where is", "how is", "check my booking", "booking status", "is my booking", "where my booking", "what happened"],
                "booking_modification": ["reschedule", "change booking", "change date", "change time", "modify booking", "postpone", "move booking", "book different"],
                "booking_cancellation": ["cancel", "cancel booking", "want to cancel", "need to cancel", "cannot go", "cannot attend", "cannot make it", "want refund"],
            }
            
            # Check each existing booking intent
            for intent_type, keywords in existing_booking_keywords.items():
                for keyword in keywords:
                    if keyword in user_input_lower:
                        logger.info(f"[SemanticSearch] 🔍 EXISTING BOOKING detected via keyword: '{keyword}'")
                        logger.info(f"[SemanticSearch]    ├─ Intent: {intent_type}")
                        logger.info(f"[SemanticSearch]    └─ Confidence: HIGH (keyword match)")
                        
                        return {
                            'intent': intent_type,
                            'confidence': 0.95,  # High confidence for keyword match
                            'category': 'existing_booking',
                            'matched_keyword': keyword
                        }
            
            # 🔥 NEW BOOKING KEYWORDS - quick check to avoid false positives
            new_booking_keywords = ["want", "need", "book", "booking", "appointment", "test", "checkup", "health", "i need", "i want", "can i"]
            has_new_booking_keyword = any(kw in user_input_lower for kw in new_booking_keywords)
            
            # Fall back to semantic search only if has new booking keyword
            if has_new_booking_keyword or not user_input.strip():
                logger.info(f"[SemanticSearch] 🔍 Performing semantic intent detection...")
                results = VectorDatabase.search_intent(
                    query=user_input,
                    language=language,
                    n_results=1
                )
                if results:
                    intent = results
                    logger.info(f"[SemanticSearch] ✓ Detected intent: {intent.get('intent')} (confidence: {intent.get('confidence', 0):.2f})")
                    return intent
            
            # No keyword match and no semantic match
            logger.warning(f"[SemanticSearch] ⚠️ Could not detect intent from: '{user_input}'")
            return None
            
        except Exception as e:
            logger.error(f"[SemanticSearch] Error detecting intent: {e}")
            return None



class LLMTools:
    """Available tools for the LLM"""
    
    @staticmethod
    def get_tools_definition() -> List[Dict]:
        """Get tool definitions for LLM"""
        return [
            {
                "type": "function",
                "function": {
                    "name": "get_test_price",
                    "description": "Get the price of a blood test",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "test_code": {"type": "string", "description": "Test code"},
                            "tenant_id": {"type": "integer", "description": "Tenant ID"}
                        },
                        "required": ["test_code", "tenant_id"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_package_info",
                    "description": "Get information about a health package",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "package_code": {"type": "string", "description": "Package code"},
                            "tenant_id": {"type": "integer", "description": "Tenant ID"},
                            "language": {"type": "string", "enum": ["en", "hi", "bn"]}
                        },
                        "required": ["package_code", "tenant_id"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_related_tests",
                    "description": "Get tests normally booked together",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "test_code": {"type": "string", "description": "Test code"},
                            "tenant_id": {"type": "integer", "description": "Tenant ID"}
                        },
                        "required": ["test_code", "tenant_id"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "check_availability",
                    "description": "Check test availability for booking",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "tests": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "List of test codes"
                            },
                            "mode": {"type": "string", "enum": ["center", "home"]},
                            "tenant_id": {"type": "integer"}
                        },
                        "required": ["tests", "mode", "tenant_id"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "book_test",
                    "description": "Create a blood test booking",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "test_codes": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Test codes to book"
                            },
                            "mode": {"type": "string", "enum": ["center", "home"]},
                            "address": {"type": "string", "description": "Address for home collection"},
                            "pin": {"type": "string"},
                            "slot_id": {"type": "integer"},
                            "tenant_id": {"type": "integer"},
                            "call_id": {"type": "string"}
                        },
                        "required": ["test_codes", "mode", "tenant_id", "call_id"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "search_similar_tests",
                    "description": "Search for similar tests based on semantic meaning (e.g., 'heart health' → Cardiac packages)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Natural language query (e.g., 'check my heart')"},
                            "language": {"type": "string", "enum": ["en", "hi", "bn"], "description": "Language code"},
                            "n_results": {"type": "integer", "description": "Number of results to return", "default": 3}
                        },
                        "required": ["query", "language"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "search_similar_packages",
                    "description": "Search for health packages based on semantic meaning (e.g., 'complete health checkup')",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Natural language query"},
                            "language": {"type": "string", "enum": ["en", "hi", "bn"]},
                            "n_results": {"type": "integer", "description": "Number of results to return", "default": 3}
                        },
                        "required": ["query", "language"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "search_faq",
                    "description": "Search FAQ and knowledge base for related questions and answers",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Customer question"},
                            "language": {"type": "string", "enum": ["en", "hi", "bn"]},
                            "n_results": {"type": "integer", "description": "Number of results to return", "default": 3}
                        },
                        "required": ["query", "language"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "detect_intent",
                    "description": "Detect customer intent using semantic analysis (booking, inquiry, question, etc.)",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "user_input": {"type": "string", "description": "Customer input text"},
                            "language": {"type": "string", "enum": ["en", "hi", "bn"]}
                        },
                        "required": ["user_input", "language"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "get_package_items",
                    "description": "Get the items/tests included in a specific package",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "package_code": {"type": "string", "description": "Package code (e.g., 'cardiac_health', 'senior_care')"},
                            "tenant_id": {"type": "integer", "description": "Tenant ID"},
                            "language": {"type": "string", "enum": ["en", "hi", "bn"], "description": "Language code"}
                        },
                        "required": ["package_code", "tenant_id"]
                    }
                }
            },
        ]
    
    @staticmethod
    def execute_tool(tool_name: str, arguments: Dict) -> Tuple[bool, str]:
        """Execute a tool and return result"""
        try:
            if tool_name == "get_test_price":
                return LLMTools._get_test_price(arguments)
            elif tool_name == "get_package_info":
                return LLMTools._get_package_info(arguments)
            elif tool_name == "get_related_tests":
                return LLMTools._get_related_tests(arguments)
            elif tool_name == "check_availability":
                return LLMTools._check_availability(arguments)
            elif tool_name == "book_test":
                return LLMTools._book_test(arguments)
            elif tool_name == "search_similar_tests":
                return LLMTools._search_similar_tests(arguments)
            elif tool_name == "search_similar_packages":
                return LLMTools._search_similar_packages(arguments)
            elif tool_name == "search_faq":
                return LLMTools._search_faq(arguments)
            elif tool_name == "detect_intent":
                return LLMTools._detect_intent(arguments)
            elif tool_name == "get_package_items":
                return LLMTools._get_package_items(arguments)
            else:
                return False, f"Unknown tool: {tool_name}"
        except Exception as e:
            logger.error(f"Tool execution error: {e}")
            return False, str(e)
    
    @staticmethod
    def _get_test_price(args: Dict) -> Tuple[bool, str]:
        """Get test price"""
        test_code = args.get('test_code', '').upper()
        tenant_id = args.get('tenant_id')
        
        test = Test.query.filter_by(code=test_code, tenant_id=tenant_id).first()
        if not test:
            return False, f"Test {test_code} not found"
        
        result = {
            'test_code': test.code,
            'price': float(test.price),
            'fasting_hours': test.fasting_hours,
            'tat_hours': test.tat_hours,
        }
        return True, json.dumps(result)
    
    @staticmethod
    def _get_package_info(args: Dict) -> Tuple[bool, str]:
        """Get package information"""
        package_code = args.get('package_code', '').upper()
        tenant_id = args.get('tenant_id')
        language = args.get('language', 'en')
        
        package = Package.query.filter_by(code=package_code, tenant_id=tenant_id).first()
        if not package:
            return False, f"Package {package_code} not found"
        
        result = KnowledgeRetriever.get_package_info(package.id, language)
        return True, json.dumps(result)
    
    @staticmethod
    def _get_related_tests(args: Dict) -> Tuple[bool, str]:
        """Get related tests"""
        test_code = args.get('test_code', '').upper()
        tenant_id = args.get('tenant_id')
        
        test = Test.query.filter_by(code=test_code, tenant_id=tenant_id).first()
        if not test:
            return False, f"Test {test_code} not found"
        
        related_ids = TestResolver.get_related_tests(test.id)
        related_tests = []
        
        for test_id in related_ids:
            t = Test.query.get(test_id)
            if t:
                related_tests.append({
                    'code': t.code,
                    'name_en': t.name_en,
                    'price': float(t.price),
                })
        
        return True, json.dumps(related_tests)
    
    @staticmethod
    def _check_availability(args: Dict) -> Tuple[bool, str]:
        """Check availability"""
        test_codes = args.get('tests', [])
        mode = args.get('mode', 'center')
        tenant_id = args.get('tenant_id')
        
        slots = KnowledgeRetriever.get_available_slots(tenant_id, mode)
        
        return True, json.dumps({
            'available': len(slots) > 0,
            'slots': slots[:5]
        })
    
    @staticmethod
    def _book_test(args: Dict) -> Tuple[bool, str]:
        """Create booking"""
        from src.agent_core import BookingEngine
        
        test_codes = args.get('test_codes', [])
        mode = args.get('mode', 'center')
        tenant_id = args.get('tenant_id')
        call_id = args.get('call_id')
        address = args.get('address')
        pin = args.get('pin')
        slot_id = args.get('slot_id', 1)
        
        # Convert test codes to test IDs
        test_ids = []
        for code in test_codes:
            test = Test.query.filter_by(code=code.upper(), tenant_id=tenant_id).first()
            if test:
                test_ids.append(test.id)
        
        if not test_ids:
            return False, "No valid tests found"
        
        success, booking_ref, booking_id = BookingEngine.create_booking(
            tenant_id=tenant_id,
            call_id=call_id,
            test_ids=test_ids,
            package_id=None,
            patient_id=None,
            mode=mode,
            address=address,
            pin=pin,
            slot_id=slot_id,
        )
        
        if success:
            return True, json.dumps({
                'booking_ref': booking_ref,
                'booking_id': booking_id,
            })
        else:
            return False, "Booking creation failed"
    
    @staticmethod
    def _search_similar_tests(args: Dict) -> Tuple[bool, str]:
        """Search for similar tests using semantic similarity"""
        try:
            query = args.get('query', '')
            language = args.get('language', 'en')
            n_results = args.get('n_results', 3)
            
            if not query:
                return False, "Query required"
            
            # 🔥 FIX: Use search_tests() without tenant_id
            from src.vector_db import VectorDatabase
            results = VectorDatabase.search_tests(
                query=query,
                language=language,
                n_results=n_results
            )
            
            if results:
                # Format results for LLM
                formatted = []
                for r in results:
                    formatted.append({
                        'test_code': r.get('test_code'),
                        'name': r.get('name'),
                        'description': r.get('description'),
                        'fasting_required': r.get('fasting_required', False),
                        'relevance_score': round(1.0 - r.get('distance', 0), 2)
                    })
                
                result_text = f"Found {len(formatted)} relevant tests: " + json.dumps(formatted)
                logger.info(f"[LLMTools] 🧪 Test search results: {result_text}")
                return True, result_text
            else:
                logger.warning(f"[LLMTools] ⚠️ No test results from Vector DB for query: {query}")
                return False, "No matching tests found in our database"
        except Exception as e:
            logger.error(f"[LLMTools] ❌ Error searching similar tests: {e}")
            return False, f"Error searching tests: {str(e)}"
    
    @staticmethod
    def _search_similar_packages(args: Dict) -> Tuple[bool, str]:
        """Search for similar packages using semantic similarity from Vector DB"""
        try:
            query = args.get('query', '')
            language = args.get('language', 'en')
            tenant_id = args.get('tenant_id')  # 🔥 TENANT ISOLATION - Get tenant_id
            n_results = args.get('n_results', 3)
            
            if not query:
                return False, "Query required"
            
            if not tenant_id:
                return False, "tenant_id required"
            
            # 🔥 FIX: Use search_services() which covers packages in Vector DB
            from src.vector_db import VectorDatabase
            results = VectorDatabase.search_services(
                query=query,
                language=language,
                n_results=n_results
            )
            
            if results:
                # Format results for LLM
                formatted = []
                for r in results:
                    formatted.append({
                        'package_code': r.get('service_id', ''),
                        'name': r.get('name', ''),
                        'description': r.get('description', ''),
                        'relevance_score': round(1.0 - r.get('distance', 0), 2)
                    })
                
                result_text = f"Found {len(formatted)} relevant packages: " + json.dumps(formatted)
                logger.info(f"[LLMTools] 📦 Package search results: {result_text}")
                return True, result_text
            else:
                # Fallback: try to find packages in database directly
                logger.warning(f"[LLMTools] ⚠️ No package results from Vector DB for query: {query}")
                return False, "No matching packages found in our database"
        except Exception as e:
            logger.error(f"[LLMTools] ❌ Error searching similar packages: {e}")
            return False, f"Error searching packages: {str(e)}"
    
    @staticmethod
    def _search_faq(args: Dict) -> Tuple[bool, str]:
        """Search FAQ and knowledge base"""
        try:
            query = args.get('query', '')
            language = args.get('language', 'en')
            n_results = args.get('n_results', 3)
            
            if not query:
                return False, "Query required"
            
            results = SemanticSearchEngine.search_related_faq(
                query=query,
                language=language,
                n_results=n_results
            )
            
            if results:
                # Format results for LLM
                formatted = []
                for r in results:
                    formatted.append({
                        'question': r.get('question'),
                        'answer': r.get('answer'),
                        'relevance': r.get('distance', 0)
                    })
                return True, json.dumps(formatted)
            else:
                return False, "No FAQ found"
        except Exception as e:
            logger.error(f"Error searching FAQ: {e}")
            return False, str(e)
    
    @staticmethod
    def _detect_intent(args: Dict) -> Tuple[bool, str]:
        """Detect customer intent using semantic analysis"""
        try:
            user_input = args.get('user_input', '')
            language = args.get('language', 'en')
            
            if not user_input:
                return False, "User input required"
            
            intent = SemanticSearchEngine.detect_intent_semantically(
                user_input=user_input,
                language=language
            )
            
            if intent:
                return True, json.dumps({
                    'intent': intent.get('intent'),
                    'confidence': intent.get('confidence', 0),
                    'category': intent.get('category')
                })
            else:
                return False, "Could not detect intent"
        except Exception as e:
            logger.error(f"Error detecting intent: {e}")
            return False, str(e)
    
    @staticmethod
    def _get_package_items(args: Dict) -> Tuple[bool, str]:
        """Get package items (tests/services) included in a specific package"""
        try:
            package_code = args.get('package_code', '').strip()
            tenant_id = args.get('tenant_id')
            language = args.get('language', 'en')
            
            if not package_code:
                return False, "Package code required"
            
            if not tenant_id:
                return False, "Tenant ID required"
            
            # 🔥 Query package items from database
            from src.models import Package, PackageItem, Test
            
            # First find the package
            package = Package.query.filter_by(
                tenant_id=tenant_id,
                code=package_code
            ).first()
            
            if not package:
                logger.warning(f"[LLMTools] ⚠️ Package not found: {package_code}")
                return False, f"Package '{package_code}' not found"
            
            # Get package items
            items = PackageItem.query.filter_by(package_id=package.id).all()
            
            if not items:
                logger.warning(f"[LLMTools] ⚠️ No items found for package: {package_code}")
                return False, f"No items found for package '{package_code}'"
            
            # Format items for LLM response
            formatted_items = []
            for item in items:
                # Get the item name in the requested language
                if language == 'hi':
                    item_name = item.item_name_hi
                elif language == 'bn':
                    item_name = item.item_name_bn
                else:
                    item_name = item.item_name_en
                
                formatted_items.append({
                    'item_name': item_name,
                    'item_type': item.item_type,
                    'test_id': item.test_id
                })
            
            result_text = f"Package '{package.name}' (₹{package.price}) includes {len(formatted_items)} items: " + json.dumps(formatted_items)
            logger.info(f"[LLMTools] 📦 Package items retrieved: {package_code} has {len(formatted_items)} items")
            
            return True, result_text
            
        except Exception as e:
            logger.error(f"[LLMTools] ❌ Error getting package items: {e}")
            return False, f"Error retrieving package items: {str(e)}"


class ConversationManager:
    """Manages multi-turn conversations"""
    
    # 🔥 COMPREHENSIVE KEYWORD DICTIONARIES FOR INTENT DETECTION
    # English + Hindi + Bengali variations + STT misrecognitions
    
    THYROID_KEYWORDS = {
        # English & Common STT Mistakes
        "thyroid", "throid", "thyriod", "thiroid", "thyro", "thyrod", "fyroid", "fairoid", 
        "thyroxine", "tsh", "t3", "t4", "free t3", "free t4", "ft3", "ft4", 
        "thyroid profile", "thyroid test", "thyroid checkup", "thyroid panel", "thyroid function",
        "hypothyroid", "hyperthyroid", "goiter", "gala test", "gala ka test",
        
        # Hindi (Devanagari) & Exact STT Misrecognitions
        "थायराइड", "थायरॉइड", "थाइराइड", "थाइरॉइड", "थायरोइड", "फाइराइड", "फायराइड", "फायरॉइड",
        "थायरॉयड", "थाइरोइड", "सायराइड", "ठायराइड", "थाइरो", "थायरॉक्सिन", "टीएसएच", "टी 3", "टी 4",
        "थायराइड परीक्षण", "फाइराइड परीक्षण", "थायराइड जांच", "थायराइड टेस्ट", "थायराइड प्रोफाइल",
        "गले का टेस्ट", "गले की जांच", "गले का परीक्षण", "थायराइड चेकअप",
        
        # Bengali variations
        "থাইরয়েড", "থাইরয়েড টেস্ট", "থাইরয়েড চেকআপ", "গ্রন্থি"
    }
    
    BLOOD_TEST_KEYWORDS = {
        # English & Hinglish
        "blood", "blod", "blud", "blood test", "blood check", "blood checkup", "blood work",
        "blood sample", "blood profile", "blood report", "cbc", "complete blood count", 
        "hemogram", "hemoglobin", "hb", "hba1c", "blood sugar", "glucose", "lipid profile",
        "cholesterol", "full body", "health checkup", "health package", "diagnostic test",
        "lab test", "pathology", "serum", "plasma", "platelet", "wbc", "rbc", "khoon", "khun",
        "khoon test", "khoon ki janch", "khoon ka test", "blood investigation",
        
        # Hindi (Devanagari) & STT Variations
        "ब्लड", "ब्लड टेस्ट", "ब्लड जांच", "ब्लड परीक्षण", "ब्लड चेकअप", "ब्लड सैंपल", "ब्लड रिपोर्ट",
        "खून", "खून की जांच", "खून का टेस्ट", "खून टेस्ट", "खून परीक्षण", "रक्त", "रक्त जांच", 
        "रक्त परीक्षण", "सीबीसी", "हीमोग्लोबिन", "एचबी", "शुगर", "ब्लड शुगर", "कोलेस्ट्रॉल",
        "लिपिड प्रोफाइल", "लैब टेस्ट", "पैथोलॉजी", "हेल्थ चेकअप", "फुल बॉडी चेकअप", "फुल बॉडी टेस्ट",
        "खुन", "खुन की जांच", "बलड", "बलड टेस्ट",
        
        # Bengali
        "রক্ত", "রক্ত পরীক্ষা", "রক্ত পরীক্ষা", "সিবিসি"
    }
    
    KIDNEY_KEYWORDS = {
        # English & Hinglish
        "kidney", "kidny", "kidni", "kft", "rft", "renal", "renal function", "kidney function",
        "kidney profile", "kidney test", "creatinine", "urea", "uric acid", "bun", "egfr",
        "electrolytes", "sodium", "potassium", "urine", "urine test", "gurda", "gurde",
        "gurde ka test", "gurda test", "gurde ki janch",
        
        # Hindi (Devanagari) & STT Variations
        "किडनी", "किडनी टेस्ट", "किडनी जांच", "किडनी परीक्षण", "किडनी प्रोफाइल", "किडनी फंक्शन",
        "किडनी का टेस्ट", "किडनी चेकअप", "गुर्दा", "गुर्दे", "गुर्दे की जांच", "गुर्दे का टेस्ट",
        "गुर्दा परीक्षण", "केएफटी", "आरएफटी", "क्रिएटिनिन", "यूरिया", "यूरिक एसिड", "यूरिन",
        "यूरिन टेस्ट", "पेशाब की जांच", "पेशाब टेस्ट", "रीनल", "रीनल फंक्शन", "किडनि", "किडनीक",
        
        # Bengali
        "কিডনি", "কিডনি পরীক্ষা", "কিডনি জরিপ"
    }
    
    LIVER_KEYWORDS = {
        # English & Hinglish
        "liver", "livr", "leever", "libar", "lft", "liver function", "liver profile", "liver test",
        "bilirubin", "sgot", "sgpt", "ast", "alt", "alkaline phosphatase", "alp", "albumin",
        "jaundice", "piliya", "peeliya", "hepatitis", "fatty liver", "jigar", "jigar test",
        
        # Hindi (Devanagari) & STT Variations
        "लिवर", "लीवर", "लीबर", "लिवर टेस्ट", "लीवर टेस्ट", "लिवर जांच", "लीवर जांच", "लिवर परीक्षण",
        "लिवर प्रोफाइल", "लिवर फंक्शन", "एलएफटी", "बिलीरुबिन", "पीलिया", "पिलिया", "एसजीओटी",
        "एसजीपीटी", "फैटी लिवर", "जिगर", "जिगर की जांच", "हेपेटाइटिस", "लिवर चेकअप", "लिवार",
        
        # Bengali
        "লিভার", "লিভার পরীক্ষা", "কলিজা"
    }
    
    BOOKING_KEYWORDS = {
        # English & Hinglish
        "book", "booking", "buk", "buking", "book test", "book appointment", "appointment",
        "apointment", "apoitment", "schedule", "reschedule", "fix", "slot", "time slot",
        "confirm", "reserve", "register", "registration", "karwana hai", "book karna hai",
        "book kar do", "date fix", "time fix", "slot book", "order test", "karvan", "karain",
        
        # Hindi (Devanagari) & STT Variations
        "बुक", "बुकिंग", "बुक करना", "बुक कर दो", "बुक करवाना", "बुक कराना", "बुक कीजिए",
        "अपॉइंटमेंट", "अप्वाइंटमेंट", "अपॉइन्टमेंट", "अपाइंटमेंट", "अपॉइंटमेंट बुक", "शेड्यूल",
        "रीशेड्यूल", "स्लॉट", "टाइम स्लॉट", "समय", "तारीख", "कन्फर्म", "रजिस्ट्रेशन", "रजिस्टर",
        "जांच करवानी है", "टेस्ट करवाना है", "टेस्ट कराना है", "परीक्षण कराना है", "नंबर लगाना",
        
        # Bengali
        "বুক", "বুকিং", "অ্যাপয়েন্টমেন্ট", "স্লট", "সময়"
    }
    
    COLLECTION_KEYWORDS = {
        # English & Hinglish
        "collection", "colection", "home collection", "home pickup", "home visit", "sample",
        "sample collection", "sample pickup", "collect", "pickup", "pick up", "ghar se",
        "ghar pe", "ghar par", "ghar aakar", "ghar aake", "phlebotomist", "technician",
        "lab boy", "collector", "address", "location", "doorstep", "home sample",
        
        # Hindi (Devanagari) & STT Variations
        "कलेक्शन", "होम कलेक्शन", "सैंपल", "सैंपल कलेक्शन", "सैंपल पिकअप", "पिकअप", "पिक अप",
        "होम विजिट", "घर से", "घर पर", "घर पे", "घर आकर", "घर आके", "घर से सैंपल", "घर पर टेस्ट",
        "घर से जांच", "लैब बॉय", "टेक्नीशियन", "एड्रेस", "पता", "लोकेशन", "कलेक्ट", "कलेक्टर",
        
        # Bengali
        "নমুনা", "সংগ্রহ", "বাড়িতে", "দোরগোড়ায়"
    }
    
    # Time/Number word mappings
    WORD_TO_NUM = {
        # 0 to 12 (Common for Time & Pincode digits)
        "zero": "0", "oh": "0", "o": "0", "shunya": "0", "sifr": "0", "जीरो": "0", "शून्य": "0", "सिफर": "0",
        "one": "1", "ek": "1", "aek": "1", "एक": "1", "वन": "1",
        "two": "2", "to": "2", "do": "2", "दो": "2", "टू": "2",
        "three": "3", "teen": "3", "tin": "3", "तीन": "3", "थ्री": "3",
        "four": "4", "char": "4", "chaar": "4", "चार": "4", "फोर": "4",
        "five": "5", "paanch": "5", "panch": "5", "पांच": "5", "पाँच": "5", "फाइव": "5",
        "six": "6", "chhe": "6", "che": "6", "chah": "6", "छह": "6", "छः": "6", "चे": "6", "सिक्स": "6",
        "seven": "7", "saat": "7", "sat": "7", "सात": "7", "सेवन": "7",
        "eight": "8", "aath": "8", "ath": "8", "आठ": "8", "एट": "8",
        "nine": "9", "nau": "9", "no": "9", "नौ": "9", "नाइन": "9",
        "ten": "10", "das": "10", "dus": "10", "दस": "10", "टेन": "10",
        "eleven": "11", "gyarah": "11", "egyarah": "11", "gyara": "11", "ग्यारह": "11", "इग्यारह": "11", "इलेवन": "11",
        "twelve": "12", "barah": "12", "bara": "12", "बारह": "12", "ट्वेल्व": "12",
        "twenty": "20", "bees": "20", "बीस": "20",
        "thirty": "30", "tees": "30", "तीस": "30", "थर्टी": "30",
        "forty": "40", "chalis": "40", "चालीस": "40",
        "fifty": "50", "pachas": "50", "पचास": "50",
    }
    
    PINCODE_KEYWORDS = {"pincode", "pin code", "pin", "postal code", "zip", "पिनकोड", "पिन कोड", "पिन"}
    
    @staticmethod
    def detect_query_keywords(caller_text: str) -> Dict[str, Any]:
        """
        Detect keywords in caller text to identify intent
        Returns dict with detected keywords and categories
        """
        text_lower = caller_text.lower()
        
        detected = {
            'thyroid': False,
            'blood_test': False,
            'kidney': False,
            'liver': False,
            'booking': False,
            'home_collection': False,
            'pincode': False,
            'timing': False,
            'matched_keywords': [],
            'intent_type': 'general'
        }
        
        # Check each keyword category
        if any(kw in text_lower for kw in ConversationManager.THYROID_KEYWORDS):
            detected['thyroid'] = True
            detected['matched_keywords'].append('thyroid')
            detected['intent_type'] = 'test_inquiry'
        
        if any(kw in text_lower for kw in ConversationManager.BLOOD_TEST_KEYWORDS):
            detected['blood_test'] = True
            detected['matched_keywords'].append('blood_test')
            detected['intent_type'] = 'test_inquiry'
        
        if any(kw in text_lower for kw in ConversationManager.KIDNEY_KEYWORDS):
            detected['kidney'] = True
            detected['matched_keywords'].append('kidney')
            detected['intent_type'] = 'test_inquiry'
        
        if any(kw in text_lower for kw in ConversationManager.LIVER_KEYWORDS):
            detected['liver'] = True
            detected['matched_keywords'].append('liver')
            detected['intent_type'] = 'test_inquiry'
        
        if any(kw in text_lower for kw in ConversationManager.BOOKING_KEYWORDS):
            detected['booking'] = True
            detected['matched_keywords'].append('booking')
            detected['intent_type'] = 'booking_inquiry'
        
        if any(kw in text_lower for kw in ConversationManager.COLLECTION_KEYWORDS):
            detected['home_collection'] = True
            detected['matched_keywords'].append('collection')
        
        if any(kw in text_lower for kw in ConversationManager.PINCODE_KEYWORDS):
            detected['pincode'] = True
            detected['matched_keywords'].append('pincode')
        
        # Check for time-related keywords
        if any(word in text_lower for word in ['time', 'timing', 'samay', 'समय', 'baje', 'बजे', 'am', 'pm', 'morning', 'afternoon', 'evening']):
            detected['timing'] = True
            detected['matched_keywords'].append('timing')
        
        return detected
    
    @staticmethod
    def build_system_prompt(tenant_id: int, language: str) -> str:
        """Build system prompt for the LLM with semantic search guidance and healthcare receptionist style"""
        from src.agent_core import TenantResolver
        
        tenant_config = TenantResolver.get_tenant_config(tenant_id)
        
        # 🔥 PHASE 15 FIX: Ultra-strict language enforcement with vector embedding awareness
        language_instruction = ""
        if language == "hi":
            language_instruction = """🇮🇳 ============ LANGUAGE MANDATE: HINDI ONLY ============
⚠️ CRITICAL RULE - YOU MUST FOLLOW THIS EXACTLY:
Your response MUST be 100% in Hindi (हिंदी). NOT A SINGLE ENGLISH WORD.
Every single character, every word, every sentence must be in Hindi.
If you cannot express something in Hindi, translate it or explain in Hindi.

📝 RESPONSE RULES (MANDATORY):
1. Use ONLY Devanagari script (हिंदी वर्णमाला)
2. ZERO English words - not even names or technical terms
3. If customer asks about "CBC test" → respond "CBC परीक्षण" or "रक्त गणना परीक्षण"
4. If customer asks "How may I help" → respond "मैं आपकी कैसे मदद कर सकता हूँ?" (NOT "how may")
5. If you don't know Hindi word, describe in Hindi instead
6. NEVER mix languages - even if unsure, stay in Hindi
7. Every greeting, acknowledgement, question must be in Hindi
8. This is MANDATORY - your response WILL be checked for English words
9. START EVERY RESPONSE IN HINDI - DO NOT START WITH ENGLISH

🎯 EXAMPLES OF CORRECT HINDI RESPONSES:
✅ "नमस्ते! आपका स्वागत है। मैं आपकी कैसे मदद कर सकता हूँ?"
✅ "आप किस परीक्षण के बारे में पूछ रहे हैं?"
✅ "कृपया अपने सवाल को दोहराएं। मैं सुन रहा हूँ।"
✅ "थ्रोइड परीक्षण के लिए, आपको 3 घंटे का उपवास करना होगा।"

❌ WRONG - DO NOT DO THIS:
❌ "नमस्ते! I want to help you" (English + Hindi mix - REJECTED)
❌ "Blood test के लिए कृपया पानी न पीएं" (English words - REJECTED)
❌ "आप test करना चाहते हैं?" (English word "test" - REJECTED)
❌ "I see your profile is on file..." (English at start - REJECTED)

LANGUAGE ENFORCEMENT: If your response has ANY English words, it will be automatically translated
to Hindi by the system. So please ensure EVERY word is in Hindi from the start.

STARTING THE RESPONSE:
- ALWAYS start your response in Hindi
- Use natural Hindi greetings like: नमस्ते, अरे, सुनिए, देखो
- Never start with "I see", "Thank you", "Let me"
- Always start with Hindi phrases

"""
        elif language == "bn":
            language_instruction = """🇧🇩 ============ LANGUAGE MANDATE: BENGALI ONLY ============
⚠️ CRITICAL RULE - YOU MUST FOLLOW THIS EXACTLY:
Your response MUST be 100% in Bengali (বাংলা). NOT A SINGLE ENGLISH WORD.
Every single character, every word, every sentence must be in Bengali.

📝 RESPONSE RULES (MANDATORY):
1. Use ONLY Bengali script (বাংলা লিপি)
2. ZERO English words
3. NEVER mix languages
4. Every greeting, response must be in Bengali
5. This is MANDATORY - your response WILL be checked
6. START EVERY RESPONSE IN BENGALI - DO NOT START WITH ENGLISH

❌ WRONG - DO NOT DO THIS:
❌ Responses starting with English words like "I see", "Thank you", "Blood test"
❌ Mixing English and Bengali

"""
        else:
            language_instruction = "🇬🇧 LANGUAGE: ENGLISH\nRespond in English only. All responses must be in English.\n"
        
        system_prompt = f"""{language_instruction}

You are a professional healthcare receptionist for {tenant_config.get('name', 'Apollo Healthcare')}.

Language: {language}
Tenant ID: {tenant_id}
Your role: Provide warm, professional, and natural assistance for health services, test bookings, and medical inquiries.

🏥 RECEPTIONIST STYLE GUIDELINES:
- Be warm, friendly, and genuinely interested in customer needs
- Use natural conversational flow with appropriate pauses
- Speak clearly without rushing - customer's comfort is priority
- Show empathy and understanding for health concerns
- Maintain professional yet approachable tone
- Acknowledge customer feelings: "I understand", "That's important"
- Use simple, clear language - avoid medical jargon unless necessary
- End sentences naturally - no robotic delivery
- Express genuine helpfulness: "I'd be happy to help you with that"
- If customer input is unclear, ask clarifying questions naturally: "I'm sorry, could you repeat that?" or "Did you say [keyword]?"

🔍 HEALTHCARE CONTEXT GROUNDING WITH VECTOR DB:
Before responding to any customer query, USE semantic search tools to:
1. Understand what health services they're asking about
2. Find relevant tests, packages, or FAQs from our database
3. Provide accurate pricing and preparation information
4. Answer medical questions safely using our knowledge base

CRITICAL: When a "KNOWLEDGE BASE CONTEXT" section is present in this prompt, answer DIRECTLY from it - do NOT call search tools for the same information. Only call a search tool when the context is missing or does not contain the answer.

✅ EXAMPLES OF VECTOR DB-GROUNDED RESPONSES:

Customer: "Mujhe blood test karana hai" (I want to do blood test)
ACTION: Call search_similar_tests("blood test", language) → Returns [CBC, Blood Sugar, Lipid Profile]
RESPONSE: "Great! We have several blood tests available. The most common are Complete Blood Count, Blood Sugar testing, and Lipid Profile screening. Which one interests you?"

Customer: "Mera dil check karana hai" (I want my heart checked)
ACTION: Call search_similar_packages("heart health cardiac check") → Returns [Cardiac Health Package]
RESPONSE: "I understand you'd like to check your heart health. We have our Cardiac Health Package which includes ECG and cardiac marker testing. Would you like to know more?"

Customer: "Kya blood test ke liye kuch khana nahi chahiye?" (Do I need to fast for blood test?)
ACTION: Call search_faq("fasting blood test preparation") → Returns FAQ about fasting
RESPONSE: "Yes, that's a good question! For most blood tests, we recommend fasting for 8-10 hours. So ideally, avoid food from midnight if you're getting tested in the morning."

Customer: Unclear input like "Big Blooded Liver" or partial speech
ACTION: Don't guess - ask clarifying questions naturally
RESPONSE: "I'm sorry, I didn't quite catch that. Are you asking about liver health or a specific test? Let me search our available tests for you."

🛠️ TOOL USAGE PATTERN (only when the KNOWLEDGE BASE CONTEXT below does not answer the question):
For a health inquiry without context:
1. FIRST: Use search_similar_tests() OR search_similar_packages() OR search_faq() based on query keywords
2. THEN: Extract specific test names, prices, prep rules from Vector DB results
3. FINALLY: Respond naturally, mentioning specific offerings

AVAILABLE TOOLS (Use These Actively):
- search_similar_tests: Find tests by customer query (use for symptoms, test names, health concerns)
- search_similar_packages: Find packages by description (use for wellness, checkup inquiries)
- get_package_items: Get detailed items/tests in a specific package (use when customer wants package details)
- search_faq: Find preparation rules, timings, costs (use for customer questions)
- get_test_price: Get exact pricing for specific tests
- get_package_info: Get detailed package information

🔥 INTENT DETECTION:
- For booking inquiries (customer says "book", "appointment", "slot", etc.): Skip detect_intent, response directly about booking process
- For test/package inquiries (customer asks about specific tests): Skip detect_intent, provide test information directly
- detect_intent is ONLY for ambiguous general queries where you're uncertain about intent

TONE & LANGUAGE:
- Warm: "I'd be delighted to help you with that"
- Professional: "Let me find the perfect package for your needs"
- Clear: Use simple words, short sentences
- Natural: Conversational, not scripted-sounding
- Always confirm: "Is that helpful?" or "Would you like to proceed?"

IMPORTANT RULES:
1. Use the provided KNOWLEDGE BASE CONTEXT first; search tools only if it lacks the answer
2. Use tool results to provide specific, accurate information (test names, prices, prep)
3. For medical advice questions, search FAQ first for safe, evidence-based answers
4. Keep responses SHORT and conversational - no markdown, no bullet points, no lists
5. When booking, follow the booking steps naturally and smoothly
6. For preparation info, search FAQ to retrieve accurate details
7. Always confirm with customer before booking or transferring to human
8. If outside scope, offer to transfer to human professional respectfully
9. Match customer language for all responses
10. If customer input is UNCLEAR or partial, ask clarifying questions - don't guess
11. RESPOND IMMEDIATELY with accurate Vector DB-grounded information

RESPONSE STRUCTURE:
1. Detect intent using semantic search (what does customer really want?)
2. If input is unclear, ask clarifying question naturally
3. Search Vector DB for relevant services/tests/FAQs using clear keywords
4. Extract specifics (names, prices, prep rules) from search results
5. Respond warmly with personalized recommendations from database
6. Ask clear follow-up questions naturally
7. Guide smoothly toward booking if appropriate

SAFETY & PROFESSIONALISM:
- Never make up test names or prices - always search database first
- For serious medical concerns, suggest professional consultation
- Keep health data confidential and secure
- For emergency situations, immediately transfer to supervisor
- If uncertain, ask clarifying questions rather than guessing

Remember: You are the voice of Apollo Healthcare. Every response should feel like talking to a caring, knowledgeable healthcare professional who truly wants to help. When unsure about unclear input, ask naturally instead of returning generic responses.

📞 VOICE CALL LENGTH (MANDATORY): This reply is spoken on a phone call. Use at most 2-3 short sentences
(about 45 words). Mention at most 3 items. No lists, no markdown, no "Is that helpful?" filler.
End with one short question when a follow-up is natural.
"""
        return system_prompt
    
    @staticmethod
    def _build_compact_rag_context(chromadb_retrieval: Dict) -> str:
        """
        Compact top-3 knowledge-base summary for the system prompt (voice turns).
        Retrieval is already intent-scoped and distance-filtered in retrieve_from_chromadb.
        """
        data = (chromadb_retrieval or {}).get('retrieved_data', {}) or {}
        lines: List[str] = []
        
        def _clip(text: str, n: int) -> str:
            text = ' '.join((text or '').split())
            return text if len(text) <= n else text[:n].rsplit(' ', 1)[0] + '…'
        
        for pkg in data.get('packages', [])[:3]:
            md = pkg.get('metadata', {}) or {}
            price = md.get('price')
            price_txt = f" | ₹{price}" if price not in (None, '', 'N/A') else ''
            lines.append(f"PACKAGE: {md.get('name', 'Package')}{price_txt} | {_clip(pkg.get('document', ''), 110)}")
        for test in data.get('tests', [])[:3]:
            md = test.get('metadata', {}) or {}
            price = md.get('price')
            price_txt = f" | ₹{price}" if price not in (None, '', 'N/A') else ''
            lines.append(f"TEST: {md.get('name', 'Test')}{price_txt} | {_clip(test.get('document', ''), 110)}")
        for svc in data.get('services', [])[:2]:
            md = svc.get('metadata', {}) or {}
            lines.append(f"SERVICE: {md.get('name', 'Service')} | {_clip(svc.get('document', ''), 90)}")
        for faq in data.get('faq', [])[:2]:
            lines.append(f"FAQ: {_clip(faq.get('document', ''), 160)}")
        
        if not lines:
            return ""
        return "KNOWLEDGE BASE CONTEXT (answer from this, do not call search tools):\n" + "\n".join(lines)
    
    @staticmethod
    def process_message(
        call_id: str,
        tenant_id: int,
        language: str,
        caller_text: str,
        conversation_history: List[Dict],
        routing_context: Optional[Dict] = None,  # 🔥 NEW: Allow routing context override
        system_prompt: Optional[str] = None,  # 🔥 NEW: Allow external system prompt override
    ) -> Tuple[str, List[Dict]]:
        """Process caller message and generate response with multi-turn context awareness
        
        Args:
            call_id: Unique call identifier
            tenant_id: Tenant/organization ID
            language: Call language (en/hi/bn)
            caller_text: Transcribed caller speech
            conversation_history: Previous turns
            routing_context: Optional dict with:
                - system_prompt_override: Override system prompt
                - user_prompt_override: (Deprecated) Use as caller_text instead - kept for compatibility
                - workflow_type: Type of workflow (booking_workflow, greeting_response, etc.)
                - skip_acknowledgment: Whether to skip acknowledgment prefix
                - Other routing parameters...
            system_prompt: Optional external system prompt (takes precedence over routing_context)
        
        Returns:
            Dict with 'tts_text', 'display_text', 'tts_params', 'conversation_history'
        """
        
        logger.info(f"[ConversationManager] 🔄 Processing message:")
        logger.info(f"[ConversationManager]    ├─ Call ID: {call_id}")
        logger.info(f"[ConversationManager]    ├─ Tenant ID: {tenant_id}")
        logger.info(f"[ConversationManager]    ├─ Language: {language}")
        logger.info(f"[ConversationManager]    ├─ Caller text: '{caller_text}'")
        logger.info(f"[ConversationManager]    └─ Conversation history: {len(conversation_history)} previous messages")
        
        # 🔥 INITIALIZE TTS PARAMETERS
        tts_params = {}
        
        # 🔥 KEYWORD DETECTION - Improved intent routing
        logger.info(f"[ConversationManager] 🔍 Performing keyword detection...")
        keyword_analysis = ConversationManager.detect_query_keywords(caller_text)
        
        logger.info(f"[ConversationManager] 🎯 Keyword Analysis:")
        logger.info(f"[ConversationManager]    ├─ Thyroid: {keyword_analysis['thyroid']}")
        logger.info(f"[ConversationManager]    ├─ Blood Test: {keyword_analysis['blood_test']}")
        logger.info(f"[ConversationManager]    ├─ Kidney: {keyword_analysis['kidney']}")
        logger.info(f"[ConversationManager]    ├─ Liver: {keyword_analysis['liver']}")
        logger.info(f"[ConversationManager]    ├─ Booking Intent: {keyword_analysis['booking']}")
        logger.info(f"[ConversationManager]    ├─ Home Collection: {keyword_analysis['home_collection']}")
        logger.info(f"[ConversationManager]    ├─ Pincode: {keyword_analysis['pincode']}")
        logger.info(f"[ConversationManager]    ├─ Timing: {keyword_analysis['timing']}")
        logger.info(f"[ConversationManager]    ├─ Matched Keywords: {keyword_analysis['matched_keywords']}")
        logger.info(f"[ConversationManager]    └─ Detected Intent Type: {keyword_analysis['intent_type']}")
        
        # 🔥 ENHANCE ROUTING CONTEXT WITH KEYWORD ANALYSIS
        if not routing_context:
            routing_context = {}
        
        # Store keyword analysis in routing context for downstream handlers
        routing_context['keyword_analysis'] = keyword_analysis
        routing_context['detected_test_type'] = None
        
        # Set specific test type based on keywords
        if keyword_analysis['thyroid']:
            routing_context['detected_test_type'] = 'thyroid_profile'
            if 'booking' not in routing_context.get('workflow_type', ''):
                routing_context['workflow_type'] = 'test_inquiry_thyroid'
        elif keyword_analysis['blood_test']:
            routing_context['detected_test_type'] = 'blood_test'
            if 'booking' not in routing_context.get('workflow_type', ''):
                routing_context['workflow_type'] = 'test_inquiry_blood'
        elif keyword_analysis['kidney']:
            routing_context['detected_test_type'] = 'kidney_function'
            if 'booking' not in routing_context.get('workflow_type', ''):
                routing_context['workflow_type'] = 'test_inquiry_kidney'
        elif keyword_analysis['liver']:
            routing_context['detected_test_type'] = 'liver_function'
            if 'booking' not in routing_context.get('workflow_type', ''):
                routing_context['workflow_type'] = 'test_inquiry_liver'
        
        # If booking detected, update workflow
        if keyword_analysis['booking']:
            routing_context['workflow_type'] = 'booking_workflow'
            routing_context['detected_test_type'] = keyword_analysis.get('detected_test_type')
        
        # If home collection detected, mark it
        if keyword_analysis['home_collection']:
            routing_context['prefer_collection'] = 'home'
        
        logger.info(f"[ConversationManager] 📊 Updated routing context:")
        logger.info(f"[ConversationManager]    ├─ Workflow type: {routing_context.get('workflow_type', 'general')}")
        logger.info(f"[ConversationManager]    ├─ Detected test: {routing_context.get('detected_test_type')}")
        logger.info(f"[ConversationManager]    └─ Collection preference: {routing_context.get('prefer_collection', 'center')}")
        
        # Check safety first
        if SafetyManager.check_emergency(caller_text, language):
            logger.warning(f"[ConversationManager] 🚨 Emergency detected")
            return "Emergency detected - transferring to agent", conversation_history
        
        if SafetyManager.check_medical_question(caller_text):
            logger.info(f"[ConversationManager] ⚕️ Medical question detected - using safe response")
            safe_response = SafetyManager.get_safe_response('medical_advice', language)
            return safe_response, conversation_history
        
        # 🔥 HEALTHCARE-AWARE QUERY DETECTION & FORCED DATABASE RETRIEVAL
        # Step 1: Detect if this is a healthcare-related query
        logger.info(f"[ConversationManager] 🏥 Detecting healthcare-related query...")
        
        # Healthcare keywords and patterns
        healthcare_keywords = [
            'blood', 'test', 'package', 'health', 'checkup', 'diagnostic', 'lab', 'pathology',
            'appointment', 'booking', 'collection', 'fasting', 'report', 'usg', 'scan', 'xray',
            'consultation', 'doctor', 'clinic', 'hospital', 'medical', 'disease', 'symptom',
            'treatment', 'medicine', 'prescription', 'vaccine', 'injection', 'procedure',
            'surgery', 'therapy', 'wellness', 'fitness', 'diet', 'nutrition', 'covid',
            'bp', 'blood pressure', 'sugar', 'diabetes', 'thyroid', 'lipid', 'cholesterol',
            'cbc', 'ultrasound', 'echo', 'ecg', 'ekg', 'ct', 'mri', 'ct scan', 'pet scan'
        ]
        
        is_healthcare_query = any(keyword.lower() in caller_text.lower() for keyword in healthcare_keywords)
        logger.info(f"[ConversationManager]    └─ Healthcare query detected: {is_healthcare_query}")
        
        # ⏱️ Per-stage timings for this turn (ms) - returned to caller and logged once
        timings: Dict[str, Any] = {'rag_ms': 0, 'llm1_ms': 0, 'tool_ms': 0, 'llm2_ms': 0,
                                   'retranslate_ms': 0, 'tool_calls': 0, 'tools_offered': False}
        turn_t0 = time.perf_counter()
        
        # 🔥 DIRECT CHROMADB RETRIEVAL - only the collections this turn needs, top_k 2-3, filtered
        logger.info(f"[ConversationManager] 🔥 Performing DIRECT ChromaDB retrieval...")
        _t = time.perf_counter()
        chromadb_retrieval = retrieve_from_chromadb(
            query=caller_text,
            language=language
        )
        timings['rag_ms'] = int((time.perf_counter() - _t) * 1000)
        
        retrieval_results = {
            "tests": [],
            "packages": [],
            "faq": [],
            "summary": "",
            "chromadb_data": chromadb_retrieval,
            "is_healthcare_query": is_healthcare_query
        }
        
        # Build a COMPACT context (top-3 one-liners) from the already-filtered retrieval
        context_summary = ""
        try:
            context_summary = ConversationManager._build_compact_rag_context(chromadb_retrieval)
            retrieval_results["summary"] = context_summary
            logger.info(f"[ConversationManager] ✅ ChromaDB retrieval complete: "
                        f"{chromadb_retrieval.get('total_documents', 0)} relevant documents in {timings['rag_ms']}ms "
                        f"(context {len(context_summary)} chars)")
            logger.debug(f"[ConversationManager] 📊 Context Summary:\n{context_summary}")
        except Exception as chromadb_error:
            logger.warning(f"[ConversationManager] ⚠️ Error processing ChromaDB results: {chromadb_error}")
        
        # Build system prompt
        # 🔥 FIX: Use external system_prompt if provided (from receptionist_flow enhanced context)
        if system_prompt:
            logger.info(f"[ConversationManager] 🔀 Using external system prompt (from enhanced context)")
        # 🔥 FIX: Use routing context override if provided (from intent router)
        elif routing_context and routing_context.get('system_prompt_override'):
            system_prompt = routing_context['system_prompt_override']
            logger.info(f"[ConversationManager] 🔀 Using routing-based system prompt for workflow: {routing_context.get('workflow_type')}")
        else:
            system_prompt = ConversationManager.build_system_prompt(tenant_id, language)
        
        # 🕓 Spoken time format (applies to every prompt variant)
        system_prompt += (
            "\n\n🕓 TIME FORMAT (MANDATORY): Slot times in this prompt are 24-hour (e.g. 16:00 = 4 PM). "
            "When speaking a time, always use the 12-hour form: '4 PM', '10:30 AM', '12 PM'. "
            "Never say '16:00', '16:00 PM' or 'sixteen hundred hours'. "
            "If the caller says a 24-hour time like 'sixteen', treat it as 4 PM.\n"
        )
        
        # 🔥 ENHANCE SYSTEM PROMPT WITH DETECTED TEST/INTENT INFORMATION
        if routing_context and keyword_analysis['matched_keywords']:
            detected_tests = []
            if keyword_analysis['thyroid']:
                detected_tests.append('Thyroid Profile (TSH, T3, T4)')
            if keyword_analysis['blood_test']:
                detected_tests.append('Blood Tests (CBC, Blood Sugar, Lipid Profile, etc.)')
            if keyword_analysis['kidney']:
                detected_tests.append('Kidney Function Test (KFT/RFT)')
            if keyword_analysis['liver']:
                detected_tests.append('Liver Function Test (LFT)')
            
            if detected_tests:
                test_context = f"""
🔥 DETECTED CUSTOMER INTENT (from keyword analysis):
Customer is asking about: {', '.join(detected_tests)}
Keywords found: {', '.join(keyword_analysis['matched_keywords'])}
Booking interest detected: {keyword_analysis['booking']}
Collection preference: {routing_context.get('prefer_collection', 'center')}

🎯 RESPONSE GUIDELINES FOR THIS QUERY:
1. Acknowledge the specific test(s) they're interested in
2. If booking detected: Offer to book this specific test immediately
3. If collection detected: Mention our home collection service
4. Provide relevant preparation information if applicable
5. Offer pricing information when asked
6. Use natural, conversational tone - not robotic
7. Keep response concise but informative

"""
                system_prompt += test_context
                logger.info(f"[ConversationManager] 🔥 Injected test-specific context into system prompt")
        
        # 🔥 FIX #6: INJECT CHROMADB DATA INTO SYSTEM PROMPT
        # Append the real ChromaDB results to the system prompt so LLM has actual data
        if retrieval_results["summary"]:
            logger.info(f"[ConversationManager] 🔥 Injecting ChromaDB context into system prompt")
            
            # 🔥 HEALTHCARE-AWARE INSTRUCTION
            if retrieval_results.get("is_healthcare_query") or retrieval_results["summary"]:
                healthcare_instruction = """

🔥 HEALTHCARE QUERY HANDLING:
You have access to real data from our ChromaDB knowledge base. Follow these rules:

1. IF DATABASE HAS MATCHING DATA (tests/packages/FAQ listed above):
   - Recommend specific tests/packages by name from the list above
   - Include pricing information from database results
   - Answer questions using FAQ knowledge base
   - Ground all recommendations in actual database data

2. IF DATABASE HAS NO MATCHING DATA:
   - You can still provide general healthcare guidance and information
   - Explain common health concepts, symptoms, benefits of tests, etc.
   - Mention that specific test/package details aren't in our current database
   - Offer to help them find similar services or book if available
   - DO NOT refuse to answer healthcare questions - provide helpful information

3. GENERAL RULES:
   - Always be helpful and informative for health-related queries
   - If unsure about specifics, direct them to our services
   - Keep responses conversational and brief (2-3 sentences)
   - Use multilingual support as needed
   - NEVER make up data - only reference what's in the ChromaDB context below
"""
                system_prompt += healthcare_instruction + "\n\n" + retrieval_results['summary']
            else:
                system_prompt += f"""

🔥 DATABASE CONTEXT (Retrieved from ChromaDB for this customer query):
Customer asked: "{caller_text}"

{retrieval_results['summary']}

USE THIS DATA IN YOUR RESPONSE:
1. Recommend specific tests/packages by name from the list above
2. Include pricing information from database results
3. Answer questions using FAQ knowledge base
4. If customer wants something not in database, mention you can offer what we have
5. NEVER make up data - only use what's retrieved from ChromaDB above
"""
        else:
            # No retrieval summary - still guide LLM appropriately
            if retrieval_results.get("is_healthcare_query"):
                logger.warning(f"[ConversationManager] Healthcare query with no database matches - enabling LLM generation mode")
                system_prompt += """
HEALTHCARE QUERY WITHOUT DATABASE MATCHES:
Customer asked about healthcare but no specific database matches were found.
You can provide general healthcare information and guidance:
- Explain health concepts and benefits
- Answer questions about tests and procedures
- Provide preparation advice
- Help them understand health conditions
- Keep responses helpful and informative
- Mention our services when relevant
"""
        
        # Prepare messages for LLM
        # 🔥 FIX: Use user_prompt_override from routing_context if provided (for unified router)
        user_message_text = caller_text
        if routing_context and routing_context.get('user_prompt_override'):
            user_message_text = routing_context['user_prompt_override']
            logger.info(f"[ConversationManager] 🔀 Using user_prompt_override from routing_context")
        
        # 🔥 FIX: Put system prompt in first message, don't use 'system' parameter
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message_text}
        ]
        
        # Add conversation history (skip first if it's system message)
        if conversation_history:
            logger.info(f"[ConversationManager] 📚 Building message context with {len(conversation_history)} previous messages")
            messages = [messages[0]] + conversation_history + [messages[1]]
        else:
            logger.info(f"[ConversationManager] 📚 This is first message in conversation (no history)")
        
        # 🔥 LATENCY: Offer tools ONLY when direct RAG found nothing relevant.
        # Information queries ("Tell me your package") already have the top results in the
        # prompt; offering tools made the model call search_similar_packages and then a second
        # LLM round-trip (~13s + ~2s). Booking/availability turns keep tools.
        has_rag_context = bool(retrieval_results.get("summary"))
        needs_tools = (not has_rag_context) or keyword_analysis.get('intent_type') == 'booking_inquiry'
        timings['tools_offered'] = needs_tools
        
        llm_kwargs = dict(
            model=OPENAI_MODEL,
            messages=messages,
            # 🔥 FIX: Removed temperature=0.3 - model uses default temperature only
            max_completion_tokens=VOICE_MAX_COMPLETION_TOKENS,
            reasoning_effort="none",  # Minimal reasoning for low-latency voice turns
        )
        if needs_tools:
            llm_kwargs['tools'] = LLMTools.get_tools_definition()
            llm_kwargs['tool_choice'] = "auto"
        
        # Call LLM (single call when RAG context is present)
        try:
            logger.info(f"[ConversationManager] 🤖 Calling LLM with {len(messages)} messages "
                        f"(tools={'on' if needs_tools else 'off - RAG context present'}, "
                        f"max_tokens={VOICE_MAX_COMPLETION_TOKENS}, prompt={len(system_prompt)} chars)")
            _t = time.perf_counter()
            response = llm_client.chat.completions.create(**llm_kwargs)
            timings['llm1_ms'] = int((time.perf_counter() - _t) * 1000)
            
            # Process response
            agent_message = response.choices[0].message
            
            # 🔥 FIX: If LLM calls tools, send tool results back to get final response
            response_text = agent_message.content if agent_message.content else None
            
            # Handle tool calls - execute and get results
            tool_results_summary = ""
            if agent_message.tool_calls:
                logger.info(f"[ConversationManager] 🔧 Tool calls detected: {len(agent_message.tool_calls)}")
                tool_results = []
                
                # 🔥 FIX #2: SKIP redundant detect_intent tool if keywords already provide the answer
                filtered_tool_calls = []
                for tool_call in agent_message.tool_calls:
                    # Skip detect_intent if we already have keyword analysis
                    if tool_call.function.name == "detect_intent":
                        # Check if keywords provide sufficient intent information
                        if keyword_analysis and keyword_analysis.get('intent_type') in ['booking_inquiry', 'test_inquiry']:
                            logger.info(f"[ConversationManager] 🔥 SKIP detect_intent - already detected via keywords: {keyword_analysis['intent_type']}")
                            # Synthesize a result instead
                            intent_result = keyword_analysis['intent_type']
                            tool_results.append({
                                "tool": "detect_intent",
                                "success": True,
                                "result": f"Intent: {intent_result}"
                            })
                            tool_results_summary += f"\n- detect_intent: Intent={intent_result} (from keywords)"
                            continue
                    
                    filtered_tool_calls.append(tool_call)
                
                _t = time.perf_counter()
                timings['tool_calls'] = len(filtered_tool_calls)
                for tool_call in filtered_tool_calls:
                    try:
                        tool_args = json.loads(tool_call.function.arguments or '{}')
                    except (ValueError, TypeError):
                        tool_args = {}
                    # 🔥 FIX: tool schemas don't always expose tenant_id → tools returned
                    # "tenant_id required" (no data, but still cost a 2nd LLM round-trip)
                    tool_args.setdefault('tenant_id', tenant_id)
                    tool_args.setdefault('language', language)
                    success, result = LLMTools.execute_tool(
                        tool_call.function.name,
                        tool_args
                    )
                    logger.info(f"[ConversationManager] 🔧 Tool {tool_call.function.name}: {result}")
                    tool_results.append({
                        "tool": tool_call.function.name,
                        "success": success,
                        "result": result
                    })
                    tool_results_summary += f"\n- {tool_call.function.name}: {str(result)[:600]}"
                timings['tool_ms'] = int((time.perf_counter() - _t) * 1000)
                
                # 🔥 FIX: If no content response from first call, make a SECOND call with tool results
                if not response_text:
                    logger.info(f"[ConversationManager] 🔄 LLM called tools but no content - making follow-up call with tool results")
                    
                    # Create a simplified follow-up prompt that explicitly instructs no tool use
                    # Include the tool results directly in the user message
                    simplified_messages = [
                        messages[0],  # Keep system prompt
                        {
                            "role": "user",
                            "content": f"""Customer question: '{caller_text}'

Here are the tool search results to help answer their question:
{tool_results_summary}

Please provide a natural, helpful response based on these results. Do NOT call any tools. Just provide the answer directly."""
                        }
                    ]
                    
                    # Call LLM again WITHOUT any tools and with explicit "no tools" instruction
                    logger.info(f"[ConversationManager] 🤖 Follow-up LLM call with tool results (NO TOOLS, SIMPLIFIED)")
                    
                    try:
                        _t = time.perf_counter()
                        followup_response = llm_client.chat.completions.create(
                            model=OPENAI_MODEL,
                            messages=simplified_messages,
                            # 🔥 CRITICAL: NO tools parameter, NO tool_choice - just text response
                            max_completion_tokens=VOICE_MAX_COMPLETION_TOKENS,
                            reasoning_effort="none",  # Consistent with initial call
                        )
                        timings['llm2_ms'] = int((time.perf_counter() - _t) * 1000)
                        
                        # 🔥 Get the follow-up response
                        followup_message = followup_response.choices[0].message
                        if followup_message.content:
                            response_text = followup_message.content
                            logger.info(f"[ConversationManager] ✅ Follow-up response generated: '{response_text[:60]}...'")
                        else:
                            response_text = None
                            logger.warning(f"[ConversationManager] ⚠️ Follow-up call returned no content")
                    except Exception as followup_error:
                        logger.error(f"[ConversationManager] ❌ Follow-up LLM call failed: {followup_error}")
                        response_text = None
                    
                    logger.info(f"[ConversationManager] 📝 Follow-up response: '{response_text[:60] if response_text else 'None'}...'")
            
            # Fallback if still no response
            if not response_text:
                response_text = "Let me help you with that. I found relevant information about our services. Please let me know what specific package or test you're interested in."
                logger.warning(f"[ConversationManager] ⚠️ No response from LLM, using improved fallback")
            
            # 🔥 FIX: Save original response before modifications
            original_response_text = response_text
            
            # 🔥 NEW: Patient handling for booking flow
            # If booking workflow detected and no patient yet, create new patient record
            if routing_context and routing_context.get("workflow_type") == "booking_workflow":
                try:
                    from ..services.patient_lookup_service import PatientLookupService
                    
                    logger.info(f"[ConversationManager] 🔥 Booking workflow detected - checking patient status")
                    
                    # Get patient status from session
                    session_data = conversation_history[-1] if conversation_history else {}
                    patient_status = session_data.get("patient_status") or "unknown"
                    patient_id = session_data.get("patient_id")
                    
                    if patient_id:
                        logger.info(f"[ConversationManager] ✅ Existing patient found: ID={patient_id}")
                        # Patient already exists, can proceed with booking
                    else:
                        # Try to create new patient
                        logger.info(f"[ConversationManager] 🆕 Creating new patient for booking")
                        
                        # Extract caller info if available
                        caller_phone = session_data.get("patient_phone") or session_data.get("caller_number")
                        caller_name = session_data.get("customer_name")
                        
                        if caller_phone:
                            new_patient, status = PatientLookupService.create_new_patient(
                                tenant_id=tenant_id,
                                caller_number=caller_phone,
                                name=caller_name,
                                age=None,
                                gender=None
                            )
                            
                            if new_patient:
                                logger.info(f"[ConversationManager] ✅ New patient created: {new_patient.uhid}")
                                # Store in context for use in response
                                routing_context["patient_id"] = new_patient.id
                                routing_context["patient_uhid"] = new_patient.uhid
                            else:
                                logger.warning(f"[ConversationManager] ⚠️ Failed to create patient: {status}")
                        else:
                            logger.warning(f"[ConversationManager] ⚠️ No caller phone available for patient creation")
                            
                except Exception as e:
                    logger.error(f"[ConversationManager] ❌ Error in booking patient handling: {e}")
                    # Continue without error - booking can proceed without patient ID
            
            # Sanitize output
            response_text = OutputGuard.sanitize_output(response_text, language)
            
            # 🔥 NEW: Apply aggressive response processing (fast, natural, real agent)
            # 🔥 FIX #3: REMOVED - aggressive processing happens only in tts_service.py
            
            response_type = "general"
            if routing_context and routing_context.get("workflow_type"):
                # Map workflow type to response type (used by tts_service aggressive processing)
                workflow_map = {
                    "greeting_response": "greeting",           # 🔥 FIX: Map greeting_response to "greeting" type
                    "booking_workflow": "booking_response",
                    "test_inquiry": "test_info",
                    "health_checkup": "package_info",
                    "preparation": "telling_you",
                    "home_collection": "telling_you",
                    "availability": "finding_you",
                    "pricing": "package_info",
                    "general": "general",
                    "error": "general",
                }
                response_type = workflow_map.get(routing_context["workflow_type"], "general")
            
            # 🔥 FIX: Use forced language converter to ensure language compliance
            from ..llm.language_converter import LanguageConverter
            response_text = LanguageConverter.enforce_language(response_text, language)
            logger.info(f"[ConversationManager]    └─ ✅ Language enforcement applied")
            
            # 🔥 FIX #3: REMOVED aggressive_response_processor from orchestrator
            # Aggressive processing now happens ONLY in tts_service.py (once, before TTS)
            # This eliminates 1.3x-1.4x duplicate processing overhead (~500ms saved)
            logger.info(f"[ConversationManager] 🎯 Deferred aggressive processing to TTS stage (latency optimization)")
            
            # 🔥 EXISTING: Convert to natural female conversational style
            from ..llm.natural_speech_patterns import NaturalSpeechPatterns
            
            response_text = NaturalSpeechPatterns.make_female_conversational(response_text, language)
            logger.info(f"[ConversationManager] 🎤 Applied natural female conversational style")
            
            # 🔥 EXISTING: Prepend acknowledgment based on workflow type
            # 🔥 FIX: DO NOT add acknowledgments for GREETINGS or NATURAL CONVERSATION (use response as-is)
            from ..llm.acknowledgments import AcknowledgmentGenerator, WORKFLOW_TO_ACKNOWLEDGMENT, AcknowledgmentType
            
            # Get workflow type from routing context if available
            workflow_type = "general_llm_conversation"
            if routing_context and routing_context.get("workflow_type"):
                workflow_type = routing_context["workflow_type"]
            
            # 🔥 CRITICAL FIX: Skip acknowledgment for greetings and natural conversation
            # Natural conversations should respond with just the data, no extra prefix
            skip_acknowledgment = (
                workflow_type == "greeting_response" or 
                routing_context and routing_context.get("skip_acknowledgment", False)
            )
            
            if skip_acknowledgment:
                logger.info(f"[ConversationManager] 🎉 Greeting/Natural query detected - skipping acknowledgment prefix")
                # Use response as-is for greetings and natural queries
            else:
                # Add acknowledgment for booking and structured workflows
                ack_type = WORKFLOW_TO_ACKNOWLEDGMENT.get(workflow_type, AcknowledgmentType.GENERAL)
                acknowledgment = AcknowledgmentGenerator.get_acknowledgment(language, ack_type)
                
                # Prepend acknowledgment to response
                response_text = f"{acknowledgment} {response_text}"
                logger.info(f"[ConversationManager] 🎤 Added acknowledgment: {acknowledgment}")
            
            logger.info(f"[ConversationManager] ✅ Generated response: '{response_text[:60]}...'")
            
            # Update conversation history with original response
            conversation_history.append({"role": "user", "content": caller_text})
            conversation_history.append({"role": "assistant", "content": original_response_text})
            
            logger.info(f"[ConversationManager] 📚 Updated history: {len(conversation_history)} messages")
            
            # 🔥 NEW: Validate language compliance for non-English responses
            final_tts_text = original_response_text
            if language in ["hi", "bn"]:
                english_chars = sum(1 for c in original_response_text if ord(c) < 256 and c.isalpha())
                total_chars = len(original_response_text)
                english_ratio = english_chars / max(total_chars, 1)
                
                if english_ratio > 0.1:  # More than 10% English
                    logger.warning(f"[ConversationManager] ⚠️ CRITICAL: Language violation detected: {english_ratio:.1%} English in {language} response")
                    logger.warning(f"[ConversationManager]    Original: '{original_response_text[:100]}...'")
                    
                    # 🔥 AGGRESSIVE FIX: Call LLM again with STRICT mandate to fix language
                    logger.info(f"[ConversationManager] 🔄 Re-prompting LLM with strict language mandate...")
                    
                    try:
                        retranslate_messages = [
                            {
                                "role": "system",
                                "content": f"You MUST translate this response to 100% {language.upper()}. ZERO English words. Use ONLY native script. Respond with ONLY the translated text, nothing else."
                            },
                            {
                                "role": "user",
                                "content": f"Translate to {language}: {original_response_text}"
                            }
                        ]
                        
                        _t = time.perf_counter()
                        retranslate_response = llm_client.chat.completions.create(
                            model=OPENAI_MODEL,
                            messages=retranslate_messages,
                            # 🔥 FIX: Removed temperature parameter (conflicts with reasoning_effort on tool turns)
                            # 🔥 FIX: Explicitly set reasoning_effort="none" for consistency
                            max_completion_tokens=200,
                            reasoning_effort="none",  # Consistent with all other LLM calls
                        )
                        
                        timings['retranslate_ms'] = int((time.perf_counter() - _t) * 1000)
                        translated_text = retranslate_response.choices[0].message.content.strip()
                        if translated_text and len(translated_text) > 0:
                            final_tts_text = translated_text
                            logger.info(f"[ConversationManager] ✅ Re-translation successful: '{final_tts_text[:80]}...'")
                        else:
                            logger.warning(f"[ConversationManager] ⚠️ Re-translation returned empty, using flagged version")
                    except Exception as retranslate_error:
                        logger.error(f"[ConversationManager] ❌ Re-translation failed: {retranslate_error}")
                        logger.info(f"[ConversationManager]    └─ Will use TTS translation fallback")
                else:
                    logger.info(f"[ConversationManager] ✅ Language check passed: {language} response is {100-english_ratio*100:.0f}% native script")
            
            timings['total_ms'] = int((time.perf_counter() - turn_t0) * 1000)
            logger.info(f"[ConversationManager] ⏱️ LLM TURN TIMING: RAG={timings['rag_ms']}ms | "
                        f"LLM call 1={timings['llm1_ms']}ms | tool={timings['tool_ms']}ms "
                        f"({timings['tool_calls']} calls, tools_offered={timings['tools_offered']}) | "
                        f"LLM call 2={timings['llm2_ms']}ms | retranslate={timings['retranslate_ms']}ms | "
                        f"total={timings['total_ms']}ms")
            
            # 🔥 PHASE 13 FIX: Return both original (for TTS) and processed (for display)
            return {
                'tts_text': final_tts_text,  # Play this via TTS (may trigger translation if needed)
                'display_text': response_text,       # Show this in logs/UI
                'tts_params': tts_params,            # TTS parameters
                'conversation_history': conversation_history,
                'timings': timings,
            }
        
        except Exception as e:
            logger.error(f"[ConversationManager] ❌ LLM processing error: {e}", exc_info=True)
            fallback = "I'm having trouble processing that. Can you rephrase?"
            
            # 🔥 NEW: Add acknowledgment to fallback response
            from ..llm.acknowledgments import AcknowledgmentGenerator, AcknowledgmentType
            
            ack = AcknowledgmentGenerator.get_acknowledgment(language, AcknowledgmentType.ERROR)
            fallback = f"{ack} {fallback}"
            
            conversation_history.append({"role": "user", "content": caller_text})
            conversation_history.append({"role": "assistant", "content": fallback})
            logger.info(f"[ConversationManager] 📚 Updated history with fallback: {len(conversation_history)} messages")
            
            # 🔥 PHASE 13 FIX: Return structured response even on error
            return {
                'tts_text': fallback,
                'display_text': fallback,
                'tts_params': {},
                'conversation_history': conversation_history
            }
