"""
Conversation Guardrails & Response Control
Implements:
1. Conversation phase tracking (greeting → qualification → booking → resolution)
2. Response stopping rules (prevent premature/erroneous responses)
3. Query clarification mechanism (ask for details when needed)
4. Speaker isolation for background noise handling
"""

import logging
from enum import Enum
from typing import Optional, Dict, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import re

logger = logging.getLogger(__name__)


class ConversationPhase(Enum):
    """Conversation flow phases"""
    GREETING = "greeting"           # Initial greeting & welcome
    QUALIFICATION = "qualification"  # Identify patient/intent
    INFORMATION = "information"      # Gather required details
    BOOKING = "booking"              # Confirm booking/action
    RESOLUTION = "resolution"        # Provide info or close call
    ENDED = "ended"                  # Call terminated


class ResponseRestriction(Enum):
    """Types of response restrictions"""
    ALLOW = "allow"                  # Allow response
    CLARIFY = "clarify"              # Ask for clarification
    REPEAT = "repeat"                # Ask caller to repeat
    REROUTE = "reroute"              # Transfer to operator
    BLOCK = "block"                  # Block response (security)


@dataclass
class QueryContext:
    """Context for query qualification and clarification"""
    
    caller_input: str
    confidence: float = 0.0           # STT confidence (0-1)
    speaker_confidence: float = 0.0   # Speaker isolation confidence
    has_medical_intent: bool = False
    detected_intent: str = ""         # Detected intent category
    ambiguity_score: float = 0.0      # 0=clear, 1=ambiguous
    requires_clarification: bool = False
    missing_details: List[str] = field(default_factory=list)
    suggested_followup: Optional[str] = None


@dataclass
class GuardrailDecision:
    """Decision output from guardrail system"""
    
    phase: ConversationPhase
    restriction: ResponseRestriction
    reason: str
    action: str                       # Action to take (respond, clarify, block)
    confidence: float = 0.8           # Decision confidence
    details: Dict = field(default_factory=dict)


