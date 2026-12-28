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

    options = {"temperature": 0, "reasoning_effort": "none"}
    # LiteLLM would act on these, so callers must not be able to send them.
    controls = {"fallbacks": ["embed-default"], "num_retries": 6, "timeout": 1, "metadata": {}}
    with client_with_gateway(gateway) as client:
        resp = client.post("/v1/chat/completions", json=HELLO | options | controls)

    assert resp.status_code == 200
    assert resp.json() == reply | {"model": "thoth"}
    [request] = seen
    assert str(request.url) == "http://gateway/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    assert json.loads(request.content) == HELLO | options | {"model": "chat-default"}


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
        (408, 504, "api_error"),  # the gateway's own timeout
        (400, 400, "invalid_request_error"),
        (429, 503, "api_error"),  # not this caller's usage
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
    assert "upstream detail" not in error["message"]  # it can name aliases and backends
    assert calls == 1  # retries are the gateway's job


@pytest.mark.parametrize(
    ("upstream", "status", "param", "code"),
    [
        (
            {"param": "messages", "code": "context_length_exceeded"},
            400,
            "messages",
            "context_length_exceeded",
        ),
        ({"param": None, "code": "400"}, 400, None, None),
        # What LiteLLM sends when thoth's alias is wrong.
        (
            {"message": "Invalid model name passed in model=nope.", "param": None, "code": "400"},
            502,
            None,
            None,
        ),
    ],
)
def test_gateway_400s_keep_only_what_the_caller_can_use(upstream, status, param, code):
    def gateway(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(400, json={"error": {"message": "upstream detail"} | upstream})

    with client_with_gateway(gateway) as client:
        resp = client.post("/v1/chat/completions", json=HELLO)

    assert resp.status_code == status
    error = resp.json()["error"]
    assert (error["param"], error["code"]) == (param, code)


@pytest.mark.parametrize(
    "raw",
    [
        '{"model": "thoth", bad',
        r'{"model": "thoth", "messages": [{"role": "user", "content": "\ud83d"}]}',
        r'{"model": "\ud83d", "messages": [{"role": "user", "content": "hi"}]}',
        '{"model": "thoth", "messages": [{}], "temperature": NaN}',
        '{"model": "thoth", "messages": [{}], "temperature": 1e999}',
    ],
)
def test_bodies_that_are_not_valid_json_get_a_400(raw):
    with client_with_gateway(unused_gateway) as client:
        resp = client.post(
            "/v1/chat/completions", content=raw, headers={"Content-Type": "application/json"}
        )

    assert resp.status_code == 400
    assert resp.json()["error"]["type"] == "invalid_request_error"
    assert resp.json()["error"]["param"] is None


@pytest.mark.parametrize(
    ("content_type", "content"),
    [
        ("text/html", "<html>hi</html>"),
        ("application/json", "{oops"),
        ("application/json", "null"),
        ("application/json", "{}"),
    ],
)
def test_garbled_gateway_replies_become_a_502(content_type, content):
    def gateway(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=content, headers={"Content-Type": content_type})

    with client_with_gateway(gateway) as client:
        resp = client.post("/v1/chat/completions", json=HELLO)

    assert resp.status_code == 502
    assert resp.json()["error"]["type"] == "api_error"
