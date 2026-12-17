"""
Service Mapping Service - Maps caller intents to healthcare service categories

Healthcare Service Categories:
1. OPD (Outpatient Department) - Doctor consultations and appointments
2. USG (Ultrasound) - Sonography/ultrasound imaging
3. Pathology - Blood tests, lab work, cultures
4. Radiology - X-rays, CT scans, MRI
5. IPD (Inpatient Department) - Bed/admission inquiries
6. General Information - Timings, fees, fasting rules, preparation
7. Emergency - Urgent medical situations

Flow:
1. Detect caller intent from text
2. Map intent to service category
3. Route to appropriate workflow handler
4. Configure service-specific prompts and data collection
"""

import logging
from typing import Optional, Tuple, List, Dict
from enum import Enum

logger = logging.getLogger(__name__)


class ServiceType(str, Enum):
    """Healthcare service categories"""
    OPD = "opd"  # Doctor/Outpatient appointments
    USG = "usg"  # Ultrasound/Sonography
    PATHOLOGY = "pathology"  # Blood tests, lab work
    RADIOLOGY = "radiology"  # X-rays, CT, MRI, ECG
    IPD = "ipd"  # Inpatient/Admission
    GENERAL_INFO = "general_info"  # Timings, fees, preparation
    EMERGENCY = "emergency"  # Urgent/emergency situations
    OTHER = "other"  # Unknown/miscellaneous


class ServiceMappingResult:
    """Result of service detection"""
    
    def __init__(self, service_type: str, confidence: float = 0.0, intent: str = ""):
        self.service_type = service_type
        self.confidence = confidence  # 0-1 scale
        self.intent = intent
        self.service_name = self._get_service_display_name(service_type)
    
    @staticmethod
    def _get_service_display_name(service_type: str) -> str:
        """Get display name for service"""
        display_names = {
            'opd': 'Doctor Appointment',
            'usg': 'Ultrasound/USG',
            'pathology': 'Blood Test & Lab Work',
            'radiology': 'X-Ray, CT, MRI & Imaging',
            'ipd': 'Inpatient/Admission',
            'general_info': 'General Information',
            'emergency': 'Emergency',
            'other': 'Other Service'
        }
        return display_names.get(service_type, 'Unknown Service')
    
    def __repr__(self):
        return f"<ServiceMapping service={self.service_type} confidence={self.confidence:.2f}>"


