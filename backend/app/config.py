"""Application settings, loaded from environment variables or a .env file.

Every setting has a safe default so the app starts with no configuration and no API keys.
"""

from functools import lru_cache
from ipaddress import IPv4Network, IPv6Network, ip_network
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Shikayat Saathi"
    app_version: str = "0.1.0"

    # SQLite file path. Relative paths resolve against the backend/ directory.
    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'shikayat.db'}"

    # "mock" is the only provider for now. It needs no API key.
    ai_provider: str = "mock"

    # Admin console PIN (prototype authentication). Not set = a random PIN is generated and saved to
    # admin_pin_file on first start (see app/admin_pin.py). No PIN is committed to the repository.
    admin_pin: str | None = None
    admin_pin_file: str = str(BACKEND_DIR / "data" / ".admin_pin")

    # Reverse proxies whose X-Forwarded-For header is trusted (comma-separated IPs or CIDRs).
    # Empty = never trust it; the TCP peer address identifies the client.
    trusted_proxies: str = ""

    # Insert sample complaints on startup (idempotent).
    seed_on_startup: bool = True

    # Comma-separated list of allowed browser origins.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def trusted_proxy_networks(self) -> list[IPv4Network | IPv6Network]:
        return [ip_network(p.strip(), strict=False) for p in self.trusted_proxies.split(",") if p.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
