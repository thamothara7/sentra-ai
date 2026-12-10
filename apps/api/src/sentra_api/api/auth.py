"""Optional shared-token protection for API routes."""

import hmac

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class ApiTokenMiddleware:
    """Require a configured bearer token on API paths, leaving host health checks public."""

    def __init__(self, app: ASGIApp, expected_token: str) -> None:
        self.app = app
        self.expected_token = expected_token

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "").upper()
        if not path.startswith("/api/") or method == "OPTIONS":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        authorization = request.headers.get("authorization", "")
        scheme, separator, supplied_token = authorization.partition(" ")
        valid = (
            separator == " "
            and scheme.lower() == "bearer"
            and hmac.compare_digest(
                supplied_token.encode("utf-8"), self.expected_token.encode("utf-8")
            )
        )
        if valid:
            await self.app(scope, receive, send)
            return

        response = JSONResponse(
            status_code=401,
            content={
                "error_code": "authentication_required",
                "message": "A valid bearer token is required.",
                "details": {},
            },
            headers={
                "WWW-Authenticate": "Bearer",
                "Cache-Control": "no-store",
            },
        )
        await response(scope, receive, send)