class ServiceMappingService:
    """
    Maps caller intent and input to healthcare service categories
    """
    
    # Service-specific keyword patterns
    SERVICE_PATTERNS = {
        ServiceType.OPD: {
            'keywords_en': [
                'doctor', 'appointment', 'consultation', 'physician', 'general practitioner',
                'specialist', 'visit', 'clinic', 'check-up', 'examine', 'doctor\'s appointment',
                'opd', 'oped', 'o.p.d', 'timing', 'hours', 'timings', 'opening hours',
                'when', 'available', 'schedule', 'operation hours'
            ],
            'keywords_hi': [
                'डॉक्टर', 'अपॉइंटमेंट', 'परामर्श', 'चिकित्सक', 'जांच', 'मिलना',
                'मुलाकात', 'क्लिनिक', 'चेकअप', 'परीक्षा', 'दर्शन', 'ओपीडी', 'समय', 'टाइमिंग',
                'खुलने का समय', 'कब खुला है'
            ],
            'keywords_bn': [
                'ডাক্তার', 'অ্যাপয়েন্টমেন্ট', 'পরামর্শ', 'চিকিৎসক', 'পরীক্ষা',
                'ক্লিনিক', 'চেক-আপ', 'পরিদর্শন', 'সাক্ষাৎ', 'সময়', 'খোলার সময়'
            ],
            'patterns': [
                r'doctor.*appointment', r'book.*doctor', r'see.*doctor',
                r'doctor.*visit', r'consultation', r'check.*up', r'check-up',
                r'opd.*timing', r'opd.*hours', r'opd.*time', r'oped.*timing',
                r'o\.p\.d.*timing', r'o\.p\.d.*hours', r'outpatient.*hours',
                r'when.*opd.*open', r'opd.*available'
            ]
        },
        ServiceType.USG: {
            'keywords_en': [
                'ultrasound', 'usg', 'sonography', 'sonogram', 'scan', 'ultrasonic',
                'abdomen', 'pregnancy', 'obstetric', 'cardiac'
            ],
            'keywords_hi': [
                'अल्ट्रासाउंड', 'यूएसजी', 'सोनोग्राफी', 'स्कैन', 'पेट', 'गर्भावस्था',
                'दिल', 'हृदय', 'सोनोग्राम'
            ],
            'keywords_bn': [
                'আল্ট্রাসাউন্ড', 'ইউএসজি', 'সোনোগ্রাফি', 'স্ক্যান', 'পেট', 'গর্ভাবস্থা',
                'হৃদয়', 'সোনোগ্রাম'
            ],
            'patterns': [
                r'ultrasound', r'usg', r'sonography', r'scan.*abdomen',
                r'pregnancy.*scan', r'obstetric'
            ]
        },
        ServiceType.PATHOLOGY: {
            'keywords_en': [
                'blood test', 'blood work', 'lab test', 'pathology', 'cbc', 'tsh',
                'glucose', 'thyroid', 'lipid', 'culture', 'biopsy', 'sample',
                'test kit', 'report', 'result', 'analysis'
            ],
            'keywords_hi': [
                'खून', 'रक्त परीक्षण', 'टेस्ट', 'लैब', 'पैथोलॉजी', 'सीबीसी',
                'थायराइड', 'ग्लूकोस', 'नमूना', 'रिपोर्ट', 'विश्लेषण',
                'ब्लड टेस्ट', 'खून की जांच', 'खून टेस्ट', 'रक्त जांच', 'शुगर टेस्ट',
                'लैब टेस्ट', 'जांच', 'ब्लड वर्क', 'रक्त परीक्षण'
            ],
            'keywords_bn': [
                'রক্ত পরীক্ষা', 'টেস্ট', 'ল্যাব', 'পরীক্ষা', 'নমুনা',
                'রিপোর্ট', 'বিশ্লেষণ', 'সংস্কৃতি'
            ],
            'patterns': [
                r'blood.*test', r'blood.*work', r'lab.*test', r'pathology',
                r'cbc|tsh|glucose|thyroid', r'sample.*collection'
            ]
        },
        ServiceType.RADIOLOGY: {
            'keywords_en': [
                'x-ray', 'xray', 'ct scan', 'mri', 'ecg', 'ekg', 'imaging',
                'radiography', 'radiological', 'chest', 'spine', 'bone'
            ],
            'keywords_hi': [
                'एक्स-रे', 'सीटी स्कैन', 'एमआरआई', 'ईसीजी', 'इमेजिंग',
                'रेडियोलॉजी', 'छाती', 'रीढ़'
            ],
            'keywords_bn': [
                'এক্স-রে', 'সিটি স্ক্যান', 'এমআরআই', 'ইসিজি', 'ইমেজিং',
                'রেডিওলজি', 'বুক', 'মেরুদণ্ড'
            ],
            'patterns': [
                r'x-ray|xray', r'ct scan', r'mri', r'ecg|ekg', r'imaging',
                r'chest.*x-ray', r'spine.*mri'
            ]
        },
        ServiceType.IPD: {
            'keywords_en': [
                'inpatient', 'admission', 'bed', 'ward', 'icu', 'hospitalization',
                'hospital', 'nursing home', 'stay', 'admitted', 'surgery'
            ],
            'keywords_hi': [
                'अंतरंग', 'दाखिला', 'बिस्तर', 'वार्ड', 'आईसीयू', 'अस्पताल',
                'नर्सिंग होम', 'सर्जरी', 'भर्ती'
            ],
            'keywords_bn': [
                'অন্তর্রোগী', 'ভর্তি', 'বিছানা', 'ওয়ার্ড', 'আইসিইউ', 'হাসপাতাল',
                'নার্সিং হোম', 'অস্ত্রোপচার', 'থাকা'
            ],
            'patterns': [
                r'inpatient', r'admission', r'hospital.*bed', r'icu',
                r'nursing.*home', r'surgery|operation'
            ]
        },
        ServiceType.GENERAL_INFO: {
            'keywords_en': [
                'timing', 'hours', 'opening', 'closing', 'fee', 'price', 'cost',
                'fasting', 'preparation', 'preparation rules', 'diet', 'dress code',
                'address', 'location', 'directions', 'phone', 'contact'
            ],
            'keywords_hi': [
                'समय', 'घंटे', 'खोलना', 'बंद करना', 'फीस', 'मूल्य', 'लागत',
                'खाली पेट', 'तैयारी', 'भोजन', 'पता', 'स्थान', 'संपर्क'
            ],
            'keywords_bn': [
                'সময়', 'ঘন্টা', 'খোলা', 'বন্ধ', 'ফি', 'মূল্য', 'খরচ',
                'উপবাস', 'প্রস্তুতি', 'খাদ্য', 'ঠিকানা', 'অবস্থান', 'যোগাযোগ'
            ],
            'patterns': [
                r'timing|hours|opening', r'fee|price|cost', r'fasting|diet',
                r'address|location|directions', r'preparation|ready'
            ]
        },
        ServiceType.EMERGENCY: {
            'keywords_en': [
                'emergency', 'urgent', 'ambulance', 'sos', 'help', 'critical',
                'chest pain', 'breathing', 'difficulty', 'severe', 'bleed',
                'accident', 'injury', 'unconscious', 'collapsed', '911'
            ],
            'keywords_hi': [
                'आपातकाल', 'तुरंत', 'एम्बुलेंस', 'सोस', 'मदद', 'गंभीर',
                'सीने में दर्द', 'सांस', 'कठिनाई', 'भारी', 'रक्तस्राव',
                'दुर्घटना', 'चोट', 'बेहोश'
            ],
            'keywords_bn': [
                'জরুরি', 'জরুরীতা', 'অ্যাম্বুলেন্স', 'সাহায্য', 'গুরুতর',
                'বুকে ব্যথা', 'শ্বাস', 'কঠিনতা', 'দুর্ঘটনা', 'আঘাত',
                'অজ্ঞান', 'পড়ে যাওয়া'
            ],
            'patterns': [
                r'emergency|urgent|911', r'ambulance|sos|help', r'chest.*pain',
                r'breathing.*difficult', r'bleed|bleeding', r'accident|injury',
                r'unconscious|collapsed|critical'
            ]
        }
    }
    
    @staticmethod
    def detect_service(caller_input: str, language: str = 'en') -> ServiceMappingResult:
        """
        Detect healthcare service from caller input
        
        Args:
            caller_input: Caller's transcribed text
            language: Caller's language (en, hi, bn)
        
        Returns:
            ServiceMappingResult with detected service and confidence
        """
        try:
            if not caller_input or len(caller_input.strip()) == 0:
                logger.warning("[ServiceMapping] ⚠️ Empty input, cannot detect service")
                return ServiceMappingResult(ServiceType.OTHER, confidence=0.0)
            
            # Calculate scores for each service
            scores: Dict[str, float] = {service.value: 0.0 for service in ServiceType}
            
            text_lower = caller_input.lower().strip()
            
            # Scan patterns for each service
            for service_type in ServiceType:
                if service_type == ServiceType.OTHER:
                    continue
                
                patterns = ServiceMappingService.SERVICE_PATTERNS.get(service_type, {})
                
                # Get language-specific keywords
                lang_key = f'keywords_{language}'
                if lang_key in patterns:
                    keywords = patterns[lang_key]
                    for keyword in keywords:
                        if keyword.lower() in caller_input.lower():
                            scores[service_type.value] += 1.0
                
                # Also check English keywords as fallback
                if language != 'en' and 'keywords_en' in patterns:
                    keywords = patterns['keywords_en']
                    for keyword in keywords:
                        if keyword.lower() in text_lower:
                            scores[service_type.value] += 0.5
                
                # Check regex patterns
                if 'patterns' in patterns:
                    import re
                    for pattern in patterns['patterns']:
                        if re.search(pattern, text_lower, re.IGNORECASE):
                            scores[service_type.value] += 2.0
            
            # Determine winner
            detected_service = max(scores, key=scores.get)
            max_score = scores[detected_service]
            
            # Calculate confidence
            total_score = sum(scores.values())
            if total_score > 0:
                confidence = max_score / total_score
            else:
                confidence = 0.0
            
            # If confidence too low, return OTHER
            if confidence < 0.3:
                detected_service = ServiceType.OTHER
                confidence = 0.0
            
            logger.info(f"[ServiceMapping] 🏥 Service detection for: '{caller_input[:50]}...'")
            logger.info(f"[ServiceMapping]    ├─ Language: {language}")
            logger.info(f"[ServiceMapping]    ├─ Scores: {dict(sorted([(k, v) for k, v in scores.items() if v > 0], key=lambda x: x[1], reverse=True))}")
            logger.info(f"[ServiceMapping]    └─ Detected: {detected_service} (confidence: {confidence:.2f})")
            
            return ServiceMappingResult(
                service_type=detected_service,
                confidence=confidence,
                intent='service_inquiry'
            )
        
        except Exception as e:
            logger.error(f"[ServiceMapping] ❌ Error detecting service: {e}")
            return ServiceMappingResult(ServiceType.OTHER, confidence=0.0)
    
    @staticmethod
    def get_service_specific_prompts(service_type: str, language: str = 'en') -> Dict[str, str]:
        """
        Get service-specific prompts and messages
        
        Args:
            service_type: Service type (e.g., 'pathology', 'radiology')
            language: Language code (en, hi, bn)
        
        Returns:
            Dictionary with service-specific prompts
        """
        try:
            prompts = {
                'greeting': '',
                'service_confirmation': '',
                'info_request': '',
                'booking_start': '',
                'clinical_readiness': '',
                'confirmation': '',
                'escalation': '',
            }
            
            if language == 'hi':
                prompts_dict = {
                    ServiceType.OPD: {
                        'greeting': 'नमस्ते! डॉक्टर से मिलने के लिए अपॉइंटमेंट बुक करना चाहते हैं?',
                        'service_confirmation': 'तो आप डॉक्टर परामर्श के लिए अपॉइंटमेंट बुक करना चाहते हैं?',
                        'booking_start': 'बहुत अच्छा! डॉक्टर अपॉइंटमेंट बुक करने में आपकी मदद करूंगा।',
                        'clinical_readiness': 'क्या आपके पास कोई चिकित्सा रिपोर्ट या प्रिस्क्रिप्शन है?',
                        'escalation': 'कृपया हमारी टीम से बात करने के लिए प्रतीक्षा करें।'
                    },
                    ServiceType.PATHOLOGY: {
                        'greeting': 'नमस्ते! रक्त परीक्षण बुक करना चाहते हैं?',
                        'service_confirmation': 'तो आप रक्त परीक्षण बुक करना चाहते हैं?',
                        'booking_start': 'बहुत अच्छा! आपके परीक्षण बुक करने में मदद करूंगा।',
                        'clinical_readiness': 'क्या आप खाली पेट आ रहे हैं?',
                        'escalation': 'हमारी टीम आपकी सहायता करेगी।'
                    },
                    ServiceType.RADIOLOGY: {
                        'greeting': 'नमस्ते! इमेजिंग स्कैन बुक करना चाहते हैं?',
                        'service_confirmation': 'तो आप एक्स-रे, सीटी या एमआरआई स्कैन बुक करना चाहते हैं?',
                        'booking_start': 'अच्छा! आपके स्कैन बुक करने में मदद करूंगा।',
                        'clinical_readiness': 'क्या आपके पास कोई धातु प्रत्यारोपण है?',
                        'escalation': 'कृपया हमारी टीम से संपर्क करें।'
                    },
                    ServiceType.EMERGENCY: {
                        'escalation': 'यह आपातकाल है! मैं तुरंत आपको हमारी टीम से जोड़ रहा हूं।'
                    },
                }
            elif language == 'bn':
                prompts_dict = {
                    ServiceType.OPD: {
                        'greeting': 'স্বাগতম! ডাক্তারের সাথে দেখা করার জন্য অ্যাপয়েন্টমেন্ট বুক করতে চান?',
                        'service_confirmation': 'তাই আপনি ডাক্তার পরামর্শের জন্য অ্যাপয়েন্টমেন্ট বুক করতে চান?',
                        'booking_start': 'চমৎকার! ডাক্তারের অ্যাপয়েন্টমেন্ট বুক করতে আপনাকে সাহায্য করব।',
                        'clinical_readiness': 'আপনার কাছে কোনো চিকিৎসা রিপোর্ট বা প্রেসক্রিপশন আছে?',
                        'escalation': 'আমাদের টিমের সাথে কথা বলার জন্য অপেক্ষা করুন।'
                    },
                    ServiceType.PATHOLOGY: {
                        'greeting': 'স্বাগতম! রক্ত পরীক্ষা বুক করতে চান?',
                        'service_confirmation': 'তাই আপনি রক্ত পরীক্ষা বুক করতে চান?',
                        'booking_start': 'চমৎকার! আপনার পরীক্ষা বুক করতে সাহায্য করব।',
                        'clinical_readiness': 'আপনি খালি পেটে আসছেন?',
                        'escalation': 'আমাদের টিম আপনাকে সহায়তা করবে।'
                    },
                    ServiceType.EMERGENCY: {
                        'escalation': 'এটি জরুরি! আমি আপনাকে আমাদের টিমের সাথে সংযুক্ত করছি।'
                    },
                }
            else:  # English
                prompts_dict = {
                    ServiceType.OPD: {
                        'greeting': 'Hello! Would you like to book an appointment with a doctor?',
                        'service_confirmation': 'So you want to book a doctor consultation appointment?',
                        'booking_start': 'Great! I\'ll help you book a doctor appointment.',
                        'clinical_readiness': 'Do you have any medical reports or prescriptions?',
                        'escalation': 'Please wait while I connect you with our team.'
                    },
                    ServiceType.PATHOLOGY: {
                        'greeting': 'Hello! Would you like to book a blood test?',
                        'service_confirmation': 'So you want to book a blood test?',
                        'booking_start': 'Great! I\'ll help you book your tests.',
                        'clinical_readiness': 'Will you be coming fasting?',
                        'escalation': 'Our team will assist you shortly.'
                    },
                    ServiceType.RADIOLOGY: {
                        'greeting': 'Hello! Would you like to book an imaging scan?',
                        'service_confirmation': 'So you want to book an X-ray, CT, or MRI scan?',
                        'booking_start': 'Great! I\'ll help you book your scan.',
                        'clinical_readiness': 'Do you have any metallic implants?',
                        'escalation': 'Please contact our team for further assistance.'
                    },
                    ServiceType.EMERGENCY: {
                        'escalation': 'This is an emergency! I\'m connecting you with our team immediately.'
                    },
                }
            
            # Get service-specific prompts or use defaults
            service_prompts = prompts_dict.get(service_type, {})
            prompts.update(service_prompts)
            
            logger.info(f"[ServiceMapping] 📋 Service prompts loaded: {service_type} ({language})")
            return prompts
        
        except Exception as e:
            logger.error(f"[ServiceMapping] ❌ Error getting service prompts: {e}")
            return prompts
    
    @staticmethod
    def is_emergency(caller_input: str) -> bool:
        """
        Check if caller describes an emergency situation
        
        Args:
            caller_input: Caller's text
        
        Returns:
            True if emergency detected, False otherwise
        """
        emergency_result = ServiceMappingService.detect_service(caller_input)
        return emergency_result.service_type == ServiceType.EMERGENCY


def get_service_mapping_service() -> ServiceMappingService:
    """Get singleton instance"""
    return ServiceMappingService()
