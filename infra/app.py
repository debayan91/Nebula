#!/usr/bin/env python3
import os
import aws_cdk as cdk
from nebula_stack import NebulaStack

app = cdk.App()

NebulaStack(app, "NebulaStack",
    env=cdk.Environment(
        account=os.environ["CDK_DEFAULT_ACCOUNT"],
        region=os.environ.get("CDK_DEFAULT_REGION", "ap-south-2")
    ),
    description="Nebula Spark — AWS Primary Infrastructure"
)

app.synth()