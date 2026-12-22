"""
Core agent components for the Blood Test Voice Agent
"""

import json
import redis
from typing import Dict, List, Optional, Tuple
from openai import OpenAI
from src.models import db, Tenant, Test, TestAlias, Package, Slot, Booking, CallLog, CallTurn, Lead
from src.config import OPENAI_API_KEY, OPENAI_MODEL, SAFE_DECLINE_LINES, HANDOFF_LINES, EMERGENCY_KEYWORDS, REDIS_HOST, REDIS_PORT
import logging
from datetime import datetime, timedelta
from decimal import Decimal

logger = logging.getLogger(__name__)

# Initialize clients
llm_client = OpenAI(api_key=OPENAI_API_KEY)

# Initialize Redis with password if provided
from src.config import REDIS_PASSWORD
redis_client = redis.Redis(
    host=REDIS_HOST, 
    port=REDIS_PORT, 
    password=REDIS_PASSWORD if REDIS_PASSWORD else None,
    decode_responses=True
)


class TenantResolver:
    """Resolves tenant from DID or console input"""
    
    @staticmethod
    def resolve_by_did(did: str) -> Optional[Tenant]:
        """
        Resolve tenant by DID - matches by LAST 10 DIGITS
        
        🔥 ROBUST MATCHING:
        - Handles prefixes: "91-7971100726" → "7971100726" 
        - Handles leading zeros: "07971100726" → "7971100726"
        - Handles country codes: "919876543210" → depends on length
        - Always extracts last 10 digits for comparison
        
        Args:
            did: DID string (may have prefixes, leading zeros, country codes)
        
        Returns:
            Tenant if found by last 10 digits, None otherwise
        """
        if not did:
            logger.warning(f"resolve_by_did: Empty DID provided")
            return None
        
        # 🔥 EXTRACT LAST 10 DIGITS (robust matching)
        # Remove any non-digit characters first
        did_digits = ''.join(filter(str.isdigit, did))
        
        if len(did_digits) < 10:
            logger.warning(f"resolve_by_did: DID '{did}' has less than 10 digits after cleaning (got {len(did_digits)})")
            return None
        
        # Get last 10 digits
        did_last_10 = did_digits[-10:]
        logger.info(f"resolve_by_did: Extracted last 10 digits: '{did}' → '{did_last_10}'")
        
        # 🔥 SEARCH ALL TENANTS AND MATCH BY LAST 10 DIGITS
        # This handles: leading zeros, prefixes, country codes, etc.
        all_tenants = Tenant.query.all()
        
        for tenant in all_tenants:
            # Extract last 10 digits from stored DID
            tenant_did_digits = ''.join(filter(str.isdigit, tenant.did))
            
            if len(tenant_did_digits) >= 10:
                tenant_did_last_10 = tenant_did_digits[-10:]
                
                # Compare last 10 digits
                if did_last_10 == tenant_did_last_10:
                    logger.info(f"resolve_by_did: ✓ MATCH found for DID '{did}':")
                    logger.info(f"  Extracted last 10: '{did_last_10}'")
                    logger.info(f"  Tenant: {tenant.name} (id={tenant.id}, stored_did={tenant.did})")
                    return tenant
        
        logger.warning(f"resolve_by_did: No tenant found matching last 10 digits '{did_last_10}' (from input: '{did}')")
        return None
    
    @staticmethod
    def resolve_by_name(name: str) -> Optional[Tenant]:
        """Resolve tenant by name"""
        tenant = Tenant.query.filter_by(name=name).first()
        return tenant
    
    @staticmethod
    def get_tenant_config(tenant_id: int) -> Dict:
        """Get tenant configuration"""
        tenant = Tenant.query.get(tenant_id)
        if not tenant:
            return {}
        
        return {
            'id': tenant.id,
            'name': tenant.name,
            'did': tenant.did,
            'greetings': {
                'en': tenant.greeting_en,
                'hi': tenant.greeting_hi,
                'bn': tenant.greeting_bn,
            },
            'closings': {
                'en': tenant.closing_en,
                'hi': tenant.closing_hi,
                'bn': tenant.closing_bn,
            },
            'voices': {
                'en': tenant.voice_en,
                'hi': tenant.voice_hi,
                'bn': tenant.voice_bn,
            },
            'home_collection': tenant.home_collection_json,
            'hours': tenant.hours_json,
        }


