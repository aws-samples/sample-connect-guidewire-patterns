import json
import logging
from customer_tools import search_customers, get_customer_details, disambiguate_customer

logger = logging.getLogger()
logger.setLevel(logging.INFO)

def lambda_handler(event, context):
    """MCP JSON-RPC handler for Customer operations"""
    logger.info(f"Customer MCP event: {json.dumps(event, default=str)}")
    
    try:
        method = event.get('method')
        params = event.get('params', {})
        request_id = event.get('id', 1)
        
        # Handle tools/list
        if method == 'tools/list':
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "tools": [
                        {
                            "name": "search_customers",
                            "description": "Search customers by phone, email, name, or account info"
                        },
                        {
                            "name": "get_customer_details", 
                            "description": "Get detailed customer information and associated policies"
                        },
                        {
                            "name": "disambiguate_customer",
                            "description": "Help choose between multiple customer matches"
                        }
                    ]
                }
            }
        
        # Handle tools/call - strip target prefix if present
        if method == 'tools/call':
            tool_name = params.get('name', '')
            # Remove target prefix (CustomerTarget__)
            if '__' in tool_name:
                tool_name = tool_name.split('__', 1)[1]
            
            arguments = params.get('arguments', {})
            
            tools = {
                'search_customers': search_customers,
                'get_customer_details': get_customer_details,
                'disambiguate_customer': disambiguate_customer
            }
            
            if tool_name not in tools:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {"code": -32601, "message": f"Tool not found: {tool_name}"}
                }
            
            result = tools[tool_name](arguments)
            logger.info(f"Customer tool {tool_name} executed")
            
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"content": [{"type": "text", "text": json.dumps(result)}]}
            }
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"}
        }
        
    except Exception as e:
        logger.error(f"Customer Lambda error: {str(e)}", exc_info=True)
        return {
            "jsonrpc": "2.0",
            "id": event.get('id', 1),
            "error": {"code": -32603, "message": str(e)}
        }
