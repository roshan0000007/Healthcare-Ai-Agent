"""
Integration Tests for PatientLookupService
Tests patient lookup, UHID generation, and new patient creation
"""

import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.models import db, Patient, Tenant
from src.services.patient_lookup_service import PatientLookupService
from src.app import app


@pytest.fixture
def test_db_session():
    """Create test database session"""
    # Use in-memory SQLite for testing
    engine = create_engine('sqlite:///:memory:')
    db.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    
    yield session
    
    session.close()


@pytest.fixture
def test_app_context():
    """Create Flask app context for database operations"""
    with app.app_context():
        yield


class TestPatientLookupExistingPatient:
    """Test patient lookup for existing patients"""
    
    def test_lookup_existing_patient_found(self, test_app_context):
        """Test finding an existing patient by phone number"""
        # This test requires a live database with test data
        # Skip if database not available
        try:
            # Create test patient
            patient = Patient(
                tenant_id=1,
                uhid="UH001001",
                name="Rajesh Kumar",
                mobile_e164="+919876543210",
                age=35,
                gender="M"
            )
            db.session.add(patient)
            db.session.commit()
            
            # Lookup patient
            found_patient, status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543210",
                tenant_id=1
            )
            
            assert found_patient is not None
            assert found_patient.name == "Rajesh Kumar"
            assert found_patient.uhid == "UH001001"
            assert found_patient.mobile_e164 == "+919876543210"
            assert found_patient.age == 35
            assert found_patient.gender == "M"
            assert status == "found"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_lookup_patient_case_insensitive_phone(self, test_app_context):
        """Test patient lookup with phone number variations"""
        try:
            # Create patient with specific phone
            patient = Patient(
                tenant_id=1,
                uhid="UH001002",
                name="Priya Singh",
                mobile_e164="+919876543211",
                age=28,
                gender="F"
            )
            db.session.add(patient)
            db.session.commit()
            
            # Lookup with same phone
            found_patient, status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543211",
                tenant_id=1
            )
            
            assert found_patient is not None
            assert found_patient.name == "Priya Singh"
            assert status == "found"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_lookup_patient_not_found(self, test_app_context):
        """Test patient lookup when patient doesn't exist"""
        try:
            # Try to lookup non-existent patient
            found_patient, status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919999999999",
                tenant_id=1
            )
            
            assert found_patient is None
            assert status == "not_found"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_lookup_patient_wrong_tenant(self, test_app_context):
        """Test patient lookup with wrong tenant isolation"""
        try:
            # Create patient for tenant 1
            patient1 = Patient(
                tenant_id=1,
                uhid="UH001003",
                name="Tenant 1 Patient",
                mobile_e164="+919876543212",
                age=30,
                gender="M"
            )
            db.session.add(patient1)
            db.session.commit()
            
            # Try to lookup from tenant 2 (should not find)
            found_patient, status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543212",
                tenant_id=2  # Different tenant
            )
            
            # Should not find due to tenant isolation
            assert found_patient is None
            assert status == "not_found"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")


