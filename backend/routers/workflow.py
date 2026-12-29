"""Workflow / dashboard-state routes."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import Account, ContentIdea, JobRun, Notification, Reel, TrendItem, User
from ..deps import get_current_user, get_db
from ..engines import dna as dna_engine, reports
from ..engines.analytics import account_summary

router = APIRouter(prefix="/api", tags=["workflow"])


@router.get("/capabilities")
def capabilities(user=Depends(get_current_user)):
    return {"capabilities": settings.capabilities(), "timezone": settings.timezone}


@router.get("/state")
def state(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..scheduler import status as scheduler_status

    accounts = db.scalars(select(Account).where(Account.user_id == user.id)).all()
    acc_out = []
    for a in accounts:
        s = account_summary(db, a)
        s.update({"id": a.id, "status": a.status, "is_demo": a.is_demo})
        acc_out.append(s)

    reels = db.scalars(select(Reel).where(Reel.user_id == user.id).order_by(Reel.created_at.desc()).limit(5)).all()
    latest_ready = next((r for r in reels if r.status in ("ready", "approved", "publishing")), None)
    if latest_ready is None and reels:
        latest_ready = reels[0]

    from sqlalchemy import func

    trends = db.scalars(select(TrendItem).order_by(TrendItem.fetched_at.desc(), TrendItem.score.desc()).limit(5)).all()
    unread = db.scalar(
        select(func.count(Notification.id)).where(Notification.user_id == user.id, Notification.read == False)  # noqa: E712
    ) or 0

    return {
        "user": {"id": user.id, "email": user.email, "name": user.name},
        "profile": {"language": user.language, "niche": user.niche, "brand_name": user.brand_name,
                    "default_duration": user.default_duration, "default_aspect": user.default_aspect,
                    "caption_style": user.caption_style, "voice_pref": user.voice_pref,
                    "onboarding_done": bool(user.onboarding_done), "theme": user.theme},
        "capabilities": settings.capabilities(),
        "timezone": settings.timezone,
        "scheduler": scheduler_status(),
        "accounts": acc_out,
        "latest_reel": _reel_brief(latest_ready) if latest_ready else None,
        "reels": [_reel_brief(r) for r in reels],
        "trends": [{"topic": t.topic, "score": t.score, "source": t.source, "is_demo": t.is_demo} for t in trends],
        "dna": dna_engine.get_dna(db, user.id),
        "unread_notifications": unread,
        "job_runs": [_job_out(j) for j in db.scalars(
            select(JobRun).where(JobRun.user_id == user.id).order_by(JobRun.id.desc()).limit(5)).all()],
        "reports": {"weekly": reports.weekly(db, user.id)},
    }


def _reel_brief(r: Reel) -> dict:
    return {
        "id": r.id, "title": r.title, "status": r.status, "duration_sec": r.duration_sec,
        "video_url": f"/media/reels/reel_{r.id}.mp4" if r.video_path else "",
        "thumb_url": f"/media/thumbs/reel_{r.id}.jpg" if r.thumb_path else "",
        "content_hash": r.content_hash,
        "caption": r.caption,
        "hashtags": json.loads(r.hashtags_json or "[]"),
        "platforms": json.loads(r.platforms_json or "[]"),
        "quality": json.loads(r.quality_json or "{}"),
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def _job_out(j: JobRun) -> dict:
    return {
        "id": j.id, "kind": j.kind, "status": j.status, "stage": j.stage, "attempt": j.attempt,
        "error": j.error, "log": (j.log or "")[-1200:],
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "finished_at": j.finished_at.isoformat() if j.finished_at else None,
    }


@router.post("/workflow/run-now")
def run_now(force: bool = True, user: User = Depends(get_current_user)):
    from ..scheduler import run_daily_now

    run = run_daily_now(user.id, force=force)
    return {"job": _job_out(run)}


@router.get("/workflow/runs")
def list_runs(user: User = Depends(get_current_user), db: Session = Depends(get_db), limit: int = 20):
    rows = db.scalars(select(JobRun).where(JobRun.user_id == user.id).order_by(JobRun.id.desc()).limit(limit)).all()
    return {"runs": [_job_out(r) for r in rows]}


@router.get("/scheduler/status")
def sched_status(user=Depends(get_current_user)):
    from ..scheduler import status

    return status()


@router.get("/notifications")
def notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db), limit: int = 30):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.created_at.desc()).limit(limit)).all()
    return {"notifications": [
        {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "reel_id": n.reel_id,
         "read": n.read, "created_at": n.created_at.isoformat() if n.created_at else None}
        for n in rows
    ]}


@router.post("/notifications/read")
def read_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read == False)).all():  # noqa: E712
        n.read = True
    db.commit()
    return {"ok": True}


@router.post("/demo/seed")
def demo_seed(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not settings.demo_mode:
        raise HTTPException(400, "DEMO_MODE is off. Set DEMO_MODE=true in .env to seed sample data.")
    from ..demo import seed_demo

    return seed_demo(db, user)


@router.post("/cron/daily")
def cron_daily(token: str = "", db: Session = Depends(get_db)):
    """External cron trigger (free hosts sleep, so the in-process 7AM scheduler may miss).
    Call this from cron-job.org / GitHub Actions at 07:00 IST with ?token=<CRON_TOKEN>.
    It also wakes a sleeping free instance."""
    from ..config import settings

    if not settings.cron_token or token != settings.cron_token:
        raise HTTPException(403, "Bad or missing cron token")
    from ..engines import daily

    users = db.scalars(select(User)).all()
    out = []
    for u in users:
        run = daily.run_daily_workflow(db, u.id, force=False, trigger="cron")
        out.append({"user_id": u.id, "job_id": run.id, "status": run.status, "stage": run.stage})
    return {"ok": True, "users": len(users), "runs": out}
