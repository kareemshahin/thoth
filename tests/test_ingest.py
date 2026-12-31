"""Ingestion against a real Postgres, with only the gateway's HTTP responses faked."""

import json

import openai
import pytest
from fakes import FakeEmbeddings, vector
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from thoth.config import Settings
from thoth.ingest import ingest, split_page

OLD_GUIDE = """# Deploying with Jenkins

> **Deprecated.** Use the new pipeline.

## Rolling back

Press Rebuild.

## Problems

### Stuck in the queue

Wait.
"""


def sql(settings: Settings, statement: str) -> list[tuple]:
    engine = create_engine(settings.database_url.get_secret_value())
    with engine.begin() as db:
        result = db.execute(text(statement))
        rows = [tuple(row) for row in result] if result.returns_rows else []
    engine.dispose()
    return rows


def stored(settings: Settings) -> list[tuple[str, str]]:
    return sql(settings, "SELECT metadata_->>'path', text FROM data_chunks ORDER BY id")


def test_every_chunk_carries_the_introduction_of_its_page():
    intro, rolling_back, stuck = split_page(OLD_GUIDE)

    assert intro == "# Deploying with Jenkins\n\n> **Deprecated.** Use the new pipeline."
    assert rolling_back == f"{intro}\n\n## Rolling back\n\nPress Rebuild."
    # A subsection also names the section it's in.
    assert stuck == (
        f"{intro}\n\nDeploying with Jenkins > Problems\n\n### Stuck in the queue\n\nWait."
    )


def test_headings_are_never_lost():
    # No title, so nothing else would say that this is about production.
    assert split_page("## Production\n\n### Restart\n\nRun it.") == [
        "Production\n\n### Restart\n\nRun it."
    ]
    # Some FAQs have headings with no text under them.
    assert split_page("# FAQ\n\n## Is staging shared? Yes.\n\n## Is it backed up? No.") == [
        "# FAQ",
        "# FAQ\n\n## Is staging shared? Yes.",
        "# FAQ\n\n## Is it backed up? No.",
    ]


def test_long_sections_are_split_and_long_introductions_are_cut():
    table = "| a | b |\n" * 200
    chunks = split_page(f"# Title\n\nUpdated 2026.\n\n{table}\n\n## Section\n\n{'word ' * 2000}")

    sections = [chunk for chunk in chunks if "word" in chunk]
    assert len(sections) > 1
    assert all(
        chunk.startswith("# Title\n\nUpdated 2026.\n\n## Section\n\nword") for chunk in sections
    )
    assert all("| a | b |" not in chunk for chunk in sections)


def test_rerunning_only_processes_what_changed(tmp_path, settings):
    (tmp_path / "deploys").mkdir()
    (tmp_path / "deploys/jenkins.md").write_text(OLD_GUIDE)
    (tmp_path / "edited.md").write_text("# Edited\n\nBefore.")
    (tmp_path / "deleted.md").write_text("# Deleted")
    # More chunks than fit in one embedding request.
    (tmp_path / "long.md").write_text("\n\n".join(f"## Section {n}\n\nText." for n in range(70)))

    first = ingest(tmp_path, settings, http_client=FakeEmbeddings().client)
    assert (first.added, first.chunks) == (4, 75)

    for chunk, embedding in sql(settings, "SELECT text, embedding::text FROM data_chunks"):
        assert json.loads(embedding) == vector(f"search_document: {chunk}")

    (tmp_path / "edited.md").write_text("# Edited\n\nAfter.")
    (tmp_path / "deleted.md").unlink()
    (tmp_path / "new.md").write_text("# New")

    gateway = FakeEmbeddings()
    second = ingest(tmp_path, settings, http_client=gateway.client)
    assert (second.added, second.changed, second.removed, second.unchanged) == (1, 1, 1, 2)
    assert gateway.texts == ["search_document: # Edited\n\nAfter.", "search_document: # New"]
    assert [row for row in stored(settings) if row[0] != "long.md"] == [
        *[("deploys/jenkins.md", chunk) for chunk in split_page(OLD_GUIDE)],
        ("edited.md", "# Edited\n\nAfter."),
        ("new.md", "# New"),
    ]


def test_a_failed_run_changes_nothing(tmp_path, settings):
    page = tmp_path / "page.md"
    page.write_text("# Page\n\nBefore.")
    ingest(tmp_path, settings, http_client=FakeEmbeddings().client)

    page.write_text("# Page\n\nAfter.")
    for rebuild in (False, True):
        with pytest.raises(openai.InternalServerError):
            ingest(
                tmp_path, settings, rebuild=rebuild, http_client=FakeEmbeddings(down=True).client
            )
    page.unlink()
    with pytest.raises(ValueError, match="No Markdown pages"):
        ingest(tmp_path, settings, http_client=FakeEmbeddings().client)

    assert stored(settings) == [("page.md", "# Page\n\nBefore.")]


@pytest.mark.parametrize("rebuild", [False, True])
def test_a_failed_save_keeps_the_old_chunks_and_the_next_run_recovers(tmp_path, settings, rebuild):
    page = tmp_path / "page.md"
    page.write_text("# Page\n\nBefore.")
    ingest(tmp_path, settings, http_client=FakeEmbeddings().client)

    page.write_text("# Page\n\nAfter.\n\n## Section\n\nMore.")
    # The database refuses vectors of different sizes in one table.
    mixed = FakeEmbeddings(lambda sent: [1.0] * (5 if "Section" in sent else 3))
    with pytest.raises(SQLAlchemyError):
        ingest(tmp_path, settings, rebuild=rebuild, http_client=mixed.client)
    assert stored(settings) == [("page.md", "# Page\n\nBefore.")]

    ingest(tmp_path, settings, rebuild=rebuild, http_client=FakeEmbeddings().client)
    after = [("page.md", chunk) for chunk in split_page(page.read_text())]
    assert stored(settings) == after

    # A run that stops just before deleting old chunks leaves both versions behind.
    sql(
        settings,
        """INSERT INTO data_chunks (text, node_id, embedding, metadata_)
        VALUES ('old', 'old', '[1,1,1]', '{"path": "page.md", "page_hash": "old"}')""",
    )
    ingest(tmp_path, settings, rebuild=rebuild, http_client=FakeEmbeddings().client)
    assert stored(settings) == after


def test_rebuild_processes_every_page_and_allows_a_different_vector_size(tmp_path, settings):
    (tmp_path / "page.md").write_text("# Page")
    ingest(tmp_path, settings, http_client=FakeEmbeddings().client)

    result = ingest(
        tmp_path, settings, rebuild=True, http_client=FakeEmbeddings(lambda _: [1.0] * 5).client
    )

    assert (result.changed, result.chunks) == (1, 1)
    assert stored(settings) == [("page.md", "# Page")]
