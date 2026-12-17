"""
Intent-Based Routing Engine
Routes conversations to appropriate workflows based on detected customer intent
Supports: booking flow, test inquiry flow, service inquiry flow, preparation inquiry flow, etc.
"""

import logging
import json
from typing import Optional, Dict, Tuple, List
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class IntentType(Enum):
    """All supported intent types"""
    # New booking intents (customer wants to create a new booking)
    BOOK_TEST = "book_test"
    BOOK_APPOINTMENT = "book_appointment"
    
    # Existing booking intents (customer has existing booking, wants to check/modify/cancel)
    BOOKING_STATUS_CHECK = "booking_status_check"  # "What's the status of my booking?"
    BOOKING_MODIFICATION = "booking_modification"   # "Can I reschedule my booking?"
    BOOKING_CANCELLATION = "booking_cancellation"   # "I want to cancel my booking"
    BOOKING_REFERENCE_CHECK = "booking_reference_check"  # "I have a booking reference number"
    
    # Other intents
    CHECK_AVAILABILITY = "check_availability"
    TEST_INQUIRY = "test_inquiry"
    SERVICE_INQUIRY = "service_inquiry"
    PREPARATION_INQUIRY = "preparation_inquiry"
    HEALTH_CHECKUP = "health_checkup"
    HOME_COLLECTION = "home_collection"
    GENERAL_INQUIRY = "general_inquiry"
    PRICING_INQUIRY = "pricing_inquiry"
    FAQ_INQUIRY = "faq_inquiry"
    UNKNOWN = "unknown"


@dataclass
class RoutingContext:
    """Context for routing decision"""
    intent: str  # Intent type
    service: Optional[str]  # Service category (pathology_lab, doctor_appointment, etc.)
    confidence: float  # Confidence score (0-1)
    customer_input: str  # Original customer query
    language: str  # Language code
    call_id: str  # Call identifier
    tenant_id: int  # Tenant/organization ID
    conversation_history: List[Dict]  # Multi-turn conversation context
    current_state: str  # Current conversation state


