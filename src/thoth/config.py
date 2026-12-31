from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration, read from THOTH_* environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_prefix="THOTH_", env_file=".env", extra="ignore")

    environment: str = "dev"
    log_level: str = "info"

    # What makes this one team's bot (see docs/new-team.md).
    bot_name: str = "thoth"  # shown in the chat window
    instructions_file: Path | None = None  # added to thoth's own instructions
    docs_url: str = ""  # where the docs are published, to link to the sources
    # Chunks per question. With 5, one of the sample questions missed a page it needs.
    search_limit: int = Field(default=10, ge=1)

    # The LiteLLM gateway. thoth only knows its URL, a key, and an alias.
    gateway_url: str = "http://localhost:4000/v1"
    gateway_api_key: SecretStr = SecretStr("sk-thoth-dev")
    gateway_timeout: float = 310  # seconds of silence; just over the gateway's own limit
    chat_model: str = "chat-default"
    embed_model: str = "embed-default"
    # nomic-embed-text expects every text to say what it's for. Other models may want these empty.
    embed_document_prefix: str = "search_document: "
    embed_query_prefix: str = "search_query: "

    database_url: SecretStr = SecretStr("postgresql://thoth:thoth-dev@localhost:5432/thoth")
