import json
import logging
from claims_tools import search_claims, get_claim_status, create_claim, get_claim_history

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    """AgentCore direct invocation handler for Claims operations"""
    
    # Local testing mode
    if event.get('test_mode'):
        return run_local_tests()
    
    try:
        # Get tool name from AgentCore context with fallback for testing
        tool_name = ''
        if hasattr(context, 'client_context') and context.client_context and hasattr(context.client_context, 'custom'):
            tool_name = context.client_context.custom.get('bedrockAgentCoreToolName', '')
            if '___' in tool_name:
                tool_name = tool_name.split('___', 1)[1]
        
        # Fallback for testing - detect based on event parameters
        if not tool_name:
            if 'loss_date' in event and 'loss_cause' in event:
                tool_name = 'create_claim'
            elif 'claim_number' in event:
                if 'status' in str(event).lower() or len(event) == 1:
                    tool_name = 'get_claim_status'
                else:
                    tool_name = 'search_claims'
            else:
                tool_name = 'search_claims'
        
        # Route to appropriate tool
        if tool_name == 'search_claims':
            result = search_claims(event)
            # Extract data from wrapped response for AgentCore
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Claims search failed')}
        elif tool_name == 'get_claim_status':
            result = get_claim_status(event)
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Claim status failed')}
        elif tool_name == 'create_claim':
            result = create_claim(event)
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Claim creation failed')}
        elif tool_name == 'get_claim_history':
            result = get_claim_history(event)
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Claim history failed')}
        else:
            response = {"error": f"Unknown tool: {tool_name}"}
        
        logger.info(f"Response: {json.dumps(response)}")
        return response
        
    except Exception as e:
        logger.error(f"Claims Lambda error: {str(e)}")
        return {"error": str(e)}

def run_local_tests():
    """Run local tests for all claims tools"""
    test_results = {}
    
    # Test 1: Search claims by policy number
    logger.info("=== Testing search_claims by policy_number ===")
    try:
        result = search_claims({"policy_number": "5969062381"})
        test_results['search_by_policy'] = result
        logger.info(f"Search by policy result: {json.dumps(result, indent=2)}")
    except Exception as e:
        test_results['search_by_policy'] = {"error": str(e)}
        logger.error(f"Search by policy failed: {e}")
    
    # Test 2: Search claims by phone
    logger.info("=== Testing search_claims by phone ===")
    try:
        result = search_claims({"phone": "4104907840"})
        test_results['search_by_phone'] = result
        logger.info(f"Search by phone result: {json.dumps(result, indent=2)}")
    except Exception as e:
        test_results['search_by_phone'] = {"error": str(e)}
        logger.error(f"Search by phone failed: {e}")
    
    # Test 3: Get claim status (if we find a claim number from search)
    logger.info("=== Testing get_claim_status ===")
    try:
        # Try with a test claim number
        result = get_claim_status({"claim_number": "TEST123"})
        test_results['get_status'] = result
        logger.info(f"Get status result: {json.dumps(result, indent=2)}")
    except Exception as e:
        test_results['get_status'] = {"error": str(e)}
        logger.error(f"Get status failed: {e}")
    
    # Test 4: Create claim (with test data)
    logger.info("=== Testing create_claim ===")
    try:
        test_claim = {
            "policy_number": "5969062381",
            "description": "Fire damage to kitchen from stove malfunction",
            "loss_date": "2025-12-18",
            "loss_cause": "fire",
            "primary_insured_id": "pc:SE_23BISn0S48UKB9ThEn",
            "primary_location": {
                "street": "2650 Foster Street",
                "city": "San Mateo", 
                "state": "CA",
                "postal_code": "94403"
            },
            "fault_rating": "nofault"
        }
        result = create_claim(test_claim)
        test_results['create_claim'] = result
        logger.info(f"Create claim result: {json.dumps(result, indent=2)}")
    except Exception as e:
        test_results['create_claim'] = {"error": str(e)}
        logger.error(f"Create claim failed: {e}")
    
    return {
        "test_mode": True,
        "test_results": test_results,
        "summary": f"Completed {len(test_results)} tests"
    }