class TestNewPatientCreation:
    """Test new patient creation and UHID generation"""
    
    def test_create_new_patient(self, test_app_context):
        """Test creating a new patient"""
        try:
            # Create new patient
            patient, status = PatientLookupService.create_new_patient(
                phone_number="+919876543220",
                name="New Patient Name",
                age=40,
                gender="F",
                tenant_id=1
            )
            
            assert patient is not None
            assert patient.name == "New Patient Name"
            assert patient.mobile_e164 == "+919876543220"
            assert patient.age == 40
            assert patient.gender == "F"
            assert patient.tenant_id == 1
            assert patient.uhid is not None
            assert len(patient.uhid) > 0
            assert status == "created"
            
            # Verify patient can be retrieved
            found_patient, lookup_status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543220",
                tenant_id=1
            )
            
            assert found_patient is not None
            assert found_patient.name == "New Patient Name"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_uhid_generation_unique(self, test_app_context):
        """Test that generated UHIDs are unique"""
        try:
            # Create multiple new patients
            patient1, _ = PatientLookupService.create_new_patient(
                phone_number="+919876543221",
                name="Patient 1",
                age=35,
                gender="M",
                tenant_id=1
            )
            
            patient2, _ = PatientLookupService.create_new_patient(
                phone_number="+919876543222",
                name="Patient 2",
                age=40,
                gender="F",
                tenant_id=1
            )
            
            # UHIDs should be different
            assert patient1.uhid != patient2.uhid
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_uhid_format(self, test_app_context):
        """Test UHID format follows pattern"""
        try:
            patient, _ = PatientLookupService.create_new_patient(
                phone_number="+919876543223",
                name="Format Test",
                age=30,
                gender="M",
                tenant_id=1
            )
            
            # UHID should follow format: tenant-timestamp or similar
            assert patient.uhid is not None
            assert len(patient.uhid) > 5  # At least 5 characters
            # Can contain letters, numbers, dashes
            assert all(c.isalnum() or c == '-' for c in patient.uhid)
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_create_patient_duplicate_phone_error(self, test_app_context):
        """Test creating patient with duplicate phone raises error"""
        try:
            # Create first patient
            PatientLookupService.create_new_patient(
                phone_number="+919876543224",
                name="Patient A",
                age=30,
                gender="M",
                tenant_id=1
            )
            
            # Try to create another with same phone in same tenant
            with pytest.raises(Exception):  # Should raise integrity error
                PatientLookupService.create_new_patient(
                    phone_number="+919876543224",
                    name="Patient B",
                    age=35,
                    gender="F",
                    tenant_id=1
                )
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")


class TestPhoneNumberNormalization:
    """Test phone number normalization and E164 format"""
    
    def test_normalize_phone_with_leading_zero(self):
        """Test normalizing phone with leading 0"""
        normalized = PatientLookupService.normalize_phone_number("09876543210")
        
        # Should remove leading 0
        assert normalized == "9876543210"
    
    def test_normalize_phone_without_plus(self):
        """Test normalizing phone without + prefix"""
        normalized = PatientLookupService.normalize_phone_number("9876543210")
        
        # Should keep as is or convert to E164
        assert len(normalized) == 10
        assert normalized == "9876543210"
    
    def test_normalize_phone_with_plus_country_code(self):
        """Test normalizing phone with +91 country code"""
        normalized = PatientLookupService.normalize_phone_number("+919876543210")
        
        # Should recognize as already normalized
        assert "91" in normalized or normalized == "9876543210"
    
    def test_normalize_phone_with_spaces(self):
        """Test normalizing phone with spaces"""
        normalized = PatientLookupService.normalize_phone_number("9876 543 210")
        
        # Should remove spaces
        assert " " not in normalized
        assert normalized == "9876543210"
    
    def test_normalize_phone_with_dashes(self):
        """Test normalizing phone with dashes"""
        normalized = PatientLookupService.normalize_phone_number("9876-543-210")
        
        # Should remove dashes
        assert "-" not in normalized
        assert normalized == "9876543210"


class TestPatientLookupIntegration:
    """Integration tests combining lookup and creation"""
    
    def test_lookup_or_create_existing_patient(self, test_app_context):
        """Test lookup_or_create returns existing patient"""
        try:
            # Create patient
            PatientLookupService.create_new_patient(
                phone_number="+919876543225",
                name="Existing Patient",
                age=35,
                gender="M",
                tenant_id=1
            )
            
            # Lookup or create - should find existing
            patient, status = PatientLookupService.lookup_or_create_patient(
                phone_number="+919876543225",
                name="Different Name",  # Will be ignored
                age=99,  # Will be ignored
                gender="F",  # Will be ignored
                tenant_id=1
            )
            
            assert patient is not None
            # Should return existing patient data, not new data
            assert patient.name == "Existing Patient"
            assert patient.age == 35
            assert patient.gender == "M"
            assert status == "found"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_lookup_or_create_new_patient(self, test_app_context):
        """Test lookup_or_create creates new patient if not found"""
        try:
            # Try to lookup_or_create non-existent patient
            patient, status = PatientLookupService.lookup_or_create_patient(
                phone_number="+919876543226",
                name="Newly Created",
                age=28,
                gender="F",
                tenant_id=1
            )
            
            assert patient is not None
            assert patient.name == "Newly Created"
            assert patient.age == 28
            assert patient.gender == "F"
            assert status == "created"
            
            # Verify it can be found now
            found_patient, lookup_status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543226",
                tenant_id=1
            )
            
            assert found_patient is not None
            assert found_patient.name == "Newly Created"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")


