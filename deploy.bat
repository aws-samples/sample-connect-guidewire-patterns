@echo off

REM Load config to get AWS profile
for /f "tokens=*" %%i in ('node -p "JSON.parse(require('fs').readFileSync('config.json', 'utf8')).aws.profile"') do set AWS_PROFILE_CONFIG=%%i

REM Set profile if specified
if not "%AWS_PROFILE_CONFIG%"=="null" if not "%AWS_PROFILE_CONFIG%"=="" (
    set AWS_PROFILE=%AWS_PROFILE_CONFIG%
    echo Using AWS profile: %AWS_PROFILE%
) else (
    echo Using default AWS profile
)

echo Building CDK project...
call npm run build
if errorlevel 1 (
    echo Build failed!
    pause
    exit /b 1
)

echo Bootstrapping CDK (if needed)...
call npm run cdk bootstrap
if errorlevel 1 (
    echo Bootstrap failed!
    pause
    exit /b 1
)

echo Deploying Insurance Connect Guidewire Stack...
call npm run cdk deploy -- --require-approval never
if errorlevel 1 (
    echo Deployment failed!
    pause
    exit /b 1
)

echo Getting stack outputs...
for /f "tokens=*" %%i in ('aws cloudformation describe-stacks --stack-name InsuranceConnectGuidewireStack --query "Stacks[0].Outputs[?OutputKey==`LexBotId`].OutputValue" --output text') do set BOT_ID=%%i

echo Bot ID: %BOT_ID%
echo.
echo ✅ Deployment complete!
echo.
echo The CDK has automatically created:
echo   - Lex bot and bot alias
echo   - All contact flows (self_service_flow, screenpop_view, screenpop_no_view, ai_agent_flow)
echo   - Lambda functions
echo   - VPC and networking
echo.
echo Next steps:
echo   1. Allowlist NAT Gateway IP in Guidewire
echo   2. Associate contact flows to phone numbers in Connect console
echo   3. Add Insurance queue to routing profiles
echo.
pause
