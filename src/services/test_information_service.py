"""
Test Information Service (RAG)
Retrieves test information from knowledge base using semantic search and database queries.
Provides test details, pricing, preparation, and recommendations without requiring booking.
"""

import logging
from typing import Optional, List, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class TestInfo:
    """Test information result"""
    test_id: int
    name: str
    description: str
    price: float
    sample_type: str
    fasting_hours: int
    preparation: str
    tat_hours: int
    home_collection_available: bool
    service_type: str
    related_tests: List[str] = None


class TestInformationService:
    """Service for retrieving test information from knowledge base"""
    
    @staticmethod
    async def search_test_by_name(
        query: str,
        language: str = "en",
        tenant_id: int = 1
    ) -> Optional[TestInfo]:
        """
        Search for a test by name or alias.
        
        Args:
            query: Test name or synonym (e.g., "CBC", "Complete Blood Count", "खून की जांच")
            language: Language code (en, hi, bn)
            tenant_id: Tenant ID
        
        Returns:
            TestInfo if found, None otherwise
        """
        try:
            from ..models import Test, TestAlias, db
            
            query_normalized = query.lower().strip()
            
            logger.info(
                f"[TEST-SEARCH] Searching: query='{query}' language={language} tenant_id={tenant_id}"
            )
            
            # ===== STEP 1: Try exact name match =====
            name_column = {
                "en": Test.name_en,
                "hi": Test.name_hi,
                "bn": Test.name_bn
            }.get(language.lower(), Test.name_en)
            
            test = Test.query.filter(
                db.and_(
                    Test.tenant_id == tenant_id,
                    db.func.lower(name_column) == query_normalized
                )
            ).first()
            
            if test:
                logger.info(f"[TEST-SEARCH] ✅ Found by exact name: test_id={test.id} name={test.name_en}")
                return await TestInformationService._build_test_info(test, language)
            
            # ===== STEP 2: Try alias match =====
            alias_match = TestAlias.query.filter(
                db.and_(
                    TestAlias.lang == language.lower(),
                    db.func.lower(TestAlias.alias) == query_normalized
                )
            ).first()
            
            if alias_match:
                test = Test.query.get(alias_match.test_id)
                if test and test.tenant_id == tenant_id:
                    logger.info(
                        f"[TEST-SEARCH] ✅ Found by alias: test_id={test.id} "
                        f"name={test.name_en} alias={alias_match.alias}"
                    )
                    return await TestInformationService._build_test_info(test, language)
            
            # ===== STEP 3: Try semantic search (substring match) =====
            test = Test.query.filter(
                db.and_(
                    Test.tenant_id == tenant_id,
                    db.func.lower(name_column).contains(query_normalized)
                )
            ).first()
            
            if test:
                logger.info(
                    f"[TEST-SEARCH] ✅ Found by substring match: test_id={test.id} "
                    f"name={test.name_en}"
                )
                return await TestInformationService._build_test_info(test, language)
            
            logger.info(f"[TEST-SEARCH] ℹ️ No test found for query: {query}")
            return None
        
        except Exception as e:
            logger.error(f"[TEST-SEARCH] ❌ Error searching for test: {e}", exc_info=True)
            return None
    
    @staticmethod
    async def _build_test_info(test: Any, language: str) -> TestInfo:
        """
        Build TestInfo from database test record.
        
        Args:
            test: Test model instance
            language: Language code
        
        Returns:
            TestInfo object
        """
        # Select language-specific fields
        if language.lower() == "hi":
            name = test.name_hi
            prep = test.prep_hi
            description = test.description_hi
        elif language.lower() == "bn":
            name = test.name_bn
            prep = test.prep_bn
            description = test.description_bn
        else:
            name = test.name_en
            prep = test.prep_en
            description = test.description_en
        
        # Get related tests
        related_tests = []
        try:
            for relation in test.related_tests:
                related_test = relation.related
                if related_test:
                    if language.lower() == "hi":
                        related_tests.append(related_test.name_hi)
                    elif language.lower() == "bn":
                        related_tests.append(related_test.name_bn)
                    else:
                        related_tests.append(related_test.name_en)
        except Exception as e:
            logger.debug(f"[TEST-BUILD] Warning getting related tests: {e}")
        
        return TestInfo(
            test_id=test.id,
            name=name,
            description=description or "",
            price=float(test.price),
            sample_type=test.sample_type,
            fasting_hours=test.fasting_hours,
            preparation=prep or "No special preparation required",
            tat_hours=test.tat_hours,
            home_collection_available=test.home_ok,
            service_type=test.service_type,
            related_tests=related_tests if related_tests else []
        )
    
    @staticmethod
    async def get_test_information_response(
        test_info: TestInfo,
        language: str = "en"
    ) -> str:
        """
        Generate natural language response for test information.
        
        Args:
            test_info: TestInfo object
            language: Language code
        
        Returns:
            Natural language response text
        """
        if language.lower() == "hi":
            response = f"""
{test_info.name} के बारे में:

📋 विवरण: {test_info.description}

💰 कीमत: ₹{test_info.price}

🧪 नमूना प्रकार: {test_info.sample_type}

🕐 परिणाम समय: {test_info.tat_hours} घंटे

⏱️ उपवास: {test_info.fasting_hours} घंटे की आवश्यकता है

📝 तैयारी:
{test_info.preparation}

🏠 होम कलेक्शन: {'हाँ, उपलब्ध है' if test_info.home_collection_available else 'नहीं'}
"""
        elif language.lower() == "bn":
            response = f"""
{test_info.name} সম্পর্কে:

📋 বিবরণ: {test_info.description}

💰 মূল্য: ₹{test_info.price}

🧪 নমুনা প্রকার: {test_info.sample_type}

🕐 ফলাফল সময়: {test_info.tat_hours} ঘন্টা

⏱️ উপবাস: {test_info.fasting_hours} ঘন্টা প্রয়োজন

📝 প্রস্তুতি:
{test_info.preparation}

🏠 হোম কালেকশন: {'হ্যাঁ, উপলব্ধ' if test_info.home_collection_available else 'নেই'}
"""
        else:  # English
            response = f"""
About {test_info.name}:

📋 Description: {test_info.description}

💰 Price: ₹{test_info.price}

🧪 Sample Type: {test_info.sample_type}

🕐 Report Time: {test_info.tat_hours} hours

⏱️ Fasting: {test_info.fasting_hours} hours required

📝 Preparation:
{test_info.preparation}

🏠 Home Collection: {'Yes, available' if test_info.home_collection_available else 'No'}
"""
        
        # Add related tests if available
        if test_info.related_tests:
            if language.lower() == "hi":
                response += f"\n\n🔗 संबंधित परीक्षण: {', '.join(test_info.related_tests)}"
            elif language.lower() == "bn":
                response += f"\n\n🔗 সম্পর্কিত পরীক্ষা: {', '.join(test_info.related_tests)}"
            else:
                response += f"\n\n🔗 Related Tests: {', '.join(test_info.related_tests)}"
        
        return response
    
    @staticmethod
    async def get_test_pricing(
        test_names: List[str],
        language: str = "en",
        tenant_id: int = 1
    ) -> Dict[str, float]:
        """
        Get pricing information for multiple tests.
        
        Args:
            test_names: List of test names
            language: Language code
            tenant_id: Tenant ID
        
        Returns:
            Dict mapping test names to prices
        """
        pricing = {}
        
        for test_name in test_names:
            test_info = await TestInformationService.search_test_by_name(
                test_name, language, tenant_id
            )
            
            if test_info:
                pricing[test_info.name] = test_info.price
            else:
                logger.warning(f"[TEST-PRICING] Test not found: {test_name}")
        
        return pricing
    
    @staticmethod
    async def search_tests_by_service_type(
        service_type: str,
        language: str = "en",
        tenant_id: int = 1,
        limit: int = 10
    ) -> List[TestInfo]:
        """
        Search tests by service type (e.g., pathology, radiology).
        
        Args:
            service_type: Service type (pathology, radiology, imaging, etc.)
            language: Language code
            tenant_id: Tenant ID
            limit: Maximum results to return
        
        Returns:
            List of TestInfo objects
        """
        try:
            from ..models import Test
            
            logger.info(
                f"[TEST-SERVICE] Searching: service_type={service_type} language={language}"
            )
            
            tests = Test.query.filter(
                Test.tenant_id == tenant_id,
                Test.service_type == service_type
            ).limit(limit).all()
            
            test_infos = []
            for test in tests:
                test_info = await TestInformationService._build_test_info(test, language)
                test_infos.append(test_info)
            
            logger.info(f"[TEST-SERVICE] Found {len(test_infos)} tests for {service_type}")
            return test_infos
        
        except Exception as e:
            logger.error(f"[TEST-SERVICE] Error searching by service type: {e}")
            return []


