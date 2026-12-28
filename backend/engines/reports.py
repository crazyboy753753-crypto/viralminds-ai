"""Weekly / monthly growth reports (computed from real stored data only)."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from ..db import Account, ContentIdea, Reel, Video, utcnow
from .analytics import latest_snapshot


def _window(days: int):
    return utcnow() - timedelta(days=days)


def build_report(session, user_id: int, days: int = 7) -> dict:
    since = _window(days)
    accounts = session.scalars(select(Account).where(Account.user_id == user_id)).all()
    videos = []
    for acc in accounts:
        for v in session.scalars(select(Video).where(Video.account_id == acc.id)).all():
            if v.published_at and v.published_at >= since:
                s = latest_snapshot(session, v.id)
                if s:
                    videos.append((v, s))

    total_views = sum(s.views for _, s in videos)
    total_likes = sum(s.likes for _, s in videos)
    total_comments = sum(s.comments for _, s in videos)
    total_shares = sum(s.shares for _, s in videos)
    total_saves = sum(s.saves for _, s in videos)

    best = None
    if videos:
        bv, bs = max(videos, key=lambda x: x[1].views)
        best = {"title": bv.title, "views": bs.views, "platform": bv.platform}

    reels = session.scalars(select(Reel).where(Reel.user_id == user_id, Reel.created_at >= since)).all()
    published = [r for r in reels if r.status == "published"]

    ideas = session.scalars(select(ContentIdea).where(ContentIdea.user_id == user_id, ContentIdea.created_at >= since)).all()

    return {
        "period_days": days,
        "since": since.isoformat(),
        "until": utcnow().isoformat(),
        "accounts": len(accounts),
        "videos_considered": len(videos),
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "total_saves": total_saves,
        "engagement_rate": round((total_likes + total_comments + total_shares + total_saves) / max(total_views, 1), 4),
        "best_video": best,
        "reels_created": len(reels),
        "reels_published": len(published),
        "ideas_generated": len(ideas),
        "note": "Computed from stored analytics snapshots only. Zero views means no data was synced yet.",
    }


def weekly(session, user_id: int) -> dict:
    return build_report(session, user_id, 7)


def monthly(session, user_id: int) -> dict:
    return build_report(session, user_id, 30)
