"""
Complete State-Driven Booking Conversation Workflow - PHASE 5 Implementation

Implements a proper, context-aware booking workflow that:
1. Guides the user through booking step-by-step
2. Collects only necessary information
3. Validates responses
4. Maintains state across multiple turns
5. Generates natural language prompts
6. Handles both new and existing patients
7. Supports both English and Hindi conversations

Booking Phases:
1. GREETING - Initial interaction
2. PATIENT_LOOKUP - Check if patient exists
3. SERVICE_SELECTION - Ask which service/test
4. PATIENT_DETAILS - Collect name, age, gender (if new patient)
5. DATE_SELECTION - Which date would you prefer
6. SLOT_SELECTION - Choose from available slots
7. COLLECTION_MODE - Center or home collection
8. ADDRESS_COLLECTION - If home, where to collect from
9. CONFIRMATION - Confirm all details
10. BOOKING_COMPLETE - Booking saved
"""

import logging
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field, asdict
from enum import Enum
from datetime import datetime, date, timedelta
import json

logger = logging.getLogger(__name__)


class BookingPhase(str, Enum):
    """Booking workflow phases"""
    GREETING = "GREETING"
    PATIENT_LOOKUP = "PATIENT_LOOKUP"
    SERVICE_SELECTION = "SERVICE_SELECTION"
    PATIENT_NAME = "PATIENT_NAME"
    PATIENT_AGE = "PATIENT_AGE"
    PATIENT_GENDER = "PATIENT_GENDER"
    DATE_SELECTION = "DATE_SELECTION"
    SLOT_SELECTION = "SLOT_SELECTION"
    COLLECTION_MODE = "COLLECTION_MODE"
    ADDRESS_COLLECTION = "ADDRESS_COLLECTION"
    CONFIRMATION = "CONFIRMATION"
    BOOKING_COMPLETE = "BOOKING_COMPLETE"