class TestInformationTools:
    """Tools for LLM to query test information"""
    
    @staticmethod
    async def lookup_test_information(
        test_name: str,
        language: str = "en",
        tenant_id: int = 1
    ) -> Dict[str, Any]:
        """
        Look up test information (LLM tool interface).
        
        TOOL INTERFACE for LLM - returns structured JSON.
        
        Args:
            test_name: Name of test to look up
            language: Language code
            tenant_id: Tenant ID
        
        Returns:
            Dict with test information
        """
        try:
            logger.info(
                f"[TEST-TOOL] lookup_test_information: test='{test_name}' language={language}"
            )
            
            test_info = await TestInformationService.search_test_by_name(
                test_name, language, tenant_id
            )
            
            if test_info:
                logger.info(
                    f"[TEST-TOOL] ✅ Test found: {test_info.name} price=₹{test_info.price}"
                )
                
                return {
                    "found": True,
                    "test_name": test_info.name,
                    "description": test_info.description,
                    "price": test_info.price,
                    "sample_type": test_info.sample_type,
                    "fasting_hours": test_info.fasting_hours,
                    "preparation": test_info.preparation,
                    "report_time_hours": test_info.tat_hours,
                    "home_collection_available": test_info.home_collection_available,
                    "service_type": test_info.service_type,
                    "related_tests": test_info.related_tests or []
                }
            else:
                logger.info(f"[TEST-TOOL] ℹ️ Test not found: {test_name}")
                
                return {
                    "found": False,
                    "test_name": test_name,
                    "message": f"Test '{test_name}' not found in our system"
                }
        
        except Exception as e:
            logger.error(f"[TEST-TOOL] ❌ Error looking up test: {e}")
            
            return {
                "found": False,
                "error": str(e),
                "message": f"Error looking up test information: {str(e)}"
            }
    
    @staticmethod
    async def search_tests_by_keyword(
        keyword: str,
        language: str = "en",
        tenant_id: int = 1,
        limit: int = 5
    ) -> Dict[str, Any]:
        """
        Search tests by keyword (LLM tool interface).
        
        Args:
            keyword: Keyword to search
            language: Language code
            tenant_id: Tenant ID
            limit: Max results
        
        Returns:
            Dict with search results
        """
        try:
            from ..models import Test, TestAlias, db
            
            logger.info(
                f"[TEST-TOOL] search_tests_by_keyword: keyword='{keyword}' "
                f"language={language} limit={limit}"
            )
            
            # Search by name
            name_column = {
                "en": Test.name_en,
                "hi": Test.name_hi,
                "bn": Test.name_bn
            }.get(language.lower(), Test.name_en)
            
            keyword_normalized = f"%{keyword.lower()}%"
            
            tests = Test.query.filter(
                db.and_(
                    Test.tenant_id == tenant_id,
                    db.func.lower(name_column).like(keyword_normalized)
                )
            ).limit(limit).all()
            
            if not tests:
                # Try alias search
                aliases = TestAlias.query.filter(
                    db.and_(
                        TestAlias.lang == language.lower(),
                        db.func.lower(TestAlias.alias).like(keyword_normalized)
                    )
                ).limit(limit).all()
                
                test_ids = [alias.test_id for alias in aliases]
                if test_ids:
                    tests = Test.query.filter(
                        db.and_(
                            Test.id.in_(test_ids),
                            Test.tenant_id == tenant_id
                        )
                    ).all()
            
            results = []
            for test in tests:
                test_info = await TestInformationService._build_test_info(test, language)
                results.append({
                    "test_name": test_info.name,
                    "price": test_info.price,
                    "sample_type": test_info.sample_type
                })
            
            logger.info(f"[TEST-TOOL] Found {len(results)} tests matching '{keyword}'")
            
            return {
                "found": len(results) > 0,
                "keyword": keyword,
                "results": results,
                "count": len(results)
            }
        
        except Exception as e:
            logger.error(f"[TEST-TOOL] ❌ Error searching tests: {e}")
            
            return {
                "found": False,
                "error": str(e),
                "message": f"Error searching for tests: {str(e)}"
            }


