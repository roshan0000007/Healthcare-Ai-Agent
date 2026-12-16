"""
🔥 STT Flow Integration - Complete Pipeline
===========================================

Integrates:
1. STT Transcription (audio → text)
2. Healthcare Detection (text → is_health)
3. Service Matching (text → specific tests/packages)
4. Intent Classification (text → intent)
5. Response Routing (intent → handler + data)

This replaces the basic transcription-only approach with a full detection pipeline.
"""

import logging
from typing import Optional, Dict, Tuple, Any
from dataclasses import dataclass

from .stt_manager import STTManager, CallSTTSession
from .stt_processor import STTResult
from .stt_detection_engine import STTDetectionEngine, STTDetectionResult, get_stt_detection_engine

logger = logging.getLogger(__name__)


@dataclass
class STTPipelineResult:
    """Complete result from STT pipeline"""
    
    # Raw transcription
    transcript: str
    stt_confidence: float
    
    # Detection results
    detection_result: STTDetectionResult
    
    # Intent and routing
    intent: str
    next_handler: str  # Which handler to route to
    handler_config: Dict[str, Any]  # Configuration for handler
    
    # Status
    is_success: bool
    error_message: Optional[str] = None


class STTFlowIntegration:
    """Complete STT flow from audio to routed intent"""
    
    def __init__(self, stt_manager: STTManager, detection_engine: Optional[STTDetectionEngine] = None):
        """
        Initialize STT flow integration.
        
        Args:
            stt_manager: STT manager instance
            detection_engine: Optional detection engine (uses singleton if None)
        """
        self.stt_manager = stt_manager
        self.detection_engine = detection_engine or get_stt_detection_engine()
        self.logger = logger
    
    async def process_complete_flow(
        self,
        call_id: str,
        language: str = 'en',
        conversation_state: Optional[str] = None
    ) -> STTPipelineResult:
        """
        Process complete STT flow: audio → detection → intent → routing.
        
        Args:
            call_id: Unique call ID
            language: Language code (en, hi, bn)
            conversation_state: Current conversation state
        
        Returns:
            STTPipelineResult with full routing information
        """
        
        self.logger.info(f"[STTFlow] 🎤 Starting complete STT flow for {call_id}")
        
        try:
            # ===== STEP 1: Get session and transcribed audio =====
            session = self.stt_manager.get_session(call_id)
            if not session:
                return STTPipelineResult(
                    transcript="",
                    stt_confidence=0.0,
                    detection_result=None,
                    intent="ERROR",
                    next_handler="error_handler",
                    handler_config={},
                    is_success=False,
                    error_message=f"No STT session found for {call_id}"
                )
            
            # ===== STEP 2: Transcribe audio =====
            self.logger.info(f"[STTFlow] 📝 STEP 1: Transcribing audio...")
            stt_result = await self.stt_manager.process_audio(call_id)
            
            if not stt_result:
                return STTPipelineResult(
                    transcript="",
                    stt_confidence=0.0,
                    detection_result=None,
                    intent="ERROR",
                    next_handler="error_handler",
                    handler_config={},
                    is_success=False,
                    error_message=f"Failed to transcribe audio for {call_id}"
                )
            
            transcript = stt_result.text
            stt_confidence = stt_result.confidence
            
            self.logger.info(f"[STTFlow] ✅ Transcribed: '{transcript}' (conf: {stt_confidence:.2f})")
            
            # ===== STEP 3: Healthcare detection + service matching =====
            self.logger.info(f"[STTFlow] 🏥 STEP 2: Detecting healthcare query and matching services...")
            
            # 🔥 PHASE 11 FIX: Pass caller voice parameters to detection engine
            detection_result = await self.detection_engine.process_transcript(
                transcript=transcript,
                language=language,
                conversation_state=conversation_state,
                transcription_confidence=stt_confidence,
                vad_confidence=getattr(stt_result, 'vad_confidence', None),
                is_listening_state=True,
                audio_source="caller"  # Always caller during normal flow
            )
            
            self.logger.info(f"[STTFlow] ✅ Detection: is_health={detection_result.is_health_related}, "
                           f"service={detection_result.detected_service}, conf={detection_result.confidence:.2f}")
            
            # ===== STEP 4: Route to appropriate handler =====
            self.logger.info(f"[STTFlow] 🔀 STEP 3: Routing to handler...")
            next_handler, handler_config = self._get_handler_routing(detection_result)
            
            self.logger.info(f"[STTFlow] ✅ Handler: {next_handler}")
            
            # ===== STEP 5: Create result =====
            result = STTPipelineResult(
                transcript=transcript,
                stt_confidence=stt_confidence,
                detection_result=detection_result,
                intent=detection_result.intent_classification,
                next_handler=next_handler,
                handler_config=handler_config,
                is_success=True,
                error_message=None
            )
            
            self.logger.info(f"[STTFlow] ✅ COMPLETE: Ready to route to {next_handler}")
            
            return result
        
        except Exception as e:
            self.logger.error(f"[STTFlow] ❌ Error in STT flow: {e}", exc_info=True)
            return STTPipelineResult(
                transcript="",
                stt_confidence=0.0,
                detection_result=None,
                intent="ERROR",
                next_handler="error_handler",
                handler_config={},
                is_success=False,
                error_message=str(e)
            )
    
    def _get_handler_routing(self, detection_result: STTDetectionResult) -> Tuple[str, Dict]:
        """
        Determine which handler to route to based on detection result.
        
        Returns:
            (handler_name, handler_config)
        """
        
        intent = detection_result.intent_classification
        query_type = detection_result.health_query_type.value
        is_health = detection_result.is_health_related
        
        # Handler routing logic
        if not is_health:
            # Non-healthcare query
            return "general_conversation_handler", {
                'query_type': query_type,
                'transcript': detection_result.transcript,
                'intent': intent
            }
        
        # Healthcare-related routing
        if intent == "TEST_INFORMATION":
            return "test_information_handler", {
                'query_type': query_type,
                'detected_service': detection_result.detected_service,
                'service_category': detection_result.service_category,
                'entity_matches': detection_result.entity_matches,
                'suggested_response': detection_result.suggested_response
            }
        
        elif intent == "TEST_BOOKING":
            return "test_booking_handler", {
                'query_type': query_type,
                'detected_service': detection_result.detected_service,
                'service_category': detection_result.service_category,
                'entity_matches': detection_result.entity_matches,
                'next_step': 'verify_patient' if 'test_id' in detection_result.entity_matches else 'choose_test'
            }
        
        elif intent == "OPD_BOOKING":
            return "opd_booking_handler", {
                'detected_service': detection_result.detected_service,
                'service_category': detection_result.service_category,
                'entity_matches': detection_result.entity_matches,
                'next_step': 'choose_specialty'
            }
        
        elif intent == "PRICING_INFORMATION":
            return "pricing_handler", {
                'detected_service': detection_result.detected_service,
                'entity_matches': detection_result.entity_matches,
                'suggested_response': detection_result.suggested_response
            }
        
        elif intent == "PREPARATION_INFORMATION":
            return "preparation_handler", {
                'detected_service': detection_result.detected_service,
                'entity_matches': detection_result.entity_matches,
                'suggested_response': detection_result.suggested_response
            }
        
        elif intent == "APPOINTMENT_STATUS":
            return "status_check_handler", {
                'next_step': 'verify_patient',
                'query_type': query_type
            }
        
        else:
            # Fallback for unrecognized healthcare intents
            return "general_conversation_handler", {
                'query_type': query_type,
                'transcript': detection_result.transcript,
                'intent': intent,
                'detected_service': detection_result.detected_service
            }
    
    async def get_suggested_response(self, detection_result: STTDetectionResult) -> str:
        """Get suggested AI response from detection result"""
        
        if detection_result.suggested_response:
            return detection_result.suggested_response
        
        # Fallback responses
        if not detection_result.is_health_related:
            return "Thank you for calling Apollo Healthcare. How can I assist you today?"
        
        if detection_result.detected_service:
            intent = detection_result.intent_classification
            if intent == "TEST_BOOKING":
                return f"I'll help you book the {detection_result.detected_service}. Let me first verify your details."
            elif intent == "TEST_INFORMATION":
                return f"The {detection_result.detected_service} is available. Would you like more information or would you like to book?"
            elif intent == "PRICING_INFORMATION":
                return f"Let me get the pricing details for the {detection_result.detected_service} for you."
        
        return "How can I help you with your healthcare needs today?"


