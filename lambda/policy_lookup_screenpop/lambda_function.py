import json
import requests
import base64
import os
import logging
from typing import Dict, List, Optional
from urllib.parse import quote

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    """Lambda function to search for policies by contact phone number"""
    logger.info(f"=== LAMBDA START ===\nEvent: {json.dumps(event, default=str)}")
    
    try:
        phone_number = extract_phone_from_connect_event(event)
        logger.info(f"Extracted phone: '{phone_number}'")
        
        if not phone_number:
            logger.error("No phone number found")
            return {'error': 'phone_number is required'}
        
        api_client = GuidewireAPIClient()
        policies = api_client.search_policies_by_phone(phone_number)
        
        result = {
            'phone_number': phone_number,
            'policies_found': str(len(policies)),
            'multipolicy': str(1 if len(policies) > 1 else 0)
        }
        
        if policies:
            first_policy = policies[0]
            result.update({
                'customerFirstName': first_policy.get('customer_first_name', ''),
                'customerLastName': first_policy.get('customer_last_name', ''),
                'contactNumber': first_policy.get('contact_number', ''),
                'street': first_policy.get('street', ''),
                'city': first_policy.get('city', ''),
                'state': first_policy.get('state', ''),
                'postalCode': first_policy.get('postal_code', ''),
                'vcustomerFirstName': quote(first_policy.get('customer_first_name', '')),
                'vcustomerLastName': quote(first_policy.get('customer_last_name', '')),
                'vcontactNumber': quote(first_policy.get('contact_number', '')),
                'vstreet': quote(first_policy.get('street', '')),
                'vcity': quote(first_policy.get('city', '')),
                'vstate': quote(first_policy.get('state', '')),
                'vpostalCode': quote(first_policy.get('postal_code', '')),
                'policyNumber': first_policy.get('policy_number', ''),
                'primaryInsuredId': first_policy.get('primary_insured_id', ''),
                'policyId': first_policy.get('policy_id', ''),
                'productCode': first_policy.get('product_code', ''),
                'effectiveDate': first_policy.get('effective_date', ''),
                'expirationDate': first_policy.get('expiration_date', ''),
                'status': first_policy.get('status', '')
            })
        else:
            result.update({
                'customerFirstName': '', 'customerLastName': '', 'contactNumber': '',
                'street': '', 'city': '', 'state': '', 'postalCode': '',
                'vcustomerFirstName': '', 'vcustomerLastName': '', 'vcontactNumber': '',
                'vstreet': '', 'vcity': '', 'vstate': '', 'vpostalCode': '',
                'policyNumber': '', 'primaryInsuredId': '', 'policyId': '',
                'productCode': '', 'effectiveDate': '', 'expirationDate': '', 'status': ''
            })
        
        logger.info(f"=== LAMBDA END === Found {len(policies)} policies")
        logger.info(f"Returning result: {json.dumps(result, default=str)}")
        logger.info("About to return - no exceptions")
        return result
        
    except Exception as e:
        logger.error(f"Lambda failed: {str(e)}", exc_info=True)
        return {'error': str(e)}

def extract_phone_from_connect_event(event: Dict) -> Optional[str]:
    """Extract phone number from Amazon Connect event"""
    details = event.get('Details', {})
    contact_data = details.get('ContactData', {})
    
    customer_endpoint = contact_data.get('CustomerEndpoint', {})
    if customer_endpoint.get('Address'):
        return customer_endpoint['Address']
    
    parameters = details.get('Parameters', {})
    if parameters.get('phone_number'):
        return parameters['phone_number']
    
    attributes = contact_data.get('Attributes', {})
    if attributes.get('phone_number'):
        return attributes['phone_number']
    
    return None

