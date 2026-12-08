"""
🎙️ RECEPTIONIST CONVERSATION FLOW ORCHESTRATOR
Manages smooth, zero-delay conversations in female voice (Priya)
No awkward pauses, natural transitions, progressive information gathering
"""

import logging
import asyncio
from typing import Dict, Optional, List, Any
from dataclasses import dataclass, field
from datetime import datetime

from ..config import (
    RECEPTIONIST_FLOW,
    RECEPTIONIST_VOICE,
    CONVERSATION_TIMINGS,
    QUICK_RESPONSES,
)
from ..tts import get_tts_service

logger = logging.getLogger(__name__)


@dataclass
class ConversationContext:
    """Maintains conversation state without delays"""
    
    call_id: str
    language: str = "en"
    state: str = "START"
    
    # Customer information (collected progressively)
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_age: Optional[str] = None
    customer_health_conditions: Optional[str] = None
    
    # Booking information
    selected_package: Optional[str] = None
    preferred_location: Optional[str] = None
    appointment_date: Optional[str] = None
    appointment_time: Optional[str] = None
    
    # Conversation tracking
    turn_count: int = 0
    is_first_response: bool = True
    skip_introduction: bool = False
    
    # Metadata
    start_time: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for session storage"""
        return {
            'call_id': self.call_id,
            'language': self.language,
            'state': self.state,
            'customer_name': self.customer_name,
            'customer_phone': self.customer_phone,
            'customer_age': self.customer_age,
            'customer_health_conditions': self.customer_health_conditions,
            'selected_package': self.selected_package,
            'preferred_location': self.preferred_location,
            'appointment_date': self.appointment_date,
            'appointment_time': self.appointment_time,
            'turn_count': self.turn_count,
        }


class ReceptionistFlow:
    """Manages smooth receptionist conversation flow with zero delays"""
    
    def __init__(self, call_id: str, language: str = "en"):
        """Initialize receptionist for a call
        
        Args:
            call_id: Unique call identifier
            language: Conversation language ('en', 'hi', 'bn')
        """
        self.call_id = call_id
        self.language = language
        self.context = ConversationContext(call_id=call_id, language=language)
        self.tts_service = get_tts_service()
        self.flow_config = RECEPTIONIST_FLOW.get(language, RECEPTIONIST_FLOW['en'])
        self.voice_config = RECEPTIONIST_VOICE.get(language, RECEPTIONIST_VOICE['en'])
        self.timings = CONVERSATION_TIMINGS
        
        logger.info(f"[ReceptionistFlow] Initialized for call {call_id} in {language}")
    
    async def start_conversation(self) -> Optional[str]:
        """Start conversation with opening greeting (non-blocking)
        
        Returns:
            Audio response text (actual audio sent to caller in background)
        """
        logger.info(f"[ReceptionistFlow] Starting conversation for {self.call_id}")
        
        # Get opening greeting
        greeting = self.flow_config['greeting']
        
        # Send greeting and schedule opening prompt (fire-and-forget)
        asyncio.create_task(self._play_greeting_sequence(greeting))
        
        return greeting
    
    async def _play_greeting_sequence(self, greeting: str):
        """Play greeting + opening prompt smoothly (fire-and-forget)
        
        This runs in background and doesn't block the call.
        Timing ensures natural conversation flow.
        """
        try:
            # 1. Synthesize greeting (cached if possible)
            logger.info(f"[ReceptionistFlow] 🎙️ Synthesizing greeting...")
            await self._synthesize_and_send(greeting, "greeting")
            
            # 2. Natural pause (let customer acknowledge)
            await asyncio.sleep(self.timings['greeting_to_opening'])
            
            # 3. Send opening prompt
            opening_prompt = self._get_opening_prompt()
            logger.info(f"[ReceptionistFlow] 📢 Playing opening prompt...")
            await self._synthesize_and_send(opening_prompt, "opening_prompt")
            
            self.context.state = "INQUIRY_TYPE"
            logger.info(f"[ReceptionistFlow] ✅ Greeting sequence complete, waiting for customer input")
            
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in greeting sequence: {e}", exc_info=True)
    
    async def process_customer_response(self, response_text: str) -> Optional[str]:
        """Process customer input and generate contextual response (non-blocking)
        
        Args:
            response_text: Customer's transcribed speech
        
        Returns:
            Response text to play back
        """
        try:
            self.context.turn_count += 1
            logger.info(f"[ReceptionistFlow] Turn {self.context.turn_count}: Customer response")
            logger.debug(f"[ReceptionistFlow] Response: {response_text}")
            
            # Determine context and generate response
            response = await self._generate_contextual_response(response_text)
            
            # Send response (fire-and-forget, non-blocking)
            if response:
                asyncio.create_task(self._synthesize_and_send(response, "contextual"))
            
            return response
            
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error processing response: {e}", exc_info=True)
            # Return fallback response
            return "I didn't quite catch that. Could you please repeat?"
    
    async def _generate_contextual_response(self, customer_input: str) -> Optional[str]:
        """Generate natural response based on conversation state
        
        Returns the most appropriate response without delays.
        """
        state = self.context.state
        
        if state == "INQUIRY_TYPE":
            return await self._handle_inquiry_type(customer_input)
        elif state == "PACKAGE_SELECTION":
            return await self._handle_package_selection(customer_input)
        elif state == "PERSONAL_INFO":
            return await self._handle_personal_info(customer_input)
        elif state == "CONTACT_INFO":
            return await self._handle_contact_info(customer_input)
        elif state == "LOCATION_PREFERENCE":
            return await self._handle_location(customer_input)
        elif state == "APPOINTMENT_BOOKING":
            return await self._handle_appointment(customer_input)
        else:
            return "How else can I assist you?"
    
    async def _handle_inquiry_type(self, customer_input: str) -> str:
        """Handle initial inquiry classification"""
        input_lower = customer_input.lower()
        
        if any(word in input_lower for word in ['book', 'appointment', 'schedule', 'when']):
            self.context.state = "PACKAGE_SELECTION"
            return self.flow_config['package_inquiry']['intro'] + " " + self.flow_config['package_inquiry']['options']
        
        elif any(word in input_lower for word in ['info', 'package', 'test', 'price', 'cost']):
            self.context.state = "PACKAGE_SELECTION"
            return self.flow_config['package_inquiry']['options']
        
        elif any(word in input_lower for word in ['question', 'help', 'concern', 'health']):
            self.context.state = "PERSONAL_INFO"
            return self.flow_config['health_history']['intro']
        
        else:
            # Default to package selection
            self.context.state = "PACKAGE_SELECTION"
            return self.flow_config['package_inquiry']['intro']
    
    async def _handle_package_selection(self, customer_input: str) -> str:
        """Handle package selection"""
        packages = {
            'basic': 'Basic Wellness Package',
            'advanced': 'Advanced Health Checkup',
            'preventive': 'Preventive Screening Package',
        }
        
        for key, name in packages.items():
            if key in customer_input.lower():
                self.context.selected_package = name
                self.context.state = "PERSONAL_INFO"
                return f"Excellent choice! {name} is very popular. {self.flow_config['health_history']['intro']}"
        
        # Unclear choice, repeat options
        return self.flow_config['package_inquiry']['clarify']
    
    async def _handle_personal_info(self, customer_input: str) -> str:
        """Handle personal information collection"""
        # Try to extract name if not already provided
        if not self.context.customer_name:
            self.context.customer_name = customer_input.strip()
            self.context.state = "DEMOGRAPHIC"
            return f"Nice to meet you, {self.context.customer_name}! {self.flow_config['demographic']['intro']}"
        
        # Try to extract age
        if not self.context.customer_age:
            self.context.customer_age = customer_input
            self.context.state = "HEALTH_HISTORY"
            return self.flow_config['health_history']['options']
        
        return self.flow_config['health_history']['flexible']
    
    async def _handle_contact_info(self, customer_input: str) -> str:
        """Handle contact information"""
        # Extract phone number
        phone = ''.join(filter(str.isdigit, customer_input))
        
        if len(phone) == 10:
            self.context.customer_phone = phone
            self.context.state = "LOCATION_PREFERENCE"
            return f"Perfect! I have your number as {phone}. {self.flow_config['location']['intro']}"
        else:
            return self.flow_config['errors']['invalid_phone']
    
    async def _handle_location(self, customer_input: str) -> str:
        """Handle location preference"""
        locations = ['mumbai', 'bangalore', 'delhi', 'hyderabad', 'chennai']
        
        for loc in locations:
            if loc in customer_input.lower():
                self.context.preferred_location = loc.capitalize()
                self.context.state = "APPOINTMENT_BOOKING"
                return f"Great! Our {self.context.preferred_location} center is ready. {self.flow_config['scheduling']['availability']}"
        
        return self.flow_config['location']['options']
    
    async def _handle_appointment(self, customer_input: str) -> str:
        """Handle appointment scheduling"""
        # Store appointment preference
        self.context.appointment_date = customer_input[:20]  # Truncate to date
        self.context.state = "CONFIRMATION"
        
        # Generate confirmation
        summary = self._generate_booking_summary()
        return self.flow_config['booking_confirmation']['confirmation'] + " " + summary
    
    def _get_opening_prompt(self) -> str:
        """Get natural opening prompt"""
        import random
        prompts = self.flow_config['opening_prompts']
        return random.choice(prompts)
    
    def _generate_booking_summary(self) -> str:
        """Generate booking confirmation summary"""
        summary = f"Name: {self.context.customer_name}, "
        if self.context.selected_package:
            summary += f"Package: {self.context.selected_package}, "
        if self.context.appointment_date:
            summary += f"Date: {self.context.appointment_date}, "
        if self.context.preferred_location:
            summary += f"Location: {self.context.preferred_location}, "
        return summary
    
    async def _synthesize_and_send(self, text: str, purpose: str = "response"):
        """Synthesize text to speech and send to caller (non-blocking)
        
        Uses pre-caching and parallel synthesis for zero delays.
        """
        try:
            if not text or not self.tts_service:
                return
            
            logger.info(f"[ReceptionistFlow] 🎵 TTS: {purpose} ({len(text)} chars)")
            
            # Use pre-cached DTMF prompts if available
            # Otherwise, synthesize on-demand
            result = await self.tts_service.convert_response_to_speech(
                call_id=self.call_id,
                text=text,
                language=self.language,
                voice=self.voice_config['voice'],
                timeout_seconds=2  # 2-second max (pre-cached preferred)
            )
            
            if result.get('success'):
                logger.info(f"[ReceptionistFlow] ✅ Audio sent: {result.get('audio_size_bytes', 0)} bytes")
            else:
                logger.warning(f"[ReceptionistFlow] ⚠️ TTS failed: {result.get('error')}")
        
        except Exception as e:
            logger.error(f"[ReceptionistFlow] Error in TTS: {e}")
    
    def get_context_snapshot(self) -> Dict[str, Any]:
        """Get current conversation context for logging/debugging"""
        return self.context.to_dict()


# ============================================================
# GLOBAL CONVERSATION MANAGER
# ============================================================
_active_conversations: Dict[str, ReceptionistFlow] = {}


def get_receptionist_flow(call_id: str, language: str = "en") -> ReceptionistFlow:
    """Get or create receptionist flow for a call
    
    Args:
        call_id: Unique call identifier
        language: Conversation language
    
    Returns:
        ReceptionistFlow instance
    """
    if call_id not in _active_conversations:
        _active_conversations[call_id] = ReceptionistFlow(call_id, language)
    
    return _active_conversations[call_id]


def cleanup_conversation(call_id: str):
    """Clean up conversation after call ends"""
    if call_id in _active_conversations:
        logger.info(f"[ReceptionistFlow] Cleaning up conversation for {call_id}")
        del _active_conversations[call_id]
