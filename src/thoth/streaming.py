"""Relaying a streamed reply, and stopping the model when the caller goes away."""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

import openai
from fastapi import Request
from fastapi.responses import StreamingResponse
from openai import AsyncStream
from openai.types.chat import ChatCompletionChunk
from starlette.types import Receive, Scope, Send

from thoth.errors import APIError, error_body, from_gateway

logger = logging.getLogger(__name__)


async def cancel_on_disconnect[T](request: Request, call: Coroutine[Any, Any, T]) -> T:
    """Await call, but cancel it if the caller hangs up first.

    FastAPI only watches for a disconnect once a response has started. Before that, a slow model
    would keep working for nobody.
    """

    async def disconnected() -> None:
        while (await request.receive())["type"] != "http.disconnect":
            pass

    work, hangup = asyncio.create_task(call), asyncio.create_task(disconnected())
    try:
        await asyncio.wait({work, hangup}, return_when=asyncio.FIRST_COMPLETED)
        if work.done():
            return work.result()
        logger.info("chat cancelled: the caller disconnected before the reply started")
        raise APIError(499, "Client disconnected.")  # nobody is left to read this
    finally:
        work.cancel()
        hangup.cancel()
        await asyncio.gather(work, hangup, return_exceptions=True)


async def next_chunk(stream: AsyncStream[ChatCompletionChunk]) -> ChatCompletionChunk | None:
    """The next chunk, or None at the end. The client doesn't validate chunks, so check here."""
    try:
        chunk = await anext(stream)
    except StopAsyncIteration:
        return None
    if not hasattr(chunk, "choices"):
        raise ValueError("not a chat completion chunk")
    return chunk


async def first_chunk(stream: AsyncStream[ChatCompletionChunk]) -> ChatCompletionChunk:
    """Wait for the first chunk, so that earlier failures still get a real HTTP status."""
    try:
        chunk = await next_chunk(stream)
        if chunk is None:
            raise ValueError("the stream was empty")
        return chunk
    except BaseException:
        await stream.close()
        raise


class ChatStream(StreamingResponse):
    """The gateway's chunks as server-sent events: `data: {json}`, a blank line, and so on."""

    media_type = "text/event-stream"

    def __init__(
        self,
        stream: AsyncStream[ChatCompletionChunk],
        first: ChatCompletionChunk,
        *,
        model: str,
        footer: Callable[[str], str],
        include_usage: bool,
        started: float,
    ):
        # X-Accel-Buffering stops nginx from holding chunks back.
        headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        super().__init__(self.events(first), headers=headers)
        self.stream, self.model, self.include_usage = stream, model, include_usage
        self.footer = footer  # given the whole reply, returns text to add to the end of it
        self.text = ""
        self.started, self.first_at = started, time.perf_counter()
        self.pieces = 0  # chunks of the reply itself, not counting the finish and usage chunks
        self.tokens: int | None = None
        self.outcome = "cancelled"  # unless events() gets to the end

    async def events(self, first: ChatCompletionChunk) -> AsyncIterator[str]:
        chunk: ChatCompletionChunk | None = first
        finished = False
        try:
            while chunk is not None:
                choice = chunk.choices[0] if chunk.choices else None
                self.text += getattr(getattr(choice, "delta", None), "content", None) or ""
                if getattr(choice, "finish_reason", None):
                    # Goes out before the finish, because some clients stop reading there.
                    if not finished and (extra := self.footer(self.text)):
                        yield self.event(_text_chunk(chunk, extra))
                    finished = True
                elif chunk.choices:
                    self.pieces += 1
                if chunk.usage:
                    self.tokens = chunk.usage.completion_tokens
                # The usage chunk has no choices. thoth always asks for it; the caller may not have.
                if chunk.choices or self.include_usage:
                    yield self.event(chunk)
                chunk = await next_chunk(self.stream)
            if not finished:
                raise ValueError("the stream ended without a finish_reason")
        except (openai.APIError, ValueError) as exc:
            # The 200 has already gone out, so the error travels as an event. No [DONE] after it,
            # because that would mark the reply as complete.
            self.outcome = "failed"
            yield f"data: {json.dumps(error_body(from_gateway(exc)))}\n\n"
        else:
            self.outcome = "done"
            yield "data: [DONE]\n\n"

    def event(self, chunk: ChatCompletionChunk) -> str:
        chunk.model = self.model
        return f"data: {chunk.model_dump_json(exclude_unset=True)}\n\n"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Closing the connection is what tells the gateway, and then Ollama, to stop.
            await self.stream.close()
            # A reply that came in one piece was generated before first_at, so it has no speed.
            speed = self.pieces > 1
            log_timing(self.outcome, self.started, self.tokens, self.first_at, speed=speed)


def _text_chunk(like: ChatCompletionChunk, text: str) -> ChatCompletionChunk:
    """A chunk of the same reply that only carries text."""
    choice = {"index": 0, "delta": {"content": text}, "finish_reason": None}
    fields = {"id": like.id, "created": like.created, "object": like.object, "model": like.model}
    return ChatCompletionChunk.model_validate(fields | {"choices": [choice]})


def log_timing(
    outcome: str,
    started: float,
    tokens: int | None,
    first_at: float | None = None,
    speed: bool = True,
) -> None:
    """Log how long a reply took. Speed excludes the wait for the first chunk, if known."""
    now = time.perf_counter()
    parts = [f"total={now - started:.2f}s"]
    if first_at is not None:
        parts.append(f"first_chunk={first_at - started:.2f}s")
    if tokens is not None:
        parts.append(f"tokens={tokens}")
    if tokens is not None and speed:
        parts.append(f"tokens_per_s={tokens / max(now - (first_at or started), 1e-6):.1f}")
    logger.info("chat %s: %s", outcome, " ".join(parts))
