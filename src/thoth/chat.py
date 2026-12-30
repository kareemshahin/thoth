"""The OpenAI-compatible API: GET /v1/models and POST /v1/chat/completions."""

import json
import logging
import time
from collections.abc import Callable
from functools import partial
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from thoth.errors import APIError, from_gateway
from thoth.streaming import ChatStream, cancel_on_disconnect, first_chunk, log_timing

# The one model callers see. Phase 3 makes the name configurable, so each team can pick its own.
MODEL_ID = "thoth"

# Optional fields passed on to the gateway. It's a list because LiteLLM also takes its own controls
# in the request body (fallbacks, num_retries, ...), and callers shouldn't get to set those.
FORWARDED = {
    "temperature",
    "top_p",
    "max_tokens",
    "max_completion_tokens",
    "stop",
    "seed",
    "frequency_penalty",
    "presence_penalty",
    "response_format",
    "tools",
    "tool_choice",
    "parallel_tool_calls",
    "reasoning_effort",
}

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1")


class ChatRequest(BaseModel):
    """Only the fields thoth reads. Extras are kept so FORWARDED ones can go to the gateway."""

    model_config = ConfigDict(extra="allow")

    model: str
    messages: list[dict[str, Any]] = Field(min_length=1)
    stream: bool | None = False
    stream_options: dict[str, Any] | None = None

    @model_validator(mode="before")
    @classmethod
    def can_be_sent_on(cls, data: Any) -> Any:
        """Reject what Python's JSON parser accepts but can't write back: NaN, half an emoji."""
        try:
            json.dumps(data, allow_nan=False, ensure_ascii=False).encode()
        except ValueError:
            message = "The request contains an invalid number or invalid Unicode text."
            raise PydanticCustomError("not_json", message) from None
        return data


@router.get("/models")
async def list_models() -> dict[str, Any]:
    model = {"id": MODEL_ID, "object": "model", "created": 0, "owned_by": "thoth"}
    return {"object": "list", "data": [model]}


@router.post("/chat/completions", response_model=None)
async def chat_completions(body: ChatRequest, request: Request) -> dict[str, Any] | ChatStream:
    if body.model != MODEL_ID:
        raise APIError(
            404,
            f"The model '{body.model}' does not exist.",
            param="model",
            code="model_not_found",
        )

    extra = body.model_extra or {}
    if ignored := sorted(extra.keys() - FORWARDED):
        logger.debug("Ignoring unsupported fields: %s", ignored)

    state = request.app.state
    create = partial(
        state.gateway.chat.completions.create,
        model=state.settings.chat_model,
        messages=body.messages,
        extra_body={name: value for name, value in extra.items() if name in FORWARDED},
    )
    reply = _stream(create, body) if body.stream else _complete(create)
    try:
        return await cancel_on_disconnect(request, reply)
    except ValueError as exc:  # the gateway's reply wasn't a chat completion
        raise from_gateway(exc) from exc


async def _complete(create: Callable[..., Any]) -> dict[str, Any]:
    started = time.perf_counter()
    completion = await create()
    # The client doesn't validate replies, so this could be a string or an empty object.
    if not getattr(completion, "choices", None):
        raise ValueError("not a chat completion")
    log_timing("done", started, completion.usage.completion_tokens if completion.usage else None)
    # Report the model the caller asked for, not the gateway alias behind it.
    return completion.model_dump(mode="json", exclude_unset=True) | {"model": MODEL_ID}


async def _stream(create: Callable[..., Any], body: ChatRequest) -> ChatStream:
    started = time.perf_counter()
    # Always ask for usage: the timing log needs the token count.
    stream = await create(stream=True, stream_options={"include_usage": True})
    return ChatStream(
        stream,
        await first_chunk(stream),
        model=MODEL_ID,
        include_usage=bool((body.stream_options or {}).get("include_usage")),
        started=started,
    )
