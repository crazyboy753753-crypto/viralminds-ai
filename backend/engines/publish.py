"""Approval + publishing.

Rules enforced here:
  • Nothing is published without an explicit approval whose content_hash matches the
    CURRENT reel (video bytes + caption + hashtags + platforms).  Change anything and
    the old approval is invalid.
  • Voice can never approve — only this authenticated action can.
  • Publishing errors are recorded per platform and retried (recoverable) by the scheduler.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta

from sqlalchemy import select

from ..config import settings
from ..db import Account, Approval, PublishJob, Reel, Video, utcnow
from ..providers import social

MAX_ATTEMPTS = 3


class PublishError(Exception):
    pass


def content_hash(reel: Reel) -> str:
    h = hashlib.sha256()
    if reel.video_path:
        try:
            with open(reel.video_path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        except OSError:
            h.update(b"missing-video")
    h.update((reel.caption or "").encode())
    h.update((reel.hashtags_json or "").encode())
    h.update((reel.platforms_json or "").encode())
    h.update((reel.title or "").encode())
    return h.hexdigest()


def refresh_hash(session, reel: Reel) -> str:
    reel.content_hash = content_hash(reel)
    session.commit()
    return reel.content_hash


def create_approval_request(session, reel: Reel, user_id: int) -> Approval:
    """Pending approval bound to the reel's current content hash."""
    ap = Approval(reel_id=reel.id, user_id=user_id, decision="pending", content_hash=refresh_hash(session, reel),
                  platforms_json=reel.platforms_json or "[]")
    session.add(ap)
    session.commit()
    return ap


def _platform_account(session, user_id: int, platform: str) -> Account | None:
    return session.scalar(
        select(Account).where(Account.user_id == user_id, Account.platform == platform, Account.status == "connected")
        .order_by(Account.id.desc()).limit(1)
    )


def _public_url(reel: Reel) -> str | None:
    base = (settings.app_base_url or "").rstrip("/")
    if not base or "localhost" in base or "127.0.0.1" in base:
        return None
    return f"{base}/media/reels/reel_{reel.id}.mp4"


def publish_one(session, reel: Reel, platform: str) -> PublishJob:
    """Publish a single reel to a single platform. Records a PublishJob either way."""
    job = PublishJob(reel_id=reel.id, platform=platform, status="uploading", attempts=1)
    session.add(job)
    session.commit()
    try:
        account = _platform_account(session, reel.user_id, platform)
        if not account:
            raise PublishError(f"No connected {platform} account.")
        if not reel.video_path:
            raise PublishError("Reel has no rendered video.")
        caption = reel.caption or ""
        tags = json.loads(reel.hashtags_json or "[]")

        if platform == "youtube":
            title = (reel.title or caption or "New reel")[:95]
            desc = caption + "\n\n" + " ".join(tags)
            ext = social.youtube_upload(account.access_token, reel.video_path, title, desc, tags=tags, privacy="public")
            job.external_post_id = ext
            job.external_url = f"https://www.youtube.com/watch?v={ext}"
        elif platform == "instagram":
            url = _public_url(reel)
            if not url:
                raise PublishError(
                    "Instagram publishing needs a PUBLIC video URL. Set APP_BASE_URL to your deployed https URL."
                )
            ig_user = account.meta.get("ig_user_id")
            if not ig_user:
                raise PublishError("Instagram business account id missing on the connected account.")
            ext = social.ig_publish_reel(ig_user, account.access_token, url, caption + "\n" + " ".join(tags))
            job.external_post_id = ext
            job.external_url = f"https://www.instagram.com/"
        elif platform == "facebook":
            url = _public_url(reel)
            if not url:
                raise PublishError(
                    "Facebook video publishing needs a PUBLIC video URL. Set APP_BASE_URL to your deployed https URL."
                )
            page_id = account.meta.get("page_id") or account.external_id
            ext = social.fb_publish_video(page_id, account.access_token, url, caption + "\n" + " ".join(tags), reel.title or "")
            job.external_post_id = ext
            job.external_url = f"https://www.facebook.com/{page_id}"
        else:
            raise PublishError(f"Unsupported platform '{platform}'")

        job.status = "published"
        job.updated_at = utcnow()
        session.commit()
        return job
    except Exception as e:  # noqa: BLE001 — recorded per platform, never silently swallowed
        job.status = "failed"
        job.error = str(e)[:1000]
        job.updated_at = utcnow()
        session.commit()
        return job


