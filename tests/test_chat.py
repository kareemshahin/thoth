"""The chat API end to end, with only the gateway's HTTP responses faked."""

import json
from collections.abc import Callable

import httpx2
import pytest
from fastapi.testclient import TestClient

from thoth.config import Settings
from thoth.main import create_app

HELLO = {"model": "thoth", "messages": [{"role": "user", "content": "hi"}]}


def client_with_gateway(handler: Callable[[httpx2.Request], httpx2.Response]) -> TestClient:
    settings = Settings(_env_file=None, gateway_url="http://gateway/v1", gateway_api_key="sk-test")
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return TestClient(create_app(settings, http_client))


def unused_gateway(request: httpx2.Request) -> httpx2.Response:
    raise AssertionError("the gateway should not be called")


def test_chat_forwards_the_request_and_returns_the_reply():
    seen = []
    tool_call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": "search", "arguments": "{}"},
    }
    reply = {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": "chat-default",
        "choices": [
            {
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [tool_call],
                    "reasoning_content": "hmm",  # not in OpenAI's schema; LiteLLM adds it
                },
            }
        ],
        "usage": {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
    }

    def gateway(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json=reply)

    # temperature is a standard field thoth doesn't read; top_k isn't an OpenAI field at all.
    extras = {"temperature": 0, "top_k": 5}
    with client_with_gateway(gateway) as client:
        resp = client.post("/v1/chat/completions", json=HELLO | extras)

    assert resp.status_code == 200
    assert resp.json() == reply | {"model": "thoth"}
    [request] = seen
    assert str(request.url) == "http://gateway/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    assert json.loads(request.content) == HELLO | extras | {"model": "chat-default"}


def test_listed_model_is_the_one_chat_accepts():
    with client_with_gateway(unused_gateway) as client:
        body = client.get("/v1/models").json()

    assert body["object"] == "list"
    assert [m["id"] for m in body["data"]] == [HELLO["model"]]


@pytest.mark.parametrize(
    ("body", "status", "param"),
    [
        (HELLO | {"model": "chat-default"}, 404, "model"),
        (HELLO | {"stream": True}, 400, "stream"),
        (HELLO | {"messages": []}, 400, "messages"),
        ({"model": "thoth"}, 400, "messages"),
    ],
)
def test_bad_requests_get_openai_errors_without_calling_the_gateway(body, status, param):
    with client_with_gateway(unused_gateway) as client:
        resp = client.post("/v1/chat/completions", json=body)

    assert resp.status_code == status
    error = resp.json()["error"]
    assert error["type"] == "invalid_request_error"
    assert error["param"] == param
    assert error["message"]


@pytest.mark.parametrize(
    ("failure", "status", "kind"),
    [
        (httpx2.ConnectError("refused"), 502, "api_error"),
        (httpx2.ReadTimeout("slow"), 504, "api_error"),
        (400, 400, "invalid_request_error"),
        (429, 429, "rate_limit_error"),
        (401, 502, "api_error"),  # thoth's key is wrong, not the caller's
        (500, 502, "api_error"),
    ],
)
def test_gateway_failures_become_openai_errors(failure, status, kind):
    calls = 0

    def gateway(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        if isinstance(failure, Exception):
            raise failure
        return httpx2.Response(failure, json={"error": {"message": "upstream detail"}})

    with client_with_gateway(gateway) as client:
        resp = client.post("/v1/chat/completions", json=HELLO)

    assert resp.status_code == status
    error = resp.json()["error"]
    assert error["type"] == kind
    # Callers see the gateway's message only for errors they can act on.
    assert ("upstream detail" in error["message"]) == (status < 500)
    assert calls == 1  # retries are the gateway's job
