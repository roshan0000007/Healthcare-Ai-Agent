"""
Test/Package Matching Service
Vector DB + MySQL lookup for test/package matching
Handles caller intent to actual test/package mapping
Supports multilingual matching (en/hi/bn)
"""

import logging
from typing import Optional, List, Dict, Any, Tuple
from difflib import SequenceMatcher
import re

from ..models import db, Test, Package, TestAlias
from ..vector_db import VectorDatabase

logger = logging.getLogger(__name__)


class ServiceMatch:
    """Result of service matching"""
    
    def __init__(self, service_type: str, service_id: int, name: str, 
                 price: float, confidence: float = 1.0, language: str = 'en'):
        self.service_type = service_type  # 'test' or 'package'
        self.service_id = service_id
        self.name = name
        self.price = price
        self.confidence = confidence
        self.language = language
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'service_type': self.service_type,
            'service_id': self.service_id,
            'name': self.name,
            'price': float(self.price),
            'confidence': self.confidence,
            'language': self.language,
        }


class TestPackageMatchingService:
    """
    Service for matching caller queries to tests/packages
    
    Features:
    - Vector DB semantic search for test/package matching
    - Fallback to keyword matching
    - Multilingual support (en/hi/bn)
    - Alias matching for common test names
    - Confidence scoring
    """
    
    @staticmethod
    def match_service(caller_query: str, tenant_id: int, language: str = 'en',
                      service_type: Optional[str] = None) -> Optional[ServiceMatch]:
        """
        Match caller's query to a test or package
        
        Args:
            caller_query: What caller asked for (e.g., "blood test", "sugar ki janch")
            tenant_id: Tenant ID
            language: Language (en/hi/bn)
            service_type: Optional filter ('test' or 'package')
        
        Returns:
            ServiceMatch object or None if no match
        """
        from ..app import app
        
        # 🔥 FIX: Wrap ALL database operations with app context
        with app.app_context():
            try:
                logger.info(f"[ServiceMatch] Matching: '{caller_query}' (lang: {language})")
                
                # Strategy 1: Try exact alias matching first (fastest)
                alias_match = TestPackageMatchingService._match_by_alias(
                    caller_query, tenant_id, language, service_type
                )
                if alias_match:
                    logger.info(f"[ServiceMatch] ✅ Alias match: {alias_match.name}")
                    return alias_match
                
                # Strategy 2: Try keyword matching
                keyword_match = TestPackageMatchingService._match_by_keyword(
                    caller_query, tenant_id, language, service_type
                )
                if keyword_match:
                    logger.info(f"[ServiceMatch] ✅ Keyword match: {keyword_match.name}")
                    return keyword_match
                
                # 🔥 FIX #6: Strategy 2.5: Try fuzzy matching for typos/variations (e.g., "Sugar Test" → "FBS/PPBS")
                fuzzy_match = TestPackageMatchingService._match_by_fuzzy(
                    caller_query, tenant_id, language, service_type
                )
                if fuzzy_match:
                    logger.info(f"[ServiceMatch] ✅ Fuzzy match: {fuzzy_match.name} (confidence: {fuzzy_match.confidence:.2f})")
                    return fuzzy_match
                
                # Strategy 3: Try vector DB semantic search
                vector_match = TestPackageMatchingService._match_by_vector(
                    caller_query, tenant_id, language, service_type
                )
                if vector_match:
                    logger.info(f"[ServiceMatch] ✅ Vector match: {vector_match.name} (confidence: {vector_match.confidence:.2f})")
                    return vector_match
                
                logger.warning(f"[ServiceMatch] ❌ No match found for: {caller_query}")
                return None
            
            except Exception as e:
                logger.error(f"[ServiceMatch] Error matching service: {e}")
                return None
    
    @staticmethod
    def _match_by_alias(caller_query: str, tenant_id: int, language: str,
                        service_type: Optional[str]) -> Optional[ServiceMatch]:
        """Match using test aliases"""
        try:
            # 🔥 FIX: Remove punctuation and special characters from caller query
            import re
            query_clean = re.sub(r'[।।\.\,\!\?]+$', '', caller_query.strip())  # Remove trailing punctuation (Hindi danda, periods, etc)
            query_lower = query_clean.lower().strip()
            
            logger.debug(f"[ServiceMatch] Alias matching: original='{caller_query}' → cleaned='{query_clean}'")
            
            # Query test aliases
            aliases = TestAlias.query.filter(
                TestAlias.lang == language,
                db.func.lower(TestAlias.alias).like(f"%{query_lower}%")
            ).all()
            
            for alias in aliases:
                test = Test.query.filter_by(
                    id=alias.test_id,
                    tenant_id=tenant_id
                ).first()
                
                if test:
                    logger.info(f"[ServiceMatch] ✅ Alias match via exact match: {alias.alias} → {test.name_en}")
                    return ServiceMatch(
                        service_type='test',
                        service_id=test.id,
                        name=test.name_en if language == 'en' else (
                            test.name_hi if language == 'hi' else test.name_bn
                        ),
                        price=float(test.price),
                        confidence=1.0,
                        language=language,
                    )
            
            # 🔥 FIX: If exact alias match fails, try partial matching with more tolerance
            # This handles cases where caller says "thyroid test" but alias is just "thyroid"
            aliases_all = TestAlias.query.filter(
                TestAlias.lang == language
            ).all()
            
            for alias in aliases_all:
                alias_lower = alias.alias.lower().strip()
                # Check if query contains the alias OR alias contains query
                if alias_lower in query_lower or query_lower in alias_lower:
                    test = Test.query.filter_by(
                        id=alias.test_id,
                        tenant_id=tenant_id
                    ).first()
                    
                    if test:
                        logger.info(f"[ServiceMatch] ✅ Alias match via partial match: query_lower='{query_lower}' matches alias='{alias_lower}'")
                        return ServiceMatch(
                            service_type='test',
                            service_id=test.id,
                            name=test.name_en if language == 'en' else (
                                test.name_hi if language == 'hi' else test.name_bn
                            ),
                            price=float(test.price),
                            confidence=0.95,
                            language=language,
                        )
            
            return None
        except Exception as e:
            logger.debug(f"[ServiceMatch] Alias matching error: {e}")
            return None
    
    @staticmethod
    def _match_by_keyword(caller_query: str, tenant_id: int, language: str,
                          service_type: Optional[str]) -> Optional[ServiceMatch]:
        """Match using keyword search"""
        try:
            # 🔥 FIX: Clean up caller query first
            import re
            query_clean = re.sub(r'[।।\.\,\!\?]+$', '', caller_query.strip())  # Remove trailing punctuation
            query_lower = query_clean.lower().strip()
            
            logger.debug(f"[ServiceMatch] Keyword matching: original='{caller_query}' → cleaned='{query_clean}'")
            
            # 🔥 PHASE 17: Comprehensive multilingual keyword mapping (English, Hindi Devanagari, Romanized Hindi, Bengali)
            keyword_mapping = {
                # ========== PACKAGES (English) ==========
                'package': 'package',
                'packages': 'package',
                'pkg': 'package',
                'checkup': 'package',
                'prohealth': 'package',
                'fullbody': 'package',
                'full body': 'package',
                'apollo': 'package',
                
                # ========== PACKAGES (Hindi Devanagari) ==========
                'पैकेज': 'package',
                'पैकेजेस': 'package',
                'चेकअप': 'package',
                'हेल्थ': 'package',
                'स्वास्थ्य': 'package',
                
                # ========== PACKAGES (Hindi Romanized) ==========
                'paket': 'package',
                'pakage': 'package',
                'check': 'package',
                'checkup': 'package',
                'health': 'package',
                
                # ========== PACKAGES (Bengali) ==========
                'প্যাকেজ': 'package',
                'চেকআপ': 'package',
                'স্বাস্থ্য': 'package',
                
                # ========== TESTS (English) ==========
                'test': 'test',
                'tests': 'test',
                'sugar': 'bs',  # Blood Sugar
                'cbc': 'cbc',   # Complete Blood Count
                'blood': 'blood_general',  # Generic blood test
                'hba1c': 'hba1c',  # HbA1c (diabetes)
                'thyroid': 'tsh',  # Thyroid
                'tsh': 'tsh',
                'lipid': 'lipid',  # Lipid profile
                'lft': 'lft',  # Liver Function
                'kft': 'kft',  # Kidney Function
                'vitamin': 'vitamin',  # Vitamin deficiency
                'urine': 'urine',  # Urinalysis
                'dengue': 'dengue',  # Dengue
                'malaria': 'malaria',  # Malaria
                'widal': 'widal',  # Widal (typhoid)
                'ecg': 'ecg',  # ECG/EKG
                'ekg': 'ecg',
                
                # ========== TESTS (Hindi Devanagari) ==========
                'शुगर': 'bs',
                'रक्त': 'blood_general',
                'सीबीसी': 'cbc',
                'ब्लड': 'blood_general',
                'एचबीए1सी': 'hba1c',
                'हेमोग्लोबिन': 'hba1c',
                'थायराइड': 'tsh',
                'टीएसएच': 'tsh',
                'लिपिड': 'lipid',
                'यकृत': 'lft',  # Liver
                'लीवर': 'lft',
                'किडनी': 'kft',
                'वृक्क': 'kft',
                'विटामिन': 'vitamin',
                'पेशाब': 'urine',
                'मूत्र': 'urine',
                'डेंगू': 'dengue',
                'मलेरिया': 'malaria',
                'विडाल': 'widal',
                'ईसीजी': 'ecg',
                'ईकेजी': 'ecg',
                'टेस्ट': 'test',
                'जांच': 'test',
                'परीक्षा': 'test',
                
                # ========== TESTS (Hindi Romanized/Transliterated) ==========
                'blood sugar': 'bs',
                'bs': 'bs',
                'cbc': 'cbc',
                'complete blood count': 'cbc',
                'hba1c': 'hba1c',
                'hemoglobin': 'hba1c',
                'thyroid test': 'tsh',
                'thyroid': 'tsh',
                'tsh': 'tsh',
                'lipid profile': 'lipid',
                'lipid': 'lipid',
                'liver function': 'lft',
                'lft': 'lft',
                'kidney function': 'kft',
                'kft': 'kft',
                'vitamin d': 'vitamin',
                'vitamin b12': 'vitamin',
                'urinalysis': 'urine',
                'urine test': 'urine',
                'dengue test': 'dengue',
                'malaria test': 'malaria',
                'widal test': 'widal',
                'electrocardiogram': 'ecg',
                'ecg': 'ecg',
                'ekg': 'ecg',
                'test': 'test',
                'janch': 'test',
                'pariksha': 'test',
                
                # ========== TESTS (Bengali) ==========
                'টেস্ট': 'test',
                'পরীক্ষা': 'test',
                'রক্ত': 'blood_general',
                'রক্তপরীক্ষা': 'blood_general',
                'সিবিসি': 'cbc',
                'এইচবিএ1সি': 'hba1c',
                'থাইরয়েড': 'tsh',
                'টিএসএইচ': 'tsh',
                'লিপিড': 'lipid',
                'যকৃত': 'lft',
                'কিডনি': 'kft',
                'ভিটামিন': 'vitamin',
                'প্রস্রাব': 'urine',
                'ডেঙ্গু': 'dengue',
                'ম্যালেরিয়া': 'malaria',
                'ইসিজি': 'ecg',
                
                # ========== REPEAT/CLARIFY (English) ==========
                'again': 'repeat',
                'repeat': 'repeat',
                'that': 'repeat',
                'same': 'repeat',
                
                # ========== REPEAT/CLARIFY (Hindi Devanagari) ==========
                'फिर': 'repeat',
                'फिरसे': 'repeat',
                'दोबारा': 'repeat',
                'वही': 'repeat',
                'पहले': 'repeat',
                
                # ========== REPEAT/CLARIFY (Hindi Romanized) ==========
                'phir': 'repeat',
                'phir se': 'repeat',
                'dobara': 'repeat',
                'wahi': 'repeat',
                'pehle': 'repeat',
                
                # ========== REPEAT/CLARIFY (Bengali) ==========
                'আবার': 'repeat',
                'সেই': 'repeat',
                'পুনরায়': 'repeat',
            }
            
            # 🔥 PHASE 17: Legacy Hindi mapping (kept for backward compatibility)
            hindi_mapping = {
                # Packages
                'सुपर': 'super',
                'executive': 'executive',
                'exec': 'executive',
                'regal': 'regal',
                'heart': 'heart',
                'child': 'child',
                'बाल': 'child',
                'हृदय': 'heart',
                # Tests
                'शुगर': 'bs',
                'ईसीजी': 'ecg',
                'ईकेजी': 'ecg',
                'थायराइड': 'tsh',
                'टीएसएच': 'tsh',
                'सीबीसी': 'cbc',
                'एचबीए1सी': 'hba1c',
                'लिपिड': 'lipid',
                'किडनी': 'kft',
                'यकृत': 'lft',
            }
            
            # 🔥 PHASE 17: Apply comprehensive keyword mapping (multilingual)
            # First check if any keyword matches directly - single token matching
            normalized_query = query_lower
            matched_category = None
            
            # Check for exact keyword match (case-insensitive, single words/phrases)
            for keyword, category in keyword_mapping.items():
                # Match as complete word or phrase
                if keyword in normalized_query or normalized_query in keyword:
                    normalized_query = category
                    matched_category = category
                    logger.debug(f"[ServiceMatch] Keyword matched: '{keyword}' → category '{category}'")
                    break
            
            # If no direct keyword match, apply legacy Hindi mapping for compatibility
            if not matched_category:
                for hindi_word, english_equiv in hindi_mapping.items():
                    if hindi_word.lower() in normalized_query:
                        normalized_query = normalized_query.replace(hindi_word.lower(), english_equiv)
                        logger.debug(f"[ServiceMatch] Hindi mapping applied: '{hindi_word}' → '{english_equiv}'")
                        break
            
            logger.debug(f"[ServiceMatch] Normalized query: '{query_lower}' → '{normalized_query}'")
            
            # 🔥 NEW: Extract only relevant words from Hindi query (remove filler words)
            # This improves matching score for queries like "मुझे सुपर पैकेज लेना है"
            hindi_fillers = {
                'मुझे', 'को', 'के', 'का', 'की', 'है', 'हो', 'हैं', 'लेना', 'करना', 'चाहिए', 
                'पैकेज', 'टेस्ट', 'बुक', 'करना', 'दो', 'लो', 'दें', 'दिजिए'
            }
            
            # Extract only non-filler words from normalized query
            normalized_words = []
            for word in normalized_query.split():
                # Skip filler words
                if word not in hindi_fillers:
                    normalized_words.append(word)
            
            filtered_query = ' '.join(normalized_words) if normalized_words else normalized_query
            logger.debug(f"[ServiceMatch] Filtered query (removed fillers): '{normalized_query}' → '{filtered_query}'")
            
            # Search tests
            if service_type in [None, 'test']:
                tests = Test.query.filter(
                    Test.tenant_id == tenant_id,
                    Test.active == True,
                ).all()
                
                # Score each test
                best_match = None
                best_score = 0
                
                for test in tests:
                    # Get name for language
                    test_name = test.name_en if language == 'en' else (
                        test.name_hi if language == 'hi' else test.name_bn
                    )
                    
                    if not test_name:
                        continue
                    
                    # Calculate match score using filtered query
                    score = TestPackageMatchingService._calculate_match_score(
                        filtered_query if filtered_query else normalized_query, test_name.lower()
                    )
                    
                    # 🔥 NEW: Also check test code (BS, CBC, TSH, ECG, etc.)
                    score_code = TestPackageMatchingService._calculate_match_score(
                        filtered_query if filtered_query else normalized_query, test.code.lower()
                    )
                    score = max(score, score_code)
                    
                    if score > best_score:
                        best_score = score
                        best_match = ServiceMatch(
                            service_type='test',
                            service_id=test.id,
                            name=test_name,
                            price=float(test.price),
                            confidence=min(best_score, 1.0),
                            language=language,
                        )
                
                # 🔥 FIX: Lower threshold from 0.5 to 0.4 to be more permissive
                # and add logging for debugging
                if best_match and best_score > 0.4:
                    logger.info(f"[ServiceMatch] ✅ Keyword match: query='{query_lower}' matched {best_match.name} (score: {best_score:.2f})")
                    return best_match
                elif best_match:
                    logger.debug(f"[ServiceMatch] Keyword search found match but score too low: {best_match.name} ({best_score:.2f} < 0.4)")
            
            # Search packages
            if service_type in [None, 'package']:
                packages = Package.query.filter(
                    Package.tenant_id == tenant_id,
                ).all()
                
                best_match = None
                best_score = 0
                
                for package in packages:
                    # 🔥 FIX: Try matching against multiple fields for packages
                    # English name
                    score1 = TestPackageMatchingService._calculate_match_score(
                        filtered_query if filtered_query else normalized_query, package.name.lower()
                    )
                    
                    # Also check package code
                    score_code = TestPackageMatchingService._calculate_match_score(
                        filtered_query if filtered_query else normalized_query, package.code.lower()
                    )
                    score1 = max(score1, score_code)
                    
                    # Hindi description (might contain package name)
                    score2 = 0
                    if package.desc_hi:
                        score2 = TestPackageMatchingService._calculate_match_score(
                            filtered_query if filtered_query else normalized_query, package.desc_hi.lower()
                        )
                    
                    # Hindi recommended (might contain package name)
                    score3 = 0
                    if package.recommended_hi:
                        score3 = TestPackageMatchingService._calculate_match_score(
                            filtered_query if filtered_query else normalized_query, package.recommended_hi.lower()
                        )
                    
                    # Take best score from all fields
                    score = max(score1, score2, score3)
                    
                    if score > best_score:
                        best_score = score
                        best_match = ServiceMatch(
                            service_type='package',
                            service_id=package.id,
                            name=package.name,
                            price=float(package.price),
                            confidence=min(best_score, 1.0),
                            language=language,
                        )
                
                # 🔥 FIX: Lower threshold for packages too
                if best_match and best_score > 0.4:
                    logger.info(f"[ServiceMatch] ✅ Keyword match: query='{filtered_query if filtered_query else normalized_query}' matched package {best_match.name} (score: {best_score:.2f})")
                    return best_match
                elif best_match:
                    logger.debug(f"[ServiceMatch] Keyword search found match but score too low: {best_match.name} ({best_score:.2f} < 0.4)")
            
            return None
        
        except Exception as e:
            logger.debug(f"[ServiceMatch] Keyword matching error: {e}")
            return None
    
    @staticmethod
    def _match_by_fuzzy(caller_query: str, tenant_id: int, language: str,
                        service_type: Optional[str]) -> Optional[ServiceMatch]:
        """
        🔥 FIX #6: Fuzzy matching for handling typos and variations
        Uses SequenceMatcher to find similar test/package names
        Handles: "Sugar Test" → "FBS/PPBS", "Thyroid" → "TSH Profile", etc.
        """
        try:
            query_lower = caller_query.lower().strip()
            best_match = None
            best_score = 0.4  # Threshold for fuzzy match (40% similarity)
            
            logger.debug(f"[ServiceMatch] Fuzzy matching: '{query_lower}'")
            
            # Get all tests for fuzzy matching
            tests = Test.query.filter_by(tenant_id=tenant_id).all()
            
            for test in tests:
                # Compare against test names in multiple languages
                test_names = [
                    test.name_en.lower() if test.name_en else '',
                    test.name_hi.lower() if test.name_hi else '',
                    test.name_bn.lower() if test.name_bn else '',
                ]
                
                for test_name in test_names:
                    if not test_name:
                        continue
                    
                    # Calculate similarity ratio using SequenceMatcher
                    similarity = SequenceMatcher(None, query_lower, test_name).ratio()
                    
                    if similarity > best_score:
                        best_score = similarity
                        best_match = (test, similarity)
                        logger.debug(f"[ServiceMatch] Fuzzy match candidate: '{query_lower}' vs '{test_name}' = {similarity:.2f}")
            
            if best_match:
                test, score = best_match
                logger.info(f"[ServiceMatch] ✅ Fuzzy match found: {test.name_en} (similarity: {score:.2f})")
                
                return ServiceMatch(
                    service_type='test',
                    service_id=test.id,
                    name=test.name_en if language == 'en' else (
                        test.name_hi if language == 'hi' else test.name_bn
                    ),
                    price=float(test.price),
                    confidence=score,  # Confidence is the similarity score
                    language=language,
                )
            
            # Also try fuzzy matching against packages
            packages = Package.query.filter_by(tenant_id=tenant_id).all()
            
            for package in packages:
                package_names = [
                    package.name_en.lower() if package.name_en else '',
                    package.name_hi.lower() if package.name_hi else '',
                    package.name_bn.lower() if package.name_bn else '',
                ]
                
                for package_name in package_names:
                    if not package_name:
                        continue
                    
                    similarity = SequenceMatcher(None, query_lower, package_name).ratio()
                    
                    if similarity > best_score:
                        best_score = similarity
                        best_match = (package, similarity, True)  # True = is_package
                        logger.debug(f"[ServiceMatch] Fuzzy match candidate (pkg): '{query_lower}' vs '{package_name}' = {similarity:.2f}")
            
            if best_match and len(best_match) == 3:
                package, score, _ = best_match
                logger.info(f"[ServiceMatch] ✅ Fuzzy match found (package): {package.name_en} (similarity: {score:.2f})")
                
                return ServiceMatch(
                    service_type='package',
                    service_id=package.id,
                    name=package.name_en if language == 'en' else (
                        package.name_hi if language == 'hi' else package.name_bn
                    ),
                    price=float(package.price),
                    confidence=score,
                    language=language,
                )
            
            logger.debug(f"[ServiceMatch] No fuzzy match found for: {query_lower}")
            return None
        
        except Exception as e:
            logger.debug(f"[ServiceMatch] Fuzzy matching error: {e}")
            return None
    
    @staticmethod
    def _match_by_vector(caller_query: str, tenant_id: int, language: str,
                         service_type: Optional[str]) -> Optional[ServiceMatch]:
        """Match using vector DB semantic search"""
        try:
            vector_db = VectorDatabase()
            if not vector_db:
                return None
            
            # Search vector DB
            results = vector_db.search(
                query=caller_query,
                tenant_id=tenant_id,
                language=language,
                top_k=5,
            )
            
            if not results:
                return None
            
            # Get top result
            top_result = results[0]
            
            # Try to match to test or package
            if top_result.get('type') == 'test':
                test = Test.query.get(top_result.get('entity_id'))
                if test:
                    return ServiceMatch(
                        service_type='test',
                        service_id=test.id,
                        name=top_result.get('text', test.name_en),
                        price=float(test.price),
                        confidence=top_result.get('score', 0.8),
                        language=language,
                    )
            
            elif top_result.get('type') == 'package':
                package = Package.query.get(top_result.get('entity_id'))
                if package:
                    return ServiceMatch(
                        service_type='package',
                        service_id=package.id,
                        name=top_result.get('text', package.name),
                        price=float(package.price),
                        confidence=top_result.get('score', 0.8),
                        language=language,
                    )
            
            return None
        
        except Exception as e:
            logger.debug(f"[ServiceMatch] Vector matching error: {e}")
            return None
    
    @staticmethod
    def _calculate_match_score(query: str, target: str) -> float:
        """
        Calculate similarity score between query and target
        Simple substring/word matching score
        
        Args:
            query: User query (lowercase)
            target: Target name (lowercase)
        
        Returns:
            Score 0-1
        """
        # 🔥 FIX: Improve matching algorithm
        
        # Exact match
        if query == target:
            return 1.0
        
        # Substring match (query is part of target or vice versa)
        if query in target or target in query:
            return 0.9
        
        # Word matching - check if any significant words match
        query_words = set(query.split())
        target_words = set(target.split())
        
        # Remove common filler words
        fillers = {'the', 'a', 'an', 'and', 'or', 'is', 'are', 'test', 'check', 'profile'}
        query_words = query_words - fillers
        target_words = target_words - fillers
        
        if not query_words or not target_words:
            # If only filler words, fall back to simple word overlap
            query_words = set(query.split())
            target_words = set(target.split())
        
        common_words = query_words & target_words
        total_words = query_words | target_words
        
        if total_words:
            score = len(common_words) / len(total_words)
            return score
        
        return 0
    
    @staticmethod
    def search_services(tenant_id: int, search_term: str, language: str = 'en',
                        limit: int = 10) -> List[ServiceMatch]:
        """
        Search for services
        
        Args:
            tenant_id: Tenant ID
            search_term: Search term
            language: Language
            limit: Max results
        
        Returns:
            List of ServiceMatch objects
        """
        try:
            matches = []
            
            # Search tests
            search_pattern = f"%{search_term.lower()}%"
            
            tests = Test.query.filter(
                Test.tenant_id == tenant_id,
                Test.active == True,
                db.or_(
                    db.func.lower(Test.name_en).like(search_pattern),
                    db.func.lower(Test.name_hi).like(search_pattern),
                    db.func.lower(Test.name_bn).like(search_pattern),
                )
            ).limit(limit // 2).all()
            
            for test in tests:
                name = test.name_en if language == 'en' else (
                    test.name_hi if language == 'hi' else test.name_bn
                )
                matches.append(ServiceMatch(
                    service_type='test',
                    service_id=test.id,
                    name=name or test.name_en,
                    price=float(test.price),
                    confidence=0.9,
                    language=language,
                ))
            
            # Search packages
            packages = Package.query.filter(
                Package.tenant_id == tenant_id,
                db.func.lower(Package.name).like(search_pattern),
            ).limit(limit // 2).all()
            
            for package in packages:
                matches.append(ServiceMatch(
                    service_type='package',
                    service_id=package.id,
                    name=package.name,
                    price=float(package.price),
                    confidence=0.9,
                    language=language,
                ))
            
            logger.info(f"[ServiceSearch] Found {len(matches)} results for: {search_term}")
            return matches[:limit]
        
        except Exception as e:
            logger.error(f"[ServiceSearch] Error searching services: {e}")
            return []


def get_test_package_matching_service() -> TestPackageMatchingService:
    """Get singleton instance"""
    return TestPackageMatchingService()
