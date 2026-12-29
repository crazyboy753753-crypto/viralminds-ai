"""The daily 7:00 AM workflow: research → analyse → pick → create → inspect → ask.

Called by the scheduler (Asia/Kolkata 07:00) and by the "Run now" button.
Every stage logs into JobRun; a failure before the reel is ready never marks it ready —
the user gets an error notification instead, and the job retries.
"""
from __future__ import annotations

import json
import traceback
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from ..config import settings
from ..db import Account, ContentIdea, JobRun, Reel, TrendItem, utcnow
from ..providers import music as music_provider, trends as trends_provider
from . import analytics, notify, publish, quality, strategy, video
from .viral import analyze_and_store

DEFAULT_PLATFORMS = ["instagram", "youtube", "facebook"]


def _today_start_ist() -> datetime:
    tz = ZoneInfo(settings.timezone)
    now_local = datetime.now(tz)
    start_local = now_local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_local.astimezone(timezone.utc).replace(tzinfo=None)


def _log(run: JobRun, msg: str) -> None:
    run.log = ((run.log or "") + f"[{utcnow().strftime('%H:%M:%S')}] {msg}\n")[:20000]


def store_trends(session, items: list[dict]) -> int:
    since = utcnow() - timedelta(hours=24)
    existing = {t.topic.lower() for t in session.scalars(select(TrendItem).where(TrendItem.fetched_at >= since)).all()}
    n = 0
    for it in items:
        if (it.get("topic") or "").lower() in existing:
            continue
        session.add(TrendItem(
            platform=it.get("platform", "all"), kind=it.get("kind", "topic"), topic=it.get("topic", ""),
            audio_title=it.get("audio_title", ""), license=it.get("license", "unknown"),
            momentum=it.get("momentum", 0), score=it.get("score", 0), source=it.get("source", ""),
            url=it.get("url", ""), notes=it.get("notes", ""), is_demo=bool(it.get("is_demo") or it.get("source") == "demo_sample"),
        ))
        n += 1
    session.commit()
    return n


def create_reel_from_idea(session, user_id: int, idea: ContentIdea) -> Reel:
    rec = music_provider.recommend(idea.topic, platform="instagram")
    rec["platform_guidance"] = {
        p: music_provider.recommend(idea.topic, platform=p).get("guidance", "")
        for p in DEFAULT_PLATFORMS
    }
    reel = Reel(
        user_id=user_id,
        idea_id=idea.id,
        title=idea.topic,
        status="draft",
        caption=idea.caption,
        hashtags_json=idea.hashtags_json,
        script_json=idea.script_json,
        music_json=json.dumps(rec, ensure_ascii=False),
        platforms_json=json.dumps(DEFAULT_PLATFORMS),
    )
    session.add(reel)
    session.commit()
    return reel


def cleanup_old_media(session, user_id: int, keep: int = 12) -> int:
    """Delete video/thumb files of older reels so storage doesn't fill up."""
    from pathlib import Path

    reels = session.scalars(
        select(Reel).where(Reel.user_id == user_id).order_by(Reel.created_at.desc())
    ).all()
    removed = 0
    for r in reels[keep:]:
        for fp in (r.video_path, r.thumb_path):
            if fp:
                try:
                    Path(fp).unlink(missing_ok=True)
                except Exception:  # noqa: BLE001
                    pass
        if r.video_path or r.thumb_path:
            r.video_path = ""
            r.thumb_path = ""
            removed += 1
    if removed:
        session.commit()
    return removed


def build_reel(session, reel: Reel, job=None) -> dict:
    """Render + inspect one reel, then create the approval request.

    `job` (RenderJob) is updated with progress/stage as the pipeline runs.
    """
    def _stage(pct: int, name: str):
        if job is not None:
            job.progress = pct
            job.stage = name
            session.commit()

    reel.status = "rendering"
    session.commit()
    _stage(5, "Writing your script")
    idea = session.get(ContentIdea, reel.idea_id) if reel.idea_id else None
    try:
        res = video.build_reel(session, reel, idea=idea, progress=_stage)
    except Exception as e:  # noqa: BLE001
        reel.status = "failed"
        reel.render_log = (reel.render_log or "") + f"\nBUILD FAILED: {e}"
        session.commit()
        raise
    _stage(96, "Running final quality checks")
    q = quality.inspect(reel)
    reel.quality_json = json.dumps(q, ensure_ascii=False)
    if not q["passed"]:
        reel.status = "failed"
        session.commit()
        raise RuntimeError(f"Quality check failed: {q['checks']}")
    reel.status = "ready"
    publish.refresh_hash(session, reel)
    publish.create_approval_request(session, reel, reel.user_id)
    session.commit()
    notify.notify(
        session, reel.user_id, "reel_ready",
        "Your reel is ready",
        f"{reel.title} · {reel.duration_sec:.0f}s · Quality {q['score']}/100. Should I publish it?",
        reel_id=reel.id,
    )
    try:
        cleanup_old_media(session, reel.user_id)
    except Exception:  # noqa: BLE001 — cleanup must never break a build
        pass
    return {"reel_id": reel.id, "duration_sec": reel.duration_sec, "quality": q, **res}


