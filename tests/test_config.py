"""
Tests for configuration module.
"""

import os
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from athena_mcp.config import Config


class TestConfig:
    """Test configuration loading and validation."""

    def test_from_env_success(self):
        """Test successful configuration loading from environment."""
        env_vars = {
            "ATHENA_WORKGROUP": "test-workgroup",
            "AWS_REGION": "us-west-2",
            "ATHENA_TIMEOUT_SECONDS": "120",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

            assert config.athena_workgroup == "test-workgroup"
            assert config.aws_region == "us-west-2"
            assert config.timeout_seconds == 120

    def test_from_env_defaults(self):
        """Test configuration with default values."""
        env_vars = {"ATHENA_WORKGROUP": "primary"}

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

            assert config.athena_workgroup == "primary"
            assert config.aws_region == "us-east-1"
            assert config.timeout_seconds == 60

    def test_missing_workgroup(self):
        """Test error when workgroup is missing."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(
                ValueError, match="ATHENA_WORKGROUP environment variable is required"
            ):
                Config.from_env()

    def test_invalid_timeout(self):
        """Test error when timeout is invalid."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "ATHENA_TIMEOUT_SECONDS": "invalid",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValueError, match="must be a positive integer"):
                Config.from_env()

    def test_zero_timeout(self):
        """Test error when timeout is zero."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "ATHENA_TIMEOUT_SECONDS": "0",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValueError, match="Timeout must be at least 1 second"):
                Config.from_env()

    def test_str_representation(self):
        """Test string representation doesn't expose sensitive data."""
        env_vars = {"ATHENA_WORKGROUP": "primary"}

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()
            config_str = str(config)

            assert "primary" in config_str
            assert "us-east-1" in config_str

    def test_transport_defaults(self):
        """Test transport defaults to stdio."""
        env_vars = {"ATHENA_WORKGROUP": "primary"}

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

            assert config.transport == "stdio"
            assert config.host == "0.0.0.0"
            assert config.port == 8000
            assert config.api_key is None

    def test_transport_http(self):
        """Test HTTP transport configuration."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "MCP_TRANSPORT": "http",
            "MCP_HOST": "127.0.0.1",
            "MCP_PORT": "9000",
            "MCP_API_KEY": "test-secret-key",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

            assert config.transport == "http"
            assert config.host == "127.0.0.1"
            assert config.port == 9000
            assert config.api_key == "test-secret-key"

    def test_transport_invalid(self):
        """Test error on invalid transport value."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "MCP_TRANSPORT": "websocket",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValueError, match="MCP_TRANSPORT must be 'stdio' or 'http'"):
                Config.from_env()

    def test_transport_invalid_port(self):
        """Test error on invalid port."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "MCP_PORT": "invalid",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValueError, match="MCP_PORT must be a valid port number"):
                Config.from_env()

    def test_http_timeout_cap(self):
        """Test that HTTP mode caps timeout at 25 seconds."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "MCP_TRANSPORT": "http",
            "ATHENA_TIMEOUT_SECONDS": "60",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

            assert config.timeout_seconds == 25

    def test_http_timeout_no_cap_when_low(self):
        """Test that HTTP mode doesn't change timeout if already <= 25s."""
        env_vars = {
            "ATHENA_WORKGROUP": "primary",
            "MCP_TRANSPORT": "http",
            "ATHENA_TIMEOUT_SECONDS": "10",
        }

        with patch.dict(os.environ, env_vars, clear=True):
            config = Config.from_env()

            assert config.timeout_seconds == 10
