"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api import meta, portfolio, research
from app.api.errors import error_response, validation_exception_handler, http_exception_handler, unhandled_exception_handler
from app.config import get_settings
from app.services.limits import ResearchLimits


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Evidence-driven Indian equity research desk. Educational research and "
            "paper trading only; not investment advice."
        ),
    )
    app.state.research_limits = ResearchLimits(
        per_minute=settings.api_rate_limit_per_minute,
        concurrent=settings.max_concurrent_research,
    )

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api/") and request.url.path != "/api/health":
            # Only the transport peer is used; untrusted forwarded headers cannot
            # evade the per-client bucket or impersonate another client.
            peer = request.client.host if request.client else "unknown"
            if not app.state.research_limits.allow_request(peer):
                return error_response(429, "rate_limited", "API request limit exceeded; retry later.")
        return await call_next(request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=(
            r"^https://[a-z0-9-]+\.onrender\.com$"
            if settings.app_environment == "production"
            else settings.cors_origin_regex
        ),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    app.include_router(meta.router, prefix="/api", tags=["meta"])
    app.include_router(research.router, prefix="/api", tags=["research"])
    app.include_router(portfolio.router, prefix="/api/portfolio", tags=["portfolio"])
    return app


app = create_app()
