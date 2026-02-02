#!/bin/bash

# Load config to get AWS profile
AWS_PROFILE=$(node -p "JSON.parse(require('fs').readFileSync('config.json', 'utf8')).aws_profile")

# Set profile if specified
if [ "$AWS_PROFILE" != "null" ] && [ "$AWS_PROFILE" != "" ]; then
    export AWS_PROFILE="$AWS_PROFILE"
    echo "Using AWS profile: $AWS_PROFILE"
else
    echo "Using default AWS profile"
fi

echo "Building CDK project..."
npm run build

echo "Bootstrapping CDK (if needed)..."
npx cdk bootstrap

echo "Deploying Insurance Connect Guidewire Stack..."
npx cdk deploy --require-approval never

echo "Getting stack outputs..."
BOT_ID=$(aws cloudformation describe-stacks --stack-name InsuranceConnectGuidewireStack --query 'Stacks[0].Outputs[?OutputKey==`LexBotId`].OutputValue' --output text)
BOT_ROLE_ARN=$(aws cloudformation describe-stacks --stack-name InsuranceConnectGuidewireStack --query 'Stacks[0].Outputs[?OutputKey==`LexBotRoleArn`].OutputValue' --output text)

echo "Bot ID: $BOT_ID"

# Import Lex bot if ZIP file exists
if [ -f "lex_bot/bot-export.zip" ]; then
    echo "Importing Lex bot configuration..."
    
    IMPORT_ID="insurance-bot-import-$(date +%s)"
    
    aws lexv2-models start-import \
        --import-id "$IMPORT_ID" \
        --resource-specification "{\"botImportSpecification\":{\"botName\":\"InsuranceBot\",\"roleArn\":\"$BOT_ROLE_ARN\",\"dataPrivacy\":{\"childDirected\":false}}}" \
        --merge-strategy Overwrite \
        --import-source fileb://lex_bot/bot-export.zip
    
    echo "Waiting for bot import to complete..."
    aws lexv2-models wait import-completed --import-id "$IMPORT_ID"
    
    echo "Bot import completed!"
else
    echo "No lex_bot/bot-export.zip found - using basic bot structure"
fi

# Import Connect contact flows if they exist
if [ -d "contact_flows" ] && [ "$(ls -A contact_flows/*.json 2>/dev/null)" ]; then
    echo "Contact flow JSON files found - import them manually via Connect console"
    echo "Files to import:"
    ls contact_flows/*.json
fi

echo "Deployment complete!"
echo "Check the outputs for resource ARNs and IDs"
