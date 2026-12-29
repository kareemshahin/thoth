"""Streaming end to end, with only the gateway faked."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

import httpx2
import pytest
from fastapi.testclient import TestClient

from thoth.config import Settings
from thoth.main import create_app

STREAM = {"model": "thoth", "stream": True, "messages": [{"role": "user", "content": "hi"}]}
SSE = {"Content-Type": "text/event-stream"}


def app_with_gateway(handler):
    settings = Settings(_env_file=None, gateway_url="http://gateway/v1", gateway_api_key="sk-test")
    return create_app(settings, httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))


def chunk(text: str | None = None, **fields) -> dict:
    choices = [{"index": 0, "delta": {"content": text}, "finish_reason": None}] if text else []
    base = {"id": "c1", "object": "chat.completion.chunk", "created": 1, "model": "chat-default"}
    return base | {"choices": choices} | fields


def sse(*events: dict | str) -> bytes:
    lines = (e if isinstance(e, str) else json.dumps(e) for e in events)
    return "".join(f"data: {line}\n\n" for line in lines).encode()


FINISH = chunk(choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}])
USAGE = chunk(usage={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3})


@pytest.mark.parametrize("wants_usage", [False, True])
def test_stream_relays_chunks_and_logs_timing(wants_usage, caplog):
    caplog.set_level(logging.INFO, logger="thoth")
    seen = []

    def gateway(request: httpx2.Request) -> httpx2.Response:
        seen.append(json.loads(request.content))
        return httpx2.Response(
            200, headers=SSE, content=sse(chunk("Hel"), chunk("lo"), FINISH, USAGE, "[DONE]")
        )

    options = {"stream_options": {"include_usage": True}} if wants_usage else {}
    with TestClient(app_with_gateway(gateway)) as client:
        resp = client.post("/v1/chat/completions", json=STREAM | options)

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    expected = [chunk("Hel"), chunk("lo"), FINISH] + ([USAGE] if wants_usage else [])
    *events, done = resp.text.removesuffix("\n\n").split("\n\n")
    assert [json.loads(e.removeprefix("data: ")) for e in events] == [
        e | {"model": "thoth"} for e in expected
    ]
    assert done == "data: [DONE]"
    assert seen[0]["stream_options"] == {"include_usage": True}  # needed for the timing log
    assert "chat done" in caplog.text
    assert "tokens=2" in caplog.text and "tokens_per_s=" in caplog.text


def test_a_reply_in_one_piece_logs_no_speed(caplog):
    caplog.set_level(logging.INFO, logger="thoth")
    content = sse(chunk("Hello"), FINISH, USAGE, "[DONE]")
    response = httpx2.Response(200, headers=SSE, content=content)
    with TestClient(app_with_gateway(lambda _: response)) as client:
        client.post("/v1/chat/completions", json=STREAM)

    assert "tokens=2" in caplog.text and "tokens_per_s=" not in caplog.text


@pytest.mark.parametrize(
    ("response", "status"),
    [
        (httpx2.Response(500, json={"error": {"message": "upstream detail"}}), 502),
        (httpx2.Response(200, headers=SSE, content=sse({"error": {"message": "x"}})), 502),
        (httpx2.Response(200, headers=SSE, content=sse("{oops")), 502),
        (httpx2.Response(200, text="<html>hi</html>"), 502),
    ],
)
def test_failures_before_the_first_chunk_get_a_real_status(response, status):
    with TestClient(app_with_gateway(lambda _: response)) as client:
        resp = client.post("/v1/chat/completions", json=STREAM)

    assert resp.status_code == status
    assert resp.json()["error"]["type"] == "api_error"


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx2.ReadError("dropped"), "Could not reach the model gateway."),
        (httpx2.ReadTimeout("stalled"), "The model took too long to respond."),
        # How LiteLLM reports its own timeout once a stream has started.
        (
            sse({"error": {"message": "upstream detail", "code": "408"}}, "[DONE]"),
            "The model took too long to respond.",
        ),
        # Cut short: the stream ends, but the model never said it was finished.
        (b"", "The model gateway returned an invalid reply."),
        (sse("[DONE]"), "The model gateway returned an invalid reply."),
        # Valid JSON, but not a chunk.
        (sse('"x"', FINISH, "[DONE]"), "The model gateway returned an invalid reply."),
        (sse("null", FINISH, "[DONE]"), "The model gateway returned an invalid reply."),
    ],
)
def test_failures_mid_stream_end_with_an_error_event(failure, message, caplog):
    caplog.set_level(logging.INFO, logger="thoth")

    async def content() -> AsyncIterator[bytes]:
        yield sse(chunk("Hel"))
        if isinstance(failure, Exception):
            raise failure
        yield failure

    with TestClient(
        app_with_gateway(lambda _: httpx2.Response(200, headers=SSE, content=content()))
    ) as client:
        resp = client.post("/v1/chat/completions", json=STREAM)

    events = resp.text.removesuffix("\n\n").split("\n\n")
    assert len(events) == 2  # the chunk and the error, with no [DONE]
    assert json.loads(events[1].removeprefix("data: "))["error"]["message"] == message
    assert "chat failed" in caplog.text


@pytest.mark.parametrize("when", ["no streaming", "before first chunk", "mid-stream"])
def test_a_disconnect_stops_the_gateway_request(when):
    async def run() -> None:
        gateway_waiting, gateway_stopped = asyncio.Event(), asyncio.Event()

        async def hang() -> None:
            gateway_waiting.set()
            try:
                await asyncio.Event().wait()
            finally:
                gateway_stopped.set()

        async def content() -> AsyncIterator[bytes]:
            yield sse(chunk("Hel"))
            await hang()

        async def gateway(request: httpx2.Request) -> httpx2.Response:
            if when != "mid-stream":
                await hang()
            return httpx2.Response(200, headers=SSE, content=content())

        # TestClient can't hang up halfway, so speak ASGI to the app directly.
        body = json.dumps(STREAM | {"stream": when != "no streaming"}).encode()
        incoming = [{"type": "http.request", "body": body, "more_body": False}]

        async def receive() -> dict:
            if incoming:
                return incoming.pop()
            await gateway_waiting.wait()
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            pass

        scope = {
            "type": "http",
            "method": "POST",
            "path": "/v1/chat/completions",
            "query_string": b"",
            "headers": [(b"content-type", b"application/json")],
        }
        await asyncio.wait_for(app_with_gateway(gateway)(scope, receive, send), timeout=5)
        assert gateway_stopped.is_set()

    asyncio.run(run())
