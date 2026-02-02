# Insurance Connect Guidewire Integration

Complete Amazon Connect integration with Guidewire Policy Center and Claims Center. Deploy a full contact center with automated policy lookups, claims processing, and agent screenpop functionality.

## Why This Integration Matters

Integrating Amazon Connect with Guidewire brings your customers' policy, claim, and billing data directly into self-service experiences. This integration:

- **Reduces operational costs** - Automate routine inquiries and claim intake without agent involvement
- **Saves agent time** - Agents receive complete customer context before answering calls
- **Improves customer experience** - Customers get instant access to their information without navigating phone menus
- **Increases first-call resolution** - Real-time data access enables faster issue resolution
- **Scales effortlessly** - Handle peak call volumes without adding staff

By connecting your contact center to Guidewire's system of record, you create seamless experiences that benefit both customers and your operations team.

## Solution Capabilities

This repository provides **two complementary approaches** for integrating Guidewire with Amazon Connect:

### Comparison: When to Use Each Approach

| Feature | AI Agents (Amazon Q) | IVR Self-Service (Lex + AI) |
|---------|---------------------------|---------------------------|
| **Best For** | Complex, multi-step reasoning | Structured, predictable workflows |
| **AI Capability** | Full reasoning + action planning | Intent detection + slot extraction |
| **Conversation Style** | Fully conversational | Guided with AI understanding |
| **Policy Disambiguation** | Conversational back-and-forth | AI understands, then prompts for clarification |
| **Claim Submission** | Natural conversation with context | AI extracts details, guides through steps |
| **Integration Method** | MCP tools + AgentCore Gateway | Lambda functions + Lex intents |
| **Setup Complexity** | Lower - define tools/actions | Moderate - define intents/slots |

**Note:** AI Agents require Amazon Connect Unlimited AI plan for Nova Sonic model support.

---

### 1. AI Agents (Amazon Q in Connect)

Generative AI agents that reason, plan, and take multi-step actions using Model Context Protocol (MCP).

**What It Does:**
- Natural language policy lookup and disambiguation
- Conversational claim submission with full context awareness
- Policy information inquiries
- Claim status checks
- **Multi-step reasoning** - AI determines what actions to take and in what order

**How It Works:**

Amazon Connect AI agents use **Model Context Protocol (MCP)** to access your business systems through the **Connect assistant**:

```
Customer → Connect Assistant → AgentCore Gateway (MCP Server)
                                      ↓
                              MCP Tools (Lambda)
                                      ↓
                              Guidewire APIs
```

**MCP Tools** are standardized interfaces that allow AI agents to:
- **Retrieve information** (policy details, claim status)
- **Take actions** (create claims, update records)
- **Access systems** (PolicyCenter, ClaimCenter)

The AI agent reasons about customer requests, determines which tools to use, and orchestrates multiple actions to resolve issues - all within your defined guardrails.

![AI Agents Architecture](./docs/images/ai-agents-architecture.png)

**Audio Sample:** [Listen to AI Agent Demo](./docs/audio/ai-agent-demo.mp3)

**Technology:** Amazon Connect AI Agents, Amazon Q in Connect, AgentCore, MCP

**Deploy:** See [AI Agents Guide](./ai-agents/README.md)

---

### 2. IVR Self-Service (Lex Bot + Generative AI)

Structured conversational flow using Amazon Lex with generative AI features for intent recognition and slot extraction.

**What It Does:**
- Automated policy lookup via caller ID
- Policy disambiguation (multiple policies on one number)
- **AI-powered intent detection** - understands what customers want from natural language
- **Automatic slot extraction** - pulls key details (dates, descriptions) from customer statements
- Guided claim submission with conversational flow
- Agent screenpop with customer data

**How It Works:**
Customers speak naturally, and Lex uses generative AI to understand their intent and extract information. Then follows a structured flow to complete the task.

**Technology:** Amazon Lex V2 (with generative AI), Lambda, Contact Flows

**Deploy:** Follow Quick Start below

---

**💡 Recommendation:** Deploy both! Use Lex for high-volume routine tasks and AI Agents for complex inquiries. They can share the same VPC, credentials, and Connect instance.

