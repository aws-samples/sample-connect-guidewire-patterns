from aws_cdk import (
    Stack,
    Duration,
    aws_lambda as _lambda,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_secretsmanager as secretsmanager,
    aws_bedrockagentcore as bedrockagentcore,
    CfnOutput
)
from constructs import Construct
import json

class GuidewireMcpStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        # Extract custom props
        vpc_id = kwargs.pop('vpc_id', None)
        subnet_ids = kwargs.pop('subnet_ids', [])
        pc_api_root = kwargs.pop('pc_api_root')
        cc_api_root = kwargs.pop('cc_api_root')
        connect_instance = kwargs.pop('connect_instance')
        
        super().__init__(scope, construct_id, **kwargs)
        
        # Secrets Manager for Guidewire credentials
        guidewire_secret = secretsmanager.Secret(
            self, "GuidewireCredentials",
            description="Guidewire PolicyCenter and ClaimCenter credentials"
        )
        
        # VPC Configuration
        if vpc_id:
            self.vpc = ec2.Vpc.from_vpc_attributes(
                self, "ExistingVpc", 
                vpc_id=vpc_id,
                availability_zones=["us-east-1a", "us-east-1b", "us-east-1c"]
            )
            
            if subnet_ids:
                subnets = [ec2.Subnet.from_subnet_id(self, f"Subnet{i}", subnet_id) 
                          for i, subnet_id in enumerate(subnet_ids)]
                vpc_subnets = ec2.SubnetSelection(subnets=subnets)
            else:
                vpc_subnets = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS)
                
        else:
            self.vpc = ec2.Vpc(
                self, "GuidewireVpc",
                max_azs=2,
                ip_addresses=ec2.IpAddresses.cidr("10.0.0.0/16"),
                subnet_configuration=[
                    ec2.SubnetConfiguration(
                        name="Public",
                        subnet_type=ec2.SubnetType.PUBLIC,
                        cidr_mask=24
                    ),
                    ec2.SubnetConfiguration(
                        name="Private",
                        subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                        cidr_mask=24
                    )
                ],
                nat_gateways=1,
                enable_dns_hostnames=True,
                enable_dns_support=True
            )
            
            vpc_subnets = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS)
        
        # Lambda execution role
        lambda_role = iam.Role(
            self, "GuidewireMcpLambdaRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole"),
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaVPCAccessExecutionRole")
            ],
            inline_policies={
                "SecretsManagerAccess": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=["secretsmanager:GetSecretValue"],
                            resources=[guidewire_secret.secret_arn]
                        )
                    ]
                )
            }
        )
        
        # Lambda layer for requests
        requests_layer = _lambda.LayerVersion(
            self, "RequestsLayer",
            code=_lambda.Code.from_asset("layers/requests-layer.zip"),
            compatible_runtimes=[_lambda.Runtime.PYTHON_3_12],
            description="Requests library"
        )
        
        # Common Lambda environment
        common_env = {
            "PC_API_ROOT": pc_api_root,
            "CC_API_ROOT": cc_api_root,
            "GUIDEWIRE_SECRET_ARN": guidewire_secret.secret_arn
        }
        
        # Customer Lambda
        self.customer_lambda = _lambda.Function(
            self, "CustomerLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="lambda_function.lambda_handler",
            code=_lambda.Code.from_asset("lambda-customer"),
            role=lambda_role,
            timeout=Duration.seconds(30),
            memory_size=512,
            vpc=self.vpc,
            vpc_subnets=vpc_subnets,
            layers=[requests_layer],
            environment=common_env
        )
        
        # Policy Lambda
        self.policy_lambda = _lambda.Function(
            self, "PolicyLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="lambda_function.lambda_handler",
            code=_lambda.Code.from_asset("lambda-policy"),
            role=lambda_role,
            timeout=Duration.seconds(30),
            memory_size=512,
            vpc=self.vpc,
            vpc_subnets=vpc_subnets,
            layers=[requests_layer],
            environment=common_env
        )
        
        # Claims Lambda
        self.claims_lambda = _lambda.Function(
            self, "ClaimsLambda",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="lambda_function.lambda_handler",
            code=_lambda.Code.from_asset("lambda-claims"),
            role=lambda_role,
            timeout=Duration.seconds(30),
            memory_size=512,
            vpc=self.vpc,
            vpc_subnets=vpc_subnets,
            layers=[requests_layer],
            environment=common_env
        )
        
        # AgentCore Gateway IAM role
        gateway_role = iam.Role(
            self, "AgentCoreGatewayRole",
            assumed_by=iam.ServicePrincipal("bedrock-agentcore.amazonaws.com"),
            inline_policies={
                "LambdaInvokePolicy": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            effect=iam.Effect.ALLOW,
                            actions=["lambda:InvokeFunction"],
                            resources=[
                                self.customer_lambda.function_arn,
                                self.policy_lambda.function_arn,
                                self.claims_lambda.function_arn
                            ]
                        )
                    ]
                )
            }
        )
        
        # AgentCore Gateway
        self.gateway = bedrockagentcore.CfnGateway(
            self, "GuidewireClaimsGateway",
            name="GuidewireClaimsGateway",
            description="MCP Gateway for Guidewire Claims Processing",
            authorizer_type="CUSTOM_JWT",
            protocol_type="MCP",
            role_arn=gateway_role.role_arn,
            authorizer_configuration=bedrockagentcore.CfnGateway.AuthorizerConfigurationProperty(
                custom_jwt_authorizer=bedrockagentcore.CfnGateway.CustomJWTAuthorizerConfigurationProperty(
                    discovery_url=f"https://{connect_instance}.my.connect.aws/.well-known/openid-configuration",
                    allowed_audience=[f"arn:aws:bedrock-agentcore:{self.region}:{self.account}:gateway/*"]
                )
            )
        )
        
        # Customer Target
        self.customer_target = bedrockagentcore.CfnGatewayTarget(
            self, "CustomerTarget",
            gateway_identifier=self.gateway.attr_gateway_identifier,
            name="CustomerTarget",
            credential_provider_configurations=[
                bedrockagentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                    credential_provider_type="GATEWAY_IAM_ROLE"
                )
            ],
            target_configuration=bedrockagentcore.CfnGatewayTarget.TargetConfigurationProperty(
                mcp=bedrockagentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                    lambda_=bedrockagentcore.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                        lambda_arn=self.customer_lambda.function_arn,
                        tool_schema=bedrockagentcore.CfnGatewayTarget.ToolSchemaProperty(
                            inline_payload=[
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="search_customers",
                                    description="Search customers by phone number",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "phone": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Phone number to search customers"
                                            )
                                        },
                                        required=["phone"]
                                    )
                                )
                            ]
                        )
                    )
                )
            )
        )
        
        # Policy Target
        self.policy_target = bedrockagentcore.CfnGatewayTarget(
            self, "PolicyTarget",
            gateway_identifier=self.gateway.attr_gateway_identifier,
            name="PolicyTarget",
            credential_provider_configurations=[
                bedrockagentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                    credential_provider_type="GATEWAY_IAM_ROLE"
                )
            ],
            target_configuration=bedrockagentcore.CfnGatewayTarget.TargetConfigurationProperty(
                mcp=bedrockagentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                    lambda_=bedrockagentcore.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                        lambda_arn=self.policy_lambda.function_arn,
                        tool_schema=bedrockagentcore.CfnGatewayTarget.ToolSchemaProperty(
                            inline_payload=[
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="search_policies",
                                    description="Search policies by phone number. If multiple policies found, use dob or insurance_type for disambiguation.",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "phone": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Phone number to search for in policy records"
                                            ),
                                            "dob": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Date of birth for policy disambiguation (optional)"
                                            ),
                                            "insurance_type": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Insurance type for policy disambiguation (optional)"
                                            )
                                        },
                                        required=["phone"]
                                    )
                                ),
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="get_policy_details",
                                    description="Get comprehensive policy information and details",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "policy_number": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Policy number to get details for"
                                            ),
                                            "policy_id": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Policy ID to get details for (optional)"
                                            )
                                        },
                                        required=["policy_number"]
                                    )
                                ),
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="get_policy_coverage",
                                    description="Get policy coverage information including coverage types and premium amounts",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "policy_number": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Policy number to get coverage for"
                                            )
                                        },
                                        required=["policy_number"]
                                    )
                                )
                            ]
                        )
                    )
                )
            )
        )
        
        # Claims Target
        self.claims_target = bedrockagentcore.CfnGatewayTarget(
            self, "ClaimsTarget",
            gateway_identifier=self.gateway.attr_gateway_identifier,
            name="ClaimsTarget",
            credential_provider_configurations=[
                bedrockagentcore.CfnGatewayTarget.CredentialProviderConfigurationProperty(
                    credential_provider_type="GATEWAY_IAM_ROLE"
                )
            ],
            target_configuration=bedrockagentcore.CfnGatewayTarget.TargetConfigurationProperty(
                mcp=bedrockagentcore.CfnGatewayTarget.McpTargetConfigurationProperty(
                    lambda_=bedrockagentcore.CfnGatewayTarget.McpLambdaTargetConfigurationProperty(
                        lambda_arn=self.claims_lambda.function_arn,
                        tool_schema=bedrockagentcore.CfnGatewayTarget.ToolSchemaProperty(
                            inline_payload=[
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="search_claims",
                                    description="Search for existing claims by claim number, policy number, or customer phone",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "claim_number": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Claim number to search for (optional)"
                                            ),
                                            "policy_number": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Policy number to find claims for (optional)"
                                            ),
                                            "phone": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Customer phone number to find claims for (optional)"
                                            )
                                        },
                                        required=[]
                                    )
                                ),
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="get_claim_status",
                                    description="Get current status and details for a specific claim",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "claim_number": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Claim number to get status for"
                                            )
                                        },
                                        required=["claim_number"]
                                    )
                                ),
                                bedrockagentcore.CfnGatewayTarget.ToolDefinitionProperty(
                                    name="create_claim",
                                    description="Create new insurance claim",
                                    input_schema=bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                        type="object",
                                        properties={
                                            "policy_number": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Policy number for the claim"
                                            ),
                                            "description": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Description of the claim incident"
                                            ),
                                            "loss_date": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Date of loss/incident (YYYY-MM-DD format)"
                                            ),
                                            "loss_cause": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Cause of loss - must be one of: fire, water, wind, hail, theft, vandalism, collision"
                                            ),
                                            "primary_insured_id": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Primary insured person ID"
                                            ),
                                            "primary_location": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="object",
                                                description="Primary location/address information for the claim"
                                            ),
                                            "fault_rating": bedrockagentcore.CfnGatewayTarget.SchemaDefinitionProperty(
                                                type="string",
                                                description="Fault rating (optional, default: nofault)"
                                            )
                                        },
                                        required=["policy_number", "description", "loss_date", "loss_cause", "primary_insured_id", "primary_location"]
                                    )
                                )
                            ]
                        )
                    )
                )
            )
        )
        
        # Dependencies
        self.customer_target.add_dependency(self.gateway)
        self.policy_target.add_dependency(self.gateway)
        self.claims_target.add_dependency(self.gateway)
        
        # Outputs
        CfnOutput(
            self, "CustomerLambdaArn",
            value=self.customer_lambda.function_arn,
            description="Customer Lambda ARN"
        )
        
        CfnOutput(
            self, "PolicyLambdaArn",
            value=self.policy_lambda.function_arn,
            description="Policy Lambda ARN"
        )
        
        CfnOutput(
            self, "ClaimsLambdaArn",
            value=self.claims_lambda.function_arn,
            description="Claims Lambda ARN"
        )
        
        CfnOutput(
            self, "GatewayArn",
            value=self.gateway.attr_gateway_arn,
            description="AgentCore Gateway ARN"
        )
        
        CfnOutput(
            self, "GatewayUrl",
            value=self.gateway.attr_gateway_url,
            description="AgentCore Gateway URL"
        )
        
        CfnOutput(
            self, "GuidewireSecretArn",
            value=guidewire_secret.secret_arn,
            description="Guidewire credentials secret ARN - populate manually"
        )
        
        CfnOutput(
            self, "CustomerTargetId",
            value=self.customer_target.attr_target_id,
            description="Customer Target ID"
        )
        
        CfnOutput(
            self, "PolicyTargetId",
            value=self.policy_target.attr_target_id,
            description="Policy Target ID"
        )
        
        CfnOutput(
            self, "ClaimsTargetId",
            value=self.claims_target.attr_target_id,
            description="Claims Target ID"
        )
        
        # NAT Gateway EIP output (only if we created the VPC)
        if not vpc_id:
            CfnOutput(
                self, "VpcId",
                value=self.vpc.vpc_id,
                description="VPC ID"
            )
            
            CfnOutput(
                self, "PublicSubnets",
                value=",".join([subnet.subnet_id for subnet in self.vpc.public_subnets]),
                description="Public Subnet IDs"
            )
            
            CfnOutput(
                self, "PrivateSubnets", 
                value=",".join([subnet.subnet_id for subnet in self.vpc.private_subnets]),
                description="Private Subnet IDs"
            )