@dataclass
class BookingDetails:
    """Complete booking information"""
    # Call context
    call_id: str
    tenant_id: int
    caller_number: str
    language: str = 'en'  # 'en', 'hi', 'bn'
    
    # Patient information
    patient_id: Optional[int] = None
    is_new_patient: bool = True
    patient_name: Optional[str] = None
    patient_age: Optional[int] = None
    patient_gender: Optional[str] = None  # 'M', 'F', 'O'
    
    # Service information
    selected_service_id: Optional[int] = None
    selected_service_name: Optional[str] = None
    service_code: Optional[str] = None
    
    # Appointment information
    appointment_date: Optional[str] = None  # YYYY-MM-DD
    appointment_time: Optional[str] = None  # HH:MM
    slot_id: Optional[int] = None
    
    # Collection information
    collection_type: Optional[str] = None  # 'center' or 'home'
    collection_address: Optional[str] = None
    collection_pin: Optional[str] = None
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Redis storage"""
        data = asdict(self)
        # Handle datetime serialization
        data['created_at'] = self.created_at.isoformat()
        data['updated_at'] = self.updated_at.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BookingDetails':
        """Create from dictionary (from Redis)"""
        if data.get('created_at'):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if data.get('updated_at'):
            data['updated_at'] = datetime.fromisoformat(data['updated_at'])
        return cls(**data)


class BookingConversationManager:
    """
    Manages the complete booking conversation workflow.
    
    Responsibilities:
    1. Determine next question based on current phase
    2. Generate natural language prompts in English/Hindi
    3. Validate user responses
    4. Extract information from responses
    5. Transition between phases
    6. Maintain booking state
    """
    
    # ========================================================================
    # ENGLISH PROMPTS
    # ========================================================================
    
    ENGLISH_PROMPTS = {
        'SERVICE_SELECTION': {
            'greeting': "Welcome to our diagnostic center! ",
            'question': "Which test or service would you like to book?",
            'help': "You can say tests like CBC, Thyroid, X-Ray, Ultrasound, or Home Sample Collection."
        },
        'PATIENT_NAME': {
            'greeting': "Great! I'll help you book this appointment. ",
            'question': "May I have your full name please?",
            'help': "Please provide your first and last name."
        },
        'PATIENT_AGE': {
            'greeting': "Thank you! ",
            'question': "How old are you?",
            'help': "Please tell me your age in years."
        },
        'PATIENT_GENDER': {
            'greeting': "Got it. ",
            'question': "What is your gender? Please say Male, Female, or Other.",
            'help': "Please specify your gender."
        },
        'DATE_SELECTION': {
            'greeting': "Perfect! ",
            'question': "Which date would you prefer? You can say today, tomorrow, or any specific date.",
            'help': "Please choose a date from the next 30 days."
        },
        'SLOT_SELECTION': {
            'greeting': "Great! ",
            'question': "These slots are available: {slots}. Which would you prefer?",
            'help': "Please choose one of the available time slots."
        },
        'COLLECTION_MODE': {
            'greeting': "Excellent! ",
            'question': "Would you prefer home collection or collection at our center?",
            'help': "Say 'home' for home collection or 'center' for center collection."
        },
        'ADDRESS_COLLECTION': {
            'greeting': "Thank you! ",
            'question': "What is your collection address?",
            'help': "Please provide your complete residential address."
        },
        'CONFIRMATION': {
            'greeting': "Perfect! Let me confirm your booking details:\n",
            'summary': "Service: {service}\nName: {name}\nDate: {date}\nTime: {time}\nCollection: {collection}\n",
            'question': "Is everything correct? Please say yes to confirm.",
            'help': "Say 'yes' to confirm or 'no' to modify."
        }
    }
    
    # ========================================================================
    # HINDI PROMPTS
    # ========================================================================
    
    HINDI_PROMPTS = {
        'SERVICE_SELECTION': {
            'greeting': "हमारे डायग्नोस्टिक सेंटर में आपका स्वागत है! ",
            'question': "आप कौन सी टेस्ट या सर्विस बुक करवाना चाहते हैं?",
            'help': "आप सीबीसी, थायरायड, एक्सरे, अल्ट्रासाउंड, या होम सैंपल कलेक्शन जैसी टेस्ट कह सकते हैं।"
        },
        'PATIENT_NAME': {
            'greeting': "बहुत अच्छा! मैं आपकी अपॉइंटमेंट बुक करने में मदद करती हूँ। ",
            'question': "कृपया बताइए, आपका पूरा नाम क्या है?",
            'help': "कृपया अपना नाम बताइए।"
        },
        'PATIENT_AGE': {
            'greeting': "धन्यवाद! ",
            'question': "आपकी उम्र कितनी है?",
            'help': "कृपया अपनी उम्र बताइए।"
        },
        'PATIENT_GENDER': {
            'greeting': "ठीक है। ",
            'question': "आप पुरुष हैं, महिला हैं, या अन्य? कृपया बताइए।",
            'help': "कृपया अपना लिंग बताइए।"
        },
        'DATE_SELECTION': {
            'greeting': "बहुत अच्छा! ",
            'question': "आप कौन सी तारीख को अपॉइंटमेंट लेना चाहेंगे? आप कल, परसों, या कोई भी तारीख कह सकते हैं।",
            'help': "कृपया कोई तारीख चुनिए।"
        },
        'SLOT_SELECTION': {
            'greeting': "शानदार! ",
            'question': "ये स्लॉट उपलब्ध हैं: {slots}। आप कौन सा समय पसंद करेंगे?",
            'help': "कृपया कोई स्लॉट चुनिए।"
        },
        'COLLECTION_MODE': {
            'greeting': "बहुत अच्छा! ",
            'question': "क्या आप घर से सैंपल कलेक्शन करवाना चाहेंगे या सेंटर से?",
            'help': "घर से के लिए 'घर' कहें या सेंटर से के लिए 'सेंटर' कहें।"
        },
        'ADDRESS_COLLECTION': {
            'greeting': "धन्यवाद! ",
            'question': "आपका एड्रेस क्या है?",
            'help': "कृपया अपना पूरा एड्रेस बताइए।"
        },
        'CONFIRMATION': {
            'greeting': "बहुत अच्छा! आपकी बुकिंग की जानकारी:\n",
            'summary': "सर्विस: {service}\nनाम: {name}\nतारीख: {date}\nसमय: {time}\nकलेक्शन: {collection}\n",
            'question': "क्या सब कुछ ठीक है? कृपया 'हाँ' कहें।",
            'help': "पुष्टि के लिए 'हाँ' कहें या बदलाव के लिए 'नहीं' कहें।"
        }
    }
    
    @staticmethod
    def get_prompts(language: str) -> Dict[str, Dict[str, str]]:
        """Get prompts for language"""
        return BookingConversationManager.HINDI_PROMPTS if language == 'hi' else BookingConversationManager.ENGLISH_PROMPTS
    
    @classmethod
    def get_next_question(
        cls,
        booking_details: BookingDetails,
        language: str = 'en'
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """
        Determine next question based on current booking state.
        
        Returns:
            (question_text, context)
        """
        prompts = cls.get_prompts(language)
        
        # Determine current phase
        current_phase = cls._determine_phase(booking_details)
        
        if current_phase not in prompts:
            logger.error(f"[BookingConv] ❌ Unknown phase: {current_phase}")
            return "I'm sorry, something went wrong. Please try again.", None
        
        phase_prompt = prompts[current_phase]
        
        # Build the question text
        greeting = phase_prompt.get('greeting', '')
        question = phase_prompt.get('question', '')
        
        # For some phases, we need to add dynamic content
        context = {}
        
        if current_phase == 'SLOT_SELECTION' and booking_details.appointment_date:
            # In real implementation, would fetch actual slots from database
            slots_text = "9:00 AM, 10:00 AM, 2:00 PM, 3:00 PM"
            question = question.format(slots=slots_text)
            context['slots'] = slots_text
        
        if current_phase == 'CONFIRMATION':
            # Build summary
            summary = phase_prompt.get('summary', '').format(
                service=booking_details.selected_service_name or 'N/A',
                name=booking_details.patient_name or 'N/A',
                date=booking_details.appointment_date or 'N/A',
                time=booking_details.appointment_time or 'N/A',
                collection=booking_details.collection_type or 'N/A'
            )
            context['summary'] = summary
            question = greeting + summary + '\n' + question
            greeting = ''
        
        full_question = (greeting + question).strip()
        
        logger.info(f"[BookingConv] 📝 Next question for phase {current_phase}:")
        logger.info(f"[BookingConv]    └─ {full_question}")
        
        return full_question, context
    
    @staticmethod
    def _determine_phase(booking_details: BookingDetails) -> str:
        """Determine current phase based on what's been collected"""
        
        # If new patient, need to collect personal details
        if booking_details.is_new_patient:
            if not booking_details.selected_service_id:
                return 'SERVICE_SELECTION'
            if not booking_details.patient_name:
                return 'PATIENT_NAME'
            if not booking_details.patient_age:
                return 'PATIENT_AGE'
            if not booking_details.patient_gender:
                return 'PATIENT_GENDER'
        else:
            # Existing patient, skip to service
            if not booking_details.selected_service_id:
                return 'SERVICE_SELECTION'
        
        # Common fields for both new and existing
        if not booking_details.appointment_date:
            return 'DATE_SELECTION'
        
        if not booking_details.slot_id:
            return 'SLOT_SELECTION'
        
        if not booking_details.collection_type:
            return 'COLLECTION_MODE'
        
        if booking_details.collection_type == 'home' and not booking_details.collection_address:
            return 'ADDRESS_COLLECTION'
        
        if not booking_details.appointment_time:
            # Time should be derived from slot_id, but if not available, ask
            return 'CONFIRMATION'
        
        return 'CONFIRMATION'
    
    @classmethod
    def process_response(
        cls,
        booking_details: BookingDetails,
        user_response: str,
        extracted_entities: Optional[Dict[str, Any]] = None,
        language: str = 'en'
    ) -> Tuple[bool, Optional[str], BookingDetails]:
        """
        Process user response for current booking phase.
        
        Args:
            booking_details: Current booking state
            user_response: Raw user response text
            extracted_entities: Entities extracted by intent router
            language: Language of conversation
        
        Returns:
            (success, error_message, updated_booking_details)
        """
        
        current_phase = cls._determine_phase(booking_details)
        
        logger.info(f"[BookingConv] Processing response for phase: {current_phase}")
        logger.info(f"[BookingConv]    └─ User: {user_response}")
        
        try:
            # Process based on current phase
            if current_phase == 'SERVICE_SELECTION':
                # Extract service name from response
                if extracted_entities and 'service_text' in extracted_entities:
                    service_text = extracted_entities['service_text']
                else:
                    service_text = user_response.strip()
                
                # In real implementation, would match against database
                # For now, just store the text (will be matched in persistence layer)
                booking_details.selected_service_name = service_text
                logger.info(f"[BookingConv] ✓ Service selected: {service_text}")
                return True, None, booking_details
            
            elif current_phase == 'PATIENT_NAME':
                name = extracted_entities.get('name') if extracted_entities else user_response.strip()
                if not name or len(name.strip()) < 2:
                    error_msg = "Please provide a valid name" if language == 'en' else "कृपया सही नाम बताइए"
                    return False, error_msg, booking_details
                
                booking_details.patient_name = name
                logger.info(f"[BookingConv] ✓ Name collected: {name}")
                return True, None, booking_details
            
            elif current_phase == 'PATIENT_AGE':
                if extracted_entities and 'age' in extracted_entities:
                    age = extracted_entities['age']
                else:
                    # Try to extract from response
                    import re
                    match = re.search(r'\d+', user_response)
                    if match:
                        age = int(match.group())
                    else:
                        error_msg = "Please tell me your age in numbers" if language == 'en' else "कृपया उम्र बताइए"
                        return False, error_msg, booking_details
                
                if age < 1 or age > 120:
                    error_msg = "Please provide a valid age" if language == 'en' else "कृपया सही उम्र बताइए"
                    return False, error_msg, booking_details
                
                booking_details.patient_age = age
                logger.info(f"[BookingConv] ✓ Age collected: {age}")
                return True, None, booking_details
            
            elif current_phase == 'PATIENT_GENDER':
                if extracted_entities and 'gender' in extracted_entities:
                    gender = extracted_entities['gender']
                    booking_details.patient_gender = gender
                    logger.info(f"[BookingConv] ✓ Gender collected: {gender}")
                    return True, None, booking_details
                
                error_msg = "Please say Male, Female, or Other" if language == 'en' else "कृपया पुरुष, महिला, या अन्य कहें"
                return False, error_msg, booking_details
            
            elif current_phase == 'DATE_SELECTION':
                if extracted_entities and 'date' in extracted_entities:
                    date_str = extracted_entities['date']
                    booking_details.appointment_date = date_str
                    logger.info(f"[BookingConv] ✓ Date collected: {date_str}")
                    return True, None, booking_details
                
                error_msg = "Please choose a valid date" if language == 'en' else "कृपया सही तारीख चुनिए"
                return False, error_msg, booking_details
            
            elif current_phase == 'COLLECTION_MODE':
                if extracted_entities and 'collection_type' in extracted_entities:
                    collection_type = extracted_entities['collection_type']
                    booking_details.collection_type = collection_type
                    logger.info(f"[BookingConv] ✓ Collection mode: {collection_type}")
                    return True, None, booking_details
                
                error_msg = "Please say home or center" if language == 'en' else "कृपया घर या सेंटर कहें"
                return False, error_msg, booking_details
            
            elif current_phase == 'ADDRESS_COLLECTION':
                address = extracted_entities.get('address') if extracted_entities else user_response.strip()
                if not address or len(address.strip()) < 5:
                    error_msg = "Please provide a complete address" if language == 'en' else "कृपया पूरा एड्रेस बताइए"
                    return False, error_msg, booking_details
                
                booking_details.collection_address = address
                logger.info(f"[BookingConv] ✓ Address collected: {address[:50]}")
                return True, None, booking_details
            
            elif current_phase == 'CONFIRMATION':
                if extracted_entities and 'confirmed' in extracted_entities:
                    if extracted_entities['confirmed']:
                        booking_details.updated_at = datetime.utcnow()
                        logger.info(f"[BookingConv] ✅ Booking confirmed by user")
                        return True, None, booking_details
                    else:
                        error_msg = "Let's start over. Which service would you like?" if language == 'en' else "चलिए फिर से शुरू करते हैं। कौन सी सर्विस?"
                        # Reset booking
                        booking_details = BookingDetails(
                            call_id=booking_details.call_id,
                            tenant_id=booking_details.tenant_id,
                            caller_number=booking_details.caller_number,
                            language=language
                        )
                        return False, error_msg, booking_details
                
                error_msg = "Please say yes to confirm" if language == 'en' else "कृपया हाँ कहें"
                return False, error_msg, booking_details
            
            return True, None, booking_details
        
        except Exception as e:
            logger.error(f"[BookingConv] ❌ Error processing response: {str(e)}")
            error_msg = "Sorry, I didn't understand. Could you please repeat?" if language == 'en' else "माफ कीजिए, मैं समझ नहीं पाई। कृपया दोहराइए।"
            return False, error_msg, booking_details
    
    @classmethod
    def is_booking_complete(cls, booking_details: BookingDetails) -> bool:
        """Check if all required information is collected"""
        
        # Required fields
        required = [
            booking_details.selected_service_name,
            booking_details.patient_name,
            booking_details.patient_age,
            booking_details.patient_gender,
            booking_details.appointment_date,
            booking_details.collection_type,
        ]
        
        # If home collection, also need address
        if booking_details.collection_type == 'home':
            required.append(booking_details.collection_address)
        
        return all(required)


