"""
PHASE 5: Vector Database Integration for Semantic Search
Provides semantic similarity matching for services, packages, and health conditions
"""

from typing import List, Dict, Optional
import logging

logger = logging.getLogger(__name__)


class SemanticVectorSearch:
    """
    Query Vector DB for semantic understanding
    
    Used when:
    1. Keyword matching fails
    2. Semantic similarity needed (e.g., "heart health" → cardiac packages)
    3. Multilingual search (search in one language, return results in another)
    4. Service mapping from loose descriptions
    
    Example:
    Query: "I need a heart health check"
    Result: [
        {service: 'ECG', confidence: 0.92, service_id: 3},
        {service: 'Cardiac_package', confidence: 0.88},
        {service: 'TSH', confidence: 0.70}
    ]
    """
    
    # Mock Vector DB for development (replace with actual DB integration)
    # In production, integrate with existing vector_db module
    MOCK_SERVICE_VECTORS = {
        'CBC': {
            'id': 1,
            'names': {
                'en': 'Complete Blood Count - blood examination test',
                'hi': 'पूर्ण रक्त गणना - रक्त परीक्षण',
                'bn': 'সম্পূর্ণ রক্ত গণনা - রক্ত পরীক্ষা'
            },
            'related_keywords': ['blood', 'count', 'hemoglobin', 'rbc', 'wbc'],
            'related_conditions': ['anemia', 'infection', 'general_checkup']
        },
        'ECG': {
            'id': 3,
            'names': {
                'en': 'Electrocardiogram - heart health test',
                'hi': 'इलेक्ट्रोकार्डियोग्राम - दिल की जांच',
                'bn': 'ইলেকট্রোকার্ডিওগ্রাম - হৃদয় পরীক্ষা'
            },
            'related_keywords': ['heart', 'cardiac', 'chest', 'ecg', 'ekg'],
            'related_conditions': ['heart_disease', 'chest_pain', 'arrhythmia']
        },
        'TSH': {
            'id': 2,
            'names': {
                'en': 'Thyroid Stimulating Hormone - thyroid function test',
                'hi': 'थायरॉयड स्टिमुलेटिंग हार्मोन - थायरॉयड टेस्ट',
                'bn': 'থাইরয়েড স্টিমুলেটিং হরমোন - থাইরয়েড পরীক্ষা'
            },
            'related_keywords': ['thyroid', 'tsh', 'hormone', 'metabolism'],
            'related_conditions': ['hypothyroidism', 'hyperthyroidism', 'weight_gain']
        },
        'ULTRASOUND': {
            'id': 4,
            'names': {
                'en': 'Ultrasound Imaging - USG imaging test',
                'hi': 'अल्ट्रासाउंड इमेजिंग - यूएसजी स्कैन',
                'bn': 'আল্ট্রাসাউন্ড ইমেজিং - ইউএসজি স্ক্যান'
            },
            'related_keywords': ['ultrasound', 'usg', 'scan', 'imaging', 'sonography'],
            'related_conditions': ['pregnancy', 'organ_check', 'general_imaging']
        },
        'XRAY': {
            'id': 5,
            'names': {
                'en': 'X-ray Imaging - chest or bone imaging',
                'hi': 'एक्स-रे इमेजिंग - छाती या हड्डी की जांच',
                'bn': 'এক্স-রে ইমেজিং - বুক বা হাড় পরীক্ষা'
            },
            'related_keywords': ['xray', 'radiography', 'chest', 'imaging'],
            'related_conditions': ['chest_pain', 'fracture', 'infection']
        }
    }
    
    @staticmethod
    async def search_services(
        query: str,
        language: str = 'en',
        n_results: int = 5
    ) -> List[Dict]:
        """
        Semantic search for services
        
        Args:
            query: User's description (e.g., "heart health check", "blood examination")
            language: Language code (en, hi, bn)
            n_results: Number of results to return
        
        Returns:
            List of matching services with confidence scores:
            [
                {service: 'ECG', service_id: 3, confidence: 0.92, reason: 'keyword_match'},
                {service: 'TSH', service_id: 2, confidence: 0.70, reason: 'related_condition'}
            ]
        
        Example:
            results = await SemanticVectorSearch.search_services(
                "I need a heart health check",
                language='en'
            )
        """
        
        query_lower = query.lower()
        scored_services = []
        
        # Score each service against query
        for service_code, service_data in SemanticVectorSearch.MOCK_SERVICE_VECTORS.items():
            score = SemanticVectorSearch._calculate_similarity(
                query_lower,
                service_data,
                language
            )
            
            if score > 0.3:  # Only include if somewhat relevant
                scored_services.append({
                    'service': service_code,
                    'service_id': service_data['id'],
                    'confidence': score,
                    'reason': SemanticVectorSearch._get_match_reason(query_lower, service_data)
                })
        
        # Sort by confidence descending
        scored_services.sort(key=lambda x: x['confidence'], reverse=True)
        
        return scored_services[:n_results]
    
    @staticmethod
    async def search_packages(
        health_concern: str,
        language: str = 'en',
        n_results: int = 5
    ) -> List[Dict]:
        """
        Semantic search for packages matching health concern
        
        Args:
            health_concern: User's health concern (e.g., "thyroid issue", "heart problem")
            language: Language code
            n_results: Number of results to return
        
        Returns:
            List of matching packages with recommendations
        
        Example:
            results = await SemanticVectorSearch.search_packages(
                "thyroid issue",
                language='hi'
            )
        """
        
        health_concern_lower = health_concern.lower()
        matched_services = []
        
        # Find services related to health concern
        for service_code, service_data in SemanticVectorSearch.MOCK_SERVICE_VECTORS.items():
            # Check if concern matches any related condition
            for condition in service_data.get('related_conditions', []):
                if condition.replace('_', ' ') in health_concern_lower:
                    matched_services.append({
                        'service': service_code,
                        'service_id': service_data['id'],
                        'relevance': 0.90
                    })
                    break
            
            # Also check keyword match
            if any(keyword in health_concern_lower for keyword in service_data.get('related_keywords', [])):
                if not any(s['service'] == service_code for s in matched_services):
                    matched_services.append({
                        'service': service_code,
                        'service_id': service_data['id'],
                        'relevance': 0.70
                    })
        
        # Sort by relevance
        matched_services.sort(key=lambda x: x['relevance'], reverse=True)
        
        return matched_services[:n_results]
    
    @staticmethod
    async def translate_to_service_id(
        service_description: str,
        language: str = 'en'
    ) -> Optional[int]:
        """
        Map service description to database service ID
        
        Args:
            service_description: Description of service (e.g., "heart health check", "blood test")
            language: Language code
        
        Returns:
            Service ID if found, None otherwise
        
        Example:
            service_id = await SemanticVectorSearch.translate_to_service_id(
                "heart health check",
                language='en'
            )
            # Returns: 3 (ECG service ID)
        """
        
        # First try exact alias match (fast)
        from .entity_recognizer import ServiceMapper
        entity = ServiceMapper.recognize_service(service_description, language)
        if entity:
            return entity.service_id
        
        # Otherwise use semantic search
        results = await SemanticVectorSearch.search_services(
            service_description, language, n_results=1
        )
        
        if results and results[0]['confidence'] > 0.80:
            return results[0]['service_id']
        
        return None
    
    @staticmethod
    def _calculate_similarity(
        query: str,
        service_data: Dict,
        language: str
    ) -> float:
        """
        Calculate similarity between query and service
        
        Score components:
        1. Keyword match (high confidence)
        2. Related condition match (medium confidence)
        3. Name/description match (low confidence)
        """
        
        score = 0.0
        
        # Component 1: Keyword match
        for keyword in service_data.get('related_keywords', []):
            if keyword.lower() in query:
                score += 0.5
                break  # Only count once
        
        # Component 2: Condition match
        for condition in service_data.get('related_conditions', []):
            if condition.replace('_', ' ') in query:
                score += 0.3
                break
        
        # Component 3: Name/description match
        service_names = service_data.get('names', {})
        name_text = service_names.get(language, '')
        if name_text.lower() in query or any(
            word in query for word in name_text.lower().split()
        ):
            score += 0.2
        
        # Normalize to 0-1 range
        return min(score, 1.0)
    
    @staticmethod
    def _get_match_reason(query: str, service_data: Dict) -> str:
        """Explain why service matched the query"""
        
        # Check which component matched
        for keyword in service_data.get('related_keywords', []):
            if keyword.lower() in query:
                return f'keyword_match: {keyword}'
        
        for condition in service_data.get('related_conditions', []):
            if condition.replace('_', ' ') in query:
                return f'condition_match: {condition}'
        
        return 'general_relevance'
    
    @staticmethod
    async def get_service_details(service_code: str, language: str = 'en') -> Optional[Dict]:
        """
        Get detailed information about a service
        
        Args:
            service_code: Service code (e.g., 'CBC', 'ECG')
            language: Language code
        
        Returns:
            Service details dictionary
        """
        
        service_data = SemanticVectorSearch.MOCK_SERVICE_VECTORS.get(service_code)
        if not service_data:
            return None
        
        return {
            'service_code': service_code,
            'service_id': service_data['id'],
            'name': service_data['names'].get(language, service_data['names'].get('en', '')),
            'keywords': service_data.get('related_keywords', []),
            'conditions': service_data.get('related_conditions', [])
        }
    
    @staticmethod
    async def search_multilingual(
        query: str,
        source_language: str,
        target_language: str = 'en'
    ) -> List[Dict]:
        """
        Search in one language, return results in another
        
        Args:
            query: User's query in source language
            source_language: Language of query
            target_language: Desired output language
        
        Returns:
            Results with descriptions in target language
        
        Example:
            # User speaks Hindi, we respond in English
            results = await SemanticVectorSearch.search_multilingual(
                "दिल की जांच",
                source_language='hi',
                target_language='en'
            )
        """
        
        # Search in source language
        results = await SemanticVectorSearch.search_services(
            query,
            language=source_language,
            n_results=5
        )
        
        # Translate results to target language
        for result in results:
            service_code = result['service']
            service_data = SemanticVectorSearch.MOCK_SERVICE_VECTORS.get(service_code)
            if service_data:
                result['name_target_language'] = service_data['names'].get(
                    target_language,
                    service_data['names'].get('en', '')
                )
        
        return results
