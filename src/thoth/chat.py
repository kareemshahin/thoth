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
from starlette.datastructures import State

from thoth.answers import Footer, add_sources, no_footer
from thoth.errors import APIError, from_gateway
from thoth.streaming import ChatStream, cancel_on_disconnect, first_chunk, log_timing

# The one model callers ask for. It's the same for every team, so clients don't depend on the
# bot's name, which is only for display.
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
async def list_models(request: Request) -> dict[str, Any]:
    model = {"id": MODEL_ID, "object": "model", "created": 0, "owned_by": "thoth"}
    # Not in OpenAI's protocol, but Open WebUI shows it instead of the id.
    model["name"] = request.app.state.settings.bot_name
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

    try:
        return await cancel_on_disconnect(request, _answer(body, request.app.state))
    except ValueError as exc:  # the gateway's reply wasn't a chat completion
        raise from_gateway(exc) from exc


async def _answer(body: ChatRequest, state: State) -> dict[str, Any] | ChatStream:
    started = time.perf_counter()
    messages, footer = await add_sources(
        body.messages, state.retriever, state.settings, state.instructions
    )
    options = {name: value for name, value in body.model_extra.items() if name in FORWARDED}
    create = partial(
        state.gateway.chat.completions.create,
        model=state.settings.chat_model,
        messages=messages,
        extra_body=options,
    )
    if options.get("response_format") not in (None, {"type": "text"}):
        # The caller wants JSON, which a list of sources would break.
        footer = no_footer
    if body.stream:
        return await _stream(create, body, footer, started)
    return await _complete(create, footer, started)


async def _complete(create: Callable[..., Any], footer: Footer, started: float) -> dict[str, Any]:
    completion = await create()
    # The client doesn't validate replies, so this could be a string or an empty object.
    if not getattr(completion, "choices", None):
        raise ValueError("not a chat completion")
    message = getattr(completion.choices[0], "message", None)
    if isinstance(text := getattr(message, "content", None), str):
        message.content = text + footer(text)
    log_timing("done", started, completion.usage.completion_tokens if completion.usage else None)
    # Report the model the caller asked for, not the gateway alias behind it.
    return completion.model_dump(mode="json", exclude_unset=True) | {"model": MODEL_ID}


async def _stream(
    create: Callable[..., Any], body: ChatRequest, footer: Footer, started: float
) -> ChatStream:
    # Always ask for usage: the timing log needs the token count.
    stream = await create(stream=True, stream_options={"include_usage": True})
    return ChatStream(
        stream,
        await first_chunk(stream),
        model=MODEL_ID,
        footer=footer,
        include_usage=bool((body.stream_options or {}).get("include_usage")),
        started=started,
    )
