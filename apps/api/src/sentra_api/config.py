"""Runtime configuration for Sentra backend."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data"


class SentraSettings(BaseSettings):
    """Typed configuration for storage, parser bounds, and provider boundaries."""

    model_config = SettingsConfigDict(env_prefix="SENTRA_", extra="ignore")

    data_dir: Path = Field(default_factory=_default_data_dir)
    sqlite_filename: str = "sentra.db"
    raw_dir_name: str = "raw"
    max_import_bytes: int = 25 * 1024 * 1024
    provider_timeout_seconds: float = 10.0
    provider_max_retries: int = 1
    sec_user_agent: str | None = None
    allowed_remote_hosts: tuple[str, ...] = (
        "data.sec.gov",
        "www.sec.gov",
        "rbi.org.in",
        "www.rbi.org.in",
        "www.data.gov.in",
    )
    allow_unlisted_remote_hosts: bool = False
    model_provider: str = "deterministic_fixture"
    model_base_url: str | None = None
    model_api_key: str | None = None
    model_name: str = "sentra-deterministic-council-v1"
    model_timeout_seconds: float = 15.0
    model_max_tokens: int = 600
    auto_seed_demo: bool = False
    auto_seed_prices: bool = False
    cors_origins: str = ""

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / self.sqlite_filename

    @property
    def raw_store_dir(self) -> Path:
        return self.data_dir / self.raw_dir_name
