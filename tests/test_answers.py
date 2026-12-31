"""Answers from the docs, through the chat API."""

import json

import httpx2
import pytest
from fakes import FakeEmbeddings, FakeSearch, app_with
from fastapi.testclient import TestClient

from thoth.answers import INSTRUCTIONS
from thoth.config import Settings
from thoth.ingest import ingest
from thoth.main import create_app
from thoth.retrieval import Chunk

ROLLBACKS = [
    Chunk(0.9, "deploys/rollbacks.md", "Rolling back", "Run `acmectl rollback`."),
    Chunk(0.7, "deploys/rollbacks.md", "Rolling back", "Then resume deploys."),
]
JENKINS = Chunk(0.8, "deploys/jenkins.md", "Jenkins", "Press Rebuild.")
FOUND = [ROLLBACKS[0], JENKINS, ROLLBACKS[1]]


class FakeChatModel:
    """A gateway whose model always gives the same reply, streamed or not."""

    def __init__(self, reply: str):
        self.reply, self.requests = reply, []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        base = {"id": "c1", "created": 1, "model": "chat-default"}
        if not body.get("stream"):
            message = {"role": "assistant", "content": self.reply}
            choice = {"index": 0, "message": message, "finish_reason": "stop"}
            return httpx2.Response(
                200, json=base | {"object": "chat.completion", "choices": [choice]}
            )
        # One character at a time, so that every citation is split over several chunks.
        deltas = [({"content": letter}, None) for letter in self.reply] + [({}, "stop")]
        events = [
            base
            | {
                "object": "chat.completion.chunk",
                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
            }
            for delta, finish in deltas
        ]
        content = "".join(f"data: {json.dumps(event)}\n\n" for event in events) + "data: [DONE]\n\n"
        return httpx2.Response(
            200, headers={"Content-Type": "text/event-stream"}, content=content.encode()
        )


def ask(client: TestClient, *messages: dict | str, stream: bool = False, **options) -> str:
    """Ask, and return the whole reply. Text up to the finish is all that some clients show."""
    messages = [{"role": "user", "content": m} if isinstance(m, str) else m for m in messages]
    body = {"model": "thoth", "messages": messages, "stream": stream} | options
    resp = client.post("/v1/chat/completions", json=body)
    assert resp.status_code == 200, resp.text
    if not stream:
        return resp.json()["choices"][0]["message"]["content"]
    reply = ""
    for event in resp.text.split("\n\n"):
        [choice] = json.loads(event.removeprefix("data: "))["choices"]
        if choice["finish_reason"]:
            break
        reply += choice["delta"]["content"]
    return reply


@pytest.mark.parametrize("stream", [False, True])
def test_the_model_gets_the_docs_and_the_reply_lists_the_ones_it_cited(stream):
    model = FakeChatModel("Run the rollback command [1]. Nothing else [7].")
    with TestClient(app_with(model, FakeSearch(*FOUND))) as client:
        reply = ask(client, "How do I roll back?", stream=stream)

    # Only cited pages are listed, and only ones that exist.
    assert reply == f"{model.reply}\n\n**Sources**\n- [1] Rolling back (`deploys/rollbacks.md`)"
    system, question = model.requests[0]["messages"]
    assert system["role"] == "system"
    # Chunks of the same page share a number.
    assert question["content"] == (
        '<source number="1">\nRun `acmectl rollback`.\n\nThen resume deploys.\n</source>\n\n'
        '<source number="2">\nPress Rebuild.\n</source>\n\n'
        "Question: How do I roll back?"
    )


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    ("reply", "options"),
    [
        ("The docs don't cover that.", {}),
        ("Use `hosts[1]`, or:\n\n```\nhosts[1]\n```", {}),  # code, not citations
        ('{"steps": "[1]"}', {"response_format": {"type": "json_object"}}),
    ],
)
def test_replies_without_citations_and_json_are_left_alone(reply, options, stream):
    with TestClient(app_with(FakeChatModel(reply), FakeSearch(*FOUND))) as client:
        assert ask(client, "How do I roll back?", stream=stream, **options) == reply


