"""The OpenAI-compatible API: GET /v1/models and POST /v1/chat/completions."""

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from thoth.errors import APIError

# The one model callers see for now. Phase 3 replaces it with one model per team profile.
MODEL_ID = "thoth"

router = APIRouter(prefix="/v1")


class ChatRequest(BaseModel):
    """Only the fields thoth reads. Everything else is kept and passed to the gateway as is."""

    model_config = ConfigDict(extra="allow")

    model: str
    messages: list[dict[str, Any]] = Field(min_length=1)
    stream: bool | None = False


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

    state = request.app.state
    completion = await state.gateway.chat.completions.create(
        model=state.settings.chat_model,
        messages=body.messages,
        extra_body=body.model_extra,
    )
    # Report the model the caller asked for, not the gateway alias behind it.
    return completion.model_dump(mode="json", exclude_unset=True) | {"model": MODEL_ID}
