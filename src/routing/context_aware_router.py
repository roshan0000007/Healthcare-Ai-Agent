"""
Context-Aware Intent Router - PHASE 4 Implementation

Implements strict intent-based conversation routing with proper context awareness.

Routing Priority (CRITICAL - enforce in this order):
1. Detect active booking session
2. Detect current booking field and conversation context
3. Detect explicit cancellation/rescheduling/confirmation
4. Detect new booking request
5. Detect OPD, appointment, and diagnostic information requests
6. Retrieve relevant knowledge from the correct source
7. Use general LLM only when required

IMPORTANT:
When a booking session is active, every new response must FIRST be interpreted
against the currently requested booking field, NOT as a new general query.
"""

import logging
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class RoutingWorkflow(str, Enum):
    """Routing workflow types"""
    BOOKING_WORKFLOW = "booking_workflow"
    SERVICE_INQUIRY = "service_inquiry"
    OPD_INQUIRY = "opd_inquiry"
    APPOINTMENT_INQUIRY = "appointment_inquiry"
    SLOT_AVAILABILITY = "slot_availability"
    EXISTING_BOOKING_INQUIRY = "existing_booking_inquiry"
    GENERAL_INFORMATION = "general_information"
    ESCALATION = "escalation"
    CLARIFICATION = "clarification"


@dataclass
class RoutingDecision:
    """Result of routing decision"""
    workflow_type: RoutingWorkflow
    confidence: float  # 0.0-1.0
    is_booking_context: bool  # True if currently in booking
    booking_phase: Optional[str] = None  # Current booking phase if in booking
    pending_field: Optional[str] = None  # Next expected field if in booking
    service_type: Optional[str] = None  # Type of service (pathology, radiology, opd, etc.)
    entities: Dict[str, Any] = None  # Extracted entities
    metadata: Dict[str, Any] = None  # Additional routing context


