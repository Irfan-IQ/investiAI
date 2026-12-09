"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api import meta, portfolio, research
from app.api.errors import validation_exception_handler, http_exception_handler, unhandled_exception_handler
from app.config import get_settings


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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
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
