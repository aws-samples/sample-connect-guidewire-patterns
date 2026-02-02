@echo off
REM Guidewire MCP Lambda Deployment Script for Windows

echo 🚀 Deploying Guidewire MCP Lambda Functions...

REM Load config to get AWS profile
for /f "tokens=*" %%i in ('node -p "JSON.parse(require('fs').readFileSync('../config.json', 'utf8')).aws.profile"') do set AWS_PROFILE_CONFIG=%%i

REM Set profile if specified
if not "%AWS_PROFILE_CONFIG%"=="null" if not "%AWS_PROFILE_CONFIG%"=="" (
    set AWS_PROFILE=%AWS_PROFILE_CONFIG%
    echo Using AWS profile: %AWS_PROFILE%
) else (
    echo Using default AWS profile
)

echo Deploying AI Agents stack...
cdk deploy --require-approval never
if errorlevel 1 (
    echo Deployment failed!
    pause
    exit /b 1
)

echo ✅ Deployment complete!
pause

if "%CONNECT_INSTANCE%"=="" (
    echo ❌ Error: CONNECT_INSTANCE environment variable is required
    exit /b 1
)

if "%AWS_REGION%"=="" (
    echo ❌ Error: AWS_REGION environment variable is required
    exit /b 1
)

echo ✅ Environment variables validated

REM Check if requests layer exists
if not exist "layers\requests-layer.zip" (
    echo 📦 Creating requests layer...
    mkdir layers\python 2>nul
    pip install requests -t layers\python\
    cd layers
    powershell -command "Compress-Archive -Path python -DestinationPath requests-layer.zip -Force"
    cd ..
    echo ✅ Requests layer created
)

REM Bootstrap CDK if needed
echo 🔧 Bootstrapping CDK...
cdk bootstrap

REM Deploy the stack
echo 🚀 Deploying CDK stack...
cdk deploy --require-approval never

echo ✅ Deployment complete!
echo.
echo 📋 Next steps:
echo 1. Populate the Guidewire credentials in AWS Secrets Manager
echo 2. Configure Amazon Connect to use the AgentCore Gateway
echo 3. Test the Lambda functions
echo.
echo 🔍 Check CloudFormation outputs for ARNs and URLs

pause