class IntentRouter:
    """Routes conversations to appropriate workflows based on detected intent"""
    
    @staticmethod
    def route(routing_context: RoutingContext) -> Tuple[str, Dict]:
        """
        Route conversation to appropriate workflow handler
        
        🔥 PHASE 1 FIX: Deterministic greeting detection BEFORE semantic search
        - Prevents "Hello" from being misclassified as "list_packages"
        - Returns early for greetings/acknowledgements
        - Skips expensive LLM tool selection for simple greetings
        
        🔥 PHASE 2 FIX: Intent confidence threshold validation
        - Prevents low-confidence intents (0.30) from triggering backend tools
        - Only executes tools if confidence >= 0.65 (or 0.80 for high-stakes)
        - Requests clarification for ambiguous inputs
        
        Args:
            routing_context: Routing context with intent and metadata
        
        Returns:
            (workflow_type, workflow_config)
        """
        from ..services.service_mapping_service import ServiceMappingService
        from .greeting_detector import GreetingDetector, IntentClassification
        from .intent_confidence_validator import IntentConfidenceValidator
        
        intent = routing_context.intent.lower()
        confidence = routing_context.confidence
        
        # 🔥 PHASE 1: DETERMINISTIC GREETING DETECTION (BEFORE semantic search)
        greeting_result = GreetingDetector.detect(
            routing_context.customer_input,
            language=routing_context.language,
            conversation_history=routing_context.conversation_history
        )
        
        # Return early if greeting/acknowledgement detected
        if greeting_result.intent == IntentClassification.GREETING:
            logger.info(f"[IntentRouter] 🎉 GREETING detected via deterministic matching (confidence: {greeting_result.confidence:.2f})")
            logger.info(f"[IntentRouter]    ├─ Keyword matched: {greeting_result.matched_keyword}")
            logger.info(f"[IntentRouter]    ├─ Language: {greeting_result.language}")
            logger.info(f"[IntentRouter]    └─ Bypassing semantic tool selection")
            return "greeting_response", IntentRouter._get_greeting_config(routing_context)
        
        elif greeting_result.intent == IntentClassification.ACKNOWLEDGEMENT:
            logger.info(f"[IntentRouter] ✅ ACKNOWLEDGEMENT detected via deterministic matching (confidence: {greeting_result.confidence:.2f})")
            logger.info(f"[IntentRouter]    ├─ Keyword matched: {greeting_result.matched_keyword}")
            logger.info(f"[IntentRouter]    ├─ Language: {greeting_result.language}")
            logger.info(f"[IntentRouter]    └─ Maintaining current phase")
            return "acknowledgement_response", IntentRouter._get_acknowledgement_config(routing_context)
        
        # 🔥 PHASE 2: INTENT CONFIDENCE VALIDATION (BEFORE tool execution)
        confidence_validation = IntentConfidenceValidator.validate(
            intent=intent,
            confidence=confidence,
            language=routing_context.language,
            conversation_history=routing_context.conversation_history
        )
        
        if not confidence_validation.should_execute_tools:
            logger.warning(f"[IntentRouter] ⚠️  Intent confidence too low for tool execution")
            logger.warning(f"[IntentRouter]    ├─ Intent: {intent}")
            logger.warning(f"[IntentRouter]    ├─ Confidence: {confidence:.2f}")
            logger.warning(f"[IntentRouter]    ├─ Threshold: {IntentConfidenceValidator.MIN_TOOL_EXECUTION_THRESHOLD:.2f}")
            logger.warning(f"[IntentRouter]    └─ Action: {confidence_validation.fallback_action}")
            return "clarification_request", {
                "workflow_type": "clarification",
                "language": routing_context.language,
                "clarification_message": confidence_validation.fallback_action,
                "original_intent": intent,
                "original_confidence": confidence
            }
        
        # 🔥 NEW: Detect healthcare service from customer input
        service_result = ServiceMappingService.detect_service(
            routing_context.customer_input,
            language=routing_context.language
        )
        
        logger.info(f"[IntentRouter] 🔀 Routing decision for call {routing_context.call_id}:")
        logger.info(f"[IntentRouter]    ├─ Intent: {intent}")
        logger.info(f"[IntentRouter]    ├─ Service: {service_result.service_type} (confidence: {service_result.confidence:.2f})")
        logger.info(f"[IntentRouter]    ├─ Confidence: {confidence:.2f}")
        logger.info(f"[IntentRouter]    └─ Language: {routing_context.language}")
        
        # Route based on service type first (highest priority)
        if service_result.confidence > 0.6:
            logger.info(f"[IntentRouter] 🏥 High confidence service detection: {service_result.service_type}")
            
            if service_result.service_type == 'emergency':
                logger.info(f"[IntentRouter] 🚨 EMERGENCY ESCALATION")
                return "emergency_escalation", IntentRouter._get_emergency_config(routing_context)
            
            elif service_result.service_type == 'opd':
                logger.info(f"[IntentRouter] 👨‍⚕️ Routing to OPD workflow")
                return "doctor_appointment_workflow", IntentRouter._get_opd_config(routing_context)
            
            elif service_result.service_type == 'usg':
                logger.info(f"[IntentRouter] 🔬 Routing to USG workflow")
                return "usg_booking_workflow", IntentRouter._get_usg_config(routing_context)
            
            elif service_result.service_type == 'pathology':
                logger.info(f"[IntentRouter] 🧪 Routing to PATHOLOGY workflow")
                return "pathology_booking_workflow", IntentRouter._get_pathology_config(routing_context)
            
            elif service_result.service_type == 'radiology':
                logger.info(f"[IntentRouter] 💉 Routing to RADIOLOGY workflow")
                return "radiology_booking_workflow", IntentRouter._get_radiology_config(routing_context)
            
            elif service_result.service_type == 'ipd':
                logger.info(f"[IntentRouter] 🏥 Routing to IPD workflow")
                return "ipd_inquiry_workflow", IntentRouter._get_ipd_config(routing_context)
            
            elif service_result.service_type == 'general_info':
                logger.info(f"[IntentRouter] ℹ️ Routing to GENERAL_INFO workflow")
                return "general_info_workflow", IntentRouter._get_general_info_config(routing_context)
        
        # Route based on intent if service detection low confidence
        if confidence < 0.3:
            # Low confidence - use general LLM conversation
            logger.warning(f"[IntentRouter] ⚠️ Low confidence ({confidence:.2f}) - routing to general flow")
            return "general_llm_conversation", {}
        
        # High confidence - route to specific workflow
        if intent in ["book_test", "book_appointment"]:
            logger.info(f"[IntentRouter] 📅 Routing to NEW BOOKING workflow")
            return "booking_workflow", IntentRouter._get_booking_config(routing_context)
        
        # 🔥 PHASE 4 FIX: Distinguish existing booking references from new booking requests
        elif intent in ["booking_status_check", "booking_reference_check", "booking_modification", "booking_cancellation"]:
            logger.info(f"[IntentRouter] 🔍 EXISTING BOOKING DETECTED - Intent: {intent}")
            logger.info(f"[IntentRouter]    ├─ Customer has existing booking or reference number")
            logger.info(f"[IntentRouter]    └─ Routing to EXISTING_BOOKING workflow")
            return "existing_booking_workflow", IntentRouter._get_existing_booking_config(routing_context, intent)
        
        elif intent in ["test_inquiry", "pricing_inquiry"]:
            logger.info(f"[IntentRouter] 🔬 Routing to TEST_INQUIRY workflow")
            return "test_inquiry_workflow", IntentRouter._get_test_inquiry_config(routing_context)
        
        elif intent in ["health_checkup", "service_inquiry"]:
            logger.info(f"[IntentRouter] 💊 Routing to HEALTH_CHECKUP workflow")
            return "health_checkup_workflow", IntentRouter._get_checkup_config(routing_context)
        
        elif intent == "preparation_inquiry":
            logger.info(f"[IntentRouter] 📋 Routing to PREPARATION workflow")
            return "preparation_workflow", IntentRouter._get_preparation_config(routing_context)
        
        elif intent == "home_collection":
            logger.info(f"[IntentRouter] 🏠 Routing to HOME_COLLECTION workflow")
            return "home_collection_workflow", IntentRouter._get_home_collection_config(routing_context)
        
        elif intent == "check_availability":
            logger.info(f"[IntentRouter] 📍 Routing to AVAILABILITY workflow")
            return "availability_workflow", IntentRouter._get_availability_config(routing_context)
        
        else:
            # Default to general LLM conversation
            logger.info(f"[IntentRouter] 🤖 Routing to GENERAL workflow")
            return "general_llm_conversation", {}
    
    @staticmethod
    def _get_booking_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for booking workflow"""
        return {
            "workflow_type": "booking",
            "required_fields": ["patient_name", "phone_number", "tests", "appointment_date", "appointment_slot", "collection_type"],
            "optional_fields": ["customer_email", "health_conditions", "special_instructions"],
            "language": routing_context.language,
            "service": routing_context.service or "pathology_lab",
            "initial_prompt": IntentRouter._get_booking_prompt(routing_context),
            "data_capture": {
                "patient_name": {"type": "string", "prompt": "What is your full name?"},
                "phone_number": {"type": "phone", "prompt": "What is your contact number?"},
                "tests": {"type": "list", "prompt": "Which tests would you like to book?"},
                "appointment_date": {"type": "date", "prompt": "When would you like the appointment?"},
                "appointment_slot": {"type": "choice", "options": ["morning", "afternoon", "evening"], "prompt": "Preferred time?"},
                "collection_type": {"type": "choice", "options": ["center", "home"], "prompt": "Center or home collection?"},
                "collection_address": {"type": "string", "prompt": "What is your collection address?", "conditional": True},
            }
        }
    
    @staticmethod
    def _get_existing_booking_config(routing_context: RoutingContext, booking_intent: str) -> Dict:
        """
        🔥 PHASE 4 FIX: Get configuration for EXISTING booking workflow
        
        Handles:
        - Checking status of existing booking
        - Rescheduling/modifying existing booking
        - Cancelling existing booking
        - Verifying booking reference number
        
        Args:
            routing_context: Routing context with customer input
            booking_intent: Specific existing booking intent (status_check, modification, etc.)
        """
        intent_descriptions = {
            "booking_status_check": "Check status of existing booking",
            "booking_reference_check": "Verify booking using reference number",
            "booking_modification": "Reschedule or modify existing booking",
            "booking_cancellation": "Cancel existing booking",
        }
        
        return {
            "workflow_type": "existing_booking",
            "booking_intent": booking_intent,
            "intent_description": intent_descriptions.get(booking_intent, "Manage existing booking"),
            "language": routing_context.language,
            "required_fields": ["booking_reference"],  # May get phone number or booking reference
            "optional_fields": ["phone_number", "patient_email"],
            "data_capture": {
                "booking_reference": {"type": "string", "prompt": "Can you provide your booking reference number or phone number?"},
                "new_date": {"type": "date", "prompt": "What date would you prefer?", "conditional": True},
                "new_time": {"type": "time", "prompt": "What time works best for you?", "conditional": True},
                "cancellation_reason": {"type": "string", "prompt": "May I know the reason for cancellation?", "conditional": True},
            }
        }
    
    
    @staticmethod
    def _get_test_inquiry_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for test inquiry workflow"""
        return {
            "workflow_type": "test_inquiry",
            "search_queries": [
                routing_context.customer_input,
                f"test about {routing_context.customer_input}",
                f"blood test {routing_context.customer_input}"
            ],
            "language": routing_context.language,
            "response_format": {
                "include_name": True,
                "include_description": True,
                "include_pricing": True,
                "include_preparation": True,
                "include_fasting": True,
                "include_booking_link": True,
            },
            "initial_prompt": IntentRouter._get_test_inquiry_prompt(routing_context),
        }
    
    @staticmethod
    def _get_checkup_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for health checkup workflow"""
        return {
            "workflow_type": "health_checkup",
            "search_queries": [
                routing_context.customer_input,
                "health checkup package",
                "complete wellness package"
            ],
            "language": routing_context.language,
            "capture_health_conditions": True,
            "capture_age": True,
            "capture_gender": True,
            "response_format": {
                "include_package_name": True,
                "include_package_tests": True,
                "include_package_price": True,
                "include_health_benefits": True,
                "include_preparation": True,
            },
            "initial_prompt": IntentRouter._get_checkup_prompt(routing_context),
        }
    
    @staticmethod
    def _get_preparation_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for preparation inquiry workflow"""
        return {
            "workflow_type": "preparation",
            "search_type": "faq",
            "language": routing_context.language,
            "response_format": {
                "include_fasting_requirements": True,
                "include_timing": True,
                "include_medication_instructions": True,
                "include_diet_restrictions": True,
                "include_sample_collection": True,
            },
            "initial_prompt": IntentRouter._get_preparation_prompt(routing_context),
        }
    
    @staticmethod
    def _get_home_collection_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for home collection workflow"""
        return {
            "workflow_type": "home_collection",
            "required_fields": ["address", "preferred_time"],
            "language": routing_context.language,
            "response_format": {
                "include_coverage_areas": True,
                "include_timing_options": True,
                "include_pricing_info": True,
                "include_how_to_book": True,
            },
            "initial_prompt": IntentRouter._get_home_collection_prompt(routing_context),
        }
    
    @staticmethod
    def _get_availability_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for availability checking workflow"""
        return {
            "workflow_type": "availability",
            "language": routing_context.language,
            "query_backend": True,  # Query actual availability from backend
            "response_format": {
                "include_available_dates": True,
                "include_available_slots": True,
                "include_locations": True,
            },
            "initial_prompt": IntentRouter._get_availability_prompt(routing_context),
        }
    
    # Prompt generation methods
    
    @staticmethod
    def _get_booking_prompt(context: RoutingContext) -> str:
        """Generate initial prompt for booking workflow"""
        language = context.language
        
        if language == "hi":
            return "बहुत अच्छा! मैं आपके लिए अपॉइंटमेंट बुक करने में मदद करूंगा। कृपया अपना नाम बताइए?"
        elif language == "bn":
            return "চমৎকার! আমি আপনার জন্য অ্যাপয়েন্টমেন্ট বুক করতে সাহায্য করব। দয়া করে আপনার নাম বলুন?"
        else:  # English
            return "Great! I'll help you book an appointment. Could you please provide your full name?"
    
    @staticmethod
    def _get_test_inquiry_prompt(context: RoutingContext) -> str:
        """Generate initial prompt for test inquiry workflow"""
        language = context.language
        
        if language == "hi":
            return "बिल्कुल! मैं आपको इस टेस्ट के बारे में विस्तृत जानकारी दूंगा - कीमत, तैयारी और अन्य विवरण।"
        elif language == "bn":
            return "নিশ্চিত! এই পরীক্ষা সম্পর্কে আমি আপনাকে বিস্তারিত তথ্য প্রদান করব - মূল্য, প্রস্তুতি এবং অন্যান্য বিবরণ।"
        else:  # English
            return "Of course! Let me give you detailed information about this test - pricing, preparation requirements, and more."
    
    @staticmethod
    def _get_checkup_prompt(context: RoutingContext) -> str:
        """Generate initial prompt for health checkup workflow"""
        language = context.language
        
        if language == "hi":
            return "बहुत अच्छा! मेरे पास आपके लिए कुछ शानदार स्वास्थ्य जांच पैकेज हैं। पहले बताइए आप कितने साल के हैं?"
        elif language == "bn":
            return "দুর্দান্ত! আমার কাছে আপনার জন্য কিছু দুর্দান্ত স্বাস্থ্য পরীক্ষার প্যাকেজ রয়েছে। প্রথমে বলুন আপনার বয়স কত?"
        else:  # English
            return "Excellent! I have some wonderful health checkup packages for you. First, could you tell me your age?"
    
    @staticmethod
    def _get_preparation_prompt(context: RoutingContext) -> str:
        """Generate initial prompt for preparation inquiry workflow"""
        language = context.language
        
        if language == "hi":
            return "बिल्कुल! टेस्ट की तैयारी के बारे में मैं आपको सभी जानकारी दूंगा - खान-पान, समय, दवाइयां, सब कुछ।"
        elif language == "bn":
            return "নিশ্চিত! পরীক্ষার প্রস্তুতি সম্পর্কে আমি আপনাকে সমস্ত তথ্য প্রদান করব - খাদ্য, সময়, ওষুধ, সবকিছু।"
        else:  # English
            return "Absolutely! I'll provide you with complete preparation information - diet, timing, medications, everything you need to know."
    
    @staticmethod
    def _get_home_collection_prompt(context: RoutingContext) -> str:
        """Generate initial prompt for home collection workflow"""
        language = context.language
        
        if language == "hi":
            return "बहुत बढ़िया! हम होम कलेक्शन सुविधा प्रदान करते हैं। आपका पता क्या है?"
        elif language == "bn":
            return "খুব ভালো! আমরা হোম কালেকশন সুবিধা প্রদান করি। আপনার ঠিকানা কী?"
        else:  # English
            return "Great! We offer home collection service. Could you provide your address?"
    
    @staticmethod
    def _get_availability_prompt(context: RoutingContext) -> str:
        """Generate initial prompt for availability checking workflow"""
        language = context.language
        
        if language == "hi":
            return "निश्चित! आइए उपलब्ध स्लॉट देखते हैं। कौन सी तारीख आपके लिए सुविधाजनक है?"
        elif language == "bn":
            return "নিশ্চিত! উপলব্ধ স্লট দেখি। কোন তারিখ আপনার জন্য সুবিধাজনক?"
        else:  # English
            return "Sure! Let me check available slots for you. What date works best for you?"
    
    # 🔥 NEW: Service-specific routing configurations
    
    @staticmethod
    def _get_emergency_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for emergency escalation"""
        from ..services.service_mapping_service import ServiceMappingService
        return {
            "workflow_type": "emergency_escalation",
            "priority": "critical",
            "escalate_immediately": True,
            "language": routing_context.language,
            "initial_prompt": ServiceMappingService.get_service_specific_prompts('emergency', routing_context.language).get('escalation', 'Emergency detected - connecting you now')
        }
    
    @staticmethod
    def _get_opd_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for OPD (Doctor appointment) workflow"""
        from ..services.service_mapping_service import ServiceMappingService
        prompts = ServiceMappingService.get_service_specific_prompts('opd', routing_context.language)
        return {
            "workflow_type": "opd_appointment",
            "service_type": "opd",
            "required_fields": ["patient_name", "phone_number", "doctor_specialty", "appointment_date", "appointment_slot", "medical_history"],
            "optional_fields": ["symptoms", "medical_reports", "preferred_doctor"],
            "language": routing_context.language,
            "initial_prompt": prompts.get('booking_start', 'I will help you book a doctor appointment'),
            "clinical_readiness": prompts.get('clinical_readiness', 'Do you have any medical reports?'),
        }
    
    @staticmethod
    def _get_usg_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for USG (Ultrasound) workflow"""
        from ..services.service_mapping_service import ServiceMappingService
        prompts = ServiceMappingService.get_service_specific_prompts('usg', routing_context.language)
        return {
            "workflow_type": "usg_booking",
            "service_type": "usg",
            "required_fields": ["patient_name", "phone_number", "usg_type", "appointment_date", "appointment_slot"],
            "optional_fields": ["pregnancy_status", "medical_history", "previous_scans"],
            "language": routing_context.language,
            "initial_prompt": prompts.get('booking_start', 'I will help you book an ultrasound'),
            "clinical_readiness": prompts.get('clinical_readiness', 'Do you have any health conditions I should know about?'),
        }
    
    @staticmethod
    def _get_pathology_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for Pathology (Blood tests) workflow"""
        from ..services.service_mapping_service import ServiceMappingService
        prompts = ServiceMappingService.get_service_specific_prompts('pathology', routing_context.language)
        return {
            "workflow_type": "pathology_booking",
            "service_type": "pathology",
            "required_fields": ["patient_name", "phone_number", "tests", "appointment_date", "appointment_slot", "collection_type"],
            "optional_fields": ["fasting_confirmation", "medical_history", "medications"],
            "language": routing_context.language,
            "initial_prompt": prompts.get('booking_start', 'I will help you book your blood tests'),
            "clinical_readiness": prompts.get('clinical_readiness', 'Will you be fasting for the test?'),
            "data_capture": {
                "tests": {"type": "list", "prompt": "Which tests would you like to book?"},
                "fasting_confirmation": {"type": "boolean", "prompt": "Are you fasting?"},
                "collection_type": {"type": "choice", "options": ["center", "home"], "prompt": "Center or home collection?"},
            }
        }
    
    @staticmethod
    def _get_radiology_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for Radiology (X-ray, CT, MRI) workflow"""
        from ..services.service_mapping_service import ServiceMappingService
        prompts = ServiceMappingService.get_service_specific_prompts('radiology', routing_context.language)
        return {
            "workflow_type": "radiology_booking",
            "service_type": "radiology",
            "required_fields": ["patient_name", "phone_number", "scan_type", "appointment_date", "appointment_slot", "body_part"],
            "optional_fields": ["medical_history", "previous_scans", "metallic_implants"],
            "language": routing_context.language,
            "initial_prompt": prompts.get('booking_start', 'I will help you book your imaging scan'),
            "clinical_readiness": prompts.get('clinical_readiness', 'Do you have any metallic implants?'),
        }
    
    @staticmethod
    def _get_ipd_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for IPD (Admission/Inpatient) workflow"""
        return {
            "workflow_type": "ipd_inquiry",
            "service_type": "ipd",
            "escalate_to_human": True,
            "language": routing_context.language,
            "initial_prompt": "For admission and inpatient inquiries, let me connect you with our admission team.",
        }
    
    @staticmethod
    def _get_general_info_config(routing_context: RoutingContext) -> Dict:
        """Get configuration for General Information workflow"""
        return {
            "workflow_type": "general_information",
            "service_type": "general_info",
            "language": routing_context.language,
            "initial_prompt": "I can help you with information about our facilities, timings, fees, preparation rules, and more. What would you like to know?",
            "info_categories": [
                "timings_and_hours",
                "fees_and_pricing",
                "preparation_and_fasting",
                "facilities_and_location",
                "contact_and_directions"
            ]
        }
    
    @staticmethod
    def _get_greeting_config(routing_context: RoutingContext) -> Dict:
        """
        Get configuration for GREETING response
        
        🔥 PHASE 1 FIX: Deterministic greeting detected
        - No semantic tool selection
        - No RAG retrieval
        - No patient identification
        - Simple, natural greeting response
        """
        greetings = {
            "en": "Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?",
            "hi": "अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?",
            "bn": "নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?"
        }
        
        return {
            "workflow_type": "greeting_response",
            "intent_type": "GREETING",
            "language": routing_context.language,
            "response_text": greetings.get(routing_context.language, greetings["en"]),
            "skip_semantic_search": True,
            "skip_rag_retrieval": True,
            "skip_patient_identification": True,
            "disable_aggressive_processing": True,
            "phase_transition": "INITIAL_INTERACTION",
            "allow_duplicate_processing": False,
            "response_duration_ms": 3000,  # ~2-3 seconds
        }
    
    @staticmethod
    def _get_acknowledgement_config(routing_context: RoutingContext) -> Dict:
        """
        Get configuration for ACKNOWLEDGEMENT response
        
        🔥 PHASE 1 FIX: Deterministic acknowledgement detected
        - No semantic tool selection
        - No phase transition
        - Maintain current conversation phase
        - Brief, natural acknowledgement
        """
        acknowledgements = {
            "en": "Sure, I understand. How else can I help?",
            "hi": "ठीक है, मैं समझ गई। और कैसे मदद कर सकती हूँ?",
            "bn": "ঠিক আছে, আমি বুঝেছি। আর কোনো উপায়ে সাহায্য করতে পারি?"
        }
        
        return {
            "workflow_type": "acknowledgement_response",
            "intent_type": "ACKNOWLEDGEMENT",
            "language": routing_context.language,
            "response_text": acknowledgements.get(routing_context.language, acknowledgements["en"]),
            "skip_semantic_search": True,
            "skip_rag_retrieval": True,
            "skip_patient_identification": True,
            "disable_aggressive_processing": True,
            "phase_transition": None,  # Maintain current phase
            "allow_duplicate_processing": False,
            "response_duration_ms": 2000,  # ~1-2 seconds
        }


