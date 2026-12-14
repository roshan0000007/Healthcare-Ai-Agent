"""
Patient Management Tools for LLM
Structured tool interfaces for patient lookup, registration, and verification.
Called by LLM through tool_use mechanism.
"""

import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class PatientToolResult:
    """Result from patient tool execution"""
    success: bool
    patient_id: Optional[int] = None
    patient_name: Optional[str] = None
    is_new_patient: bool = False
    message: str = ""
    error: Optional[str] = None


class PatientTools:
    """Tools for patient management operations"""
    
    @staticmethod
    async def lookup_patient_by_mobile(
        mobile_number: str,
        tenant_id: int
    ) -> PatientToolResult:
        """
        Look up an existing patient by mobile number.
        
        TOOL INTERFACE for LLM.
        
        Args:
            mobile_number: Patient's mobile number (any format)
            tenant_id: Tenant ID
        
        Returns:
            PatientToolResult with lookup status
        """
        try:
            from .patient_identification_service import PatientIdentificationService
            
            logger.info(
                f"[PATIENT-TOOL] lookup_patient_by_mobile: "
                f"mobile={mobile_number} tenant_id={tenant_id}"
            )
            
            result = await PatientIdentificationService.lookup_patient_by_mobile(
                mobile_number,
                tenant_id
            )
            
            if result.found:
                logger.info(
                    f"[PATIENT-TOOL] ✅ Patient found: "
                    f"patient_id={result.patient_id} name={result.name}"
                )
                
                return PatientToolResult(
                    success=True,
                    patient_id=result.patient_id,
                    patient_name=result.name,
                    is_new_patient=False,
                    message=f"Found patient: {result.name}"
                )
            else:
                logger.info(f"[PATIENT-TOOL] ℹ️ No patient found with this mobile number")
                
                return PatientToolResult(
                    success=False,
                    message="No patient found with this mobile number"
                )
        
        except Exception as e:
            logger.error(f"[PATIENT-TOOL] ❌ Error in lookup_patient_by_mobile: {e}")
            
            return PatientToolResult(
                success=False,
                error=str(e),
                message=f"Error looking up patient: {str(e)}"
            )
    
    @staticmethod
    async def register_new_patient(
        name: str,
        mobile_number: str,
        age: int,
        gender: str,
        tenant_id: int
    ) -> PatientToolResult:
        """
        Register a new patient in the system.
        
        TOOL INTERFACE for LLM.
        
        CRITICAL: This is called ONLY after:
        1. Caller provides all required information (name, age, gender confirmed)
        2. Mobile number lookup shows NO existing patient
        3. Caller confirms they want to register
        
        Args:
            name: Patient's full name
            mobile_number: Patient's mobile number
            age: Patient's age (years)
            gender: Patient's gender (M=Male, F=Female, O=Other)
            tenant_id: Tenant ID
        
        Returns:
            PatientToolResult with registration status
        """
        try:
            from .patient_identification_service import PatientIdentificationService
            
            logger.info(
                f"[PATIENT-TOOL] register_new_patient: "
                f"name={name} mobile={mobile_number} age={age} gender={gender} tenant_id={tenant_id}"
            )
            
            result = await PatientIdentificationService.register_new_patient(
                name=name,
                mobile=mobile_number,
                age=age,
                gender=gender,
                tenant_id=tenant_id
            )
            
            if result.found and result.is_new:
                logger.info(
                    f"[PATIENT-TOOL] ✅ Patient registered: "
                    f"patient_id={result.patient_id} uhid={result.message}"
                )
                
                return PatientToolResult(
                    success=True,
                    patient_id=result.patient_id,
                    patient_name=result.name,
                    is_new_patient=True,
                    message=f"Patient {name} registered successfully"
                )
            elif result.found:
                # Duplicate found
                logger.warning(
                    f"[PATIENT-TOOL] ⚠️ Duplicate patient: "
                    f"patient_id={result.patient_id}"
                )
                
                return PatientToolResult(
                    success=False,
                    patient_id=result.patient_id,
                    patient_name=result.name,
                    is_new_patient=False,
                    message=f"Patient with this mobile already registered (ID: {result.patient_id})"
                )
            else:
                logger.error(f"[PATIENT-TOOL] ❌ Registration failed: {result.message}")
                
                return PatientToolResult(
                    success=False,
                    error=result.message,
                    message=result.message
                )
        
        except Exception as e:
            logger.error(f"[PATIENT-TOOL] ❌ Error in register_new_patient: {e}")
            
            return PatientToolResult(
                success=False,
                error=str(e),
                message=f"Error registering patient: {str(e)}"
            )
    
    @staticmethod
    async def get_patient_info(patient_id: int) -> PatientToolResult:
        """
        Get patient information by ID.
        
        TOOL INTERFACE for LLM.
        
        Args:
            patient_id: Patient ID
        
        Returns:
            PatientToolResult with patient details
        """
        try:
            from .patient_identification_service import PatientIdentificationService
            
            logger.info(f"[PATIENT-TOOL] get_patient_info: patient_id={patient_id}")
            
            details = await PatientIdentificationService.get_patient_details(patient_id)
            
            if details:
                logger.info(
                    f"[PATIENT-TOOL] ✅ Patient retrieved: "
                    f"name={details['name']}"
                )
                
                return PatientToolResult(
                    success=True,
                    patient_id=patient_id,
                    patient_name=details['name'],
                    message=f"Patient details: {details['name']}, Age: {details['age']}, Gender: {details['gender']}"
                )
            else:
                logger.warning(f"[PATIENT-TOOL] ⚠️ Patient not found: {patient_id}")
                
                return PatientToolResult(
                    success=False,
                    message=f"Patient not found: {patient_id}"
                )
        
        except Exception as e:
            logger.error(f"[PATIENT-TOOL] ❌ Error in get_patient_info: {e}")
            
            return PatientToolResult(
                success=False,
                error=str(e),
                message=f"Error retrieving patient info: {str(e)}"
            )
    
    @staticmethod
    async def verify_mobile_number(
        mobile_number: str,
        tenant_id: int
    ) -> Dict[str, Any]:
        """
        Verify if mobile number exists in system.
        
        TOOL INTERFACE for LLM - returns structured JSON.
        
        Args:
            mobile_number: Mobile number to verify
            tenant_id: Tenant ID
        
        Returns:
            Dict with verification result
        """
        try:
            from .patient_identification_service import PatientIdentificationService
            
            logger.info(
                f"[PATIENT-TOOL] verify_mobile_number: "
                f"mobile={mobile_number} tenant_id={tenant_id}"
            )
            
            result = await PatientIdentificationService.lookup_patient_by_mobile(
                mobile_number,
                tenant_id
            )
            
            if result.found:
                logger.info(f"[PATIENT-TOOL] ✅ Mobile exists: patient_id={result.patient_id}")
                
                return {
                    "verified": True,
                    "mobile_exists": True,
                    "patient_id": result.patient_id,
                    "patient_name": result.name,
                    "message": f"Mobile number registered to {result.name}"
                }
            else:
                logger.info(f"[PATIENT-TOOL] ℹ️ Mobile not registered")
                
                return {
                    "verified": True,
                    "mobile_exists": False,
                    "patient_id": None,
                    "patient_name": None,
                    "message": "Mobile number not registered - new patient"
                }
        
        except Exception as e:
            logger.error(f"[PATIENT-TOOL] ❌ Error verifying mobile: {e}")
            
            return {
                "verified": False,
                "error": str(e),
                "message": f"Error verifying mobile: {str(e)}"
            }


