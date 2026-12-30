"""Where the chunks live, shared by ingestion and search."""

from sqlalchemy import make_url

from thoth.config import Settings

TABLE = "chunks"  # PGVectorStore adds a prefix, so the real name is data_chunks


def database_url(settings: Settings, driver: str) -> str:
    url = make_url(settings.database_url.get_secret_value())
    return url.set(drivername=f"postgresql+{driver}").render_as_string(hide_password=False)
