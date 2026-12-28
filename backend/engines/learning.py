"""Continuous learning: update the Viral DNA profile and compare predictions to results."""
from __future__ import annotations

import json
import re
from collections import Counter

from sqlalchemy import select

from ..db import Account, ContentIdea, PublishJob, Reel, Video, ViralDNA, utcnow
from .analytics import latest_snapshot

STOP = set("the a an and or of to in on for with is are was were this that you your it at by from my me i".split())


def _kw(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z\u0900-\u097F]{3,}", (text or "").lower()) if w not in STOP}


def update_viral_dna(session, user_id: int) -> dict:
    """Aggregate what has worked for this user into a reusable profile."""
    accounts = session.scalars(select(Account).where(Account.user_id == user_id)).all()
    rows = []
    for acc in accounts:
        for v in session.scalars(select(Video).where(Video.account_id == acc.id)).all():
            s = latest_snapshot(session, v.id)
            if s and s.views:
                eng = (s.likes + s.comments + s.shares + s.saves) / max(s.views, 1)
                rows.append({"title": v.title, "views": s.views, "platform": v.platform,
                             "engagement": eng, "completion": s.completion_rate, "duration": v.duration_sec})
    rows.sort(key=lambda r: r["views"], reverse=True)
    top = rows[:10]

    kw = Counter()
    for r in top:
        for w in _kw(r["title"]):
            kw[w] += 1

    profile = {
        "top_keywords": [w for w, _ in kw.most_common(12)],
        "top_titles": [r["title"] for r in top[:5]],
        "best_platform": Counter(r["platform"] for r in top).most_common(1)[0][0] if top else None,
        "avg_duration_top": round(sum(r["duration"] for r in top if r["duration"]) / max(len([r for r in top if r["duration"]]), 1), 1),
        "avg_engagement_top": round(sum(r["engagement"] for r in top) / len(top), 4) if top else 0,
        "avg_completion_top": round(sum(r["completion"] for r in top) / len(top), 3) if top else 0,
        "sample_size": len(rows),
        "updated_at": utcnow().isoformat(),
    }
    row = session.scalar(select(ViralDNA).where(ViralDNA.user_id == user_id))
    if not row:
        row = ViralDNA(user_id=user_id)
        session.add(row)
    row.profile_json = json.dumps(profile, ensure_ascii=False)
    row.updated_at = utcnow()
    session.commit()
    return profile


def get_viral_dna(session, user_id: int) -> dict:
    row = session.scalar(select(ViralDNA).where(ViralDNA.user_id == user_id))
    if not row:
        return update_viral_dna(session, user_id)
    profile = json.loads(row.profile_json or "{}")
    if not profile.get("sample_size"):
        # stale empty profile (e.g. computed before any data was synced) → recompute
        return update_viral_dna(session, user_id)
    return profile


def performance_vs_prediction(session, reel: Reel) -> dict | None:
    """Compare the idea's predicted viral_potential with the published video's real scores."""
    from .viral import compute_scores

    job = None
    for p in session.scalars(select(PublishJob).where(PublishJob.reel_id == reel.id)).all():
        if p.status == "published" and p.external_post_id:
            job = p
            break
    if not job:
        return None
    video = session.scalar(select(Video).where(Video.external_id == job.external_post_id))
    if not video:
        return None
    snap = latest_snapshot(session, video.id)
    if not snap:
        return None
    scores = compute_scores(snap, video)
    predicted = None
    if reel.idea_id:
        idea = session.get(ContentIdea, reel.idea_id)
        predicted = idea.viral_potential if idea else None
    return {
        "reel_id": reel.id,
        "platform": job.platform,
        "predicted_viral_potential": predicted,
        "actual_overall_score": scores.get("overall"),
        "actual_views": snap.views,
        "actual_completion": scores.get("completion_rate"),
        "actual_engagement": scores.get("engagement_rate"),
        "gap": round((scores.get("overall") or 0) - (predicted or 0), 1) if predicted is not None else None,
    }
