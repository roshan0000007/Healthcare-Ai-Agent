"""
BOOKING WORKFLOW INTEGRATION CODE
Integration code for ReceptionistFlow to use booking workflow services
Copy-paste ready implementation
"""

# ============================================================================
# ADD THIS TO: src/voice/receptionist_flow.py
# ============================================================================

# At the top of the file, add imports:
from ..services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from ..services.booking_state_manager import BookingPhase
import redis
import json

# In the ReceptionistFlow class __init__, add:
def __init__(self, call_id: str, language: str = "en"):
    # ... existing __init__ code ...
    
    # 🔥 NEW: Booking workflow
    self.booking_manager = None
    self.redis_client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        decode_responses=True
    )
    self.caller_number = None  # Set from call handler


# Add this new method to ReceptionistFlow class:
async def _detect_booking_intent(self, caller_text: str) -> bool:
    """
    Detect if caller wants to book appointment/test
    
    Args:
        caller_text: Caller's speech transcribed
    
    Returns:
        True if booking intent detected
    """
    text_lower = caller_text.lower()
    
    booking_keywords = [
        'book', 'appointment', 'schedule', 'test', 'blood test',
        'booking', 'अपॉइंटमेंट', 'बुक', 'परीक्षा',  # Hindi
        'অ্যাপয়েন্টমেন্ট', 'বুক', 'পরীক্ষা',  # Bengali
    ]
    
    for keyword in booking_keywords:
        if keyword in text_lower:
            logger.info(f"[ReceptionistFlow] 📝 Booking intent detected: {keyword}")
            return True
    
    return False


# Replace/update the existing process_customer_response method:
async def process_customer_response(self, response_text: str) -> Optional[str]:
    """
    Process customer input and generate contextual response
    Enhanced with booking workflow support
    
    Args:
        response_text: Customer's transcribed speech
    
    Returns:
        Response text to play back
    """
    try:
        self.context.turn_count += 1
        logger.info(f"[ReceptionistFlow] ============ TURN {self.context.turn_count} ============")
        logger.info(f"[ReceptionistFlow] Session: {self.call_id}")
        logger.info(f"[ReceptionistFlow] 👤 Customer input: {response_text}")
        
        # Track conversation
        self.context.conversation_history.append({
            "turn": self.context.turn_count,
            "speaker": "customer",
            "text": response_text
        })
        self.context.full_conversation_text += f"Customer: {response_text}\n"
        
        # ========== 🔥 NEW: BOOKING WORKFLOW INTEGRATION ==========
        
        # Check if booking workflow should be initiated
        if not self.booking_manager and await self._detect_booking_intent(response_text):
            logger.info(f"[ReceptionistFlow] 🎯 Starting booking workflow")
            
            # Get caller number from call context (must be set by CallHandler)
            if not self.caller_number:
                logger.warning(f"[ReceptionistFlow] ⚠️ No caller_number available, using placeholder")
                self.caller_number = "+919999999999"
            
            # Initialize booking session
            self.booking_manager = BookingWorkflowOrchestrator.initialize_booking_session(
                call_id=self.call_id,
                tenant_id=1,  # TODO: Get from call context
                caller_number=self.caller_number,
                language=self.language
            )
            
            logger.info(f"[ReceptionistFlow] ✅ Booking session initialized")
        
        # Process booking workflow if active
        if self.booking_manager:
            logger.info(f"[ReceptionistFlow] 📋 In booking workflow, phase: {self.booking_manager.state.phase.value}")
            
            # Process caller response
            success, field_name, field_data = BookingWorkflowOrchestrator.process_caller_response(
                manager=self.booking_manager,
                caller_response=response_text
            )
            
            if not success and field_name:
                # Field extraction failed - ask again
                logger.warning(f"[ReceptionistFlow] ⚠️ Could not extract {field_name}, asking again")
                next_q = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
                
                if next_q:
                    response = f"I'm sorry, could you repeat that? {next_q}"
                    self.context.conversation_history.append({
                        "turn": self.context.turn_count,
                        "speaker": "assistant",
                        "text": response
                    })
                    self.context.full_conversation_text += f"Assistant: {response}\n"
                    
                    # Save state to Redis
                    BookingWorkflowOrchestrator.save_session_state(
                        self.booking_manager, self.redis_client
                    )
                    
                    return response
            
            # Check if ready for confirmation
            if self.booking_manager.state.phase == BookingPhase.CONFIRMATION:
                logger.info(f"[ReceptionistFlow] ✅ All details collected, confirming booking")
                
                # Persist booking to database
                success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(
                    self.booking_manager
                )
                
                if success:
                    # Generate confirmation message
                    confirmation = BookingWorkflowOrchestrator.generate_confirmation_message(
                        self.booking_manager, details
                    )
                    
                    logger.info(f"[ReceptionistFlow] ✅ Booking confirmed: {booking_ref}")
                    
                    self.context.conversation_history.append({
                        "turn": self.context.turn_count,
                        "speaker": "assistant",
                        "text": confirmation
                    })
                    self.context.full_conversation_text += f"Assistant: {confirmation}\n"
                    
                    # Clear booking manager (booking complete)
                    self.booking_manager = None
                    
                    return confirmation
                else:
                    # Persistence failed
                    error_msg = "I'm sorry, I'm having trouble completing your booking. Please try again."
                    logger.error(f"[ReceptionistFlow] ❌ Booking persistence failed")
                    
                    self.context.conversation_history.append({
                        "turn": self.context.turn_count,
                        "speaker": "assistant",
                        "text": error_msg
                    })
                    
                    return error_msg
            
            # Still collecting details - get next question
            next_question = BookingWorkflowOrchestrator.get_next_question(self.booking_manager)
            
            if next_question:
                logger.info(f"[ReceptionistFlow] ❓ Next question: {next_question[:50]}...")
                
                self.context.conversation_history.append({
                    "turn": self.context.turn_count,
                    "speaker": "assistant",
                    "text": next_question
                })
                self.context.full_conversation_text += f"Assistant: {next_question}\n"
                
                # Save state to Redis for next turn
                BookingWorkflowOrchestrator.save_session_state(
                    self.booking_manager, self.redis_client
                )
                
                return next_question
        
        # ========== END BOOKING WORKFLOW ==========
        
        # If not in booking workflow, use normal LLM response
        logger.info(f"[ReceptionistFlow] 🤖 Using normal LLM response")
        response = await self._generate_contextual_response(response_text)
        
        # Track response
        if response:
            self.context.conversation_history.append({
                "turn": self.context.turn_count,
                "speaker": "assistant",
                "text": response
            })
            self.context.full_conversation_text += f"Assistant: {response}\n"
        
        return response
        
    except Exception as e:
        logger.error(f"[ReceptionistFlow] Error processing response: {e}", exc_info=True)
        fallback = "I'm having trouble. Can you repeat that?"
        
        self.context.conversation_history.append({
            "turn": self.context.turn_count,
            "speaker": "assistant",
            "text": fallback
        })
        self.context.full_conversation_text += f"Assistant: {fallback}\n"
        
        return fallback


