"""
This AWS CDK stack provisions all IntelliRetail infrastructure on AWS.
It creates: ECS Fargate, RDS PostgreSQL, S3, ALB with HTTPS, CloudWatch, Secrets Manager.
Deploy with: cdk deploy from the infra/aws_cdk/ directory.
"""

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
    Stack,
    aws_ec2 as ec2,
    aws_ecs as ecs,
    aws_ecs_patterns as ecs_patterns,
    aws_logs as logs,
    aws_rds as rds,
    aws_s3 as s3,
    aws_secretsmanager as secretsmanager,
)
from constructs import Construct


class IntelliRetailStack(Stack):
    """Main AWS CDK stack for all IntelliRetail cloud resources."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Create the VPC that all resources live in.
        vpc = self.create_vpc()

        # Create the S3 bucket for file uploads.
        uploads_bucket = self.create_s3_bucket()

        # Create Secrets Manager secret for API keys.
        api_secrets = self.create_api_secrets()

        # Create the RDS PostgreSQL database.
        database = self.create_rds_database(vpc)

        # Create the ECS cluster and Fargate service with load balancer.
        self.create_ecs_service(vpc, database, uploads_bucket, api_secrets)

    # Create a VPC with public and private subnets.
    def create_vpc(self) -> ec2.Vpc:
        """Create a VPC with 2 AZs for high availability."""
        return ec2.Vpc(
            self,
            "IntelliRetailVpc",
            max_azs=2,
            nat_gateways=1,
        )

    # Create the S3 bucket for receipt and product photo uploads.
    def create_s3_bucket(self) -> s3.Bucket:
        """Create an encrypted, versioned S3 bucket for file uploads."""
        return s3.Bucket(
            self,
            "UploadsBucket",
            bucket_name="intelliretail-uploads",
            encryption=s3.BucketEncryption.S3_MANAGED,
            versioned=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            removal_policy=RemovalPolicy.RETAIN,
        )

    # Create a Secrets Manager secret for OpenAI and other API keys.
    def create_api_secrets(self) -> secretsmanager.Secret:
        """Create a Secrets Manager secret to store all API keys securely."""
        return secretsmanager.Secret(
            self,
            "ApiSecrets",
            secret_name="intelliretail/api-keys",
            description="API keys for IntelliRetail (OpenAI, SerpAPI, etc.)",
        )

    # Create the RDS PostgreSQL database with pgvector support.
    def create_rds_database(self, vpc: ec2.Vpc) -> rds.DatabaseInstance:
        """Create an RDS PostgreSQL t3.micro instance for the application database."""
        return rds.DatabaseInstance(
            self,
            "IntelliRetailDb",
            engine=rds.DatabaseInstanceEngine.postgres(
                version=rds.PostgresEngineVersion.VER_16
            ),
            instance_type=ec2.InstanceType.of(
                ec2.InstanceClass.T3, ec2.InstanceSize.MICRO
            ),
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            database_name="intelliretail",
            credentials=rds.Credentials.from_generated_secret("postgres"),
            multi_az=False,
            allocated_storage=20,
            max_allocated_storage=100,
            deletion_protection=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

    # Create the ECS Fargate service behind an Application Load Balancer.
    def create_ecs_service(
        self,
        vpc: ec2.Vpc,
        database: rds.DatabaseInstance,
        uploads_bucket: s3.Bucket,
        api_secrets: secretsmanager.Secret,
    ) -> None:
        """Create ECS Fargate task and ALB-fronted service with CloudWatch logging."""
        # CloudWatch log group with 30-day retention.
        log_group = logs.LogGroup(
            self,
            "ApiLogs",
            log_group_name="/intelliretail/api",
            retention=logs.RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # ECS cluster.
        cluster = ecs.Cluster(self, "IntelliRetailCluster", vpc=vpc)

        # Fargate task definition with 1 vCPU and 2 GB memory.
        task_definition = ecs.FargateTaskDefinition(
            self,
            "ApiTaskDef",
            cpu=1024,
            memory_limit_mib=2048,
        )

        # Add the API container to the task.
        task_definition.add_container(
            "ApiContainer",
            image=ecs.ContainerImage.from_asset("../", file="infra/Dockerfile"),
            port_mappings=[ecs.PortMapping(container_port=8000)],
            logging=ecs.LogDrivers.aws_logs(
                stream_prefix="intelliretail",
                log_group=log_group,
            ),
            environment={
                "S3_BUCKET_NAME": uploads_bucket.bucket_name,
                "AWS_REGION": self.region,
            },
            secrets={
                "OPENAI_API_KEY": ecs.Secret.from_secrets_manager(api_secrets, "openai_api_key"),
            },
        )

        # Grant the task read/write access to the S3 bucket.
        uploads_bucket.grant_read_write(task_definition.task_role)

        # Create the Fargate service with an ALB.
        ecs_patterns.ApplicationLoadBalancedFargateService(
            self,
            "IntelliRetailService",
            cluster=cluster,
            task_definition=task_definition,
            desired_count=1,
            public_load_balancer=True,
            listener_port=443,
        )


# Entry point: synthesize the CDK app when this file is run.
app = cdk.App()
IntelliRetailStack(app, "IntelliRetailStack", env=cdk.Environment(region="ap-south-1"))
app.synth()
