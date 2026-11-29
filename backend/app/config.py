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

    # ---------------------------------------------------------------- national console
    # Keep the shared X-Admin-Pin working (mapped to a built-in super admin) so the existing admin UI keeps working.
    legacy_pin_enabled: bool = True
    # Geography, departments, offices and demo accounts are seeded on startup when seed_on_startup is true.
    # This one adds ~300 simulated complaints on top (idempotent by seed key).
    seed_demo_complaints: bool = True
    demo_accounts_file: str = str(BACKEND_DIR / "data" / ".demo_accounts")
    # Show the demo logins (simulated accounts only) on the console sign-in page, so a reviewer can sign in with
    # one click. Off by default; docker-compose.yml turns it on. Keep it off on any public deployment.
    show_demo_logins: bool = False
    # Optional: your own mobile, set on every named demo officer so masked-call / reminder tests ring YOUR phone.
    # Unset = demo officers have no phone and calls are refused with a readable reason.
    demo_officer_phone: str | None = None
    # Console sessions (server-side, HttpOnly cookie).
    session_cookie_name: str = "ss_session"
    session_cookie_secure: bool = False  # set true behind HTTPS
    session_idle_hours: int = 12
    session_absolute_days: int = 7
    login_max_failures: int = 5
    login_lock_minutes: int = 15

    # Citizen phone numbers: AES-GCM key (urlsafe base64 of 32 bytes). Unset = generated into phone_key_file.
    phone_encryption_key: str | None = None
    phone_key_file: str = str(BACKEND_DIR / "data" / ".phone_key")

    # Voice tools (voice agents) authenticate with X-Shikayat-Key. Unset = generated into voice_api_key_file.
    shikayat_voice_api_key: str | None = None
    voice_api_key_file: str = str(BACKEND_DIR / "data" / ".voice_api_key")
    # Voice platform post-call webhook shared secret (header X-Shikayat-Webhook-Secret). Unset = generated into the file.
    voice_webhook_secret: str | None = None
    voice_webhook_secret_file: str = str(BACKEND_DIR / "data" / ".voice_webhook_secret")

    # Outbound voice calling. Any of these unset = outbound calls are recorded as "not_sent" with the reason.
    voice_api_base: str = ""  # the voice platform's REST base URL; empty = outbound calls and call sync stay off
    voice_api_key: str | None = None
    voice_from_number: str | None = None
    voice_officer_connect_agent_id: str | None = None
    voice_officer_followup_agent_id: str | None = None
    voice_citizen_update_agent_id: str | None = None
    voice_timeout_seconds: float = 10.0
    # Inbound Citizen Line agent (only needed by the call sync below).
    voice_citizen_line_agent_id: str | None = None
    # Pull sync: fetch finished calls (transcript, recording, analysis) from the voice platform's API, so call data arrives
    # even before the webhook has a public URL. Runs only when VOICE_API_KEY and at least one agent id are set.
    call_sync_enabled: bool = True
    call_sync_interval_seconds: int = 300
    call_sync_lookback_days: int = 3
    # Import a call only after the voice platform has had time to finish its post-call analysis.
    call_sync_min_age_minutes: int = 3
    # Public base URL of this API, sent to the voice platform as callback_url (optional).
    public_api_base: str | None = None

    # Follow-up engine (asyncio task in the app lifespan).
    followup_scheduler_enabled: bool = True
    followup_interval_seconds: int = 60
    followup_stale_hours: int = 72
    followup_batch_limit: int = 500

    # Masked calling limits (02 §5.3).
    call_window_start_hour_ist: int = 9
    call_window_end_hour_ist: int = 20
    calls_per_complaint_per_day: int = 3
    calls_per_officer_per_day: int = 30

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
