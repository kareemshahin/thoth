"""See what search finds for a question, without a model writing an answer from it."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

router = APIRouter(prefix="/debug")


@router.get("/retrieve")
async def retrieve(
    request: Request,
    q: Annotated[str, Query(min_length=1)],
    limit: Annotated[int, Query(ge=1, le=50)] = 5,
) -> dict[str, Any]:
    return {"question": q, "chunks": await request.app.state.retriever.search(q, limit)}
