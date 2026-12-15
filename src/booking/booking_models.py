"""
Data models and dataclasses for booking workflow

Defines all data structures used throughout the booking system.
"""

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime, date, time
import json


class BookingPhase(str, Enum):
    """Booking conversation phases"""
    GREETING = "greeting"                        # Initial greeting
    SERVICE_SELECTION = "service_selection"      # User provides service
    PATIENT_IDENTIFICATION = "patient_identification"  # Check if existing patient
    PATIENT_DEMOGRAPHICS = "patient_demographics"      # Collect name, age, gender
    COLLECTION_MODE = "collection_mode"          # At center or home?
    COLLECTION_ADDRESS = "collection_address"    # Home address details
    DATE_SELECTION = "date_selection"            # Which date?
    SLOT_SELECTION = "slot_selection"            # Which time?
    REVIEW_AND_CONFIRM = "review_and_confirm"    # Confirm all details
    BOOKING_COMPLETE = "booking_complete"        # Booking saved
    BOOKING_FAILED = "booking_failed"            # Error occurred


class BookingField(str, Enum):
    """Individual fields to collect in booking"""
    SERVICE = "service"                 # Test/package name
    PATIENT_NAME = "patient_name"       # Patient's name
    PATIENT_AGE = "patient_age"         # Patient's age
    PATIENT_GENDER = "patient_gender"   # Patient's gender (M/F/O)
    PATIENT_EMAIL = "patient_email"     # Patient's email (optional)
    COLLECTION_MODE = "collection_mode" # 'center' or 'home'
    COLLECTION_ADDRESS = "collection_address"  # Full address for home
    COLLECTION_PIN = "collection_pin"   # PIN code for home delivery
    BOOKING_DATE = "booking_date"       # Date of booking (YYYY-MM-DD)
    BOOKING_TIME = "booking_time"       # Time slot (HH:MM)
    SLOT_ID = "slot_id"                 # Selected slot ID


@dataclass
class FieldExtractionResult:
    """Result of field extraction from caller text"""
    field: Optional[BookingField]       # Which field was extracted
    value: Optional[Any]                # Extracted value
    confidence: float                   # Confidence score (0-1)
    validation_error: Optional[str]     # If validation failed
    raw_text: str = ""                  # Original caller text
    
    def is_valid(self) -> bool:
        """Check if extraction succeeded with valid value"""
        return self.field is not None and self.value is not None and self.validation_error is None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict for Redis storage"""
        return {
            "field": self.field.value if self.field else None,
            "value": self.value,
            "confidence": self.confidence,
            "validation_error": self.validation_error,
            "raw_text": self.raw_text,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "FieldExtractionResult":
        """Create from dict (from Redis)"""
        field = BookingField(data["field"]) if data.get("field") else None
        return cls(
            field=field,
            value=data.get("value"),
            confidence=data.get("confidence", 0.0),
            validation_error=data.get("validation_error"),
            raw_text=data.get("raw_text", ""),
        )


@dataclass
class PatientInfo:
    """Patient information"""
    id: Optional[int] = None            # Database ID
    phone: str = ""                     # Phone number (from caller)
    name: Optional[str] = None          # Patient name
    age: Optional[int] = None           # Age
    gender: Optional[str] = None        # 'M', 'F', 'O'
    email: Optional[str] = None         # Email (optional)
    address: Optional[str] = None       # Residential address
    pin_code: Optional[str] = None      # PIN code
    city: Optional[str] = None          # City
    is_existing: bool = False           # True if found in database
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PatientInfo":
        """Create from dict"""
        return cls(**data)
    
    def is_complete(self) -> bool:
        """Check if basic patient info is complete"""
        return self.name is not None and self.age is not None and self.gender is not None


@dataclass
class SlotInfo:
    """Available slot information"""
    id: int                             # Slot ID from database
    date: date                          # Slot date
    time: time                          # Slot time
    collection_type: str = "center"     # 'center' or 'home'
    available_count: int = 0            # Available slots
    booked_count: int = 0               # Already booked
    
    @property
    def is_available(self) -> bool:
        """Check if slot has availability"""
        return self.booked_count < self.available_count
    
    @property
    def datetime_str(self) -> str:
        """Return formatted datetime string"""
        dt = datetime.combine(self.date, self.time)
        return dt.strftime("%Y-%m-%d %H:%M")
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict"""
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "time": self.time.isoformat(),
            "collection_type": self.collection_type,
            "available_count": self.available_count,
            "booked_count": self.booked_count,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SlotInfo":
        """Create from dict"""
        return cls(
            id=data["id"],
            date=date.fromisoformat(data["date"]),
            time=time.fromisoformat(data["time"]),
            collection_type=data.get("collection_type", "center"),
            available_count=data.get("available_count", 0),
            booked_count=data.get("booked_count", 0),
        )


