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
        if not self.cc_api_root:
            raise ValueError("CC_API_ROOT environment variable required")
        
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
    
    def create_claim(self, policy_number, primary_insured_id, primary_location, description, loss_date, loss_cause, fault_rating="nofault"):
        """Create claim using ClaimCenter API - from working implementation"""
        
        url = f"{self.cc_api_root}/composite/v1/composite"
        
        # Build claim payload with correct ClaimCenter API structure
        claim_payload = {
            "requests": [
                {
                    "method": "post",
                    "uri": "/claim/v1/claims",
                    "body": {
                        "data": {
                            "attributes": {
                                "description": description,
                                "lossDate": loss_date,
                                "policyNumber": policy_number,
                                "reportedByType": {"code": "self"},
                                "reporter": {"policySystemId": primary_insured_id},
                                "lossCause": {"code": loss_cause},
                                "faultRating": {"code": fault_rating},
                                "lossLocation": {
                                    "addressLine1": primary_location.get("addressLine1", primary_location.get("street", "")),
                                    "city": primary_location.get("city", ""),
                                    "state": {"code": primary_location.get("state") if isinstance(primary_location.get("state"), str) else primary_location.get("state", {}).get("code", "")},
                                    "postalCode": primary_location.get("postalCode", primary_location.get("postal_code", ""))
                                }
                            }
                        }
                    },
                    "vars": [
                        {
                            "name": "claimId",
                            "path": "$.data.attributes.id"
                        }
                    ]
                },
                {
                    "method": "post",
                    "uri": "/claim/v1/claims/${claimId}/submit"
                }
            ]
        }
        
        try:
            logger.info(f"Creating claim with payload: {json.dumps(claim_payload, default=str)}")
            
            response = requests.post(url, headers=self.auth_header, json=claim_payload, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            logger.info(f"Claim creation response: {json.dumps(result, default=str)}")
            
            # Extract claim number from response - use the last response (submitted claim)
            claim_number = None
            if result.get("responses") and len(result["responses"]) > 0:
                last_response = result["responses"][-1]
                if last_response.get("body", {}).get("data", {}).get("attributes"):
                    claim_number = last_response["body"]["data"]["attributes"].get("claimNumber")
            
            return {
                "success": True,
                "claim_number": claim_number,
                "response": result
            }
            
        except requests.exceptions.RequestException as e:
            logger.error(f"HTTP error creating claim: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response status: {e.response.status_code}")
                logger.error(f"Response text: {e.response.text}")
            return {
                "success": False,
                "error": str(e)
            }
        except Exception as e:
            logger.error(f"Unexpected error creating claim: {str(e)}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    def search_claims(self, customer_id=None, policy_number=None, claim_number=None, status=None, limit=20):
        """Search claims using ClaimCenter search API - POST /claim/v1/search/claims-v2"""
        url = f"{self.cc_api_root}/claim/v1/search/claims-v2"
        
        # Build search payload based on available criteria
        payload = {"data": {"attributes": {}}}
        
        if claim_number:
            payload["data"]["attributes"]["claimNumber"] = claim_number
        elif policy_number:
            payload["data"]["attributes"]["policyNumber"] = policy_number
        elif customer_id:
            # For customer_id, we'll need to search by name or other identifier
            # This is a limitation - ClaimCenter search doesn't directly support customer_id
            logger.warning("ClaimCenter search doesn't support direct customer_id search")
            return []
        else:
            logger.warning("No valid search criteria provided for claim search")
            return []
        
        # Add archived search if needed
        if status and status.lower() == 'archived':
            payload["data"]["attributes"]["archivedSearch"] = True
        
        try:
            logger.info(f"Searching claims with payload: {payload}")
            response = requests.post(url, headers=self.auth_header, json=payload, timeout=15)
            response.raise_for_status()
            
            result = response.json()
            claims_data = result.get('data', [])
            
            # Convert to standardized format
            claims = []
            for claim_data in claims_data[:limit]:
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
            logger.error(f"Claim search failed: {e}")
            return []
    
    def get_claim_details(self, claim_id):
        """Get detailed claim information - GET /claim/v1/claims/{claimId}"""
        if not claim_id:
            return None
            
        url = f"{self.cc_api_root}/claim/v1/claims/{claim_id}"
        
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            response.raise_for_status()
            
            result = response.json()
            claim_data = result.get('data', {})
            claim_attrs = claim_data.get('attributes', {})
            
            return {
                'claim_id': claim_id,
                'claim_number': claim_attrs.get('claimNumber', ''),
                'policy_number': claim_attrs.get('policyNumber', ''),
                'status': claim_attrs.get('state', ''),
                'loss_date': claim_attrs.get('lossDate', ''),
                'loss_cause': claim_attrs.get('lossCause', {}).get('code', ''),
                'description': claim_attrs.get('description', ''),
                'created_date': claim_attrs.get('createTime', ''),
                'close_date': claim_attrs.get('closeDate', ''),
                'reporter': claim_attrs.get('reporter', {}),
                'loss_location': claim_attrs.get('lossLocation', {}),
                'fault_rating': claim_attrs.get('faultRating', {}).get('code', ''),
                'total_incurred': claim_attrs.get('totalIncurred', {}),
                'total_paid': claim_attrs.get('totalPaid', {}),
                'assigned_user': claim_attrs.get('assignedUser', {}),
                'assigned_group': claim_attrs.get('assignedGroup', {})
            }
            
        except requests.RequestException as e:
            logger.error(f"Failed to get claim details for {claim_id}: {e}")
            return None
    
    def get_claim_activities(self, claim_id):
        """Get claim activities/updates - GET /claim/v1/claims/{claimId}/activities"""
        if not claim_id:
            return []
            
        url = f"{self.cc_api_root}/claim/v1/claims/{claim_id}/activities"
        
        try:
            response = requests.get(url, headers=self.auth_header, timeout=10)
            response.raise_for_status()
            
            result = response.json()
            activities_data = result.get('data', [])
            
            activities = []
            for activity_data in activities_data:
                activity_attrs = activity_data.get('attributes', {})
                activities.append({
                    'activity_id': activity_attrs.get('id', ''),
                    'subject': activity_attrs.get('subject', ''),
                    'description': activity_attrs.get('description', ''),
                    'status': activity_attrs.get('status', ''),
                    'priority': activity_attrs.get('priority', ''),
                    'due_date': activity_attrs.get('targetDate', ''),
                    'created_date': activity_attrs.get('createTime', ''),
                    'assigned_user': activity_attrs.get('assignedUser', {}),
                    'activity_type': activity_attrs.get('activityType', {}).get('code', '')
                })
            
            return activities
            
        except requests.RequestException as e:
            logger.error(f"Failed to get claim activities for {claim_id}: {e}")
            return []
    
    def _normalize_phone(self, phone: str) -> str:
        """Normalize phone number for comparison"""
        if not phone:
            return ''
        normalized = ''.join(c for c in str(phone) if c.isdigit())
        if len(normalized) == 11 and normalized.startswith('1'):
            normalized = normalized[1:]
        return normalized
