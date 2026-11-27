"""Application settings, read from backend/.env.

This is the only module allowed to name a Gemini model. Everything else asks
`settings.resolved_model` (set at startup by `ai.vertex_client.resolve`).
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "demo"
    demo_mode: bool = True
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173"

    google_application_credentials: str = "../vertex-key.json"
    gcp_project_id: str = ""
    gcp_location: str = "us-central1"
    # Newer Gemini models are often served only from the global endpoint; each model is
    # tried at gcp_location first, then at each of these.
    gcp_location_fallbacks: str = "global"
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_models: str = "gemini-3.7-flash,gemini-3-flash,gemini-2.5-flash"
    vertex_timeout_seconds: int = 90
    vertex_max_retries: int = 2

    data_dir: str = "./data"
    max_upload_mb: int = 20
    session_hours: int = 12
    demo_step_floor_ms: int = 300

    # Runtime state, filled at startup — not read from .env.
    vertex_enabled: bool = Field(default=False, exclude=True)
    vertex_status: str = Field(default="not checked", exclude=True)
    resolved_model: str | None = Field(default=None, exclude=True)
    resolved_project: str | None = Field(default=None, exclude=True)
    resolved_location: str | None = Field(default=None, exclude=True)

    # ---- derived paths -------------------------------------------------
    def _resolve(self, raw: str) -> Path:
        p = Path(raw)
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    @property
    def data_path(self) -> Path:
        return self._resolve(self.data_dir)

    @property
    def credentials_path(self) -> Path:
        return self._resolve(self.google_application_credentials)

    @property
    def model_chain(self) -> list[str]:
        chain = [self.gemini_model]
        chain += [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]
        seen: set[str] = set()
        return [m for m in chain if not (m in seen or seen.add(m))]

    @property
    def location_chain(self) -> list[str]:
        locs = [self.gcp_location] + [x.strip() for x in self.gcp_location_fallbacks.split(",") if x.strip()]
        return list(dict.fromkeys(locs))

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
