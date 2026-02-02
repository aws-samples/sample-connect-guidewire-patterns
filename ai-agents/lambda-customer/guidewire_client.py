"""Guidewire API client for PolicyCenter and ClaimCenter - Based on working implementation"""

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
        
        self.auth_header = self._get_auth_header()
    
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
            logger.warning("Failed to retrieve credentials from Secrets Manager")
            raise
    
    def _get_auth_header(self) -> Dict[str, str]:
        """Create basic auth header"""
        credentials = self._get_credentials()
        auth_string = base64.b64encode(f"{credentials['username']}:{credentials['password']}".encode()).decode('ascii')
        return {
            'Authorization': f'Basic {auth_string}',
            'Content-Type': 'application/json'
        }
    
    def search_policies_by_phone(self, phone_number: str) -> List[Dict]:
        """Search policies by phone using policy search API (primary) or account search API (fallback)"""
        policies = self._search_policies_direct(phone_number)
        if policies:
            return policies
        
        logger.info("Policy search returned no results, trying account search")
        return self._search_via_accounts(phone_number)
    
    def _search_policies_direct(self, phone_number: str) -> List[Dict]:
        """Search policies directly using policy search API"""
        url = f"{self.pc_api_root}/policy/v1/search/policies"
        logger.info("Searching policies by phone")
        
        normalized_phone = self._normalize_phone(phone_number)
        phone_formats = [phone_number, normalized_phone]
        if normalized_phone and len(normalized_phone) == 10:
            phone_formats.extend([f"{normalized_phone[:3]}-{normalized_phone[3:6]}-{normalized_phone[6:]}"])
        
        seen = set()
        phone_formats = [x for x in phone_formats if not (x in seen or seen.add(x))]
        
        for phone_format in phone_formats:
            payload = {"data": {"attributes": {"phone": phone_format}}}
            try:
                response = requests.post(url, headers=self.auth_header, json=payload, timeout=15)
                if response.status_code == 200:
                    data = response.json().get('data', [])
                    logger.info(f"Policy search found {len(data)} policies")
                    if data:
                        policies = []
                        for p in data:
                            policy_id = p.get('attributes', {}).get('policyId')
                            if policy_id:
                                policy_details = self._get_policy_details(policy_id)
                                if policy_details:
                                    policies.append(policy_details)
                        if policies:
                            return policies
            except requests.RequestException as e:
                logger.warning(f"Policy search failed: {e}")
        return []
    
    def _search_via_accounts(self, phone_number: str) -> List[Dict]:
        """Search accounts by phone, then get policies (fallback method)"""
        url = f"{self.pc_api_root}/account/v1/search/accounts"
        
        normalized_phone = self._normalize_phone(phone_number)
        phone_formats = [phone_number, normalized_phone]
        if normalized_phone and len(normalized_phone) == 10:
            phone_formats.extend([f"{normalized_phone[:3]}-{normalized_phone[3:6]}-{normalized_phone[6:]}"])
        
        seen = set()
        phone_formats = [x for x in phone_formats if not (x in seen or seen.add(x))]
        
        for phone_format in phone_formats:
            payload = {"data": {"attributes": {"phone": phone_format}}}
            try:
                response = requests.post(url, headers=self.auth_header, json=payload, timeout=15)
                if response.status_code == 200:
                    accounts = response.json().get('data', [])
                    logger.info(f"Account search found {len(accounts)} accounts")
                    all_policies = []
                    for account in accounts:
                        account_id = account.get('attributes', {}).get('id')
                        if account_id:
                            policies = self._get_account_policies(account_id)
                            for policy in policies:
                                policy_id = policy.get('attributes', {}).get('id')
                                if policy_id:
                                    policy_details = self._get_policy_details(policy_id)
                                    if policy_details:
                                        all_policies.append(policy_details)
                    if all_policies:
                        return all_policies
            except requests.RequestException as e:
                logger.warning(f"Account search failed: {e}")
        return []
    
    def _get_account_policies(self, account_id: str) -> List[Dict]:
        """Get policies for an account"""
        url = f"{self.pc_api_root}/account/v1/accounts/{account_id}/policies"
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            response.raise_for_status()
            return response.json().get('data', [])
        except requests.RequestException:
            return []
    
    def _get_policy_details(self, policy_id: str) -> Optional[Dict]:
        """Get detailed policy information"""
        if not policy_id:
            return None
            
        url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}"
        
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            response.raise_for_status()
            
            policy_data = response.json()
            policy_attrs = policy_data.get('data', {}).get('attributes', {})
            
            # Extract names from displayName
            display_name = policy_attrs.get('primaryInsured', {}).get('displayName', '')
            name_parts = display_name.split(' ') if display_name else []
            first_name = name_parts[0] if name_parts else ''
            last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ''
            
            # Get contact details
            primary_insured_id = policy_attrs.get('primaryInsured', {}).get('id')
            contact_details = self._get_contact_details(policy_id, primary_insured_id) if primary_insured_id else {}
            
            # Fallback DOB searches
            if not contact_details.get('dob') and primary_insured_id:
                account_number = policy_attrs.get('accountNumber')
                if account_number:
                    account_dob = self._get_account_contact_dob(account_number, primary_insured_id)
                    if account_dob:
                        contact_details['dob'] = account_dob
            
            if not contact_details.get('dob') and primary_insured_id:
                common_dob = self._get_common_contact_dob(primary_insured_id)
                if common_dob:
                    contact_details['dob'] = common_dob
            
            # Get address from policyAddress
            policy_address = policy_attrs.get('policyAddress', {})
            primary_location = policy_attrs.get('primaryLocation', {})
            
            return {
                'policy_id': policy_id,
                'policy_number': policy_attrs.get('policyNumber'),
                'product_code': policy_attrs.get('productCode'),
                'primary_insured_id': primary_insured_id,
                'primary_location': primary_location,
                'effective_date': policy_attrs.get('effectiveDate'),
                'expiration_date': policy_attrs.get('expirationDate'),
                'status': policy_attrs.get('status'),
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
                'contact_address_postal_code': contact_details.get('address_postal_code', '')
            }
            
        except requests.RequestException as e:
            logger.error(f"Failed to get policy details for {policy_id}: {e}")
            return None
    
    def _get_contact_details(self, policy_id: str, contact_id: str) -> Dict:
        """Get contact details including phone, DOB, and address"""
        if not contact_id or not policy_id:
            return {}
            
        url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}/contacts/{contact_id}"
        
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            response.raise_for_status()
            
            contact_data = response.json()
            contact_attrs = contact_data.get('data', {}).get('attributes', {})
            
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
            
            # Check officialIds for DOB if not found
            if not dob:
                official_ids = contact_attrs.get('officialIds', [])
                for official_id in official_ids:
                    if isinstance(official_id, dict):
                        id_type = official_id.get('officialIdType', {}).get('code', '')
                        if 'birth' in id_type.lower() or 'dob' in id_type.lower():
                            dob = official_id.get('officialIdValue', '')
                            break
            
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
    
    def _get_account_contact_dob(self, account_number: str, contact_id: str) -> str:
        """Get DOB from account contact API as fallback"""
        url = f"{self.pc_api_root}/account/v1/accounts/{account_number}/contacts/{contact_id}"
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            if response.status_code == 200:
                contact_data = response.json()
                contact_attrs = contact_data.get('data', {}).get('attributes', {})
                
                dob = contact_attrs.get('dateOfBirth', '')
                
                if not dob:
                    official_ids = contact_attrs.get('officialIds', [])
                    for official_id in official_ids:
                        if isinstance(official_id, dict):
                            id_type = official_id.get('officialIdType', {}).get('code', '')
                            if 'birth' in id_type.lower() or 'dob' in id_type.lower():
                                dob = official_id.get('officialIdValue', '')
                                break
                
                return str(dob) if dob else ''
        except requests.RequestException:
            pass
        return ''
    
    def _get_common_contact_dob(self, contact_id: str) -> str:
        """Get DOB from Common API contact endpoint as final fallback"""
        url = f"{self.pc_api_root}/contact/v1/contacts/{contact_id}"
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            if response.status_code == 200:
                contact_data = response.json()
                contact_attrs = contact_data.get('data', {}).get('attributes', {})
                
                dob = contact_attrs.get('dateOfBirth', '')
                if not dob:
                    official_ids = contact_attrs.get('officialIds', [])
                    for official_id in official_ids:
                        if isinstance(official_id, dict):
                            id_type = official_id.get('officialIdType', {}).get('code', '')
                            if 'birth' in id_type.lower() or 'dob' in id_type.lower():
                                dob = official_id.get('officialIdValue', '')
                                break
                
                return str(dob) if dob else ''
        except requests.RequestException:
            pass
        return ''
    
    def get_contact_details_by_id(self, contact_id: str) -> Optional[Dict]:
        """Get contact details by contact ID - using Common API"""
        if not contact_id:
            return None
            
        url = f"{self.pc_api_root}/contact/v1/contacts/{contact_id}"
        
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            response.raise_for_status()
            
            contact_data = response.json()
            contact_attrs = contact_data.get('data', {}).get('attributes', {})
            
            # Get phone number
            phone = (contact_attrs.get('primaryPhone') or 
                    contact_attrs.get('cellPhone') or 
                    contact_attrs.get('homePhone') or 
                    contact_attrs.get('workPhone') or '')
            
            if isinstance(phone, dict):
                phone = phone.get('number', '')
            
            # Get DOB
            dob = (contact_attrs.get('dateOfBirth') or 
                  contact_attrs.get('date_of_birth') or 
                  contact_attrs.get('birthDate') or '')
            
            # Check officialIds for DOB if not found
            if not dob:
                official_ids = contact_attrs.get('officialIds', [])
                for official_id in official_ids:
                    if isinstance(official_id, dict):
                        id_type = official_id.get('officialIdType', {}).get('code', '')
                        if 'birth' in id_type.lower() or 'dob' in id_type.lower():
                            dob = official_id.get('officialIdValue', '')
                            break
            
            # Get primary address
            primary_address = contact_attrs.get('primaryAddress', {})
            
            return {
                'contact_id': contact_id,
                'first_name': contact_attrs.get('firstName', ''),
                'last_name': contact_attrs.get('lastName', ''),
                'display_name': contact_attrs.get('displayName', ''),
                'phone': str(phone),
                'email': contact_attrs.get('emailAddress1', ''),
                'dob': str(dob),
                'address': {
                    'street': primary_address.get('addressLine1', ''),
                    'city': primary_address.get('city', ''),
                    'state': primary_address.get('state', {}).get('code', '') if isinstance(primary_address.get('state'), dict) else str(primary_address.get('state', '')),
                    'postal_code': primary_address.get('postalCode', '')
                }
            }
            
        except requests.RequestException as e:
            logger.error(f"Failed to get contact details for {contact_id}: {e}")
            return None
    
    def get_customer_policies(self, customer_id: str) -> List[Dict]:
        """Get all policies for a customer (assuming customer_id is account_id or contact_id)"""
        # Try as account_id first
        policies = self._get_account_policies(customer_id)
        
        if policies:
            # Convert to detailed policy format
            detailed_policies = []
            for policy in policies:
                policy_id = policy.get('attributes', {}).get('id')
                if policy_id:
                    policy_details = self._get_policy_details(policy_id)
                    if policy_details:
                        detailed_policies.append(policy_details)
            return detailed_policies
        
        # If no policies found as account, try searching by contact
        # This would require additional API calls to find accounts for this contact
        logger.warning(f"No policies found for customer_id: {customer_id}")
        return []
    
    def get_policy_claims(self, policy_number: str) -> List[Dict]:
        """Get claims for a policy using ClaimCenter search API"""
        if not self.cc_api_root:
            logger.warning("CC_API_ROOT not configured - cannot search claims")
            return []
            
        url = f"{self.cc_api_root}/claim/v1/search/claims-v2"
        
        payload = {
            "data": {
                "attributes": {
                    "policyNumber": policy_number
                }
            }
        }
        
        try:
            response = requests.post(url, headers=self.auth_header, json=payload, timeout=15)
            response.raise_for_status()
            
            result = response.json()
            claims_data = result.get('data', [])
            
            # Convert to standardized format
            claims = []
            for claim_data in claims_data:
                claim_attrs = claim_data.get('attributes', {})
                claims.append({
                    'claim_id': claim_attrs.get('id', ''),
                    'claim_number': claim_attrs.get('claimNumber', ''),
                    'policy_number': claim_attrs.get('policyNumber', ''),
                    'status': claim_attrs.get('state', ''),
                    'loss_date': claim_attrs.get('lossDate', ''),
                    'loss_cause': claim_attrs.get('lossCause', {}).get('code', ''),
                    'description': claim_attrs.get('description', ''),
                    'created_date': claim_attrs.get('createTime', ''),
                    'close_date': claim_attrs.get('closeDate', '')
                })
            
            return claims
            
        except requests.RequestException as e:
            logger.error(f"Failed to get claims for policy {policy_number}: {e}")
            return []
    
    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number for comparison"""
        if not phone:
            return ''
        normalized = ''.join(c for c in str(phone) if c.isdigit())
        if len(normalized) == 11 and normalized.startswith('1'):
            normalized = normalized[1:]
        return normalized