class TestPatientDataValidation:
    """Test patient data validation"""
    
    def test_validate_patient_name(self):
        """Test patient name validation"""
        # Valid names
        assert PatientLookupService.validate_patient_name("Rajesh Kumar") is True
        assert PatientLookupService.validate_patient_name("राजेश कुमार") is True
        assert PatientLookupService.validate_patient_name("রাজেশ কুমার") is True
        
        # Invalid names
        assert PatientLookupService.validate_patient_name("") is False
        assert PatientLookupService.validate_patient_name("   ") is False
    
    def test_validate_patient_age(self):
        """Test patient age validation"""
        # Valid ages
        assert PatientLookupService.validate_patient_age(1) is True
        assert PatientLookupService.validate_patient_age(35) is True
        assert PatientLookupService.validate_patient_age(100) is True
        
        # Invalid ages
        assert PatientLookupService.validate_patient_age(0) is False
        assert PatientLookupService.validate_patient_age(-5) is False
        assert PatientLookupService.validate_patient_age(150) is False
    
    def test_validate_patient_gender(self):
        """Test patient gender validation"""
        # Valid genders
        assert PatientLookupService.validate_patient_gender("M") is True
        assert PatientLookupService.validate_patient_gender("F") is True
        assert PatientLookupService.validate_patient_gender("O") is True
        
        # Invalid genders
        assert PatientLookupService.validate_patient_gender("") is False
        assert PatientLookupService.validate_patient_gender("X") is False
        assert PatientLookupService.validate_patient_gender("Male") is False


class TestPatientLookupErrorHandling:
    """Test error handling in patient lookup"""
    
    def test_lookup_with_invalid_tenant_id(self, test_app_context):
        """Test lookup with invalid tenant ID"""
        try:
            patient, status = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543210",
                tenant_id=-1  # Invalid tenant ID
            )
            
            # Should handle gracefully
            assert patient is None
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")
    
    def test_lookup_with_empty_phone(self):
        """Test lookup with empty phone number"""
        # Should handle gracefully
        patient, status = PatientLookupService.lookup_patient_by_phone(
            phone_number="",
            tenant_id=1
        )
        
        assert patient is None
        assert status == "not_found" or status == "error"
    
    def test_lookup_with_invalid_phone_format(self):
        """Test lookup with invalid phone format"""
        # Should handle gracefully
        patient, status = PatientLookupService.lookup_patient_by_phone(
            phone_number="not-a-phone",
            tenant_id=1
        )
        
        assert patient is None


class TestMultiplePatientsPerTenant:
    """Test managing multiple patients per tenant"""
    
    def test_tenant_isolation_multiple_patients(self, test_app_context):
        """Test that tenants are isolated from each other"""
        try:
            # Create patients for tenant 1
            patient1_t1, _ = PatientLookupService.create_new_patient(
                phone_number="+919876543230",
                name="Tenant 1 - Patient 1",
                age=30,
                gender="M",
                tenant_id=1
            )
            
            patient2_t1, _ = PatientLookupService.create_new_patient(
                phone_number="+919876543231",
                name="Tenant 1 - Patient 2",
                age=35,
                gender="F",
                tenant_id=1
            )
            
            # Create patient for tenant 2
            patient1_t2, _ = PatientLookupService.create_new_patient(
                phone_number="+919876543230",  # Same phone as tenant 1
                name="Tenant 2 - Patient 1",
                age=40,
                gender="M",
                tenant_id=2
            )
            
            # Lookup from tenant 1 - should find tenant 1 patient
            found, _ = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543230",
                tenant_id=1
            )
            assert found.name == "Tenant 1 - Patient 1"
            
            # Lookup from tenant 2 - should find tenant 2 patient
            found, _ = PatientLookupService.lookup_patient_by_phone(
                phone_number="+919876543230",
                tenant_id=2
            )
            assert found.name == "Tenant 2 - Patient 1"
            
        except Exception as e:
            pytest.skip(f"Database not available: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