class ContextAwareRouter:
    """
    Routes conversations to appropriate workflows based on:
    - Active booking session state
    - Detected intent
    - Current booking phase
    - Service type
    - Language preference
    """
    
    @staticmethod
    def route(
        user_input: str,
        detected_intent: str,  # From multilingual intent engine
        language: str,
        active_booking_session: Optional[Dict[str, Any]] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        tenant_id: Optional[int] = None
    ) -> RoutingDecision:
        """
        Route conversation to appropriate workflow.
        
        🔥 PHASE 4 CRITICAL: Enforce routing priority strictly
        
        Args:
            user_input: Raw user text
            detected_intent: Primary intent from MultilingualIntentEngine
            language: 'en', 'hi', or 'bn'
            active_booking_session: Current booking state if in progress
            conversation_history: Previous turns
            tenant_id: Tenant ID for service lookup
        
        Returns:
            RoutingDecision with workflow, confidence, and metadata
        """
        
        entities = {}
        
        logger.info(f"[ContextAwareRouter] 🔀 Routing decision for: {user_input[:50]}...")
        logger.info(f"[ContextAwareRouter]    ├─ Detected intent: {detected_intent}")
        logger.info(f"[ContextAwareRouter]    ├─ Language: {language}")
        logger.info(f"[ContextAwareRouter]    └─ Active booking: {active_booking_session is not None}")
        
        # ====================================================================
        # PHASE 4 STEP 1: DETECT ACTIVE BOOKING SESSION
        # ====================================================================
        
        if active_booking_session:
            logger.info(f"[ContextAwareRouter] 📅 Active booking session detected")
            
            booking_phase = active_booking_session.get('phase')
            is_new_patient = active_booking_session.get('is_new_patient', False)
            collected_fields = active_booking_session.get('collected_fields', {})
            
            logger.info(f"[ContextAwareRouter]    ├─ Phase: {booking_phase}")
            logger.info(f"[ContextAwareRouter]    ├─ Is new patient: {is_new_patient}")
            logger.info(f"[ContextAwareRouter]    └─ Collected: {list(collected_fields.keys())}")
            
            # ================================================================
            # PHASE 4 STEP 2: DETECT EXPLICIT CANCELLATION/RESCHEDULING/CONFIRMATION
            # ================================================================
            
            if detected_intent == "BOOKING_CANCELLATION":
                logger.info(f"[ContextAwareRouter] 👋 CANCELLATION intent detected during booking")
                return RoutingDecision(
                    workflow_type=RoutingWorkflow.BOOKING_WORKFLOW,
                    confidence=0.95,
                    is_booking_context=True,
                    booking_phase=booking_phase,
                    metadata={"action": "cancel_booking", "phase": booking_phase}
                )
            
            if detected_intent == "BOOKING_RESCHEDULE":
                logger.info(f"[ContextAwareRouter] 🔄 RESCHEDULE intent detected during booking")
                return RoutingDecision(
                    workflow_type=RoutingWorkflow.BOOKING_WORKFLOW,
                    confidence=0.95,
                    is_booking_context=True,
                    booking_phase=booking_phase,
                    metadata={"action": "reschedule_booking", "phase": booking_phase}
                )
            
            if detected_intent == "BOOKING_CONFIRMATION":
                logger.info(f"[ContextAwareRouter] ✅ CONFIRMATION intent detected during booking")
                return RoutingDecision(
                    workflow_type=RoutingWorkflow.BOOKING_WORKFLOW,
                    confidence=0.95,
                    is_booking_context=True,
                    booking_phase=booking_phase,
                    metadata={"action": "confirm_booking", "phase": booking_phase}
                )
            
            # ================================================================
            # PHASE 4 STEP 3: INTERPRET AS RESPONSE TO CURRENT BOOKING FIELD
            # ================================================================
            # 
            # CRITICAL: Do NOT interpret as a new general query. The user is
            # responding to a specific question we asked.
            # 
            # Examples:
            # Bot: "Which test would you like to book?"
            # User: "CBC"
            # → MUST interpret as service response, NOT search vector DB for "CBC"
            # 
            # Bot: "What is your age?"
            # User: "28"
            # → MUST save age=28, NOT search for "28" in knowledge base
            #
            
            logger.info(f"[ContextAwareRouter] 📝 Interpreting as response to booking context")
            logger.info(f"[ContextAwareRouter]    └─ Current phase: {booking_phase}")
            
            # Determine next expected field based on current phase
            phase_field_mapping = {
                'SERVICE_SELECTION': 'selected_service',
                'PATIENT_NAME': 'patient_name',
                'PATIENT_AGE': 'patient_age',
                'PATIENT_GENDER': 'patient_gender',
                'DATE_SELECTION': 'appointment_date',
                'TIME_SELECTION': 'appointment_time',
                'COLLECTION_MODE': 'collection_type',
                'ADDRESS_COLLECTION': 'collection_address',
                'CONFIRMATION': 'confirmation'
            }
            
            pending_field = phase_field_mapping.get(booking_phase)
            
            # Extract entities from user input based on expected field type
            entities = ContextAwareRouter._extract_booking_field_entities(
                user_input, pending_field, language
            )
            
            return RoutingDecision(
                workflow_type=RoutingWorkflow.BOOKING_WORKFLOW,
                confidence=0.90,
                is_booking_context=True,
                booking_phase=booking_phase,
                pending_field=pending_field,
                entities=entities,
                metadata={
                    "is_field_response": True,
                    "expected_field": pending_field,
                    "booking_phase": booking_phase
                }
            )
        
        # ====================================================================
        # PHASE 4 STEP 4: DETECT NEW BOOKING REQUEST (no active session)
        # ====================================================================
        
        if detected_intent == "BOOKING_REQUEST":
            logger.info(f"[ContextAwareRouter] 📅 NEW BOOKING REQUEST detected")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.BOOKING_WORKFLOW,
                confidence=0.85,
                is_booking_context=False,
                metadata={"action": "initiate_booking"}
            )
        
        # ====================================================================
        # PHASE 4 STEP 5: OPD, APPOINTMENT, AND DIAGNOSTIC INFORMATION REQUESTS
        # ====================================================================
        
        if detected_intent == "OPD_INFORMATION":
            logger.info(f"[ContextAwareRouter] 🏥 OPD INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.OPD_INQUIRY,
                confidence=0.90,
                is_booking_context=False,
                service_type='opd',
                metadata={"source": "opd_database"}
            )
        
        if detected_intent == "APPOINTMENT_INFORMATION":
            logger.info(f"[ContextAwareRouter] 📅 APPOINTMENT INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.APPOINTMENT_INQUIRY,
                confidence=0.85,
                is_booking_context=False,
                metadata={"source": "appointment_faq"}
            )
        
        if detected_intent == "TEST_INFORMATION":
            logger.info(f"[ContextAwareRouter] 🧪 TEST INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SERVICE_INQUIRY,
                confidence=0.85,
                is_booking_context=False,
                service_type='pathology',
                metadata={"source": "test_database", "query_type": "test_info"}
            )
        
        if detected_intent == "XRAY_INFORMATION":
            logger.info(f"[ContextAwareRouter] 🩻 X-RAY INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SERVICE_INQUIRY,
                confidence=0.85,
                is_booking_context=False,
                service_type='radiology',
                metadata={"source": "radiology_database", "service": "xray"}
            )
        
        if detected_intent == "ULTRASOUND_INFORMATION":
            logger.info(f"[ContextAwareRouter] 🔬 ULTRASOUND INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SERVICE_INQUIRY,
                confidence=0.85,
                is_booking_context=False,
                service_type='radiology',
                metadata={"source": "radiology_database", "service": "ultrasound"}
            )
        
        if detected_intent == "HOME_SAMPLE_COLLECTION":
            logger.info(f"[ContextAwareRouter] 🏠 HOME SAMPLE COLLECTION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SERVICE_INQUIRY,
                confidence=0.85,
                is_booking_context=False,
                service_type='pathology',
                metadata={"source": "service_database", "service": "home_collection"}
            )
        
        if detected_intent == "SLOT_AVAILABILITY":
            logger.info(f"[ContextAwareRouter] 📍 SLOT AVAILABILITY inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SLOT_AVAILABILITY,
                confidence=0.80,
                is_booking_context=False,
                metadata={"source": "slot_database"}
            )
        
        if detected_intent == "PACKAGE_INFORMATION":
            logger.info(f"[ContextAwareRouter] 📦 PACKAGE INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SERVICE_INQUIRY,
                confidence=0.85,
                is_booking_context=False,
                metadata={"source": "package_database"}
            )
        
        # ====================================================================
        # PHASE 4 STEP 6: SERVICE INFORMATION - Use knowledge source
        # ====================================================================
        
        if detected_intent == "SERVICE_INFORMATION":
            logger.info(f"[ContextAwareRouter] ℹ️ GENERAL SERVICE INFORMATION inquiry")
            return RoutingDecision(
                workflow_type=RoutingWorkflow.SERVICE_INQUIRY,
                confidence=0.80,
                is_booking_context=False,
                metadata={"source": "vector_db"}
            )
        
        # ====================================================================
        # PHASE 4 STEP 7: DEFAULT TO GENERAL LLM
        # ====================================================================
        
        logger.info(f"[ContextAwareRouter] 🤖 Routing to GENERAL INFORMATION workflow")
        return RoutingDecision(
            workflow_type=RoutingWorkflow.GENERAL_INFORMATION,
            confidence=0.5,
            is_booking_context=False,
            metadata={"source": "general_llm"}
        )
    
    @staticmethod
    def _extract_booking_field_entities(
        user_input: str,
        field_type: str,
        language: str
    ) -> Dict[str, Any]:
        """
        Extract entities from user input based on expected booking field type.
        
        Examples:
        - field_type='selected_service', user_input='CBC' → {service: 'CBC'}
        - field_type='patient_age', user_input='28' → {age: 28}
        - field_type='appointment_date', user_input='tomorrow' → {date: <tomorrow>}
        """
        
        entities = {}
        
        # Service selection
        if field_type == 'selected_service':
            # Extract service name from input
            # Could be "CBC", "Blood count", "सीबीसी", etc.
            entities['service_text'] = user_input.strip()
            # Will be matched to actual service in booking workflow
        
        # Name extraction
        elif field_type == 'patient_name':
            entities['name'] = user_input.strip()
        
        # Age extraction
        elif field_type == 'patient_age':
            import re
            match = re.search(r'\d+', user_input)
            if match:
                try:
                    entities['age'] = int(match.group())
                except:
                    entities['age_text'] = user_input.strip()
            else:
                entities['age_text'] = user_input.strip()
        
        # Gender extraction
        elif field_type == 'patient_gender':
            if 'male' in user_input.lower() or 'पुरुष' in user_input or 'm' in user_input.lower():
                entities['gender'] = 'M'
            elif 'female' in user_input.lower() or 'महिला' in user_input or 'f' in user_input.lower():
                entities['gender'] = 'F'
            elif 'other' in user_input.lower() or 'अन्य' in user_input or 'o' in user_input.lower():
                entities['gender'] = 'O'
            else:
                entities['gender_text'] = user_input.strip()
        
        # Date extraction
        elif field_type == 'appointment_date':
            from datetime import datetime, timedelta
            today = datetime.now().date()
            
            if 'today' in user_input.lower() or 'आज' in user_input or 'aaj' in user_input.lower():
                entities['date'] = today.isoformat()
            elif 'tomorrow' in user_input.lower() or 'कल' in user_input or 'kal' in user_input.lower():
                entities['date'] = (today + timedelta(days=1)).isoformat()
            elif 'day after' in user_input.lower() or 'परसों' in user_input:
                entities['date'] = (today + timedelta(days=2)).isoformat()
            else:
                entities['date_text'] = user_input.strip()
        
        # Time extraction
        elif field_type == 'appointment_time':
            import re
            # Try to extract time like "9am", "10:00", "10 baje", etc.
            match = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(?:am|pm|a\.m|p\.m)?', user_input, re.IGNORECASE)
            if match:
                hour = int(match.group(1))
                minute = int(match.group(2)) if match.group(2) else 0
                entities['time'] = f"{hour:02d}:{minute:02d}"
            else:
                entities['time_text'] = user_input.strip()
        
        # Collection mode
        elif field_type == 'collection_type':
            if 'home' in user_input.lower() or 'घर' in user_input or 'ghar' in user_input.lower():
                entities['collection_type'] = 'home'
            elif 'center' in user_input.lower() or 'केंद्र' in user_input or 'clinic' in user_input.lower():
                entities['collection_type'] = 'center'
            else:
                entities['collection_text'] = user_input.strip()
        
        # Address collection
        elif field_type == 'collection_address':
            entities['address'] = user_input.strip()
        
        # Confirmation
        elif field_type == 'confirmation':
            if 'yes' in user_input.lower() or 'हाँ' in user_input or 'ok' in user_input.lower():
                entities['confirmed'] = True
            elif 'no' in user_input.lower() or 'नहीं' in user_input:
                entities['confirmed'] = False
            else:
                entities['confirmation_text'] = user_input.strip()
        
        return entities


