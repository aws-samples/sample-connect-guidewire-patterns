#!/usr/bin/env python3
import aws_cdk as cdk
import os
import json
from guidewire_mcp_stack import GuidewireMcpStack

app = cdk.App()

# Load config from parent directory
config_path = os.path.join(os.path.dirname(__file__), '..', 'config.json')
with open(config_path, 'r') as f:
    config = json.load(f)

# Get configuration values
guidewire_vpc_id = config['vpc'].get('existing_vpc_id')
guidewire_subnet_ids = config['vpc'].get('existing_subnet_ids', [])
guidewire_pc_api_root = config['guidewire']['pc_api_root']
guidewire_cc_api_root = config['guidewire']['cc_api_root']
connect_instance_alias = config['connect'].get('instance_alias')
aws_region = config['aws'].get('region', 'us-east-1')

# Environment with specified region
env = cdk.Environment(
    account=config['aws'].get('account') or os.environ.get('CDK_DEFAULT_ACCOUNT'),
    region=aws_region
)

GuidewireMcpStack(
    app, 
    "GuidewireMcpStack",
    vpc_id=guidewire_vpc_id,  # None = create new VPC
    subnet_ids=guidewire_subnet_ids,
    pc_api_root=guidewire_pc_api_root,
    cc_api_root=guidewire_cc_api_root,
    connect_instance=connect_instance_alias,
    env=env
)

app.synth()
