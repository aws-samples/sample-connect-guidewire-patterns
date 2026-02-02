# Third-Party Integration Guide

How to integrate external systems with the Insurance Connect Guidewire solution.

## Overview

This solution exposes several integration points for connecting third-party systems:

1. **Lambda Functions** - Direct invocation or API Gateway
2. **Connect Contact Attributes** - Pass data between systems
3. **Lex Bot** - Conversational AI integration
4. **Guidewire APIs** - Direct access to policy and claims data
5. **EventBridge** - Event-driven integrations

---

## Integration Patterns

### 1. Lambda Function Integration

**Use Case**: External system needs to look up policies or create claims

#### Direct Lambda Invocation

```python
import boto3
import json

lambda_client = boto3.client('lambda')

# Invoke policy lookup
response = lambda_client.invoke(
    FunctionName='PolicyLookupLambda',
    InvocationType='RequestResponse',
    Payload=json.dumps({
        'Details': {
            'ContactData': {
                'CustomerEndpoint': {
                    'Address': '5551234567'
                }
            }
        }
    })
)

result = json.loads(response['Payload'].read())
print(f"Policy: {result['policyNumber']}")
```

#### Via API Gateway (Recommended)

Create API Gateway REST API:

```typescript
// Add to CDK stack
const api = new apigateway.RestApi(this, 'InsuranceAPI', {
  restApiName: 'Insurance Integration API'
});

const policyResource = api.root.addResource('policy');
policyResource.addMethod('POST', 
  new apigateway.LambdaIntegration(policyLookupLambda)
);
```

Then call from external system:

```bash
curl -X POST https://api-id.execute-api.region.amazonaws.com/prod/policy \
  -H "Content-Type: application/json" \
  -d '{"phone": "5551234567"}'
```

---

### 2. Connect Contact Attributes

**Use Case**: Pass data from external CRM to Connect flow

#### Set Attributes via API

```python
import boto3

connect = boto3.client('connect')

# Update contact attributes during active call
connect.update_contact_attributes(
    InstanceId='connect-instance-id',
    InitialContactId='contact-id',
    Attributes={
        'externalCaseId': 'CASE-12345',
        'customerTier': 'Premium',
        'accountBalance': '1250.00'
    }
)
```

#### Access in Contact Flow

Reference external attributes:
```json
{
  "Type": "SetAttributes",
  "Parameters": {
    "caseId": "$.Attributes.externalCaseId"
  }
}
```

---

### 3. Lex Bot Integration

**Use Case**: Embed conversational AI in external application

#### Web Integration

```html
<script src="https://cdn.amazonaws.com/lex-web-ui/loader.js"></script>
<script>
  var loaderOpts = {
    baseUrl: 'https://your-cloudfront-url/',
    shouldLoadMinDeps: true
  };
  var loader = new ChatBotUiLoader.IframeLoader(loaderOpts);
  loader.load()
    .then(() => console.log('Lex UI loaded'))
    .catch(err => console.error('Error loading Lex UI', err));
</script>
```

#### Mobile Integration (iOS)

```swift
import AWSLexRuntime

let lexClient = AWSLexInteractionKit(forKey: "chatbot")

let textRequest = AWSLexTextRequest()
textRequest.text = "I need to file a claim"
textRequest.sessionAttributes = [
    "policyNumber": "PC-123456",
    "customerFirstName": "John"
]

lexClient.textInForTextOut(textRequest) { response, error in
    if let response = response {
        print("Bot response: \(response.message)")
    }
}
```

#### REST API Integration

```bash
curl -X POST https://runtime-v2-lex.region.amazonaws.com/bots/BOT_ID/botAliases/ALIAS_ID/botLocales/en_US/sessions/SESSION_ID/text \
  -H "Content-Type: application/json" \
  -d '{
    "text": "I need to file a claim",
    "sessionState": {
      "sessionAttributes": {
        "policyNumber": "PC-123456"
      }
    }
  }'
```

---

### 4. Guidewire API Integration

**Use Case**: Direct access to policy and claims data

#### Authentication

