"""
AWS Athena MCP Server.

Simple, clean MCP server for AWS Athena integration.
Supports both stdio and HTTP (Streamable HTTP) transports.
"""

import sys

from fastmcp import FastMCP

from .athena import AthenaClient
from .config import Config
from .tools import register_query_tools, register_schema_tools


def _log(msg: str) -> None:
    """Log to stderr to avoid corrupting stdio MCP protocol on stdout."""
    print(msg, file=sys.stderr)


def create_server(config: Config) -> FastMCP:
    """Create and configure the AWS Athena MCP server."""

    # Validate AWS credentials
    try:
        config.validate_aws_credentials()
        _log("AWS credentials validated")
    except ValueError as e:
        _log(f"AWS credentials error: {e}")
        sys.exit(1)

    mcp: FastMCP = FastMCP(name="aws-athena-mcp", version="1.0.0")
    athena_client = AthenaClient(config)

    register_query_tools(mcp, athena_client)
    register_schema_tools(mcp, athena_client)

    # Health check route for HTTP transport
    if config.transport == "http":
        from starlette.requests import Request
        from starlette.responses import JSONResponse

        @mcp.custom_route("/health", methods=["GET"])
        async def health_check(request: Request) -> JSONResponse:
            return JSONResponse({"status": "healthy"})

    _log("MCP server created with tools: run_query, get_status, get_result, list_tables, describe_table")

    return mcp


def main() -> None:
    """Main entry point for the server."""
    _log("Starting AWS Athena MCP Server...")

    try:
        config = Config.from_env()
    except ValueError as e:
        _log(f"Configuration error: {e}")
        sys.exit(1)

    _log(f"Configuration loaded: {config}")
    mcp = create_server(config)

    if config.transport == "http":
        import uvicorn
        from starlette.middleware import Middleware

        from .middleware import ApiKeyMiddleware

        asgi_middleware = []
        if config.api_key:
            asgi_middleware.append(Middleware(ApiKeyMiddleware, api_key=config.api_key))

        app = mcp.http_app(middleware=asgi_middleware)
        _log(f"Running MCP server with HTTP transport on {config.host}:{config.port}")
        uvicorn.run(app, host=config.host, port=config.port)
    else:
        _log("Running MCP server with stdio transport")
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
