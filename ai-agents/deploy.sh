#!/bin/bash

# Guidewire MCP Lambda Deployment Script
# This script deploys all three Lambda functions (Customer, Policy, Claims) in VPC

set -e

echo "🚀 Deploying Guidewire MCP Lambda Functions..."

# Check required environment variables
if [ -z "$GUIDEWIRE_VPC_ID" ]; then
    echo "❌ Error: GUIDEWIRE_VPC_ID environment variable is required"
    exit 1
fi

if [ -z "$GUIDEWIRE_PC_API_ROOT" ]; then
    echo "❌ Error: GUIDEWIRE_PC_API_ROOT environment variable is required"
    exit 1
fi

if [ -z "$GUIDEWIRE_CC_API_ROOT" ]; then
    echo "❌ Error: GUIDEWIRE_CC_API_ROOT environment variable is required"
    exit 1
fi

if [ -z "$CONNECT_INSTANCE" ]; then
    echo "❌ Error: CONNECT_INSTANCE environment variable is required"
    exit 1
fi

echo "✅ Environment variables validated"

# Check if requests layer exists
if [ ! -f "layers/requests-layer.zip" ]; then
    echo "📦 Creating requests layer..."
    mkdir -p layers/python
    pip install requests -t layers/python/
    cd layers
    zip -r requests-layer.zip python/
    cd ..
    echo "✅ Requests layer created"
fi

# Bootstrap CDK if needed
echo "🔧 Bootstrapping CDK..."
cdk bootstrap

# Deploy the stack
echo "🚀 Deploying CDK stack..."
cdk deploy --require-approval never

echo "✅ Deployment complete!"
echo ""
echo "📋 Next steps:"
echo "1. Populate the Guidewire credentials in AWS Secrets Manager"
echo "2. Configure Amazon Connect to use the AgentCore Gateway"
echo "3. Test the Lambda functions"
echo ""
echo "🔍 Check CloudFormation outputs for ARNs and URLs"
