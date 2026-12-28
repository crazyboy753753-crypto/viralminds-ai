"""Video Studio — editable video projects + background render jobs with stage progress."""
from __future__ import annotations

import json
import threading

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import ContentIdea, RenderJob, Reel, SessionLocal, User, utcnow
from ..deps import get_current_user, get_db
from ..engines import daily, hooks as hooks_engine, strategy

router = APIRouter(prefix="/api/studio", tags=["studio"])

STAGE_NAMES = ["Analyzing your style", "Writing your script", "Preparing visuals",
               "Synchronizing captions", "Editing scenes", "Rendering your video",
               "Running final quality checks"]


def _job_out(j: RenderJob | None) -> dict | None:
    if not j:
        return None
    return {"id": j.id, "reel_id": j.reel_id, "status": j.status, "progress": j.progress,
            "stage": j.stage, "error": j.error,
            "created_at": j.created_at.isoformat() if j.created_at else None,
            "finished_at": j.finished_at.isoformat() if j.finished_at else None}


def _reel_out(r: Reel) -> dict:
    return {
        "id": r.id, "title": r.title, "status": r.status, "style": r.style, "aspect": r.aspect,
        "duration_sec": r.duration_sec, "caption": r.caption,
        "hashtags": json.loads(r.hashtags_json or "[]"),
        "scenes": json.loads(r.script_json or "[]"),
        "music": json.loads(r.music_json or "{}"),
        "platforms": json.loads(r.platforms_json or "[]"),
        "quality": json.loads(r.quality_json or "{}"),
        "content_hash": r.content_hash,
        "video_url": f"/media/reels/reel_{r.id}.mp4" if r.video_path else "",
        "thumb_url": f"/media/thumbs/reel_{r.id}.jpg" if r.thumb_path else "",
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def _latest_job(db: Session, reel_id: int) -> RenderJob | None:
    return db.scalar(select(RenderJob).where(RenderJob.reel_id == reel_id).order_by(RenderJob.id.desc()).limit(1))


def _run_render(job_id: int, reel_id: int) -> None:
    session = SessionLocal()
    try:
        job = session.get(RenderJob, job_id)
        reel = session.get(Reel, reel_id)
        if not job or not reel:
            return
        job.status = "processing"
        job.stage = "Analyzing your style"
        job.progress = 2
        session.commit()

        def progress(pct: int, stage: str):
            job.progress = pct
            job.stage = stage
            session.commit()

        daily.build_reel(session, reel, job=job)
        job.status = "completed"
        job.progress = 100
        job.stage = "Completed"
        job.finished_at = utcnow()
        session.commit()
    except Exception as e:  # noqa: BLE001
        job = session.get(RenderJob, job_id)
        if job:
            job.status = "failed"
            job.error = str(e)[:900]
            job.finished_at = utcnow()
            session.commit()
    finally:
        session.close()


@router.get("/projects")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db), limit: int = 30):
    rows = db.scalars(select(Reel).where(Reel.user_id == user.id).order_by(Reel.created_at.desc()).limit(limit)).all()
    return {"projects": [_reel_out(r) for r in rows]}


class ProjectIn(BaseModel):
    idea_id: int | None = None
    topic: str | None = None
    duration: int | None = None
    style: str | None = None


@router.post("/projects")
def create_project(body: ProjectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    idea = None
    if body.idea_id:
        idea = db.get(ContentIdea, body.idea_id)
        if not idea or idea.user_id != user.id:
            raise HTTPException(404, "Idea not found")
    if not idea:
        topic = (body.topic or "").strip()
        if not topic:
            raise HTTPException(400, "Give an idea_id or a topic")
        idea = strategy.idea_from_topic(db, user.id, topic, duration_sec=body.duration)
    reel = daily.create_reel_from_idea(db, user.id, idea)
    if body.style:
        reel.style = body.style
    if body.duration:
        scenes = json.loads(reel.script_json or "[]")
        scaled = strategy.rescale_scenes(scenes, body.duration)
        reel.script_json = json.dumps(scaled, ensure_ascii=False)
        reel.duration_sec = round(sum(float(x.get("duration_sec") or 0) for x in scaled), 2)
    db.commit()
    return {"project": _reel_out(reel)}


@router.get("/projects/{pid}")
def get_project(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    return {"project": _reel_out(r), "job": _job_out(_latest_job(db, pid))}


class ScenesIn(BaseModel):
    scenes: list[dict]


@router.put("/projects/{pid}/scenes")
def save_scenes(pid: int, body: ScenesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    r.script_json = json.dumps(body.scenes, ensure_ascii=False)
    r.duration_sec = round(sum(float(x.get("duration_sec") or 0) for x in body.scenes), 2)
    r.status = "draft"
    db.commit()
    return {"project": _reel_out(r)}


@router.post("/projects/{pid}/render")
def render(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    if not json.loads(r.script_json or "[]"):
        raise HTTPException(400, "No scenes to render")
    job = RenderJob(reel_id=r.id, user_id=user.id, status="queued", progress=0, stage="queued",
                    stages_json=json.dumps(STAGE_NAMES))
    db.add(job)
    db.commit()
    t = threading.Thread(target=_run_render, args=(job.id, r.id), daemon=True)
    t.start()
    return {"job": _job_out(job)}


@router.get("/projects/{pid}/job")
def job_status(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    return {"job": _job_out(_latest_job(db, pid)), "status": r.status,
            "video_url": f"/media/reels/reel_{r.id}.mp4" if r.video_path else ""}


class DurationIn(BaseModel):
    seconds: int


@router.post("/projects/{pid}/duration")
def set_duration(pid: int, body: DurationIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    scenes = json.loads(r.script_json or "[]")
    scaled = strategy.rescale_scenes(scenes, max(8, min(body.seconds, 90)))
    r.script_json = json.dumps(scaled, ensure_ascii=False)
    r.duration_sec = round(sum(float(x.get("duration_sec") or 0) for x in scaled), 2)
    db.commit()
    return {"project": _reel_out(r)}


@router.post("/projects/{pid}/hook")
def regenerate_hook(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    variants = hooks_engine.generate_hooks(r.title or "your video", n=5)
    scenes = json.loads(r.script_json or "[]")
    if scenes and variants:
        scenes[0]["text"] = variants[0]["text"]
        scenes[0]["on_screen"] = variants[0]["text"][:60]
        r.script_json = json.dumps(scenes, ensure_ascii=False)
        r.status = "draft"
        db.commit()
    return {"project": _reel_out(r), "variants": variants}


@router.post("/projects/{pid}/scenes/{idx}/regenerate")
def regenerate_scene(pid: int, idx: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    scenes = json.loads(r.script_json or "[]")
    if idx < 0 or idx >= len(scenes):
        raise HTTPException(400, "Scene index out of range")
    topic = r.title or "the topic"
    sc = scenes[idx]
    role = sc.get("role", "point")
    if role == "hook":
        sc["text"] = f"Wait — nobody tells you this about {topic}."
    elif role == "cta":
        sc["text"] = "Follow for more — and comment what you think."
    else:
        sc["text"] = f"Here is another angle on {topic} you probably missed."
    sc["on_screen"] = sc["text"][:60]
    scenes[idx] = sc
    r.script_json = json.dumps(scenes, ensure_ascii=False)
    r.status = "draft"
    db.commit()
    return {"project": _reel_out(r)}


@router.delete("/projects/{pid}")
def delete_project(pid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = db.get(Reel, pid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Project not found")
    db.delete(r)
    db.commit()
    return {"ok": True}
