"""Claims management tools for Guidewire ClaimCenter"""

import json
import logging
from guidewire_client import GuidewireClient
from schemas import get_success_response, get_error_response

logger = logging.getLogger()
guidewire = GuidewireClient()

def search_claims(params):
    """
    Search claims by various criteria
    
    Expected params:
    - customer_id: str (optional)
    - policy_number: str (optional)
    - claim_number: str (optional)
    - status: str (Open|Closed|Pending|Archived) (optional)
    - loss_date_from: str (YYYY-MM-DD) (optional)
    - loss_date_to: str (YYYY-MM-DD) (optional)
    - limit: int (default 20)
    """
    try:
        customer_id = params.get('customer_id')
        policy_number = params.get('policy_number')
        claim_number = params.get('claim_number')
        status = params.get('status')
        limit = params.get('limit', 20)
        
        logger.info(f"Searching claims with criteria: policy_number={policy_number}, claim_number={claim_number}, status={status}")
        
        # Use working claim search implementation
        claims = guidewire.search_claims(
            customer_id=customer_id,
            policy_number=policy_number,
            claim_number=claim_number,
            status=status,
            limit=limit
        )
        
        if not claims:
            return get_success_response({
                "claims": [],
                "total_found": 0
            }, "No claims found matching criteria")
        
        # Format claims for response
        formatted_claims = []
        for claim in claims:
            formatted_claim = {
                'claim_id': claim.get('claim_id', ''),
                'claim_number': claim.get('claim_number', ''),
                'policy_number': claim.get('policy_number', ''),
                'status': claim.get('status', ''),
                'loss_date': claim.get('loss_date', ''),
                'loss_cause': claim.get('loss_cause', ''),
                'description': claim.get('description', ''),
                'created_date': claim.get('created_date', ''),
                'close_date': claim.get('close_date', '')
            }
            formatted_claims.append(formatted_claim)
        
        return get_success_response({
            "claims": formatted_claims,
            "total_found": len(formatted_claims)
        }, f"Found {len(formatted_claims)} claim(s)")
        
    except Exception as e:
        logger.error(f"Error searching claims: {str(e)}", exc_info=True)
        return get_error_response(f"Claim search failed: {str(e)}")

def get_claim_status(params):
    """
    Get current status and updates for a claim
    
    Expected params:
    - claim_number: str
    """
    try:
        claim_number = params.get('claim_number')
        
        if not claim_number:
            return get_error_response("Claim number is required")
        
        logger.info(f"Getting claim status: {claim_number}")
        
        # TODO: Implement with Guidewire ClaimCenter API
        # status = guidewire.get_claim_status(claim_number)
        
        # Mock response
        mock_status = {
            "claim_number": claim_number,
            "current_status": "Under Investigation",
            "status_date": "2024-11-20",
            "adjuster": {
                "name": "Jane Smith",
                "phone": "555-0199",
                "email": "jane.smith@insurance.com"
            },
            "recent_updates": [
                {
                    "date": "2024-11-20",
                    "update": "Photos received from customer",
                    "updated_by": "Jane Smith"
                },
                {
                    "date": "2024-11-18",
                    "update": "Initial inspection completed",
                    "updated_by": "Jane Smith"
                }
            ],
            "next_steps": "Waiting for repair estimate from shop",
            "estimated_resolution": "2024-12-01"
        }
        
        return get_success_response(mock_status, "Claim status retrieved")
        
    except Exception as e:
        logger.error(f"Get claim status error: {str(e)}")
        return get_error_response(f"Failed to get claim status: {str(e)}")

