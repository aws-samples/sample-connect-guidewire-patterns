"""Tool schemas for AgentCore Gateway"""

from datetime import datetime

# Valid loss causes for claims
VALID_LOSS_CAUSES = [
    "fire", "water", "wind", "hail", "theft", "vandalism", "collision", "other"
]

# Tool schemas for AgentCore Gateway
TOOL_SCHEMAS = [
    {
        "name": "verify_customer_account",
        "description": "Verify customer identity using account number, date of birth, and address",
        "inputSchema": {
            "type": "object",
            "properties": {
                "account_number": {
                    "type": "string",
                    "description": "Customer account or policy number"
                },
                "date_of_birth": {
                    "type": "string",
                    "format": "date",
                    "description": "Customer date of birth (YYYY-MM-DD)"
                },
                "address": {
                    "type": "string",
                    "description": "Customer address for verification"
                }
            },
            "required": ["account_number", "date_of_birth", "address"]
        }
    },
    {
        "name": "create_insurance_claim",
        "description": "Create new insurance claim in Guidewire ClaimCenter",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy_number": {
                    "type": "string",
                    "description": "Insurance policy number"
                },
                "description": {
                    "type": "string",
                    "description": "Detailed description of what happened"
                },
                "loss_date": {
                    "type": "string",
                    "format": "date",
                    "description": "Date when loss occurred (YYYY-MM-DD)"
                },
                "loss_cause": {
                    "type": "string",
                    "enum": VALID_LOSS_CAUSES,
                    "description": "Cause of loss - select from available options"
                }
            },
            "required": ["policy_number", "description", "loss_date", "loss_cause"]
        }
    },
    {
        "name": "get_policy_info",
        "description": "Retrieve policy information for a customer",
        "inputSchema": {
            "type": "object",
            "properties": {
                "policy_number": {
                    "type": "string",
                    "description": "Insurance policy number"
                }
            },
            "required": ["policy_number"]
        }
    }
]

def get_error_response(message):
    """Standard error response format"""
    return {
        "success": False,
        "error": message,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }

def get_success_response(data, message="Operation completed successfully"):
    """Standard success response format"""
    return {
        "success": True,
        "message": message,
        "data": data,
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
