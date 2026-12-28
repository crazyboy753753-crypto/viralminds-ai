"""Content routes: trends, ideas, hooks, reels, approvals, viral reports, DNA, reports."""
from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import (
    Account, Approval, ContentIdea, Notification, Reel, TrendItem, Video, ViralReport,
)
from ..deps import get_current_user, get_db
from ..engines import (
    hooks as hooks_engine, learning, publish, quality, reports, strategy, video as video_engine,
)
from ..engines.analytics import latest_snapshot
from ..engines.viral import analyze_and_store, analyze_video
from ..providers import trends as trends_provider

router = APIRouter(prefix="/api", tags=["content"])


# ─────────────────────────── serializers ───────────────────────────

def _idea_out(i: ContentIdea) -> dict:
    return {
        "id": i.id, "topic": i.topic, "target_audience": i.target_audience, "reason": i.reason,
        "trend_relevance": i.trend_relevance, "viral_potential": i.viral_potential,
        "duration_sec": i.duration_sec, "hook": i.hook,
        "hook_variants": json.loads(i.hook_variants_json or "[]"),
        "script": json.loads(i.script_json or "[]"),
        "voiceover_notes": i.voiceover_notes, "music": json.loads(i.music_json or "{}"),
        "editing_instructions": i.editing_instructions, "caption": i.caption,
        "hashtags": json.loads(i.hashtags_json or "[]"), "thumbnail_concept": i.thumbnail_concept,
        "score": i.score, "chosen": i.chosen, "generated_by": i.generated_by,
        "created_at": i.created_at.isoformat() if i.created_at else None,
    }


