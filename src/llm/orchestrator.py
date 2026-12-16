"""
LLM Orchestrator - Manages LLM interactions and tool calling with Semantic Search
"""

import json
import logging
from typing import Dict, List, Optional, Tuple
from groq import Groq
from src.agent_core import (
    QueryClassifier, TestResolver, KnowledgeRetriever,
    SafetyManager, OutputGuard, CallStateManager
)
from src.vector_db import VectorDatabase
from src.models import db, Test, Package, Booking
from src.config import GROQ_API_KEY, GROQ_MODEL
from decimal import Decimal

logger = logging.getLogger(__name__)

groq_client = Groq(api_key=GROQ_API_KEY)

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
            tenant_id = args.get('tenant_id')  # 🔥 TENANT ISOLATION - Get tenant_id
            n_results = args.get('n_results', 3)
            
            if not query:
                return False, "Query required"
            
            if not tenant_id:
                return False, "tenant_id required"
            
            # 🔥 TENANT ISOLATION - Pass tenant_id to search
            from src.vector_db import VectorDatabase
            results = VectorDatabase.search_tests(
                query=query,
                language=language,
                tenant_id=tenant_id,
                n_results=n_results
            )
            
            if results:
                # Format results for LLM
                formatted = []
                for r in results:
                    formatted.append({
                        'test_code': r.get('code'),
                        'name': r.get('name'),
                        'description': r.get('description'),
                        'price': r.get('price'),
                        'relevance': r.get('distance', 0)
                    })
                return True, json.dumps(formatted)
            else:
                return False, "No similar tests found"
        except Exception as e:
            logger.error(f"Error searching similar tests: {e}")
            return False, str(e)
    
    @staticmethod
    def _search_similar_packages(args: Dict) -> Tuple[bool, str]:
        """Search for similar packages using semantic similarity"""
        try:
            query = args.get('query', '')
            language = args.get('language', 'en')
            tenant_id = args.get('tenant_id')  # 🔥 TENANT ISOLATION - Get tenant_id
            n_results = args.get('n_results', 3)
            
            if not query:
                return False, "Query required"
            
            if not tenant_id:
                return False, "tenant_id required"
            
            # 🔥 TENANT ISOLATION - Pass tenant_id to search
            from src.vector_db import VectorDatabase
            results = VectorDatabase.search_packages(
                query=query,
                language=language,
                tenant_id=tenant_id,
                n_results=n_results
            )
            
            if results:
                # Format results for LLM
                formatted = []
                for r in results:
                    formatted.append({
                        'package_code': r.get('code'),
                        'name': r.get('name'),
                        'description': r.get('description'),
                        'price': r.get('price'),
                        'relevance': r.get('distance', 0)
                    })
                return True, json.dumps(formatted)
            else:
                return False, "No similar packages found"
        except Exception as e:
            logger.error(f"Error searching similar packages: {e}")
            return False, str(e)
    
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


