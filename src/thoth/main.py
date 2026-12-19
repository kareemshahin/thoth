from importlib.metadata import version

from fastapi import FastAPI

from thoth.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings; uvicorn calls this with none (--factory)."""
    settings = settings or Settings()
    app = FastAPI(title="thoth", version=version("thoth"))
    app.state.settings = settings

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": app.version, "environment": settings.environment}

    return app