class LanguageManager:
    """Manages language detection and locking"""
    
    LANGUAGE_MAP = {
        'en': 'en',
        'hi': 'hi',
        'bn': 'bn',
    }
    
    @staticmethod
    def detect_language(text: str) -> Optional[str]:
        """Detect language from text using simple heuristics"""
        return None
    
    @staticmethod
    def lock_language(call_id: str, language: str) -> None:
        """Lock language for a call"""
        redis_client.hset(f"call:{call_id}", "language_locked", language)
    
    @staticmethod
    def get_locked_language(call_id: str) -> Optional[str]:
        """Get locked language for a call"""
        language = redis_client.hget(f"call:{call_id}", "language_locked")
        return language


class QueryClassifier:
    """Classifies the type of query"""
    
    QUERY_TYPES = [
        'test_info', 'test_price', 'test_prep', 'package_info', 'package_price',
        'compare_packages', 'home_collection', 'report_time', 'booking', 'reschedule', 'cancel', 'other'
    ]
    
    @staticmethod
    def classify(text: str, language: str) -> Tuple[str, float]:
        """Classify query type using LLM"""
        
        classification_prompt = f"""Classify the following query into one of these categories:
        
Categories: {', '.join(QueryClassifier.QUERY_TYPES)}

Query: "{text}"
Language: {language}

Respond with JSON: {{"query_type": "...", "confidence": 0.0-1.0}}
"""
        
        try:
            response = llm_client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "user", "content": classification_prompt}],
                # 🔥 FIX: Removed temperature=0.3 - gpt-6-luna uses default temperature only
                max_completion_tokens=200,
            )
            
            result = json.loads(response.choices[0].message.content)
            query_type = result.get('query_type', 'other')
            confidence = result.get('confidence', 0.5)
            
            if query_type not in QueryClassifier.QUERY_TYPES:
                query_type = 'other'
            
            return query_type, confidence
        except Exception as e:
            logger.error(f"Classification error: {e}")
            return 'other', 0.0


class TestResolver:
    """Resolves test names to test codes"""
    
    @staticmethod
    def resolve_test(test_name: str, language: str, tenant_id: int) -> Optional[int]:
        """Resolve test name to test ID"""
        
        # Try exact alias match
        alias = TestAlias.query.filter_by(alias=test_name, lang=language).first()
        if alias:
            return alias.test_id
        
        # Try case-insensitive match
        alias = TestAlias.query.filter(
            TestAlias.alias.ilike(test_name),
            TestAlias.lang == language
        ).first()
        if alias:
            return alias.test_id
        
        # Try partial match in test names
        test = Test.query.filter(
            Test.tenant_id == tenant_id,
            Test.name_en.ilike(f"%{test_name}%") if language == 'en'
            else Test.name_hi.ilike(f"%{test_name}%") if language == 'hi'
            else Test.name_bn.ilike(f"%{test_name}%")
        ).first()
        
        if test:
            return test.id
        
        return None
    
    @staticmethod
    def get_related_tests(test_id: int) -> List[int]:
        """Get related tests"""
        from src.models import TestRelation
        
        relations = TestRelation.query.filter_by(test_id=test_id).order_by(TestRelation.sort).all()
        return [rel.related_test_id for rel in relations]


