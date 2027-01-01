"""Stand-ins shared by the tests."""

import json
import zlib
from collections.abc import Callable

import httpx2
from fastapi import FastAPI

from thoth.config import Settings
from thoth.main import create_app
from thoth.retrieval import Chunk


def vector(sent: str) -> list[float]:
    """A different vector for each text, so a mix-up shows."""
    return [float(zlib.crc32(sent.encode()) % 100_000), 1.0, 0.0]


class FakeEmbeddings:
    """Answers embedding requests and records the texts it was sent."""

    def __init__(self, vector: Callable[[str], list[float]] = vector, down: bool = False):
        self.vector, self.down, self.texts = vector, down, []
        self.client = httpx2.Client(transport=httpx2.MockTransport(self.reply))
        self.async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(self.reply))

    def reply(self, request: httpx2.Request) -> httpx2.Response:
        if self.down:
            return httpx2.Response(500, json={"error": {"message": "model is down"}})
        body = json.loads(request.content)
        assert body["model"] == "embed-default"
        sent = body["input"]
        texts = [sent] if isinstance(sent, str) else sent
        self.texts += texts
        data = [
            {"object": "embedding", "index": i, "embedding": self.vector(sent)}
            for i, sent in enumerate(texts)
        ]
        return httpx2.Response(200, json={"object": "list", "model": "m", "data": data})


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


class FakeSearch:
    """Finds the same chunks for every question, and records the questions."""

    def __init__(self, *chunks: Chunk):
        self.chunks, self.questions = list(chunks), []

    async def search(self, question: str, limit: int) -> list[Chunk]:
        self.questions.append(question)
        return self.chunks[:limit]

    async def close(self) -> None:
        pass


def app_with(
    handler: Callable[[httpx2.Request], httpx2.Response], search: FakeSearch | None = None
) -> FastAPI:
    """The app with a faked gateway, and faked search unless a test passes its own."""
    settings = Settings(_env_file=None, gateway_url="http://gateway/v1", gateway_api_key="sk-test")
    app = create_app(settings, httpx2.AsyncClient(transport=httpx2.MockTransport(handler)))
    app.state.retriever = search or FakeSearch()
    return app
