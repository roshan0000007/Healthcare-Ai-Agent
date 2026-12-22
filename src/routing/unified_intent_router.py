"""
Unified Intent Router - Single Source of Truth for Intent/Workflow Decisions

This module replaces 3 competing routing systems:
1. conversation_orchestrator.py intent routing
2. receptionist_flow.py _detect_booking_intent
3. semantic_search_engine.py detect_intent_semantically

Purpose: Centralized decision engine ensures every caller query uses the same
intent classification logic and receives correct workflow routing.

Author: Apollo Healthcare
"""

import json
import logging
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List, Tuple

logger = logging.getLogger(__name__)


class Intent(Enum):
    """All supported intents in the healthcare voice system"""
    
    # Greetings & Acknowledgements
    GREETING = "greeting"
    ACKNOWLEDGEMENT = "acknowledgement"
    THANK_YOU = "thank_you"
    
    # Healthcare Information
    GENERAL_HEALTHCARE_QUERY = "general_healthcare_query"
    TEST_INFORMATION = "test_information"
    TEST_PRICE = "test_price"
    TEST_PREPARATION = "test_preparation"
    PACKAGE_INFORMATION = "package_information"
    
    # Booking
    BOOK_TEST = "book_test"
    BOOK_PACKAGE = "book_package"
    BOOK_APPOINTMENT = "book_appointment"
    RESCHEDULE_BOOKING = "reschedule_booking"
    CANCEL_BOOKING = "cancel_booking"
    
    # Services
    HOME_COLLECTION = "home_collection"
    CENTRE_INFORMATION = "centre_information"
    RADIOLOGY_INFORMATION = "radiology_information"
    
    # Other
    UNKNOWN = "unknown"
    ESCALATE = "escalate"


class ResponseStrategy(Enum):
    """How to respond to the caller"""
    RETRIEVE_AND_ANSWER = "retrieve_and_answer"  # Fetch data and answer
    START_BOOKING = "start_booking"              # Initiate booking workflow
    CONTINUE_BOOKING = "continue_booking"        # Continue existing booking
    ASK_CLARIFICATION = "ask_clarification"      # Need more info
    ESCALATE_TO_HUMAN = "escalate_to_human"      # Transfer to agent
    DIRECT_RESPONSE = "direct_response"          # Send pre-generated response


@dataclass
class UnifiedIntentDecision:
    """Structured output from centralized LLM decision engine
    
    This dataclass represents the complete decision made by the unified router.
    Every field has a purpose in determining what action to take next.
    """
    # Core Decision
    intent: Intent = Intent.UNKNOWN
    confidence: float = 0.0  # 0.0-1.0
    
    # Context
    service_category: Optional[str] = None  # pathology, radiology, opd, etc.
    matched_service: Optional[Dict[str, Any]] = None  # test_id, package_id, service_name, price
    entities: Dict[str, Any] = field(default_factory=dict)  # Extracted entities (date, time, name, etc.)
    
    # Workflow
    workflow_type: Optional[str] = None  # booking_workflow, information_workflow, etc.
    response_strategy: Optional[ResponseStrategy] = None  # HOW to respond
    missing_information: List[str] = field(default_factory=list)  # What still needs collecting
    
    # Optional Components
    llm_response: Optional[str] = None  # Optional direct LLM response text
    fallback_response: Optional[str] = None  # If decision fails
    
    def __post_init__(self):
        """Validate decision after creation"""
        if isinstance(self.response_strategy, str):
            self.response_strategy = ResponseStrategy[self.response_strategy.upper()]


