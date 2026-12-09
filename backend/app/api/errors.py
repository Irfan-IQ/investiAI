"""One error shape for the whole API, so the frontend can render failures uniformly."""

from __future__ import annotations

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.schemas.common import utc_now


class ErrorBody(BaseModel):
    code: str
    message: str
    detail: str | None = None


def error_response(status_code: int, code: str, message: str, detail: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": ErrorBody(code=code, message=message, detail=detail).model_dump(),
            "at": utc_now().isoformat(),
        },
    )


async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict):
        return error_response(
            exc.status_code,
            str(detail.get("code", "error")),
            str(detail.get("message", "Request failed")),
            detail.get("detail"),
        )
    return error_response(exc.status_code, "error", str(detail))


async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    # Never leak internals or secrets to the client; the server log keeps the trace.
    return error_response(
        500,
        "internal_error",
        "The server failed to complete this request.",
        type(exc).__name__,
    )


async def validation_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    return error_response(422, "invalid_request", "Request fields failed validation.")
