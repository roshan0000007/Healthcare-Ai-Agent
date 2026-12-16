"""
Booking State Manager
Manages conversation state machine for appointment/test booking
Tracks collected details one-by-one, determines next question without repetition
Persists state in Redis/session for multi-turn conversations
"""

import logging
import json
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class BookingPhase(Enum):
    """Booking workflow phases"""
    GREETING = "greeting"
    PATIENT_LOOKUP = "patient_lookup"
    PATIENT_DETAILS = "patient_details"  # For new patients
    SERVICE_SELECTION = "service_selection"
    DATE_SELECTION = "date_selection"
    TIME_SELECTION = "time_selection"
    COLLECTION_MODE = "collection_mode"
    ADDRESS_COLLECTION = "address_collection"  # If home collection
    CONFIRMATION = "confirmation"
    BOOKING_COMPLETE = "booking_complete"


@dataclass
class CollectedDetail:
    """Represents a collected detail"""
    field_name: str
    value: Any
    timestamp: datetime = field(default_factory=datetime.now)
    turn_number: int = 0
    language: str = "en"
    confidence: float = 1.0  # 0-1 confidence in extraction
    

@dataclass
class BookingState:
    """Represents the current booking state machine state"""
    
    # Call metadata
    call_id: str
    tenant_id: int
    caller_number: str  # E164 format phone number
    language: str = "en"
    
    # Booking workflow state
    phase: BookingPhase = BookingPhase.GREETING
    turn_number: int = 0
    
    # Patient information (collect one by one)
    patient_id: Optional[int] = None  # Existing or created
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None  # May be same as caller_number
    patient_age: Optional[int] = None
    patient_gender: Optional[str] = None  # M/F/O
    patient_email: Optional[str] = None
    is_new_patient: bool = False
    
    # Service selection (match to test_id or package_id)
    selected_service_type: Optional[str] = None  # 'test' or 'package'
    selected_service_id: Optional[int] = None  # test_id or package_id
    selected_service_name: Optional[str] = None
    selected_service_price: Optional[float] = None
    
    # Booking details
    preferred_date: Optional[str] = None  # YYYY-MM-DD format
    preferred_time: Optional[str] = None  # HH:MM format
    slot_id: Optional[int] = None
    available_slots: List[Dict[str, Any]] = field(default_factory=list)  # 🔥 PHASE 4: Available slots for selected date
    collection_mode: Optional[str] = None  # 'center' or 'home'
    collection_address: Optional[str] = None
    collection_pin: Optional[str] = None
    collection_city: Optional[str] = None
    
    # Booking reference
    booking_ref: Optional[str] = None
    
    # Collected details history (for reference)
    collected_details: Dict[str, CollectedDetail] = field(default_factory=dict)
    
    # Errors/clarifications needed
    missing_fields: List[str] = field(default_factory=list)
    validation_errors: List[str] = field(default_factory=list)
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.now)
    last_updated: datetime = field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Redis storage"""
        data = asdict(self)
        # Convert enums to strings
        data['phase'] = self.phase.value
        # Convert collected_details to serializable format
        data['collected_details'] = {
            k: {
                'field_name': v.field_name,
                'value': v.value,
                'timestamp': v.timestamp.isoformat(),
                'turn_number': v.turn_number,
                'language': v.language,
                'confidence': v.confidence,
            }
            for k, v in self.collected_details.items()
        }
        # Convert datetimes to ISO format
        data['created_at'] = self.created_at.isoformat()
        data['last_updated'] = self.last_updated.isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BookingState':
        """Create from dictionary (from Redis)"""
        # Convert phase string back to enum
        if isinstance(data.get('phase'), str):
            data['phase'] = BookingPhase(data['phase'])
        
        # Convert collected_details back to CollectedDetail objects
        if 'collected_details' in data:
            details = {}
            for k, v in data['collected_details'].items():
                details[k] = CollectedDetail(
                    field_name=v['field_name'],
                    value=v['value'],
                    timestamp=datetime.fromisoformat(v['timestamp']),
                    turn_number=v['turn_number'],
                    language=v['language'],
                    confidence=v['confidence'],
                )
            data['collected_details'] = details
        
        # Convert ISO datetimes back
        if isinstance(data.get('created_at'), str):
            data['created_at'] = datetime.fromisoformat(data['created_at'])
        if isinstance(data.get('last_updated'), str):
            data['last_updated'] = datetime.fromisoformat(data['last_updated'])
        
        return cls(**data)


class BookingStateManager:
    """
    Manages booking state machine for a single call
    
    Key responsibilities:
    1. Track which details have been collected
    2. Determine next detail to collect (one per turn)
    3. Store responses with confidence scores
    4. Validate and persist state to Redis
    5. Generate prompts for next turn
    """
    
    # 🔥 PHASE 12 FIX: Reordered to ask SERVICE first, then patient details
    # This ensures "which test?" comes before "what's your name?"
    FIELD_ORDER = [
        'selected_service',   # 1st: "Which test/package?" (BOOKING INTENT)
        'patient_name',       # 2nd: "What's the patient's name?" (only if new patient)
        'patient_age',        # 3rd: "What's their age?"
        'patient_gender',     # 4th: "Male, female, or other?"
        'preferred_date',     # 5th: "What date?"
        'preferred_time',     # 6th: "What time?"
        'collection_mode',    # 7th: "Home or center?"
        'collection_address', # 8th: "What's your address?" (if home)
        'collection_pin',     # 9th: "PIN code?"
    ]
    
    # Multilingual prompts for each field
    FIELD_PROMPTS = {
        'patient_name': {
            'en': "May I have the patient's name, please?",
            'hi': "कृपया रोगी का नाम बताएं।",
            'bn': "দয়া করে রোগীর নাম বলুন।",
        },
        'patient_age': {
            'en': "What is the patient's age?",
            'hi': "रोगी की आयु क्या है?",
            'bn': "রোগীর বয়স কত?",
        },
        'patient_gender': {
            'en': "Is the patient male, female, or other?",
            'hi': "क्या रोगी पुरुष, महिला या अन्य है?",
            'bn': "রোগী পুরুষ, মহিলা বা অন্য?",
        },
        'selected_service': {
            'en': "Which test or health package would you like to book?",
            'hi': "आप कौन सा टेस्ट या स्वास्थ्य पैकेज बुक करना चाहते हैं?",
            'bn': "আপনি কোন পরীক্ষা বা স্বাস্थ্য প্যাকেজ বুক করতে চান?",
        },
        'preferred_date': {
            'en': "What date would you prefer? For example, today, tomorrow, or a specific date?",
            'hi': "आप कौन सी तारीख पसंद करेंगे?",
            'bn': "আপনি কোন তারিখ পছন্দ করেন?",
        },
        'preferred_time': {
            'en': "What time would you prefer?",
            'hi': "आप कौन सा समय पसंद करेंगे?",
            'bn': "আপনি কোন সময় পছন্দ করেন?",
        },
        'collection_mode': {
            'en': "Would you prefer home collection or visiting our center?",
            'hi': "क्या आप घर पर संग्रह या हमारे केंद्र पर जाना पसंद करेंगे?",
            'bn': "আপনি বাড়িতে সংগ্রহ বা আমাদের কেন্দ্রে যেতে পছন্দ করেন?",
        },
        'collection_address': {
            'en': "Please provide your collection address.",
            'hi': "कृपया अपना संग्रह पता प्रदान करें।",
            'bn': "দয়া করে আপনার সংগ্রহ ঠিকানা প্রদান করুন।",
        },
        'collection_pin': {
            'en': "What is your PIN code?",
            'hi': "आपका पिन कोड क्या है?",
            'bn': "আপনার পিন কোড কী?",
        },
    }
    
    def __init__(self, booking_state: BookingState):
        """Initialize with booking state"""
        self.state = booking_state
        logger.info(f"[BookingStateManager] Initialized for call {booking_state.call_id}")
    
    def collect_response(self, field_name: str, value: Any, turn_number: int, 
                         confidence: float = 1.0) -> bool:
        """
        Record a collected response for a field
        
        Args:
            field_name: Which field this answers (e.g., 'patient_name')
            value: The extracted value
            turn_number: Which turn this was collected in
            confidence: Confidence score (0-1)
        
        Returns:
            True if recorded successfully
        """
        try:
            # Store collected detail
            self.state.collected_details[field_name] = CollectedDetail(
                field_name=field_name,
                value=value,
                turn_number=turn_number,
                language=self.state.language,
                confidence=confidence,
            )
            
            # Update state field based on field_name
            if field_name == 'patient_name':
                self.state.patient_name = value
            elif field_name == 'patient_age':
                self.state.patient_age = int(value) if isinstance(value, str) else value
            elif field_name == 'patient_gender':
                self.state.patient_gender = value  # M/F/O
            elif field_name == 'selected_service':
                # Value should be {'type': 'test'|'package', 'id': <id>, 'name': <name>, 'price': <price>}
                if isinstance(value, dict):
                    self.state.selected_service_type = value.get('type')
                    self.state.selected_service_id = value.get('id')
                    self.state.selected_service_name = value.get('name')
                    self.state.selected_service_price = value.get('price')
            elif field_name == 'preferred_date':
                self.state.preferred_date = value  # Should be YYYY-MM-DD
            elif field_name == 'preferred_time':
                self.state.preferred_time = value  # Should be HH:MM
            elif field_name == 'collection_mode':
                self.state.collection_mode = value  # 'center' or 'home'
            elif field_name == 'collection_address':
                self.state.collection_address = value
            elif field_name == 'collection_pin':
                self.state.collection_pin = value
            
            self.state.last_updated = datetime.now()
            self.state.turn_number = turn_number
            
            logger.info(f"[BookingStateManager] Recorded {field_name}={value} (confidence: {confidence:.2f})")
            return True
        
        except Exception as e:
            logger.error(f"[BookingStateManager] Error recording response: {e}")
            return False
    
    def get_next_field_to_collect(self) -> Optional[str]:
        """
        Determine which field to collect next
        
        🔥 PHASE 3 FIX: CORRECT ORDER IS: service → name → age → gender → date → time → collection_mode
        
        Returns:
            Field name to collect, or None if all done
        """
        # 🔥 PHASE 3 FIX: SERVICE SELECTION ALWAYS FIRST (before any patient details)
        if not self.state.selected_service_id:
            return 'selected_service'
        
        # After service selected, then collect patient details if new patient
        # Order: name → age → gender
        if self.state.is_new_patient:
            if not self.state.patient_name:
                return 'patient_name'
            
            if self.state.patient_age is None:
                return 'patient_age'
            
            if not self.state.patient_gender:
                return 'patient_gender'
        
        # For existing patients, we have their details - proceed to date/time
        
        # Date and time
        if not self.state.preferred_date:
            return 'preferred_date'
        
        if not self.state.preferred_time:
            return 'preferred_time'
        
        # Collection mode
        if not self.state.collection_mode:
            return 'collection_mode'
        
        # Address if home collection
        if self.state.collection_mode == 'home':
            if not self.state.collection_address:
                return 'collection_address'
            if not self.state.collection_pin:
                return 'collection_pin'
        
        # All fields collected
        return None
    
    def get_next_question(self) -> Optional[Dict[str, str]]:
        """
        Get the prompt for the next field to collect
        
        🔥 PHASE 12 FIX: Add service suggestions when asking for service selection
        
        Returns:
            Dict with 'field', 'prompt', and optional 'suggestions', or None if all done
        """
        field = self.get_next_field_to_collect()
        if not field:
            return None
        
        prompt = self.FIELD_PROMPTS.get(field, {}).get(
            self.state.language, 
            self.FIELD_PROMPTS[field].get('en')
        )
        
        result = {
            'field': field,
            'prompt': prompt,
            'language': self.state.language,
        }
        
        # 🔥 PHASE 7 FIX: Wrap database queries with Flask app context
        if field == 'selected_service':
            # Get list of popular services to suggest
            from ..app import app
            
            with app.app_context():
                try:
                    from ..models import db, Test, Package
                    
                    # Get top 5 popular tests
                    popular_tests = db.session.query(Test).filter_by(
                        tenant_id=self.state.tenant_id,
                        is_active=True
                    ).limit(5).all()
                    
                    suggestions = []
                    for test in popular_tests:
                        suggestions.append({
                            'type': 'test',
                            'name': test.name,
                            'price': test.price
                        })
                    
                    # Get top 3 popular packages
                    popular_packages = db.session.query(Package).filter_by(
                        tenant_id=self.state.tenant_id,
                        is_active=True
                    ).limit(3).all()
                    
                    for pkg in popular_packages:
                        suggestions.append({
                            'type': 'package',
                            'name': pkg.name,
                            'price': pkg.price
                        })
                    
                    if suggestions:
                        result['suggestions'] = suggestions
                        # Add suggestion text to prompt
                        service_names = [s['name'] for s in suggestions[:3]]
                        if self.state.language == 'en':
                            result['prompt_with_suggestions'] = f"{prompt} Popular options: {', '.join(service_names)}, and more."
                        elif self.state.language == 'hi':
                            result['prompt_with_suggestions'] = f"{prompt} लोकप्रिय विकल्प: {', '.join(service_names)} और अधिक।"
                        else:
                            result['prompt_with_suggestions'] = prompt
                    
                except Exception as e:
                    logger.warning(f"[BookingStateManager] Could not load service suggestions: {e}")
        
        return result
    
    def advance_phase(self, new_phase: BookingPhase) -> None:
        """Move to next phase in booking workflow"""
        old_phase = self.state.phase
        self.state.phase = new_phase
        self.state.last_updated = datetime.now()
        logger.info(f"[BookingStateManager] Phase transition: {old_phase.value} → {new_phase.value}")
    
    def mark_complete(self) -> bool:
        """
        Mark booking as ready for confirmation
        
        Returns:
            True if all required fields collected
        """
        # Validate all required fields
        required_fields = [
            'patient_name',
            'selected_service_id',
            'preferred_date',
            'preferred_time',
            'collection_mode',
        ]
        
        # For home collection, also need address and pin
        if self.state.collection_mode == 'home':
            required_fields.extend(['collection_address', 'collection_pin'])
        
        # Check all required
        missing = []
        for field in required_fields:
            value = getattr(self.state, field, None)
            if not value and value != 0:
                missing.append(field)
        
        if missing:
            self.state.missing_fields = missing
            logger.warning(f"[BookingStateManager] Missing fields: {missing}")
            return False
        
        self.state.phase = BookingPhase.CONFIRMATION
        self.state.last_updated = datetime.now()
        logger.info(f"[BookingStateManager] Booking ready for confirmation")
        return True
    
    def to_dict(self) -> Dict[str, Any]:
        """Export state to dictionary"""
        return self.state.to_dict()
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BookingStateManager':
        """Create from dictionary"""
        state = BookingState.from_dict(data)
        return cls(state)
    
    def get_summary(self) -> Dict[str, Any]:
        """Get human-readable summary of booking state"""
        return {
            'call_id': self.state.call_id,
            'phase': self.state.phase.value,
            'patient_name': self.state.patient_name,
            'patient_age': self.state.patient_age,
            'service': self.state.selected_service_name,
            'date': self.state.preferred_date,
            'time': self.state.preferred_time,
            'collection': self.state.collection_mode,
            'missing_fields': self.state.missing_fields,
            'turn_number': self.state.turn_number,
        }
