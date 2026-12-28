"""Errors in the shape OpenAI clients expect: {"error": {message, type, param, code}}."""

import logging

import openai
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

# Gateway errors the caller can act on. Anything else is thoth's problem, so the caller gets a 5xx.
CALLER_ERRORS = {400, 413, 422}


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
        if first["type"] == "json_invalid":  # its loc is a byte offset, not a field
            return _response(APIError(400, "The request body is not valid JSON."))
        param = ".".join(str(part) for part in first["loc"] if part != "body") or None
        message = f"{param}: {first['msg']}" if param else first["msg"]
        return _response(APIError(400, message, param=param))

    @app.exception_handler(openai.APIError)
    async def gateway_error(_: Request, exc: openai.APIError) -> JSONResponse:
        # Gateway messages name aliases and backends, so they go to the log, not the caller.
        logger.warning("Gateway request failed: %s: %s", type(exc).__name__, exc)
        status = getattr(exc, "status_code", None)
        # APITimeoutError is a kind of APIConnectionError, so it has to come first.
        if isinstance(exc, openai.APITimeoutError) or status in {408, 504}:
            return _response(APIError(504, "The model took too long to respond."))
        if isinstance(exc, openai.APIConnectionError):
            return _response(APIError(502, "Could not reach the model gateway."))
        if status == 429:  # thoth's limits or an unhealthy backend, not this caller's usage
            return _response(APIError(503, "The model is temporarily unavailable. Try again soon."))
        # LiteLLM answers an unknown alias with a 400 that only its message identifies. thoth picks
        # the alias, so that one is thoth's fault.
        if status in CALLER_ERRORS and "Invalid model name" not in exc.message:
            # LiteLLM often repeats the status as the code, which tells the caller nothing.
            code = None if str(exc.code).isdigit() else exc.code
            message = "The model rejected the request" + (f" ({code})." if code else ".")
            return _response(APIError(status, message, param=exc.param, code=code))
        return _response(APIError(502, "The model gateway returned an error."))

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        return _response(APIError(500, "Internal server error."))  # Starlette logs the traceback


def _response(exc: APIError) -> JSONResponse:
    kind = "invalid_request_error" if exc.status < 500 else "api_error"
    return JSONResponse(
        {"error": {"message": exc.message, "type": kind, "param": exc.param, "code": exc.code}},
        status_code=exc.status,
    )
