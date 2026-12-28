"""Content DNA — learns the user's creative style from authorised account data.

Builds a structured, editable profile (niche, voice, hooks, editing, captions,
patterns, experiments) with a confidence score and the evidence behind it.
Heuristic by default; the LLM (when configured) only *writes prose* on top of the
same numbers — it never invents metrics.
"""
from __future__ import annotations

import json
import re
from collections import Counter

from sqlalchemy import select

from ..db import Account, User, Video, ViralDNA, utcnow
from .analytics import latest_snapshot

STOP = set("the a an and or of to in on for with is are was were this that you your it at by from my me i".split())
EDITABLE = [
    "niche", "language", "brand_voice", "hook_style", "audience",
    "caption_style", "voice_pref", "visual_identity", "editing", "captions",
    "voice", "successful_patterns", "underperforming_patterns", "recommended_experiments",
]


def _kw(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z\u0900-\u097F]{3,}", (text or "").lower()) if w not in STOP}


def _evidence_numbers(session, user_id: int) -> dict:
    """Real numbers only: per-video views/engagement/completion from stored snapshots."""
    accounts = session.scalars(select(Account).where(Account.user_id == user_id)).all()
    rows = []
    for acc in accounts:
        for v in session.scalars(select(Video).where(Video.account_id == acc.id)).all():
            s = latest_snapshot(session, v.id)
            if s and s.views:
                rows.append({
                    "title": v.title, "platform": v.platform, "views": s.views,
                    "likes": s.likes, "comments": s.comments, "shares": s.shares, "saves": s.saves,
                    "completion": s.completion_rate, "duration": v.duration_sec,
                    "engagement": (s.likes + s.comments + s.shares + s.saves) / max(s.views, 1),
                    "is_demo": v.is_demo,
                })
    rows.sort(key=lambda r: r["views"], reverse=True)
    return {"rows": rows, "accounts": len(accounts)}