def _reel_out(r: Reel) -> dict:
    return {
        "id": r.id, "idea_id": r.idea_id, "title": r.title, "status": r.status,
        "video_url": f"/media/reels/reel_{r.id}.mp4" if r.video_path else "",
        "thumb_url": f"/media/thumbs/reel_{r.id}.jpg" if r.thumb_path else "",
        "duration_sec": r.duration_sec, "aspect": r.aspect, "caption": r.caption,
        "hashtags": json.loads(r.hashtags_json or "[]"),
        "music": json.loads(r.music_json or "{}"),
        "script": json.loads(r.script_json or "[]"),
        "platforms": json.loads(r.platforms_json or "[]"),
        "quality": json.loads(r.quality_json or "{}"),
        "content_hash": r.content_hash,
        "render_log": r.render_log,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


# ─────────────────────────── trends ───────────────────────────

@router.post("/trends/refresh")
def refresh_trends(user=Depends(get_current_user), db: Session = Depends(get_db)):
    items, errs = trends_provider.fetch_all()
    from ..engines.daily import store_trends

    n = store_trends(db, items)
    return {"added": n, "total_fetched": len(items), "errors": errs}


@router.get("/trends")
def list_trends(user=Depends(get_current_user), db: Session = Depends(get_db), limit: int = 40,
                platform: str = "", q: str = ""):
    stmt = select(TrendItem).order_by(TrendItem.fetched_at.desc(), TrendItem.score.desc())
    if platform:
        stmt = stmt.where(TrendItem.platform == platform)
    if q:
        stmt = stmt.where(TrendItem.topic.ilike(f"%{q}%"))
    rows = db.scalars(stmt.limit(limit)).all()
    return {"trends": [
        {"id": t.id, "platform": t.platform, "kind": t.kind, "topic": t.topic, "audio_title": t.audio_title,
         "license": t.license, "score": t.score, "momentum": t.momentum, "source": t.source,
         "url": t.url, "notes": t.notes, "is_demo": t.is_demo,
         "fetched_at": t.fetched_at.isoformat() if t.fetched_at else None}
        for t in rows
    ]}


# ─────────────────────────── ideas / hooks ───────────────────────────

@router.post("/ideas/generate")
def generate_ideas(n: int = 5, user=Depends(get_current_user), db: Session = Depends(get_db)):
    ideas = strategy.generate_ideas(db, user.id, n=n)
    return {"ideas": [_idea_out(i) for i in ideas]}


@router.get("/ideas")
def list_ideas(user=Depends(get_current_user), db: Session = Depends(get_db), limit: int = 20):
    rows = db.scalars(select(ContentIdea).where(ContentIdea.user_id == user.id)
                      .order_by(ContentIdea.created_at.desc()).limit(limit)).all()
    return {"ideas": [_idea_out(i) for i in rows]}


class ChooseIn(BaseModel):
    idea_id: int


@router.post("/ideas/choose")
def choose_idea(body: ChooseIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    idea = db.get(ContentIdea, body.idea_id)
    if not idea or idea.user_id != user.id:
        raise HTTPException(404, "Idea not found")
    for i in db.scalars(select(ContentIdea).where(ContentIdea.user_id == user.id)).all():
        i.chosen = False
    idea.chosen = True
    db.commit()
    return {"ok": True, "idea": _idea_out(idea)}


class HookIn(BaseModel):
    topic: str
    n: int = 5


@router.post("/hooks/generate")
def generate_hooks(body: HookIn, user=Depends(get_current_user)):
    return {"hooks": hooks_engine.generate_hooks(body.topic, n=body.n)}


# ─────────────────────────── reels ───────────────────────────

@router.get("/reels")
def list_reels(user=Depends(get_current_user), db: Session = Depends(get_db), limit: int = 30):
    rows = db.scalars(select(Reel).where(Reel.user_id == user.id).order_by(Reel.created_at.desc()).limit(limit)).all()
    return {"reels": [_reel_out(r) for r in rows]}


@router.get("/reels/{reel_id}")
def get_reel(reel_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    return _reel_out(r)


class BuildIn(BaseModel):
    idea_id: int | None = None


@router.post("/reels/build")
def build_new_reel(body: BuildIn = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Create a reel from the chosen idea (or a specific idea) and render it now."""
    from ..engines import daily

    idea = None
    if body and body.idea_id:
        idea = db.get(ContentIdea, body.idea_id)
        if not idea or idea.user_id != user.id:
            raise HTTPException(404, "Idea not found")
    if not idea:
        idea = db.scalar(select(ContentIdea).where(ContentIdea.user_id == user.id, ContentIdea.chosen == True)
                         .order_by(ContentIdea.created_at.desc()).limit(1))
    if not idea:
        raise HTTPException(400, "No chosen idea. Generate ideas first.")
    reel = daily.create_reel_from_idea(db, user.id, idea)
    try:
        res = daily.build_reel(db, reel)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Build failed: {e}")
    return {"reel": _reel_out(db.get(Reel, reel.id)), "result": res}


@router.post("/reels/{reel_id}/rebuild")
def rebuild_reel(reel_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    from ..engines import daily

    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    r.status = "draft"
    db.commit()
    try:
        res = daily.build_reel(db, r)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Rebuild failed: {e}")
    return {"reel": _reel_out(db.get(Reel, r.id)), "result": res}


class EditIn(BaseModel):
    title: str | None = None
    caption: str | None = None
    hashtags: list[str] | None = None
    platforms: list[str] | None = None


@router.post("/reels/{reel_id}/edit")
def edit_reel(reel_id: int, body: EditIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    if body.title is not None:
        r.title = body.title
    if body.caption is not None:
        r.caption = body.caption
    if body.hashtags is not None:
        r.hashtags_json = json.dumps(body.hashtags)
    if body.platforms is not None:
        r.platforms_json = json.dumps(body.platforms)
    r.status = "ready"
    publish.refresh_hash(db, r)
    publish.create_approval_request(db, r, user.id)   # editing invalidates the old approval
    db.commit()
    return {"ok": True, "reel": _reel_out(r), "note": "Approval reset — review and approve again."}


class ApproveIn(BaseModel):
    platforms: list[str]
    content_hash: str
    note: str = ""


@router.post("/reels/{reel_id}/approve")
def approve_reel(reel_id: int, body: ApproveIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    if r.status not in ("ready", "approved"):
        raise HTTPException(400, f"Reel is '{r.status}', not awaiting approval")
    try:
        res = publish.approve_and_publish(db, r, user.id, body.platforms, body.content_hash, body.note)
    except publish.PublishError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "result": res, "reel": _reel_out(db.get(Reel, r.id))}


class DecisionIn(BaseModel):
    note: str = ""


@router.post("/reels/{reel_id}/reject")
def reject_reel(reel_id: int, body: DecisionIn = None, user=Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    publish.record_decision(db, r, user.id, "reject", note=(body.note if body else ""))
    return {"ok": True, "reel": _reel_out(r)}


class ScheduleIn(BaseModel):
    scheduled_for: str   # ISO datetime (UTC)
    platforms: list[str]


@router.post("/reels/{reel_id}/schedule")
def schedule_reel(reel_id: int, body: ScheduleIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    try:
        when = datetime.fromisoformat(body.scheduled_for.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        raise HTTPException(400, "scheduled_for must be an ISO datetime")
    r.platforms_json = json.dumps(body.platforms)
    publish.refresh_hash(db, r)
    publish.record_decision(db, r, user.id, "schedule", note="scheduled", scheduled_for=when)
    return {"ok": True, "scheduled_for": when.isoformat(), "reel": _reel_out(r)}


@router.post("/reels/{reel_id}/variant")
def make_variant(reel_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, reel_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Reel not found")
    if not r.video_path:
        raise HTTPException(400, "Reel has no rendered video")
    from pathlib import Path
    from ..config import MEDIA_DIR

    dst = MEDIA_DIR / "reels" / f"reel_{r.id}_16x9.mp4"
    try:
        video_engine.make_16x9(Path(r.video_path), dst)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Variant failed: {e}")
    return {"ok": True, "url": f"/media/reels/reel_{r.id}_16x9.mp4"}


# ─────────────────────────── viral / videos ───────────────────────────

@router.get("/videos")
def list_videos(user=Depends(get_current_user), db: Session = Depends(get_db), limit: int = 50):
    acc_ids = [a.id for a in db.scalars(select(Account).where(Account.user_id == user.id)).all()]
    if not acc_ids:
        return {"videos": []}
    vids = db.scalars(select(Video).where(Video.account_id.in_(acc_ids)).order_by(Video.published_at.desc()).limit(limit)).all()
    out = []
    for v in vids:
        s = latest_snapshot(db, v.id)
        out.append({
            "id": v.id, "title": v.title, "platform": v.platform, "url": v.url,
            "published_at": v.published_at.isoformat() if v.published_at else None,
            "duration_sec": v.duration_sec, "is_demo": v.is_demo,
            "views": s.views if s else 0, "likes": s.likes if s else 0,
            "comments": s.comments if s else 0, "shares": s.shares if s else 0,
            "saves": s.saves if s else 0, "completion_rate": s.completion_rate if s else 0,
            "has_report": db.scalar(select(ViralReport).where(ViralReport.video_id == v.id)) is not None,
        })
    return {"videos": out}


@router.post("/viral/analyze/{video_id}")
def viral_analyze(video_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(404, "Video not found")
    acc = db.get(Account, v.account_id)
    if not acc or acc.user_id != user.id:
        raise HTTPException(403, "Not your video")
    try:
        row = analyze_and_store(db, v)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, str(e))
    return {"report": json.loads(row.report_json), "overall_score": row.overall_score}


@router.get("/viral/reports")
def viral_reports(user=Depends(get_current_user), db: Session = Depends(get_db), limit: int = 20):
    acc_ids = [a.id for a in db.scalars(select(Account).where(Account.user_id == user.id)).all()]
    if not acc_ids:
        return {"reports": []}
    vids = [v.id for v in db.scalars(select(Video).where(Video.account_id.in_(acc_ids))).all()]
    rows = db.scalars(select(ViralReport).where(ViralReport.video_id.in_(vids))
                      .order_by(ViralReport.created_at.desc()).limit(limit)).all() if vids else []
    return {"reports": [
        {"id": r.id, "video_id": r.video_id, "overall_score": r.overall_score,
         "report": json.loads(r.report_json), "created_at": r.created_at.isoformat()}
        for r in rows
    ]}


@router.get("/viral/dna")
def viral_dna(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return {"dna": learning.get_viral_dna(db, user.id)}


# ─────────────────────────── reports ───────────────────────────

@router.get("/reports/weekly")
def weekly_report(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return reports.weekly(db, user.id)


@router.get("/reports/monthly")
def monthly_report(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return reports.monthly(db, user.id)


class TrendToIdeaIn(BaseModel):
    pass


@router.post("/trends/{trend_id}/to-idea")
def trend_to_idea(trend_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    """Turn a trend item into a quick video project idea."""
    from ..engines import strategy

    t = db.get(TrendItem, trend_id)
    if not t:
        raise HTTPException(404, "Trend not found")
    idea = strategy.idea_from_topic(db, user.id, t.topic, duration_sec=30)
    idea.reason = f"From trend: {t.topic} (score {round(t.score or 0)}, source {t.source})"
    idea.trend_relevance = t.topic
    db.commit()
    return {"idea": _idea_out(idea)}
