"""Text-to-speech and speech-to-text providers.

Sarvam AI (Bulbul TTS / Saaras STT) is wired up because it handles Hindi, English
and Hinglish well.  ElevenLabs is supported for TTS.  If nothing is configured we
raise NotConfigured so the pipeline can degrade honestly (browser speechSynthesis
for the chat assistant, no voiceover track for reels).
"""
from __future__ import annotations

import base64
from pathlib import Path

import httpx

from ..config import settings


class SpeechError(Exception):
    pass


class SpeechNotConfigured(SpeechError):
    pass


def tts_configured() -> bool:
    return settings.capabilities()["tts"]


def stt_configured() -> bool:
    return settings.capabilities()["stt"]


def _sarvam_tts(text: str, out_path: Path, language: str = "hi-IN") -> Path:
    payload = {
        "text": text[:2500],
        "language_code": language,
        "model": settings.tts_model or "bulbul:v3",
        "speaker": settings.tts_voice or "shubh",
        "output_audio_codec": "mp3",
        "pace": 1.0,
    }
    headers = {"api-subscription-key": settings.tts_api_key, "Content-Type": "application/json"}
    try:
        r = httpx.post("https://api.sarvam.ai/text-to-speech", headers=headers, json=payload, timeout=120)
    except httpx.HTTPError as e:
        raise SpeechError(f"Sarvam TTS request failed: {e}") from e
    if r.status_code >= 400:
        raise SpeechError(f"Sarvam TTS {r.status_code}: {r.text[:400]}")
    data = r.json()
    audios = data.get("audios") or []
    if not audios:
        raise SpeechError("Sarvam TTS returned no audio")
    raw = b"".join(base64.b64decode(a) for a in audios)
    out_path.write_bytes(raw)
    return out_path


def _elevenlabs_tts(text: str, out_path: Path) -> Path:
    if not settings.tts_voice:
        raise SpeechNotConfigured("TTS_VOICE (ElevenLabs voice id) is not set")
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{settings.tts_voice}"
    headers = {"xi-api-key": settings.tts_api_key, "Content-Type": "application/json"}
    payload = {"text": text[:5000], "model_id": settings.tts_model or "eleven_multilingual_v2"}
    try:
        r = httpx.post(url, headers=headers, json=payload, timeout=120)
    except httpx.HTTPError as e:
        raise SpeechError(f"ElevenLabs TTS request failed: {e}") from e
    if r.status_code >= 400:
        raise SpeechError(f"ElevenLabs TTS {r.status_code}: {r.text[:400]}")
    out_path.write_bytes(r.content)
    return out_path


def synthesize(text: str, out_path: Path, language: str = "hi-IN") -> Path:
    """Write a spoken-audio file to out_path. Raises SpeechNotConfigured if no TTS."""
    if not tts_configured():
        raise SpeechNotConfigured(
            "TTS is not configured. Set TTS_PROVIDER, TTS_API_KEY (and TTS_VOICE for ElevenLabs)."
        )
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if settings.tts_provider == "sarvam":
        return _sarvam_tts(text, out_path, language=language)
    if settings.tts_provider == "elevenlabs":
        return _elevenlabs_tts(text, out_path)
    raise SpeechNotConfigured(f"Unknown TTS provider '{settings.tts_provider}'")


def transcribe(audio_path: Path, language: str = "unknown") -> dict:
    """Speech-to-text via Sarvam Saaras. Returns {transcript, language_code}."""
    if not stt_configured():
        raise SpeechNotConfigured("STT is not configured. Set STT_PROVIDER and STT_API_KEY.")
    if settings.stt_provider != "sarvam":
        raise SpeechNotConfigured(f"Unknown STT provider '{settings.stt_provider}'")
    headers = {"api-subscription-key": settings.stt_api_key}
    files = {"file": (Path(audio_path).name, Path(audio_path).read_bytes(), "audio/mpeg")}
    data = {"model": "saaras:v4", "mode": "transcribe"}
    if language and language != "unknown":
        data["language_code"] = language
    try:
        r = httpx.post(
            "https://api.sarvam.ai/speech-to-text", headers=headers, files=files, data=data, timeout=120
        )
    except httpx.HTTPError as e:
        raise SpeechError(f"Sarvam STT request failed: {e}") from e
    if r.status_code >= 400:
        raise SpeechError(f"Sarvam STT {r.status_code}: {r.text[:400]}")
    j = r.json()
    return {"transcript": j.get("transcript", ""), "language_code": j.get("language_code", "")}
