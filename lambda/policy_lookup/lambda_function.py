import json
import requests
import base64
import os
import logging
from typing import Dict, List, Optional
from urllib.parse import quote

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    """
    Lambda function to search for policies by contact phone number.
    Uses Guidewire Policy Search API for scalability.
    """
    try:
        # Extract phone number from Amazon Connect event
        phone_number = extract_phone_from_connect_event(event)
        
        if not phone_number:
            return {'error': 'phone_number is required'}
        
        # Extract optional filter parameters
        details = event.get('Details', {})
        parameters = details.get('Parameters', {})
        policy_type = parameters.get('policy_type', '').strip().lower()
        dob_filter = parameters.get('dob', '').strip()
        policy_number_filter = parameters.get('policy_number', '').strip()
        
        # Initialize API client
        api_client = GuidewireAPIClient()
        
        # Search for policies by phone number using search API
        policies = api_client.search_policies_by_phone(phone_number)
        
        # Filter policies if disambiguation parameters provided
        if policy_type and len(policies) > 1:
            logger.info(f"Filtering by policy type: {policy_type}")
            policies = [p for p in policies if policy_type in (p.get('product_code') or '').lower()]
        
        if dob_filter and len(policies) > 1:
            logger.info(f"Filtering by DOB: {dob_filter}")
            policies = [p for p in policies if p.get('dob') == dob_filter]
        
        if policy_number_filter and len(policies) > 1:
            logger.info(f"Filtering by policy number (last 4): {policy_number_filter}")
            policies = [p for p in policies if (p.get('policy_number') or '').endswith(policy_number_filter)]
        
        # Determine multiple contact scenario
        multiple_scenario = 'single'
        disambiguation_method = 'none'
        
        if len(policies) > 1:
            # Check if all policies have the same primary insured name
            names = set()
            for p in policies:
                name = f"{p.get('customer_first_name', '')} {p.get('customer_last_name', '')}".strip()
                if name:
                    names.add(name)
            
            if len(names) == 1:
                # Same person - check if different policy types
                multiple_scenario = 'same_person'
                product_codes = set(p.get('product_code', '') for p in policies)
                disambiguation_method = 'policy_type' if len(product_codes) > 1 else 'policy_number'
            else:
                # Different people
                multiple_scenario = 'different_people'
                disambiguation_method = 'dob'
        
        # Return completely flat dictionary for Amazon Connect external attributes
        result = {
            'phone_number': phone_number,
            'policies_found': str(len(policies)),
            'multipolicy': str(1 if len(policies) > 1 else 0),
            'multipleContactScenario': multiple_scenario,
            'disambiguationMethod': disambiguation_method
        }
        
        # Add flattened first policy fields
        if policies:
            first_policy = policies[0]
            
            # Create full address
            street = first_policy.get('street', '')
            city = first_policy.get('city', '')
            state = first_policy.get('state', '')
            postal_code = first_policy.get('postal_code', '')
            
            address_parts = [part for part in [street, city, state, postal_code] if part]
            full_address = ', '.join(address_parts)
            
            result.update({
                'customerFirstName': first_policy.get('customer_first_name', ''),
                'customerLastName': first_policy.get('customer_last_name', ''),
                'contactNumber': first_policy.get('contact_number', ''),
                'dob': first_policy.get('dob', ''),
                'street': street,
                'city': city,
                'state': state,
                'postalCode': postal_code,
                'fullAddress': full_address,
                'contactAddressLine1': first_policy.get('contact_address_line1', ''),
                'contactAddressCity': first_policy.get('contact_address_city', ''),
                'contactAddressState': first_policy.get('contact_address_state', ''),
                'contactAddressPostalCode': first_policy.get('contact_address_postal_code', ''),
                'vcustomerFirstName': quote(first_policy.get('customer_first_name', '')),
                'vcustomerLastName': quote(first_policy.get('customer_last_name', '')),
                'vcontactNumber': quote(first_policy.get('contact_number', '')),
                'vdob': quote(first_policy.get('dob', '')),
                'vstreet': quote(street),
                'vcity': quote(city),
                'vstate': quote(state),
                'vpostalCode': quote(postal_code),
                'vfullAddress': quote(full_address),
                'policyNumber': first_policy.get('policy_number', ''),
                'primaryInsuredId': first_policy.get('primary_insured_id', ''),
                'policyId': first_policy.get('policy_id', ''),
                'productCode': first_policy.get('product_code', ''),
                'effectiveDate': first_policy.get('effective_date', ''),
                'expirationDate': first_policy.get('expiration_date', ''),
                'status': first_policy.get('status', '')
            })
        else:
            # Set empty values if no policies found
            result.update({
                'customerFirstName': '', 'customerLastName': '', 'contactNumber': '',
                'dob': '', 'street': '', 'city': '', 'state': '', 'postalCode': '',
                'fullAddress': '', 'contactAddressLine1': '', 'contactAddressCity': '',
                'contactAddressState': '', 'contactAddressPostalCode': '',
                'vcustomerFirstName': '', 'vcustomerLastName': '', 'vcontactNumber': '',
                'vdob': '', 'vstreet': '', 'vcity': '', 'vstate': '', 'vpostalCode': '',
                'vfullAddress': '', 'policyNumber': '', 'primaryInsuredId': '',
                'policyId': '', 'productCode': '', 'effectiveDate': '',
                'expirationDate': '', 'status': ''
            })
        
        return result
        
    except Exception as e:
        logger.error(f"Lambda failed: {str(e)}")
        return {'error': str(e)}