def test_a_follow_up_is_searched_with_the_question_before_it_and_without_old_citations():
    model, search = FakeChatModel("Yes, run `get items[1]` [1, 2]."), FakeSearch(*FOUND)
    with TestClient(app_with(model, search)) as client:
        reply = ask(client, "Can I roll back?")
        assert reply.count("\n- [") == 2
        answered = {"role": "assistant", "content": reply}
        parts = [{"type": "text", "text": "And in staging?"}]  # some clients send text this way
        ask(client, "Hi", "Can I roll back?", answered, {"role": "user", "content": parts})

    assert search.questions == ["Can I roll back?", "And in staging?\nCan I roll back?"]
    *_, first, answer, second = model.requests[1]["messages"]
    assert first["content"] == "Can I roll back?"
    assert answer["content"] == "Yes, run `get items[1]`."
    assert second["content"].endswith("Question: And in staging?")


def test_a_team_can_make_the_bot_its_own_with_settings(monkeypatch, tmp_path):
    file = tmp_path / "instructions.md"
    file.write_text("Suggest asking in #platform-help.\n")
    monkeypatch.setenv("THOTH_BOT_NAME", "Platform Helper")
    monkeypatch.setenv("THOTH_INSTRUCTIONS_FILE", str(file))
    monkeypatch.setenv("THOTH_DOCS_URL", "https://docs.example.com/")
    monkeypatch.setenv("THOTH_SEARCH_LIMIT", "2")
    model = FakeChatModel("Roll back [1].")
    page = Chunk(0.9, "how to/roll back.md", "Rolling back", "Run `acmectl rollback`.")
    with TestClient(app_with(model, FakeSearch(page, JENKINS, ROLLBACKS[0]))) as client:
        [listed] = client.get("/v1/models").json()["data"]
        reply = ask(client, "How do I roll back?")

    assert (listed["id"], listed["name"]) == ("thoth", "Platform Helper")
    assert reply.endswith("- [1] [Rolling back](https://docs.example.com/how%20to/roll%20back.md)")
    system, question = model.requests[0]["messages"]
    assert system["content"].startswith(INSTRUCTIONS)  # the team's come on top, not instead
    assert system["content"].endswith("Suggest asking in #platform-help.")
    assert question["content"].count("<source ") == 2

    file.unlink()
    with pytest.raises(FileNotFoundError):  # at startup, not on the first question
        app_with(model)


@pytest.mark.parametrize("stream", [False, True])
def test_no_answer_when_the_docs_cannot_be_searched(stream):
    unreachable = Settings(_env_file=None, database_url="postgresql://thoth:secret@localhost:1/x")
    body = {"model": "thoth", "messages": [{"role": "user", "content": "hi"}], "stream": stream}
    with TestClient(create_app(unreachable, FakeEmbeddings().async_client)) as client:
        resp = client.post("/v1/chat/completions", json=body)

    assert resp.status_code == 503
    assert resp.json()["error"]["message"] == "Could not search the docs."


def test_from_a_folder_of_docs_to_an_answer(tmp_path, settings):
    (tmp_path / "rollbacks.md").write_text("# Rolling back\n\nRun `acmectl rollback`.")
    ingest(tmp_path, settings, http_client=FakeEmbeddings().client)
    model, embeddings = FakeChatModel("Run `acmectl rollback` [1]."), FakeEmbeddings()

    def gateway(request: httpx2.Request) -> httpx2.Response:
        chat = request.url.path.endswith("/chat/completions")
        return model(request) if chat else embeddings.reply(request)

    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(gateway))
    with TestClient(create_app(settings, http_client)) as client:
        reply = ask(client, "How do I roll back?")

    assert (
        "# Rolling back\n\nRun `acmectl rollback`." in model.requests[0]["messages"][-1]["content"]
    )
    assert reply.endswith("**Sources**\n- [1] Rolling back (`rollbacks.md`)")
