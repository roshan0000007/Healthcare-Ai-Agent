"""
PHASE 5: Entity Recognition and Semantic Understanding
Extracts meaning from caller queries across multiple languages
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from enum import Enum
import re
from datetime import datetime, timedelta


# =================================================================
# ENTITY TYPES
# =================================================================

class EntityType(str, Enum):
    """All recognizable entity types"""
    
    # Services & Health
    SERVICE = "service"              # CBC, ultrasound, etc.
    HEALTH_CONDITION = "health_condition"  # Diabetes, heart issue, etc.
    HEALTH_DOMAIN = "health_domain"  # Cardiac, respiratory, etc.
    PACKAGE = "package"              # Wellness, executive checkup, etc.
    
    # Collection Methods
    COLLECTION_MODE = "collection_mode"  # Home, center, hospital
    
    # Temporal
    DATE = "date"                    # Tomorrow, specific date
    TIME = "time"                    # 10 AM, afternoon
    DURATION = "duration"            # For appointment
    
    # Patient Info
    PATIENT_NAME = "patient_name"
    PATIENT_AGE = "patient_age"
    PATIENT_GENDER = "patient_gender"
    PATIENT_PHONE = "patient_phone"
    
    # Location
    LOCATION = "location"            # City, center name
    
    # Quantity
    QUANTITY = "quantity"            # Number of tests


@dataclass
class SemanticEntity:
    """Single semantic entity with metadata"""
    entity_type: EntityType
    value: str                        # Actual value
    confidence: float                 # 0.0-1.0
    source: str                       # 'regex', 'semantic_search', 'context', etc.
    spans: List[Tuple[int, int]] = field(default_factory=list)  # Character spans in original text
    metadata: Dict = field(default_factory=dict)
    
    # For services: map to database ID
    service_id: Optional[int] = None
    # For dates: convert to ISO format
    normalized_value: Optional[str] = None


# =================================================================
# SERVICE ALIAS MAPPING (Semantic Service Understanding)
# =================================================================

class ServiceMapper:
    """
    Map caller descriptions to actual services
    Handles: Exact match, alias match, semantic match, domain match
    """
    
    # Services in database (expanded)
    SERVICES = {
        'CBC': {
            'id': 1,
            'names': {
                'en': ['cbc', 'complete blood count', 'blood count', 'full blood test', 'blood test'],
                'hi': ['सीबीसी', 'पूर्ण रक्त गणना', 'रक्त गणना', 'पूरी रक्त जांच', 'रक्त परीक्षण'],
                'bn': ['সিবিসি', 'সম্পূর্ণ রক্ত গণনা', 'রক্ত গণনা'],
                'hinglish': ['cbc', 'blood count', 'blood test']
            },
            'domain': 'general',
            'fasting': False
        },
        'TSH': {
            'id': 2,
            'names': {
                'en': ['tsh', 'thyroid', 'thyroid test', 'thyroid function', 'thyroid profile'],
                'hi': ['टीएसएच', 'थायरॉयड', 'थायरॉयड टेस्ट', 'थायराइड जांच', 'थायरॉयड प्रोफाइल'],
                'bn': ['টিএসএইচ', 'থাইরয়েড', 'থাইরয়েড পরীক্ষা'],
                'hinglish': ['tsh', 'thyroid', 'thyroid test']
            },
            'domain': 'thyroid',
            'fasting': False
        },
        'ECG': {
            'id': 3,
            'names': {
                'en': ['ecg', 'ekg', 'electrocardiogram', 'heart trace', 'cardiac test', 'heart test'],
                'hi': ['ईसीजी', 'दिल की जांच', 'हृदय परीक्षण', 'कार्डिएक'],
                'bn': ['ইসিজি', 'হৃদযন্ত্রের পরীক্ষা'],
                'hinglish': ['ecg', 'heart test', 'dil ki test']
            },
            'domain': 'cardiac',
            'fasting': False
        },
        'ULTRASOUND': {
            'id': 4,
            'names': {
                'en': ['ultrasound', 'usg', 'scan', 'sonography', 'ultrasonic'],
                'hi': ['अल्ट्रासाउंड', 'यूएसजी', 'स्कैन', 'सोनोग्राफी'],
                'bn': ['আল্ট্রাসাউন্ড', 'ইউএসজी', 'স্ক্যান'],
                'hinglish': ['ultrasound', 'usg', 'scan']
            },
            'domain': 'imaging',
            'fasting': False
        },
        'XRAY': {
            'id': 5,
            'names': {
                'en': ['x-ray', 'xray', 'x ray', 'radiography', 'chest x-ray'],
                'hi': ['एक्स-रे', 'एक्सरे', 'रेडिएशन', 'छाती एक्स-रे'],
                'bn': ['এক্স-রে', 'এক্সরে', 'রেডিওলজি'],
                'hinglish': ['xray', 'x-ray', 'chest xray']
            },
            'domain': 'imaging',
            'fasting': False
        }
    }
    
    # Domain -> Services mapping
    DOMAIN_SERVICES = {
        'cardiac': ['ECG', 'TSH', 'CBC'],           # For heart concerns
        'respiratory': ['XRAY', 'CBC'],              # For lung concerns
        'thyroid': ['TSH'],                          # For thyroid concerns
        'general': ['CBC', 'TSH'],                   # For general checkup
        'wellness': ['CBC', 'TSH', 'ULTRASOUND'],   # For wellness package
    }
    
    @staticmethod
    def recognize_service(text: str, language: str = 'en') -> Optional[SemanticEntity]:
        """
        Recognize service mentioned in text
        
        Strategy:
        1. Exact alias match (highest confidence)
        2. Partial match (medium confidence)
        3. Semantic/domain match (lower confidence)
        """
        
        text_lower = text.lower().strip()
        if not text_lower:
            return None
        
        for service_code, service_data in ServiceMapper.SERVICES.items():
            # Get names for this language (fallback to 'en')
            names = service_data['names'].get(language, service_data['names'].get('en', []))
            
            for name in names:
                name_lower = name.lower()
                
                # Exact match
                if name_lower == text_lower:
                    start_pos = text_lower.find(name_lower)
                    return SemanticEntity(
                        entity_type=EntityType.SERVICE,
                        value=service_code,
                        confidence=0.95,
                        source='exact_match',
                        spans=[(start_pos, start_pos + len(name_lower))],
                        service_id=service_data['id']
                    )
                
                # Partial match (word boundary)
                if name_lower in text_lower:
                    start_pos = text_lower.find(name_lower)
                    return SemanticEntity(
                        entity_type=EntityType.SERVICE,
                        value=service_code,
                        confidence=0.80,
                        source='partial_match',
                        spans=[(start_pos, start_pos + len(name_lower))],
                        service_id=service_data['id']
                    )
        
        return None
    
    @staticmethod
    def recognize_health_domain(text: str, language: str = 'en') -> Optional[SemanticEntity]:
        """
        Recognize health domain/concern from text
        
        Examples:
        - "heart" → cardiac domain → ECG, TSH tests
        - "lungs" → respiratory domain → XRAY, CBC
        - "thyroid" → thyroid domain → TSH
        """
        
        DOMAIN_KEYWORDS = {
            'cardiac': {
                'en': ['heart', 'cardiac', 'chest', 'breathe', 'breathing', 'cardio', 'bp'],
                'hi': ['दिल', 'हृदय', 'सीने', 'सांस', 'कार्डिएक'],
                'bn': ['হৃদয়', 'বুক', 'শ্বাস', 'কার্ডিয়াক'],
                'hinglish': ['dil', 'heart', 'cardiac', 'chest pain']
            },
            'respiratory': {
                'en': ['lung', 'respiratory', 'asthma', 'cough', 'breathing'],
                'hi': ['फेफड़े', 'श्वसन', 'खांसी', 'सांस'],
                'bn': ['ফুসফুস', 'শ্বাসযন্ত্র', 'কাশি'],
                'hinglish': ['lung', 'asthma', 'cough']
            },
            'thyroid': {
                'en': ['thyroid', 'neck', 'metabolism', 'goiter'],
                'hi': ['थायरॉयड', 'गले', 'चयापचय'],
                'bn': ['থাইরয়েড', 'গলা'],
                'hinglish': ['thyroid', 'thayroid']
            }
        }
        
        text_lower = text.lower()
        
        for domain, keywords_by_lang in DOMAIN_KEYWORDS.items():
            keywords = keywords_by_lang.get(language, [])
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    start_pos = text_lower.find(keyword.lower())
                    return SemanticEntity(
                        entity_type=EntityType.HEALTH_DOMAIN,
                        value=domain,
                        confidence=0.75,
                        source='domain_keyword',
                        spans=[(start_pos, start_pos + len(keyword))],
                        metadata={'services': ServiceMapper.DOMAIN_SERVICES.get(domain, [])}
                    )
        
        return None


# =================================================================
# DATE & TIME EXTRACTION
# =================================================================

class TemporalExtractor:
    """Extract dates and times from text"""
    
    @staticmethod
    def recognize_date(text: str, language: str = 'en') -> Optional[SemanticEntity]:
        """
        Recognize date mentions
        
        Examples:
        - English: "tomorrow", "next Monday", "15th January"
        - Hindi: "कल", "अगले सोमवार", "15 जनवरी"
        - Bengali: "আগামীকাল", "পরের সোমবার"
        """
        
        # Relative dates
        RELATIVE_DATES = {
            'en': {
                'today': 0,
                'tomorrow': 1,
                'next day': 1,
                'day after': 2,
                'next week': 7,
                'next month': 30,
                'this week': 0,
            },
            'hi': {
                'आज': 0,
                'कल': 1,
                'अगला दिन': 1,
                'अगले दिन': 1,
                'अगला सप्ताह': 7,
                'अगला महीना': 30
            },
            'bn': {
                'আজ': 0,
                'আগামীকাল': 1,
                'পরের দিন': 1,
                'পরের সপ্তাহ': 7,
                'পরের মাস': 30
            },
            'hinglish': {
                'kal': 1,
                'aaj': 0,
                'kal': 1,
                'next day': 1
            }
        }
        
        text_lower = text.lower()
        keywords = RELATIVE_DATES.get(language, {})
        
        for keyword, days_offset in keywords.items():
            if keyword.lower() in text_lower:
                target_date = datetime.now() + timedelta(days=days_offset)
                start_pos = text_lower.find(keyword.lower())
                
                return SemanticEntity(
                    entity_type=EntityType.DATE,
                    value=keyword,
                    confidence=0.90,
                    source='relative_date',
                    spans=[(start_pos, start_pos + len(keyword))],
                    normalized_value=target_date.strftime('%Y-%m-%d')
                )
        
        # Specific dates (regex)
        date_patterns = {
            'en': r'(\d{1,2})\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)',
            'hi': r'(\d{1,2})\s*(जनवरी|फरवरी|मार्च|अप्रैल)',
            'bn': r'(\d{1,2})\s*(জানুয়ারি|ফেব্রুয়ারি|মার্চ|এপ্রিল)'
        }
        
        pattern = date_patterns.get(language)
        if pattern:
            match = re.search(pattern, text_lower, re.IGNORECASE)
            if match:
                return SemanticEntity(
                    entity_type=EntityType.DATE,
                    value=match.group(0),
                    confidence=0.85,
                    source='specific_date',
                    spans=[match.span()],
                    normalized_value='EXTRACT_TO_ISO'  # TODO: Parse to ISO date
                )
        
        return None
    
    @staticmethod
    def recognize_time(text: str, language: str = 'en') -> Optional[SemanticEntity]:
        """Recognize time mentions (10 AM, afternoon, etc.)"""
        
        TIME_PATTERNS = {
            'en': [
                (r'(\d{1,2})\s*(?:am|a\.m|a\.m\.)', 'morning'),
                (r'(\d{1,2})\s*(?:pm|p\.m|p\.m\.)', 'afternoon'),
                (r'\b(morning|afternoon|evening|night)\b', 'period')
            ],
            'hi': [
                (r'(\d{1,2})\s*बजे', 'specific'),
                (r'\b(सुबह|दोपहर|शाम|रात)\b', 'period')
            ],
            'bn': [
                (r'(\d{1,2})\s*টা', 'specific'),
                (r'\b(সকাল|দুপুর|সন্ধ্যা|রাত)\b', 'period')
            ]
        }
        
        patterns = TIME_PATTERNS.get(language, [])
        text_lower = text.lower()
        
        for pattern, time_type in patterns:
            match = re.search(pattern, text_lower, re.IGNORECASE)
            if match:
                return SemanticEntity(
                    entity_type=EntityType.TIME,
                    value=match.group(0),
                    confidence=0.80,
                    source='time_pattern',
                    spans=[match.span()],
                    metadata={'time_type': time_type}
                )
        
        return None


# =================================================================
# SEMANTIC UNDERSTANDING ENGINE
# =================================================================

class SemanticUnderstandingEngine:
    """
    Extract semantic entities from caller input
    Understand meaning, not just keywords
    """
    
    @staticmethod
    def analyze(
        text: str,
        language: str = 'en'
    ) -> Dict[str, List[SemanticEntity]]:
        """
        Full semantic analysis of caller input
        
        Returns:
        {
            'services': [SemanticEntity],
            'dates': [SemanticEntity],
            'times': [SemanticEntity],
            'health_domains': [SemanticEntity],
            'locations': [SemanticEntity],
            'patient_info': [SemanticEntity]
        }
        """
        
        entities = {
            'services': [],
            'dates': [],
            'times': [],
            'health_domains': [],
            'locations': [],
            'patient_info': []
        }
        
        # Service recognition
        service = ServiceMapper.recognize_service(text, language)
        if service:
            entities['services'].append(service)
        
        # Health domain recognition
        domain = ServiceMapper.recognize_health_domain(text, language)
        if domain:
            entities['health_domains'].append(domain)
        
        # Temporal recognition
        date = TemporalExtractor.recognize_date(text, language)
        if date:
            entities['dates'].append(date)
        
        time = TemporalExtractor.recognize_time(text, language)
        if time:
            entities['times'].append(time)
        
        return entities
    
    @staticmethod
    def answer_question(
        question: str,
        language: str = 'en',
        context: Optional[Dict] = None
    ) -> Optional[str]:
        """
        Answer information queries using semantic understanding
        
        Examples:
        Q: "What is the price of CBC?"
        A: "CBC costs ₹350. Would you like to book?"
        
        Q: "कल के लिए स्लॉट उपलब्ध हैं?"
        A: "हाँ, कल के लिए अनेक स्लॉट उपलब्ध हैं। कौन सा समय आपको सुविधाजनक है?"
        """
        
        # Analyze question
        entities = SemanticUnderstandingEngine.analyze(question, language)
        
        # Dispatch to appropriate handler
        if entities['services']:
            # Question about service
            service = entities['services'][0]
            return f"Service: {service.value}, ID: {service.service_id}"
        
        if entities['health_domains']:
            # Question about health concern
            domain = entities['health_domains'][0]
            services = domain.metadata.get('services', [])
            return f"For {domain.value} concerns, we recommend: {', '.join(services)}"
        
        if entities['dates']:
            # Question about availability on specific date
            date = entities['dates'][0]
            return f"Checking availability for {date.normalized_value}..."
        
        return None
