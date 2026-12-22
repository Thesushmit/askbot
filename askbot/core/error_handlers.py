"""Map every exception to the single JSON error shape documented in the API."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from askbot.core.exceptions import AppError, RateLimitedError
from askbot.core.logging import log_event
from askbot.core.middleware import REQUEST_ID_HEADER

INVALID_INPUT_MESSAGE = "Please enter a message (up to 2,000 characters)."


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "req_unknown"))


def error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    retryable: bool,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = _request_id(request)
    body = {
        "error": {
            "code": code,
            "message": message,
            "retryable": retryable,
            "request_id": request_id,
        }
    }
    return JSONResponse(
        body, status_code=status_code, headers={REQUEST_ID_HEADER: request_id, **(headers or {})}
    )


async def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101 - narrowing for the type checker
    headers = {"Retry-After": str(exc.retry_after)} if isinstance(exc, RateLimitedError) else None
    log_event(
        logging.WARNING if exc.status_code < 500 else logging.ERROR,
        "app_error",
        code=exc.code,
        status=exc.status_code,
    )
    return error_response(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        retryable=exc.retryable,
        headers=headers,
    )


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    is_body = any(err.get("loc", ("",))[0] == "body" for err in exc.errors())
    return error_response(
        request,
        status_code=422,
        code="INVALID_INPUT",
        message=INVALID_INPUT_MESSAGE if is_body else "Invalid request.",
        retryable=False,
    )


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    try:
        phrase = HTTPStatus(exc.status_code).phrase
    except ValueError:
        phrase = "Error"
    code = phrase.upper().replace(" ", "_").replace("-", "_")
    return error_response(
        request,
        status_code=exc.status_code,
        code=code,
        message=phrase,
        retryable=False,
        headers=dict(exc.headers) if exc.headers else None,
    )


async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logging.getLogger("askbot").error(
        "unhandled_exception", exc_info=exc, extra={"fields": {"request_id": _request_id(request)}}
    )
    return error_response(
        request,
        status_code=500,
        code="INTERNAL_ERROR",
        message=AppError.message,
        retryable=True,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(Exception, _handle_unexpected)
