"""Auth routes: register, login, logout, me."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import User
from ..deps import get_current_user, get_db
from ..security import (
    SESSION_COOKIE, SESSION_MAX_AGE, hash_password, make_session_token, verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: str
    password: str
    name: str = ""


class LoginIn(BaseModel):
    email: str
    password: str


def _set_cookie(resp: Response, user_id: int) -> None:
    resp.set_cookie(
        key=SESSION_COOKIE, value=make_session_token(user_id), max_age=SESSION_MAX_AGE,
        httponly=True, samesite="lax", path="/",
    )


@router.post("/register")
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(400, "Valid email required")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(400, "Email already registered")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    _set_cookie(response, user.id)
    return {"ok": True, "user": {"id": user.id, "email": user.email, "name": user.name}}


@router.post("/login")
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    _set_cookie(response, user.id)
    return {"ok": True, "user": {"id": user.id, "email": user.email, "name": user.name}}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "name": user.name, "timezone": user.timezone}


@router.post("/demo")
def demo_login(response: Response, db: Session = Depends(get_db)):
    """One-click demo: creates/uses a demo user, seeds clearly-labelled sample data."""
    if not settings.demo_mode:
        raise HTTPException(400, "DEMO_MODE off hai. .env me DEMO_MODE=true karke restart karo.")
    email = "demo@viralmind.local"
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        user = User(email=email, name="Demo User",
                    password_hash=hash_password(secrets.token_urlsafe(24)), is_demo=True)
        db.add(user)
        db.commit()
    from ..demo import seed_demo
    seed_demo(db, user)
    _set_cookie(response, user.id)
    return {"ok": True, "user": {"id": user.id, "email": user.email, "name": user.name}}


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: PasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    if len(body.new_password) < 6:
        raise HTTPException(400, "New password must be at least 6 characters")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True}