class WorkflowHandler:
    """Handles different workflow types"""
    
    @staticmethod
    async def handle_booking_workflow(call_id: str, routing_context: RoutingContext, vector_db) -> str:
        """Handle booking workflow"""
        logger.info(f"[WorkflowHandler] 📅 Starting BOOKING workflow for {call_id}")
        
        # Get initial prompt
        config = IntentRouter._get_booking_config(routing_context)
        
        # Return workflow-specific system prompt
        return f"""You are a healthcare appointment booking specialist.
        
Your role: Help customer book tests or appointments with ALL required details:
1. Patient full name
2. Phone number (10 digits)
3. Test/service selection (get specific test names from Vector DB)
4. Appointment date (today, tomorrow, or specific date)
5. Preferred time slot (morning/afternoon/evening)
6. Collection type (center or home)
7. Collection address (if home collection)

WORKFLOW STEPS:
- Ask for each field one at a time
- Confirm each detail before moving forward
- For test selection, search Vector DB and provide specific test names with prices
- Once all details collected, present confirmation summary
- Ask "Should I proceed with booking?" and wait for confirmation
- If confirmed, guide customer through booking completion

CURRENT COLLECTED DATA:
{json.dumps(routing_context.__dict__, indent=2)}

VECTOR DB AVAILABLE TESTS:
- Blood Sugar Test (₹300, 8-hour fasting)
- Complete Blood Count (₹200, no fasting)
- Lipid Profile (₹500, 12-hour fasting)
- Liver Function Tests (₹400, no fasting)
- Thyroid Profile (₹600, no fasting)
- Kidney Function Tests (₹350, no fasting)

TONE: Professional, warm, and efficient. Help customer complete booking smoothly.
"""
    
    @staticmethod
    async def handle_test_inquiry_workflow(call_id: str, routing_context: RoutingContext, vector_db) -> str:
        """Handle test inquiry workflow"""
        logger.info(f"[WorkflowHandler] 🔬 Starting TEST_INQUIRY workflow for {call_id}")
        
        # Search Vector DB for test information
        from src.vector_db import VectorDatabase
        
        test_results = VectorDatabase.search_tests(
            routing_context.customer_input,
            language=routing_context.language,
            n_results=3
        )
        
        logger.info(f"[WorkflowHandler] 🔬 Found {len(test_results)} relevant tests")
        
        # Build test information string
        test_info = ""
        for test in test_results:
            test_info += f"\n- {test.get('name')}: {test.get('description')}"
        
        return f"""You are a healthcare test information specialist.

Your role: Provide comprehensive information about blood tests and diagnostics.

CUSTOMER QUERY: {routing_context.customer_input}

AVAILABLE TESTS (from database):
{test_info}

INFORMATION TO PROVIDE:
1. Test name and what it measures
2. Why this test is important
3. Normal reference ranges (if applicable)
4. Fasting requirements
5. Preparation instructions
6. Typical turnaround time
7. Sample collection process
8. Cost/pricing information
9. Option to book the test

TONE: Informative, reassuring, and medical-accurate but simple language.
Avoid jargon. Use patient-friendly explanations.
"""
    
    @staticmethod
    async def handle_health_checkup_workflow(call_id: str, routing_context: RoutingContext, vector_db) -> str:
        """Handle health checkup workflow"""
        logger.info(f"[WorkflowHandler] 💊 Starting HEALTH_CHECKUP workflow for {call_id}")
        
        return f"""You are a preventive health specialist recommending wellness packages.

Your role: Recommend appropriate health checkup packages based on customer's:
- Age and health status
- Specific health concerns
- Budget
- Lifestyle

WORKFLOW:
1. Ask customer's age
2. Ask if they have any existing health conditions
3. Ask about specific health concerns
4. Ask budget range (optional)
5. Recommend 2-3 specific packages:
   - Basic Wellness Package (₹5000)
   - Standard Health Checkup (₹8000)
   - Premium Comprehensive Checkup (₹12000)
6. Explain what each package includes
7. Help with booking if customer is interested

TONE: Caring, preventive-focused, non-alarmist but thorough.
Emphasize importance of preventive health check-ups.
"""