def extract_phone_from_connect_event(event: Dict) -> Optional[str]:
    """Extract phone number from Amazon Connect event"""
    details = event.get('Details', {})
    contact_data = details.get('ContactData', {})
    attributes = contact_data.get('Attributes', {})
    
    # Check for test override attribute first
    test_phone = attributes.get('testPhoneNumber', '').strip()
    if test_phone:
        logger.info(f"Using test phone number override: {test_phone}")
        return test_phone
    
    # Try customer endpoint
    customer_endpoint = contact_data.get('CustomerEndpoint', {})
    if customer_endpoint.get('Address'):
        return customer_endpoint['Address']
    
    # Try parameters
    parameters = details.get('Parameters', {})
    if parameters.get('phone_number'):
        return parameters['phone_number']
    
    # Try attributes
    if attributes.get('phone_number'):
        return attributes['phone_number']
    
    return None

class GuidewireAPIClient:
    def __init__(self):
        self.pc_api_root = os.environ.get('PC_API_ROOT')
        self.cc_api_root = os.environ.get('CC_API_ROOT')
        
        if not self.pc_api_root:
            raise ValueError("PC_API_ROOT environment variable required")
        
        # Get credentials from Secrets Manager
        credentials = self._get_credentials()
        self.username = credentials['username']
        self.password = credentials['password']
        self.auth = self._get_auth_header()
    
    def _get_credentials(self) -> Dict[str, str]:
        """Retrieve credentials from AWS Secrets Manager"""
        import boto3
        import json
        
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
        """
        Search policies by phone using policy search API (primary) or account search API (fallback).
        """
        # Try policy search first (works now)
        policies = self._search_policies_direct(phone_number)
        if policies:
            return policies
        
        # Fallback to account search (for when advanced search is enabled)
        logger.info("Policy search returned no results, trying account search")
        return self._search_via_accounts(phone_number)
    
    def _search_policies_direct(self, phone_number: str) -> List[Dict]:
        """Search policies directly using policy search API"""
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
                response = requests.post(url, headers=self.auth, json=payload, timeout=15)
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
    
    def _search_via_accounts(self, phone_number: str) -> List[Dict]:
        """Search accounts by phone, then get policies (fallback method)"""
        url = f"{self.pc_api_root}/account/v1/search/accounts"
        logger.info(f"Trying account search at {url}")
        
        normalized_phone = self._normalize_phone(phone_number)
        phone_formats = [phone_number, normalized_phone]
        if normalized_phone and len(normalized_phone) == 10:
            phone_formats.extend([f"{normalized_phone[:3]}-{normalized_phone[3:6]}-{normalized_phone[6:]}"])
        
        seen = set()
        phone_formats = [x for x in phone_formats if not (x in seen or seen.add(x))]
        logger.info(f"Account search will try formats: {phone_formats}")
        
        for phone_format in phone_formats:
            payload = {"data": {"attributes": {"phone": phone_format}}}
            logger.info(f"Account search trying phone: {phone_format}")
            try:
                response = requests.post(url, headers=self.auth, json=payload, timeout=15)
                response.raise_for_status()
                logger.info(f"Account search status: {response.status_code}")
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
                else:
                    logger.warning(f"Account search returned {response.status_code}: {response.text[:200]}")
            except requests.RequestException as e:
                logger.warning(f"Account search failed: {e}")
        logger.info("Account search completed with no results")
        return []
    
    def _get_account_policies(self, account_id: str) -> List[Dict]:
        url = f"{self.pc_api_root}/account/v1/accounts/{account_id}/policies"
        try:
            response = requests.get(url, headers=self.auth, timeout=10)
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
            response = requests.get(url, headers=self.auth, timeout=10)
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
            logger.info(f"Policy {policy_id} primary insured ID: {primary_insured_id}")
            contact_details = self._get_contact_details(policy_id, primary_insured_id) if primary_insured_id else {}
            
            # If DOB not found, try account contact API
            if not contact_details.get('dob') and primary_insured_id:
                account_number = policy_attrs.get('accountNumber')
                if account_number:
                    account_dob = self._get_account_contact_dob(account_number, primary_insured_id)
                    if account_dob:
                        contact_details['dob'] = account_dob
            
            # If still no DOB, try Common API
            if not contact_details.get('dob') and primary_insured_id:
                common_dob = self._get_common_contact_dob(primary_insured_id)
                if common_dob:
                    contact_details['dob'] = common_dob
            
            logger.info(f"Contact details for policy {policy_id}: phone={contact_details.get('phone')}, dob={contact_details.get('dob')}")
            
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
            response = requests.get(url, headers=self.auth, timeout=10)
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
            
            # Check officialIds for DOB if not found
            if not dob:
                official_ids = contact_attrs.get('officialIds', [])
                logger.info(f"Checking {len(official_ids)} officialIds for DOB")
                for official_id in official_ids:
                    if isinstance(official_id, dict):
                        id_type = official_id.get('officialIdType', {}).get('code', '')
                        if 'birth' in id_type.lower() or 'dob' in id_type.lower():
                            dob = official_id.get('officialIdValue', '')
                            logger.info(f"Found DOB in officialIds: {dob}")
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
            response = requests.get(url, headers=self.auth, timeout=10)
            if response.status_code == 200:
                contact_data = response.json()
                contact_attrs = contact_data.get('data', {}).get('attributes', {})
                
                # Try dateOfBirth first
                dob = contact_attrs.get('dateOfBirth', '')
                
                # Check officialIds if not found
                if not dob:
                    official_ids = contact_attrs.get('officialIds', [])
                    for official_id in official_ids:
                        if isinstance(official_id, dict):
                            id_type = official_id.get('officialIdType', {}).get('code', '')
                            if 'birth' in id_type.lower() or 'dob' in id_type.lower():
                                dob = official_id.get('officialIdValue', '')
                                break
                
                if dob:
                    logger.info(f"Found DOB from account contact: {dob}")
                    return str(dob)
        except requests.RequestException as e:
            logger.warning(f"Failed to get account contact DOB: {e}")
        return ''
    
    def _get_common_contact_dob(self, contact_id: str) -> str:
        """Get DOB from Common API contact endpoint as final fallback"""
        url = f"{self.pc_api_root}/contact/v1/contacts/{contact_id}"
        try:
            response = requests.get(url, headers=self.auth, timeout=10)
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
                
                if dob:
                    logger.info(f"Found DOB from Common API: {dob}")
                    return str(dob)
        except requests.RequestException as e:
            logger.warning(f"Failed to get Common API contact DOB: {e}")
        return ''
    
    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number for comparison"""
        if not phone:
            return ''
        normalized = ''.join(c for c in str(phone) if c.isdigit())
        if len(normalized) == 11 and normalized.startswith('1'):
            normalized = normalized[1:]
        return normalized
