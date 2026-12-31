import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
from fastapi import FastAPI
from openai import AsyncOpenAI

from thoth import chat, debug
from thoth.answers import instructions_for
from thoth.config import Settings
from thoth.errors import add_error_handlers
from thoth.retrieval import Retriever


def create_app(
    settings: Settings | None = None, http_client: httpx2.AsyncClient | None = None
) -> FastAPI:
    """Build the app. uvicorn calls this with no arguments (--factory).

    Tests pass their own Settings, and an http_client that fakes the gateway.
    """
    settings = settings or Settings()
    logging.basicConfig()
    logging.getLogger("thoth").setLevel(settings.log_level.upper())

    gateway = AsyncOpenAI(
        base_url=settings.gateway_url,
        api_key=settings.gateway_api_key.get_secret_value(),
        timeout=settings.gateway_timeout,
        max_retries=0,  # retry policy belongs to the gateway
        http_client=http_client,
    )
    retriever = Retriever(settings, gateway)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with gateway:
            yield
        await retriever.close()

    app = FastAPI(title="thoth", version=version("thoth"), lifespan=lifespan)
    app.state.settings = settings
    app.state.gateway = gateway
    app.state.retriever = retriever
    app.state.instructions = instructions_for(settings)  # now, so a wrong path stops startup
    add_error_handlers(app)
    app.include_router(chat.router)
    app.include_router(debug.router)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": app.version, "environment": settings.environment}

    return app