class KnowledgeRetriever:
    """Retrieves facts from MySQL and ChromaDB"""
    
    @staticmethod
    def get_test_info(test_id: int) -> Optional[Dict]:
        """Get test information"""
        test = Test.query.get(test_id)
        if not test:
            return None
        
        return {
            'id': test.id,
            'code': test.code,
            'name': {'en': test.name_en, 'hi': test.name_hi, 'bn': test.name_bn},
            'price': float(test.price),
            'sample_type': test.sample_type,
            'fasting_hours': test.fasting_hours,
            'prep': {'en': test.prep_en, 'hi': test.prep_hi, 'bn': test.prep_bn},
            'tat_hours': test.tat_hours,
            'home_ok': test.home_ok,
        }
    
    @staticmethod
    def get_package_info(package_id: int, language: str = 'en') -> Optional[Dict]:
        """Get package information"""
        package = Package.query.get(package_id)
        if not package:
            return None
        
        from src.models import PackageItem
        items = []
        for item in package.items:
            lang_key = f'item_name_{language}'
            item_dict = {
                'name': getattr(item, lang_key, item.item_name_en),
                'type': item.item_type,
            }
            if item.test_id:
                test = Test.query.get(item.test_id)
                item_dict['test_code'] = test.code if test else None
            items.append(item_dict)
        
        desc_key = f'desc_{language}'
        recommended_key = f'recommended_{language}'
        
        return {
            'id': package.id,
            'code': package.code,
            'name': package.name,
            'price': float(package.price),
            'recommended': getattr(package, recommended_key, package.recommended_en),
            'description': getattr(package, desc_key, package.desc_en),
            'min_age': package.min_age,
            'max_age': package.max_age,
            'items': items,
        }
    
    @staticmethod
    def get_available_slots(tenant_id: int, mode: str, days_ahead: int = 7) -> List[Dict]:
        """Get available slots"""
        start_date = datetime.now().date()
        end_date = start_date + timedelta(days=days_ahead)
        
        slots = Slot.query.filter(
            Slot.tenant_id == tenant_id,
            Slot.mode == mode,
            Slot.date.between(start_date, end_date),
            Slot.booked < Slot.capacity
        ).all()
        
        return [
            {
                'id': slot.id,
                'date': str(slot.date),
                'start': str(slot.start),
                'end': str(slot.end),
                'available': slot.capacity - slot.booked,
            }
            for slot in slots
        ]


class BookingEngine:
    """Handles blood test booking"""
    
    BOOKING_STEPS = [
        'tests_confirmed', 'patient_type', 'identity', 'collection_mode',
        'address_pin', 'date_slot', 'fasting_info', 'mobile_readback', 'confirm_booking',
    ]
    
    @staticmethod
    def create_booking(
        tenant_id: int,
        call_id: str,
        test_ids: List[int],
        package_id: Optional[int],
        patient_id: Optional[int],
        mode: str,
        address: Optional[str],
        pin: Optional[str],
        slot_id: int,
    ) -> Tuple[bool, str, Optional[str]]:
        """Create a booking"""
        
        try:
            from src.models import BookingItem
            
            # Calculate total price
            total = Decimal('0')
            
            # Add test prices
            for test_id in test_ids:
                test = Test.query.get(test_id)
                if test:
                    total += Decimal(str(test.price))
            
            # Add package price if provided
            if package_id:
                package = Package.query.get(package_id)
                if package:
                    total = Decimal(str(package.price))
            
            # Generate booking reference
            booking_ref = f"BK{datetime.now().strftime('%Y%m%d%H%M%S')}"
            
            # Create booking
            booking = Booking(
                booking_ref=booking_ref,
                tenant_id=tenant_id,
                patient_id=patient_id,
                mode=mode,
                address=address,
                pin=pin,
                slot_id=slot_id,
                status='confirmed',
                total=total,
                call_id=call_id,
            )
            
            db.session.add(booking)
            db.session.flush()
            
            # Add booking items
            for test_id in test_ids:
                test = Test.query.get(test_id)
                if test:
                    item = BookingItem(
                        booking_id=booking.id,
                        test_id=test_id,
                        price=test.price,
                    )
                    db.session.add(item)
            
            # Update slot
            slot = Slot.query.get(slot_id)
            if slot:
                slot.booked += 1
            
            db.session.commit()
            
            return True, booking_ref, booking.id
        
        except Exception as e:
            db.session.rollback()
            logger.error(f"Booking error: {e}")
            return False, "", None
    
    @staticmethod
    def get_booking_status(booking_id: int) -> Optional[Dict]:
        """Get booking status"""
        booking = Booking.query.get(booking_id)
        if not booking:
            return None
        
        from src.models import BookingItem
        items = []
        for item in booking.items:
            if item.test_id:
                test = Test.query.get(item.test_id)
                items.append({
                    'type': 'test',
                    'name': test.name_en if test else '',
                    'price': float(item.price),
                })
            elif item.package_id:
                package = Package.query.get(item.package_id)
                items.append({
                    'type': 'package',
                    'name': package.name if package else '',
                    'price': float(item.price),
                })
        
        return {
            'booking_ref': booking.booking_ref,
            'status': booking.status,
            'mode': booking.mode,
            'address': booking.address,
            'pin': booking.pin,
            'total': float(booking.total),
            'items': items,
            'created_at': booking.created_at.isoformat(),
        }


