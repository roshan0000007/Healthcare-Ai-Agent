"""
Database Utility Functions
Provides helper functions for database operations
"""

import os
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

def generate_booking_reference(tenant_id: int) -> str:
    """
    Generate unique booking reference
    Format: BK{YYYYMMDDHHMMSS}{TENANT_ID}
    """
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    return f"BK{timestamp}{tenant_id}"

def generate_call_id() -> str:
    """
    Generate unique call ID
    Format: CALL_{TIMESTAMP}_{RANDOM}
    """
    import uuid
    timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
    random_id = str(uuid.uuid4())[:8]
    return f"CALL_{timestamp}_{random_id}"

def validate_phone_number(phone: str) -> bool:
    """Validate Indian phone number format"""
    if not phone or not isinstance(phone, str):
        return False
    # Remove +, +91, 91 prefix (in that order to avoid removing 91 from number)
    phone = phone.replace('+', '').replace('-', '').replace(' ', '')
    if phone.startswith('91'):
        phone = phone[2:]  # Remove leading 91
    return len(phone) == 10 and phone.isdigit()

def validate_pin_code(pin: str) -> bool:
    """Validate Indian PIN code format"""
    pin = pin.replace(' ', '')
    return len(pin) == 6 and pin.isdigit()

def format_phone_number(phone: str) -> str:
    """Format phone number to standard format"""
    if not phone or not isinstance(phone, str):
        return "+919999999999"  # Placeholder if phone is None/invalid
    # Remove +, +91, 91 prefix and other characters (in proper order)
    phone = phone.replace('+', '').replace('-', '').replace(' ', '')
    if phone.startswith('91'):
        phone = phone[2:]  # Remove leading 91
    # Ensure we have 10 digits
    if len(phone) >= 10 and phone[-10:].isdigit():
        return f"+91{phone[-10:]}"
    return "+919999999999"  # Fallback if phone is invalid

def get_slot_dates(days_ahead: int = 30) -> List[str]:
    """
    Get available slot dates
    Default: Next 30 days
    """
    today = datetime.now().date()
    dates = []
    for i in range(1, days_ahead + 1):
        date = today + timedelta(days=i)
        # Skip Sundays (6 = Sunday)
        if date.weekday() != 6:
            dates.append(date.isoformat())
    return dates

def get_slot_times() -> List[str]:
    """Get available booking time slots"""
    times = [
        "08:00", "08:30", "09:00", "09:30", "10:00", "10:30",
        "11:00", "11:30", "12:00", "12:30", "14:00", "14:30",
        "15:00", "15:30", "16:00", "16:30", "17:00"
    ]
    return times

def calculate_booking_amount(tests: List[Dict[str, Any]]) -> float:
    """
    Calculate total booking amount
    Args:
        tests: List of test objects with 'price' field
    Returns:
        Total amount
    """
    return sum(float(test.get('price', 0)) for test in tests)

def format_amount(amount: float) -> str:
    """Format amount as currency"""
    return f"₹{amount:.2f}"

def get_fasting_requirement(tests: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Check fasting requirement from tests
    Returns fasting info if any test requires fasting
    """
    fasting_tests = [t for t in tests if t.get('fasting_required')]
    if fasting_tests:
        max_hours = max(t.get('fasting_hours', 8) for t in fasting_tests)
        return {
            'required': True,
            'hours': max_hours,
            'tests': [t.get('name_en') for t in fasting_tests]
        }
    return {'required': False}

def get_collection_preparation(collection_type: str) -> Dict[str, str]:
    """Get preparation instructions for collection type"""
    preparations = {
        'blood': 'Please ensure you are well hydrated. Avoid alcohol 24 hours before.',
        'urine': 'Provide first morning sample in a clean container.',
        'stool': 'Provide sample in a clean, dry container.',
    }
    return {'instruction': preparations.get(collection_type, '')}

def validate_booking_data(data: Dict[str, Any]) -> tuple[bool, List[str]]:
    """
    Validate booking data
    Returns: (is_valid, list_of_errors)
    """
    errors = []
    
    # Validate phone
    if not data.get('phone') or not validate_phone_number(data['phone']):
        errors.append("Invalid phone number")
    
    # Validate name
    if not data.get('name') or len(data['name']) < 2:
        errors.append("Invalid patient name")
    
    # Validate age
    if data.get('age'):
        try:
            age = int(data['age'])
            if age < 0 or age > 150:
                errors.append("Invalid age")
        except ValueError:
            errors.append("Age must be numeric")
    
    # Validate PIN for home collection
    if data.get('collection_mode') == 'home':
        if not data.get('address'):
            errors.append("Address required for home collection")
        if not data.get('pin_code') or not validate_pin_code(data['pin_code']):
            errors.append("Invalid PIN code")
    
    # Validate tests selected
    if not data.get('test_ids') or len(data['test_ids']) == 0:
        errors.append("At least one test must be selected")
    
    return (len(errors) == 0, errors)

def get_booking_status_description(status: str, language: str = 'en') -> str:
    """Get user-friendly booking status description"""
    descriptions = {
        'en': {
            'confirmed': 'Your booking is confirmed',
            'pending': 'Your booking is pending',
            'cancelled': 'Your booking has been cancelled',
            'completed': 'Your booking is completed',
        },
        'hi': {
            'confirmed': 'आपकी बुकिंग की पुष्टि हो गई है',
            'pending': 'आपकी बुकिंग लंबित है',
            'cancelled': 'आपकी बुकिंग रद्द कर दी गई है',
            'completed': 'आपकी बुकिंग पूरी हो गई है',
        },
        'bn': {
            'confirmed': 'আপনার বুকিং নিশ্চিত করা হয়েছে',
            'pending': 'আপনার বুকিং মুলতুবি আছে',
            'cancelled': 'আপনার বুকিং বাতিল করা হয়েছে',
            'completed': 'আপনার বুকিং সম্পন্ন হয়েছে',
        }
    }
    return descriptions.get(language, {}).get(status, status)

def get_next_available_slot(slots: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Get next available slot from list"""
    for slot in slots:
        if slot.get('available_count', 0) > slot.get('booked_count', 0):
            return slot
    return None

def parse_collection_mode(mode_text: str) -> str:
    """
    Parse collection mode from user input
    Returns: 'home' or 'center'
    """
    mode_lower = mode_text.lower()
    if any(word in mode_lower for word in ['home', 'घर', 'বাড়ি']):
        return 'home'
    elif any(word in mode_lower for word in ['center', 'केंद्र', 'কেন্দ্র']):
        return 'center'
    return 'center'  # Default

def get_database_stats(db) -> Dict[str, Any]:
    """Get database statistics"""
    from src.models import Tenant, Test, Package, Patient, Booking, CallLog
    
    stats = {
        'tenants': db.session.query(Tenant).count(),
        'tests': db.session.query(Test).count(),
        'packages': db.session.query(Package).count(),
        'patients': db.session.query(Patient).count(),
        'bookings': db.session.query(Booking).count(),
        'calls': db.session.query(CallLog).count(),
        'timestamp': datetime.now().isoformat(),
    }
    return stats
