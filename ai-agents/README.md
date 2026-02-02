# Guidewire Claims MCP Integration

Clean MCP-only Lambda for Guidewire Claims processing with Amazon Connect integration.

## Architecture

```
Amazon Connect AI Agent
    ↓
AgentCore Gateway (MCP Server)
    ↓
Lambda Function (MCP Tools)
    ↓
Guidewire APIs (PolicyCenter/ClaimCenter)
```

## Tools Available

1. **verify_customer_account** - Verify customer identity
2. **create_insurance_claim** - Create new claim with enum loss causes
3. **get_policy_info** - Retrieve policy information

## Deployment

### 1. Install Dependencies
```bash
pip install -r requirements-cdk.txt
```

### 2. Deploy CDK Stack (includes Gateway creation)
```bash
# Deploy with default profile
cdk deploy --context vpc_id=vpc-12345 \
           --context subnet_ids='["subnet-123","subnet-456"]' \
           --context pc_api_root=https://your-pc-api.com \
           --context cc_api_root=https://your-cc-api.com \
           --context account=123456789012 \
           --context region=us-east-1

# Deploy with specific profile
cdk deploy --context profile=my-aws-profile \
           --context vpc_id=vpc-12345 \
           --context subnet_ids='["subnet-123","subnet-456"]' \
           --context pc_api_root=https://your-pc-api.com \
           --context cc_api_root=https://your-cc-api.com \
           --context account=123456789012 \
           --context region=us-east-1
```

### 3. Register in Amazon Connect
1. Go to Amazon Connect console
2. Add application → MCP server
3. Select the created AgentCore Gateway (from CDK outputs)
4. Configure Discovery URL: `https://your-instance.my.connect.aws/.well-known/openid-configuration`

**Note**: The CDK stack now creates both the Lambda function AND the AgentCore Gateway with target automatically. No separate setup script needed!

### 5. Register in Amazon Connect
1. Go to Amazon Connect console
2. Add application → MCP server
3. Select the created AgentCore Gateway
4. Configure Discovery URL: `https://your-instance.my.connect.aws/.well-known/openid-configuration`

## Tool Schemas

### Create Insurance Claim
```json
{
  "policy_number": "string",
  "description": "string", 
  "loss_date": "YYYY-MM-DD",
  "loss_cause": "fire|water|wind|hail|theft|vandalism|collision|other"
}
```

### Verify Customer Account
```json
{
  "account_number": "string",
  "date_of_birth": "YYYY-MM-DD",
  "address": "string"
}
```

## Environment Variables

- `PC_API_ROOT` - PolicyCenter API endpoint
- `CC_API_ROOT` - ClaimCenter API endpoint  
- `foundation_model` - Bedrock model ID

## Files

- `lambda_function.py` - Clean MCP handler
- `mcp_tools.py` - Tool implementations
- `guidewire_client.py` - API client
- `schemas.py` - Tool schemas with enums
- `guidewire_mcp_stack.py` - CDK infrastructure
- `setup_gateway.py` - Gateway configuration
