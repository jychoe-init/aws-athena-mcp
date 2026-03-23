"""
Configuration management for AWS Athena MCP Server.

Handles environment variables with sensible defaults and clear validation.
"""

import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class Config:
    """Configuration for AWS Athena MCP Server."""

    # Athena settings (s3_output_location or athena_workgroup required)
    s3_output_location: Optional[str] = None
    aws_region: str = "us-east-1"

    # Optional settings
    athena_workgroup: Optional[str] = None
    timeout_seconds: int = 60

    # HTTP transport settings
    transport: str = "stdio"
    host: str = "0.0.0.0"
    port: int = 8000
    api_key: Optional[str] = None

    @classmethod
    def from_env(cls) -> "Config":
        """Create configuration from environment variables."""

        # S3 output location (optional if workgroup has output configured)
        s3_output_location = os.getenv("ATHENA_S3_OUTPUT_LOCATION")
        if s3_output_location and not s3_output_location.startswith("s3://"):
            raise ValueError(
                f"ATHENA_S3_OUTPUT_LOCATION must be a valid S3 path starting with 's3://'. "
                f"Got: {s3_output_location}"
            )

        # Optional environment variables with defaults
        aws_region = os.getenv("AWS_REGION", "us-east-1")
        athena_workgroup = os.getenv("ATHENA_WORKGROUP")

        # At least one of s3_output_location or athena_workgroup is required
        if not s3_output_location and not athena_workgroup:
            raise ValueError(
                "Either ATHENA_S3_OUTPUT_LOCATION or ATHENA_WORKGROUP must be set. "
                "Example: export ATHENA_S3_OUTPUT_LOCATION=s3://my-bucket/results/ "
                "or export ATHENA_WORKGROUP=primary"
            )

        # Parse timeout with validation
        timeout_str = os.getenv("ATHENA_TIMEOUT_SECONDS", "60")
        try:
            timeout_seconds = int(timeout_str)
            if timeout_seconds < 1:
                raise ValueError("Timeout must be at least 1 second")
        except ValueError as e:
            if "Timeout must be at least 1 second" in str(e):
                raise e
            raise ValueError(
                f"ATHENA_TIMEOUT_SECONDS must be a positive integer. Got: {timeout_str}"
            ) from e

        # Transport settings
        transport = os.getenv("MCP_TRANSPORT", "stdio")
        if transport not in ("stdio", "http"):
            raise ValueError(
                f"MCP_TRANSPORT must be 'stdio' or 'http'. Got: {transport}"
            )

        host = os.getenv("MCP_HOST", "0.0.0.0")

        port_str = os.getenv("MCP_PORT", "8000")
        try:
            port = int(port_str)
            if port < 1 or port > 65535:
                raise ValueError("Port must be between 1 and 65535")
        except ValueError as e:
            if "Port must be between" in str(e):
                raise e
            raise ValueError(f"MCP_PORT must be a valid port number. Got: {port_str}") from e

        api_key = os.getenv("MCP_API_KEY")

        # Cap timeout for HTTP mode (API Gateway has 30s integration timeout)
        if transport == "http":
            timeout_seconds = min(timeout_seconds, 25)

        return cls(
            s3_output_location=s3_output_location,
            aws_region=aws_region,
            athena_workgroup=athena_workgroup,
            timeout_seconds=timeout_seconds,
            transport=transport,
            host=host,
            port=port,
            api_key=api_key,
        )

    def validate_aws_credentials(self) -> None:
        """Validate that AWS credentials are available."""
        import boto3
        from botocore.exceptions import ClientError, NoCredentialsError

        try:
            # Test credentials by creating a session and making a simple call
            session = boto3.Session(region_name=self.aws_region)
            client = session.client("athena")
            client.list_work_groups(MaxResults=1)
        except NoCredentialsError:
            raise ValueError(
                "AWS credentials not found. Please configure AWS credentials using one of:\n"
                "1. AWS CLI: aws configure\n"
                "2. Environment variables: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY\n"
                "3. IAM roles (for EC2/Lambda)\n"
                "4. AWS profiles: export AWS_PROFILE=your-profile"
            )
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "Unknown")
            raise ValueError(
                f"AWS credentials are invalid or insufficient permissions: {error_code}"
            )

    def __str__(self) -> str:
        """String representation for logging (without sensitive data)."""
        return (
            f"Config(s3_output_location={self.s3_output_location}, "
            f"aws_region={self.aws_region}, "
            f"athena_workgroup={self.athena_workgroup}, "
            f"timeout_seconds={self.timeout_seconds}, "
            f"transport={self.transport}, "
            f"host={self.host}, port={self.port})"
        )