def approve_and_publish(session, reel: Reel, user_id: int, platforms: list[str], content_hash_submitted: str,
                        note: str = "") -> dict:
    """Validate the approval against the CURRENT reel, then publish to each platform."""
    if not platforms:
        raise PublishError("Select at least one platform.")
    current = content_hash(reel)
    if content_hash_submitted != current:
        raise PublishError(
            "This approval is stale: the reel, caption or platforms changed after you last saw it. "
            "Review the updated reel and approve again."
        )
    ap = Approval(
        reel_id=reel.id, user_id=user_id, decision="approve", content_hash=current,
        platforms_json=json.dumps(platforms), note=note, channel="web", decided_at=utcnow(),
    )
    session.add(ap)
    reel.status = "publishing"
    session.commit()

    jobs = []
    for p in platforms:
        jobs.append(publish_one(session, reel, p))

    ok = [j for j in jobs if j.status == "published"]
    reel.status = "published" if len(ok) == len(jobs) else ("publishing" if ok else "approved")
    session.commit()
    return {
        "approved": True,
        "published": [{"platform": j.platform, "url": j.external_url, "id": j.external_post_id} for j in ok],
        "failed": [{"platform": j.platform, "error": j.error} for j in jobs if j.status != "published"],
    }


def record_decision(session, reel: Reel, user_id: int, decision: str, note: str = "",
                    scheduled_for: datetime | None = None) -> Approval:
    """Record reject / regenerate / edit / schedule decisions (no publishing)."""
    ap = Approval(reel_id=reel.id, user_id=user_id, decision=decision, content_hash=content_hash(reel),
                  platforms_json=reel.platforms_json or "[]", note=note, scheduled_for=scheduled_for,
                  decided_at=utcnow())
    session.add(ap)
    if decision == "reject":
        reel.status = "rejected"
    elif decision == "regenerate":
        reel.status = "draft"
    elif decision == "edit":
        reel.status = "draft"
    elif decision == "schedule":
        reel.status = "approved"
    session.commit()
    return ap


def publish_due_scheduled(session) -> list[dict]:
    """Called by the scheduler: publish reels whose scheduled approval is due and still valid."""
    now = utcnow()
    due = session.scalars(
        select(Approval).where(
            Approval.decision == "schedule", Approval.scheduled_for != None, Approval.scheduled_for <= now
        )
    ).all()
    results = []
    for ap in due:
        reel = session.get(Reel, ap.reel_id)
        if not reel or reel.status == "published":
            continue
        current = content_hash(reel)
        if ap.content_hash != current:
            results.append({"reel_id": reel.id, "skipped": "content changed since scheduling — needs new approval"})
            continue
        platforms = json.loads(ap.platforms_json or "[]")
        try:
            res = approve_and_publish(session, reel, reel.user_id, platforms, current, note="scheduled publish")
            results.append({"reel_id": reel.id, **res})
        except Exception as e:  # noqa: BLE001
            results.append({"reel_id": reel.id, "error": str(e)})
    return results


def retry_failed_jobs(session) -> int:
    """Retry failed publish jobs that are still under the attempt cap."""
    jobs = session.scalars(
        select(PublishJob).where(PublishJob.status == "failed", PublishJob.attempts < MAX_ATTEMPTS)
    ).all()
    n = 0
    for j in jobs:
        reel = session.get(Reel, j.reel_id)
        if not reel:
            continue
        new = publish_one(session, reel, j.platform)
        new.attempts = j.attempts + 1
        session.commit()
        n += 1
    return n