if __name__ == "__main__":
    # Test routing decisions
    test_cases = [
        # Format: (user_input, detected_intent, language, active_booking, expected_workflow)
        ("Book me a test", "BOOKING_REQUEST", "en", None, "booking_workflow"),
        ("What is OPD timing?", "OPD_INFORMATION", "en", None, "opd_inquiry"),
        ("Do you have X-Ray?", "XRAY_INFORMATION", "en", None, "service_inquiry"),
        ("CBC", "SERVICE_INFORMATION", "en", {"phase": "SERVICE_SELECTION"}, "booking_workflow"),
        ("28", "PATIENT_INFORMATION", "en", {"phase": "PATIENT_AGE"}, "booking_workflow"),
    ]
    
    print("\n" + "="*80)
    print("CONTEXT-AWARE ROUTER - TEST CASES")
    print("="*80 + "\n")
    
    for user_input, intent, lang, booking, expected in test_cases:
        decision = ContextAwareRouter.route(
            user_input=user_input,
            detected_intent=intent,
            language=lang,
            active_booking_session=booking
        )
        
        status = "✓" if decision.workflow_type.value == expected else "✗"
        print(f"{status} Input: '{user_input}'")
        print(f"   → Workflow: {decision.workflow_type.value}")
        print(f"   → Confidence: {decision.confidence:.2f}")
        if decision.entities:
            print(f"   → Entities: {decision.entities}")
        print()
