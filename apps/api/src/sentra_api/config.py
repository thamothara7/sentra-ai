"""Runtime configuration for Sentra backend."""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    candidate = Path(__file__).resolve().parents[2] / "data"
    if "site-packages" in candidate.parts or "dist-packages" in candidate.parts:
        return Path.cwd() / "data"
    return candidate


class SentraSettings(BaseSettings):
    """Typed configuration for storage, parser bounds, and provider boundaries."""

    model_config = SettingsConfigDict(env_prefix="SENTRA_", extra="ignore")

    api_access_token: SecretStr | None = Field(default=None, repr=False)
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
    model_api_key: SecretStr | None = Field(default=None, repr=False)
    model_name: str = "sentra-deterministic-council-v1"
    model_timeout_seconds: float = 15.0
    model_max_tokens: int = 600
    auto_seed_demo: bool = False
    auto_seed_prices: bool = False
    cors_origins: str = ""

    @field_validator("model_api_key", mode="before")
    @classmethod
    def validate_model_api_key(cls, value: SecretStr | str | None) -> SecretStr | None:
        if value is None:
            return None
        token = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not token or not token.strip():
            return None
        return SecretStr(token.strip())

    def resolved_model_api_key(self) -> str | None:
        val = self.model_api_key
        if val is None:
            return None
        if isinstance(val, SecretStr):
            return val.get_secret_value()
        return val or None

    @field_validator("api_access_token", mode="before")
    @classmethod
    def validate_api_access_token(cls, value: SecretStr | str | None) -> SecretStr | None:
        if value is None:
            return None
        token = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not token:
            return None
        if len(token) < 32 or any(character.isspace() for character in token):
            raise ValueError("API access tokens must be at least 32 non-whitespace characters")
        return SecretStr(token)

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / self.sqlite_filename

    @property
    def raw_store_dir(self) -> Path:
        return self.data_dir / self.raw_dir_name
