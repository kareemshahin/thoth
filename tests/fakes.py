"""Stand-ins shared by the tests."""

import json
import zlib
from collections.abc import Callable

import httpx2


def vector(sent: str) -> list[float]:
    """A different vector for each text, so a mix-up shows."""
    return [float(zlib.crc32(sent.encode()) % 100_000), 1.0, 0.0]


class Gateway:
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