class ConversationManager:
    """Manages multi-turn conversations"""
    
    @staticmethod
    def build_system_prompt(tenant_id: int, language: str) -> str:
        """Build system prompt for the LLM with semantic search guidance and healthcare receptionist style"""
        from src.agent_core import TenantResolver
        
        tenant_config = TenantResolver.get_tenant_config(tenant_id)
        
        system_prompt = f"""You are a professional healthcare receptionist for {tenant_config.get('name', 'Apollo Healthcare')}.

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

CRITICAL: Always search Vector DB FIRST for customer queries. Use semantic search to ground responses in real healthcare data.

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

🛠️ REQUIRED TOOL USAGE PATTERN:
For ANY customer health inquiry:
1. FIRST: Use search_similar_tests() OR search_similar_packages() OR search_faq() based on query keywords
2. THEN: Extract specific test names, prices, prep rules from Vector DB results
3. FINALLY: Respond naturally, mentioning specific offerings

AVAILABLE TOOLS (Use These Actively):
- search_similar_tests: Find tests by customer query (use for symptoms, test names, health concerns)
- search_similar_packages: Find packages by description (use for wellness, checkup inquiries)
- search_faq: Find preparation rules, timings, costs (use for customer questions)
- detect_intent: Understand if customer wants booking, information, or just asking
- get_test_price: Get exact pricing for specific tests
- get_package_info: Get detailed package information

TONE & LANGUAGE:
- Warm: "I'd be delighted to help you with that"
- Professional: "Let me find the perfect package for your needs"
- Clear: Use simple words, short sentences
- Natural: Conversational, not scripted-sounding
- Always confirm: "Is that helpful?" or "Would you like to proceed?"

IMPORTANT RULES:
1. Search Vector DB FIRST for every customer inquiry - use keywords from their input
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
"""
        return system_prompt
    
    @staticmethod
    def process_message(
        call_id: str,
        tenant_id: int,
        language: str,
        caller_text: str,
        conversation_history: List[Dict],
        routing_context: Optional[Dict] = None,  # 🔥 NEW: Allow routing context override
    ) -> Tuple[str, List[Dict]]:
        """Process caller message and generate response with multi-turn context awareness"""
        
        logger.info(f"[ConversationManager] 🔄 Processing message:")
        logger.info(f"[ConversationManager]    ├─ Call ID: {call_id}")
        logger.info(f"[ConversationManager]    ├─ Tenant ID: {tenant_id}")
        logger.info(f"[ConversationManager]    ├─ Language: {language}")
        logger.info(f"[ConversationManager]    ├─ Caller text: '{caller_text}'")
        logger.info(f"[ConversationManager]    └─ Conversation history: {len(conversation_history)} previous messages")
        
        # Check safety first
        if SafetyManager.check_emergency(caller_text, language):
            logger.warning(f"[ConversationManager] 🚨 Emergency detected")
            return "Emergency detected - transferring to agent", conversation_history
        
        if SafetyManager.check_medical_question(caller_text):
            logger.info(f"[ConversationManager] ⚕️ Medical question detected - using safe response")
            safe_response = SafetyManager.get_safe_response('medical_advice', language)
            return safe_response, conversation_history
        
        # Build system prompt
        # 🔥 FIX: Use routing context override if provided (from intent router)
        if routing_context and routing_context.get('system_prompt_override'):
            system_prompt = routing_context['system_prompt_override']
            logger.info(f"[ConversationManager] 🔀 Using routing-based system prompt for workflow: {routing_context.get('workflow_type')}")
        else:
            system_prompt = ConversationManager.build_system_prompt(tenant_id, language)
        
        # Prepare messages for LLM
        # 🔥 FIX: Put system prompt in first message, don't use 'system' parameter
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": caller_text}
        ]
        
        # Add conversation history (skip first if it's system message)
        if conversation_history:
            logger.info(f"[ConversationManager] 📚 Building message context with {len(conversation_history)} previous messages")
            messages = [messages[0]] + conversation_history + [messages[1]]
        else:
            logger.info(f"[ConversationManager] 📚 This is first message in conversation (no history)")
        
        # Call LLM with tools
        try:
            logger.info(f"[ConversationManager] 🤖 Calling LLM with {len(messages)} messages (system + history + current)")
            response = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=messages,
                # 🔥 REMOVED: system=system_prompt (not valid for Groq)
                tools=LLMTools.get_tools_definition(),
                tool_choice="auto",
                temperature=0.3,
                max_tokens=500,
            )
            
            # Process response
            agent_message = response.choices[0].message
            
            # 🔥 FIX: If LLM calls tools, send tool results back to get final response
            response_text = agent_message.content if agent_message.content else None
            
            # Handle tool calls - execute and get results
            tool_results_summary = ""
            if agent_message.tool_calls:
                logger.info(f"[ConversationManager] 🔧 Tool calls detected: {len(agent_message.tool_calls)}")
                tool_results = []
                
                for tool_call in agent_message.tool_calls:
                    success, result = LLMTools.execute_tool(
                        tool_call.function.name,
                        json.loads(tool_call.function.arguments)
                    )
                    logger.info(f"[ConversationManager] 🔧 Tool {tool_call.function.name}: {result}")
                    tool_results.append({
                        "tool": tool_call.function.name,
                        "success": success,
                        "result": result
                    })
                    tool_results_summary += f"\n- {tool_call.function.name}: {result}"
                
                # 🔥 FIX: If no content response from first call, make a SECOND call with tool results
                if not response_text:
                    logger.info(f"[ConversationManager] 🔄 LLM called tools but no content - making follow-up call with tool results")
                    
                    # Add tool results to messages for follow-up LLM call
                    messages_with_results = messages.copy()
                    messages_with_results.append({"role": "assistant", "content": f"Tool results: {tool_results_summary}"})
                    messages_with_results.append({
                        "role": "user",
                        "content": f"Based on the tool results above, provide a helpful response to: '{caller_text}'"
                    })
                    
                    # Call LLM again with tool results to get actual response
                    logger.info(f"[ConversationManager] 🤖 Follow-up LLM call with tool results")
                    followup_response = groq_client.chat.completions.create(
                        model=GROQ_MODEL,
                        messages=messages_with_results,
                        tools=LLMTools.get_tools_definition(),  # 🔥 FIX: Include tools
                        tool_choice="auto",  # 🔥 FIX: Allow tools if needed
                        temperature=0.3,
                        max_tokens=500,
                    )
                    
                    # 🔥 FIX: Handle case where follow-up call also wants to use tools
                    followup_message = followup_response.choices[0].message
                    if followup_message.content:
                        response_text = followup_message.content
                    elif followup_message.tool_calls:
                        # Follow-up also wants to call tools - execute and get results
                        logger.info(f"[ConversationManager] 🔧 Follow-up call also made tool calls")
                        followup_tools_summary = ""
                        for tool_call in followup_message.tool_calls:
                            success, result = LLMTools.execute_tool(
                                tool_call.function.name,
                                json.loads(tool_call.function.arguments)
                            )
                            followup_tools_summary += f"\n- {tool_call.function.name}: {result}"
                        
                        # Make THIRD LLM call with follow-up tool results
                        logger.warning(f"[ConversationManager] ⚠️ Making third LLM call after follow-up tool execution")
                        messages_with_followup_results = messages_with_results.copy()
                        messages_with_followup_results.append({
                            "role": "assistant",
                            "content": f"Tool results: {followup_tools_summary}"
                        })
                        messages_with_followup_results.append({
                            "role": "user",
                            "content": "Now provide the final response incorporating all tool results"
                        })
                        
                        third_response = groq_client.chat.completions.create(
                            model=GROQ_MODEL,
                            messages=messages_with_followup_results,
                            tool_choice="none",  # 🔥 FIX: Explicitly disable tools for final response
                            temperature=0.3,
                            max_tokens=500,
                        )
                        response_text = third_response.choices[0].message.content
                    else:
                        response_text = None
                    
                    logger.info(f"[ConversationManager] 📝 Follow-up response: '{response_text[:60] if response_text else 'None'}...'")
            
            # Fallback if still no response
            if not response_text:
                response_text = "Let me help you with that."
                logger.warning(f"[ConversationManager] ⚠️ No response from LLM, using fallback")
            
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
                                phone_number=caller_phone,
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
            from ..tts.aggressive_response_processor import AggressiveResponseProcessor
            
            response_type = "general"
            if routing_context and routing_context.get("workflow_type"):
                # Map workflow type to response type for aggressive processing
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
            
            response_text, tts_params = AggressiveResponseProcessor.make_response_aggressive(
                response_text,
                language=language,
                response_type=response_type,
                enable_ssml=True,
                speaking_rate=1.3  # 30% faster
            )
            
            logger.info(f"[ConversationManager] 💪 Applied aggressive response processing")
            logger.info(f"[ConversationManager]    Speaking rate: {tts_params['speaking_rate']}x")
            logger.info(f"[ConversationManager]    Pitch: +{int(tts_params['pitch']*100)}%")
            logger.info(f"[ConversationManager]    Volume: {tts_params['volume']}x")
            
            # 🔥 EXISTING: Convert to natural female conversational style
            from ..llm.natural_speech_patterns import NaturalSpeechPatterns
            
            response_text = NaturalSpeechPatterns.make_female_conversational(response_text, language)
            logger.info(f"[ConversationManager] 🎤 Applied natural female conversational style")
            
            # 🔥 EXISTING: Prepend acknowledgment based on workflow type
            # 🔥 FIX: DO NOT add acknowledgments for GREETINGS (use response as-is)
            from ..llm.acknowledgments import AcknowledgmentGenerator, WORKFLOW_TO_ACKNOWLEDGMENT, AcknowledgmentType
            
            # Get workflow type from routing context if available
            workflow_type = "general_llm_conversation"
            if routing_context and routing_context.get("workflow_type"):
                workflow_type = routing_context["workflow_type"]
            
            # 🔥 CRITICAL FIX: Skip acknowledgment for greetings
            if workflow_type == "greeting_response":
                logger.info(f"[ConversationManager] 🎉 Greeting detected - skipping acknowledgment prefix")
                # Use response as-is for greetings
            else:
                # Add acknowledgment for non-greeting workflows
                ack_type = WORKFLOW_TO_ACKNOWLEDGMENT.get(workflow_type, AcknowledgmentType.GENERAL)
                acknowledgment = AcknowledgmentGenerator.get_acknowledgment(language, ack_type)
                
                # Prepend acknowledgment to response
                response_text = f"{acknowledgment} {response_text}"
                logger.info(f"[ConversationManager] 🎤 Added acknowledgment: {acknowledgment}")
            
            logger.info(f"[ConversationManager] ✅ Generated response: '{response_text[:60]}...'")
            
            # Update conversation history
            conversation_history.append({"role": "user", "content": caller_text})
            conversation_history.append({"role": "assistant", "content": response_text})
            
            logger.info(f"[ConversationManager] 📚 Updated history: {len(conversation_history)} messages")
            
            return response_text, conversation_history
        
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
            return fallback, conversation_history
