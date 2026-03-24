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

    # Required settings
    athena_workgroup: str = "primary"
    aws_region: str = "us-east-1"

    # Optional settings
    timeout_seconds: int = 60

    # HTTP transport settings
    transport: str = "stdio"
    host: str = "0.0.0.0"
    port: int = 8000
    api_key: Optional[str] = None

    @classmethod
    def from_env(cls) -> "Config":
        """Create configuration from environment variables."""

        athena_workgroup = os.getenv("ATHENA_WORKGROUP")
        if not athena_workgroup:
            raise ValueError(
                "ATHENA_WORKGROUP environment variable is required. "
                "Example: export ATHENA_WORKGROUP=primary"
            )

        aws_region = os.getenv("AWS_REGION", "us-east-1")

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
            athena_workgroup=athena_workgroup,
            aws_region=aws_region,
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
            f"Config(athena_workgroup={self.athena_workgroup}, "
            f"aws_region={self.aws_region}, "
            f"timeout_seconds={self.timeout_seconds}, "
            f"transport={self.transport}, "
            f"host={self.host}, port={self.port})"
        )