def run_daily_workflow(session, user_id: int, force: bool = False, trigger: str = "schedule") -> JobRun:
    run = JobRun(user_id=user_id, kind="daily_workflow", status="running", stage="start", attempt=1)
    session.add(run)
    session.commit()

    def stage(name: str):
        run.stage = name
        session.commit()

    try:
        # 0) one reel per day guard
        if not force:
            today = _today_start_ist()
            existing = session.scalar(
                select(Reel).where(Reel.user_id == user_id, Reel.created_at >= today,
                                   Reel.status.in_(["ready", "approved", "publishing", "published"]))
            )
            if existing:
                run.status = "success"
                run.stage = "skipped"
                _log(run, f"Reel {existing.id} already exists for today — skipping (use Run now to force).")
                run.finished_at = utcnow()
                session.commit()
                return run

        # 1) trends
        stage("trends")
        items, errs = trends_provider.fetch_all()
        n_trends = store_trends(session, items)
        _log(run, f"Trends: {n_trends} new items" + (f" (sources failed: {errs})" if errs else ""))

        # 2) sync accounts
        stage("sync_accounts")
        accounts = session.scalars(select(Account).where(Account.user_id == user_id, Account.status == "connected")).all()
        for acc in accounts:
            try:
                r = analytics.sync_account(session, acc)
                _log(run, f"Synced {acc.platform}: {r.get('videos', 0)} videos")
            except Exception as e:  # noqa: BLE001
                _log(run, f"Sync {acc.platform} failed: {e}")

        # 3) viral analysis on recent videos
        stage("viral_analysis")
        from ..db import Video, ViralReport

        analysed = 0
        for acc in accounts:
            for v in session.scalars(select(Video).where(Video.account_id == acc.id)).all()[:20]:
                has_report = session.scalar(select(ViralReport).where(ViralReport.video_id == v.id))
                if has_report:
                    continue
                try:
                    analyze_and_store(session, v)
                    analysed += 1
                except Exception:
                    continue
        _log(run, f"Viral analysis: {analysed} new reports")

        # 4) strategy
        stage("strategy")
        ideas = strategy.generate_ideas(session, user_id, n=5)
        chosen = next((i for i in ideas if i.chosen), ideas[0] if ideas else None)
        if not chosen:
            raise RuntimeError("No content idea could be generated.")
        _log(run, f"Strategy: {len(ideas)} ideas, chose '{chosen.topic}' (score {chosen.score})")

        # 5) build reel (with one retry)
        stage("build_reel")
        reel = create_reel_from_idea(session, user_id, chosen)
        last_err = None
        for attempt in (1, 2):
            run.attempt = attempt
            try:
                res = build_reel(session, reel)
                _log(run, f"Reel {reel.id} built: {res['duration_sec']}s, quality {res['quality']['score']}/100")
                last_err = None
                break
            except Exception as e:  # noqa: BLE001
                last_err = e
                _log(run, f"Build attempt {attempt} failed: {e}")
                # reset the reel so a retry starts clean
                reel.status = "draft"
                session.commit()
        if last_err is not None:
            notify.notify(session, user_id, "error", "Today's reel could not be created",
                          f"Both attempts failed: {last_err}. It was NOT marked ready. Will retry on next run.")
            run.status = "failed"
            run.error = str(last_err)[:1000]
            run.finished_at = utcnow()
            session.commit()
            return run

        # 6) learning profile refresh
        stage("learning")
        try:
            from .learning import update_viral_dna

            update_viral_dna(session, user_id)
        except Exception as e:  # noqa: BLE001
            _log(run, f"Viral DNA update failed: {e}")

        run.status = "success"
        run.stage = "done"
        run.finished_at = utcnow()
        session.commit()
        return run

    except Exception as e:  # noqa: BLE001
        run.status = "failed"
        run.error = f"{e}\n{traceback.format_exc()[-800:]}"
        run.finished_at = utcnow()
        _log(run, f"FAILED at {run.stage}: {e}")
        session.commit()
        try:
            notify.notify(session, user_id, "error", "Daily workflow failed", f"Stage {run.stage}: {e}")
        except Exception:
            pass
        return run
