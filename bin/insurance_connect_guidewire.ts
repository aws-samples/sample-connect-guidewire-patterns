#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { AwsSolutionsChecks, NagSuppressions } from 'cdk-nag';
import { InsuranceConnectGuidewireStack } from '../lib/insurance_connect_guidewire-stack';

const app = new cdk.App();

const stack = new InsuranceConnectGuidewireStack(app, 'InsuranceConnectGuidewireStack', {
  /* If you don't specify 'env', this stack will be environment-agnostic.
   * Account/Region-dependent features and context lookups will not work,
   * but a single synthesized template can be deployed anywhere. */

  /* Uncomment the next line to specialize this stack for the AWS Account
   * and Region that are implied by the current CLI configuration. */
  // env: { account: process.env.CDK_DEFAULT_ACCOUNT, region: process.env.CDK_DEFAULT_REGION },

  /* Uncomment the next line if you know exactly what Account and Region you
   * want to deploy the stack to. */
  // env: { account: '123456789012', region: 'us-east-1' },

  /* For more information, see https://docs.aws.amazon.com/cdk/latest/guide/environments.html */
});

// Suppress cdk-nag warnings that are acceptable for this use case
NagSuppressions.addStackSuppressions(stack, [
  { id: 'AwsSolutions-SMG4', reason: 'Secrets rotation not required for demo/dev environments' },
  { id: 'AwsSolutions-VPC7', reason: 'VPC Flow Logs not required for demo purposes' },
  { id: 'AwsSolutions-IAM4', reason: 'AWS managed policies acceptable for Lambda VPC access and Lex bot', appliesTo: ['Policy::arn:<AWS::Partition>:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole', 'Policy::arn:<AWS::Partition>:iam::aws:policy/AmazonLexFullAccess'] },
  { id: 'AwsSolutions-IAM5', reason: 'Wildcard required for Lex bot aliases - Lambda needs access to all aliases of the specific bot', appliesTo: ['Resource::arn:aws:lex:<AWS::Region>:<AWS::AccountId>:bot-alias/<InsuranceLexBot>/*'] },
  { id: 'AwsSolutions-L1', reason: 'Python 3.12 is current stable runtime for Lambda' }
]);

// Add cdk-nag security checks after suppressions
cdk.Aspects.of(app).add(new AwsSolutionsChecks({ verbose: true }));