"""
Routing Engine
Routes classified intents to appropriate handlers and workflows.
Integrates with IntentClassifier for proper intent detection.
"""

import logging
from typing import Optional, Dict, Tuple, List
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class WorkflowType(Enum):
    """Supported workflow types"""
    # Conversation flows (no booking)
    GREETING_RESPONSE = "greeting_response"
    ACKNOWLEDGEMENT_RESPONSE = "acknowledgement_response"
    GENERAL_LLM_CONVERSATION = "general_llm_conversation"
    
    # Information flows (no patient ID required)
    TEST_INFORMATION_FLOW = "test_information_flow"
    PRICING_INFORMATION_FLOW = "pricing_information_flow"
    PREPARATION_INFORMATION_FLOW = "preparation_information_flow"
    
    # Booking flows (patient ID required)
    TEST_BOOKING_FLOW = "test_booking_flow"
    OPD_BOOKING_FLOW = "opd_booking_flow"
    
    # Status flows (patient ID required)
    APPOINTMENT_STATUS_FLOW = "appointment_status_flow"
    APPOINTMENT_RESCHEDULE_FLOW = "appointment_reschedule_flow"
    APPOINTMENT_CANCELLATION_FLOW = "appointment_cancellation_flow"
    
    # Handoff flows
    HUMAN_AGENT_TRANSFER = "human_agent_transfer"
    EMERGENCY_ESCALATION = "emergency_escalation"


@dataclass
class RoutingDecision:
    """Routing decision with workflow and next steps"""
    workflow_type: WorkflowType
    requires_patient_id: bool
    next_action: str                    # Description of next step
    workflow_config: Dict               # Workflow-specific configuration


