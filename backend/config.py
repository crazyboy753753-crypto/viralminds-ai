"""VIRALMIND AI — configuration.

Everything is read from the environment (with a tiny .env loader so the app
works without extra packages).  Missing credentials are not fatal: each
integration reports itself as "not configured" instead of faking data.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = BASE_DIR / "backend"
FRONTEND_DIR = BASE_DIR / "frontend"
MEDIA_DIR = Path(os.environ.get("VIRALMIND_MEDIA_DIR", str(BASE_DIR / "media")))
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "reels").mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "thumbs").mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "audio").mkdir(parents=True, exist_ok=True)
(MEDIA_DIR / "images").mkdir(parents=True, exist_ok=True)


def _load_dotenv() -> None:
    """Minimal .env loader (KEY=VALUE lines). Does not override real env."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    secret_key: str = os.environ.get("SECRET_KEY", "dev-insecure-secret-change-me")
    database_url: str = os.environ.get("DATABASE_URL", f"sqlite:///{BASE_DIR / 'viralmind.db'}")
    app_base_url: str = os.environ.get("APP_BASE_URL", "http://localhost:8000")
    timezone: str = os.environ.get("TIMEZONE", "Asia/Kolkata")
    demo_mode: bool = _bool("DEMO_MODE", False)

    # LLM
    llm_provider: str = os.environ.get("LLM_PROVIDER", "none").lower()
    llm_api_key: str = os.environ.get("LLM_API_KEY", "")
    llm_model: str = os.environ.get("LLM_MODEL", "")
    llm_base_url: str = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")

    # TTS / STT
    tts_provider: str = os.environ.get("TTS_PROVIDER", "none").lower()
    tts_api_key: str = os.environ.get("TTS_API_KEY", "")
    tts_voice: str = os.environ.get("TTS_VOICE", "")
    tts_model: str = os.environ.get("TTS_MODEL", "")
    stt_provider: str = os.environ.get("STT_PROVIDER", "none").lower()
    stt_api_key: str = os.environ.get("STT_API_KEY", "")

    # Google / YouTube
    google_client_id: str = os.environ.get("GOOGLE_CLIENT_ID", "")
    google_client_secret: str = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    google_redirect_uri: str = os.environ.get(
        "GOOGLE_REDIRECT_URI", "http://localhost:8000/api/accounts/oauth/google/callback"
    )
    youtube_api_key: str = os.environ.get("YOUTUBE_API_KEY", "")

    # Meta
    meta_app_id: str = os.environ.get("META_APP_ID", "")
    meta_app_secret: str = os.environ.get("META_APP_SECRET", "")
    meta_redirect_uri: str = os.environ.get(
        "META_REDIRECT_URI", "http://localhost:8000/api/accounts/oauth/meta/callback"
    )

    # Image gen
    image_provider: str = os.environ.get("IMAGE_PROVIDER", "none").lower()
    image_api_key: str = os.environ.get("IMAGE_API_KEY", "")
    image_model: str = os.environ.get("IMAGE_MODEL", "")

    notify_webhook_url: str = os.environ.get("NOTIFY_WEBHOOK_URL", "")
    cron_token: str = os.environ.get("CRON_TOKEN", "")

    # ── capability reporting ─────────────────────────────────────────────
    def capabilities(self) -> dict:
        return {
            "llm": self.llm_provider not in ("", "none") and bool(self.llm_api_key),
            "tts": self.tts_provider not in ("", "none") and bool(self.tts_api_key),
            "stt": self.stt_provider not in ("", "none") and bool(self.stt_api_key),
            "youtube_oauth": bool(self.google_client_id and self.google_client_secret),
            "youtube_api_key": bool(self.youtube_api_key),
            "meta_oauth": bool(self.meta_app_id and self.meta_app_secret),
            "image_gen": self.image_provider not in ("", "none") and bool(self.image_api_key),
            "notify_webhook": bool(self.notify_webhook_url),
            "cron_token": bool(self.cron_token),
            "demo_mode": self.demo_mode,
        }


settings = Settings()
