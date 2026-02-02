# Guidewire Credentials Setup

This guide explains how Guidewire API credentials are managed in this solution.

## Overview

Guidewire credentials are:
1. **Configured** in `config.json` (local file, not committed to git)
2. **Stored** in AWS Secrets Manager during deployment
3. **Retrieved** by Lambda functions at runtime

This approach keeps credentials secure and out of source code.

---

## Configuration

### Step 1: Edit config.json

Add your Guidewire credentials to `config.json`:

```json
{
  "pc_api_root": "https://your-policy-center.guidewire.net/rest",
  "cc_api_root": "https://your-claims-center.guidewire.net/rest",
  "guidewire_username": "your-username",
  "guidewire_password": "your-password",
  "existing_vpc_id": null,
  "existing_connect_instance_id": null,
  "connect_instance_alias": "insurance-connect-2024",
  "aws_profile": "your-profile"
}
```

**Important**: `config.json` is in `.gitignore` and will NOT be committed to git.

### Step 2: Deploy

Run the deployment script:

```bash
# Windows
deploy.bat

# Linux/Mac/WSL
./deploy.sh
```

The CDK stack will:
1. Read credentials from `config.json`
2. Create AWS Secrets Manager secret: `insurance-connect-guidewire-credentials`
3. Store credentials securely in Secrets Manager
4. Pass secret ARN to Lambda functions via environment variable

---

## How It Works

### CDK Stack (Deployment Time)

```typescript
// Read from config.json
const config = JSON.parse(fs.readFileSync('config.json', 'utf8'));

// Create secret in Secrets Manager
const guidewireSecret = new secretsmanager.Secret(this, 'GuidewireCredentials', {
  secretName: 'insurance-connect-guidewire-credentials',
  secretObjectValue: {
    username: cdk.SecretValue.unsafePlainText(config.guidewire_username),
    password: cdk.SecretValue.unsafePlainText(config.guidewire_password)
  }
});

// Pass secret ARN to Lambda
environment: {
  GUIDEWIRE_SECRET_ARN: guidewireSecret.secretArn
}
```

### Lambda Functions (Runtime)

```python
def _get_credentials():
    """Retrieve credentials from AWS Secrets Manager"""
    import boto3
    import json
    
    secret_arn = os.environ.get('GUIDEWIRE_SECRET_ARN')
    client = boto3.client('secretsmanager')
    
    response = client.get_secret_value(SecretId=secret_arn)
    secret = json.loads(response['SecretString'])
    
    return {
        'username': secret['username'],
        'password': secret['password']
    }
```

---

## Security Benefits

✅ **No hardcoded credentials** - Credentials never in source code  
✅ **Encrypted at rest** - Secrets Manager encrypts with KMS  
✅ **Encrypted in transit** - TLS for all API calls  
✅ **IAM controlled** - Only Lambda role can read secret  
✅ **Audit trail** - CloudTrail logs all secret access  
✅ **Rotation ready** - Can enable automatic rotation  

---

## Updating Credentials

### Option 1: Redeploy (Recommended)

1. Update `config.json` with new credentials
2. Run `deploy.bat` or `./deploy.sh`
3. CDK will update the secret automatically

### Option 2: AWS Console

1. Go to AWS Secrets Manager console
2. Find secret: `insurance-connect-guidewire-credentials`
3. Click "Retrieve secret value"
4. Click "Edit"
5. Update username/password
6. Click "Save"

### Option 3: AWS CLI

```bash
aws secretsmanager update-secret \
  --secret-id insurance-connect-guidewire-credentials \
  --secret-string '{"username":"new-user","password":"new-pass"}'
```

**Note**: Lambda functions will use new credentials on next invocation (no restart needed).

---

## Credential Rotation

### Manual Rotation

1. Update credentials in Guidewire
2. Update secret in AWS (see "Updating Credentials" above)
3. Test Lambda functions

### Automatic Rotation (Advanced)

Enable automatic rotation with Lambda rotation function:

```typescript
const rotationLambda = new lambda.Function(this, 'RotationFunction', {
  runtime: lambda.Runtime.PYTHON_3_12,
  handler: 'index.handler',
  code: lambda.Code.fromAsset('lambda/rotation')
});

guidewireSecret.addRotationSchedule('RotationSchedule', {
  rotationLambda: rotationLambda,
  automaticallyAfter: cdk.Duration.days(30)
});
```

---

## Troubleshooting

### Error: "GUIDEWIRE_SECRET_ARN environment variable required"

**Cause**: Lambda doesn't have secret ARN in environment

**Solution**: Redeploy stack to add environment variable

### Error: "Failed to retrieve credentials from Secrets Manager"

**Cause**: Lambda role lacks Secrets Manager permissions

**Solution**: Check IAM role has `secretsmanager:GetSecretValue` permission

### Error: "401 Unauthorized" from Guidewire

**Cause**: Invalid credentials in secret

**Solution**: 
1. Verify credentials work with curl:
```bash
curl -u username:password https://your-guidewire.com/rest/policy/v1/policies
```
2. Update secret with correct credentials

### Credentials Not Updating

**Cause**: Lambda using cached credentials

**Solution**: Lambda retrieves credentials on each invocation, no caching. Check secret was actually updated.

---

## Best Practices

1. **Use strong passwords** - Follow your organization's password policy
2. **Rotate regularly** - Change credentials every 90 days
3. **Limit access** - Only grant Secrets Manager access to necessary roles
4. **Monitor access** - Review CloudTrail logs for secret access
5. **Use separate credentials per environment** - Different creds for dev/staging/prod
6. **Never commit config.json** - Already in .gitignore, but double-check

---

## Cost

AWS Secrets Manager pricing:
- **$0.40 per secret per month**
- **$0.05 per 10,000 API calls**

For this solution:
- 1 secret = **$0.40/month**
- ~1,000 Lambda invocations/day = ~$0.15/month
- **Total: ~$0.55/month**

---

## Additional Resources

- [AWS Secrets Manager Documentation](https://docs.aws.amazon.com/secretsmanager/)
- [Lambda Environment Variables](https://docs.aws.amazon.com/lambda/latest/dg/configuration-envvars.html)
- [Guidewire API Authentication](https://docs.guidewire.com/)