class GuidewireAPIClient:
    def __init__(self):
        self.pc_api_root = os.environ.get('PC_API_ROOT')
        
        if not self.pc_api_root:
            raise ValueError("PC_API_ROOT environment variable required")
        
        credentials = self._get_credentials()
        auth_string = f"{credentials['username']}:{credentials['password']}"
        encoded = base64.b64encode(auth_string.encode()).decode('ascii')
        self.auth = {'Authorization': f'Basic {encoded}'}
    
    def _get_credentials(self):
        """Retrieve credentials from AWS Secrets Manager"""
        import boto3
        
        secret_arn = os.environ.get('GUIDEWIRE_SECRET_ARN')
        if not secret_arn:
            raise ValueError("GUIDEWIRE_SECRET_ARN environment variable required")
        
        client = boto3.client('secretsmanager')
        
        try:
            response = client.get_secret_value(SecretId=secret_arn)
            secret = json.loads(response['SecretString'])
            return {
                'username': secret['username'],
                'password': secret['password']
            }
        except Exception as e:
            logger.error(f"Failed to retrieve credentials: {e}")
            raise
    
    def search_policies_by_phone(self, phone_number: str) -> List[Dict]:
        """Main workflow to search policies by phone number"""
        matching_policies = []
        
        if not self._test_api_connection():
            return []
        
        accounts = self._get_accounts()
        if not accounts:
            return []
        
        personal_accounts = []
        commercial_accounts = []
        
        for account in accounts:
            account_holder = account.get('attributes', {}).get('accountHolder', {})
            contact_subtype = account_holder.get('contactSubtype', 'Unknown')
            if contact_subtype == 'Person':
                personal_accounts.append(account)
            else:
                commercial_accounts.append(account)
        
        accounts = personal_accounts + commercial_accounts
        
        for account in accounts:
            account_id = account.get('attributes', {}).get('id')
            policy_holder_id = account.get('attributes', {}).get('accountHolder', {}).get('id')
            
            if not account_id or not policy_holder_id:
                continue
            
            if self._check_phone_match(account_id, policy_holder_id, phone_number):
                policies = self._get_account_policies(account_id)
                for policy in policies:
                    policy_id = policy.get('attributes', {}).get('id')
                    policy_details = self._get_policy_details(policy_id)
                    if policy_details:
                        matching_policies.append(policy_details)
        
        return matching_policies
    
    def _test_api_connection(self) -> bool:
        """Test basic API connectivity"""
        url = f"{self.pc_api_root}/account/v1/accounts"
        try:
            response = requests.get(url, headers=self.auth, params={'pageSize': 1}, timeout=10)
            return response.status_code == 200
        except:
            return False
    
    def _get_accounts(self) -> List[Dict]:
        """Get all accounts from PolicyCenter with pagination"""
        url = f"{self.pc_api_root}/account/v1/accounts"
        all_accounts = []
        page_offset = 0
        
        while True:
            params = {'pageSize': 50, 'pageOffset': page_offset}
            
            try:
                response = requests.get(url, headers=self.auth, params=params, timeout=15)
                response.raise_for_status()
                
                accounts = response.json().get('data', [])
                if not accounts:
                    break
                    
                all_accounts.extend(accounts)
                
                if len(accounts) < 50 or len(all_accounts) >= 500:
                    break
                    
                page_offset += 50
                
            except requests.RequestException:
                break
        
        return all_accounts
    
    def _check_phone_match(self, account_id: str, contact_id: str, target_phone: str) -> bool:
        """Check if account holder's phone matches target phone"""
        url = f"{self.pc_api_root}/account/v1/accounts/{account_id}/contacts/{contact_id}"
        
        try:
            response = requests.get(url, headers=self.auth, timeout=10)
            if response.status_code == 404:
                return False
                
            response.raise_for_status()
            contact_info = response.json().get('data', {}).get('attributes', {})
            
            normalized_target = self._normalize_phone(target_phone)
            phone_fields = ['primaryPhone', 'workPhone', 'cellPhone', 'homePhone', 'phone']
            
            for field in phone_fields:
                contact_phone = contact_info.get(field)
                if contact_phone:
                    if isinstance(contact_phone, dict):
                        for key in ['number', 'displayName']:
                            phone_value = contact_phone.get(key)
                            if phone_value and self._normalize_phone(phone_value) == normalized_target:
                                return True
                    else:
                        if self._normalize_phone(str(contact_phone)) == normalized_target:
                            return True
            
            return False
            
        except requests.RequestException:
            return False
    
    def _get_account_policies(self, account_id: str) -> List[Dict]:
        """Get policies for a specific account"""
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
            
            policy_attrs = response.json().get('data', {}).get('attributes', {})
            
            display_name = policy_attrs.get('primaryInsured', {}).get('displayName', '')
            name_parts = display_name.split(' ') if display_name else []
            first_name = name_parts[0] if name_parts else ''
            last_name = ' '.join(name_parts[1:]) if len(name_parts) > 1 else ''
            
            primary_insured_id = policy_attrs.get('primaryInsured', {}).get('id')
            contact_details = self._get_contact_details(policy_id, primary_insured_id) if primary_insured_id else {}
            
            policy_address = policy_attrs.get('policyAddress', {})
            
            return {
                'policy_id': policy_id or '',
                'policy_number': policy_attrs.get('policyNumber') or '',
                'product_code': policy_attrs.get('productCode') or '',
                'primary_insured_id': primary_insured_id or '',
                'effective_date': policy_attrs.get('effectiveDate') or '',
                'expiration_date': policy_attrs.get('expirationDate') or '',
                'status': policy_attrs.get('status') or '',
                'customer_first_name': first_name,
                'customer_last_name': last_name,
                'contact_number': contact_details.get('phone', ''),
                'street': policy_address.get('addressLine1', ''),
                'city': policy_address.get('city', ''),
                'state': policy_address.get('state', {}).get('code', ''),
                'postal_code': policy_address.get('postalCode', '')
            }
            
        except requests.RequestException:
            return None
    
    def _get_contact_details(self, policy_id: str, contact_id: str) -> Dict:
        """Get contact details for phone number"""
        if not contact_id or not policy_id:
            return {}
            
        url = f"{self.pc_api_root}/policy/v1/policies/{policy_id}/contacts/{contact_id}"
        
        try:
            response = requests.get(url, headers=self.auth, timeout=10)
            response.raise_for_status()
            
            contact_attrs = response.json().get('data', {}).get('attributes', {})
            
            phone = (contact_attrs.get('primaryPhone') or 
                    contact_attrs.get('cellPhone') or 
                    contact_attrs.get('homePhone') or 
                    contact_attrs.get('workPhone') or '')
            
            if isinstance(phone, dict):
                phone = phone.get('number', '')
            
            return {'phone': str(phone)}
            
        except requests.RequestException:
            return {}
    
    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number for comparison"""
        if not phone:
            return ''
        normalized = ''.join(c for c in str(phone) if c.isdigit())
        if len(normalized) == 11 and normalized.startswith('1'):
            normalized = normalized[1:]
        return normalized
