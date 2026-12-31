"""Search against a real Postgres, with only the gateway's HTTP responses faked."""

import pytest
from fakes import FakeEmbeddings
from fastapi.testclient import TestClient

from thoth.config import Settings
from thoth.ingest import ingest
from thoth.main import create_app


def by_topic(sent: str) -> list[float]:
    """Texts about the same thing get similar vectors."""
    return [1.0 + 9 * sent.lower().count(topic) for topic in ("redis", "deploy", "access")]


def test_search_returns_the_closest_chunks_first(tmp_path, settings):
    (tmp_path / "redis.md").write_text("# Redis\n\nRestart it.")
    (tmp_path / "deploys.md").write_text("# Deploys\n\nNever on a Friday.")
    (tmp_path / "access.md").write_text("# Access\n\nAsk your manager, then deploy.")
    ingest(tmp_path, settings, http_client=FakeEmbeddings(by_topic).client)

    gateway = FakeEmbeddings(by_topic)
    with TestClient(create_app(settings, gateway.async_client)) as client:
        resp = client.get("/debug/retrieve", params={"q": "How do I deploy?", "limit": 2})

        assert resp.status_code == 200
        first, second = resp.json()["chunks"]
        assert first == {
            "score": 1.0,
            "path": "deploys.md",
            "title": "Deploys",
            "text": "# Deploys\n\nNever on a Friday.",
        }
        assert second["path"] == "access.md"
        assert 0 < second["score"] < 1
        assert gateway.texts == ["search_query: How do I deploy?"]

        # Switching to a model with another vector size doesn't need a restart.
        gateway.vector = lambda sent: [*by_topic(sent), 1.0]
        ingest(tmp_path, settings, rebuild=True, http_client=FakeEmbeddings(gateway.vector).client)
        resp = client.get("/debug/retrieve", params={"q": "redis"})
        assert [chunk["path"] for chunk in resp.json()["chunks"]][0] == "redis.md"


def test_searching_before_any_docs_are_loaded_says_so(settings):
    with TestClient(create_app(settings, FakeEmbeddings().async_client)) as client:
        resp = client.get("/debug/retrieve", params={"q": "hi"})

    assert resp.status_code == 503
    assert "thoth ingest" in resp.json()["error"]["message"]


@pytest.mark.parametrize(
    ("params", "status"),
    [({"q": "hi"}, 503), ({}, 400), ({"q": "hi", "limit": 0}, 400)],
)
def test_errors_have_the_same_shape_as_the_chat_api(params, status):
    unreachable = Settings(_env_file=None, database_url="postgresql://thoth:secret@localhost:1/x")
    with TestClient(create_app(unreachable, FakeEmbeddings().async_client)) as client:
        resp = client.get("/debug/retrieve", params=params)

    assert resp.status_code == status
    assert resp.json()["error"]["message"]
    assert "secret" not in resp.text