## What This Does

- **Self-Service IVR**: Customers call in, system looks up their policy automatically using caller ID
- **Policy Disambiguation**: Intelligently handles complex scenarios:
  - One phone number with multiple policies (auto, home, life)
  - Multiple people on the same phone number (family members)
  - Different policy types requiring different handling
- **Agent Screenpop**: Agents get customer info displayed when calls transfer - no manual lookup needed
- **Claims Processing**: Lex bot handles claim intake conversationally and creates claims in Guidewire
- **Policy Validation**: Real-time policy lookups during calls ensure accurate information
- **Static IP**: All API calls go through NAT Gateway for firewall allowlisting

## Architecture

### Self-Service Flow
![Self-Service Architecture](docs/images/architecture-diagram-1.png)

### Video of Self-Service Flow

https://github.com/user-attachments/assets/2ae4050c-4207-4d87-b702-34578244f258 

### Agent Screenpop Flow
The system performs policy lookups and passes contact attributes to a Connect workspace view that prepopulates the Jutro application for agents. The view builds the app path dynamically based on customer data and launches the appropriate Guidewire interface:

![Agent Screenpop Architecture](docs/images/architecture-diagram-2.png)

![Sample Jutro Application](docs/images/sample-jutro-app.png)

**Note**: To implement this screenpop functionality, you'll need to create a third-party application in your Connect instance that can receive contact attributes and construct the appropriate Jutro app URLs.


### Video of Screen-Pop Flow

