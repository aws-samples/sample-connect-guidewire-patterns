# Lambda Functions

Detailed documentation for all Lambda functions in the Insurance Connect Guidewire integration.

## Overview

The solution uses 4 Lambda functions that integrate Amazon Connect with Guidewire Policy Center and Claims Center:

1. **policy_lookup** - Searches for customer policies by phone number
2. **policy_lookup_screenpop** - Provides policy data for agent screenpop
3. **elicit_slot** - Validates slot values in Connect flows
4. **claims_fulfillment** - Handles Lex bot fulfillment and creates claims

All functions run in private VPC subnets with NAT Gateway for static IP addressing.

---

## 1. Policy Lookup Lambda

**Purpose**: Search for customer policies using phone number from incoming call

**Trigger**: Amazon Connect contact flow (Invoke AWS Lambda function block)

**Runtime**: Python 3.12

**Timeout**: 30 seconds

**Environment Variables**:
- `PC_API_ROOT` - Guidewire Policy Center API endpoint
- `CC_API_ROOT` - Guidewire Claims Center API endpoint

### Input Format

```json
{
  "Details": {
    "ContactData": {
      "CustomerEndpoint": {
        "Address": "+15551234567"
      },
      "Attributes": {
        "testPhoneNumber": "5551234567"
      }
    },
    "Parameters": {
      "policy_type": "auto",
      "dob": "1985-10-06",
      "policy_number": "1234"
    }
  }
}
```

### Output Format

Returns flat dictionary for Connect external attributes:

```json
{
  "phone_number": "5551234567",
  "policies_found": "2",
  "multipolicy": "1",
  "multipleContactScenario": "same_person",
  "disambiguationMethod": "policy_type",
  "customerFirstName": "John",
  "customerLastName": "Smith",
  "policyNumber": "PC-123456",
  "productCode": "PersonalAuto",
  "dob": "1985-10-06",
  "fullAddress": "123 Main St, San Francisco, CA, 94102",
  "status": "Active"
}
```

### Key Features

- **Multiple phone format attempts**: Tries original, normalized (10-digit), and formatted (XXX-XXX-XXXX)
- **Dual API strategy**: Primary policy search, fallback to account search
- **DOB retrieval**: Attempts 3 different API endpoints to find date of birth
- **Multi-policy handling**: Detects same person with multiple policies vs different people
- **Disambiguation support**: Filters by policy type, DOB, or policy number when multiple matches

### Guidewire APIs Used

1. `POST /policy/v1/search/policies` - Primary policy search
2. `POST /account/v1/search/accounts` - Fallback account search
3. `GET /policy/v1/policies/{id}` - Policy details
4. `GET /policy/v1/policies/{policyId}/contacts/{contactId}` - Contact details
5. `GET /account/v1/accounts/{accountId}/contacts/{contactId}` - Account contact (DOB fallback)
6. `GET /contact/v1/contacts/{contactId}` - Common API contact (DOB fallback)

### Error Handling

- Returns `{"error": "phone_number is required"}` if no phone provided
- Returns empty values for all fields if no policies found
- Logs all API failures but continues with fallback strategies

---

## 2. Policy Lookup Screenpop Lambda

**Purpose**: Provide simplified policy data for agent screenpop display

**Trigger**: Amazon Connect contact flow (for agent screenpop)

**Runtime**: Python 3.12

**Timeout**: 30 seconds

**Environment Variables**:
- `PC_API_ROOT` - Guidewire Policy Center API endpoint

### Input Format

```json
{
  "Details": {
    "ContactData": {
      "CustomerEndpoint": {
        "Address": "+15551234567"
      }
    }
  }
}
```

### Output Format

```json
{
  "statusCode": 200,
  "policy_number": "PC-123456",
  "customer_name": "John Smith",
  "product_code": "PersonalAuto",
  "policy_status": "Active",
  "phone": "5551234567"
}
```

### Key Features

- Simplified version of policy_lookup
- Returns only essential fields for screenpop display
- Uses same phone normalization logic
- Returns first policy found (no disambiguation)

### Error Responses

- `{"statusCode": 400, "body": "No phone number provided"}` - Missing phone
- `{"statusCode": 404, "body": "No policies found"}` - No matching policies

---

## 3. Elicit Slot Lambda

**Purpose**: Validate slot values in Amazon Connect flows

**Trigger**: Amazon Connect contact flow (slot validation)

**Runtime**: Python 3.12

**Timeout**: 30 seconds

### Input Format

```json
{
  "Details": {
    "Parameters": {
      "SlotName": "PolicyNumber",
      "CurrentValue": "12345"
    }
  }
}
```

### Output Format

```json
{
  "statusCode": 200,
  "body": {
    "ElicitSlot": false,
    "SlotName": "PolicyNumber",
    "ValidatedValue": "12345678"
  }
}
```

### Supported Slots

**PolicyNumber**:
- Validates minimum 8 digits
- Re-prompts if too short

**PhoneNumber**:
- Validates 10-digit format
- Strips non-numeric characters
- Re-prompts if invalid

### Key Features

- Slot-specific validation logic
- Returns boolean `ElicitSlot` flag
- Provides user-friendly error messages
- Cleans and normalizes input values

---

## 4. Claims Fulfillment Lambda

**Purpose**: Handle Lex bot dialog and create claims in Guidewire Claims Center

**Trigger**: Amazon Lex V2 bot (dialog code hook and fulfillment)

**Runtime**: Python 3.12

**Timeout**: 30 seconds

**Environment Variables**:
- `PC_API_ROOT` - Guidewire Policy Center API endpoint
- `CC_API_ROOT` - Guidewire Claims Center API endpoint
- `foundation_model` - Bedrock model ID (default: us.amazon.nova-micro-v1:0)