```python
import requests
import base64

# Basic Auth
credentials = base64.b64encode(b'username:password').decode('ascii')
headers = {
    'Authorization': f'Basic {credentials}',
    'Content-Type': 'application/json'
}
```

#### Policy Search

```python
url = 'https://your-guidewire.com/rest/policy/v1/search/policies'
payload = {
    'data': {
        'attributes': {
            'phone': '5551234567'
        }
    }
}

response = requests.post(url, headers=headers, json=payload)
policies = response.json()['data']
```

#### Create Claim

```python
url = 'https://your-guidewire.com/rest/composite/v1/composite'
payload = {
    'requests': [
        {
            'method': 'post',
            'uri': '/claim/v1/claims',
            'body': {
                'data': {
                    'attributes': {
                        'description': 'Vehicle damage',
                        'lossDate': '2024-12-01',
                        'policyNumber': 'PC-123456',
                        'lossCause': {'code': 'collision'}
                    }
                }
            }
        }
    ]
}

response = requests.post(url, headers=headers, json=payload)
claim = response.json()
```

---

### 5. EventBridge Integration

**Use Case**: React to events (call completed, claim created)

#### Publish Events from Lambda

```python
import boto3
import json

eventbridge = boto3.client('events')

# Publish claim created event
eventbridge.put_events(
    Entries=[
        {
            'Source': 'insurance.claims',
            'DetailType': 'ClaimCreated',
            'Detail': json.dumps({
                'claimNumber': '000-12-345678',
                'policyNumber': 'PC-123456',
                'lossDate': '2024-12-01'
            })
        }
    ]
)
```

#### Subscribe External System

```typescript
// Add EventBridge rule in CDK
const rule = new events.Rule(this, 'ClaimCreatedRule', {
  eventPattern: {
    source: ['insurance.claims'],
    detailType: ['ClaimCreated']
  }
});

// Send to external webhook
rule.addTarget(new targets.ApiDestination(apiDestination));
```

---

## Common Integration Scenarios

### Scenario 1: CRM Integration

**Goal**: Sync customer data between CRM and Connect

**Architecture**:
```
CRM → API Gateway → Lambda → DynamoDB
                      ↓
                   Connect (reads from DynamoDB)
```

**Implementation**:

1. Create DynamoDB table for customer cache
2. Expose Lambda via API Gateway
3. CRM pushes updates to API
4. Connect reads from DynamoDB during calls

### Scenario 2: Ticketing System

**Goal**: Create support tickets from Connect calls

**Architecture**:
```
Connect → Lambda → EventBridge → Ticketing System API
```

**Implementation**:

1. Add Lambda to contact flow (post-call)
2. Lambda publishes event to EventBridge
3. EventBridge rule triggers webhook
4. Webhook creates ticket in external system

### Scenario 3: Analytics Platform

**Goal**: Send call data to analytics system

**Architecture**:
```
Connect → Kinesis Data Stream → Lambda → Analytics API
```

**Implementation**:

1. Enable Connect data streaming
2. Stream to Kinesis
3. Lambda processes and forwards to analytics
4. Analytics platform visualizes data

### Scenario 4: Payment Gateway

**Goal**: Process payments during calls

**Architecture**:
```
Connect → Lambda → Payment Gateway API → Guidewire
```

**Implementation**:

1. Collect payment info in Connect flow
2. Lambda calls payment gateway
3. On success, update policy in Guidewire
4. Return confirmation to customer

---

## Security Considerations

### API Authentication

**Options**:
1. **IAM Authentication** - For AWS services
2. **API Keys** - For API Gateway
3. **OAuth 2.0** - For third-party apps
4. **Mutual TLS** - For high-security integrations

**Example: API Gateway with API Key**:

```typescript
const apiKey = api.addApiKey('IntegrationKey');
const plan = api.addUsagePlan('IntegrationPlan', {
  apiStages: [{
    api: api,
    stage: api.deploymentStage
  }]
});
plan.addApiKey(apiKey);
```

### Network Security

- Use VPC endpoints for AWS service communication
- Whitelist NAT Gateway IP in external firewalls
- Enable TLS 1.2+ for all API calls
- Use AWS PrivateLink for sensitive integrations

