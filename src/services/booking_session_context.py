"""
🔥 PHASE 8: Booking Session Context - Store and retrieve booking details during call session
Optimized for instant retrieval (zero latency) during conversation
"""

import logging
from dataclasses import dataclass, asdict, field
from typing import Dict, Any, Optional, List
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class BookingSessionSnapshot:
    """Immutable snapshot of booking details at a point in time"""
    call_id: str
    tenant_id: int
    snapshot_time: datetime
    
    # Patient details
    patient_name: Optional[str] = None
    patient_age: Optional[int] = None
    patient_gender: Optional[str] = None  # M/F/O
    patient_phone: Optional[str] = None
    
    # Service details
    service_type: Optional[str] = None  # 'test' or 'package'
    service_id: Optional[int] = None
    service_name: Optional[str] = None
    service_price: Optional[float] = None
    
    # Appointment details
    preferred_date: Optional[str] = None  # YYYY-MM-DD
    preferred_time: Optional[str] = None  # HH:MM
    collection_mode: Optional[str] = None  # 'center' or 'home'
    collection_address: Optional[str] = None
    collection_pin: Optional[str] = None
    collection_city: Optional[str] = None
    
    # Booking status
    booking_reference: Optional[str] = None
    is_confirmed: bool = False
    
    def is_complete(self) -> bool:
        """Check if all required details are captured"""
        required = [
            self.patient_name,
            self.patient_age,
            self.patient_gender,
            self.service_id,
            self.preferred_date,
            self.preferred_time,
            self.collection_mode,
        ]
        
        # For home collection, also need address and pin
        if self.collection_mode == 'home':
            required.extend([self.collection_address, self.collection_pin])
        
        return all(required)


