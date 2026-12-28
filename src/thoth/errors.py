"""Errors in the shape OpenAI clients expect: {"error": {message, type, param, code}}."""

import logging

import openai
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

# Gateway errors the caller can act on. Anything else (a bad gateway key, a missing alias,
# a 5xx) is thoth's problem, so the caller gets a 502 and the details go to the log.
CALLER_ERRORS = {400, 413, 422, 429}


class APIError(Exception):
    def __init__(
        self, status: int, message: str, *, param: str | None = None, code: str | None = None
    ):
        super().__init__(message)
        self.status, self.message, self.param, self.code = status, message, param, code


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(APIError)
    async def api_error(_: Request, exc: APIError) -> JSONResponse:
        return _response(exc)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        param = ".".join(str(part) for part in first["loc"] if part != "body") or None
        message = f"{param}: {first['msg']}" if param else first["msg"]
        return _response(APIError(400, message, param=param))

    @app.exception_handler(openai.APIError)
    async def gateway_error(_: Request, exc: openai.APIError) -> JSONResponse:
        logger.warning("Gateway request failed: %s: %s", type(exc).__name__, exc)
        # APITimeoutError is a kind of APIConnectionError, so it has to come first.
        if isinstance(exc, openai.APITimeoutError):
            return _response(APIError(504, "The model took too long to respond."))
        if isinstance(exc, openai.APIConnectionError):
            return _response(APIError(502, "Could not reach the model gateway."))
        if isinstance(exc, openai.APIStatusError) and exc.status_code in CALLER_ERRORS:
            return _response(APIError(exc.status_code, exc.message))
        return _response(APIError(502, "The model gateway returned an error."))


def _response(exc: APIError) -> JSONResponse:
    if exc.status == 429:
        kind = "rate_limit_error"
    else:
        kind = "invalid_request_error" if exc.status < 500 else "api_error"
    return JSONResponse(
        {"error": {"message": exc.message, "type": kind, "param": exc.param, "code": exc.code}},
        status_code=exc.status,
    )
