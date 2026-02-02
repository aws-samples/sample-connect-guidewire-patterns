"""Customer management tools for Guidewire PolicyCenter"""

import json
import logging
from guidewire_client import GuidewireClient
from schemas import get_success_response, get_error_response

logger = logging.getLogger()
guidewire = GuidewireClient()

def search_customers(params):
    """Search customers by phone with disambiguation support"""
    try:
        phone_number = params.get('phone_number', '').strip()
        policy_type = params.get('policy_type', '').strip().lower()
        dob_filter = params.get('dob', '').strip()
        policy_number_filter = params.get('policy_number_last4', '').strip()
        limit = params.get('limit', 10)
        
        if not phone_number:
            return get_error_response("Phone number is required")
        
        logger.info("Searching customers by phone")
        
        policies = guidewire.search_policies_by_phone(phone_number)
        
        if not policies:
            return get_success_response({
                "customers": [],
                "total_found": 0,
                "disambiguation_needed": False
            }, "No customers found")
        
        # Apply filters if provided
        if policy_type and len(policies) > 1:
            policies = [p for p in policies if policy_type in (p.get('product_code') or '').lower()]
        
        if dob_filter and len(policies) > 1:
            policies = [p for p in policies if p.get('dob') == dob_filter]
        
        if policy_number_filter and len(policies) > 1:
            policies = [p for p in policies if (p.get('policy_number') or '').endswith(policy_number_filter)]
        
        # Check disambiguation scenario
        multiple_scenario = 'single'
        disambiguation_method = 'none'
        
        if len(policies) > 1:
            names = set()
            for p in policies:
                name = f"{p.get('customer_first_name', '')} {p.get('customer_last_name', '')}".strip()
                if name:
                    names.add(name)
            
            if len(names) == 1:
                multiple_scenario = 'same_person'
                product_codes = set(p.get('product_code', '') for p in policies)
                disambiguation_method = 'policy_type' if len(product_codes) > 1 else 'policy_number'
            else:
                multiple_scenario = 'different_people'
                disambiguation_method = 'dob'
        
        # Convert to customer format
        customers = []
        for policy in policies[:limit]:
            street = policy.get('street', '')
            city = policy.get('city', '')
            state = policy.get('state', '')
            postal_code = policy.get('postal_code', '')
            
            address_parts = [part for part in [street, city, state, postal_code] if part]
            full_address = ', '.join(address_parts)
            
            customer = {
                'customer_id': policy.get('primary_insured_id', ''),
                'first_name': policy.get('customer_first_name', ''),
                'last_name': policy.get('customer_last_name', ''),
                'phone_number': policy.get('contact_number', ''),
                'dob': policy.get('dob', ''),
                'address': full_address,
                'street': street,
                'city': city,
                'state': state,
                'postal_code': postal_code,
                'policy_number': policy.get('policy_number', ''),
                'policy_id': policy.get('policy_id', ''),
                'product_code': policy.get('product_code', ''),
                'effective_date': policy.get('effective_date', ''),
                'expiration_date': policy.get('expiration_date', ''),
                'status': policy.get('status', '')
            }
            customers.append(customer)
        
        return get_success_response({
            "customers": customers,
            "total_found": len(customers),
            "disambiguation_needed": len(policies) > 1,
            "multiple_scenario": multiple_scenario,
            "disambiguation_method": disambiguation_method,
            "phone_number": phone_number
        }, f"Found {len(customers)} customer(s)")
        
    except Exception as e:
        logger.error(f"Error searching customers: {str(e)}", exc_info=True)
        return get_error_response("Customer search failed")

def get_customer_details(params):
    """Get detailed customer info and policies"""
    try:
        customer_id = params.get('customer_id', '').strip()
        
        if not customer_id:
            return get_error_response("Customer ID is required")
        
        logger.info("Getting customer details")
        
        customer_info = guidewire.get_contact_details_by_id(customer_id)
        if not customer_info:
            return get_error_response("Customer not found")
        
        # Get customer policies
        try:
            policies = guidewire.get_customer_policies(customer_id)
        except Exception as e:
            logger.warning(f"Could not get policies: {e}")
            policies = []
        
        # Get claims for each policy
        all_claims = []
        for policy in policies:
            try:
                claims = guidewire.get_policy_claims(policy.get('policy_number'))
                all_claims.extend(claims)
            except Exception as e:
                logger.warning(f"Could not get claims for policy: {e}")
        
        customer_details = {
            'customer_id': customer_id,
            'first_name': customer_info.get('first_name', ''),
            'last_name': customer_info.get('last_name', ''),
            'display_name': customer_info.get('display_name', ''),
            'phone': customer_info.get('phone', ''),
            'email': customer_info.get('email', ''),
            'dob': customer_info.get('dob', ''),
            'address': customer_info.get('address', {}),
            'policies': policies,
            'claims': all_claims,
            'total_policies': len(policies),
            'total_claims': len(all_claims)
        }
        
        return get_success_response(customer_details, "Customer details retrieved")
        
    except Exception as e:
        logger.error(f"Error getting customer details: {str(e)}", exc_info=True)
        return get_error_response("Failed to get customer details")

def disambiguate_customer(params):
    """Help choose between multiple customer matches"""
    try:
        phone_number = params.get('phone_number', '').strip()
        disambiguation_type = params.get('disambiguation_type', '').strip()
        disambiguation_value = params.get('disambiguation_value', '').strip()
        
        if not all([phone_number, disambiguation_type, disambiguation_value]):
            return get_error_response("Phone number, disambiguation type, and value are required")
        
        logger.info("Disambiguating customer")
        
        # Use search with specific filter
        search_params = {
            'phone_number': phone_number,
            'limit': 10
        }
        
        if disambiguation_type == 'dob':
            search_params['dob'] = disambiguation_value
        elif disambiguation_type == 'policy_type':
            search_params['policy_type'] = disambiguation_value
        elif disambiguation_type == 'policy_number_last4':
            search_params['policy_number_last4'] = disambiguation_value
        
        return search_customers(search_params)
        
    except Exception as e:
        logger.error(f"Error disambiguating customer: {str(e)}", exc_info=True)
        return get_error_response("Disambiguation failed")
