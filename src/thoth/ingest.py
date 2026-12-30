"""Turn a folder of Markdown pages into searchable chunks in Postgres."""

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import batched, takewhile
from pathlib import Path

import httpx2
from llama_index.core import Document
from llama_index.core.node_parser import MarkdownNodeParser, SentenceSplitter
from llama_index.core.schema import TextNode
from llama_index.vector_stores.postgres import PGVectorStore
from openai import OpenAI
from sqlalchemy import Engine, create_engine, inspect, make_url, text

from thoth.config import Settings

TABLE = "chunks"  # PGVectorStore adds a prefix, so the real name is data_chunks
MAX_TOKENS = 512  # longer sections are split again
OVERLAP_TOKENS = 64
MAX_INTRO = 500  # characters
EMBED_BATCH = 64

by_heading = MarkdownNodeParser(header_path_separator=" > ")
by_size = SentenceSplitter(chunk_size=MAX_TOKENS, chunk_overlap=OVERLAP_TOKENS)


@dataclass
class Result:
    added: int
    changed: int
    removed: int
    unchanged: int
    chunks: int  # saved in this run


def ingest(
    folder: Path,
    settings: Settings,
    *,
    rebuild: bool = False,
    http_client: httpx2.Client | None = None,
) -> Result:
    """Make the database match the folder. Only new and changed pages are embedded.

    Each chunk carries a hash of its page, which is how the next run knows what changed. Everything
    is embedded before anything is written, and old chunks go last. So a failed run never leaves a
    page missing, and running it again finishes the job.
    """
    pages = {
        path.relative_to(folder).as_posix(): content
        for path in sorted(folder.rglob("*.md"))
        if (content := path.read_text(encoding="utf-8-sig", errors="replace")).strip()
    }
    if not pages:  # most likely the wrong folder, and carrying on would remove every page
        raise ValueError(f"No Markdown pages found in {folder}")
    hashes = {path: hashlib.sha256(content.encode()).hexdigest() for path, content in pages.items()}

    engine = create_engine(_url(settings, "psycopg2"))
    try:
        stored = _stored_chunks(engine)
        stale = {
            path
            for path in stored
            if rebuild or {page_hash for _, page_hash in stored[path]} != {hashes.get(path)}
        }
        to_save = [path for path in pages if path in stale or path not in stored]

        nodes = [
            TextNode(
                text=chunk,
                metadata={
                    "path": path,
                    "title": _title(path, pages[path]),
                    "page_hash": hashes[path],
                },
            )
            for path in to_save
            for chunk in split_page(pages[path])
        ]
        _embed(nodes, settings, http_client)

        if rebuild:  # start with a new table, because another model's vectors can differ in size
            with engine.begin() as db:
                db.execute(text(f"DROP TABLE IF EXISTS data_{TABLE}"))
        if nodes:
            PGVectorStore.from_params(
                connection_string=_url(settings, "psycopg2"),
                async_connection_string=_url(settings, "asyncpg"),
                table_name=TABLE,
                embed_dim=len(nodes[0].embedding),
            ).add(nodes)
        if stale and not rebuild:
            old = [node_id for path in stale for node_id, _ in stored[path]]
            with engine.begin() as db:
                db.execute(
                    text(f"DELETE FROM data_{TABLE} WHERE node_id = ANY(:old)"), {"old": old}
                )
    finally:
        engine.dispose()

    return Result(
        added=len(pages.keys() - stored.keys()),
        changed=len(stale & pages.keys()),
        removed=len(stored.keys() - pages.keys()),
        unchanged=len(pages) - len(to_save),
        chunks=len(nodes),
    )


def split_page(content: str) -> list[str]:
    """Split a page into one chunk per section, each starting with the page's introduction.

    The introduction is everything above the first section: the title, and often a date or a warning
    such as "Deprecated" or "staging only". Without it, a chunk of an outdated page looks current.
    """
    sections = by_heading.get_nodes_from_documents([Document(text=content)])
    lead = list(takewhile(lambda section: not section.text.startswith("##"), sections))
    lead_text = "\n\n".join(section.text for section in lead)
    intro = lead_text
    if len(intro) > MAX_INTRO:
        intro = intro[:MAX_INTRO].rsplit("\n\n", 1)[0]  # keep whole paragraphs if possible

    first, *others = by_size.split_text(lead_text) if lead_text else [""]
    chunks = [first] if first else []
    chunks += [f"{intro}\n\n{part}" for part in others]
    for section in sections[len(lead) :]:
        if "\n" not in section.text:  # only a heading; its subsections name it below
            continue
        parents = section.metadata["header_path"].strip(" >")
        prefix = "\n\n".join(filter(None, [intro, parents if " > " in parents else ""]))
        chunks += [f"{prefix}\n\n{part}".strip() for part in by_size.split_text(section.text)]
    return chunks


def _title(path: str, content: str) -> str:
    heading = re.search(r"^# (.+)", content, re.MULTILINE)
    return heading[1].strip() if heading else Path(path).stem


def _embed(nodes: list[TextNode], settings: Settings, http_client: httpx2.Client | None) -> None:
    with OpenAI(
        base_url=settings.gateway_url,
        api_key=settings.gateway_api_key.get_secret_value(),
        timeout=settings.gateway_timeout,
        max_retries=0,  # retry policy belongs to the gateway
        http_client=http_client,
    ) as gateway:
        for batch in batched(nodes, EMBED_BATCH, strict=False):
            reply = gateway.embeddings.create(
                model=settings.embed_model,
                input=[settings.embed_document_prefix + node.text for node in batch],
                encoding_format="float",
            )
            for node, item in zip(batch, reply.data, strict=True):
                node.embedding = item.embedding


def _stored_chunks(engine: Engine) -> dict[str, list[tuple[str, str]]]:
    """The (node_id, page_hash) of every chunk in the database, by page."""
    stored = defaultdict(list)
    if inspect(engine).has_table(f"data_{TABLE}"):
        query = f"SELECT node_id, metadata_->>'path', metadata_->>'page_hash' FROM data_{TABLE}"
        with engine.connect() as db:
            for node_id, path, page_hash in db.execute(text(query)):
                stored[path].append((node_id, page_hash))
    return dict(stored)


def _url(settings: Settings, driver: str) -> str:
    url = make_url(settings.database_url.get_secret_value())
    return url.set(drivername=f"postgresql+{driver}").render_as_string(hide_password=False)
