"""Optional AI image generation (OpenAI-compatible images endpoint).

Used for scene visuals.  When not configured the video engine renders clean
ffmpeg title cards instead, so the pipeline still works.
"""
from __future__ import annotations

import base64
from pathlib import Path

import httpx

from ..config import settings


class ImageError(Exception):
    pass


def is_configured() -> bool:
    return settings.capabilities()["image_gen"]


def generate(prompt: str, out_path: Path, size: str = "1024x1536") -> Path:
    if not is_configured():
        raise ImageError("Image generation is not configured (IMAGE_PROVIDER / IMAGE_API_KEY / IMAGE_MODEL).")
    if not settings.image_model:
        raise ImageError("IMAGE_MODEL is not set.")
    base = settings.llm_base_url.rstrip("/")
    if settings.image_provider == "openai":
        base = "https://api.openai.com/v1"
    headers = {"Authorization": f"Bearer {settings.image_api_key}", "Content-Type": "application/json"}
    payload = {"model": settings.image_model, "prompt": prompt[:4000], "size": size, "n": 1}
    try:
        r = httpx.post(f"{base}/images/generations", headers=headers, json=payload, timeout=120)
    except httpx.HTTPError as e:
        raise ImageError(f"Image request failed: {e}") from e
    if r.status_code >= 400:
        raise ImageError(f"Image API {r.status_code}: {r.text[:400]}")
    data = r.json().get("data", [])
    if not data:
        raise ImageError("Image API returned no image")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if data[0].get("b64_json"):
        out_path.write_bytes(base64.b64decode(data[0]["b64_json"]))
    elif data[0].get("url"):
        img = httpx.get(data[0]["url"], timeout=120)
        out_path.write_bytes(img.content)
    else:
        raise ImageError("Image API response had neither b64_json nor url")
    return out_path
