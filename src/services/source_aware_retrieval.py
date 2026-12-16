"""
Source-Aware Knowledge Retrieval - PHASE 11 Implementation

Ensures all service-related information comes from actual database/Excel sources,
not from hallucinated LLM responses.

Implements proper routing to correct knowledge sources:
- OPD information → OPD database table
- Test pricing → Test table
- Slot availability → Slot table
- Service descriptions → Service database
- FAQ → Vector DB (but validated against database)
"""

import logging
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class KnowledgeSource(str, Enum):
    """Authorized knowledge sources"""
    TEST_DATABASE = "test_database"
    OPD_DATABASE = "opd_database"
    PACKAGE_DATABASE = "package_database"
    SLOT_DATABASE = "slot_database"
    SERVICE_DATABASE = "service_database"
    VECTOR_DB_FAQ = "vector_db_faq"
    VECTOR_DB_SERVICES = "vector_db_services"
    GENERAL_LLM = "general_llm"


@dataclass
class RetrievalResult:
    """Result of source-aware retrieval"""
    success: bool
    source: KnowledgeSource
    data: Optional[Any] = None
    error_message: Optional[str] = None
    confidence: float = 0.0
    is_authoritative: bool = False  # True if from database, False if from LLM


class SourceAwareRetriever:
    """
    Routes queries to appropriate knowledge sources and validates results.
    
    Critical principle: Don't use LLM as final authority for database information.
    Always verify service existence before returning to user.
    """
    
    @staticmethod
    def retrieve_test_information(
        query: str,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> RetrievalResult:
        """
        Retrieve test information from TEST database.
        
        NEVER return a test that doesn't exist in database.
        """
        
        from ..models import db, Test
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                logger.info(f"[SourceRetrieval] 🔍 Searching for test: {query}")
                
                # Try exact code match first
                test = Test.query.filter_by(
                    tenant_id=tenant_id,
                    code=query.upper()
                ).first()
                
                if test:
                    logger.info(f"[SourceRetrieval] ✓ Found by code: {test.name_en}")
                    return RetrievalResult(
                        success=True,
                        source=KnowledgeSource.TEST_DATABASE,
                        data={
                            'id': test.id,
                            'name': test.name_en,
                            'code': test.code,
                            'price': float(test.price),
                            'description': test.description_en,
                            'fasting_hours': test.fasting_hours,
                            'sample_type': test.sample_type,
                            'tat_hours': test.tat_hours,
                            'home_ok': test.home_ok
                        },
                        is_authoritative=True,
                        confidence=0.95
                    )
                
                # Try name match
                test = Test.query.filter_by(
                    tenant_id=tenant_id
                ).filter(Test.name_en.ilike(f"%{query}%")).first()
                
                if test:
                    logger.info(f"[SourceRetrieval] ✓ Found by name: {test.name_en}")
                    return RetrievalResult(
                        success=True,
                        source=KnowledgeSource.TEST_DATABASE,
                        data={
                            'id': test.id,
                            'name': test.name_en,
                            'code': test.code,
                            'price': float(test.price),
                            'description': test.description_en,
                        },
                        is_authoritative=True,
                        confidence=0.90
                    )
                
                logger.warning(f"[SourceRetrieval] ⚠️ Test not found in database: {query}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.TEST_DATABASE,
                    error_message=f"Test '{query}' not found in our database",
                    is_authoritative=True
                )
            
            except Exception as e:
                logger.error(f"[SourceRetrieval] ❌ Error retrieving test: {str(e)}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.TEST_DATABASE,
                    error_message=str(e)
                )
    
    @staticmethod
    def retrieve_service_information(
        service_type: str,  # 'pathology', 'radiology', 'opd', etc.
        query: str,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> RetrievalResult:
        """
        Retrieve service information from SERVICE database.
        """
        
        from ..models import db, Test, Package
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                logger.info(f"[SourceRetrieval] 🔍 Searching for {service_type} service: {query}")
                
                services = []
                
                # Search in tests
                tests = Test.query.filter_by(
                    tenant_id=tenant_id,
                    service_type=service_type
                ).filter(Test.name_en.ilike(f"%{query}%")).limit(5).all()
                
                for test in tests:
                    services.append({
                        'type': 'test',
                        'id': test.id,
                        'name': test.name_en,
                        'price': float(test.price),
                        'description': test.description_en
                    })
                
                # Search in packages
                packages = Package.query.filter_by(
                    tenant_id=tenant_id,
                    service_type=service_type
                ).filter(Package.name.ilike(f"%{query}%")).limit(5).all()
                
                for package in packages:
                    services.append({
                        'type': 'package',
                        'id': package.id,
                        'name': package.name,
                        'price': float(package.price),
                        'description': package.desc_en
                    })
                
                if services:
                    logger.info(f"[SourceRetrieval] ✓ Found {len(services)} services")
                    return RetrievalResult(
                        success=True,
                        source=KnowledgeSource.SERVICE_DATABASE,
                        data={'services': services},
                        is_authoritative=True,
                        confidence=0.85
                    )
                
                logger.warning(f"[SourceRetrieval] ⚠️ No services found: {service_type}/{query}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.SERVICE_DATABASE,
                    error_message=f"No {service_type} services matching '{query}'",
                    is_authoritative=True
                )
            
            except Exception as e:
                logger.error(f"[SourceRetrieval] ❌ Error retrieving services: {str(e)}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.SERVICE_DATABASE,
                    error_message=str(e)
                )
    
    @staticmethod
    def retrieve_slot_availability(
        appointment_date: str,
        tenant_id: int,
        app: Optional[Any] = None
    ) -> RetrievalResult:
        """
        Retrieve REAL slot availability from SLOT database.
        
        CRITICAL: Never hallucinate slots or assume availability.
        """
        
        from ..models import db, Slot
        from datetime import datetime
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                logger.info(f"[SourceRetrieval] 🔍 Checking slot availability for {appointment_date}")
                
                # Parse date
                try:
                    check_date = datetime.strptime(appointment_date, '%Y-%m-%d').date()
                except ValueError:
                    return RetrievalResult(
                        success=False,
                        source=KnowledgeSource.SLOT_DATABASE,
                        error_message="Invalid date format"
                    )
                
                # Query database
                slots = Slot.query.filter_by(
                    tenant_id=tenant_id,
                    date=check_date
                ).order_by(Slot.start.asc()).all()
                
                available_slots = []
                for slot in slots:
                    available_count = slot.capacity - slot.booked
                    if available_count > 0:
                        available_slots.append({
                            'id': slot.id,
                            'time': slot.start.strftime('%H:%M'),
                            'available': available_count,
                            'capacity': slot.capacity,
                            'mode': slot.mode
                        })
                
                if available_slots:
                    logger.info(f"[SourceRetrieval] ✓ Found {len(available_slots)} available slots")
                    return RetrievalResult(
                        success=True,
                        source=KnowledgeSource.SLOT_DATABASE,
                        data={'slots': available_slots},
                        is_authoritative=True,
                        confidence=1.0
                    )
                
                logger.warning(f"[SourceRetrieval] ⚠️ No slots available for {appointment_date}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.SLOT_DATABASE,
                    error_message=f"No available slots for {appointment_date}",
                    is_authoritative=True
                )
            
            except Exception as e:
                logger.error(f"[SourceRetrieval] ❌ Error retrieving slots: {str(e)}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.SLOT_DATABASE,
                    error_message=str(e)
                )
    
    @staticmethod
    def retrieve_opd_information(
        tenant_id: int,
        app: Optional[Any] = None
    ) -> RetrievalResult:
        """
        Retrieve OPD information from TENANT configuration.
        
        Returns: Hours, services, doctors available
        """
        
        from ..models import db, Tenant
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                logger.info(f"[SourceRetrieval] 🔍 Retrieving OPD information")
                
                tenant = Tenant.query.get(tenant_id)
                if not tenant:
                    return RetrievalResult(
                        success=False,
                        source=KnowledgeSource.OPD_DATABASE,
                        error_message="Tenant not found"
                    )
                
                # hours_json and home_collection_json are in Tenant model
                opd_data = {
                    'hours': tenant.hours_json if hasattr(tenant, 'hours_json') else None,
                    'services': tenant.home_collection_json if hasattr(tenant, 'home_collection_json') else None,
                }
                
                logger.info(f"[SourceRetrieval] ✓ Retrieved OPD information")
                return RetrievalResult(
                    success=True,
                    source=KnowledgeSource.OPD_DATABASE,
                    data=opd_data,
                    is_authoritative=True,
                    confidence=1.0
                )
            
            except Exception as e:
                logger.error(f"[SourceRetrieval] ❌ Error retrieving OPD info: {str(e)}")
                return RetrievalResult(
                    success=False,
                    source=KnowledgeSource.OPD_DATABASE,
                    error_message=str(e)
                )
    
    @staticmethod
    def validate_service_exists(
        service_id: int,
        service_type: str,  # 'test' or 'package'
        tenant_id: int,
        app: Optional[Any] = None
    ) -> bool:
        """
        CRITICAL: Validate that a service actually exists before booking.
        
        Prevents booking non-existent services.
        """
        
        from ..models import db, Test, Package
        from ..app import app as flask_app
        
        if not app:
            app = flask_app
        
        with app.app_context():
            try:
                if service_type == 'test':
                    service = Test.query.filter_by(
                        id=service_id,
                        tenant_id=tenant_id
                    ).first()
                elif service_type == 'package':
                    service = Package.query.filter_by(
                        id=service_id,
                        tenant_id=tenant_id
                    ).first()
                else:
                    return False
                
                return service is not None
            
            except Exception as e:
                logger.error(f"[SourceRetrieval] ❌ Error validating service: {str(e)}")
                return False


if __name__ == "__main__":
    print("\n" + "="*80)
    print("SOURCE-AWARE RETRIEVAL - DESIGN")
    print("="*80 + "\n")
    
    print("Knowledge Sources:")
    for source in KnowledgeSource:
        print(f"  • {source.value}")
    
    print("\nRetrieval Strategy:")
    print("  1. OPD Information → Tenant table (hours_json)")
    print("  2. Test Pricing → Test table (price column)")
    print("  3. Service Details → Test/Package tables")
    print("  4. Slot Availability → Slot table (real-time)")
    print("  5. FAQ → Vector DB (but always validate)")
    print("  6. General Info → LLM (only after trying authoritative sources)")
    
    print("\nValidation Rules:")
    print("  ✓ NEVER return a service that doesn't exist in database")
    print("  ✓ NEVER claim a slot is available without DB confirmation")
    print("  ✓ NEVER provide information not from authoritative source")
    print("  ✓ Always use app.app_context() for DB queries")
    print("  ✓ Always validate before booking")