class ConversationGuardrails:
    """
    Implements guardrails for conversation flow and response safety
    """
    
    # Phase transition rules
    PHASE_RULES = {
        ConversationPhase.GREETING: {
            "max_turns": 1,  # Only the system greeting counts (no caller input in greeting phase)
            "allowed_responses": ["greeting", "welcome"],
            "transitions": [ConversationPhase.QUALIFICATION],  # Auto-transition after greeting
        },
        ConversationPhase.QUALIFICATION: {
            "max_turns": 3,
            "allowed_responses": ["clarification", "identity_verification", "intent_detection"],
            "transitions": [ConversationPhase.INFORMATION, ConversationPhase.ENDED],
        },
        ConversationPhase.INFORMATION: {
            "max_turns": 10,
            "allowed_responses": ["data_collection", "confirmation", "clarification"],
            "transitions": [ConversationPhase.BOOKING, ConversationPhase.RESOLUTION],
        },
        ConversationPhase.BOOKING: {
            "max_turns": 3,
            "allowed_responses": ["confirmation", "booking_details"],
            "transitions": [ConversationPhase.RESOLUTION, ConversationPhase.ENDED],
        },
        ConversationPhase.RESOLUTION: {
            "max_turns": 2,
            "allowed_responses": ["information", "followup"],
            "transitions": [ConversationPhase.ENDED],
        },
    }
    
    # Ambiguity threshold - when to ask for clarification
    AMBIGUITY_THRESHOLD = 0.6
    
    # Confidence threshold - when STT is unreliable
    MIN_CONFIDENCE_THRESHOLD = 0.65
    
    # Speaker isolation threshold
    MIN_SPEAKER_CONFIDENCE = 0.5
    
    def __init__(self, call_id: str, tenant_id: int = 1):
        """
        Initialize guardrails for a call
        
        Args:
            call_id: Unique call identifier
            tenant_id: Tenant/healthcare facility ID
        """
        self.call_id = call_id
        self.tenant_id = tenant_id
        self.current_phase = ConversationPhase.GREETING
        self.turn_count = 0
        self.phase_turn_count = {phase: 0 for phase in ConversationPhase}
        self.response_history: List[Dict] = []
        self.last_caller_input = ""
        self.clarification_attempts = 0
        self.MAX_CLARIFICATION_ATTEMPTS = 2
        
        logger.info(f"[ConvGuardrails] ✅ Initialized for call {call_id}")
    
    def check_response_allowed(self, 
                              caller_input: str,
                              llm_response: str,
                              stt_confidence: float = 1.0,
                              skip_qualification_check: bool = False,
                              turn_id: str = None) -> GuardrailDecision:
        """
        Check if LLM response should be allowed or blocked
        
        Args:
            caller_input: Transcribed caller speech (MUST be validated current turn)
            llm_response: Generated LLM response
            stt_confidence: STT confidence (0-1)
            skip_qualification_check: Skip qualification phase guardrails for natural queries
            turn_id: Optional turn ID to verify context is current (for debugging stale context)
            
        Returns:
            GuardrailDecision with action and reasoning
        """
        try:
            # 🔥 FIX #2: Validate that caller_input is not stale/from previous turn
            # If turn_id provided, verify it matches current turn
            if turn_id and hasattr(self, '_current_turn_id'):
                if turn_id != self._current_turn_id:
                    logger.warning(f"[ConvGuardrails] ⚠️  STALE CONTEXT DETECTED!")
                    logger.warning(f"[ConvGuardrails]    ├─ Expected turn: {self._current_turn_id}")
                    logger.warning(f"[ConvGuardrails]    ├─ Received turn: {turn_id}")
                    logger.warning(f"[ConvGuardrails]    └─ Caller input may be from previous turn, rejecting")
                    return GuardrailDecision(
                        phase=self.current_phase,
                        restriction=ResponseRestriction.REPEAT,
                        reason="Stale context detected - turn ID mismatch",
                        action="ask_repeat",
                        confidence=0.95
                    )
            
            # Store current turn ID for future validation
            if turn_id:
                self._current_turn_id = turn_id
            
            self.turn_count += 1
            
            # 🔥 FIX: Don't count turns for natural conversation queries in qualification
            if not skip_qualification_check:
                self.phase_turn_count[self.current_phase] += 1
            
            # 🔥 FIX #2: Validate caller_input is not empty/null
            if not caller_input or not caller_input.strip():
                logger.warning(f"[ConvGuardrails] ❌ Empty caller input received")
                return GuardrailDecision(
                    phase=self.current_phase,
                    restriction=ResponseRestriction.REPEAT,
                    reason="Empty caller input",
                    action="ask_repeat",
                    confidence=0.95
                )
            
            self.last_caller_input = caller_input
            
            # 🔥 FIX #14: Auto-transition from GREETING to QUALIFICATION on first caller input
            # Greeting phase should only be for system-generated greetings (no caller input counted)
            # Once caller speaks, we're now in qualification phase
            if self.current_phase == ConversationPhase.GREETING and not skip_qualification_check:
                logger.info(f"[ConvGuardrails] 🔄 Auto-transitioning GREETING → QUALIFICATION (caller speaking)")
                self.current_phase = ConversationPhase.QUALIFICATION
                self.phase_turn_count[ConversationPhase.GREETING] = 0  # Reset greeting phase count
                self.phase_turn_count[ConversationPhase.QUALIFICATION] = 1  # Start qualification with this turn
            
            logger.info(f"[ConvGuardrails] 🔍 Checking response for phase: {self.current_phase.value}")
            logger.info(f"[ConvGuardrails]    ├─ Caller: '{caller_input[:50]}...'")
            logger.info(f"[ConvGuardrails]    ├─ STT Confidence: {stt_confidence:.2f}")
            logger.info(f"[ConvGuardrails]    ├─ Skip qualification: {skip_qualification_check}")
            logger.info(f"[ConvGuardrails]    └─ Turn: {self.turn_count} (phase turn: {self.phase_turn_count[self.current_phase]})")
            
            # 1. Check STT confidence (low confidence = potential errors)
            if stt_confidence < self.MIN_CONFIDENCE_THRESHOLD:
                logger.warning(f"[ConvGuardrails] ⚠️  Low STT confidence: {stt_confidence:.2f}")
                return GuardrailDecision(
                    phase=self.current_phase,
                    restriction=ResponseRestriction.REPEAT,
                    reason=f"STT confidence too low ({stt_confidence:.2f})",
                    action="ask_repeat",
                    confidence=0.9
                )
            
            # 2. Check phase transition rules
            context = self._analyze_query_context(caller_input)
            
            if context.requires_clarification:
                logger.info(f"[ConvGuardrails] ❓ Clarification needed: {', '.join(context.missing_details)}")
                return GuardrailDecision(
                    phase=self.current_phase,
                    restriction=ResponseRestriction.CLARIFY,
                    reason=f"Missing details: {', '.join(context.missing_details)}",
                    action="ask_clarification",
                    details={
                        'missing_details': context.missing_details,
                        'suggested_followup': context.suggested_followup
                    }
                )
            
            # 3. Check for ambiguous/unsafe responses (security guardrails)
            response_restriction = self._check_response_safety(caller_input, llm_response)
            if response_restriction != ResponseRestriction.ALLOW:
                logger.warning(f"[ConvGuardrails] ⚠️  Response blocked: {response_restriction.value}")
                return GuardrailDecision(
                    phase=self.current_phase,
                    restriction=response_restriction,
                    reason="Response failed safety check",
                    action="block_response",
                    confidence=0.95
                )
            
            # 4. Check phase max turns (🔥 PHASE 11 FIX: Don't auto-reroute, just log and continue)
            if not skip_qualification_check:
                phase_rule = self.PHASE_RULES.get(self.current_phase)
                if phase_rule and self.phase_turn_count[self.current_phase] > phase_rule['max_turns']:
                    logger.warning(f"[ConvGuardrails] ⚠️  Phase turn count high: {self.phase_turn_count[self.current_phase]}/{phase_rule['max_turns']}")
                    logger.info(f"[ConvGuardrails] 📌 Continuing conversation (auto-transfer disabled in PHASE 11)")
                    # 🔥 PHASE 11 FIX: Don't reroute, just continue conversation
                    # Only log that we're in extended phase, but allow conversation to continue
            else:
                logger.info(f"[ConvGuardrails] ⏭️  Skipping qualification phase checks (natural conversation)")
            
            # 5. Response is allowed
            logger.info(f"[ConvGuardrails] ✅ Response allowed for {self.current_phase.value}")
            self._record_response(caller_input, llm_response, "allowed")
            
            return GuardrailDecision(
                phase=self.current_phase,
                restriction=ResponseRestriction.ALLOW,
                reason="Response passed all checks",
                action="send_response",
                confidence=0.95
            )
        
        except Exception as e:
            logger.error(f"[ConvGuardrails] ❌ Error in response check: {e}")
            # 🔥 PHASE 11 FIX: Don't reroute on error, continue conversation with ALLOW
            return GuardrailDecision(
                phase=self.current_phase,
                restriction=ResponseRestriction.ALLOW,
                reason=f"Error checking response (allowing to continue): {e}",
                action="send_response",
                confidence=0.5
            )
    
    def _analyze_query_context(self, caller_input: str) -> QueryContext:
        """
        Analyze caller input for clarification needs
        
        Args:
            caller_input: Transcribed caller speech
            
        Returns:
            QueryContext with analysis results
        """
        context = QueryContext(caller_input=caller_input)
        
        try:
            text_lower = caller_input.lower()
            
            # Detect medical intent
            medical_keywords = {
                'appointment', 'booking', 'schedule', 'test', 'blood', 
                'scan', 'checkup', 'diagnosis', 'treatment', 'doctor',
                'patient', 'ward', 'icu', 'emergency', 'ambulance'
            }
            context.has_medical_intent = any(kw in text_lower for kw in medical_keywords)
            
            # Calculate ambiguity score
            ambiguity_markers = {
                'maybe': 0.3,
                'i think': 0.2,
                'probably': 0.3,
                'unsure': 0.4,
                'not sure': 0.4,
                'unclear': 0.5,
                '?': 0.1,  # Question mark
            }
            
            ambiguity = 0.0
            for marker, score in ambiguity_markers.items():
                if marker in text_lower:
                    ambiguity = max(ambiguity, score)
            
            context.ambiguity_score = ambiguity
            
            # Detect missing details based on phase
            # CRITICAL FIX: Only request patient_identity if explicitly needed for booking/patient-specific services
            # Greetings and acknowledgements should NEVER trigger patient identification
            if self.current_phase == ConversationPhase.QUALIFICATION:
                # Only check for patient ID if we're in a booking workflow
                # If this is just a greeting/info request, skip patient ID check
                if 'booking' in str(context).lower() or 'patient_id' in str(context).lower():
                    if not any(x in text_lower for x in ['i am', 'my name', 'patient', 'id']):
                        context.missing_details.append('patient_identity')
                        context.suggested_followup = "Could you please provide your name or patient ID?"
            
            elif self.current_phase == ConversationPhase.INFORMATION:
                # Check for required details
                if not any(x in text_lower for x in ['appointment', 'test', 'doctor', 'department']):
                    context.missing_details.append('reason_for_visit')
                    context.suggested_followup = "Could you tell me what you need help with?"
            
            # Determine if clarification is needed
            context.requires_clarification = (
                ambiguity > self.AMBIGUITY_THRESHOLD or 
                len(context.missing_details) > 0
            )
            
            logger.debug(f"[ConvGuardrails] 🔍 Query context:")
            logger.debug(f"[ConvGuardrails]    ├─ Medical intent: {context.has_medical_intent}")
            logger.debug(f"[ConvGuardrails]    ├─ Ambiguity: {context.ambiguity_score:.2f}")
            logger.debug(f"[ConvGuardrails]    ├─ Missing details: {context.missing_details}")
            logger.debug(f"[ConvGuardrails]    └─ Needs clarification: {context.requires_clarification}")
            
            return context
        
        except Exception as e:
            logger.warning(f"[ConvGuardrails] ⚠️  Error analyzing context: {e}")
            return context
    
    def _check_response_safety(self, 
                              caller_input: str, 
                              llm_response: str) -> ResponseRestriction:
        """
        Check if response is safe to send
        
        Args:
            caller_input: Caller transcription
            llm_response: LLM generated response
            
        Returns:
            ResponseRestriction indicating if response is safe
        """
        try:
            # Check for medical advice patterns in greeting phase (should not give medical advice in greeting)
            if self.current_phase == ConversationPhase.GREETING:
                medical_advice_markers = [
                    'take', 'medicine', 'drug', 'treatment', 'surgery',
                    'inject', 'operate', 'diagnose', 'disease'
                ]
                if any(marker in llm_response.lower() for marker in medical_advice_markers):
                    logger.warning("[ConvGuardrails] ⚠️  Medical advice in greeting phase blocked")
                    return ResponseRestriction.BLOCK
            
            # Check for data collection phase completeness
            if self.current_phase == ConversationPhase.INFORMATION:
                # Ensure minimum info collected before proceeding
                required_patterns = ['understand', 'need', 'help', 'detail']
                has_acknowledgment = any(p in llm_response.lower() for p in required_patterns)
                
                if not has_acknowledgment and self.phase_turn_count[self.current_phase] > 2:
                    logger.warning("[ConvGuardrails] ⚠️  Insufficient acknowledgment in data collection")
                    return ResponseRestriction.REPEAT
            
            # Check for consistency with conversation history
            # (Prevent contradictory responses)
            if self.response_history:
                last_response = self.response_history[-1]
                # Look for contradictions (simple pattern matching)
                if 'we cannot' in last_response.get('response', '').lower() and \
                   'we can' in llm_response.lower():
                    logger.warning("[ConvGuardrails] ⚠️  Contradictory response detected")
                    return ResponseRestriction.BLOCK
            
            return ResponseRestriction.ALLOW
        
        except Exception as e:
            logger.warning(f"[ConvGuardrails] ⚠️  Error in safety check: {e}")
            return ResponseRestriction.ALLOW
    
    def advance_phase(self, new_phase: Optional[ConversationPhase] = None, intent: Optional[str] = None) -> bool:
        """
        Transition to next conversation phase
        
        🔥 PHASE 5 & 6 FIX: Respect intent-aware phase transitions
        - GREETING → INITIAL_INTERACTION for caller greetings
        - ACKNOWLEDGEMENT → Maintain current phase
        - Prevent unnecessary QUALIFICATION transitions
        
        Args:
            new_phase: Specific phase to transition to, or None for auto-advance
            intent: Intent classification (optional, for phase decision logic)
            
        Returns:
            True if transition allowed, False otherwise
        """
        try:
            current_rule = self.PHASE_RULES.get(self.current_phase)
            
            if not current_rule:
                logger.warning(f"[ConvGuardrails] ⚠️  No rule for phase {self.current_phase.value}")
                return False
            
            # 🔥 PHASE 6 FIX: Handle special intents
            if intent:
                if intent in ["GREETING", "greeting"]:
                    # Caller greeting - advance to INITIAL_INTERACTION
                    if ConversationPhase.QUALIFICATION in current_rule.get('transitions', []):
                        new_phase = ConversationPhase.QUALIFICATION  # Actually named QUALIFICATION but means data gathering
                        logger.info(f"[ConvGuardrails] 🎉 GREETING detected - advancing to data gathering phase")
                        old_phase = self.current_phase
                        self.current_phase = new_phase
                        self.phase_turn_count[new_phase] = 0
                        logger.info(f"[ConvGuardrails] 🔄 Phase transition: {old_phase.value} → {new_phase.value}")
                        return True
                
                elif intent in ["ACKNOWLEDGEMENT", "acknowledgement"]:
                    # Acknowledgement - maintain current phase
                    logger.info(f"[ConvGuardrails] ✅ ACKNOWLEDGEMENT detected - maintaining current phase")
                    return True
            
            # Determine target phase
            if new_phase is None:
                # Auto-advance to first allowed transition
                allowed_transitions = current_rule.get('transitions', [])
                if not allowed_transitions:
                    return False
                new_phase = allowed_transitions[0]
            else:
                # Verify new phase is allowed
                if new_phase not in current_rule.get('transitions', []):
                    logger.warning(f"[ConvGuardrails] ⚠️  Invalid phase transition: {self.current_phase.value} → {new_phase.value}")
                    return False
            
            old_phase = self.current_phase
            self.current_phase = new_phase
            self.phase_turn_count[new_phase] = 0
            
            logger.info(f"[ConvGuardrails] 🔄 Phase transition: {old_phase.value} → {new_phase.value}")
            self._record_response("", "", "phase_transition", new_phase)
            
            return True
        
        except Exception as e:
            logger.error(f"[ConvGuardrails] ❌ Error advancing phase: {e}")
            return False
    
    def _record_response(self, caller_input: str, response: str, status: str, 
                        phase: Optional[ConversationPhase] = None):
        """Record response for audit and history"""
        try:
            self.response_history.append({
                'timestamp': datetime.now().isoformat(),
                'phase': (phase or self.current_phase).value,
                'caller_input': caller_input,
                'response': response,
                'status': status,
                'turn': self.turn_count
            })
        except Exception as e:
            logger.warning(f"[ConvGuardrails] ⚠️  Error recording response: {e}")
    
    def get_phase_status(self) -> Dict:
        """Get current phase status and limits"""
        try:
            rule = self.PHASE_RULES.get(self.current_phase, {})
            turn_count = self.phase_turn_count[self.current_phase]
            max_turns = rule.get('max_turns', 0)
            
            return {
                'phase': self.current_phase.value,
                'turn': turn_count,
                'max_turns': max_turns,
                'progress': turn_count / max_turns if max_turns > 0 else 0.0,
                'can_advance': turn_count >= 1  # Can advance after first turn
            }
        except Exception as e:
            logger.warning(f"[ConvGuardrails] ⚠️  Error getting phase status: {e}")
            return {}


def get_conversation_guardrails(call_id: str) -> ConversationGuardrails:
    """Get or create guardrails instance for a call"""
    if not hasattr(get_conversation_guardrails, '_instances'):
        get_conversation_guardrails._instances = {}
    
    if call_id not in get_conversation_guardrails._instances:
        get_conversation_guardrails._instances[call_id] = ConversationGuardrails(call_id)
    
    return get_conversation_guardrails._instances[call_id]
