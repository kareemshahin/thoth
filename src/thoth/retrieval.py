"""Find the chunks of the team's docs that best match a question."""

import logging
from dataclasses import dataclass
from functools import cache

from asyncpg import PostgresError
from llama_index.core.vector_stores import VectorStoreQuery
from llama_index.vector_stores.postgres import PGVectorStore
from openai import AsyncOpenAI
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import create_async_engine

from thoth.config import Settings
from thoth.errors import APIError
from thoth.store import TABLE, database_url

logger = logging.getLogger(__name__)


@dataclass
class Chunk:
    score: float  # cosine similarity: closer to 1 is a better match
    path: str
    title: str
    text: str


class Retriever:
    def __init__(self, settings: Settings, gateway: AsyncOpenAI):
        self._settings, self._gateway = settings, gateway
        # Neither connects until it's used. PGVectorStore insists on both, but only async is used.
        self._engine = create_engine(database_url(settings, "psycopg2"))
        self._async_engine = create_async_engine(
            database_url(settings, "asyncpg"),
            pool_pre_ping=True,  # survive a database restart
        )
        # A store only accepts one vector size, and changing the embedding model can change it.
        self._store = cache(self._new_store)

    async def search(self, question: str, limit: int) -> list[Chunk]:
        """The closest chunks, best first. It compares every chunk (see decision 16)."""
        reply = await self._gateway.embeddings.create(
            model=self._settings.embed_model,
            input=self._settings.embed_query_prefix + question,
            encoding_format="float",
        )
        vector = reply.data[0].embedding
        query = VectorStoreQuery(query_embedding=vector, similarity_top_k=limit)
        try:
            found = await self._store(len(vector)).aquery(query)
        except (SQLAlchemyError, PostgresError, OSError) as exc:
            reason = getattr(exc, "orig", None) or exc  # without the SQL, which has the vector
            if getattr(reason, "sqlstate", None) == "42P01":  # the table doesn't exist
                message = "No docs have been loaded yet. Run `thoth ingest`."
                raise APIError(503, message) from None
            logger.warning("Search failed: %s: %s", type(reason).__name__, reason)
            raise APIError(503, "Could not search the docs.") from None
        return [
            Chunk(round(score, 3), node.metadata["path"], node.metadata["title"], node.text)
            for node, score in zip(found.nodes, found.similarities, strict=True)
        ]

    async def close(self) -> None:
        await self._async_engine.dispose()

    def _new_store(self, size: int) -> PGVectorStore:
        return PGVectorStore(
            engine=self._engine,
            async_engine=self._async_engine,
            table_name=TABLE,
            embed_dim=size,
            perform_setup=False,  # creating the table is ingestion's job
        )
