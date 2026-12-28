"""Music selection engine.

There is no public API that exposes Instagram's in-app trending audio catalogue, and
embedding a copyrighted song into a generated file is not allowed.  So this engine
does the honest thing:

  • If you put your own licensed tracks in media/music/ with a catalog.json
    (name, artist, license, mood, bpm, file) it picks the best-fitting one and
    embeds it.
  • Otherwise it recommends the right mood / section and tells you to add the
    audio from the platform's own licensed music library when you publish.

It always reports the licence status so the Quality Inspector can flag risks.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..config import MEDIA_DIR

MUSIC_DIR = MEDIA_DIR / "music"
MUSIC_DIR.mkdir(parents=True, exist_ok=True)
CATALOG_PATH = MUSIC_DIR / "catalog.json"

MOOD_KEYWORDS = {
    "energetic": ["fast", "upbeat", "punch", "speed", "challenge", "dance"],
    "suspense": ["mystery", "horror", "secret", "twist", "dark", "scary", "crime"],
    "emotional": ["story", "heart", "family", "sad", "inspire", "journey"],
    "calm": ["tips", "how", "explain", "tutorial", "review", "calm", "relax"],
    "funny": ["funny", "comedy", "fail", "meme", "prank"],
}


def load_catalog() -> list[dict]:
    if not CATALOG_PATH.exists():
        return []
    try:
        data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("tracks", [])
    except Exception:
        return []


def detect_mood(text: str) -> str:
    t = (text or "").lower()
    best, best_hits = "calm", 0
    for mood, words in MOOD_KEYWORDS.items():
        hits = sum(1 for w in words if w in t)
        if hits > best_hits:
            best, best_hits = mood, hits
    return best


def recommend(topic: str, platform: str = "instagram", audience_affinity: dict | None = None) -> dict:
    """Pick a track from the local licensed catalog, or return in-app guidance."""
    mood = detect_mood(topic)
    catalog = load_catalog()
    audience_affinity = audience_affinity or {}

    scored = []
    for t in catalog:
        score = 0.0
        if t.get("mood", "").lower() == mood:
            score += 50
        if t.get("platforms") and platform in t["platforms"]:
            score += 10
        if t.get("license") in ("royalty_free", "cc0", "platform_licensed", "owned"):
            score += 25
        elif t.get("license") in ("copyrighted", "unknown"):
            score -= 40
        score += float(audience_affinity.get(t.get("mood", ""), 0)) * 10
        scored.append((score, t))
    scored.sort(key=lambda x: x[0], reverse=True)

    if scored and scored[0][0] > 0 and scored[0][1].get("file"):
        t = scored[0][1]
        return {
            "mode": "embedded",
            "mood": mood,
            "track": t.get("name", ""),
            "artist": t.get("artist", ""),
            "license": t.get("license", "unknown"),
            "file": t.get("file", ""),
            "bpm": t.get("bpm", 0),
            "why": f"Matches '{mood}' mood, licence is {t.get('license','unknown')}, and it's in your licensed catalog.",
            "embed": True,
        }

    return {
        "mode": "in_app_audio",
        "mood": mood,
        "track": "",
        "license": "platform_licensed",
        "embed": False,
        "why": (
            f"No local licensed track matched '{mood}'. Recommended approach: publish with the video's own "
            f"voiceover and add a trending audio from the platform's licensed music library at upload time."
        ),
        "guidance": {
            "instagram": "In the Reels editor tap 'Add audio' → search the recommended mood → choose a track marked 'Original audio' or from the licensed library.",
            "youtube": "YouTube Studio → Audio library → filter by mood and pick a track marked 'No attribution required'.",
            "facebook": "Reels composer → Music → choose from Meta's licensed Sound Collection.",
        }.get(platform, "Use the platform's licensed music library."),
    }
