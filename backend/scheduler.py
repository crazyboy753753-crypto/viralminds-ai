"""Scheduler — the mandatory daily 7:00 AM (Asia/Kolkata) automation + background tasks.

Run uvicorn with ONE worker so the in-process scheduler does not double-fire.  For a
multi-instance deployment, disable the in-process scheduler (DISABLE_SCHEDULER=1) and
call POST /api/workflow/run-now from an external cron instead.
"""
from __future__ import annotations

import os
import threading
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from .config import settings
from .db import ContentIdea, JobRun, Reel, SessionLocal, User, utcnow
from .engines import daily, publish

_scheduler: BackgroundScheduler | None = None
_lock = threading.Lock()

DISABLED = os.environ.get("DISABLE_SCHEDULER", "").strip().lower() in {"1", "true", "yes"}


def _run_daily_for_all() -> None:
    session = SessionLocal()
    try:
        users = session.scalars(select(User)).all()
        for u in users:
            try:
                daily.run_daily_workflow(session, u.id, trigger="schedule")
            except Exception as e:  # noqa: BLE001
                session.add(JobRun(user_id=u.id, kind="daily_workflow", status="failed", stage="scheduler",
                                   error=str(e), finished_at=utcnow()))
                session.commit()
    finally:
        session.close()


def _tick() -> None:
    """Every minute: publish scheduled approvals that are due, retry failed uploads."""
    session = SessionLocal()
    try:
        publish.publish_due_scheduled(session)
        publish.retry_failed_jobs(session)
    except Exception:  # noqa: BLE001 — never let the tick crash the scheduler
        pass
    finally:
        session.close()


def _submit_build_worker(user_id: int, idea_id: int) -> None:
    session = SessionLocal()
    try:
        idea = session.get(ContentIdea, idea_id)
        if not idea:
            return
        reel = daily.create_reel_from_idea(session, user_id, idea)
        try:
            daily.build_reel(session, reel)
        except Exception as e:  # noqa: BLE001
            from .engines import notify

            notify.notify(session, user_id, "error", "Reel build failed", str(e)[:500], reel_id=reel.id)
    finally:
        session.close()


def submit_build(user_id: int, idea_id: int) -> None:
    """Start a reel build in a background thread (used by the voice command)."""
    t = threading.Thread(target=_submit_build_worker, args=(user_id, idea_id), daemon=True)
    t.start()


def start() -> BackgroundScheduler | None:
    global _scheduler
    if DISABLED:
        return None
    with _lock:
        if _scheduler is not None:
            return _scheduler
        sched = BackgroundScheduler(timezone=settings.timezone)
        sched.add_job(
            _run_daily_for_all,
            CronTrigger(hour=7, minute=0, timezone=settings.timezone),
            id="daily_7am",
            replace_existing=True,
            misfire_grace_time=3600,
            coalesce=True,
        )
        sched.add_job(_tick, "interval", minutes=1, id="tick", replace_existing=True, max_instances=1)
        sched.start()
        _scheduler = sched
        return sched


def stop() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def status() -> dict:
    if _scheduler is None:
        return {"running": False, "timezone": settings.timezone, "jobs": []}
    jobs = []
    for j in _scheduler.get_jobs():
        jobs.append({
            "id": j.id,
            "next_run": j.next_run_time.isoformat() if j.next_run_time else None,
        })
    return {"running": True, "timezone": settings.timezone, "jobs": jobs}


def run_daily_now(user_id: int, force: bool = True) -> JobRun:
    """Synchronous "Run now" — used by the API button."""
    session = SessionLocal()
    try:
        return daily.run_daily_workflow(session, user_id, force=force, trigger="manual")
    finally:
        session.close()
