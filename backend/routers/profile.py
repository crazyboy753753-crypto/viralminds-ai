"""User profile / onboarding routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import User
from ..deps import get_current_user, get_db

router = APIRouter(prefix="/api/profile", tags=["profile"])

FIELDS = ["language", "niche", "brand_name", "default_duration", "default_aspect",
          "caption_style", "voice_pref", "theme", "onboarding_done", "name"]


def _out(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.name,
        "language": u.language, "niche": u.niche, "brand_name": u.brand_name,
        "default_duration": u.default_duration, "default_aspect": u.default_aspect,
        "caption_style": u.caption_style, "voice_pref": u.voice_pref,
        "onboarding_done": bool(u.onboarding_done), "theme": u.theme, "timezone": u.timezone,
    }


@router.get("")
def get_profile(user: User = Depends(get_current_user)):
    return _out(user)


class ProfileIn(BaseModel):
    language: str | None = None
    niche: str | None = None
    brand_name: str | None = None
    default_duration: int | None = None
    default_aspect: str | None = None
    caption_style: str | None = None
    voice_pref: str | None = None
    theme: str | None = None
    onboarding_done: bool | None = None
    name: str | None = None


@router.put("")
def put_profile(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for k in FIELDS:
        v = getattr(body, k, None)
        if v is not None:
            setattr(user, k, v)
    db.commit()
    return _out(user)


@router.post("/onboarding-complete")
def onboarding_complete(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.onboarding_done = True
    db.commit()
    return {"ok": True, "profile": _out(user)}
