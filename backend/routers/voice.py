"""Voice assistant routes: command, TTS, STT."""
from __future__ import annotations

import hashlib
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import MEDIA_DIR
from ..db import User
from ..deps import get_current_user, get_db
from ..engines import voice as voice_engine
from ..providers import tts as tts_provider

router = APIRouter(prefix="/api/voice", tags=["voice"])


class CommandIn(BaseModel):
    text: str


@router.post("/command")
def voice_command(body: CommandIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not body.text.strip():
        raise HTTPException(400, "Empty command")
    return voice_engine.handle_command(db, user, body.text)


class TtsIn(BaseModel):
    text: str
    language: str = ""


@router.post("/tts")
def voice_tts(body: TtsIn, user: User = Depends(get_current_user)):
    if not tts_provider.tts_configured():
        raise HTTPException(
            501,
            "Server TTS is not configured (TTS_PROVIDER/TTS_API_KEY). The browser will use its built-in speechSynthesis instead.",
        )
    lang = body.language or ("hi-IN" if any("\u0900" <= ch <= "\u097f" for ch in body.text) else "en-IN")
    key = hashlib.sha256((body.text + lang).encode()).hexdigest()[:16]
    out = MEDIA_DIR / "audio" / f"tts_{key}.mp3"
    if not out.exists():
        try:
            tts_provider.synthesize(body.text, out, language=lang)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"TTS failed: {e}")
    return {"url": f"/media/audio/{out.name}"}


@router.post("/stt")
async def voice_stt(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    if not tts_provider.stt_configured():
        raise HTTPException(
            501,
            "Server STT is not configured (STT_PROVIDER/STT_API_KEY). Use the browser's Web Speech API instead.",
        )
    tmp = MEDIA_DIR / "audio" / f"upload_{file.filename or 'audio'}"
    tmp.write_bytes(await file.read())
    try:
        return tts_provider.transcribe(tmp)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"STT failed: {e}")
