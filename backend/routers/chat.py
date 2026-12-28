"""Conversation history + sending a message to the VIRALMIND assistant."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import ChatMessage, User
from ..deps import get_current_user, get_db
from ..engines import voice as voice_engine

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _out(m: ChatMessage) -> dict:
    return {
        "id": m.id, "role": m.role, "text": m.text,
        "card": json.loads(m.card_json) if m.card_json else None,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("")
def history(user: User = Depends(get_current_user), db: Session = Depends(get_db), limit: int = 100):
    rows = db.scalars(
        select(ChatMessage).where(ChatMessage.user_id == user.id).order_by(ChatMessage.id.desc()).limit(limit)
    ).all()
    return {"messages": [_out(m) for m in reversed(rows)]}


class ChatIn(BaseModel):
    text: str


@router.post("")
def send(body: ChatIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    text = (body.text or "").strip()
    if not text:
        return {"ok": False, "detail": "empty"}
    db.add(ChatMessage(user_id=user.id, role="user", text=text))
    db.commit()
    res = voice_engine.handle_command(db, user, text)
    card = None
    if res["intent"] == "trends" and res["data"].get("trends"):
        card = {"type": "trends", "items": res["data"]["trends"]}
    if res["intent"] == "growth_report" and res["data"]:
        card = {"type": "report", "report": res["data"]}
    db.add(ChatMessage(user_id=user.id, role="assistant", text=res["response"],
                       card_json=json.dumps(card) if card else ""))
    db.commit()
    return {"ok": True, "intent": res["intent"], "response": res["response"], "data": res["data"], "card": card}


@router.delete("")
def clear(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for m in db.scalars(select(ChatMessage).where(ChatMessage.user_id == user.id)).all():
        db.delete(m)
    db.commit()
    return {"ok": True}
