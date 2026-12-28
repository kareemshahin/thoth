"""The OpenAI-compatible API: GET /v1/models and POST /v1/chat/completions."""

import json
import logging
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from thoth.errors import APIError

# The one model callers see for now. Phase 3 replaces it with one model per team profile.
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


@router.post("/chat/completions")
async def chat_completions(body: ChatRequest, request: Request) -> dict[str, Any]:
    if body.model != MODEL_ID:
        raise APIError(
            404,
            f"The model '{body.model}' does not exist.",
            param="model",
            code="model_not_found",
        )
    if body.stream:
        raise APIError(400, "Streaming is not supported yet.", param="stream")

    extra = body.model_extra or {}
    if ignored := sorted(extra.keys() - FORWARDED):
        logger.debug("Ignoring unsupported fields: %s", ignored)

    state = request.app.state
    try:
        completion = await state.gateway.chat.completions.create(
            model=state.settings.chat_model,
            messages=body.messages,
            extra_body={name: value for name, value in extra.items() if name in FORWARDED},
        )
    except ValueError:  # the reply wasn't JSON
        completion = None
    # The client doesn't validate replies, so this could be a string or an empty object.
    if not getattr(completion, "choices", None):
        logger.warning("The gateway's reply was not a chat completion")
        raise APIError(502, "The model gateway returned an invalid reply.")
    # Report the model the caller asked for, not the gateway alias behind it.
    return completion.model_dump(mode="json", exclude_unset=True) | {"model": MODEL_ID}
