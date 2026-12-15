"""
PHASE 5: Context-Aware Query Interpretation
Interprets user queries considering conversation state
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, List
from enum import Enum


class BookingPhase(str, Enum):
    """Current phase in booking workflow"""
    INITIAL = "initial"
    SERVICE_SELECTION = "service_selection"
    DATE_SELECTION = "date_selection"
    TIME_SELECTION = "time_selection"
    PATIENT_INFO = "patient_info"
    CONFIRMATION = "confirmation"
    COMPLETED = "completed"


@dataclass
class ConversationContext:
    """Current conversation state for disambiguation"""
    
    booking_phase: Optional[BookingPhase] = None
    pending_field: Optional[str] = None           # What info is missing?
    collected_info: Dict = field(default_factory=dict)  # {service, date, time, etc}
    conversation_history: List[Dict] = field(default_factory=list)
    language: str = 'en'
    call_id: Optional[str] = None
    
    def __post_init__(self):
        """Initialize default booking info structure"""
        if not self.collected_info:
            self.collected_info = {
                'service': None,
                'date': None,
                'time': None,
                'patient_name': None,
                'patient_phone': None,
                'patient_age': None,
                'patient_gender': None,
                'collection_mode': None,
                'health_domain': None
            }


class ContextInterpreter:
    """
    Interpret queries considering conversation context
    Disambiguate based on what's been discussed
    """
    
    @staticmethod
    def interpret(
        text: str,
        context: ConversationContext
    ) -> Dict:
        """
        Interpret utterance based on conversation context
        
        Returns:
        {
            'intent': 'service_selection' | 'date_response' | 'info_query' | 'unknown',
            'entities': SemanticEntity[],
            'booking_field': 'service' | 'date' | 'time' | 'name' | None,
            'value': extracted_value,
            'confidence': 0.0-1.0
        }
        
        Example:
        Context: booking_phase=SERVICE_SELECTION
        Text: "CBC"
        Result: {intent: 'service_selection', booking_field: 'service', value: 'CBC', confidence: 0.95}
        """
        
        # If in booking workflow, interpret relative to pending field
        if context.booking_phase and context.pending_field:
            return ContextInterpreter._interpret_booking_response(
                text, context
            )
        
        # Otherwise, interpret as standalone query
        return ContextInterpreter._interpret_standalone(text, context)
    
    @staticmethod
    def _interpret_booking_response(text: str, context: ConversationContext) -> Dict:
        """
        Interpret response to booking question based on pending field
        
        Pending field examples:
        - SERVICE_SELECTION: "CBC" → service selection
        - DATE_SELECTION: "Tomorrow" → date response
        - TIME_SELECTION: "10 AM" → time response
        - PATIENT_NAME: "John" → name response
        """
        
        from .entity_recognizer import (
            SemanticUnderstandingEngine,
            EntityType
        )
        
        entities = SemanticUnderstandingEngine.analyze(text, context.language)
        pending = context.pending_field
        
        # SERVICE_SELECTION pending
        if pending == 'SERVICE_SELECTION':
            if entities['services']:
                service_entity = entities['services'][0]
                return {
                    'intent': 'service_selection',
                    'booking_field': 'service',
                    'value': service_entity.value,
                    'service_id': service_entity.service_id,
                    'confidence': service_entity.confidence,
                    'entities': entities['services']
                }
            elif entities['health_domains']:
                domain_entity = entities['health_domains'][0]
                # Recommend services for this domain
                recommended_services = domain_entity.metadata.get('services', [])
                return {
                    'intent': 'health_inquiry',
                    'booking_field': 'health_domain',
                    'value': domain_entity.value,
                    'recommended_services': recommended_services,
                    'confidence': domain_entity.confidence,
                    'entities': entities['health_domains']
                }
        
        # DATE_SELECTION pending
        elif pending == 'DATE_SELECTION':
            if entities['dates']:
                date_entity = entities['dates'][0]
                return {
                    'intent': 'date_response',
                    'booking_field': 'date',
                    'value': date_entity.normalized_value,
                    'display_value': date_entity.value,
                    'confidence': date_entity.confidence,
                    'entities': entities['dates']
                }
        
        # TIME_SELECTION pending
        elif pending == 'TIME_SELECTION':
            if entities['times']:
                time_entity = entities['times'][0]
                return {
                    'intent': 'time_response',
                    'booking_field': 'time',
                    'value': time_entity.value,
                    'confidence': time_entity.confidence,
                    'entities': entities['times']
                }
        
        # PATIENT_NAME pending
        elif pending == 'PATIENT_NAME':
            # Any text in this phase is likely name
            return {
                'intent': 'name_response',
                'booking_field': 'patient_name',
                'value': text.strip(),
                'confidence': 0.85
            }
        
        # PATIENT_AGE pending
        elif pending == 'PATIENT_AGE':
            # Extract age if numeric
            import re
            age_match = re.search(r'\d+', text)
            if age_match:
                return {
                    'intent': 'age_response',
                    'booking_field': 'patient_age',
                    'value': int(age_match.group(0)),
                    'confidence': 0.90
                }
        
        # PATIENT_GENDER pending
        elif pending == 'PATIENT_GENDER':
            gender_keywords = {
                'en': {
                    'male': ['male', 'man', 'm', 'boy'],
                    'female': ['female', 'woman', 'f', 'girl']
                },
                'hi': {
                    'male': ['पुरुष', 'आदमी', 'लड़का'],
                    'female': ['महिला', 'औरत', 'लड़की']
                }
            }
            
            gender_dict = gender_keywords.get(context.language, gender_keywords['en'])
            text_lower = text.lower()
            
            for gender, keywords in gender_dict.items():
                for keyword in keywords:
                    if keyword in text_lower:
                        return {
                            'intent': 'gender_response',
                            'booking_field': 'patient_gender',
                            'value': gender,
                            'confidence': 0.90
                        }
        
        # COLLECTION_MODE pending
        elif pending == 'COLLECTION_MODE':
            mode_keywords = {
                'en': {
                    'home': ['home', 'home collection', 'at home', 'house'],
                    'center': ['center', 'lab', 'laboratory', 'clinic'],
                    'hospital': ['hospital', 'medical', 'facility']
                },
                'hi': {
                    'home': ['घर', 'घर पर', 'होम', 'आवास'],
                    'center': ['सेंटर', 'लैब', 'क्लिनिक'],
                    'hospital': ['अस्पताल', 'मेडिकल']
                }
            }
            
            mode_dict = mode_keywords.get(context.language, mode_keywords['en'])
            text_lower = text.lower()
            
            for mode, keywords in mode_dict.items():
                for keyword in keywords:
                    if keyword in text_lower:
                        return {
                            'intent': 'mode_response',
                            'booking_field': 'collection_mode',
                            'value': mode,
                            'confidence': 0.90
                        }
        
        # Default: couldn't interpret as expected booking field
        return {
            'intent': 'unclear',
            'booking_field': pending,
            'value': text,
            'confidence': 0.3,
            'entities': entities
        }
    
    @staticmethod
    def _interpret_standalone(text: str, context: ConversationContext) -> Dict:
        """
        Interpret standalone query (not in booking context)
        
        Could be:
        - Booking request ("I want to book CBC")
        - Information query ("What is the price?")
        - Health inquiry ("Do you do heart tests?")
        - General inquiry ("What tests do you offer?")
        """
        
        from .entity_recognizer import (
            SemanticUnderstandingEngine,
            EntityType
        )
        
        entities = SemanticUnderstandingEngine.analyze(text, context.language)
        text_lower = text.lower()
        
        # Check for booking intent
        booking_keywords = {
            'en': ['book', 'want', 'need', 'schedule', 'appointment', 'test', 'arrange'],
            'hi': ['बुक', 'चाहिए', 'करवाना', 'करनी', 'जांच', 'टेस्ट'],
            'bn': ['বুক', 'করতে', 'পরীক্ষা', 'টেস্ট'],
            'hinglish': ['book', 'chaahiye', 'karani', 'karwana']
        }
        
        booking_kw = booking_keywords.get(context.language, booking_keywords['en'])
        has_booking_intent = any(kw in text_lower for kw in booking_kw)
        
        # Check for information/inquiry intent
        info_keywords = {
            'en': ['what', 'how much', 'price', 'cost', 'do you', 'offer', 'available', 'have'],
            'hi': ['क्या', 'कितना', 'कीमत', 'खर्च', 'करते', 'उपलब्ध'],
            'bn': ['কি', 'কত', 'দাম', 'খরচ', 'করেন', 'পাওয়া'],
            'hinglish': ['what', 'kya', 'kiski', 'price']
        }
        
        info_kw = info_keywords.get(context.language, info_keywords['en'])
        has_info_intent = any(kw in text_lower for kw in info_kw)
        
        # Dispatch based on intents
        
        if has_booking_intent and entities['services']:
            # Booking request with specific service
            service_entity = entities['services'][0]
            return {
                'intent': 'booking_request',
                'service': service_entity.value,
                'service_id': service_entity.service_id,
                'date': entities['dates'][0].normalized_value if entities['dates'] else None,
                'confidence': 0.90,
                'next_phase': BookingPhase.SERVICE_SELECTION
            }
        
        elif has_booking_intent and entities['health_domains']:
            # Booking request for health concern
            domain_entity = entities['health_domains'][0]
            recommended = domain_entity.metadata.get('services', [])
            return {
                'intent': 'booking_request',
                'health_domain': domain_entity.value,
                'recommended_services': recommended,
                'confidence': 0.85,
                'next_phase': BookingPhase.SERVICE_SELECTION
            }
        
        elif entities['services'] and not has_info_intent:
            # Service mentioned, could be booking or info (default: booking)
            service_entity = entities['services'][0]
            return {
                'intent': 'ambiguous_service',
                'service': service_entity.value,
                'service_id': service_entity.service_id,
                'confidence': 0.70,
                'clarification_needed': True,
                'clarification_question': f"Would you like to book {service_entity.value}?"
            }
        
        elif has_info_intent and entities['services']:
            # Information query about service
            service_entity = entities['services'][0]
            return {
                'intent': 'information_query',
                'query_type': 'service_info',
                'service': service_entity.value,
                'service_id': service_entity.service_id,
                'confidence': 0.90
            }
        
        elif has_info_intent and entities['health_domains']:
            # Information query about health concern
            domain_entity = entities['health_domains'][0]
            return {
                'intent': 'information_query',
                'query_type': 'health_info',
                'health_domain': domain_entity.value,
                'confidence': 0.85
            }
        
        # Default: couldn't determine intent
        return {
            'intent': 'unknown',
            'text': text,
            'entities': entities,
            'confidence': 0.2,
            'clarification_needed': True
        }
    
    @staticmethod
    def update_context(
        context: ConversationContext,
        interpretation: Dict,
        response_text: Optional[str] = None
    ) -> ConversationContext:
        """
        Update conversation context based on interpretation
        
        Args:
            context: Current context
            interpretation: Result from interpret()
            response_text: Optional - what system is about to say
        
        Returns:
            Updated context
        """
        
        # Store in history
        context.conversation_history.append({
            'interpretation': interpretation,
            'response': response_text,
            'timestamp': __import__('datetime').datetime.now().isoformat()
        })
        
        # Update collected info if booking field extracted
        if 'booking_field' in interpretation and interpretation['booking_field']:
            field = interpretation['booking_field']
            value = interpretation.get('value')
            if value:
                context.collected_info[field] = value
        
        # Determine next phase
        if interpretation.get('intent') == 'booking_request':
            context.booking_phase = BookingPhase.SERVICE_SELECTION
            if not context.collected_info['service']:
                context.pending_field = 'SERVICE_SELECTION'
            elif not context.collected_info['date']:
                context.pending_field = 'DATE_SELECTION'
                context.booking_phase = BookingPhase.DATE_SELECTION
        
        elif interpretation.get('intent') in ['service_selection', 'service_response']:
            context.pending_field = 'DATE_SELECTION'
            context.booking_phase = BookingPhase.DATE_SELECTION
        
        elif interpretation.get('intent') in ['date_response']:
            context.pending_field = 'TIME_SELECTION'
            context.booking_phase = BookingPhase.TIME_SELECTION
        
        elif interpretation.get('intent') in ['time_response']:
            context.pending_field = 'PATIENT_NAME'
            context.booking_phase = BookingPhase.PATIENT_INFO
        
        return context