class RoutingEngine:
    """Routes intents to appropriate workflows"""
    
    @staticmethod
    def route(
        intent_classification,
        call_id: str,
        language: str = "en",
        conversation_state: Optional[str] = None
    ) -> RoutingDecision:
        """
        Route classified intent to appropriate workflow.
        
        Args:
            intent_classification: Result from IntentClassifier
            call_id: Call identifier
            language: Language code
            conversation_state: Current conversation state
        
        Returns:
            RoutingDecision with workflow and configuration
        """
        from .intent_classifier import IntentClassification
        
        intent = intent_classification.intent
        
        logger.info(
            f"[ROUTING] Decision for {call_id}: "
            f"intent={intent.value} confidence={intent_classification.confidence:.2f}"
        )
        
        # ===== ROUTE BY INTENT =====
        
        if intent == IntentClassification.GREETING:
            logger.info(f"[ROUTING] 👋 Routing to GREETING_RESPONSE")
            return RoutingDecision(
                workflow_type=WorkflowType.GREETING_RESPONSE,
                requires_patient_id=False,
                next_action="Respond naturally and ask how to help",
                workflow_config={
                    "response_type": "greeting",
                    "ask_for_service": True
                }
            )
        
        elif intent == IntentClassification.ACKNOWLEDGEMENT:
            logger.info(f"[ROUTING] 👍 Routing to ACKNOWLEDGEMENT_RESPONSE")
            return RoutingDecision(
                workflow_type=WorkflowType.ACKNOWLEDGEMENT_RESPONSE,
                requires_patient_id=False,
                next_action="Acknowledge and determine if conversation should continue",
                workflow_config={
                    "response_type": "acknowledgement",
                    "continue_context": True
                }
            )
        
        elif intent == IntentClassification.FAREWELL:
            logger.info(f"[ROUTING] 👋 Routing to farewell")
            return RoutingDecision(
                workflow_type=WorkflowType.GENERAL_LLM_CONVERSATION,
                requires_patient_id=False,
                next_action="End call with thank you message",
                workflow_config={
                    "response_type": "farewell",
                    "end_call": True
                }
            )
        
        elif intent == IntentClassification.EMERGENCY:
            logger.info(f"[ROUTING] 🚨 Routing to EMERGENCY_ESCALATION")
            return RoutingDecision(
                workflow_type=WorkflowType.EMERGENCY_ESCALATION,
                requires_patient_id=False,
                next_action="Immediately escalate to emergency services",
                workflow_config={
                    "priority": "critical",
                    "transfer_to": "emergency_desk"
                }
            )
        
        elif intent == IntentClassification.HUMAN_AGENT_REQUEST:
            logger.info(f"[ROUTING] 👤 Routing to HUMAN_AGENT_TRANSFER")
            return RoutingDecision(
                workflow_type=WorkflowType.HUMAN_AGENT_TRANSFER,
                requires_patient_id=False,
                next_action="Transfer to human agent",
                workflow_config={
                    "queue": "general_support",
                    "priority": "normal"
                }
            )
        
        elif intent == IntentClassification.TEST_INFORMATION:
            logger.info(f"[ROUTING] 📋 Routing to TEST_INFORMATION_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.TEST_INFORMATION_FLOW,
                requires_patient_id=False,
                next_action="Retrieve and present test information from knowledge base",
                workflow_config={
                    "source": "knowledge_base",
                    "include_pricing": False,
                    "include_preparation": True
                }
            )
        
        elif intent == IntentClassification.PRICING_INFORMATION:
            logger.info(f"[ROUTING] 💰 Routing to PRICING_INFORMATION_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.PRICING_INFORMATION_FLOW,
                requires_patient_id=False,
                next_action="Provide pricing information",
                workflow_config={
                    "source": "knowledge_base",
                    "include_packages": True
                }
            )
        
        elif intent == IntentClassification.PREPARATION_INFORMATION:
            logger.info(f"[ROUTING] 📋 Routing to PREPARATION_INFORMATION_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.PREPARATION_INFORMATION_FLOW,
                requires_patient_id=False,
                next_action="Provide test preparation guidelines",
                workflow_config={
                    "source": "knowledge_base",
                    "include_fasting": True
                }
            )
        
        elif intent == IntentClassification.TEST_BOOKING:
            logger.info(f"[ROUTING] 📅 Routing to TEST_BOOKING_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.TEST_BOOKING_FLOW,
                requires_patient_id=True,
                next_action="Identify patient and start booking workflow",
                workflow_config={
                    "booking_type": "test",
                    "require_verification": True
                }
            )
        
        elif intent == IntentClassification.OPD_BOOKING:
            logger.info(f"[ROUTING] 👨‍⚕️ Routing to OPD_BOOKING_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.OPD_BOOKING_FLOW,
                requires_patient_id=True,
                next_action="Identify patient and start OPD booking workflow",
                workflow_config={
                    "booking_type": "opd",
                    "require_verification": True
                }
            )
        
        elif intent == IntentClassification.APPOINTMENT_STATUS:
            logger.info(f"[ROUTING] 📍 Routing to APPOINTMENT_STATUS_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.APPOINTMENT_STATUS_FLOW,
                requires_patient_id=True,
                next_action="Look up patient appointment status",
                workflow_config={
                    "action": "retrieve_status"
                }
            )
        
        elif intent == IntentClassification.APPOINTMENT_RESCHEDULE:
            logger.info(f"[ROUTING] 🔄 Routing to APPOINTMENT_RESCHEDULE_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.APPOINTMENT_RESCHEDULE_FLOW,
                requires_patient_id=True,
                next_action="Reschedule appointment",
                workflow_config={
                    "action": "reschedule"
                }
            )
        
        elif intent == IntentClassification.APPOINTMENT_CANCELLATION:
            logger.info(f"[ROUTING] ❌ Routing to APPOINTMENT_CANCELLATION_FLOW")
            return RoutingDecision(
                workflow_type=WorkflowType.APPOINTMENT_CANCELLATION_FLOW,
                requires_patient_id=True,
                next_action="Cancel appointment",
                workflow_config={
                    "action": "cancel",
                    "require_confirmation": True
                }
            )
        
        else:  # UNKNOWN
            logger.info(f"[ROUTING] ❓ Routing to GENERAL_LLM_CONVERSATION (unknown intent)")
            return RoutingDecision(
                workflow_type=WorkflowType.GENERAL_LLM_CONVERSATION,
                requires_patient_id=False,
                next_action="Use general LLM conversation",
                workflow_config={
                    "ask_for_clarification": True
                }
            )
    
    @staticmethod
    def should_identify_patient(routing_decision: RoutingDecision) -> bool:
        """
        Check if patient identification is needed for this workflow.
        
        Args:
            routing_decision: Routing decision from router
        
        Returns:
            True if patient ID is required
        """
        return routing_decision.requires_patient_id


def route_intent(
    intent_classification,
    call_id: str,
    language: str = "en",
    conversation_state: Optional[str] = None
) -> RoutingDecision:
    """
    Route classified intent to workflow (convenience function).
    
    Args:
        intent_classification: Result from IntentClassifier
        call_id: Call identifier
        language: Language code
        conversation_state: Current conversation state
    
    Returns:
        RoutingDecision
    """
    return RoutingEngine.route(
        intent_classification,
        call_id=call_id,
        language=language,
        conversation_state=conversation_state
    )