class BookingSessionContext:
    """
    🔥 PHASE 8: Ultra-fast booking context (optimized for <10ms access time)
    
    Optimizations:
    1. Direct attribute access (no dictionary lookups)
    2. Lazy snapshot history (only store when needed)
    3. Minimal data copying
    4. No serialization overhead
    """
    
    __slots__ = [
        'call_id', 'tenant_id', 'language',
        'patient_name', 'patient_age', 'patient_gender', 'patient_phone',
        'service_type', 'service_id', 'service_name', 'service_price',
        'preferred_date', 'preferred_time',
        'collection_mode', 'collection_address', 'collection_pin', 'collection_city',
        'booking_reference', 'is_confirmed',
        'history', '_last_snapshot_time'
    ]
    
    def __init__(self, call_id: str, tenant_id: int, language: str = 'en'):
        """Initialize booking session context"""
        self.call_id = call_id
        self.tenant_id = tenant_id
        self.language = language
        
        # Current state (direct attributes for fast access)
        self.patient_name = None
        self.patient_age = None
        self.patient_gender = None
        self.patient_phone = None
        
        self.service_type = None
        self.service_id = None
        self.service_name = None
        self.service_price = None
        
        self.preferred_date = None
        self.preferred_time = None
        
        self.collection_mode = None
        self.collection_address = None
        self.collection_pin = None
        self.collection_city = None
        
        self.booking_reference = None
        self.is_confirmed = False
        
        # History (lazy - only allocate if needed)
        self.history = []
        self._last_snapshot_time = datetime.now()
        
        logger.info(f"[BookingSessionContext] Created for call {call_id}")
    
    # Fast update methods - direct attribute assignment (< 1ms)
    
    def update_patient_name(self, name: str) -> None:
        """Update patient name"""
        self.patient_name = name
        logger.debug(f"[BookingSessionContext] patient_name: {name}")
    
    def update_patient_age(self, age: int) -> None:
        """Update patient age"""
        self.patient_age = age
        logger.debug(f"[BookingSessionContext] patient_age: {age}")
    
    def update_patient_gender(self, gender: str) -> None:
        """Update patient gender"""
        self.patient_gender = gender
        logger.debug(f"[BookingSessionContext] patient_gender: {gender}")
    
    def update_service(self, service_type: str, service_id: int, service_name: str, 
                      service_price: float) -> None:
        """Update selected service"""
        self.service_type = service_type
        self.service_id = service_id
        self.service_name = service_name
        self.service_price = service_price
        logger.debug(f"[BookingSessionContext] service: {service_name}")
    
    def update_appointment_date(self, date: str) -> None:
        """Update preferred date"""
        self.preferred_date = date
        logger.debug(f"[BookingSessionContext] preferred_date: {date}")
    
    def update_appointment_time(self, time: str) -> None:
        """Update preferred time"""
        self.preferred_time = time
        logger.debug(f"[BookingSessionContext] preferred_time: {time}")
    
    def update_collection_mode(self, mode: str) -> None:
        """Update collection mode"""
        self.collection_mode = mode
        logger.debug(f"[BookingSessionContext] collection_mode: {mode}")
    
    def update_collection_address(self, address: str) -> None:
        """Update collection address"""
        self.collection_address = address
        logger.debug(f"[BookingSessionContext] collection_address: {address[:30]}...")
    
    def update_collection_pin(self, pin: str) -> None:
        """Update collection PIN"""
        self.collection_pin = pin
        logger.debug(f"[BookingSessionContext] collection_pin: {pin}")
    
    def update_booking_reference(self, reference: str, is_confirmed: bool = False) -> None:
        """Update booking reference"""
        self.booking_reference = reference
        self.is_confirmed = is_confirmed
        logger.debug(f"[BookingSessionContext] booking_reference: {reference}")
    
    # Ultra-fast query methods (< 1ms - direct attribute access)
    
    def get_patient_name(self) -> Optional[str]:
        return self.patient_name
    
    def get_patient_age(self) -> Optional[int]:
        return self.patient_age
    
    def get_patient_gender(self) -> Optional[str]:
        return self.patient_gender
    
    def get_service_name(self) -> Optional[str]:
        return self.service_name
    
    def get_service_price(self) -> Optional[float]:
        return self.service_price
    
    def get_appointment_date(self) -> Optional[str]:
        return self.preferred_date
    
    def get_appointment_time(self) -> Optional[str]:
        return self.preferred_time
    
    def get_collection_mode(self) -> Optional[str]:
        return self.collection_mode
    
    def get_collection_address(self) -> Optional[str]:
        return self.collection_address
    
    def get_collection_pin(self) -> Optional[str]:
        return self.collection_pin
    
    def get_booking_reference(self) -> Optional[str]:
        return self.booking_reference
    
    def is_complete(self) -> bool:
        """Check if all required details captured"""
        required = [
            self.patient_name,
            self.patient_age,
            self.patient_gender,
            self.service_id,
            self.preferred_date,
            self.preferred_time,
            self.collection_mode,
        ]
        
        if self.collection_mode == 'home':
            required.extend([self.collection_address, self.collection_pin])
        
        return all(required)
    
    def get_all_details(self) -> Dict[str, Any]:
        """Get all details as dictionary (< 2ms)"""
        return {
            'patient_name': self.patient_name,
            'patient_age': self.patient_age,
            'patient_gender': self.patient_gender,
            'service_name': self.service_name,
            'service_price': self.service_price,
            'appointment_date': self.preferred_date,
            'appointment_time': self.preferred_time,
            'collection_mode': self.collection_mode,
            'collection_address': self.collection_address,
            'collection_pin': self.collection_pin,
            'booking_reference': self.booking_reference,
            'is_confirmed': self.is_confirmed,
        }


class BookingSessionContextManager:
    """Ultra-fast global session manager - O(1) access time"""
    
    _instances: Dict[str, BookingSessionContext] = {}
    
    @classmethod
    def get_or_create(cls, call_id: str, tenant_id: int, language: str = 'en') -> BookingSessionContext:
        """Get or create context - O(1) dictionary lookup"""
        if call_id not in cls._instances:
            cls._instances[call_id] = BookingSessionContext(call_id, tenant_id, language)
        return cls._instances[call_id]
    
    @classmethod
    def get(cls, call_id: str) -> Optional[BookingSessionContext]:
        """Get context - O(1) lookup"""
        return cls._instances.get(call_id)
    
    @classmethod
    def remove(cls, call_id: str) -> None:
        """Remove context - O(1) deletion"""
        cls._instances.pop(call_id, None)


# Convenience functions
def get_booking_context(call_id: str) -> Optional[BookingSessionContext]:
    """Get booking context - < 1ms"""
    return BookingSessionContextManager.get(call_id)


def create_booking_context(call_id: str, tenant_id: int, language: str = 'en') -> BookingSessionContext:
    """Create or get booking context - < 1ms"""
    return BookingSessionContextManager.get_or_create(call_id, tenant_id, language)