@dataclass
class BookingState:
    """Current state of a booking session"""
    call_id: str                        # Unique call identifier
    tenant_id: int                      # Tenant/organization ID
    patient_phone: str                  # Caller's phone
    language: str = "en"                # Conversation language
    phase: BookingPhase = BookingPhase.GREETING  # Current phase
    
    # Collected fields
    service_name: Optional[str] = None  # Test/package name
    service_id: Optional[int] = None    # Test ID or Package ID
    service_type: Optional[str] = None  # 'test' or 'package'
    
    patient: PatientInfo = field(default_factory=PatientInfo)  # Patient details
    
    collection_mode: Optional[str] = None  # 'center' or 'home'
    collection_address: Optional[str] = None
    collection_pin: Optional[str] = None
    
    booking_date: Optional[date] = None     # Selected date
    selected_slot: Optional[SlotInfo] = None  # Selected slot
    
    # Metadata
    total_amount: Optional[float] = None
    turn_count: int = 0                 # Conversation turns
    created_at: datetime = field(default_factory=datetime.now)
    last_updated: datetime = field(default_factory=datetime.now)
    
    # Tracking
    extracted_fields: Dict[BookingField, Any] = field(default_factory=dict)
    validation_errors: Dict[BookingField, str] = field(default_factory=dict)
    
    def get_next_field_to_collect(self) -> Optional[BookingField]:
        """Determine next field to collect based on current state"""
        # For existing patients, skip demographics if already known
        if self.patient.is_existing and self.patient.is_complete():
            fields_to_collect = [
                BookingField.SERVICE,
                BookingField.COLLECTION_MODE,
                BookingField.BOOKING_DATE,
                BookingField.BOOKING_TIME,
            ]
        else:
            # New patient: collect all fields
            fields_to_collect = [
                BookingField.SERVICE,
                BookingField.PATIENT_NAME,
                BookingField.PATIENT_AGE,
                BookingField.PATIENT_GENDER,
                BookingField.COLLECTION_MODE,
                BookingField.BOOKING_DATE,
                BookingField.BOOKING_TIME,
            ]
        
        # If home collection, also need address
        if self.collection_mode == "home":
            if BookingField.COLLECTION_ADDRESS not in self.extracted_fields:
                return BookingField.COLLECTION_ADDRESS
            if BookingField.COLLECTION_PIN not in self.extracted_fields:
                return BookingField.COLLECTION_PIN
        
        # Return first field that hasn't been collected
        for field in fields_to_collect:
            if field not in self.extracted_fields:
                return field
        
        return None
    
    def is_complete(self) -> bool:
        """Check if all required fields are collected"""
        required = [
            BookingField.SERVICE,
            BookingField.BOOKING_DATE,
            BookingField.BOOKING_TIME,
        ]
        
        # For new patients, also need demographics
        if not self.patient.is_existing:
            required.extend([
                BookingField.PATIENT_NAME,
                BookingField.PATIENT_AGE,
                BookingField.PATIENT_GENDER,
            ])
        
        # For home collection, need address
        if self.collection_mode == "home":
            required.extend([
                BookingField.COLLECTION_ADDRESS,
                BookingField.COLLECTION_PIN,
            ])
        
        return all(field in self.extracted_fields for field in required)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dict for Redis storage"""
        return {
            "call_id": self.call_id,
            "tenant_id": self.tenant_id,
            "patient_phone": self.patient_phone,
            "language": self.language,
            "phase": self.phase.value,
            "service_name": self.service_name,
            "service_id": self.service_id,
            "service_type": self.service_type,
            "patient": self.patient.to_dict(),
            "collection_mode": self.collection_mode,
            "collection_address": self.collection_address,
            "collection_pin": self.collection_pin,
            "booking_date": self.booking_date.isoformat() if self.booking_date else None,
            "selected_slot": self.selected_slot.to_dict() if self.selected_slot else None,
            "total_amount": float(self.total_amount) if self.total_amount else None,
            "turn_count": self.turn_count,
            "created_at": self.created_at.isoformat(),
            "last_updated": self.last_updated.isoformat(),
            "extracted_fields": {k.value: v for k, v in self.extracted_fields.items()},
            "validation_errors": {k.value: v for k, v in self.validation_errors.items()},
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BookingState":
        """Create from dict (from Redis)"""
        patient_data = data.get("patient", {})
        patient = PatientInfo.from_dict(patient_data)
        
        slot_data = data.get("selected_slot")
        selected_slot = SlotInfo.from_dict(slot_data) if slot_data else None
        
        booking_date = None
        if data.get("booking_date"):
            booking_date = date.fromisoformat(data["booking_date"])
        
        extracted_fields = {}
        for field_name, value in data.get("extracted_fields", {}).items():
            if value is not None:
                extracted_fields[BookingField(field_name)] = value
        
        validation_errors = {}
        for field_name, error in data.get("validation_errors", {}).items():
            validation_errors[BookingField(field_name)] = error
        
        return cls(
            call_id=data["call_id"],
            tenant_id=data["tenant_id"],
            patient_phone=data["patient_phone"],
            language=data.get("language", "en"),
            phase=BookingPhase(data.get("phase", BookingPhase.GREETING.value)),
            service_name=data.get("service_name"),
            service_id=data.get("service_id"),
            service_type=data.get("service_type"),
            patient=patient,
            collection_mode=data.get("collection_mode"),
            collection_address=data.get("collection_address"),
            collection_pin=data.get("collection_pin"),
            booking_date=booking_date,
            selected_slot=selected_slot,
            total_amount=data.get("total_amount"),
            turn_count=data.get("turn_count", 0),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else datetime.now(),
            last_updated=datetime.fromisoformat(data["last_updated"]) if data.get("last_updated") else datetime.now(),
            extracted_fields=extracted_fields,
            validation_errors=validation_errors,
        )


@dataclass
class BookingSession:
    """Complete booking session with state and metadata"""
    booking_state: BookingState
    session_id: str                     # Redis session key
    last_activity: datetime = field(default_factory=datetime.now)
    
    def to_json(self) -> str:
        """Serialize to JSON"""
        return json.dumps(self.booking_state.to_dict())
    
    @classmethod
    def from_json(cls, json_str: str, session_id: str) -> "BookingSession":
        """Deserialize from JSON"""
        data = json.loads(json_str)
        booking_state = BookingState.from_dict(data)
        return cls(booking_state=booking_state, session_id=session_id)
