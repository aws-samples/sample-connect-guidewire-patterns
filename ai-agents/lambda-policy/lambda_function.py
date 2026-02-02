import json
import logging
from policy_tools import search_policies, get_policy_details, get_policy_coverage

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    """AgentCore direct invocation handler for Policy operations"""
    
    try:
        # Get tool name from AgentCore context with fallback for testing
        tool_name = ''
        if hasattr(context, 'client_context') and context.client_context and hasattr(context.client_context, 'custom'):
            tool_name = context.client_context.custom.get('bedrockAgentCoreToolName', '')
            if '___' in tool_name:
                tool_name = tool_name.split('___', 1)[1]
        
        # Fallback for testing - detect based on event parameters
        if not tool_name:
            if 'phone' in event:
                tool_name = 'search_policies'
            elif 'coverage_request' in event or 'coverage' in event:
                tool_name = 'get_policy_coverage'
            elif 'policy_number' in event or 'policy_id' in event:
                tool_name = 'get_policy_details'
            else:
                tool_name = 'get_policy_coverage'
        
        # Route to appropriate tool
        if tool_name == 'search_policies':
            result = search_policies(event)
            # Extract data from wrapped response for AgentCore
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Policy search failed')}
        elif tool_name == 'get_policy_details':
            result = get_policy_details(event)
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Policy details failed')}
        elif tool_name == 'get_policy_coverage':
            result = get_policy_coverage(event)
            if result.get('success') and 'data' in result:
                response = result['data']
            else:
                response = {"error": result.get('message', 'Policy coverage failed')}
        else:
            response = {"error": f"Unknown tool: {tool_name}"}
        
        logger.info(f"Response: {json.dumps(response)}")
        return response
        
    except Exception as e:
        logger.error(f"Policy Lambda error: {str(e)}")
        return {"error": str(e)}
