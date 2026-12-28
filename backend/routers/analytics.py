"""Analytics overview, content calendar, CSV report export."""
from __future__ import annotations

import csv
import io
import json
from datetime import timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Account, Approval, FollowerSnapshot, Reel, User, Video, utcnow
from ..deps import get_current_user, get_db
from ..engines import dna as dna_engine, reports
from ..engines.analytics import latest_snapshot

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics/overview")
def overview(days: int = 30, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    accounts = db.scalars(select(Account).where(Account.user_id == user.id)).all()
    rows = []
    for acc in accounts:
        for v in db.scalars(select(Video).where(Video.account_id == acc.id)).all():
            s = latest_snapshot(db, v.id)
            if s:
                rows.append({
                    "video_id": v.id, "title": v.title, "platform": v.platform,
                    "views": s.views, "likes": s.likes, "comments": s.comments,
                    "shares": s.shares, "saves": s.saves, "completion": s.completion_rate,
                    "is_demo": v.is_demo,
                    "engagement": round((s.likes + s.comments + s.shares + s.saves) / max(s.views, 1), 4),
                })
    total_views = sum(r["views"] for r in rows)
    total_eng = sum(r["likes"] + r["comments"] + r["shares"] + r["saves"] for r in rows)
    platforms = {}
    for r in rows:
        p = platforms.setdefault(r["platform"], {"platform": r["platform"], "videos": 0, "views": 0, "engagement": 0.0})
        p["videos"] += 1
        p["views"] += r["views"]
        p["engagement"] += r["engagement"]
    for p in platforms.values():
        p["engagement"] = round(p["engagement"] / max(p["videos"], 1), 4)

    followers = sum((a.meta.get("subscribers") or a.meta.get("followers") or 0) for a in accounts)
    since = utcnow() - timedelta(days=days)
    snaps = db.scalars(
        select(FollowerSnapshot).where(FollowerSnapshot.account_id.in_([a.id for a in accounts] or [-1]),
                                       FollowerSnapshot.captured_at >= since)
        .order_by(FollowerSnapshot.captured_at.asc())
    ).all()
    by_day = {}
    for s in snaps:
        day = s.captured_at.date().isoformat()
        by_day[day] = by_day.get(day, 0) + s.followers
    follower_series = [{"t": k, "followers": v} for k, v in sorted(by_day.items())]

    top = sorted(rows, key=lambda r: r["views"], reverse=True)[:5]
    weak = sorted(rows, key=lambda r: r["views"])[:3]
    d = dna_engine.get_dna(db, user.id)

    return {
        "has_data": bool(rows),
        "totals": {
            "videos": len(rows), "views": total_views, "followers": followers,
            "engagement_rate": round(total_eng / max(total_views, 1), 4),
            "avg_completion": round(sum(r["completion"] for r in rows) / max(len(rows), 1), 3),
        },
        "platforms": list(platforms.values()),
        "top_videos": top,
        "weak_videos": weak,
        "follower_series": follower_series,
        "insights": {
            "successful_patterns": d.get("successful_patterns", []),
            "underperforming_patterns": d.get("underperforming_patterns", []),
            "recommended_experiments": d.get("recommended_experiments", []),
            "confidence": d.get("confidence", 0),
            "source": "AI interpretation of your stored metrics",
        },
    }


@router.get("/calendar")
def calendar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = []
    for r in db.scalars(select(Reel).where(Reel.user_id == user.id)).all():
        items.append({
            "id": r.id, "date": (r.created_at.date().isoformat() if r.created_at else ""),
            "title": r.title, "status": r.status, "kind": "reel",
        })
    for ap in db.scalars(select(Approval).where(Approval.user_id == user.id, Approval.decision == "schedule")).all():
        if ap.scheduled_for:
            reel = db.get(Reel, ap.reel_id)
            items.append({
                "id": ap.reel_id, "date": ap.scheduled_for.date().isoformat(),
                "title": (reel.title if reel else "Scheduled reel"), "status": "scheduled", "kind": "scheduled",
            })
    items.sort(key=lambda x: x["date"], reverse=True)
    return {"items": items}


def _csv(rep: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["metric", "value"])
    for k in ("period_days", "accounts", "videos_considered", "total_views", "total_likes",
              "total_comments", "total_shares", "total_saves", "engagement_rate",
              "reels_created", "reels_published", "ideas_generated"):
        w.writerow([k, rep.get(k)])
    if rep.get("best_video"):
        w.writerow(["best_video", rep["best_video"].get("title")])
        w.writerow(["best_video_views", rep["best_video"].get("views")])
    return buf.getvalue()


@router.get("/reports/weekly.csv")
def weekly_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return PlainTextResponse(_csv(reports.weekly(db, user.id)), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=viralmind_weekly.csv"})


@router.get("/reports/monthly.csv")
def monthly_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return PlainTextResponse(_csv(reports.monthly(db, user.id)), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=viralmind_monthly.csv"})