### Input Format (Lex Event)

```json
{
  "sessionState": {
    "intent": {
      "name": "CreateClaim",
      "slots": {
        "WhatHappened": {"value": {"interpretedValue": "My car was hit"}},
        "ClaimDate": {"value": {"interpretedValue": "2024-12-01"}},
        "LossCause": {"value": {"interpretedValue": "collision"}}
      }
    },
    "sessionAttributes": {
      "policyNumber": "PC-123456",
      "primaryInsuredId": "pc:12345",
      "customerFirstName": "John"
    }
  },
  "invocationSource": "FulfillmentCodeHook"
}
```

### Output Format

```json
{
  "sessionState": {
    "dialogAction": {"type": "ElicitIntent"},
    "intent": {"name": "CreateClaim", "state": "Fulfilled"},
    "sessionAttributes": {}
  },
  "messages": [{
    "contentType": "PlainText",
    "content": "Thank you, John. I've initiated a claim for you. Your claim number is 000-12-345678."
  }]
}
```

### Key Features

**Dialog Code Hook**:
- Auto-fills LossCause from WhatHappened description
- Validates ClaimDate using Bedrock
- Verifies DOB and address for ConfirmAccountNumber intent
- Handles slot misses with direct validation

**Fulfillment**:
- Creates claim in Guidewire Claims Center
- Uses composite API for claim creation + submission
- Derives fault rating (always "nofault" by default)
- Returns claim number to customer

**Bedrock Integration**:
- Validates date inputs from natural language
- Verifies customer identity (DOB + address)
- Maps descriptions to loss causes
- Uses Amazon Nova Micro model

### Guidewire APIs Used

1. `POST /composite/v1/composite` - Composite API for claim creation
   - Creates claim: `POST /claim/v1/claims`
   - Submits claim: `POST /claim/v1/claims/{id}/submit`

### Claim Payload Structure

```json
{
  "requests": [
    {
      "method": "post",
      "uri": "/claim/v1/claims",
      "body": {
        "data": {
          "attributes": {
            "description": "My car was hit in parking lot",
            "lossDate": "2024-12-01",
            "policyNumber": "PC-123456",
            "reportedByType": {"code": "self"},
            "reporter": {"policySystemId": "pc:12345"},
            "lossCause": {"code": "collision"},
            "faultRating": {"code": "nofault"},
            "lossLocation": {
              "addressLine1": "123 Main St",
              "city": "San Francisco",
              "state": {"code": "CA"},
              "postalCode": "94102"
            }
          }
        }
      }
    }
  ]
}
```

### Supported Intents

**ConfirmAccountNumber**:
- Verifies customer identity using DOB and address
- Uses Bedrock to validate spoken responses
- Fulfills intent on successful verification

**CreateClaim / ClaimIntent / ClaimCollection**:
- Collects claim details (what happened, when, loss cause)
- Auto-fills loss cause from description
- Creates and submits claim to Guidewire
- Returns claim number

### Loss Cause Mapping

Keyword-based mapping from description to standard loss causes:

- `fire` → fire, burn, flame, smoke
- `water` → water, flood, leak, pipe, rain
- `wind` → wind, storm, hurricane, tornado
- `hail` → hail, hailstorm
- `theft` → theft, steal, stolen, burglar, rob
- `vandalism` → vandal, damage, broke, smash
- `collision` → collision, crash, hit, accident, car

### Error Handling

- Returns Failed intent state on API errors
- Logs all errors with full stack traces
- Provides user-friendly error messages
- Falls back to customer service referral

---

## Shared Dependencies (Lambda Layer)

All functions use a shared Lambda layer (`requests.zip`) containing:

- `requests` - HTTP library for API calls
- Other Python dependencies as needed

**Layer Path**: `lambda/layer/requests.zip`

**Compatible Runtime**: Python 3.12

---

## IAM Permissions Required

All Lambda functions use the same execution role with:

- `AWSLambdaVPCAccessExecutionRole` - VPC networking
- `AmazonConnect_FullAccess` - Connect integration (should be scoped down)
- `bedrock:InvokeModel` - Bedrock API calls (claims_fulfillment only)
- `lambda:InvokeFunction` - For Connect and Lex invocation

---

## VPC Configuration

All Lambdas run in:
- **Subnets**: Private subnets with egress
- **Security Group**: Allows all outbound traffic
- **NAT Gateway**: Provides static IP for Guidewire API allowlisting

---

## Logging

All functions use Python's `logging` module:

```python
logger = logging.getLogger()
logger.setLevel(logging.INFO)
```

Logs are sent to CloudWatch Logs:
- Log Group: `/aws/lambda/{function-name}`
- Retention: Default (never expire)

**Key Log Messages**:
- API request/response details
- Phone number normalization attempts
- Policy search results
- Claim creation payloads
- Error stack traces

---

## Testing

### Local Testing

Use the AWS SAM CLI or Lambda test events:

```bash
# Example test event for policy_lookup
{
  "Details": {
    "ContactData": {
      "CustomerEndpoint": {
        "Address": "5551234567"
      }
    }
  }
}
```

### Integration Testing

1. Call into Connect instance
2. Verify Lambda invocations in CloudWatch Logs
3. Check Guidewire for created claims
4. Test screenpop display in agent workspace

---

## Performance Considerations

- **Cold Start**: ~2-3 seconds (VPC + layer loading)
- **Warm Execution**: ~500ms - 2s (depending on Guidewire API response)
- **Timeout**: 30 seconds (sufficient for API calls)
- **Memory**: 128 MB default (increase if needed)

---

## Troubleshooting

See [Troubleshooting Guide](./troubleshooting.md) for common issues and solutions.
