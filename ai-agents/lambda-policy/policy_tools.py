"""Policy management tools for Guidewire PolicyCenter"""

import json
import logging
from guidewire_client import GuidewireClient
from schemas import get_success_response, get_error_response

logger = logging.getLogger()
guidewire = GuidewireClient()

def search_policies(params):
    """Search policies by phone number or policy number using proven API pattern"""
    try:
        phone = params.get('phone')
        policy_number = params.get('policy_number')
        
        logger.info(f"Searching policies: phone={phone}, policy_number={policy_number}")
        
        if phone:
            # Use proven phone search pattern from working Lambda
            policies = guidewire.search_policies_by_phone(phone)
        elif policy_number:
            # Search by policy number
            policies = guidewire.search_policies_by_criteria(policy_number=policy_number, limit=1)
        else:
            return get_error_response("Please provide phone or policy_number")
        
        if not policies:
            return get_success_response({
                "policies": [],
                "total_found": 0
            }, "No policies found")
        
        # Format policies for response
        formatted_policies = []
        for policy in policies:
            formatted_policy = {
                'policy_id': policy.get('policy_id', ''),
                'policy_number': policy.get('policy_number', ''),
                'product_code': policy.get('product_code', ''),
                'status': policy.get('status', ''),
                'effective_date': policy.get('effective_date', ''),
                'expiration_date': policy.get('expiration_date', ''),
                'primary_insured': {
                    'id': policy.get('primary_insured_id', ''),
                    'first_name': policy.get('customer_first_name', ''),
                    'last_name': policy.get('customer_last_name', ''),
                    'phone': policy.get('contact_number', ''),
                    'dob': policy.get('dob', '')
                },
                'address': {
                    'street': policy.get('street', ''),
                    'city': policy.get('city', ''),
                    'state': policy.get('state', ''),
                    'postal_code': policy.get('postal_code', '')
                }
            }
            formatted_policies.append(formatted_policy)
        
        return get_success_response({
            "policies": formatted_policies,
            "total_found": len(formatted_policies)
        }, f"Found {len(formatted_policies)} policy(ies)")
        
    except Exception as e:
        logger.error(f"Error searching policies: {str(e)}", exc_info=True)
        return get_error_response(f"Policy search failed: {str(e)}")

def get_policy_details(params):
    """
    Get comprehensive policy information
    
    Expected params:
    - policy_number: str (optional)
    - policy_id: str (optional)
    """
    try:
        policy_number = params.get('policy_number')
        policy_id = params.get('policy_id')
        
        if not policy_number and not policy_id:
            return get_error_response("Either policy_number or policy_id is required")
        
        logger.info(f"Getting policy details: policy_number={policy_number}, policy_id={policy_id}")
        
        # If we have policy_number but not policy_id, search first
        if policy_number and not policy_id:
            policies = guidewire.search_policies_by_criteria(policy_number=policy_number, limit=1)
            if not policies:
                return get_error_response(f"Policy not found: {policy_number}")
            policy_details = policies[0]
        else:
            # Use policy_id directly
            policy_details = guidewire._get_policy_details(policy_id)
            if not policy_details:
                return get_error_response(f"Policy not found: {policy_id}")
        
        # Format comprehensive policy response
        formatted_policy = {
            "policy_id": policy_details.get('policy_id', ''),
            "policy_number": policy_details.get('policy_number', ''),
            "product_code": policy_details.get('product_code', ''),
            "status": policy_details.get('status', ''),
            "effective_date": policy_details.get('effective_date', ''),
            "expiration_date": policy_details.get('expiration_date', ''),
            "primary_insured": {
                "id": policy_details.get('primary_insured_id', ''),
                "first_name": policy_details.get('customer_first_name', ''),
                "last_name": policy_details.get('customer_last_name', ''),
                "phone": policy_details.get('contact_number', ''),
                "dob": policy_details.get('dob', '')
            },
            "policy_address": {
                "street": policy_details.get('street', ''),
                "city": policy_details.get('city', ''),
                "state": policy_details.get('state', ''),
                "postal_code": policy_details.get('postal_code', '')
            },
            "primary_location": policy_details.get('primary_location', {}),
            "contact_address": {
                "street": policy_details.get('contact_address_line1', ''),
                "city": policy_details.get('contact_address_city', ''),
                "state": policy_details.get('contact_address_state', ''),
                "postal_code": policy_details.get('contact_address_postal_code', '')
            }
        }
        
        return get_success_response(formatted_policy, "Policy details retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting policy details: {str(e)}", exc_info=True)
        return get_error_response(f"Failed to get policy details: {str(e)}")

def get_policy_coverage(params):
    """
    Get detailed coverage information
    
    Expected params:
    - policy_number: str
    """
    try:
        policy_number = params.get('policy_number')
        
        if not policy_number:
            return get_error_response("Policy number is required")
        
        logger.info(f"Getting coverage for policy: {policy_number}")
        
        # Get policy details first to get policy_id
        policies = guidewire.search_policies_by_criteria(policy_number=policy_number, limit=1)
        if not policies:
            return get_error_response(f"Policy not found: {policy_number}")
        
        policy_details = policies[0]
        policy_id = policy_details.get('policy_id')
        
        # Get detailed coverage information
        coverages = guidewire.get_policy_coverages(policy_id)
        
        coverage_info = {
            "policy_id": policy_id,
            "policy_number": policy_details.get('policy_number', ''),
            "product_code": policy_details.get('product_code', ''),
            "status": policy_details.get('status', ''),
            "effective_date": policy_details.get('effective_date', ''),
            "expiration_date": policy_details.get('expiration_date', ''),
            "coverages": coverages
        }
        
        return get_success_response(coverage_info, "Policy coverage information retrieved")
        
    except Exception as e:
        logger.error(f"Get coverage error: {str(e)}")
        return get_error_response(f"Failed to get coverage: {str(e)}")

def check_policy_billing(params):
    """
    Check billing status and payment history
    
    Expected params:
    - policy_number: str
    - include_history: bool (default False)
    """
    try:
        policy_number = params.get('policy_number')
        include_history = params.get('include_history', False)
        
        if not policy_number:
            return get_error_response("Policy number is required")
        
        logger.info(f"Checking billing for policy: {policy_number}")
        
        # Note: This would require GET /policy/v1/policies/{policyId}/billing-summary API
        # For now, return basic policy info
        
        policies = guidewire.search_policies_by_criteria(policy_number=policy_number, limit=1)
        if not policies:
            return get_error_response(f"Policy not found: {policy_number}")
        
        policy_details = policies[0]
        
        # Return basic billing info (would need dedicated billing API for full details)
        billing_info = {
            "policy_id": policy_details.get('policy_id', ''),
            "policy_number": policy_details.get('policy_number', ''),
            "status": policy_details.get('status', ''),
            "effective_date": policy_details.get('effective_date', ''),
            "expiration_date": policy_details.get('expiration_date', ''),
            "note": "Detailed billing information requires additional PolicyCenter API endpoint: GET /policy/v1/policies/{policyId}/billing-summary"
        }
        
        return get_success_response(billing_info, "Basic billing information retrieved (full billing details require additional API)")
        
    except Exception as e:
        logger.error(f"Check billing error: {str(e)}")
        return get_error_response(f"Failed to check billing: {str(e)}")