def create_claim(params):
    """
    Create a new insurance claim
    
    Expected params:
    - policy_number: str (required)
    - description: str (required)
    - loss_date: str (YYYY-MM-DD) (required)
    - loss_cause: str (fire|water|wind|hail|theft|vandalism|collision|other) (required)
    - primary_insured_id: str (required)
    - primary_location: dict (required - address info)
    - fault_rating: str (optional, default: nofault)
    """
    try:
        policy_number = params.get('policy_number', '').strip()
        description = params.get('description', '').strip()
        loss_date = params.get('loss_date', '').strip()
        loss_cause = params.get('loss_cause', '').strip()
        primary_insured_id = params.get('primary_insured_id', '').strip()
        primary_location = params.get('primary_location', {})
        fault_rating = params.get('fault_rating', 'nofault')
        
        # Validate required fields
        if not policy_number:
            return get_error_response("Policy number is required")
        if not description:
            return get_error_response("Description is required")
        if not loss_date:
            return get_error_response("Loss date is required")
        if not loss_cause:
            return get_error_response("Loss cause is required")
        if not primary_insured_id:
            return get_error_response("Primary insured ID is required")
        if not primary_location:
            return get_error_response("Primary location is required")
        
        # Validate loss cause
        valid_causes = ['fire', 'water', 'wind', 'hail', 'theft', 'vandalism', 'collision', 'other']
        if loss_cause not in valid_causes:
            return get_error_response(f"Invalid loss cause. Must be one of: {', '.join(valid_causes)}")
        
        logger.info(f"Creating claim for policy {policy_number}, loss cause: {loss_cause}")
        
        # Use working claim creation implementation
        result = guidewire.create_claim(
            policy_number=policy_number,
            primary_insured_id=primary_insured_id,
            primary_location=primary_location,
            description=description,
            loss_date=loss_date,
            loss_cause=loss_cause,
            fault_rating=fault_rating
        )
        
        if result.get("success"):
            claim_number = result.get("claim_number", "Unknown")
            return get_success_response({
                "claim_number": claim_number,
                "policy_number": policy_number,
                "status": "submitted",
                "loss_date": loss_date,
                "loss_cause": loss_cause,
                "description": description,
                "next_steps": [
                    "Take photos of damage if safe to do so",
                    "Keep all receipts for temporary repairs",
                    "Wait for adjuster contact within 24 hours"
                ]
            }, f"Claim created successfully. Claim number: {claim_number}")
        else:
            error_msg = result.get("error", "Unknown error occurred")
            return get_error_response(f"Failed to create claim: {error_msg}")
        
    except Exception as e:
        logger.error(f"Error creating claim: {str(e)}", exc_info=True)
        return get_error_response(f"Claim creation failed: {str(e)}")

def get_claim_history(params):
    """
    Get complete history and timeline for a claim
    
    Expected params:
    - claim_number: str
    """
    try:
        claim_number = params.get('claim_number')
        
        if not claim_number:
            return get_error_response("Claim number is required")
        
        logger.info(f"Getting claim history: {claim_number}")
        
        # Use existing get_claim_activities for history
        # First find claim by number
        claims = guidewire.search_claims(claim_number=claim_number, limit=1)
        if not claims:
            return get_error_response(f"Claim not found: {claim_number}")
        
        claim_id = claims[0].get('claim_id')
        
        # Get claim details and activities
        claim_details = guidewire.get_claim_details(claim_id)
        activities = guidewire.get_claim_activities(claim_id)
        
        if not claim_details:
            return get_error_response(f"Could not retrieve claim details for: {claim_number}")
        
        # Format timeline from activities
        timeline = []
        for activity in activities:
            timeline.append({
                "date": activity.get('created_date', ''),
                "event": activity.get('subject', ''),
                "description": activity.get('description', ''),
                "user": activity.get('assigned_user', {}).get('displayName', 'System'),
                "status": activity.get('status', '')
            })
        
        history = {
            "claim_number": claim_number,
            "claim_id": claim_id,
            "current_status": claim_details.get('status', ''),
            "timeline": timeline,
            "total_activities": len(activities)
        }
        
        return get_success_response(history, "Claim history retrieved successfully")
        
    except Exception as e:
        logger.error(f"Get claim history error: {str(e)}")
        return get_error_response(f"Failed to get claim history: {str(e)}")
