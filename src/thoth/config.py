from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App configuration, read from THOTH_* environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_prefix="THOTH_", env_file=".env", extra="ignore")

    environment: str = "dev"
    log_level: str = "info"