# Tool Schemas for LLM (JSON Schema format)
PATIENT_TOOLS_SCHEMA = {
    "lookup_patient_by_mobile": {
        "name": "lookup_patient_by_mobile",
        "description": "Look up an existing patient by mobile number. Returns patient details if found.",
        "input_schema": {
            "type": "object",
            "properties": {
                "mobile_number": {
                    "type": "string",
                    "description": "Patient's mobile number (can be in any format, will be normalized)"
                },
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant/Organization ID"
                }
            },
            "required": ["mobile_number", "tenant_id"]
        }
    },
    "register_new_patient": {
        "name": "register_new_patient",
        "description": "Register a new patient. Use ONLY after verifying mobile doesn't exist and patient confirms all details.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Patient's full name"
                },
                "mobile_number": {
                    "type": "string",
                    "description": "Patient's mobile number"
                },
                "age": {
                    "type": "integer",
                    "description": "Patient's age in years"
                },
                "gender": {
                    "type": "string",
                    "enum": ["M", "F", "O"],
                    "description": "Patient's gender (M=Male, F=Female, O=Other)"
                },
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant/Organization ID"
                }
            },
            "required": ["name", "mobile_number", "age", "gender", "tenant_id"]
        }
    },
    "get_patient_info": {
        "name": "get_patient_info",
        "description": "Get patient details by patient ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_id": {
                    "type": "integer",
                    "description": "Patient ID"
                }
            },
            "required": ["patient_id"]
        }
    },
    "verify_mobile_number": {
        "name": "verify_mobile_number",
        "description": "Verify if a mobile number exists in the system (new patient or existing).",
        "input_schema": {
            "type": "object",
            "properties": {
                "mobile_number": {
                    "type": "string",
                    "description": "Mobile number to verify"
                },
                "tenant_id": {
                    "type": "integer",
                    "description": "Tenant/Organization ID"
                }
            },
            "required": ["mobile_number", "tenant_id"]
        }
    }
}