if __name__ == "__main__":
    # Test conversation flow
    print("\n" + "="*80)
    print("BOOKING CONVERSATION WORKFLOW - SIMULATION")
    print("="*80 + "\n")
    
    # Create a new booking
    booking = BookingDetails(
        call_id="1234567890.0",
        tenant_id=1,
        caller_number="+919876543210",
        language="en",
        is_new_patient=True
    )
    
    # Simulate conversation turns
    test_responses = [
        ("I want to book CBC test", "SERVICE_SELECTION"),
        ("Rohit Kumar", "PATIENT_NAME"),
        ("28", "PATIENT_AGE"),
        ("Male", "PATIENT_GENDER"),
        ("Tomorrow", "DATE_SELECTION"),
        ("10:00 AM", "SLOT_SELECTION"),
        ("Home", "COLLECTION_MODE"),
        ("123 Main Street, Apartment 4B, Delhi", "ADDRESS_COLLECTION"),
        ("Yes", "CONFIRMATION"),
    ]
    
    for response, phase in test_responses:
        # Get current question
        question, context = BookingConversationManager.get_next_question(booking, "en")
        print(f"\n📌 Phase: {phase}")
        print(f"Bot: {question}")
        print(f"User: {response}")
        
        # Process response
        success, error, booking = BookingConversationManager.process_response(
            booking, response, language="en"
        )
        
        if success:
            print(f"✓ Response processed")
        else:
            print(f"✗ Error: {error}")
    
    print(f"\n✅ Booking complete: {BookingConversationManager.is_booking_complete(booking)}")
    print(f"\nFinal booking details:")
    for key, value in asdict(booking).items():
        if key not in ['created_at', 'updated_at']:
            print(f"  {key}: {value}")
