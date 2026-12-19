from fastapi.testclient import TestClient

from thoth.main import create_app


def test_healthz_reports_ok_and_reads_settings_from_env(monkeypatch):
    monkeypatch.setenv("THOTH_ENVIRONMENT", "ci")

    with TestClient(create_app()) as client:
        resp = client.get("/healthz")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "version": "0.1.0", "environment": "ci"}