# Routing decision maker
class RoutingDecision:
    """Makes routing decision based on intent"""
    
    @staticmethod
    async def make_decision(
        customer_input: str,
        language: str,
        call_id: str,
        tenant_id: int,
        conversation_history: List[Dict],
        vector_db
    ) -> Tuple[str, Dict, str]:
        """
        Make routing decision and return workflow info
        
        🔥 FIX: Safe handling of None intent results
        - Guard against missing 'intent' key
        - Safely call .get() on potentially None values
        - Fallback to general_inquiry on routing errors
        
        Returns:
            (workflow_type, workflow_config, system_prompt)
        """
        from src.llm.orchestrator import SemanticSearchEngine
        
        try:
            # Detect intent using Vector DB
            intent_result = SemanticSearchEngine.detect_intent_semantically(
                customer_input,
                language=language
            )
            
            # 🔥 FIX: Guard against None intent_result
            if intent_result is None:
                logger.warning(f"[RoutingDecision] ⚠️  Intent detection returned None")
                intent_result = {
                    'intent': 'general_inquiry',
                    'service': None,
                    'confidence': 0.0
                }
            
            logger.info(f"[RoutingDecision] 🎯 Intent detected: {intent_result}")
            
            # 🔥 FIX: Safely extract fields with defaults
            intent_value = intent_result.get('intent') if intent_result else None
            if not intent_value or intent_value == 'None':
                logger.warning(f"[RoutingDecision] ⚠️  Intent is None or 'None' string, using default")
                intent_value = 'general_inquiry'
            
            confidence_value = intent_result.get('confidence', 0) if intent_result else 0
            if not isinstance(confidence_value, (int, float)):
                logger.warning(f"[RoutingDecision] ⚠️  Invalid confidence value: {confidence_value}, using 0")
                confidence_value = 0
            
            # Build routing context
            routing_context = RoutingContext(
                intent=intent_value,
                service=intent_result.get('service') if intent_result else None,
                confidence=confidence_value,
                customer_input=customer_input,
                language=language,
                call_id=call_id,
                tenant_id=tenant_id,
                conversation_history=conversation_history or [],
                current_state="processing"
            )
            
            # Route to appropriate workflow
            workflow_type, workflow_config = IntentRouter.route(routing_context)
            
            # 🔥 FIX: Guard against None workflow_type
            if not workflow_type:
                logger.warning(f"[RoutingDecision] ⚠️  Workflow type is None, using default")
                workflow_type = "general_llm_conversation"
                workflow_config = {}
            
            logger.info(f"[RoutingDecision] 🔀 Routed to: {workflow_type}")
            logger.info(f"[RoutingDecision] ⚙️ Config: {json.dumps(workflow_config or {}, indent=2)}")
            
            # Get workflow-specific system prompt
            system_prompt = None
            try:
                if workflow_type == "booking_workflow":
                    system_prompt = await WorkflowHandler.handle_booking_workflow(call_id, routing_context, vector_db)
                elif workflow_type == "test_inquiry_workflow":
                    system_prompt = await WorkflowHandler.handle_test_inquiry_workflow(call_id, routing_context, vector_db)
                elif workflow_type == "health_checkup_workflow":
                    system_prompt = await WorkflowHandler.handle_health_checkup_workflow(call_id, routing_context, vector_db)
                else:
                    # Default LLM conversation
                    system_prompt = None
            except Exception as prompt_error:
                logger.warning(f"[RoutingDecision] ⚠️  Error generating system prompt: {prompt_error}")
                system_prompt = None
            
            return workflow_type, workflow_config or {}, system_prompt
        
        except Exception as e:
            logger.error(f"[RoutingDecision] ❌ Error in make_decision: {e}", exc_info=True)
            # 🔥 FIX: Return safe defaults instead of crashing
            logger.warning(f"[RoutingDecision] 📋 Falling back to general_llm_conversation")
            return "general_llm_conversation", {}, None