async def execute_patient_tool(
    tool_name: str,
    tool_input: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Execute a patient tool by name.
    
    Args:
        tool_name: Name of tool to execute
        tool_input: Input parameters for tool
    
    Returns:
        Tool execution result as dict
    """
    try:
        logger.info(f"[PATIENT-TOOL-EXEC] Executing: {tool_name}")
        
        if tool_name == "lookup_patient_by_mobile":
            result = await PatientTools.lookup_patient_by_mobile(
                tool_input.get("mobile_number"),
                tool_input.get("tenant_id")
            )
            
            return {
                "success": result.success,
                "patient_id": result.patient_id,
                "patient_name": result.patient_name,
                "message": result.message,
                "error": result.error
            }
        
        elif tool_name == "register_new_patient":
            result = await PatientTools.register_new_patient(
                tool_input.get("name"),
                tool_input.get("mobile_number"),
                tool_input.get("age"),
                tool_input.get("gender"),
                tool_input.get("tenant_id")
            )
            
            return {
                "success": result.success,
                "patient_id": result.patient_id,
                "patient_name": result.patient_name,
                "is_new_patient": result.is_new_patient,
                "message": result.message,
                "error": result.error
            }
        
        elif tool_name == "get_patient_info":
            result = await PatientTools.get_patient_info(
                tool_input.get("patient_id")
            )
            
            return {
                "success": result.success,
                "patient_name": result.patient_name,
                "message": result.message,
                "error": result.error
            }
        
        elif tool_name == "verify_mobile_number":
            return await PatientTools.verify_mobile_number(
                tool_input.get("mobile_number"),
                tool_input.get("tenant_id")
            )
        
        else:
            logger.error(f"[PATIENT-TOOL-EXEC] Unknown tool: {tool_name}")
            
            return {
                "success": False,
                "error": f"Unknown tool: {tool_name}",
                "message": f"Tool '{tool_name}' not found"
            }
    
    except Exception as e:
        logger.error(f"[PATIENT-TOOL-EXEC] Error executing tool: {e}", exc_info=True)
        
        return {
            "success": False,
            "error": str(e),
            "message": f"Error executing tool: {str(e)}"
        }
