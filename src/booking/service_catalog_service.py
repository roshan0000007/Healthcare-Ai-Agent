"""
Service Catalog Service - Match tests/packages against database

Handles:
- Test matching by name, alias, and partial matches
- Package matching
- Scoring and confidence calculation
- Multilingual support for service names
"""

import logging
import re
from typing import Optional, List, Tuple, Dict, Any
from difflib import SequenceMatcher

from ..core.connection_pool import get_db_connection

logger = logging.getLogger(__name__)


class ServiceMatch:
    """Represents a matched service (test or package)"""
    
    def __init__(
        self,
        service_id: int,
        service_type: str,  # 'test' or 'package'
        name: str,
        price: float,
        confidence: float,
        match_type: str,  # 'exact', 'partial', 'alias', 'fuzzy'
    ):
        self.service_id = service_id
        self.service_type = service_type
        self.name = name
        self.price = price
        self.confidence = confidence
        self.match_type = match_type
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.service_id,
            "type": self.service_type,
            "name": self.name,
            "price": self.price,
            "confidence": self.confidence,
            "match_type": self.match_type,
        }


class ServiceCatalogService:
    """Service for matching tests and packages"""
    
    @staticmethod
    def find_service(
        service_query: str,
        tenant_id: int,
        language: str = "en",
    ) -> Tuple[Optional[ServiceMatch], Optional[str]]:
        """
        Find a test or package matching the caller's query
        
        Attempts matching in this order:
        1. Exact match by name
        2. Alias match (test_aliases table)
        3. Partial match by string similarity
        4. Fuzzy match
        
        Args:
            service_query: What caller said (e.g., "blood test", "कंप्लीट ब्लड काउंट")
            tenant_id: Tenant ID
            language: Language code (en, hi)
        
        Returns:
            Tuple of (ServiceMatch if found, error_message if not found)
        """
        logger.info(f"[ServiceCatalog] Finding service: '{service_query}' (language: {language})")
        
        if not service_query or len(service_query.strip()) == 0:
            return None, "Service query is empty"
        
        query_lower = service_query.lower().strip()
        
        # 1. Try exact match first
        match = ServiceCatalogService._find_exact_match(query_lower, tenant_id, language)
        if match:
            logger.info(f"[ServiceCatalog] ✅ Exact match: {match.name}")
            return match, None
        
        # 2. Try alias match
        match = ServiceCatalogService._find_alias_match(query_lower, tenant_id, language)
        if match:
            logger.info(f"[ServiceCatalog] ✅ Alias match: {match.name}")
            return match, None
        
        # 3. Try partial match (string similarity)
        match = ServiceCatalogService._find_partial_match(query_lower, tenant_id, language)
        if match:
            logger.info(f"[ServiceCatalog] ✅ Partial match: {match.name} (confidence: {match.confidence:.2f})")
            return match, None
        
        # 4. Try fuzzy match as last resort
        match = ServiceCatalogService._find_fuzzy_match(query_lower, tenant_id, language)
        if match:
            logger.info(f"[ServiceCatalog] ✅ Fuzzy match: {match.name} (confidence: {match.confidence:.2f})")
            return match, None
        
        logger.warning(f"[ServiceCatalog] ⚠️ No match found for: {service_query}")
        return None, f"Service '{service_query}' not found in catalog"
    
    # ================================================================
    # EXACT MATCH
    # ================================================================
    
    @staticmethod
    def _find_exact_match(
        query_lower: str,
        tenant_id: int,
        language: str,
    ) -> Optional[ServiceMatch]:
        """Find exact match by test/package name"""
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Check tests first
            lang_col = f"name_{language}" if language != "en" else "name_en"
            
            test_query = f"""
                SELECT id, '{language}', {lang_col}, price, 'exact', 'test'
                FROM tests
                WHERE tenant_id = %s AND active = TRUE
                  AND LOWER({lang_col}) = %s
                LIMIT 1
            """
            
            cursor.execute(test_query, (tenant_id, query_lower))
            result = cursor.fetchone()
            
            if result:
                match = ServiceMatch(
                    service_id=result[0],
                    service_type="test",
                    name=result[2],
                    price=float(result[3]),
                    confidence=0.99,
                    match_type="exact",
                )
                cursor.close()
                conn.close()
                return match
            
            # Check packages
            package_query = f"""
                SELECT id, '{language}', {lang_col}, price, 'exact', 'package'
                FROM packages
                WHERE tenant_id = %s AND active = TRUE
                  AND LOWER({lang_col}) = %s
                LIMIT 1
            """
            
            cursor.execute(package_query, (tenant_id, query_lower))
            result = cursor.fetchone()
            
            if result:
                match = ServiceMatch(
                    service_id=result[0],
                    service_type="package",
                    name=result[2],
                    price=float(result[3]),
                    confidence=0.99,
                    match_type="exact",
                )
                cursor.close()
                conn.close()
                return match
            
            cursor.close()
            conn.close()
            return None
        
        except Exception as e:
            logger.error(f"[ServiceCatalog] Error in exact match: {e}", exc_info=True)
            return None
    
    # ================================================================
    # ALIAS MATCH
    # ================================================================
    
    @staticmethod
    def _find_alias_match(
        query_lower: str,
        tenant_id: int,
        language: str,
    ) -> Optional[ServiceMatch]:
        """Find match by test alias"""
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            lang_col = f"alias_{language}" if language != "en" else "alias_en"
            
            # Join test_aliases with tests
            query = f"""
                SELECT t.id, t.name_en, t.price, 'alias', 'test'
                FROM tests t
                JOIN test_aliases ta ON t.id = ta.test_id
                WHERE t.tenant_id = %s AND t.active = TRUE
                  AND LOWER(ta.{lang_col}) = %s
                LIMIT 1
            """
            
            cursor.execute(query, (tenant_id, query_lower))
            result = cursor.fetchone()
            
            if result:
                match = ServiceMatch(
                    service_id=result[0],
                    service_type="test",
                    name=result[1],
                    price=float(result[2]),
                    confidence=0.95,
                    match_type="alias",
                )
                cursor.close()
                conn.close()
                return match
            
            cursor.close()
            conn.close()
            return None
        
        except Exception as e:
            logger.error(f"[ServiceCatalog] Error in alias match: {e}", exc_info=True)
            return None
    
    # ================================================================
    # PARTIAL MATCH
    # ================================================================
    
    @staticmethod
    def _find_partial_match(
        query_lower: str,
        tenant_id: int,
        language: str,
    ) -> Optional[ServiceMatch]:
        """Find match by string similarity/partial matching"""
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            lang_col = f"name_{language}" if language != "en" else "name_en"
            
            # Get all tests and packages for this tenant
            test_query = f"""
                SELECT id, {lang_col}, price, 'test'
                FROM tests
                WHERE tenant_id = %s AND active = TRUE
            """
            
            cursor.execute(test_query, (tenant_id,))
            tests = cursor.fetchall()
            
            package_query = f"""
                SELECT id, {lang_col}, price, 'package'
                FROM packages
                WHERE tenant_id = %s AND active = TRUE
            """
            
            cursor.execute(package_query, (tenant_id,))
            packages = cursor.fetchall()
            
            cursor.close()
            conn.close()
            
            # Score all candidates
            best_match = None
            best_score = 0.0
            
            for item in tests + packages:
                service_id, name, price, service_type = item
                
                # Calculate similarity ratio
                ratio = SequenceMatcher(None, query_lower, name.lower()).ratio()
                
                # Boost score if query is contained in name
                if query_lower in name.lower():
                    ratio = min(ratio + 0.2, 1.0)
                
                # Only consider matches above 0.6 threshold
                if ratio > 0.6 and ratio > best_score:
                    best_score = ratio
                    best_match = ServiceMatch(
                        service_id=service_id,
                        service_type=service_type,
                        name=name,
                        price=float(price),
                        confidence=ratio,
                        match_type="partial",
                    )
            
            return best_match
        
        except Exception as e:
            logger.error(f"[ServiceCatalog] Error in partial match: {e}", exc_info=True)
            return None
    
    # ================================================================
    # FUZZY MATCH
    # ================================================================
    
    @staticmethod
    def _find_fuzzy_match(
        query_lower: str,
        tenant_id: int,
        language: str,
    ) -> Optional[ServiceMatch]:
        """Find match using fuzzy matching (last resort)"""
        
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            lang_col = f"name_{language}" if language != "en" else "name_en"
            
            # Get all tests and packages
            query = f"""
                SELECT id, {lang_col}, price, 'test', 'tests' as source
                FROM tests
                WHERE tenant_id = %s AND active = TRUE
                UNION ALL
                SELECT id, {lang_col}, price, 'package', 'packages' as source
                FROM packages
                WHERE tenant_id = %s AND active = TRUE
            """
            
            cursor.execute(query, (tenant_id, tenant_id))
            items = cursor.fetchall()
            cursor.close()
            conn.close()
            
            # Find best fuzzy match
            best_match = None
            best_score = 0.0
            min_confidence = 0.5  # Fuzzy threshold
            
            for item in items:
                service_id, name, price, service_type, source = item
                
                # Simple fuzzy scoring: check if significant parts of query match
                query_words = query_lower.split()
                name_lower = name.lower()
                
                # Score based on word matches
                matched_words = sum(1 for word in query_words if word in name_lower)
                score = matched_words / max(len(query_words), 1)
                
                if score > min_confidence and score > best_score:
                    best_score = score
                    best_match = ServiceMatch(
                        service_id=service_id,
                        service_type=service_type,
                        name=name,
                        price=float(price),
                        confidence=score,
                        match_type="fuzzy",
                    )
            
            return best_match
        
        except Exception as e:
            logger.error(f"[ServiceCatalog] Error in fuzzy match: {e}", exc_info=True)
            return None
    
    # ================================================================
    # UTILITY METHODS
    # ================================================================
    
    @staticmethod
    def get_package_details(package_id: int, tenant_id: int) -> Optional[Dict[str, Any]]:
        """
        Get detailed information about a package including items
        
        Args:
            package_id: Package ID
            tenant_id: Tenant ID
        
        Returns:
            Package details with included tests
        """
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Get package
            pkg_query = """
                SELECT id, name_en, description_en, price
                FROM packages
                WHERE id = %s AND tenant_id = %s
            """
            
            cursor.execute(pkg_query, (package_id, tenant_id))
            pkg = cursor.fetchone()
            
            if not pkg:
                cursor.close()
                conn.close()
                return None
            
            # Get package items (tests included)
            items_query = """
                SELECT t.id, t.name_en, t.price
                FROM tests t
                JOIN package_items pi ON t.id = pi.test_id
                WHERE pi.package_id = %s
            """
            
            cursor.execute(items_query, (package_id,))
            items = cursor.fetchall()
            cursor.close()
            conn.close()
            
            return {
                "id": pkg[0],
                "name": pkg[1],
                "description": pkg[2],
                "price": float(pkg[3]),
                "items": [
                    {"id": item[0], "name": item[1], "price": float(item[2])}
                    for item in items
                ],
            }
        
        except Exception as e:
            logger.error(f"[ServiceCatalog] Error getting package details: {e}", exc_info=True)
            return None
    
    @staticmethod
    def get_test_details(test_id: int, tenant_id: int) -> Optional[Dict[str, Any]]:
        """
        Get detailed information about a test
        
        Args:
            test_id: Test ID
            tenant_id: Tenant ID
        
        Returns:
            Test details
        """
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT id, name_en, price, fasting_required, fasting_hours, 
                       prep_instructions_en, collection_type
                FROM tests
                WHERE id = %s AND tenant_id = %s
            """
            
            cursor.execute(query, (test_id, tenant_id))
            result = cursor.fetchone()
            cursor.close()
            conn.close()
            
            if not result:
                return None
            
            return {
                "id": result[0],
                "name": result[1],
                "price": float(result[2]),
                "fasting_required": bool(result[3]),
                "fasting_hours": result[4],
                "prep_instructions": result[5],
                "collection_type": result[6],
            }
        
        except Exception as e:
            logger.error(f"[ServiceCatalog] Error getting test details: {e}", exc_info=True)
            return None


def get_service_catalog_service() -> type:
    """Get service catalog service class"""
    return ServiceCatalogService