[https://github.com/user-attachments/assets/2ae4050c-4207-4d87-b702-34578244f258](https://github.com/user-attachments/assets/43dc6add-8e67-4b8f-bdb2-d6fbfd18fbf2)

#### How the Screenpop AppPath Works

The screenpop flows construct a URL path with customer data that gets passed to your Jutro application:

**Path Construction:**
```
/file-claim?firstName=Amy&lastName=Doe&contactNumber=555-555-5555&street=123%20Main%20St&city=San%20Mateo&state=CA&postalCode=94404
```

**Why We Build the Path:**
- The Jutro app expects query parameters to pre-populate the claim form
- URL-encoded values (with `v` prefix like `vstreet`) ensure special characters are handled correctly
- The path is constructed in the contact flow using the `Set contact attributes` block
- The path is stored in the `AppPath` attribute and passed to the Connect view

**What Your Jutro App Receives:**
1. The Connect view launches with the `AppPath` parameter
2. Your Jutro application reads the query parameters from the URL
3. The app pre-populates form fields with customer data (name, address, phone, policy number)
4. Agents see a fully populated form when the call connects - no manual data entry needed

**Implementation in Contact Flows:**

In `screenpop_no_view.json`, the AppPath is built like this:
```json
{
  "Type": "UpdateContactAttributes",
  "Parameters": {
    "Attributes": {
      "AppPath": "/file-claim?firstName=$.Attributes.customerFirstName&lastName=$.Attributes.customerLastName&contactNumber=$.Attributes.contactNumber&street=$.Attributes.vstreet&city=$.Attributes.vcity&state=$.Attributes.state&postalCode=$.Attributes.postalCode"
    }
  }
}
```

The view then passes this path to your Jutro application:
```json
{
  "Type": "ShowView",
  "Parameters": {
    "ViewData": {
      "Application_1759245472472": {
        "Path": "$.Attributes.AppPath"
      }
    }
  }
}
```

**Customizing for Your App:**
- Modify the path template in `screenpop_no_view.json` to match your Jutro app's expected parameters
- Add or remove query parameters based on your form fields
- Update the Lambda to return additional customer data fields as needed

### AI Agent Assistance
Real-time FAQ answers are provided to agents while customers are talking, eliminating the need for manual lookups:

![Q FAQ Assistance](docs/images/q-faq-assistance.png)

## Quick Start

1. **Configure your setup**:
   ```bash
   # Copy the sample config file
   cp config.json.sample config.json
   
   # Edit config.json with your Guidewire endpoints and credentials
   {
   # Edit config.json with your Guidewire endpoints and credentials
   {
     "guidewire": {
       "pc_api_root": "https://your-policy-center.guidewire.net/rest",
       "cc_api_root": "https://your-claims-center.guidewire.net/rest",
       "username": "your-username",
       "password": "your-password"
     },
     "aws": {
       "profile": "default",
       "region": "us-east-1",
       "account": null
     },
     "connect": {
       "existing_instance_id": null,
       "instance_alias": "insurance-connect-2024"
     },
     "vpc": {
       "existing_vpc_id": null,
       "existing_subnet_ids": []
     }
   }
   ```

   **Configuration Details**:
   - `guidewire.pc_api_root`: Guidewire **Policy Center** REST API endpoint - used for policy lookups and customer data retrieval
   - `guidewire.cc_api_root`: Guidewire **Claims Center** REST API endpoint - used for creating and submitting claims
   - `guidewire.username`: Your Guidewire API username
   - `guidewire.password`: Your Guidewire API password
   - `aws.profile`: AWS CLI profile name to use for deployment
   - `aws.region`: AWS region for deployment
   - `connect.existing_instance_id`: (Optional) Use an existing Connect instance instead of creating a new one
   - `connect.instance_alias`: Alias name for your Connect instance (if creating new)
   - `vpc.existing_vpc_id`: (Optional) Use an existing VPC instead of creating a new one
   - `vpc.existing_subnet_ids`: (Optional) Existing subnet IDs if using existing VPC

2. **Install dependencies**:
   ```bash
   npm install
   ```

3. **Deploy the main stack**:
   ```cmd
   # Windows
   deploy.bat
   
   # Linux/Mac/WSL
   ./deploy.sh
   ```

4. **(Optional) Deploy AI Agents stack**:
   ```cmd
   # Windows
   cd ai-agents
   deploy.bat
   
   # Linux/Mac/WSL
   cd ai-agents
   ./deploy.sh
   ```

That's it. Everything gets deployed and wired up automatically.

## Prerequisites

- AWS CLI configured with appropriate permissions
- Node.js and npm installed
- Python 3.x installed
- CDK CLI installed (`npm install -g aws-cdk`)
- Your Guidewire API endpoints accessible

## Post-Deployment Setup

### 1. Allowlist NAT Gateway IP in Guidewire

All Lambda functions route through a NAT Gateway for static IP addressing. You must allowlist this IP in Guidewire Cloud.

**Get NAT Gateway IP**:
```bash
# Find NAT Gateway from stack outputs
aws cloudformation describe-stacks \
  --stack-name InsuranceConnectGuidewireStack \
  --query 'Stacks[0].Outputs[?OutputKey==`VpcId`].OutputValue' \
  --output text

# Get NAT Gateway Elastic IP
aws ec2 describe-nat-gateways \
  --filter "Name=vpc-id,Values=YOUR_VPC_ID" \
  --query 'NatGateways[0].NatGatewayAddresses[0].PublicIp' \
  --output text
```

**Add to Guidewire**:
1. Login to Guidewire Cloud Console
2. Navigate to Network Permissions
3. Click "Add IP Address" or "Add Network Permission"
4. Enter the NAT Gateway IP with `/32` CIDR notation (e.g., `54.123.45.67/32`)
5. Add description: "AWS Connect Integration - NAT Gateway"
6. Save changes

**For AI Agents**: If you deployed the AI Agents stack, you'll need to allowlist the NAT Gateway IP from that VPC as well. Repeat the above steps to get the IP from the AI Agents VPC and add it to Guidewire.

![Guidewire Network Permissions](docs/images/guidewire-network-permissions.png)

**Note**: Refer to [Guidewire Cloud Network Security Documentation](https://docs.guidewire.com/) for detailed instructions.

### 2. Configure Phone Numbers

**2a. Claim a Phone Number** (if needed):
1. Go to Amazon Connect console
2. Open your instance
3. Go to "Phone numbers" → "Claim a number"
4. Select a phone number
5. Click "Save"

**2b. Associate Contact Flows to Phone Numbers**:

For **IVR Self-Service**:
1. In Amazon Connect console, go to "Phone numbers"
2. Select your phone number
3. Under "Contact flow / IVR", select `self_service_flow`
4. Click "Save"

For **Agent Screenpop** (requires separate phone number):
1. In Amazon Connect console, go to "Phone numbers"
2. Select a different phone number (or claim a new one)
3. Under "Contact flow / IVR", select `screenpop_view`
4. Click "Save"

For **AI Agents** (optional):
1. In Amazon Connect console, go to "Phone numbers"
2. Select a phone number (can be the same as self-service or separate)
3. Under "Contact flow / IVR", select `ai_agent_flow`
4. Click "Save"

**Note**: This deployment includes three contact flows:
- `self_service_flow` - Requires a phone number for customer entry point
- `screenpop_view` - Requires a phone number for agent-assisted calls with screenpop
- `screenpop_no_view` - Does not need a phone number (used as a transfer target)

For testing, you'll need separate phone numbers for `self_service_flow` and `screenpop_view`. In production, these flows can be connected together via flow transfers to enable both self-service and agent-assisted use cases on a single number.

### 3. Add Insurance Queue to Routing Profiles

1. In Amazon Connect console, go to "Users" → "Routing profiles"
2. Select the routing profile your agents use (e.g., "Basic Routing Profile")
3. Click "Edit"
4. Under "Queues", click "Add queue"
5. Select `InsuranceQueue` and set priority/delay
6. Click "Save"

Now agents assigned to this routing profile can handle calls from the Insurance queue.

**Security Profiles**: Ensure your agents have the appropriate security profile permissions:
- **Agent** - Basic permissions for handling calls
- **CallCenterManager** - For supervisors who need queue management
- Add custom permissions for Views if using screenpop functionality

### 4. Test the Integration

1. Call your Connect number
2. Verify policy lookup works
3. Test claim creation flow
4. Check agent screenpop functionality

### 5. Set Up Amazon Q in Connect (Required for AI Agents)

The deployment creates an Amazon Q in Connect assistant (`InsuranceWisdomAssistant`). This is required for AI agents to function.

1. **Enable Amazon Q in Connect**:
   - Go to Amazon Connect console
   - Navigate to "Agent applications" → "Amazon Q"
   - Enable Amazon Q and select `InsuranceWisdomAssistant`
   - This step is required before AI agents can use MCP tools

2. **Add Knowledge Base (Optional for FAQs)**:
   - If you want FAQ support, prepare documents (PDFs recommended)
   - Go to Amazon Q in Connect console
   - Select your `InsuranceWisdomAssistant`
   - Click "Add knowledge base"
   - Choose "S3" as source and upload documents
   - Click "Sync now"
   - Note: Knowledge base is optional; AI agents work without it using MCP tools

**Recommended documents to upload**:
- Insurance policy terms and conditions
- Claims processing procedures
- Common customer questions and answers
- Product documentation
- Compliance guidelines

### 6. Set Up AI Agents (Optional)

If you deployed the AI Agents stack (`ai-agents/`), follow these steps to connect the MCP tools to Amazon Connect:

#### 6a. Configure Guidewire Credentials

The MCP Lambda functions need valid Guidewire API credentials stored in AWS Secrets Manager:

1. Go to AWS Console → Secrets Manager
2. Find the secret named `guidewire-credentials`
3. Click "Retrieve secret value"
4. Click "Edit"
5. Click the "Plaintext" tab
6. Replace the placeholder with valid JSON:
   ```json
   {
     "username": "your-guidewire-username",
     "password": "your-guidewire-password"
   }
   ```
7. Replace `your-guidewire-username` and `your-guidewire-password` with your actual Guidewire API credentials
8. Click "Save"

**Note**: The secret must be valid JSON. If you see an error about converting to key/value pairs, use the Plaintext tab.

#### 6b. Configure AgentCore Gateway

The CDK stack automatically configures the Discovery URL, but you need to update the Allowed audiences to use the specific Gateway ID:

1. Go to AWS Console → Search "Amazon Bedrock AgentCore"
2. Click "Gateways" in left navigation
3. Find the gateway created by your stack (e.g., `GuidewireClaimsGateway`)
4. Copy the Gateway ID from the details section (e.g., `gw-abc123def456`)
5. Click "Edit" on the Inbound Identity section
6. Update the JWT authentication:
   - **Discovery URL**: Should already be set to `https://{your-connect-instance}.my.connect.aws/.well-known/openid-configuration` - **DO NOT CHANGE THIS**
   - **Allowed audiences**: Replace the wildcard with the Gateway ID you copied in step 4
   - Ensure "Allowed clients" is **unchecked**
7. Save changes

**Critical**: Only change the Allowed audiences field. Do not modify Discovery URL, add/remove MCP targets, or change any other settings.

**If you get error "New MCP Version(s) cannot be added to existing gateway":**
1. Go to AWS Console → CloudFormation
2. Delete the `GuidewireMcpStack` stack
3. Wait for deletion to complete
4. Run `deploy.bat` from the `ai-agents` folder to recreate the stack
5. Repeat steps 1-7 above, changing ONLY the Allowed audiences field

#### 6c. Associate MCP Server with Connect

1. Go to Amazon Connect console
2. Navigate to "Third-party applications" in the left navigation
3. Click "Add application"
4. Configure:
   - **Display name**: `guidewire-mcp`
   - **Description**: `MCP server for Guidewire integration`
   - **Application type**: Select "MCP server"
5. Select your Connect instance in "Instance association"
6. Click "Add application"

**Verification**: After adding the application, the application details should display the AgentCore Gateway URL you configured in step 6a. If the gateway URL doesn't appear:
- Go back to step 6a and verify the Discovery URL matches your Connect instance alias
- Ensure the Gateway ID is correctly set in "Allowed audiences"
- Wait a few minutes and try adding the application again

#### 6d. Enable Amazon Q in Connect (Required)

Amazon Q in Connect (formerly Wisdom Assistant) must be enabled to use AI agents. The CDK creates the assistant, but you must manually associate it with your Connect instance:

1. Go to Amazon Connect console → Your instance
2. In the left navigation, click "Amazon Q"
3. Click "Enable Amazon Q"
4. Select the assistant created by CDK: `InsuranceWisdomAssistant`
5. Click "Enable"

**Note**: This step is required for AI agents to function. Without Amazon Q enabled, AI agents cannot access tools or provide assistance.

#### 6e. Create Security Profile for AI Agent

1. In Amazon Connect console, go to "Users" → "Security profiles"
2. Click "Add new security profile"
3. Configure:
   - **Security profile name**: `Guidewire-AI-Agent`
   - **Description**: `Security profile for AI agents handling Guidewire operations`
4. Set permissions:
   - **Contact Control Panel (CCP)**: Select "Access Contact Control Panel"
   - **Agent Applications**: Select "Connect assistant - View"
   - **Tools**: Select "Access" for the following Guidewire MCP tools:
     - `ClaimsTarget___create_claim`
     - `ClaimsTarget___get_claim_status`
     - `ClaimsTarget___search_claims`
     - `CustomerTarget___search_customers`
     - `PolicyTarget___get_policy_coverage`
     - `PolicyTarget___get_policy_details`
     - `PolicyTarget___search_policies`
5. Click "Save"

#### 6f. Create and Configure AI Agent

1. In Amazon Connect console, click "AI agent designer" in left navigation
2. Click "AI agents" → "Create AI agent"
3. Configure:
   - **Name**: `guidewire-agent`
   - **AI Agent type**: Select "Orchestration"
   - **Copy from existing**: Select "SelfServiceOrchestrator"
   - **Description**: `AI agent for Guidewire policy and claims operations`
4. Click "Create"
5. Set the locale: English (US)
6. Select security profile: `Guidewire-AI-Agent`
7. Click "Save"

#### 6g. Add MCP Tools to AI Agent

1. In the Tools tab, click "Add tool"
2. Select namespace: `gateway_guidewire-mcp-{id}`
3. Add each tool (match the exact names from the security profile):
   - `ClaimsTarget___create_claim` - **Enable "User Confirmation"** to confirm claim details before creating
   - `ClaimsTarget___get_claim_status` (no user confirmation)
   - `ClaimsTarget___search_claims` (no user confirmation)
   - `CustomerTarget___search_customers` (no user confirmation)
   - `PolicyTarget___get_policy_coverage` (no user confirmation)
   - `PolicyTarget___get_policy_details` (no user confirmation)
   - `PolicyTarget___search_policies` (no user confirmation)
4. Remove the default "Retrieve" tool (if present)
5. Click "Save"

**Final tool list should include:**
- Complete (return to control)
- Escalate (return to control)
- ClaimsTarget___create_claim (MCP with confirmation)
- ClaimsTarget___get_claim_status (MCP)
- ClaimsTarget___search_claims (MCP)
- CustomerTarget___search_customers (MCP)
- PolicyTarget___get_policy_coverage (MCP)
- PolicyTarget___get_policy_details (MCP)
- PolicyTarget___search_policies (MCP)

#### 6h. Configure AI Prompt

The AI agent uses a custom prompt to guide its behavior. Create the prompt using the `clara_fixed` template from the `ai-agents` folder:

1. **Create AI Prompt**:
   - In Connect console, go to "AI agent designer" → "Prompts"
   - Click "Create AI prompt"
   - Name: `Guidewire_v1`
   - AI prompt type: Select "Orchestration"
   - Click "Create"

2. **Configure Prompt**:
   - Choose your preferred model
   - Copy the prompt content from `ai-agents/clara_fixed` file
   - Paste into the prompt editor
   - Click "Save" → "Publish"

3. **Add Prompt to AI Agent**:
   - Navigate back to "AI agents"
   - Click on your agent
   - Click "Edit in agent builder"
   - Remove the existing prompt (if any)
   - Click "Add Prompt"
   - Select your `Guidewire_v1` prompt
   - Click "Save"

**Note**: The `clara_fixed` prompt defines Clara's personality and capabilities for handling insurance inquiries.

#### 6i. Create Lex Bot for AI Agent

Amazon Connect uses Lex bots to integrate with AI agents.

1. **Create the Bot:**
   - Log in to Connect admin: `https://{your-instance}.my.connect.aws/`
   - Navigate to "Routing" → "Conversational AI" → "Bots"
   - Click "Create Conversational AI bot"
   - Configure:
     - **Bot name**: `GuidewireBot`
     - **Bot description**: `Bot for Guidewire AI agent`
     - **COPPA**: Choose "No"
   - Click "Create"

2. **Add Language and Enable AI Agent:**
   - Click "Add language" → Select "English (US)"
   - Go to "Configuration" tab
   - Find "Amazon Connect AI agent in Connect intent" toggle
   - Toggle to "Enabled"
   - In the dialog, select your Connect Assistant ARN from dropdown
   - Click "Confirm"

4. **Build and Publish:**
   - Click "Build language" (top right)
   - Wait for build to complete (~2 minutes)
   - Confirm build was successful

The bot is now ready to use in your contact flows with the AI agent.

#### 6j. Import AI Agent Contact Flow

1. Download the flow: `contact_flows/ai_agent_flow.json`
2. In Connect admin, go to "Routing" → "Flows"
3. Click "Create flow" dropdown → "Import flow (beta)"
4. Upload `ai_agent_flow.json`
5. The flow will open in the editor
6. Update the **Get customer input** block:
   - Click the "Get customer input" block
   - **Lex bot**: Select your `GuidewireBot`
   - **Alias**: Select the bot alias
   - **Domain**: Set to your Wisdom domain
   - **AI agent**: Select your AI agent
   - **Version**: Select the AI agent version
   - **Queue**: Select `InsuranceQueue`
7. Click "Save" → "Publish"
8. Associate the flow with a phone number (see step 2 in Post-Deployment Setup)

**Flow structure:**
- Enable logging
- Set voice to Joanna (Generative)
- Enable call recording
- Get customer input with Lex bot and AI agent
- Transfer to queue

#### 6k. Test AI Agent

1. Call your Connect number
2. Say "I need to file a claim"
3. AI agent should:
   - Verify your identity using customer tools
   - Ask for claim details conversationally
   - Create claim using MCP tools
   - Confirm claim number

**Note**: AI Agents require Amazon Connect Unlimited AI plan for Nova Sonic model support.

## Architecture

**Infrastructure:**
- VPC with private subnets and NAT Gateway (static IP)
- 4 Lambda functions with shared layer
  - policy_lookup
  - policy_lookup_screenpop
  - elicit_slot
  - claims_fulfillment
- Connect instance with Contact Lens enabled
- Lex bot with claims processing
- Contact flows with automatic ARN injection
- Custom Connect View for Guidewire JDP app screenpops

## Videos

### Self-Service Demo

Shows complete customer self-service experience from call to claim creation.

<video width="800" controls>
  <source src="./docs/videos/self-service-demo.mp4" type="video/mp4">
  Your browser does not support the video tag. <a href="./docs/videos/self-service-demo.mp4">Download video</a>
</video>

### Customer Lookup Demo

Demonstrates automated policy lookup and customer identification.

<video width="800" controls>
  <source src="./docs/videos/customer-lookup-demo.mp4" type="video/mp4">
  Your browser does not support the video tag. <a href="./docs/videos/customer-lookup-demo.mp4">Download video</a>
</video>

## Documentation

- [Lambda Functions](./docs/lambda-functions.md) - Details on each Lambda function
- [Contact Flows](./docs/contact-flows.md) - How the call flows work
- [Third-Party Integration](./docs/third-party-integration.md) - Connecting external systems
- [Credentials Setup](./CREDENTIALS_SETUP.md) - How credentials are managed securely

## Project Structure

```
├── lambda/
│   ├── layer/requests.zip              # Shared dependencies
│   ├── policy_lookup/                  # Policy Center integration
│   ├── policy_lookup_screenpop/        # Agent screenpop data
│   ├── elicit_slot/                    # Slot validation
│   └── claims_fulfillment/             # Claims Center integration
├── lex_bot/
│   └── claim-bot-export.zip            # Lex bot configuration
├── contact_flows/
│   ├── self_service_flow.json          # Main IVR flow
│   ├── screenpop_no_view.json          # Agent flow (no screenpop)
│   └── screenpop_view.json             # Agent flow (with screenpop)
├── lib/
│   └── insurance_connect_guidewire-stack.ts  # CDK infrastructure
├── config.json                         # Configuration
└── deploy.bat                          # Deployment script
```

## Troubleshooting

### Common Issues

#### 1. Lambda Returns Error in Contact Flow

**Symptom:** Contact flow logs show "The Lambda Function Returned An Error" but Lambda logs show successful execution.

**Solution:**
1. Open the affected contact flow in the Connect console
2. Click "Save" (even without changes)
3. Click "Publish"
4. Test again

**Affected Flows:**
- `screenpop_no_view` - Must be republished after Lambda changes
- `screenpop_view` - Must be republished after view or attribute changes
- `self_service_flow` - Must be republished after Lex bot or Lambda changes

---

#### 2. Policy Lookup Returns No Results

**Symptom:** Lambda executes successfully but returns `policies_found: "0"`.

**Possible Causes:**
- Phone number format mismatch
- Guidewire API credentials incorrect
- Network connectivity issues (VPC/security groups)
- Account search pagination limit reached

**Debugging Steps:**
1. Check Lambda logs for API connection test:
   ```
   [INFO] Testing API connectivity...
   ```
2. Verify phone number normalization:
   ```
   [INFO] Extracted phone: '+14104907840'
   ```
3. Check Secrets Manager credentials are correct
4. Verify VPC has NAT Gateway for outbound connectivity
5. Test Guidewire API directly from Lambda VPC

---

### Best Practices

1. **Always republish flows after CDK deployment** - Ensures flows use the latest configurations
2. **Test Lambda functions independently** - Use test events in Lambda console before testing in flows
3. **Check CloudWatch logs** - Both Lambda and Connect flow logs provide detailed debugging info
4. **Use empty strings, not null** - Connect requires all return values to be strings
5. **Version control your flows** - Export flows after manual changes in the console

---

## Support

For issues or questions:
1. Review the deployment logs
2. Check the Troubleshooting section above
3. Open an issue in this repository

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