# Add this to the CallHandler (call_handler.py) to set caller_number:
# After creating ReceptionistFlow instance:
receptionist.caller_number = caller_phone_number  # E164 format


# ============================================================================
# ADD THIS TO: src/handlers/call_handler.py (or wherever ReceptionistFlow initialized)
# ============================================================================

# Add imports:
from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator

# In CallHandler initialization, pass caller number:
async def initialize_call_handler(call_id: str, caller_number: str):
    """Initialize call handler and receptionist flow"""
    
    # Create receptionist flow
    receptionist = ReceptionistFlow(call_id, language="en")
    
    # 🔥 SET CALLER NUMBER FOR BOOKING WORKFLOW
    receptionist.caller_number = caller_number  # Must be E164 format like "+919876543210"
    
    # Rest of initialization...
    return receptionist


# ============================================================================
# USAGE EXAMPLE - Complete Booking Flow
# ============================================================================

"""
Turn 1 - Booking Intent:
  Caller: "I want to book a blood test"
  System: (Detects booking intent, initializes session)
  System: "Welcome! Which blood test would you like?"

Turn 2 - Service Selection:
  Caller: "Blood sugar"
  System: (Matches to Blood Sugar Test)
  System: "Great! When would you prefer?"

Turn 3 - Date:
  Caller: "Tomorrow"
  System: (Parses to 2026-12-12)
  System: "We have slots at 10 AM, 11 AM, or 2 PM. Which works?"

Turn 4 - Time:
  Caller: "10 AM"
  System: (Selects slot)
  System: "Will center collection work?"

Turn 5 - Collection Mode:
  Caller: "Yes"
  System: (All fields collected)
  System: (Persists booking to MySQL)
  System: "Perfect! Your booking is confirmed for tomorrow at 10 AM 
           at our center. Reference: BK202612112056. Thank you!"
"""

# ============================================================================
# REDIS SESSION RECOVERY
# ============================================================================

"""
If call disconnects and reconnects on same call_id:

1. Load previous booking state:
   manager = BookingWorkflowOrchestrator.load_session_state(
       call_id=call_id,
       redis_client=redis_client
   )

2. Resume from where it left off:
   if manager:
       # Continue with booking workflow
       next_q = BookingWorkflowOrchestrator.get_next_question(manager)
       system_response = next_q
"""

# ============================================================================
# TESTING
# ============================================================================

"""
Test the booking workflow:

from src.services.booking_workflow_orchestrator import BookingWorkflowOrchestrator
from src.services.booking_state_manager import BookingPhase

# 1. Initialize
manager = BookingWorkflowOrchestrator.initialize_booking_session(
    call_id="test_123",
    tenant_id=1,
    caller_number="+919876543210",  # Must be E164
    language="en"
)

# 2. Process responses
responses = [
    "Rajesh Kumar",        # patient_name
    "35",                  # patient_age
    "Male",                # patient_gender
    "Blood sugar test",    # service selection
    "Tomorrow",            # date
    "10 AM",              # time
    "Center",             # collection mode
]

for response_text in responses:
    success, field, data = BookingWorkflowOrchestrator.process_caller_response(
        manager=manager,
        caller_response=response_text
    )
    print(f"✅ {field}: {data}")
    
    # Get next question
    next_q = BookingWorkflowOrchestrator.get_next_question(manager)
    if next_q:
        print(f"❓ {next_q}")

# 3. Confirm booking
success, booking_ref, details = BookingWorkflowOrchestrator.confirm_and_persist_booking(manager)
if success:
    print(f"✅ Booked! Reference: {booking_ref}")
"""