class STTFlowOrchestrator:
    """High-level orchestrator for complete STT flow"""
    
    def __init__(self):
        self.stt_manager = None
        self.flow_integration = None
        self.logger = logger
    
    async def initialize(self, stt_manager: STTManager):
        """Initialize with STT manager"""
        self.stt_manager = stt_manager
        self.flow_integration = STTFlowIntegration(stt_manager)
        self.logger.info("[STTOrchestrator] 🚀 Initialized with STT flow integration")
    
    async def process_caller_utterance(
        self,
        call_id: str,
        language: str = 'en',
        conversation_state: Optional[str] = None
    ) -> STTPipelineResult:
        """
        Process caller utterance through complete STT pipeline.
        
        This is the main entry point for processing caller speech.
        
        Args:
            call_id: Unique call ID
            language: Language (en, hi, bn)
            conversation_state: Current conversation state
        
        Returns:
            STTPipelineResult ready for routing
        """
        
        if not self.flow_integration:
            self.logger.error("[STTOrchestrator] Flow integration not initialized")
            raise RuntimeError("STT flow integration not initialized")
        
        return await self.flow_integration.process_complete_flow(
            call_id=call_id,
            language=language,
            conversation_state=conversation_state
        )


# Singleton instance
_stt_orchestrator = None


def get_stt_orchestrator() -> STTFlowOrchestrator:
    """Get or create singleton instance"""
    global _stt_orchestrator
    if _stt_orchestrator is None:
        _stt_orchestrator = STTFlowOrchestrator()
    return _stt_orchestrator
