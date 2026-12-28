from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration, read from THOTH_* environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_prefix="THOTH_", env_file=".env", extra="ignore")

    environment: str = "dev"
    log_level: str = "info"

    # The LiteLLM gateway. thoth only knows its URL, a key, and an alias.
    gateway_url: str = "http://localhost:4000/v1"
    gateway_api_key: SecretStr = SecretStr("sk-thoth-dev")
    gateway_timeout: float = 310  # seconds; just over the gateway's own, so it gives up first
    chat_model: str = "chat-default"
