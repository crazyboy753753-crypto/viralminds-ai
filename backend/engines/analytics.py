"""Analytics collection — pulls real data from connected accounts into our DB.

Every write records `source`/`is_demo` so the UI can always tell real data from
sample data.  Nothing here invents numbers.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from ..db import (
    Account, FollowerSnapshot, MetricSnapshot, SessionLocal, Video, utcnow,
)
from ..providers import social


class SyncError(Exception):
    pass


def _dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _refresh_google_token(session, account: Account) -> str:
    if account.refresh_token and account.token_expiry and account.token_expiry < utcnow():
        data = social.google_refresh(account.refresh_token)
        account.access_token = data["access_token"]
        account.token_expiry = data["expires_at"]
        session.commit()
    return account.access_token


def _upsert_video(session, account: Account, *, external_id: str, title: str, description: str,
                  url: str, thumbnail: str, published_at, duration_sec: float) -> Video:
    v = session.scalar(
        select(Video).where(Video.account_id == account.id, Video.external_id == external_id)
    )
    if not v:
        v = Video(account_id=account.id, platform=account.platform, external_id=external_id)
        session.add(v)
    v.title = title or ""
    v.description = description or ""
    v.url = url or ""
    v.thumbnail = thumbnail or ""
    v.published_at = published_at
    v.duration_sec = duration_sec or 0
    session.flush()
    return v


def _add_snapshot(session, video: Video, *, views, likes, comments, shares=0, saves=0,
                  impressions=0, reach=0, watch_time_sec=0, avg_view_duration=0,
                  completion_rate=0, retention=None, is_demo=False) -> MetricSnapshot:
    snap = MetricSnapshot(
        video_id=video.id,
        captured_at=utcnow(),
        views=views or 0,
        likes=likes or 0,
        comments=comments or 0,
        shares=shares or 0,
        saves=saves or 0,
        impressions=impressions or 0,
        reach=reach or 0,
        watch_time_sec=watch_time_sec or 0,
        avg_view_duration=avg_view_duration or 0,
        completion_rate=completion_rate or 0,
        retention_json=__import__("json").dumps(retention or []),
        source="api",
        is_demo=is_demo,
    )
    session.add(snap)
    return snap


def sync_youtube(session, account: Account) -> dict:
    token = _refresh_google_token(session, account)
    ch = social.youtube_channel(token)
    account.external_id = ch["external_id"]
    account.handle = ch["handle"]
    account.display_name = ch["title"]
    meta = account.meta
    meta["uploads_playlist"] = ch["uploads_playlist"]
    meta["subscribers"] = ch["subscribers"]
    meta["total_views"] = ch["views"]
    meta["video_count"] = ch["video_count"]
    account.meta_json = __import__("json").dumps(meta)

    videos = social.youtube_list_videos(token, ch["uploads_playlist"], max_results=50)
    count = 0
    for v in videos:
        dur = social.parse_iso_duration(v.get("duration_iso", "PT0S"))
        vid = _upsert_video(
            session, account,
            external_id=v["external_id"], title=v["title"], description=v["description"],
            url=v["url"], thumbnail=v["thumbnail"], published_at=_dt(v.get("published_at")),
            duration_sec=dur,
        )
        _add_snapshot(
            session, vid, views=v["views"], likes=v["likes"], comments=v["comments"],
        )
        count += 1

    # Per-video analytics for the last 28 days (views, watch time, avg view duration, retention proxy)
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=28)
    try:
        rows = social.youtube_analytics(token, start.isoformat(), end.isoformat())
        by_video = {}
        for r in rows:
            vid = r.get("video")
            if not vid:
                continue
            by_video.setdefault(vid, {"views": 0, "mins": 0, "avd": 0, "avp": 0, "likes": 0, "comments": 0, "shares": 0})
            agg = by_video[vid]
            agg["views"] += r.get("views", 0) or 0
            agg["mins"] += r.get("estimatedMinutesWatched", 0) or 0
            agg["avd"] = max(agg["avd"], r.get("averageViewDuration", 0) or 0)
            agg["avp"] = max(agg["avp"], r.get("averageViewPercentage", 0) or 0)
            agg["likes"] += r.get("likes", 0) or 0
            agg["comments"] += r.get("comments", 0) or 0
            agg["shares"] += r.get("shares", 0) or 0
        for ext_id, agg in by_video.items():
            v = session.scalar(select(Video).where(Video.account_id == account.id, Video.external_id == ext_id))
            if not v:
                continue
            _add_snapshot(
                session, v, views=agg["views"], likes=agg["likes"], comments=agg["comments"],
                shares=agg["shares"], watch_time_sec=agg["mins"] * 60,
                avg_view_duration=agg["avd"], completion_rate=(agg["avp"] or 0) / 100.0,
            )
    except Exception as e:  # analytics scope may be missing — report, don't fail the sync
        session.commit()
        return {"ok": True, "videos": count, "warning": f"YouTube Analytics unavailable: {e}"}

    account.last_synced_at = utcnow()
    session.commit()
    return {"ok": True, "videos": count, "channel": ch["title"], "subscribers": ch["subscribers"]}


def sync_instagram(session, account: Account) -> dict:
    meta = account.meta
    ig_user_id = meta.get("ig_user_id")
    if not ig_user_id:
        raise SyncError("Instagram business account id missing — reconnect the account.")
    media = social.ig_list_media(ig_user_id, account.access_token, limit=50)
    count = 0
    for m in media:
        ext = m.get("id", "")
        if not ext:
            continue
        vid = _upsert_video(
            session, account,
            external_id=ext,
            title=(m.get("caption") or "")[:200],
            description=m.get("caption") or "",
            url=m.get("permalink", ""),
            thumbnail=m.get("thumbnail_url") or m.get("media_url", ""),
            published_at=_dt(m.get("timestamp")),
            duration_sec=0,
        )
        try:
            ins = social.ig_media_insights(ext, account.access_token)
        except Exception:
            ins = {}
        _add_snapshot(
            session, vid,
            views=ins.get("plays", ins.get("impressions", 0)),
            likes=ins.get("likes", m.get("like_count", 0) or 0),
            comments=ins.get("comments", m.get("comments_count", 0) or 0),
            shares=ins.get("shares", 0),
            saves=ins.get("saved", 0),
            impressions=ins.get("impressions", 0),
            reach=ins.get("reach", 0),
        )
        count += 1
    account.last_synced_at = utcnow()
    session.commit()
    return {"ok": True, "videos": count}


def sync_facebook(session, account: Account) -> dict:
    meta = account.meta
    page_id = meta.get("page_id") or account.external_id
    if not page_id:
        raise SyncError("Facebook page id missing — reconnect the account.")
    posts = social.fb_list_posts(page_id, account.access_token, limit=30)
    count = 0
    for p in posts:
        ext = p.get("id", "")
        if not ext:
            continue
        likes = (p.get("likes") or {}).get("summary", {}).get("total_count", 0)
        comments = (p.get("comments") or {}).get("summary", {}).get("total_count", 0)
        shares = (p.get("shares") or {}).get("count", 0)
        vid = _upsert_video(
            session, account, external_id=ext, title=(p.get("message") or "")[:200],
            description=p.get("message") or "", url=p.get("permalink_url", ""),
            thumbnail=p.get("full_picture", ""), published_at=_dt(p.get("created_time")),
            duration_sec=0,
        )
        _add_snapshot(session, vid, views=0, likes=likes, comments=comments, shares=shares)
        count += 1
    ins = social.fb_page_insights(page_id, account.access_token)
    if ins:
        meta["page_insights"] = ins
        account.meta_json = __import__("json").dumps(meta)
    account.last_synced_at = utcnow()
    session.commit()
    return {"ok": True, "videos": count, "page_insights": ins}


def sync_account(session, account: Account) -> dict:
    if account.platform == "youtube":
        return sync_youtube(session, account)
    if account.platform == "instagram":
        return sync_instagram(session, account)
    if account.platform == "facebook":
        return sync_facebook(session, account)
    raise SyncError(f"Unknown platform {account.platform}")


# ─────────────────────────── read-side helpers ───────────────────────────

def latest_snapshot(session, video_id: int) -> MetricSnapshot | None:
    return session.scalar(
        select(MetricSnapshot).where(MetricSnapshot.video_id == video_id)
        .order_by(MetricSnapshot.captured_at.desc(), MetricSnapshot.id.desc()).limit(1)
    )


def account_summary(session, account: Account) -> dict:
    videos = session.scalars(select(Video).where(Video.account_id == account.id)).all()
    total_views = total_likes = total_comments = total_shares = total_saves = 0
    for v in videos:
        s = latest_snapshot(session, v.id)
        if s:
            total_views += s.views
            total_likes += s.likes
            total_comments += s.comments
            total_shares += s.shares
            total_saves += s.saves
    return {
        "account_id": account.id,
        "platform": account.platform,
        "handle": account.handle,
        "display_name": account.display_name,
        "followers": account.meta.get("subscribers", 0) if account.platform == "youtube" else account.meta.get("followers", 0),
        "videos": len(videos),
        "views": total_views,
        "likes": total_likes,
        "comments": total_comments,
        "shares": total_shares,
        "saves": total_saves,
        "last_synced_at": account.last_synced_at.isoformat() if account.last_synced_at else None,
    }


def growth_series(session, account_id: int, days: int = 30) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    rows = session.scalars(
        select(FollowerSnapshot).where(
            FollowerSnapshot.account_id == account_id, FollowerSnapshot.captured_at >= since
        ).order_by(FollowerSnapshot.captured_at.asc())
    ).all()
    return [{"t": r.captured_at.isoformat(), "followers": r.followers} for r in rows]
