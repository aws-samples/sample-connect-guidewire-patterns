import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as connect from 'aws-cdk-lib/aws-connect';
import * as lex from 'aws-cdk-lib/aws-lex';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import { Construct } from 'constructs';
import * as fs from 'fs';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import * as path from 'path';

interface Config {
  guidewire: {
    pc_api_root: string;
    cc_api_root: string;
    username: string;
    password: string;
  };
  aws: {
    profile: string | null;
    region: string;
    account: string | null;
  };
  connect: {
    existing_instance_id: string | null;
    instance_alias: string | null;
  };
  vpc: {
    existing_vpc_id: string | null;
    existing_subnet_ids: string[];
  };
}

export class InsuranceConnectGuidewireStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // Load configuration
    const config: Config = JSON.parse(fs.readFileSync(path.join(__dirname, '../config.json'), 'utf8'));

    // Create Secrets Manager secret for Guidewire credentials
    const guidewireSecret = new secretsmanager.Secret(this, 'GuidewireCredentials', {
      secretName: 'insurance-connect-guidewire-credentials',
      description: 'Guidewire API credentials',
      secretObjectValue: {
        username: cdk.SecretValue.unsafePlainText(config.guidewire.username),
        password: cdk.SecretValue.unsafePlainText(config.guidewire.password)
      }
    });

    // VPC Setup
    let vpc: ec2.IVpc;
    if (config.vpc.existing_vpc_id) {
      vpc = ec2.Vpc.fromLookup(this, 'ExistingVpc', {
        vpcId: config.vpc.existing_vpc_id
      });
    } else {
      vpc = new ec2.Vpc(this, 'InsuranceVpc', {
        maxAzs: 2,
        natGateways: 1,
        subnetConfiguration: [
          {
            cidrMask: 24,
            name: 'Public',
            subnetType: ec2.SubnetType.PUBLIC,
          },
          {
            cidrMask: 24,
            name: 'Private',
            subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS,
          }
        ]
      });
    }

    // Lambda execution role
    const lambdaRole = new iam.Role(this, 'LambdaExecutionRole', {
      assumedBy: new iam.ServicePrincipal('lambda.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSLambdaVPCAccessExecutionRole')
      ]
    });

    // Add Secrets Manager read permission
    guidewireSecret.grantRead(lambdaRole);

    // Add Bedrock permissions for claims_fulfillment Lambda - scoped to Claude 4.5 and Nova models
    lambdaRole.addToPolicy(new iam.PolicyStatement({
      actions: ['bedrock:InvokeModel'],
      resources: [
        `arn:aws:bedrock:${this.region}::foundation-model/us.anthropic.claude-sonnet-4-5-20250929-v1:0`,
        `arn:aws:bedrock:${this.region}::foundation-model/us.anthropic.claude-haiku-4-5-20251001-v1:0`,
        `arn:aws:bedrock:${this.region}::foundation-model/us.amazon.nova-micro-v1:0`
      ]
    }));

    // Security Group for Lambdas
    const lambdaSecurityGroup = new ec2.SecurityGroup(this, 'LambdaSecurityGroup', {
      vpc,
      description: 'Security group for Lambda functions',
      allowAllOutbound: true
    });

    // Lambda Layer (required)
    const layerPath = 'lambda/layer/requests.zip';
    if (!fs.existsSync(layerPath)) {
      throw new Error(`Lambda layer not found at ${layerPath}. Please add your layer ZIP file.`);
    }
    
    const sharedLayer = new lambda.LayerVersion(this, 'SharedLambdaLayer', {
      code: lambda.Code.fromAsset(layerPath),
      compatibleRuntimes: [lambda.Runtime.PYTHON_3_12],
      description: 'Shared dependencies for all Lambda functions'
    });

    // Lex Bot Role
    const lexBotRole = new iam.Role(this, 'LexBotRole', {
      assumedBy: new iam.ServicePrincipal('lexv2.amazonaws.com'),
      managedPolicies: [
        iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonLexFullAccess')
      ]
    });

    // Lex Bot - CDK uploads ZIP to S3 and imports automatically!
    const botAsset = new s3assets.Asset(this, 'LexBotAsset', {
      path: 'lex_bot/claim-bot-DRAFT-6OPNMSI9MO-LexJson.zip'
    });

    const lexBot = new lex.CfnBot(this, 'InsuranceLexBot', {
      name: 'InsuranceBot',
      roleArn: lexBotRole.roleArn,
      dataPrivacy: { 
        ChildDirected: false 
      },
      idleSessionTtlInSeconds: 300,
      autoBuildBotLocales: false,  // Don't auto-build - create version manually
      botFileS3Location: {
        s3Bucket: botAsset.s3BucketName,
        s3ObjectKey: botAsset.s3ObjectKey
      }
    });

    // Create bot version after import
    const lexBotVersion = new lex.CfnBotVersion(this, 'InsuranceLexBotVersion', {
      botId: lexBot.ref,
      botVersionLocaleSpecification: [{
        localeId: 'en_US',
        botVersionLocaleDetails: {
          sourceBotVersion: 'DRAFT'
        }
      }],
      description: 'Insurance Bot - Version 1'
    });

    // Add Lex permissions for elicit_slot Lambda - scoped to specific bot
    lambdaRole.addToPolicy(new iam.PolicyStatement({
      actions: ['lex:PutSession', 'lex:RecognizeText', 'lex:RecognizeUtterance'],
      resources: [
        `arn:aws:lex:${this.region}:${this.account}:bot-alias/${lexBot.ref}/*`
      ]
    }));

    // Lambda Functions (deploy after Lex bot)
    const policyLookupLambda = new lambda.Function(this, 'PolicyLookupLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'lambda_function.lambda_handler',
      code: lambda.Code.fromAsset('lambda/policy_lookup'),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      securityGroups: [lambdaSecurityGroup],
      role: lambdaRole,
      layers: [sharedLayer],
      environment: {
        PC_API_ROOT: config.guidewire.pc_api_root,
        CC_API_ROOT: config.guidewire.cc_api_root,
        GUIDEWIRE_SECRET_ARN: guidewireSecret.secretArn
      },
      timeout: cdk.Duration.seconds(30)
    });
    policyLookupLambda.node.addDependency(lexBot);

    const policyLookupScreenpopLambda = new lambda.Function(this, 'PolicyLookupScreenpopLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'lambda_function.lambda_handler',
      code: lambda.Code.fromAsset('lambda/policy_lookup_screenpop'),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      securityGroups: [lambdaSecurityGroup],
      role: lambdaRole,
      layers: [sharedLayer],
      environment: {
        PC_API_ROOT: config.guidewire.pc_api_root,
        CC_API_ROOT: config.guidewire.cc_api_root,
        GUIDEWIRE_SECRET_ARN: guidewireSecret.secretArn
      },
      timeout: cdk.Duration.seconds(30)
    });
    policyLookupScreenpopLambda.node.addDependency(lexBot);

    const claimsFulfillmentLambda = new lambda.Function(this, 'ClaimsFulfillmentLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'lambda_function.lambda_handler',
      code: lambda.Code.fromAsset('lambda/claims_fulfillment'),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      securityGroups: [lambdaSecurityGroup],
      role: lambdaRole,
      layers: [sharedLayer],
      environment: {
        PC_API_ROOT: config.guidewire.pc_api_root,
        CC_API_ROOT: config.guidewire.cc_api_root,
        GUIDEWIRE_SECRET_ARN: guidewireSecret.secretArn
      },
      timeout: cdk.Duration.seconds(30)
    });
    claimsFulfillmentLambda.node.addDependency(lexBot);

    // Lex Bot Alias with Lambda fulfillment (use proper version reference)
    const lexBotAlias = new lex.CfnBotAlias(this, 'InsuranceLexBotAlias', {
      botId: lexBot.ref,
      botAliasName: 'InsuranceAlias',
      botVersion: lexBotVersion.attrBotVersion,  // Use attrBotVersion for numeric version
      botAliasLocaleSettings: [{
        localeId: 'en_US',
        botAliasLocaleSetting: {
          enabled: true,
          codeHookSpecification: {
            lambdaCodeHook: {
              lambdaArn: claimsFulfillmentLambda.functionArn,
              codeHookInterfaceVersion: '1.0'
            }
          }
        }
      }]
    });

    // ElicitSlot Lambda - created after lexBotAlias since it needs BOT_ALIAS_ID
    const elicitSlotLambda = new lambda.Function(this, 'ElicitSlotLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      handler: 'lambda_function.lambda_handler',
      code: lambda.Code.fromAsset('lambda/elicit_slot'),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
      securityGroups: [lambdaSecurityGroup],
      role: lambdaRole,
      layers: [sharedLayer],
      environment: {
        BOT_ID: lexBot.ref,
        BOT_ALIAS_ID: lexBotAlias.attrBotAliasId
      },
      timeout: cdk.Duration.seconds(30)
    });
    elicitSlotLambda.node.addDependency(lexBot);

    // Connect Instance handling (new or existing)
    let connectInstance: connect.CfnInstance | undefined;
    let connectInstanceArn: string;
    let connectInstanceId: string;
    
    if (!config.connect.existing_instance_id) {
      // Create new Connect instance
      connectInstance = new connect.CfnInstance(this, 'ConnectInstance', {
        identityManagementType: 'CONNECT_MANAGED',
        instanceAlias: 'connect-guidewire-poc',
        attributes: {
          contactLens: true,
          inboundCalls: true,
          outboundCalls: true
        }
      });
      connectInstanceArn = connectInstance.attrArn;
      connectInstanceId = connectInstance.ref;
    } else {
      // Use existing Connect instance
      connectInstanceId = config.connect.existing_instance_id;
      connectInstanceArn = `arn:aws:connect:${this.region}:${this.account}:instance/${connectInstanceId}`;
    }

    // Connect Integration Association for Lex Bot
    const lexBotAssociation = new connect.CfnIntegrationAssociation(this, 'LexBotAssociation', {
      instanceId: connectInstanceArn,
      integrationArn: lexBotAlias.attrArn,
      integrationType: 'LEX_BOT'
    });

    // Lambda permissions for Connect (works for both new and existing instances)
    [policyLookupLambda, policyLookupScreenpopLambda, elicitSlotLambda].forEach((lambdaFunc, index) => {
      lambdaFunc.addPermission(`ConnectInvokePermission${index}`, {
        principal: new iam.ServicePrincipal('connect.amazonaws.com'),
        action: 'lambda:InvokeFunction',
        sourceArn: `${connectInstanceArn}/*`
      });
    });

    // Connect Integration Associations for Lambda Functions
    new connect.CfnIntegrationAssociation(this, 'PolicyLookupLambdaAssociation', {
      instanceId: connectInstanceArn,
      integrationArn: policyLookupLambda.functionArn,
      integrationType: 'LAMBDA_FUNCTION'
    });

    new connect.CfnIntegrationAssociation(this, 'PolicyLookupScreenpopLambdaAssociation', {
      instanceId: connectInstanceArn,
      integrationArn: policyLookupScreenpopLambda.functionArn,
      integrationType: 'LAMBDA_FUNCTION'
    });

    new connect.CfnIntegrationAssociation(this, 'ElicitSlotLambdaAssociation', {
      instanceId: connectInstanceArn,
      integrationArn: elicitSlotLambda.functionArn,
      integrationType: 'LAMBDA_FUNCTION'
    });

    // Lambda permission for Lex (claims_fulfillment)
    claimsFulfillmentLambda.addPermission('LexInvokePermission', {
      principal: new iam.ServicePrincipal('lexv2.amazonaws.com'),
      action: 'lambda:InvokeFunction'
    });

    // Create Wisdom Assistant for Connect
    const wisdomAssistant = new cdk.aws_wisdom.CfnAssistant(this, 'InsuranceWisdomAssistant', {
      name: 'InsuranceAssistant',
      type: 'AGENT',
      description: 'Wisdom Assistant for Insurance Connect'
    });

    // Note: Wisdom Assistant association must be done manually in Connect console
    // IntegrationType 'WISDOM_ASSISTANT' is not supported via CloudFormation

    // Create Connect Hours of Operation first
    const hoursOfOperation = new connect.CfnHoursOfOperation(this, 'InsuranceHoursOfOperation', {
      instanceArn: connectInstanceArn,
      name: 'InsuranceHours',
      timeZone: 'America/New_York',
      config: [{
        day: 'MONDAY',
        startTime: { hours: 9, minutes: 0 },
        endTime: { hours: 17, minutes: 0 }
      }, {
        day: 'TUESDAY', 
        startTime: { hours: 9, minutes: 0 },
        endTime: { hours: 17, minutes: 0 }
      }, {
        day: 'WEDNESDAY',
        startTime: { hours: 9, minutes: 0 },
        endTime: { hours: 17, minutes: 0 }
      }, {
        day: 'THURSDAY',
        startTime: { hours: 9, minutes: 0 },
        endTime: { hours: 17, minutes: 0 }
      }, {
        day: 'FRIDAY',
        startTime: { hours: 9, minutes: 0 },
        endTime: { hours: 17, minutes: 0 }
      }]
    });

    // Create Connect Queue
    const connectQueue = new connect.CfnQueue(this, 'InsuranceQueue', {
      instanceArn: connectInstanceArn,
      name: 'InsuranceQueue',
      description: 'Queue for Insurance claims processing',
      hoursOfOperationArn: hoursOfOperation.attrHoursOfOperationArn
    });

    // Create Connect View for screenpop
    const viewTemplate = JSON.parse(fs.readFileSync('views/screenpop_view.json', 'utf8'));
    const screenpopView = new connect.CfnView(this, 'ClaimScreenPopView', {
      instanceArn: connectInstanceArn,
      name: 'ClaimScreenPop',
      description: 'Screenpop view for insurance claims',
      template: viewTemplate,
      actions: ['com.amazonaws.connect.View']
    });

    // Contact flows - create for both new and existing instances
    const contactFlows = [
      'self_service_flow.json',
      'screenpop_view.json',  // Create this first
      'screenpop_no_view.json'  // This references screenpop_view
    ];

    let screenpopViewFlow: connect.CfnContactFlow | undefined;

    contactFlows.forEach((flowFile, index) => {
      // Validate flowFile to prevent path traversal
      if (!flowFile.match(/^[a-zA-Z0-9_-]+\.json$/)) {
        throw new Error(`Invalid flow file name: ${flowFile}`);
      }
      
      // Use basename to strip any path components - safe from path traversal
      const safeFileName = path.basename(flowFile);
      // nosemgrep: path-join-resolve-traversal
      const flowPath = path.join('contact_flows', safeFileName);
      
      // nosemgrep: detect-non-literal-fs-filename
      if (fs.existsSync(flowPath)) {
        // Read contact flow template
        // nosemgrep: detect-non-literal-fs-filename
        let flowContent = fs.readFileSync(flowPath, 'utf8');
        
        // Use CloudFormation substitution instead of string replacement
        const contactFlow = new connect.CfnContactFlow(this, `ContactFlow${flowFile.replace(/[^a-zA-Z0-9]/g, '')}`, {
          instanceArn: connectInstanceArn,
          name: flowFile.replace('.json', ''),
          type: 'CONTACT_FLOW',
          content: cdk.Fn.sub(flowContent, {
            'PolicyLookupLambdaArn': policyLookupLambda.functionArn,
            'PolicyLookupScreenpopLambdaArn': policyLookupScreenpopLambda.functionArn,
            'ElicitSlotLambdaArn': elicitSlotLambda.functionArn,
            'LexBotAliasArn': lexBotAlias.attrArn,
            'WisdomAssistantArn': wisdomAssistant.attrAssistantArn,
            'BasicQueueArn': connectQueue.attrQueueArn,
            'ScreenpopViewArn': screenpopView.attrViewArn,
            'ScreenpopContactFlowArn': screenpopViewFlow?.attrContactFlowArn || 'PLACEHOLDER_SCREENPOP_FLOW_ARN'
          })
        });

        // Store reference to screenpop_view flow
        if (flowFile === 'screenpop_view.json') {
          screenpopViewFlow = contactFlow;
        }
      }
    });

    // Comprehensive Outputs
    new cdk.CfnOutput(this, 'VpcId', {
      value: vpc.vpcId,
      description: 'VPC ID'
    });

    new cdk.CfnOutput(this, 'ConnectInstanceId', {
      value: connectInstanceId,
      description: 'Connect Instance ID'
    });

    new cdk.CfnOutput(this, 'ConnectInstanceArn', {
      value: connectInstanceArn,
      description: 'Connect Instance ARN'
    });

    new cdk.CfnOutput(this, 'PolicyLookupLambdaArn', {
      value: policyLookupLambda.functionArn,
      description: 'Policy Lookup Lambda ARN'
    });

    new cdk.CfnOutput(this, 'ClaimsFulfillmentLambdaArn', {
      value: claimsFulfillmentLambda.functionArn,
      description: 'Claims Fulfillment Lambda ARN'
    });

    new cdk.CfnOutput(this, 'SharedLambdaLayerArn', {
      value: sharedLayer.layerVersionArn,
      description: 'Shared Lambda Layer ARN'
    });

    new cdk.CfnOutput(this, 'LexBotId', {
      value: lexBot.ref,
      description: 'Lex Bot ID'
    });

    new cdk.CfnOutput(this, 'LexBotArn', {
      value: lexBot.attrArn,
      description: 'Lex Bot ARN'
    });

    new cdk.CfnOutput(this, 'LexBotVersionId', {
      value: lexBotVersion.ref,
      description: 'Lex Bot Version ID'
    });

    new cdk.CfnOutput(this, 'LexBotAliasId', {
      value: lexBotAlias.ref,
      description: 'Lex Bot Alias ID'
    });

    new cdk.CfnOutput(this, 'LexBotAliasArn', {
      value: lexBotAlias.attrArn,
      description: 'Lex Bot Alias ARN'
    });

    new cdk.CfnOutput(this, 'LexBotRoleArn', {
      value: lexBotRole.roleArn,
      description: 'Lex Bot Role ARN'
    });

    new cdk.CfnOutput(this, 'ScreenpopViewArn', {
      value: screenpopView.attrViewArn,
      description: 'Screenpop View ARN'
    });

    // Only output Connect instance details if we created a new one
    if (connectInstance) {
      new cdk.CfnOutput(this, 'NewConnectInstanceId', {
        value: connectInstance.ref,
        description: 'Newly Created Connect Instance ID'
      });
    }
  }
}
