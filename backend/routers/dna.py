"""Content DNA routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import User
from ..deps import get_current_user, get_db
from ..engines import dna

router = APIRouter(prefix="/api/dna", tags=["dna"])


@router.get("")
def get_dna(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"dna": dna.get_dna(db, user.id)}


@router.post("/rebuild")
def rebuild(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"dna": dna.build_dna(db, user.id)}


class DnaIn(BaseModel):
    niche: str | None = None
    language: str | None = None
    brand_voice: str | None = None
    hook_style: str | None = None
    audience: str | None = None
    caption_style: str | None = None
    voice_pref: str | None = None
    visual_identity: dict | None = None
    editing: dict | None = None
    captions: dict | None = None
    voice: dict | None = None
    successful_patterns: list | None = None
    underperforming_patterns: list | None = None
    recommended_experiments: list | None = None


@router.put("")
def put_dna(body: DnaIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"dna": dna.update_dna(db, user.id, body.model_dump(exclude_none=True))}