### Data Protection

- Encrypt data in transit (HTTPS/TLS)
- Encrypt data at rest (KMS)
- Mask sensitive data in logs
- Implement data retention policies

---

## Integration Examples

### Example 1: Salesforce Integration

```python
from simple_salesforce import Salesforce

# Connect to Salesforce
sf = Salesforce(
    username='user@example.com',
    password='password',
    security_token='token'
)

# Create case from Connect call
case = sf.Case.create({
    'Subject': 'Insurance Claim',
    'Description': f'Claim filed for policy {policy_number}',
    'Status': 'New',
    'Origin': 'Phone',
    'ContactId': contact_id
})

print(f"Case created: {case['id']}")
```

### Example 2: Slack Notifications

```python
import requests

def send_slack_notification(claim_number, customer_name):
    webhook_url = 'https://hooks.slack.com/services/YOUR/WEBHOOK/URL'
    
    message = {
        'text': f'New claim filed: {claim_number}',
        'attachments': [{
            'color': 'good',
            'fields': [
                {'title': 'Customer', 'value': customer_name, 'short': True},
                {'title': 'Claim', 'value': claim_number, 'short': True}
            ]
        }]
    }
    
    requests.post(webhook_url, json=message)
```

### Example 3: Email Notifications (SES)

```python
import boto3

ses = boto3.client('ses')

def send_claim_confirmation(email, claim_number):
    ses.send_email(
        Source='noreply@insurance.com',
        Destination={'ToAddresses': [email]},
        Message={
            'Subject': {'Data': 'Claim Confirmation'},
            'Body': {
                'Text': {
                    'Data': f'Your claim {claim_number} has been created.'
                }
            }
        }
    )
```

---

## Testing Integrations

### Unit Testing

```python
import unittest
from unittest.mock import Mock, patch

class TestIntegration(unittest.TestCase):
    @patch('requests.post')
    def test_policy_lookup(self, mock_post):
        mock_post.return_value.json.return_value = {
            'data': [{'attributes': {'policyNumber': 'PC-123'}}]
        }
        
        result = lookup_policy('5551234567')
        self.assertEqual(result['policyNumber'], 'PC-123')
```

### Integration Testing

```bash
# Test API Gateway endpoint
curl -X POST https://api-id.execute-api.region.amazonaws.com/prod/policy \
  -H "x-api-key: YOUR_API_KEY" \
  -d '{"phone": "5551234567"}'

# Expected response
{
  "policyNumber": "PC-123456",
  "customerName": "John Smith",
  "status": "Active"
}
```

---

## Monitoring Integrations

### CloudWatch Metrics

```python
import boto3

cloudwatch = boto3.client('cloudwatch')

# Publish custom metric
cloudwatch.put_metric_data(
    Namespace='Insurance/Integration',
    MetricData=[{
        'MetricName': 'ExternalAPICallSuccess',
        'Value': 1,
        'Unit': 'Count'
    }]
)
```

### CloudWatch Alarms

```typescript
// Add alarm for integration failures
const alarm = new cloudwatch.Alarm(this, 'IntegrationFailureAlarm', {
  metric: lambda.metricErrors(),
  threshold: 5,
  evaluationPeriods: 1,
  alarmDescription: 'Alert when integration fails'
});

alarm.addAlarmAction(new actions.SnsAction(snsTopic));
```

---

## Best Practices

1. **Use Asynchronous Processing** - Don't block calls waiting for external APIs
2. **Implement Retries** - Handle transient failures gracefully
3. **Cache Data** - Reduce external API calls
4. **Monitor Everything** - Track success rates, latency, errors
5. **Version APIs** - Use versioned endpoints for stability
6. **Document Thoroughly** - Provide clear integration guides
7. **Test Extensively** - Unit, integration, and load testing
8. **Handle Errors Gracefully** - Provide fallbacks and user-friendly messages

---

## Support

For integration assistance:
- Review [Lambda Functions documentation](./lambda-functions.md)
- Check [Troubleshooting Guide](./troubleshooting.md)
- Contact AWS Support for AWS service issues
- Contact Guidewire Support for Guidewire API issues
