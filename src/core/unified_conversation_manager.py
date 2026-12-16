"""
PHASE 7: Unified Conversation State Management
Single source of truth for all conversation-related state
Integrates: semantic understanding, intent detection, booking workflow, response tracking
Replaces fragmented state from: ConversationStateMachine, CallStateMachineV2, various trackers
"""

import logging
import json
from typing import Optional, Dict, List, Tuple, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


# =================================================================
# DATA STRUCTURES
# =================================================================

@dataclass
class ConversationTurn:
    """Single turn in conversation"""
    turn_number: int
    timestamp: datetime
    
    # Caller input
    caller_input: str
    caller_input_confidence: float              # STT confidence
    caller_input_language: str
    
    # Intent & entities
    detected_intent: str
    detected_entities: Dict[str, Any] = field(default_factory=dict)
    intent_confidence: float = 0.0
    
    # System response
    system_response: str
    response_id: str
    response_duration_ms: Optional[float] = None
    
    # Booking state at this turn
    booking_phase_before: str = ""
    booking_phase_after: str = ""
    booking_fields_updated: List[str] = field(default_factory=list)
    
    # Metadata
    turn_duration_ms: float = 0.0  # Time from input to response complete


@dataclass
class UnifiedConversationState:
    """
    Single source of truth for complete conversation state
    Integrates: call metadata, conversation flow, semantic understanding, booking state, response tracking
    """
    
    # === CALL METADATA ===
    call_id: str
    tenant_id: int
    caller_number: str              # E164 format
    language: str = 'en'            # Caller's language
    call_start_time: datetime = field(default_factory=datetime.now)
    call_end_time: Optional[datetime] = None
    
    # === CONVERSATION FLOW ===
    conversation_phase: str = 'greeting'    # greeting, booking, info_query, etc.
    turn_number: int = 0
    total_turns: int = 0
    
    # === CONVERSATION HISTORY ===
    # Store all turns for context
    turns: List[ConversationTurn] = field(default_factory=list)
    
    # Latest turn context
    last_caller_input: Optional[str] = None
    last_system_response: Optional[str] = None
    last_turn_timestamp: Optional[datetime] = None
    
    # === SEMANTIC UNDERSTANDING (PHASE 5) ===
    language_detected: Optional[str] = None
    detected_intent: Optional[str] = None             # Current turn intent
    detected_entities: Dict[str, Any] = field(default_factory=dict)
    
    # === BOOKING STATE (PHASE 6) - Embedded ===
    # Booking workflow integrated directly
    booking_phase: Optional[str] = None
    booking_service_id: Optional[int] = None
    booking_service_name: Optional[str] = None
    booking_date: Optional[str] = None
    booking_time: Optional[str] = None
    booking_patient_name: Optional[str] = None
    booking_patient_age: Optional[int] = None
    booking_patient_gender: Optional[str] = None
    booking_collection_mode: Optional[str] = None
    booking_collection_address: Optional[str] = None
    booking_ref: Optional[str] = None
    
    # === CALL STATE ===
    is_active: bool = True
    call_status: str = 'greeting_pending'    # greeting_played, waiting_input, processing, etc.
    
    # === RESPONSE TRACKING ===
    current_response_id: Optional[str] = None
    
    # === PERSISTENCE ===
    created_at: datetime = field(default_factory=datetime.now)
    last_updated: datetime = field(default_factory=datetime.now)
    last_persisted: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize for Redis storage"""
        data = {
            'call_id': self.call_id,
            'tenant_id': self.tenant_id,
            'caller_number': self.caller_number,
            'language': self.language,
            'call_start_time': self.call_start_time.isoformat(),
            'conversation_phase': self.conversation_phase,
            'turn_number': self.turn_number,
            'total_turns': self.total_turns,
            'last_caller_input': self.last_caller_input,
            'last_system_response': self.last_system_response,
            'is_active': self.is_active,
            'call_status': self.call_status,
            'detected_intent': self.detected_intent,
            'detected_entities': self.detected_entities,
            'booking_phase': self.booking_phase,
            'booking_service_id': self.booking_service_id,
            'booking_service_name': self.booking_service_name,
            'booking_date': self.booking_date,
            'booking_time': self.booking_time,
            'booking_patient_name': self.booking_patient_name,
            'booking_ref': self.booking_ref,
            # Store only last 10 turns for context window
            'turns': [
                {
                    'turn': t.turn_number,
                    'caller_input': t.caller_input[:100],
                    'detected_intent': t.detected_intent,
                    'system_response': t.system_response[:100],
                    'timestamp': t.timestamp.isoformat()
                }
                for t in self.turns[-10:]
            ],
            'last_updated': self.last_updated.isoformat()
        }
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UnifiedConversationState':
        """Deserialize from Redis"""
        return cls(
            call_id=data['call_id'],
            tenant_id=data['tenant_id'],
            caller_number=data['caller_number'],
            language=data.get('language', 'en'),
            conversation_phase=data.get('conversation_phase', 'greeting'),
            turn_number=data.get('turn_number', 0),
            total_turns=data.get('total_turns', 0),
            last_caller_input=data.get('last_caller_input'),
            last_system_response=data.get('last_system_response'),
            is_active=data.get('is_active', True),
            call_status=data.get('call_status', 'greeting_pending'),
            detected_intent=data.get('detected_intent'),
            detected_entities=data.get('detected_entities', {}),
            booking_phase=data.get('booking_phase'),
            booking_service_id=data.get('booking_service_id'),
            booking_service_name=data.get('booking_service_name'),
            booking_date=data.get('booking_date'),
            booking_time=data.get('booking_time'),
            booking_patient_name=data.get('booking_patient_name'),
            booking_patient_age=data.get('booking_patient_age'),
            booking_patient_gender=data.get('booking_patient_gender'),
            booking_collection_mode=data.get('booking_collection_mode'),
            booking_collection_address=data.get('booking_collection_address'),
            booking_ref=data.get('booking_ref')
        )


# =================================================================
# CONVERSATION MANAGER
# =================================================================

class UnifiedConversationManager:
    """
    Unified manager for complete conversation lifecycle
    Single source of truth for all conversation state
    """
    
    async def initialize_call(
        self,
        call_id: str,
        tenant_id: int,
        caller_number: str,
        language: str = 'en'
    ) -> UnifiedConversationState:
        """
        Create new conversation state for incoming call
        
        Args:
            call_id: Unique call identifier
            tenant_id: Tenant/organization ID
            caller_number: Caller's phone number (E164 format)
            language: Detected or preferred language
        
        Returns:
            Initial conversation state
        """
        
        state = UnifiedConversationState(
            call_id=call_id,
            tenant_id=tenant_id,
            caller_number=caller_number,
            language=language,
            call_start_time=datetime.now(),
            conversation_phase='greeting',
            turn_number=0,
            total_turns=0,
            is_active=True,
            call_status='greeting_pending'
        )
        
        # Persist to Redis
        await self._persist_state(state)
        
        logger.info(f"[ConvMgr] ✅ Call initialized: {call_id}, Language: {language}")
        return state
    
    async def process_turn(
        self,
        call_id: str,
        caller_input: str,
        stt_confidence: float = 0.95
    ) -> Tuple[UnifiedConversationState, str]:
        """
        Process single conversation turn
        
        Input Flow:
        1. Load state from Redis (preserves context)
        2. Extract semantic entities (PHASE 5)
        3. Detect intent (PHASE 4)
        4. Update booking state if applicable (PHASE 6)
        5. Generate response
        6. Record turn
        7. Persist state
        
        Args:
            call_id: Call identifier
            caller_input: Transcribed caller input
            stt_confidence: Confidence score from STT (0.0-1.0)
        
        Returns:
            (updated_state, response_text)
        """
        
        # [1] Load current state
        state = await self.load_state(call_id)
        if not state:
            logger.error(f"[ConvMgr] ❌ State not found for call {call_id}")
            return None, "I'm sorry, something went wrong. Please call back."
        
        state.turn_number += 1
        state.total_turns += 1
        turn_start = datetime.now()
        
        logger.info(f"[ConvMgr] 📞 Turn {state.turn_number}: {caller_input[:60]}")
        
        try:
            # [2] Extract semantic entities
            from src.semantic import (
                SemanticUnderstandingEngine,
                ContextInterpreter,
                ConversationContext
            )
            
            entities = SemanticUnderstandingEngine.analyze(
                caller_input,
                state.language
            )
            
            # [3] Determine intent based on conversation phase
            intent, response = await self._handle_input_by_phase(
                state, caller_input, entities
            )
            
            # [4] Record turn
            turn_duration = (datetime.now() - turn_start).total_seconds() * 1000
            
            turn = ConversationTurn(
                turn_number=state.turn_number,
                timestamp=datetime.now(),
                caller_input=caller_input,
                caller_input_confidence=stt_confidence,
                caller_input_language=state.language,
                detected_intent=intent,
                detected_entities=entities,
                intent_confidence=stt_confidence,
                system_response=response,
                response_id=f"resp-{state.call_id}-{state.turn_number}",
                turn_duration_ms=turn_duration
            )
            
            state.turns.append(turn)
            state.last_caller_input = caller_input
            state.last_system_response = response
            state.last_turn_timestamp = datetime.now()
            state.detected_intent = intent
            state.detected_entities = entities
            
            # [5] Check if booking complete
            if state.booking_phase == 'BOOKING_COMPLETE':
                state.conversation_phase = 'booking_complete'
            
            state.last_updated = datetime.now()
            state.call_status = 'processed'
            
            # [6] Persist state
            await self._persist_state(state)
            
            logger.info(f"[ConvMgr] ✅ Turn {state.turn_number} processed")
            
            return state, response
        
        except Exception as e:
            logger.error(f"[ConvMgr] ❌ Error processing turn: {e}", exc_info=True)
            return state, "Sorry, I encountered an issue. Could you please repeat?"
    
    async def end_call(self, call_id: str) -> Dict[str, Any]:
        """
        End call and generate final record
        
        Returns:
        - Call summary (duration, turns, booking status)
        - Transcript archive
        """
        
        state = await self.load_state(call_id)
        if not state:
            return {'status': 'error', 'message': 'State not found'}
        
        state.is_active = False
        state.call_end_time = datetime.now()
        call_duration = (state.call_end_time - state.call_start_time).total_seconds()
        
        summary = {
            'call_id': call_id,
            'duration_seconds': call_duration,
            'total_turns': state.total_turns,
            'language': state.language,
            'conversation_phase': state.conversation_phase,
            'booking_phase': state.booking_phase,
            'booking_ref': state.booking_ref,
            'booking_complete': state.booking_phase == 'BOOKING_COMPLETE',
            'transcript': [
                {
                    'turn': t.turn_number,
                    'caller': t.caller_input,
                    'system': t.system_response,
                    'intent': t.detected_intent
                }
                for t in state.turns
            ]
        }
        
        # Persist final state
        await self._persist_state(state)
        
        logger.info(f"[ConvMgr] 📋 Call ended: {call_id}, Duration: {call_duration:.0f}s, Turns: {state.total_turns}")
        
        return summary
    
    # ================================================================
    # Private Helpers
    # ================================================================
    
    async def _handle_input_by_phase(
        self,
        state: UnifiedConversationState,
        caller_input: str,
        entities: Dict[str, List[Any]]
    ) -> Tuple[str, str]:
        """
        Route input handling based on conversation phase
        
        Returns:
        (detected_intent, response_text)
        """
        
        # Determine what phase to be in
        if 'services' in entities and entities['services']:
            # Service mentioned - likely booking intent
            intent = 'BOOKING'
            state.conversation_phase = 'booking'
            
            # Update booking state
            service_entity = entities['services'][0]
            state.booking_service_name = service_entity.value
            state.booking_service_id = service_entity.service_id
            
            response = await self._handle_booking_input(state, caller_input, entities)
        
        elif 'dates' in entities and entities['dates'] and state.booking_phase:
            # Date mentioned in booking context
            intent = 'BOOKING'
            date_entity = entities['dates'][0]
            state.booking_date = date_entity.normalized_value
            response = await self._handle_booking_input(state, caller_input, entities)
        
        elif ('timess' in entities or 'times' in entities) and state.booking_phase:
            # Time mentioned in booking context
            intent = 'BOOKING'
            response = await self._handle_booking_input(state, caller_input, entities)
        
        else:
            # Information query or general input
            intent = 'INFO_QUERY'
            state.conversation_phase = 'info_query'
            response = await self._handle_info_query(caller_input, entities, state.language)
        
        return intent, response
    
    async def _handle_booking_input(
        self,
        state: UnifiedConversationState,
        caller_input: str,
        entities: Dict[str, List[Any]]
    ) -> str:
        """Handle input during booking workflow"""
        
        # Determine what field to collect next
        pending_fields = []
        
        if not state.booking_service_id:
            pending_fields.append('service')
        if not state.booking_date:
            pending_fields.append('date')
        if not state.booking_time:
            pending_fields.append('time')
        if not state.booking_patient_name:
            pending_fields.append('name')
        if not state.booking_patient_age:
            pending_fields.append('age')
        if not state.booking_patient_gender:
            pending_fields.append('gender')
        if not state.booking_collection_mode:
            pending_fields.append('collection_mode')
        
        # Apply extracted entities
        if 'services' in entities and entities['services']:
            service = entities['services'][0]
            state.booking_service_name = service.value
            state.booking_service_id = service.service_id
            if 'service' in pending_fields:
                pending_fields.remove('service')
        
        if 'dates' in entities and entities['dates']:
            date = entities['dates'][0]
            state.booking_date = date.normalized_value
            if 'date' in pending_fields:
                pending_fields.remove('date')
        
        if 'times' in entities and entities['times']:
            time = entities['times'][0]
            state.booking_time = time.value
            if 'time' in pending_fields:
                pending_fields.remove('time')
        
        # Update booking phase
        if not pending_fields:
            state.booking_phase = 'CONFIRMATION'
            response = self._generate_confirmation(state)
        else:
            # Ask for next pending field
            next_field = pending_fields[0]
            state.booking_phase = next_field.upper()
            response = self._generate_booking_prompt(next_field, state.language)
        
        return response
    
    async def _handle_info_query(
        self,
        caller_input: str,
        entities: Dict,
        language: str
    ) -> str:
        """Handle information query (not booking)"""
        
        from src.semantic import SemanticUnderstandingEngine
        
        # Try to answer question
        answer = SemanticUnderstandingEngine.answer_question(
            caller_input,
            language
        )
        
        if answer:
            # Add follow-up booking offer
            follow_up = "Would you like to book? " if language == 'en' else "क्या आप बुकिंग करवाना चाहेंगे? "
            return answer + "\n" + follow_up
        
        return "I'm not sure about that. Could you try again or would you like to book a test?"
    
    def _generate_booking_prompt(self, field: str, language: str) -> str:
        """Generate prompt for next booking field"""
        
        prompts = {
            'en': {
                'service': "Which test or service would you like to book?",
                'date': "What date would you prefer?",
                'time': "What time slot works best for you?",
                'name': "May I have your full name, please?",
                'age': "How old are you?",
                'gender': "What is your gender?",
                'collection_mode': "Would you prefer home collection or collection at our center?"
            },
            'hi': {
                'service': "आप कौन सी टेस्ट या सर्विस बुक करवाना चाहते हैं?",
                'date': "आप कौन सी तारीख को बुकिंग करवाना चाहेंगे?",
                'time': "कौन सा समय सुविधाजनक है?",
                'name': "कृपया बताइए, आपका पूरा नाम क्या है?",
                'age': "आपकी उम्र कितनी है?",
                'gender': "आपका लिंग क्या है?",
                'collection_mode': "क्या आप घर पर कलेक्शन करवाना चाहेंगे या सेंटर से?"
            }
        }
        
        lang_prompts = prompts.get(language, prompts['en'])
        return lang_prompts.get(field, "Could you please provide that information?")
    
    def _generate_confirmation(self, state: UnifiedConversationState) -> str:
        """Generate confirmation message with booking details"""
        
        summary = (
            f"Service: {state.booking_service_name or 'N/A'}\n"
            f"Date: {state.booking_date or 'N/A'}\n"
            f"Time: {state.booking_time or 'N/A'}\n"
            f"Collection: {state.booking_collection_mode or 'N/A'}\n"
        )
        
        if state.language == 'hi':
            confirm_question = "क्या सब ठीक है? हाँ कहें।"
        else:
            confirm_question = "Is everything correct? Please say yes to confirm."
        
        return f"Your booking details:\n{summary}\n{confirm_question}"
    
    async def _persist_state(self, state: UnifiedConversationState):
        """Persist state to Redis"""
        
        try:
            key = f"conversation:{state.call_id}"
            ttl = 3600  # 1 hour
            
            state_dict = state.to_dict()
            
            logger.debug(f"[ConvMgr] 💾 Persisting state: {key} (TTL: {ttl}s)")
            
            # In production, would use Redis client:
            # await redis.setex(key, ttl, json.dumps(state_dict))
        
        except Exception as e:
            logger.error(f"[ConvMgr] ❌ Persistence error: {e}")
    
    async def load_state(self, call_id: str) -> Optional[UnifiedConversationState]:
        """Load state from Redis"""
        
        try:
            key = f"conversation:{call_id}"
            
            logger.debug(f"[ConvMgr] 📂 Loading state: {key}")
            
            # In production, would use Redis client:
            # state_dict = await redis.get(key)
            # if state_dict:
            #     return UnifiedConversationState.from_dict(json.loads(state_dict))
            # return None
            
            # For now, return None to indicate new conversation
            return None
        
        except Exception as e:
            logger.error(f"[ConvMgr] ❌ Load error: {e}")
            return None


class ConversationTurnManager:
    """
    Manages single turn processing
    Coordinates all turn-level operations
    """
    
    @staticmethod
    async def process_turn(
        call_id: str,
        caller_input: str,
        stt_confidence: float = 0.95
    ) -> Tuple[UnifiedConversationState, str]:
        """
        Process single conversation turn
        
        Returns:
        - Updated state
        - Response text
        """
        
        manager = UnifiedConversationManager()
        return await manager.process_turn(
            call_id=call_id,
            caller_input=caller_input,
            stt_confidence=stt_confidence
        )
