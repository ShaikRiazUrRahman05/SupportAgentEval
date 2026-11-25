"""Sign up, sign in, sign out, current user, and one-click demo accounts."""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from server.config import Settings
from server.deps import current_user, get_cfg, get_db
from server.models import User
from server.security import COOKIE, SESSION_DAYS, hash_password, make_token, verify_password
from server.services import load_samples

router = APIRouter()
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    is_demo: bool


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, name=u.name, email=u.email, is_demo=u.is_demo)


def _sign_in(resp: Response, user: User, cfg: Settings) -> None:
    resp.set_cookie(COOKIE, make_token(user.id, cfg.jwt_secret), max_age=SESSION_DAYS * 86400,
                    httponly=True, secure=cfg.cookie_secure, samesite="lax", path="/")


@router.post("/signup", response_model=UserOut, status_code=201)
def signup(body: SignupIn, resp: Response, db: Session = Depends(get_db), cfg: Settings = Depends(get_cfg)):
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    _sign_in(resp, user, cfg)
    return _out(user)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, resp: Response, db: Session = Depends(get_db), cfg: Settings = Depends(get_cfg)):
    user = db.scalar(select(User).where(User.email == body.email.strip().lower(), User.is_demo.is_(False)))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "That email and password don't match.")
    _sign_in(resp, user, cfg)
    return _out(user)


@router.post("/logout", status_code=204)
def logout(resp: Response):
    resp.delete_cookie(COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return _out(user)


@router.post("/demo", response_model=UserOut, status_code=201)
def demo(resp: Response, db: Session = Depends(get_db), cfg: Settings = Depends(get_cfg)):
    """A private, throwaway account with sample tickets. Old demo accounts are cleaned up here."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=cfg.demo_ttl_hours)
    db.execute(delete(User).where(User.is_demo.is_(True), User.created_at < cutoff))
    if (db.scalar(select(func.count()).select_from(User).where(User.is_demo.is_(True))) or 0) > 2000:
        raise HTTPException(503, "Too many demo sessions right now. Try again later.")
    tag = secrets.token_hex(4)
    user = User(email=f"demo-{tag}@demo.local", name="Demo agent", is_demo=True,
                password_hash=hash_password(secrets.token_urlsafe(16)))
    db.add(user)
    db.flush()
    load_samples(db, user)
    db.commit()
    _sign_in(resp, user, cfg)
    return _out(user)
