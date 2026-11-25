"""Request dependencies: database session, settings, and the signed-in user."""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from server.config import Settings
from server.models import User
from server.security import COOKIE, read_token


def require_json(request: Request) -> None:
    """State-changing requests must be JSON. With SameSite=Lax cookies this blocks cross-site form posts (CSRF):
    a page on another site can't send application/json to this origin without a CORS preflight, which we never allow."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and \
            "application/json" not in (request.headers.get("content-type") or ""):
        raise HTTPException(status_code=415, detail="Send JSON.")


def get_db(request: Request) -> Iterator[Session]:
    yield from request.app.state.db.session()


def get_cfg(request: Request) -> Settings:
    return request.app.state.settings


def current_user(request: Request, db: Session = Depends(get_db), cfg: Settings = Depends(get_cfg)) -> User:
    token = request.cookies.get(COOKIE)
    uid = read_token(token, cfg.jwt_secret) if token else None
    user = db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return user
