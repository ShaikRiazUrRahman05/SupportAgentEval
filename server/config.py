"""Settings from environment variables (and .env locally). Nothing secret is hard-coded."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from src.llm.client import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(str(ROOT / ".env"))


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_secret: str
    cookie_secure: bool
    llm_provider: str | None          # None = Groq (configs/default.yaml); "mock" for local UI work and tests
    daily_triage_limit: int           # live model calls per normal account per day
    demo_daily_triage_limit: int      # ... per demo account
    demo_ttl_hours: int               # demo accounts are deleted after this


def get_settings() -> Settings:
    url = os.environ.get("DATABASE_URL", f"sqlite:///{ROOT / 'local.db'}")
    if url.startswith("postgres://"):          # Neon/Heroku style URLs
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        if os.environ.get("VERCEL"):
            raise RuntimeError("JWT_SECRET must be set in production")
        secret = "dev-only-" + secrets.token_hex(16)   # local runs: sessions reset on restart
    return Settings(
        database_url=url,
        jwt_secret=secret,
        cookie_secure=bool(os.environ.get("VERCEL")),
        llm_provider=os.environ.get("DEMO_PROVIDER") or None,
        daily_triage_limit=int(os.environ.get("DAILY_TRIAGE_LIMIT", "25")),
        demo_daily_triage_limit=int(os.environ.get("DEMO_DAILY_TRIAGE_LIMIT", "8")),
        demo_ttl_hours=int(os.environ.get("DEMO_TTL_HOURS", "24")),
    )
