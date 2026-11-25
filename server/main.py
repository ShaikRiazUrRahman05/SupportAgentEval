"""SupportAgentEval API (FastAPI): routes under /api. `asgi.py` at the repo root adds the built frontend
and is what Vercel runs.

Local:  make app-api   (uvicorn on :3001; SQLite in ./local.db; DEMO_PROVIDER=mock to work without a Groq key)
"""
from __future__ import annotations

from fastapi import Depends, FastAPI

from server.config import Settings, get_settings
from server.db import Database
from server.deps import require_json
from server.routes import auth, stats, tickets


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="SupportAgentEval API", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.settings = settings
    app.state.db = Database(settings.database_url)
    app.state.db.create_all()

    @app.get("/api/health")
    def health():
        return {"ok": True}

    json_writes = [Depends(require_json)]
    app.include_router(auth.router, prefix="/api/auth", tags=["auth"], dependencies=json_writes)
    app.include_router(tickets.router, prefix="/api/tickets", tags=["tickets"], dependencies=json_writes)
    app.include_router(stats.router, prefix="/api/stats", tags=["stats"])
    return app
