"""
API Key authentication middleware for AWS Athena MCP Server.

ASGI middleware that validates x-api-key header on HTTP requests.
"""

import hmac
from typing import Any, Callable

from starlette.responses import JSONResponse


class ApiKeyMiddleware:
    """ASGI middleware for API Key authentication.

    Validates the x-api-key header on all HTTP requests except /health.
    Uses hmac.compare_digest for timing-safe comparison.
    """

    def __init__(self, app: Any, api_key: str) -> None:
        self.app = app
        self.api_key = api_key

    async def __call__(self, scope: dict[str, Any], receive: Callable, send: Callable) -> None:
        if scope["type"] == "http" and scope.get("path") != "/health":
            key = next(
                (v.decode() for k, v in scope.get("headers", []) if k == b"x-api-key"), ""
            )
            if not hmac.compare_digest(key, self.api_key):
                response = JSONResponse({"error": "Unauthorized"}, status_code=401)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
