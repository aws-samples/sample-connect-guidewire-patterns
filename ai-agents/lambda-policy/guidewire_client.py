"""Guidewire API client - Complete working implementation"""

import json
import logging
import os
import requests
import base64
import boto3
from typing import Dict, List, Optional

logger = logging.getLogger()

class GuidewireClient:
    def __init__(self):
        self.pc_api_root = os.environ.get('PC_API_ROOT')
        self.cc_api_root = os.environ.get('CC_API_ROOT')
        
        if not self.pc_api_root:
            raise ValueError("PC_API_ROOT environment variable required")
        
        credentials = self._get_credentials()
        self.username = credentials['username']
        self.password = credentials['password']
        self.auth_headers = self._get_auth_header()
    
    def _get_credentials(self) -> Dict[str, str]:
        """Retrieve credentials from AWS Secrets Manager"""
        secret_arn = os.environ.get('GUIDEWIRE_SECRET_ARN')
        if not secret_arn:
            raise ValueError("GUIDEWIRE_SECRET_ARN environment variable required")
        
        session = boto3.session.Session()
        client = session.client('secretsmanager')
        
        try:
            response = client.get_secret_value(SecretId=secret_arn)
            secret = json.loads(response['SecretString'])
            return {
                'username': secret['username'],
                'password': secret['password']
            }
        except Exception as e:
            logger.warning(f"Failed to retrieve credentials from Secrets Manager: {e}")
            raise
    
    def _get_auth_header(self) -> Dict[str, str]:
        """Create basic auth header"""
        credentials = base64.b64encode(f"{self.username}:{self.password}".encode()).decode('ascii')
        return {
            'Authorization': f'Basic {credentials}',
            'Content-Type': 'application/json'
        }

    def search_policies_by_phone(self, phone_number: str) -> List[Dict]:
        """Search policies by phone using proven API pattern"""
        url = f"{self.pc_api_root}/policy/v1/search/policies"
        logger.info(f"Searching policies with phone: {phone_number}")
        
        normalized_phone = self._normalize_phone(phone_number)
        phone_formats = [phone_number, normalized_phone]
        if normalized_phone and len(normalized_phone) == 10:
            phone_formats.extend([f"{normalized_phone[:3]}-{normalized_phone[3:6]}-{normalized_phone[6:]}"])
        
        seen = set()
        phone_formats = [x for x in phone_formats if not (x in seen or seen.add(x))]
        
        for phone_format in phone_formats:
            payload = {"data": {"attributes": {"phone": phone_format}}}
            try:
                response = requests.post(url, headers=self.auth_headers, json=payload, timeout=15)
                if response.status_code == 200:
                    data = response.json().get('data', [])
                    logger.info(f"Policy search found {len(data)} policies")
                    if data:
                        policies = []
                        for p in data:
                            policy_id = p.get('attributes', {}).get('policyId')
                            logger.info(f"Found policy ID: {policy_id}")
                            if policy_id:
                                policy_details = self._get_policy_details(policy_id)
                                if policy_details:
                                    policies.append(policy_details)
                        if policies:
                            return policies
            except requests.RequestException as e:
                logger.warning(f"Policy search failed: {e}")
        return []

    def search_policies_by_criteria(self, customer_id=None, policy_number=None, policy_type=None, status=None, limit=20):
        """Search policies by various criteria"""
        if policy_number:
            # Direct policy lookup by number - search first to get ID
            url = f"{self.pc_api_root}/policy/v1/search/policies"
            payload = {"data": {"attributes": {"policyNumber": policy_number}}}
            try:
                response = requests.post(url, headers=self.auth_headers, json=payload, timeout=15)
                if response.status_code == 200:
                    data = response.json().get('data', [])
                    policies = []
                    for p in data:
                        policy_id = p.get('attributes', {}).get('policyId')
                        if policy_id:
                            policy_details = self._get_policy_details(policy_id)
                            if policy_details:
                                policies.append(policy_details)
                    return policies
            except requests.RequestException as e:
                logger.error(f"Policy search by number failed: {e}")
        return []

    def _get_policy_details(self, policy_id: str) -> Optional[Dict]:
        """Get detailed policy information"""
        if not policy_id:
            return None
            
        url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}"
        
        try:
            response = requests.get(url, headers=self.auth_headers, timeout=10)
            response.raise_for_status()
            
            policy_data = response.json()
            policy_attrs = policy_data.get('data', {}).get('attributes', {})
            
            # Log the full response to see available fields
            logger.info(f"Policy attributes keys: {list(policy_attrs.keys())}")
            
            # Get policy sections for additional details
            policy_sections = self._get_policy_sections(policy_id)
            
            # Extract names from displayName
            display_name = policy_attrs.get('primaryInsured', {}).get('displayName', '')
            name_parts = display_name.split(' ') if display_name else []
            first_name = name_parts[0] if name_parts else ''
            last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ''
            
            # Get contact details
            primary_insured_id = policy_attrs.get('primaryInsured', {}).get('id')
            logger.info(f"Policy {policy_id} primary insured ID: {primary_insured_id}")
            contact_details = self._get_contact_details(policy_id, primary_insured_id) if primary_insured_id else {}
            
            # Get address from policyAddress
            policy_address = policy_attrs.get('policyAddress', {})
            
            # Try to extract dates and status from different possible locations
            effective_date = (policy_attrs.get('effectiveDate') or 
                            policy_attrs.get('policyPeriod', {}).get('effectiveDate') or
                            policy_attrs.get('periodStart'))
            
            expiration_date = (policy_attrs.get('expirationDate') or 
                             policy_attrs.get('policyPeriod', {}).get('expirationDate') or
                             policy_attrs.get('periodEnd'))
            
            status = (policy_attrs.get('status') or 
                     policy_attrs.get('policyStatus') or
                     policy_attrs.get('state'))
            
            product_code = (policy_attrs.get('productCode') or 
                          policy_attrs.get('product', {}).get('displayName') or
                          policy_attrs.get('product', {}).get('name') or
                          policy_attrs.get('lineOfBusiness'))
            
            return {
                'policy_id': policy_id,
                'policy_number': policy_attrs.get('policyNumber'),
                'product_code': product_code,
                'primary_insured_id': primary_insured_id,
                'effective_date': effective_date,
                'expiration_date': expiration_date,
                'status': status,
                'customer_first_name': first_name,
                'customer_last_name': last_name,
                'contact_number': contact_details.get('phone', ''),
                'dob': contact_details.get('dob', ''),
                'street': policy_address.get('addressLine1', ''),
                'city': policy_address.get('city', ''),
                'state': policy_address.get('state', {}).get('code', ''),
                'postal_code': policy_address.get('postalCode', ''),
                'contact_address_line1': contact_details.get('address_line1', ''),
                'contact_address_city': contact_details.get('address_city', ''),
                'contact_address_state': contact_details.get('address_state', ''),
                'contact_address_postal_code': contact_details.get('address_postal_code', ''),
                'primary_location': policy_sections.get('primary_location', {}),
                'policy_sections': policy_sections.get('sections', [])
            }
            
        except requests.RequestException as e:
            logger.error(f"Failed to get policy details for {policy_id}: {e}")
            return None


    def _get_policy_sections(self, policy_id: str) -> Dict:
        """Get policy sections for coverage details"""
        url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}/policy-sections"
        
        try:
            response = requests.get(url, headers=self.auth_headers, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            logger.info(f"Policy sections API response: {json.dumps(data, indent=2)}")
            sections = data.get('data', [])
            
            formatted_sections = []
            primary_location = {}
            
            for section in sections:
                attrs = section.get('attributes', {})
                logger.info(f"Section attributes keys: {list(attrs.keys())}")
                section_info = {
                    'section_id': attrs.get('id'),
                    'section_type': attrs.get('sectionType'),
                    'coverage_pattern': attrs.get('coveragePattern'),
                    'location': attrs.get('location', {})
                }
                formatted_sections.append(section_info)
                
                # Extract primary location if available
                if attrs.get('location') and not primary_location:
                    primary_location = attrs.get('location', {})
            
            return {
                'sections': formatted_sections,
                'primary_location': primary_location
            }
            
        except Exception as e:
            logger.error(f"Error getting policy sections: {str(e)}")
            return {'sections': [], 'primary_location': {}}

    def _get_contact_details(self, policy_id: str, contact_id: str) -> Dict:
        """Get contact details including phone, DOB, and address"""
        if not contact_id or not policy_id:
            return {}
            
        url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}/contacts/{contact_id}"
        
        try:
            response = requests.get(url, headers=self.auth_headers, timeout=10)
            response.raise_for_status()
            
            contact_data = response.json()
            contact_attrs = contact_data.get('data', {}).get('attributes', {})
            logger.info(f"Contact attributes keys: {list(contact_attrs.keys())}")
            
            # Get phone number
            phone = (contact_attrs.get('primaryPhone') or 
                    contact_attrs.get('cellPhone') or 
                    contact_attrs.get('homePhone') or 
                    contact_attrs.get('workPhone') or '')
            
            if isinstance(phone, dict):
                phone = phone.get('number', '')
            
            # Get DOB
            dob = (contact_attrs.get('date_of_birth') or 
                  contact_attrs.get('dateOfBirth') or 
                  contact_attrs.get('birthDate') or 
                  contact_attrs.get('dob') or '')
            
            logger.info(f"DOB from standard fields: {dob}")
            
            # Get primary address
            primary_address = contact_attrs.get('primaryAddress', {})
            
            return {
                'phone': str(phone),
                'dob': str(dob),
                'address_line1': primary_address.get('addressLine1', ''),
                'address_city': primary_address.get('city', ''),
                'address_state': primary_address.get('state', {}).get('code', '') if isinstance(primary_address.get('state'), dict) else str(primary_address.get('state', '')),
                'address_postal_code': primary_address.get('postalCode', '')
            }
            
        except requests.RequestException as e:
            logger.error(f"Failed to get contact details: {e}")
            return {}

    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number for comparison"""
        if not phone:
            return ''
        normalized = ''.join(c for c in str(phone) if c.isdigit())
        if len(normalized) == 11 and normalized.startswith('1'):
            normalized = normalized[1:]
        return normalized

    def get_policy_coverages(self, policy_id: str) -> List[Dict]:
        """Get basic policy coverage information"""
        try:
            # Get main policy data for financial info
            policy_url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}"
            policy_response = requests.get(policy_url, headers=self.auth_headers, timeout=10)
            policy_response.raise_for_status()
            
            policy_data = policy_response.json()
            policy_attrs = policy_data.get('data', {}).get('attributes', {})
            
            # Get coverage lines
            lines_url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}/lines"
            lines_response = requests.get(lines_url, headers=self.auth_headers, timeout=10)
            lines_response.raise_for_status()
            
            lines_data = lines_response.json()
            lines = lines_data.get('data', [])
            
            # Build coverage summary
            coverage_lines = []
            for line in lines:
                attrs = line.get('attributes', {})
                coverage_lines.append({
                    'coverage_type': attrs.get('displayName'),
                    'line_id': attrs.get('id'),
                    'pattern_code': attrs.get('patternCode')
                })
            
            coverage_info = {
                'policy_id': policy_id,
                'policy_number': policy_attrs.get('policyNumber'),
                'product_type': policy_attrs.get('product', {}).get('displayName'),
                'coverage_lines': coverage_lines,
                'total_cost': policy_attrs.get('totalCost'),
                'total_premium': policy_attrs.get('totalPremium'),
                'currency': policy_attrs.get('preferredCoverageCurrency'),
                'effective_date': policy_attrs.get('periodStart'),
                'expiration_date': policy_attrs.get('periodEnd')
            }
            
            return [coverage_info]
            
        except Exception as e:
            logger.error(f"Error getting policy coverages: {str(e)}")
            return []
