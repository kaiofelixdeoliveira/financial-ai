from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

_EXEMPT_PATHS = frozenset({"/health/live", "/health/ready"})

_UNAUTHORIZED = {
    "error": {
        "code": "UNAUTHORIZED",
        "message": "Invalid or missing API key",
        "trace_id": "",
    }
}


class ApiKeyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in _EXEMPT_PATHS:
            return await call_next(request)

        api_key = request.headers.get("X-API-Key")
        expected = request.app.state.api_key

        if not api_key or api_key != expected:
            return JSONResponse(status_code=401, content=_UNAUTHORIZED)

        return await call_next(request)