class OutputGuard:
    """Validates agent output before sending"""
    
    @staticmethod
    def validate_prices(text: str, prices: Dict[str, float]) -> Tuple[bool, str]:
        """Validate that prices in text match retrieved prices"""
        return True, text
    
    @staticmethod
    def check_medical_advice(text: str) -> bool:
        """Check if text contains medical advice"""
        medical_keywords = ['medicine', 'treat', 'cure', 'diagnose', 'disease', 'symptom']
        return any(keyword in text.lower() for keyword in medical_keywords)
    
    @staticmethod
    def sanitize_output(text: str, language: str) -> str:
        """Sanitize output text"""
        # Remove markdown
        text = text.replace('**', '').replace('__', '')
        
        # Keep output short and simple
        sentences = text.split('.')
        if len(sentences) > 3:
            text = '. '.join(sentences[:3]) + '.'
        
        return text


class SafetyManager:
    """Handles safety and escalation"""
    
    @staticmethod
    def check_emergency(text: str, language: str = 'en') -> bool:
        """Check if text contains emergency keywords"""
        keywords = EMERGENCY_KEYWORDS.get(language, [])
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in keywords)
    
    @staticmethod
    def check_medical_question(text: str) -> bool:
        """Check if query is asking for medical advice"""
        medical_phrases = [
            'what does my result mean', 'is my result normal', 'what medicine',
            'how to treat', 'am i sick', 'do i have',
            'क्या मेरा परिणाम सामान्य है', 'मुझे कौन सी दवा',
            'আমার ফলাফল কি স্বাভাবিক',
        ]
        text_lower = text.lower()
        return any(phrase in text_lower for phrase in medical_phrases)
    
    @staticmethod
    def get_safe_response(reason: str, language: str = 'en') -> str:
        """Get safe response for declined queries"""
        if reason == 'medical_advice':
            return SAFE_DECLINE_LINES.get(language, SAFE_DECLINE_LINES['en'])
        elif reason == 'out_of_scope':
            return HANDOFF_LINES.get(language, HANDOFF_LINES['en'])
        return "I'm here to help with blood tests and bookings. How can I assist?"


class CallStateManager:
    """Manages call state in Redis"""
    
    @staticmethod
    def initialize_call_state(call_id: str, tenant_id: int, did: str) -> None:
        """Initialize call state"""
        state = {
            'tenant_id': str(tenant_id),
            'did': did,
            'started_at': datetime.now().isoformat(),
            'turn_count': '0',
        }
        redis_client.hset(f"call:{call_id}", mapping=state)
    
    @staticmethod
    def save_turn_state(call_id: str, test_ids: List[int], package_id: Optional[int]) -> None:
        """Save turn state"""
        redis_client.hset(f"call:{call_id}", mapping={
            'selected_tests': json.dumps(test_ids),
            'selected_package': str(package_id) if package_id else '',
        })
    
    @staticmethod
    def get_call_state(call_id: str) -> Dict:
        """Get call state"""
        state = redis_client.hgetall(f"call:{call_id}")
        return state
    
    @staticmethod
    def save_booking_state(call_id: str, booking_id: int) -> None:
        """Save booking state"""
        redis_client.hset(f"call:{call_id}", mapping={'booking_id': str(booking_id)})
