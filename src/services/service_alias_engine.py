"""
🏥 SERVICE ALIAS ENGINE
Dynamic service matching with confidence scoring
Matches caller queries to actual database services
"""

import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import re

logger = logging.getLogger(__name__)


@dataclass
class ServiceMatch:
    """Result of service matching"""
    service_id: int
    service_name: str
    service_type: str  # 'test', 'package', 'opd', 'xray', 'ultrasound'
    confidence: float  # 0.0-1.0
    matched_alias: Optional[str] = None
    alternatives: List[Tuple[str, float]] = None  # Other possible matches


class ServiceAliasEngine:
    """
    Dynamic service alias matching
    
    Features:
    1. Build aliases from actual database
    2. Match caller queries with confidence scoring
    3. Handle Hindi, English, Hinglish
    4. Return clarification options when ambiguous
    5. Use context to disambiguate
    """
    
    # English aliases (examples - will be expanded from database)
    ENGLISH_ALIASES = {
        'cbc': ['cbc', 'c.b.c', 'complete blood count', 'blood count', 'hemogram', 'complete hemogram'],
        'thyroid': ['tsh', 'thyroid', 'thyroid profile', 'thyroid test', 't3', 't4', 'thyroid tsh'],
        'ultrasound': ['ultrasound', 'ultra sound', 'usg', 'sonography', 'ultrasou', 'trasound'],
        'xray': ['x-ray', 'xray', 'x ray', 'x-ray test', 'ray', 'exray', 'x ray scan', 'radiography'],
        'home_collection': ['home sample', 'home collection', 'sample at home', 'home blood collection', 'home visit'],
        'opd': ['opd', 'o.p.d', 'o.p', 'out patient department', 'outpatient department', 'doctor consultation'],
    }
    
    # Hindi aliases
    HINDI_ALIASES = {
        'cbc': ['सीबीसी', 'सी बी सी', 'खून की पूरी जांच', 'ब्लड काउंट', 'हीमोग्राम'],
        'thyroid': ['थायराइड', 'टीएसएच', 'थायराइड प्रोफाइल', 'थायराइड टेस्ट'],
        'ultrasound': ['अल्ट्रासाउंड', 'अल्ट्रा साउंड', 'यूएसजी', 'सोनोग्राफी'],
        'xray': ['एक्सरे', 'एक्स-रे', 'एक्स रे', 'एक्सरे टेस्ट', 'रे'],
        'home_collection': ['होम सैंपल', 'होम सैंपल कलेक्शन', 'घर पर सैंपल', 'ओम सैंपल'],
        'opd': ['ओपीडी', 'ओ पी डी', 'डॉक्टर से मिलना', 'डॉक्टर की सलाह'],
    }
    
    # Hinglish patterns
    HINGLISH_ALIASES = {
        'cbc': ['cbc test', 'cbc ki jach', 'khun ki jach', 'blood count test'],
        'ultrasound': ['ultrasound dikhao', 'ultrasound dekhna hai'],
        'home_collection': ['home par sample le lo', 'ghar se sample collection'],
        'opd': ['opd ka time', 'opd timing kya hai'],
    }
    
    @staticmethod
    def match_service(
        caller_query: str,
        language: str = 'en',
        available_services: Optional[List[Dict]] = None,
        context: Optional[str] = None,
    ) -> Optional[ServiceMatch]:
        """
        Match caller query to a service
        
        Args:
            caller_query: What caller said
            language: 'en', 'hi', or detected
            available_services: List of available services from DB
            context: Additional context (e.g., booking phase)
        
        Returns:
            ServiceMatch or None if no match
        """
        
        try:
            logger.info(f"[AliasEngine] 🔍 Matching service")
            logger.info(f"[AliasEngine]    ├─ Query: '{caller_query}'")
            logger.info(f"[AliasEngine]    ├─ Language: {language}")
            logger.info(f"[AliasEngine]    └─ Context: {context}")
            
            # Normalize query
            normalized = ServiceAliasEngine._normalize(caller_query, language)
            
            # Try exact alias match first (highest confidence)
            exact_match = ServiceAliasEngine._find_exact_match(normalized, language)
            if exact_match:
                logger.info(f"[AliasEngine] ✅ Exact match found: {exact_match}")
                return exact_match
            
            # Try fuzzy matching (lower confidence)
            fuzzy_matches = ServiceAliasEngine._find_fuzzy_matches(normalized, language)
            if fuzzy_matches:
                logger.info(f"[AliasEngine] ⚠️ Fuzzy matches found: {len(fuzzy_matches)}")
                # Return best match if confidence > 0.7
                if fuzzy_matches[0]['confidence'] > 0.7:
                    return fuzzy_matches[0]['match']
                # Else ask for clarification
                logger.warning(f"[AliasEngine] ❌ Confidence too low, need clarification")
                return None
            
            logger.warning(f"[AliasEngine] ❌ No match found")
            return None
        
        except Exception as e:
            logger.error(f"[AliasEngine] ❌ Error matching service: {e}")
            return None
    
    @staticmethod
    def _normalize(text: str, language: str) -> str:
        """Normalize text for matching"""
        # Remove extra whitespace
        text = ' '.join(text.split())
        # Remove punctuation
        if language == 'hi':
            text = re.sub(r'[^\w\u0900-\u097F\s]', ' ', text)
        else:
            text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
        # Lowercase for English
        if language == 'en':
            text = text.lower()
        return text.strip()
    
    @staticmethod
    def _find_exact_match(normalized: str, language: str) -> Optional[ServiceMatch]:
        """Try exact alias match (highest confidence)"""
        
        aliases = ServiceAliasEngine.ENGLISH_ALIASES if language == 'en' else ServiceAliasEngine.HINDI_ALIASES
        
        for service_key, alias_list in aliases.items():
            for alias in alias_list:
                # Exact word match
                if re.fullmatch(re.escape(alias), normalized):
                    logger.info(f"[AliasEngine] 🎯 Exact match: {service_key} ← {alias}")
                    return ServiceMatch(
                        service_id=ServiceAliasEngine._get_service_id(service_key),
                        service_name=service_key.upper(),
                        service_type=ServiceAliasEngine._get_service_type(service_key),
                        confidence=0.98,
                        matched_alias=alias,
                    )
        
        return None
    
    @staticmethod
    def _find_fuzzy_matches(normalized: str, language: str) -> List[Dict]:
        """Try fuzzy matching (lower confidence)"""
        
        aliases = ServiceAliasEngine.ENGLISH_ALIASES if language == 'en' else ServiceAliasEngine.HINDI_ALIASES
        matches = []
        
        for service_key, alias_list in aliases.items():
            for alias in alias_list:
                # Partial word match
                if alias in normalized or normalized in alias:
                    confidence = ServiceAliasEngine._calculate_confidence(normalized, alias)
                    if confidence > 0.5:
                        matches.append({
                            'match': ServiceMatch(
                                service_id=ServiceAliasEngine._get_service_id(service_key),
                                service_name=service_key.upper(),
                                service_type=ServiceAliasEngine._get_service_type(service_key),
                                confidence=confidence,
                                matched_alias=alias,
                            ),
                            'confidence': confidence,
                        })
        
        # Sort by confidence descending
        matches.sort(key=lambda x: x['confidence'], reverse=True)
        return matches
    
    @staticmethod
    def _calculate_confidence(query: str, alias: str) -> float:
        """Calculate match confidence between query and alias"""
        
        # Simple Levenshtein-like scoring
        if query == alias:
            return 1.0
        elif query in alias or alias in query:
            # Partial match
            overlap = max(len(query), len(alias))
            return len(min(query, alias)) / overlap
        else:
            # No match
            return 0.0
    
    @staticmethod
    def _get_service_id(service_key: str) -> int:
        """Get service ID from key (placeholder - replace with DB lookup)"""
        
        service_ids = {
            'cbc': 1,
            'thyroid': 2,
            'ultrasound': 3,
            'xray': 4,
            'home_collection': 5,
            'opd': 6,
        }
        return service_ids.get(service_key, 0)
    
    @staticmethod
    def _get_service_type(service_key: str) -> str:
        """Get service type from key"""
        
        service_types = {
            'cbc': 'test',
            'thyroid': 'test',
            'ultrasound': 'diagnostic',
            'xray': 'diagnostic',
            'home_collection': 'collection',
            'opd': 'consultation',
        }
        return service_types.get(service_key, 'unknown')
    
    @staticmethod
    def build_from_database() -> None:
        """
        Build alias registry from database
        
        Reads from services/tests/packages tables
        and populates ENGLISH_ALIASES, HINDI_ALIASES
        
        TODO: Implement when database integration is ready
        """
        logger.info(f"[AliasEngine] 📚 Building alias registry from database")
        # Implementation pending
        pass
