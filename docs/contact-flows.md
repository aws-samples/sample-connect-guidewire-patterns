# Contact Flows

Documentation for Amazon Connect contact flows in the Insurance Connect Guidewire integration.

## Overview

The solution includes 3 contact flows that handle customer self-service and agent interactions:

1. **self_service_flow** - Main IVR flow for customer self-service
2. **screenpop_view** - Agent flow with screenpop display
3. **screenpop_no_view** - Agent flow without screenpop (fallback)

All flows are automatically deployed with ARNs injected via CloudFormation substitution.

---

## Flow Architecture

```
Customer Call → self_service_flow
                    ↓
              Policy Lookup Lambda
                    ↓
              Lex Bot (Claims)
                    ↓
              Transfer to Agent
                    ↓
              screenpop_view (or screenpop_no_view)
```

---

## 1. Self-Service Flow

**File**: `contact_flows/self_service_flow.json`

**Purpose**: Main entry point for customer calls with automated policy lookup and claims processing

### Flow Steps

1. **Welcome Message**
   - Greets customer
   - Explains available services

2. **Policy Lookup**
   - Invokes `policy_lookup` Lambda
   - Extracts phone number from caller ID
   - Retrieves customer and policy information
   - Sets contact attributes for downstream use

3. **Multi-Policy Handling**
   - Checks `multipolicy` attribute
   - If multiple policies found:
     - Checks `disambiguationMethod` attribute
     - Prompts for policy type, DOB, or policy number
     - Re-invokes Lambda with disambiguation parameters

4. **Customer Greeting**
   - Personalizes greeting with customer name
   - Confirms policy information

5. **Lex Bot Integration**
   - Connects to InsuranceBot
   - Passes session attributes (policy info)
   - Handles claim intake conversation

6. **Transfer to Agent**
   - Offers agent transfer option
   - Routes to appropriate queue
   - Invokes screenpop flow

### Key Attributes Set

```json
{
  "customerFirstName": "John",
  "customerLastName": "Smith",
  "policyNumber": "PC-123456",
  "primaryInsuredId": "pc:12345",
  "productCode": "PersonalAuto",
  "dob": "1985-10-06",
  "fullAddress": "123 Main St, San Francisco, CA, 94102",
  "multipolicy": "1",
  "multipleContactScenario": "same_person",
  "disambiguationMethod": "policy_type"
}
```

### Lambda Functions Used

- **PolicyLookupLambda**: Initial policy search
- **ElicitSlotLambda**: Slot validation (if needed)

### Lex Bot Integration

- **Bot**: InsuranceBot
- **Alias**: InsuranceAlias
- **Session Attributes**: All policy information passed to bot
- **Intents**: CreateClaim, ClaimIntent, ClaimCollection

### Decision Logic

**Multi-Policy Scenarios**:

1. **Same Person, Multiple Policies**
   - `multipleContactScenario` = "same_person"
   - Disambiguation by policy type (Auto, Home, etc.)
   - Prompt: "I see you have multiple policies. Which one is this about?"

2. **Different People, Same Phone**
   - `multipleContactScenario` = "different_people"
   - Disambiguation by date of birth
   - Prompt: "Please provide your date of birth for verification"

3. **Single Policy**
   - `multipleContactScenario` = "single"
   - No disambiguation needed
   - Proceed directly to greeting

### Error Handling

- **No Policy Found**: Transfers to agent immediately
- **Lambda Timeout**: Plays error message, offers agent transfer
- **Lex Bot Error**: Falls back to agent transfer

---

## 2. Screenpop View Flow

**File**: `contact_flows/screenpop_view.json`

**Purpose**: Agent flow that displays customer information in screenpop panel

### Flow Steps

1. **Screenpop Data Retrieval**
   - Invokes `policy_lookup_screenpop` Lambda
   - Retrieves simplified policy data
   - Sets attributes for screenpop display

2. **View Display**
   - Uses Connect View resource
   - Displays customer information panel
   - Shows policy details, contact info

3. **Queue Transfer**
   - Places call in agent queue
   - Maintains all contact attributes
   - Agent sees screenpop when call arrives

### Screenpop View Structure

**View Name**: ClaimScreenPop

**View Template**: `views/screenpop_view.json`

**Displayed Fields**:
- Customer name
- Policy number
- Product type
- Policy status
- Phone number
- Address

### Lambda Functions Used

- **PolicyLookupScreenpopLambda**: Retrieves screenpop data

### Connect Resources Used

- **View**: ClaimScreenPop view
- **Queue**: InsuranceQueue
- **Hours of Operation**: InsuranceHours (Mon-Fri, 9am-5pm ET)

---

## 3. Screenpop No View Flow

**File**: `contact_flows/screenpop_no_view.json`

**Purpose**: Fallback agent flow without screenpop display (for older Connect instances)

### Flow Steps

1. **Attribute Passthrough**
   - Maintains all contact attributes from self-service flow
   - No additional Lambda invocations

2. **Queue Transfer**
   - Places call in agent queue
   - Agent can access attributes via CCP

### Use Cases

- Connect instances without View support
- Fallback if screenpop_view fails
- Testing without UI dependencies

---

## ARN Injection

All flows use CloudFormation substitution for dynamic ARN references:

### Substitution Variables

```typescript
{
  'PolicyLookupLambdaArn': policyLookupLambda.functionArn,
  'PolicyLookupScreenpopLambdaArn': policyLookupScreenpopLambda.functionArn,
  'ElicitSlotLambdaArn': elicitSlotLambda.functionArn,
  'LexBotAliasArn': lexBotAlias.attrArn,
  'WisdomAssistantArn': wisdomAssistant.attrAssistantArn,
  'BasicQueueArn': connectQueue.attrQueueArn,
  'ScreenpopContactFlowArn': screenpopViewFlow?.attrContactFlowArn
}
```

### How It Works

1. CDK reads contact flow JSON files
2. Uses `cdk.Fn.sub()` to replace placeholders
3. Deploys flows with actual ARNs
4. No manual ARN updates needed

### Example Placeholder

```json
{
  "Parameters": {
    "LambdaFunctionARN": "${PolicyLookupLambdaArn}"
  }
}
```

---

## Customization Guide

### Adding New Prompts

1. Edit flow JSON file
2. Add new "Play prompt" block
3. Update flow connections
4. Redeploy with `deploy.bat` or `deploy.sh`

### Modifying Disambiguation Logic

1. Update `policy_lookup` Lambda
2. Change `disambiguationMethod` logic
3. Update flow conditions to match new methods
4. Test with multiple policy scenarios

### Adding New Attributes

1. Set attributes in Lambda response
2. Reference in flow using `$.Attributes.attributeName`
3. Pass to Lex bot via session attributes
4. Display in screenpop view

### Changing Queue Routing

1. Edit flow JSON
2. Update "Set working queue" block
3. Change queue ARN placeholder
4. Update CDK stack if creating new queue

---

## Testing Contact Flows

### Manual Testing

1. **Call into Connect instance**
   ```
   Phone: +1-XXX-XXX-XXXX (from Connect console)
   ```

2. **Test scenarios**:
   - Single policy customer
   - Multiple policies (same person)
   - Multiple policies (different people)
   - No policy found
   - Lambda timeout/error

3. **Verify**:
   - Correct prompts played
   - Attributes set properly
   - Lex bot receives session data
   - Agent screenpop displays

### CloudWatch Logs

Monitor flow execution:
- Log Group: `/aws/connect/{instance-id}`
- Filter by ContactId
- Check Lambda invocations
- Verify attribute values

### Flow Metrics

Connect provides metrics for:
- Contacts handled
- Average handle time
- Lambda invocation success rate
- Lex bot success rate
- Transfer rate

---

## Flow Deployment

### Automatic Deployment

Flows are deployed automatically by CDK:

```typescript
const contactFlow = new connect.CfnContactFlow(this, 'ContactFlow', {
  instanceArn: connectInstanceArn,
  name: 'self_service_flow',
  type: 'CONTACT_FLOW',
  content: cdk.Fn.sub(flowContent, substitutionVars)
});
```

### Manual Import (if needed)

1. Go to Connect console
2. Navigate to Routing → Contact flows
3. Click "Create contact flow"
4. Click "Save" → "Import flow"
5. Upload JSON file
6. Manually update ARNs (not recommended)

### Flow Dependencies

Flows must be deployed in order:
1. `screenpop_view` (referenced by others)
2. `screenpop_no_view`
3. `self_service_flow` (references screenpop flows)

CDK handles this automatically via dependencies.

---

## Best Practices

### Error Handling

- Always include error branches for Lambda invocations
- Provide fallback to agent transfer
- Log errors to CloudWatch
- Play user-friendly error messages

### Attribute Management

- Use consistent naming (camelCase)
- Document all attributes in flow comments
- Clear sensitive attributes before transfer
- Validate attribute values before use

### Performance

- Minimize Lambda invocations
- Cache policy data in attributes
- Use asynchronous Lambda invocations where possible
- Set appropriate timeouts (8 seconds for Lambda blocks)

### Security

- Don't log sensitive data (SSN, credit cards)
- Use encryption for stored attributes
- Implement proper IAM permissions
- Audit flow changes

---

## Troubleshooting

### Flow Not Working

1. Check CloudWatch Logs for errors
2. Verify Lambda permissions
3. Test Lambda functions independently
4. Check ARN substitution in deployed flow

### Attributes Not Passing

1. Verify attribute names match exactly
2. Check Lambda response format
3. Ensure "Store customer input" is enabled
3. Review flow execution logs

### Lex Bot Not Responding

1. Verify bot is built and published
2. Check bot alias ARN
3. Verify session attributes format
4. Test bot in Lex console

### Screenpop Not Displaying

1. Verify View resource exists
2. Check View ARN in flow
3. Ensure agent has View permissions
4. Test with screenpop_no_view as fallback

---

## Additional Resources

- [AWS Connect Contact Flow Documentation](https://docs.aws.amazon.com/connect/latest/adminguide/connect-contact-flows.html)
- [Lambda Integration Guide](https://docs.aws.amazon.com/connect/latest/adminguide/connect-lambda-functions.html)
- [Lex Bot Integration](https://docs.aws.amazon.com/connect/latest/adminguide/amazon-lex.html)
- [Troubleshooting Guide](./troubleshooting.md)