# Tool Schemas for LLM
TEST_INFORMATION_TOOLS_SCHEMA = {
    "lookup_test_information": {
        "name": "lookup_test_information",
        "description": "Look up detailed information about a specific blood test or diagnostic test. Use this when caller asks 'What is CBC?', 'Tell me about blood sugar test', etc.",
        "input_schema": {
            "type": "object",
            "properties": {
                "test_name": {
                    "type": "string",
                    "description": "Name of the test (e.g., 'CBC', 'Complete Blood Count', 'Blood Sugar')"
                },
                "language": {
                    "type": "string",
                    "enum": ["en", "hi", "bn"],
                    "description": "Language for response (en=English, hi=Hindi, bn=Bengali)"
                },
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant ID (usually 1 for Apollo)"
                }
            },
            "required": ["test_name"]
        }
    },
    "search_tests_by_keyword": {
        "name": "search_tests_by_keyword",
        "description": "Search for tests by keyword. Use this for broader searches like 'cardiac tests' or 'liver tests'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "Keyword to search (e.g., 'blood', 'cardiac', 'liver')"
                },
                "language": {
                    "type": "string",
                    "enum": ["en", "hi", "bn"],
                    "description": "Language for response"
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results (default: 5)"
                },
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant ID"
                }
            },
            "required": ["keyword"]
        }
    }
}


async def execute_test_information_tool(
    tool_name: str,
    tool_input: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute a test information tool.
    
    Args:
        tool_name: Name of tool
        tool_input: Input parameters
    
    Returns:
        Tool result
    """
    try:
        if tool_name == "lookup_test_information":
            return await TestInformationTools.lookup_test_information(
                tool_input.get("test_name"),
                language=tool_input.get("language", "en"),
                tenant_id=tool_input.get("tenant_id", 1)
            )
        
        elif tool_name == "search_tests_by_keyword":
            return await TestInformationTools.search_tests_by_keyword(
                tool_input.get("keyword"),
                language=tool_input.get("language", "en"),
                tenant_id=tool_input.get("tenant_id", 1),
                limit=tool_input.get("limit", 5)
            )
        
        else:
            logger.error(f"[TEST-TOOL-EXEC] Unknown tool: {tool_name}")
            
            return {
                "found": False,
                "error": f"Unknown tool: {tool_name}"
            }
    
    except Exception as e:
        logger.error(f"[TEST-TOOL-EXEC] Error executing tool: {e}")
        
        return {
            "found": False,
            "error": str(e)
        }
