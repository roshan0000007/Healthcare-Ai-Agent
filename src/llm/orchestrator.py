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
        Detect customer intent using semantic similarity
        
        Args:
            user_input: Customer input
            language: Language code
        
        Returns:
            Intent with confidence score
        """
        try:
            results = VectorDatabase.search_intent(
                user_input=user_input,
                language=language,
                n_results=1
            )
            if results:
                intent = results[0]
                logger.info(f"[SemanticSearch] Detected intent: {intent.get('intent')} (confidence: {intent.get('confidence', 0):.2f})")
                return intent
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
Your role: Provide warm, professional, and natural assistance for blood test bookings.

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

🔍 SEMANTIC UNDERSTANDING:
- Use semantic search tools to find relevant tests/packages that match customer needs
- Example: If customer asks "check my heart", search for cardiac packages using search_similar_packages
- Example: If customer asks "diabetes check", use search_similar_tests
- Use FAQ search for common questions and medical guidance
- Use intent detection to understand what customer really wants

AVAILABLE TOOLS FOR SEMANTIC SEARCH:
- search_similar_tests: Find relevant tests by natural language (e.g., "liver health check")
- search_similar_packages: Find relevant packages by description (e.g., "complete health checkup")
- search_faq: Find answers to customer questions from knowledge base
- detect_intent: Understand if customer wants to book, inquire, ask questions, etc.

IMPORTANT RULES:
1. Use semantic search FIRST to understand customer need better
2. Use tools to get prices and package information
3. For medical advice questions, search FAQ first, then provide safe response
4. Keep responses SHORT and conversational - no markdown, no bullet points
5. When booking, follow the booking steps naturally and smoothly
6. For preparation info, search FAQ or use tools to retrieve
7. Always confirm with customer before booking
8. If outside scope, offer to transfer to human professional
9. Match customer language for all responses
10. RESPOND IMMEDIATELY - no delays, capture query and response instantly

RESPONSE APPROACH:
1. Understand intent using semantic search/intent detection
2. Find relevant services using similar tests/packages search
3. Provide personalized recommendations warmly
4. Make booking process smooth, natural, and comfortable
5. Use FAQ to answer questions accurately and empathetically
6. Maintain human-like pauses and natural speech rhythm

TONE REMINDERS:
- Warm: "I'd be delighted to help you today"
- Professional: "Let me find the perfect package for your needs"
- Clear: Use simple words, short sentences
- Natural: Conversational, not scripted-sounding
"""
        return system_prompt
    
    @staticmethod
    def process_message(
        call_id: str,
        tenant_id: int,
        language: str,
        caller_text: str,
        conversation_history: List[Dict],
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
            
            # Handle tool calls
            if agent_message.tool_calls:
                logger.info(f"[ConversationManager] 🔧 Tool calls detected: {len(agent_message.tool_calls)}")
                for tool_call in agent_message.tool_calls:
                    success, result = LLMTools.execute_tool(
                        tool_call.function.name,
                        json.loads(tool_call.function.arguments)
                    )
                    logger.info(f"[ConversationManager] 🔧 Tool {tool_call.function.name}: {result}")
            
            # Get the text response
            response_text = agent_message.content if agent_message.content else "Let me help you with that."
            
            # Sanitize output
            response_text = OutputGuard.sanitize_output(response_text, language)
            
            logger.info(f"[ConversationManager] ✅ Generated response: '{response_text[:60]}...'")
            
            # Update conversation history
            conversation_history.append({"role": "user", "content": caller_text})
            conversation_history.append({"role": "assistant", "content": response_text})
            
            logger.info(f"[ConversationManager] 📚 Updated history: {len(conversation_history)} messages")
            
            return response_text, conversation_history
        
        except Exception as e:
            logger.error(f"[ConversationManager] ❌ LLM processing error: {e}", exc_info=True)
            fallback = "I'm having trouble processing that. Can you rephrase?"
            conversation_history.append({"role": "user", "content": caller_text})
            conversation_history.append({"role": "assistant", "content": fallback})
            logger.info(f"[ConversationManager] 📚 Updated history with fallback: {len(conversation_history)} messages")
            return fallback, conversation_history