def _patterns(rows: list[dict]) -> tuple[list[str], list[str]]:
    if len(rows) < 4:
        return [], []
    half = max(len(rows) // 2, 2)
    top, bottom = rows[:half], rows[half:]
    kw_top = Counter()
    for r in top:
        for w in _kw(r["title"]):
            kw_top[w] += 1
    top_kw = [w for w, _ in kw_top.most_common(6)]

    def _avg(rs, key):
        vals = [r[key] for r in rs if r.get(key)]
        return round(sum(vals) / len(vals), 2) if vals else 0

    good = []
    if top_kw:
        good.append(f"Titles that work use words like: {', '.join(top_kw)}")
    if _avg(top, "duration"):
        good.append(f"Top performers average {_avg(top, 'duration')}s length")
    good.append(f"Top performers average {round(_avg(top, 'engagement') * 100, 2)}% engagement")
    if _avg(top, "completion"):
        good.append(f"Top performers complete at {round(_avg(top, 'completion') * 100, 1)}%")

    weak = []
    if _avg(bottom, "duration"):
        weak.append(f"Weaker videos average {_avg(bottom, 'duration')}s — compare pacing")
    weak.append(f"Weaker videos average {round(_avg(bottom, 'engagement') * 100, 2)}% engagement")
    if _avg(bottom, "completion"):
        weak.append(f"Weaker videos complete at {round(_avg(bottom, 'completion') * 100, 1)}%")
    return good, weak


def _heuristic_dna(session, user_id: int) -> dict:
    user = session.get(User, user_id)
    ev = _evidence_numbers(session, user_id)
    rows = ev["rows"]
    n = len(rows)

    durations = [r["duration"] for r in rows if r["duration"]]
    avg_dur = round(sum(durations) / len(durations), 1) if durations else 0
    platforms = Counter(r["platform"] for r in rows).most_common(1)
    best_platform = platforms[0][0] if platforms else None

    kw = Counter()
    for r in rows[:10]:
        for w in _kw(r["title"]):
            kw[w] += 1
    top_keywords = [w for w, _ in kw.most_common(10)]

    good, weak = _patterns(rows)
    confidence = round(min(0.92, 0.15 + 0.06 * n + (0.1 if n >= 10 else 0)), 2) if n else 0.0

    niche = (user.niche if user else "") or (" · ".join(top_keywords[:3]) if top_keywords else "")
    lang = (user.language if user else "hinglish") or "hinglish"

    evidence = []
    if n:
        evidence.append({"label": "Videos analysed", "value": str(n), "note": "with at least one views snapshot"})
        evidence.append({"label": "Avg duration", "value": f"{avg_dur}s", "note": "across analysed videos"})
        if best_platform:
            evidence.append({"label": "Best platform", "value": best_platform, "note": "by video count with data"})
        top_views = rows[0]["views"]
        evidence.append({"label": "Top video views", "value": f"{top_views:,}", "note": rows[0]["title"][:60]})
    else:
        evidence.append({"label": "Videos analysed", "value": "0", "note": "connect an account or sync to build DNA"})

    profile = {
        "niche": niche,
        "language": lang,
        "audience": "Your existing followers on connected platforms (evidence-based)." if n else "Not enough data yet.",
        "brand_voice": ("Energetic, direct, Hinglish-first" if lang in ("hinglish", "hi") else "Clear, friendly, direct"),
        "hook_style": "Curiosity + a promise in the first 3 seconds (question or bold claim).",
        "visual_identity": {"palette": ["#8B5CF6", "#22D3EE", "#EC4899"], "composition": "centred text, large type, high contrast"},
        "editing": {"avg_shot_sec": 3.0, "pacing": "fast", "transitions": "fade + zoom punch"},
        "captions": {"style": (user.caption_style if user else "bold_center") or "bold_center", "placement": "bottom safe zone", "animation": "word highlight"},
        "voice": {"pref": (user.voice_pref if user else "natural") or "natural", "speed": 1.0, "language": lang},
        "successful_patterns": good,
        "underperforming_patterns": weak,
        "recommended_experiments": [
            "Try a 15s cut of your best-performing topic",
            "Test a question-style hook vs a bold-claim hook",
            "Add a clear CTA in the last 3 seconds",
        ],
        "top_keywords": top_keywords,
        "confidence": confidence,
        "evidence": evidence,
        "sample_size": n,
        "source": "heuristic",
        "updated_at": utcnow().isoformat(),
    }
    return profile


def _llm_prose(profile: dict) -> dict:
    """Let the LLM polish the prose fields using the same evidence (never new numbers)."""
    from ..providers import llm

    if not llm.is_configured():
        return profile
    try:
        data = llm.complete_json(
            "You are a short-form video style analyst. Using ONLY the provided evidence, write concise style "
            "descriptions. Reply JSON with keys: brand_voice, hook_style, audience, recommended_experiments (array of 3). "
            "Do not invent numbers.",
            json.dumps({"profile": {k: profile[k] for k in ("niche", "language", "successful_patterns", "underperforming_patterns", "evidence")}}),
            max_tokens=500, temperature=0.4,
        )
        if isinstance(data, dict):
            for k in ("brand_voice", "hook_style", "audience"):
                if data.get(k):
                    profile[k] = str(data[k])
            if isinstance(data.get("recommended_experiments"), list) and data["recommended_experiments"]:
                profile["recommended_experiments"] = [str(x) for x in data["recommended_experiments"]][:4]
            profile["source"] = "llm"
    except Exception:  # noqa: BLE001 — keep heuristic prose
        pass
    return profile


def build_dna(session, user_id: int, use_llm: bool = True) -> dict:
    profile = _heuristic_dna(session, user_id)
    if use_llm and profile["sample_size"]:
        profile = _llm_prose(profile)
    row = session.scalar(select(ViralDNA).where(ViralDNA.user_id == user_id))
    if not row:
        row = ViralDNA(user_id=user_id)
        session.add(row)
    row.profile_json = json.dumps(profile, ensure_ascii=False)
    row.updated_at = utcnow()
    session.commit()
    return profile


def get_dna(session, user_id: int) -> dict:
    row = session.scalar(select(ViralDNA).where(ViralDNA.user_id == user_id))
    if not row:
        return build_dna(session, user_id, use_llm=False)
    try:
        profile = json.loads(row.profile_json or "{}")
    except Exception:
        profile = {}
    if not profile or "confidence" not in profile:
        return build_dna(session, user_id, use_llm=False)
    return profile


def update_dna(session, user_id: int, updates: dict) -> dict:
    profile = get_dna(session, user_id)
    for k, v in (updates or {}).items():
        if k in EDITABLE and v is not None:
            profile[k] = v
    profile["edited_at"] = utcnow().isoformat()
    row = session.scalar(select(ViralDNA).where(ViralDNA.user_id == user_id))
    row.profile_json = json.dumps(profile, ensure_ascii=False)
    row.updated_at = utcnow()
    session.commit()
    return profile