class UnifiedIntentRouter:
    """Centralized router replacing 3 competing routing systems
    
    This router:
    1. Takes caller input + context
    2. Calls LLM once to make unified intent decision
    3. Returns structured decision with workflow + response strategy
    4. Guarantees single source of truth for routing
    """
    
    @staticmethod
    async def make_decision(
        caller_input: str,
        language: str = "en",
        call_id: Optional[str] = None,
        tenant_id: int = 1,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        vector_db_context: Optional[Dict[str, Any]] = None,
    ) -> UnifiedIntentDecision:
        """
        Make unified intent/workflow decision using centralized logic.
        
        This is the SINGLE SOURCE OF TRUTH for routing decisions.
        Replaces competing logic in:
        - conversation_orchestrator.py
        - receptionist_flow.py _detect_booking_intent
        - semantic_search_engine.py detect_intent_semantically
        
        Args:
            caller_input: Transcribed caller speech (validated current turn)
            language: Call language (en/hi/bn) - default "en"
            call_id: Unique call ID - optional
            tenant_id: Tenant/organization ID - default 1
            conversation_history: Previous turns for context - optional
            vector_db_context: Pre-loaded vector DB context - optional
            
        Returns:
            UnifiedIntentDecision with authoritative intent + workflow
        """
        logger.info(f"[UnifiedRouter] 🎯 Making centralized intent decision")
        logger.info(f"[UnifiedRouter]    ├─ Input: '{caller_input[:60]}...'")
        logger.info(f"[UnifiedRouter]    ├─ Language: {language}")
        logger.info(f"[UnifiedRouter]    ├─ Tenant: {tenant_id}")
        logger.info(f"[UnifiedRouter]    └─ History turns: {len(conversation_history or [])}")
        
        try:
            # Step 1: Validate input
            if not caller_input or not caller_input.strip():
                logger.warning(f"[UnifiedRouter] ⚠️  Empty caller input")
                return UnifiedIntentDecision(
                    intent=Intent.UNKNOWN,
                    confidence=0.0,
                    fallback_response="I didn't hear anything. Could you please speak?"
                )
            
            # Step 2: Check for early patterns (greetings, acknowledgements)
            early_decision = UnifiedIntentRouter._check_early_patterns(caller_input, language)
            if early_decision:
                logger.info(f"[UnifiedRouter] ✅ Early pattern matched: {early_decision.intent.value}")
                return early_decision
            
            # Step 3: Retrieve vector DB context for semantic grounding
            if not vector_db_context:
                logger.info(f"[UnifiedRouter] 📚 Retrieving Vector DB context...")
                try:
                    from ..vector_db import VectorDatabase
                    # Use semantic_search method which is the unified search
                    vector_db_context = VectorDatabase.semantic_search(
                        query=caller_input,
                        language=language,
                        tenant_id=tenant_id or 1,
                        n_results=3,
                    )
                    logger.info(f"[UnifiedRouter]    ✅ Retrieved {len(vector_db_context or [])} context items")
                except Exception as vec_error:
                    logger.warning(f"[UnifiedRouter] ⚠️  Vector DB search failed: {vec_error}")
                    vector_db_context = None
            else:
                logger.info(f"[UnifiedRouter] 📚 Using pre-loaded Vector DB context")
            
            # Step 4: Build LLM prompt for structured decision
            system_prompt = UnifiedIntentRouter._build_decision_prompt(
                tenant_id, language, vector_db_context
            )
            
            user_prompt = UnifiedIntentRouter._build_user_prompt(
                caller_input, language, conversation_history or []
            )
            
            # Step 5: Call LLM for structured decision (ROUTING ONLY - NOT RESPONSE GENERATION)
            logger.info(f"[UnifiedRouter] 🤖 Calling LLM for unified decision...")
            try:
                # 🔥 PHASE 10 FIX: Call OpenAI LLM directly for routing decision
                # Do NOT call ConversationManager here - that causes circular dependency
                # ConversationManager is for RESPONSE GENERATION, not routing
                from openai import OpenAI
                from ..config import OPENAI_API_KEY, OPENAI_MODEL
                
                # Build history context from conversation
                history_context = ""
                if conversation_history:
                    history_lines = []
                    for turn in conversation_history[-5:]:  # Last 5 turns for context
                        speaker = turn.get('speaker', 'assistant')
                        text = turn.get('text', '').strip()
                        if text:
                            history_lines.append(f"{speaker}: {text}")
                    if history_lines:
                        history_context = "\n\nConversation history:\n" + "\n".join(history_lines)
                
                # Complete prompt for LLM
                complete_prompt = f"""{system_prompt}

User request: {user_prompt}{history_context}

Respond with ONLY a JSON object (no markdown, no quotes around JSON, no explanation):
{{
  "intent": "<one of: greeting, test_information, test_price, test_preparation, package_information, book_test, book_package, book_appointment, cancel_booking, reschedule_booking, home_collection, centre_information, radiology_information, general_healthcare_query, escalate, unknown>",
  "confidence": <0.0 to 1.0>,
  "service_category": "<pathology or radiology or opd or null>",
  "workflow_type": "<booking_workflow or information_workflow or general_conversation or null>",
  "response_strategy": "<retrieve_and_answer or start_booking or continue_booking or ask_clarification or escalate_to_human or direct_response>",
  "entities": {{"key": "value"}},
  "missing_information": []
}}
"""
                
                # Call OpenAI API directly
                llm_client = OpenAI(api_key=OPENAI_API_KEY)
                llm_response = ""
                
                try:
                    completion = llm_client.chat.completions.create(
                        model=OPENAI_MODEL or "gpt-6-luna",
                        messages=[
                            {"role": "user", "content": complete_prompt}
                        ],
                        # 🔥 FIX: Removed temperature=0.3 - gpt-6-luna uses default temperature only
                        max_completion_tokens=200,
                        timeout=5,
                    )
                    llm_response = completion.choices[0].message.content.strip()
                    logger.info(f"[UnifiedRouter] ✅ LLM response received: {len(llm_response)} chars")
                except Exception as openai_error:
                    logger.error(f"[UnifiedRouter] ❌ OpenAI API call failed: {openai_error}")
                    # Fallback to safe default
                    llm_response = json.dumps({
                        "intent": "unknown",
                        "confidence": 0.0,
                        "workflow_type": "general_conversation",
                        "response_strategy": "ask_clarification",
                    })
                    
            except Exception as llm_error:
                logger.error(f"[UnifiedRouter] ❌ LLM initialization failed: {llm_error}")
                llm_response = None
            
            # Step 6: Parse LLM response into UnifiedIntentDecision
            decision = UnifiedIntentRouter._parse_llm_response(
                llm_response, caller_input, language
            )
            
            logger.info(f"[UnifiedRouter] 📋 Final Decision:")
            logger.info(f"[UnifiedRouter]    ├─ Intent: {decision.intent.value}")
            logger.info(f"[UnifiedRouter]    ├─ Confidence: {decision.confidence:.2f}")
            logger.info(f"[UnifiedRouter]    ├─ Workflow: {decision.workflow_type}")
            logger.info(f"[UnifiedRouter]    └─ Strategy: {decision.response_strategy.value if decision.response_strategy else 'none'}")
            
            return decision
            
        except Exception as e:
            logger.error(f"[UnifiedRouter] ❌ Decision error: {e}", exc_info=True)
            return UnifiedIntentDecision(
                intent=Intent.UNKNOWN,
                confidence=0.0,
                fallback_response="I'm having trouble understanding. Could you rephrase that?"
            )
    
    @staticmethod
    def _check_early_patterns(text: str, language: str) -> Optional[UnifiedIntentDecision]:
        """Check for early-pattern intents (greetings, etc.) before calling LLM
        
        This reduces LLM calls for simple patterns like greetings.
        
        Args:
            text: Caller input
            language: Language code
            
        Returns:
            UnifiedIntentDecision if pattern matched, None otherwise
        """
        text_lower = text.lower().strip()
        
        # Greetings
        greeting_keywords = {
            'en': ['hi', 'hello', 'hey', 'good morning', 'good afternoon', 'good evening'],
            'hi': ['नमस्ते', 'नमस्कार', 'हेलो', 'हाय'],
            'bn': ['নমস্কার', 'হ্যালো', 'হাই'],
        }
        
        lang_greetings = greeting_keywords.get(language, greeting_keywords['en'])
        if any(greeting in text_lower for greeting in lang_greetings):
            logger.info(f"[UnifiedRouter] 🎯 Greeting pattern matched")
            return UnifiedIntentDecision(
                intent=Intent.GREETING,
                confidence=0.95,
                response_strategy=ResponseStrategy.DIRECT_RESPONSE,
                workflow_type="greeting_workflow"
            )
        
        # Booking keywords
        booking_keywords = {
            'en': ['book', 'appointment', 'slot', 'schedule', 'reserve', 'booking'],
            'hi': ['बुक', 'अपॉइंटमेंट', 'स्लॉट', 'शेड्यूल', 'रिज़र्व'],
            'bn': ['বুক', 'অ্যাপয়েন্টমেন্ট', 'স্লট', 'সময়'],
        }
        
        lang_booking = booking_keywords.get(language, booking_keywords['en'])
        if any(keyword in text_lower for keyword in lang_booking):
            logger.info(f"[UnifiedRouter] 🎯 Booking pattern matched")
            return UnifiedIntentDecision(
                intent=Intent.BOOK_TEST,
                confidence=0.85,
                response_strategy=ResponseStrategy.START_BOOKING,
                workflow_type="booking_workflow"
            )
        
        return None
    
    @staticmethod
    def _build_decision_prompt(tenant_id: int, language: str, vector_db_context: Optional[Dict]) -> str:
        """Build system prompt for structured LLM decision
        
        Args:
            tenant_id: Tenant ID for context
            language: Language code
            vector_db_context: Vector DB search results
            
        Returns:
            System prompt string
        """
        context_str = ""
        if vector_db_context:
            context_str = f"\n\nRelevant knowledge base context:\n{json.dumps(vector_db_context, indent=2)}"
        
        return f"""You are a healthcare appointment routing assistant for Apollo Healthcare (Tenant {tenant_id}).

Your task: Analyze the caller's input and make a STRUCTURED INTENT DECISION.

You must respond with ONLY a valid JSON object with these exact fields:
{{
    "intent": "booking_test|test_information|general_healthcare_query|greeting|unknown|...",
    "confidence": 0.0,
    "service_category": "pathology|radiology|opd|general|null",
    "matched_service": {{"name": "...", "id": 123, "price": 299}} or null,
    "entities": {{"date": "2024-01-16", "mode": "home", "patient_name": "..."}} or {{}},
    "workflow_type": "booking_workflow|information_workflow|escalation_workflow|general_workflow",
    "response_strategy": "retrieve_and_answer|start_booking|ask_clarification|escalate_to_human|direct_response",
    "missing_information": ["field1", "field2"] or [],
    "llm_response": "Optional text response" or null
}}

Rules:
1. CONFIDENCE must be a float 0.0-1.0
2. Only include matched_service if you are CONFIDENT about the service
3. If uncertain (confidence < 0.6), set response_strategy to "ask_clarification"
4. If caller has medical emergency, set intent to "escalate"
5. Language of response should match input language (en/hi/bn)

{context_str}

IMPORTANT: Return ONLY the JSON object, no other text."""

    @staticmethod
    def _build_user_prompt(caller_input: str, language: str, conversation_history: List[Dict]) -> str:
        """Build user prompt for structured decision
        
        Args:
            caller_input: Current caller input
            language: Language code
            conversation_history: Previous conversation turns
            
        Returns:
            User prompt string
        """
        history_str = ""
        if conversation_history:
            history_str = "Previous conversation turns:\n"
            for turn in conversation_history[-3:]:  # Last 3 turns
                speaker = turn.get('speaker', 'unknown')
                text = turn.get('text', '')
                history_str += f"- {speaker}: {text}\n"
        
        return f"""Current caller input: "{caller_input}"

{history_str}

Analyze this input and respond with the JSON decision object (no other text)."""

    @staticmethod
    def _parse_llm_response(response_text: str, caller_input: str, language: str) -> UnifiedIntentDecision:
        """Parse LLM response into UnifiedIntentDecision
        
        Args:
            response_text: LLM response text
            caller_input: Original caller input
            language: Language code
            
        Returns:
            UnifiedIntentDecision
        """
        logger.info(f"[UnifiedRouter] 📝 Parsing LLM response...")
        
        try:
            # Extract JSON from response
            if not response_text:
                logger.warning(f"[UnifiedRouter] ⚠️  Empty LLM response")
                return UnifiedIntentDecision(
                    intent=Intent.UNKNOWN,
                    confidence=0.0,
                    fallback_response="I'm having trouble processing that request."
                )
            
            # Find JSON in response
            json_start = response_text.find('{')
            json_end = response_text.rfind('}') + 1
            
            if json_start < 0 or json_end <= json_start:
                logger.warning(f"[UnifiedRouter] ⚠️  No JSON found in LLM response")
                logger.warning(f"[UnifiedRouter]    Response: {response_text[:100]}")
                return UnifiedIntentDecision(
                    intent=Intent.UNKNOWN,
                    confidence=0.3,
                    llm_response=response_text
                )
            
            json_str = response_text[json_start:json_end]
            data = json.loads(json_str)
            
            logger.info(f"[UnifiedRouter] ✅ JSON parsed successfully")
            logger.info(f"[UnifiedRouter]    Intent: {data.get('intent')}")
            logger.info(f"[UnifiedRouter]    Confidence: {data.get('confidence')}")
            
            # Map to enum and create decision
            intent_name = data.get('intent', 'unknown').upper()
            
            # Clean up intent name (replace hyphens with underscores)
            intent_name = intent_name.replace('-', '_')
            
            intent = Intent.UNKNOWN
            if intent_name in Intent.__members__:
                intent = Intent[intent_name]
            else:
                logger.warning(f"[UnifiedRouter] ⚠️  Unknown intent: {intent_name}")
            
            # Parse response strategy
            strategy_str = data.get('response_strategy', 'direct_response').upper()
            strategy_str = strategy_str.replace('-', '_')
            
            response_strategy = None
            if strategy_str in ResponseStrategy.__members__:
                response_strategy = ResponseStrategy[strategy_str]
            else:
                logger.warning(f"[UnifiedRouter] ⚠️  Unknown strategy: {strategy_str}")
                response_strategy = ResponseStrategy.DIRECT_RESPONSE
            
            # Create decision
            decision = UnifiedIntentDecision(
                intent=intent,
                confidence=float(data.get('confidence', 0.5)),
                service_category=data.get('service_category'),
                matched_service=data.get('matched_service'),
                entities=data.get('entities', {}),
                workflow_type=data.get('workflow_type', 'general_workflow'),
                response_strategy=response_strategy,
                missing_information=data.get('missing_information', []),
                llm_response=response_text
            )
            
            logger.info(f"[UnifiedRouter] ✅ Decision created: {intent.value} (conf: {decision.confidence:.2f})")
            return decision
            
        except json.JSONDecodeError as je:
            logger.error(f"[UnifiedRouter] ❌ JSON parse error: {je}")
            logger.warning(f"[UnifiedRouter]    Response: {response_text[:100]}")
            return UnifiedIntentDecision(
                intent=Intent.UNKNOWN,
                confidence=0.0,
                llm_response=response_text
            )
        except Exception as e:
            logger.error(f"[UnifiedRouter] ❌ Parse error: {e}")
            return UnifiedIntentDecision(
                intent=Intent.UNKNOWN,
                confidence=0.0,
                fallback_response="I'm having trouble processing your request. Could you try again?"
            )


# For backward compatibility - export the old name
UnifiedDecision = UnifiedIntentDecision
