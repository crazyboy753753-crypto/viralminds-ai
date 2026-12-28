"""Social platform connectors — YouTube, Instagram, Facebook.

Real HTTP calls against official APIs.  Every function raises SocialError with the
provider's status code and message so the UI can show exactly what failed.

Env needed:
  YouTube  : GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET (OAuth), optional YOUTUBE_API_KEY
  Instagram: META_APP_ID / META_APP_SECRET (OAuth)
  Facebook : same Meta app (Pages API)
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

from ..config import settings

GRAPH_VERSION = os.environ.get("GRAPH_API_VERSION", "v21.0")
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
YT_API = "https://www.googleapis.com/youtube/v3"
YT_ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]
META_SCOPES = [
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_posts",
    "instagram_basic",
    "instagram_manage_insights",
    "instagram_content_publish",
    "business_management",
]


class SocialError(Exception):
    def __init__(self, message: str, status: int | None = None, payload=None):
        super().__init__(message)
        self.status = status
        self.payload = payload


def _check(r: httpx.Response, label: str):
    if r.status_code >= 400:
        try:
            payload = r.json()
        except Exception:
            payload = r.text[:500]
        raise SocialError(f"{label} {r.status_code}: {payload}", status=r.status_code, payload=payload)
    return r.json()


# ─────────────────────────────── OAuth URLs ───────────────────────────────

def youtube_oauth_url(state: str) -> str:
    if not (settings.google_client_id and settings.google_client_secret):
        raise SocialError("YouTube OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(YOUTUBE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH}?{urlencode(params)}"


def meta_oauth_url(state: str) -> str:
    if not (settings.meta_app_id and settings.meta_app_secret):
        raise SocialError("Meta OAuth is not configured. Set META_APP_ID and META_APP_SECRET.")
    params = {
        "client_id": settings.meta_app_id,
        "redirect_uri": settings.meta_redirect_uri,
        "response_type": "code",
        "scope": ",".join(META_SCOPES),
        "state": state,
    }
    return f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth?{urlencode(params)}"


# ─────────────────────────────── token exchange ───────────────────────────────

def google_exchange_code(code: str) -> dict:
    r = httpx.post(
        GOOGLE_TOKEN,
        data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    j = _check(r, "Google token exchange")
    expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=int(j.get("expires_in", 3600)))
    return {
        "access_token": j["access_token"],
        "refresh_token": j.get("refresh_token", ""),
        "expires_at": expiry,
        "scopes": j.get("scope", ""),
    }


def google_refresh(refresh_token: str) -> dict:
    r = httpx.post(
        GOOGLE_TOKEN,
        data={
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    j = _check(r, "Google token refresh")
    expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=int(j.get("expires_in", 3600)))
    return {"access_token": j["access_token"], "expires_at": expiry}


def meta_exchange_code(code: str) -> dict:
    r = httpx.get(
        f"{GRAPH}/oauth/access_token",
        params={
            "client_id": settings.meta_app_id,
            "client_secret": settings.meta_app_secret,
            "redirect_uri": settings.meta_redirect_uri,
            "code": code,
        },
        timeout=30,
    )
    j = _check(r, "Meta token exchange")
    # exchange short-lived token for a long-lived (~60 day) token
    r2 = httpx.get(
        f"{GRAPH}/oauth/access_token",
        params={
            "grant_type": "fb_exchange_token",
            "client_id": settings.meta_app_id,
            "client_secret": settings.meta_app_secret,
            "fb_exchange_token": j["access_token"],
        },
        timeout=30,
    )
    j2 = _check(r2, "Meta long-lived token")
    return {"access_token": j2.get("access_token", j["access_token"]), "expires_in": j2.get("expires_in", 5184000)}


# ─────────────────────────────── YouTube ───────────────────────────────

def yt_get(access_token: str, path: str, params: dict) -> dict:
    r = httpx.get(f"{YT_API}/{path}", params=params, headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
    return _check(r, f"YouTube {path}")


def youtube_channel(access_token: str) -> dict:
    j = yt_get(
        access_token,
        "channels",
        {"part": "snippet,statistics,contentDetails", "mine": "true"},
    )
    items = j.get("items", [])
    if not items:
        raise SocialError("No YouTube channel found for this Google account.")
    c = items[0]
    return {
        "external_id": c["id"],
        "title": c["snippet"].get("title", ""),
        "handle": c["snippet"].get("customUrl", ""),
        "uploads_playlist": c["contentDetails"]["relatedPlaylists"].get("uploads", ""),
        "subscribers": int(c["statistics"].get("subscriberCount", 0)),
        "views": int(c["statistics"].get("viewCount", 0)),
        "video_count": int(c["statistics"].get("videoCount", 0)),
        "thumbnail": c["snippet"].get("thumbnails", {}).get("default", {}).get("url", ""),
    }


def youtube_list_videos(access_token: str, uploads_playlist: str, max_results: int = 50) -> list[dict]:
    """List recent uploads with full statistics + content details."""
    r = httpx.get(
        f"{YT_API}/playlistItems",
        params={"part": "contentDetails", "playlistId": uploads_playlist, "maxResults": min(max_results, 50)},
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    items = _check(r, "YouTube playlistItems").get("items", [])
    ids = [it["contentDetails"]["videoId"] for it in items if it.get("contentDetails", {}).get("videoId")]
    if not ids:
        return []
    out = []
    for i in range(0, len(ids), 50):
        chunk = ids[i : i + 50]
        v = yt_get(
            access_token,
            "videos",
            {"part": "snippet,statistics,contentDetails", "id": ",".join(chunk)},
        )
        for it in v.get("items", []):
            sn, st, cd = it["snippet"], it.get("statistics", {}), it.get("contentDetails", {})
            out.append(
                {
                    "external_id": it["id"],
                    "title": sn.get("title", ""),
                    "description": sn.get("description", ""),
                    "published_at": sn.get("publishedAt"),
                    "thumbnail": sn.get("thumbnails", {}).get("high", {}).get("url", ""),
                    "duration_iso": cd.get("duration", "PT0S"),
                    "views": int(st.get("viewCount", 0) or 0),
                    "likes": int(st.get("likeCount", 0) or 0),
                    "comments": int(st.get("commentCount", 0) or 0),
                    "url": f"https://www.youtube.com/watch?v={it['id']}",
                }
            )
    return out


def youtube_analytics(access_token: str, start: str, end: str) -> list[dict]:
    """Per-video daily analytics. start/end = YYYY-MM-DD."""
    params = {
        "ids": "channel==MINE",
        "startDate": start,
        "endDate": end,
        "metrics": "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained",
        "dimensions": "video",
        "sort": "-views",
        "maxResults": 200,
    }
    r = httpx.get(YT_ANALYTICS, params=params, headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
    j = _check(r, "YouTube Analytics")
    headers = [h["name"] for h in j.get("columnHeaders", [])]
    rows = []
    for row in j.get("rows", []):
        rows.append(dict(zip(headers, row)))
    return rows


def youtube_upload(access_token: str, video_path: str, title: str, description: str,
                   tags: list[str] | None = None, privacy: str = "private") -> str:
    """Resumable upload of a Shorts/video. Returns the YouTube video id."""
    meta = {
        "snippet": {"title": title[:100], "description": description[:5000], "tags": tags or []},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    init = httpx.post(
        f"https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        json=meta,
        timeout=30,
    )
    if init.status_code >= 400:
        raise SocialError(f"YouTube upload init {init.status_code}: {init.text[:400]}", status=init.status_code)
    location = init.headers.get("Location")
    if not location:
        raise SocialError("YouTube upload init returned no resumable Location header")
    with open(video_path, "rb") as f:
        body = f.read()
    put = httpx.put(
        location,
        content=body,
        headers={"Content-Type": "video/*", "Content-Length": str(len(body))},
        timeout=600,
    )
    if put.status_code >= 400:
        raise SocialError(f"YouTube upload {put.status_code}: {put.text[:400]}", status=put.status_code)
    return put.json().get("id", "")


# ─────────────────────────────── Meta (IG + FB) ───────────────────────────────

def meta_get(path: str, token: str, params: dict | None = None) -> dict:
    p = dict(params or {})
    p["access_token"] = token
    r = httpx.get(f"{GRAPH}/{path}", params=p, timeout=30)
    return _check(r, f"Meta {path}")


def meta_list_pages(user_token: str) -> list[dict]:
    """Pages the user manages, each with its linked Instagram business account."""
    j = meta_get(
        "me/accounts",
        user_token,
        {"fields": "id,name,access_token,instagram_business_account{id,username,name}"},
    )
    return j.get("data", [])


def ig_list_media(ig_user_id: str, token: str, limit: int = 50) -> list[dict]:
    j = meta_get(
        f"{ig_user_id}/media",
        token,
        {
            "fields": "id,caption,media_type,media_product_type,permalink,timestamp,thumbnail_url,media_url,like_count,comments_count",
            "limit": limit,
        },
    )
    return j.get("data", [])


def ig_media_insights(media_id: str, token: str) -> dict:
    """Insights for one IG media. Metrics differ by media type; ask the common set."""
    metrics = "reach,impressions,saved,shares,plays,total_interactions,likes,comments"
    r = httpx.get(f"{GRAPH}/{media_id}/insights", params={"metric": metrics, "access_token": token}, timeout=30)
    if r.status_code >= 400:
        # fall back to a smaller metric set (reels vs image have different valid metrics)
        r = httpx.get(
            f"{GRAPH}/{media_id}/insights", params={"metric": "reach,saved,shares,plays", "access_token": token}, timeout=30
        )
        if r.status_code >= 400:
            return {}
    out = {}
    for item in r.json().get("data", []):
        vals = item.get("values", [])
        if vals:
            out[item.get("name", "")] = vals[0].get("value", 0)
    return out


def ig_publish_reel(ig_user_id: str, token: str, video_url: str, caption: str) -> str:
    """Publish a reel from a PUBLICLY reachable video URL. Returns the media id."""
    create = httpx.post(
        f"{GRAPH}/{ig_user_id}/media",
        data={"media_type": "REELS", "video_url": video_url, "caption": caption, "access_token": token},
        timeout=60,
    )
    j = _check(create, "IG media create")
    creation_id = j.get("id")
    if not creation_id:
        raise SocialError("Instagram did not return a creation id")
    pub = httpx.post(
        f"{GRAPH}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": token},
        timeout=120,
    )
    j2 = _check(pub, "IG media publish")
    return j2.get("id", "")


def fb_list_posts(page_id: str, token: str, limit: int = 30) -> list[dict]:
    j = meta_get(
        f"{page_id}/posts",
        token,
        {"fields": "id,message,created_time,permalink_url,full_picture,shares,comments.summary(true),likes.summary(true)", "limit": limit},
    )
    return j.get("data", [])


def fb_page_insights(page_id: str, token: str, period: str = "day") -> dict:
    r = httpx.get(
        f"{GRAPH}/{page_id}/insights",
        params={
            "metric": "page_impressions,page_post_engagements,page_fan_adds,page_views_total",
            "period": period,
            "access_token": token,
        },
        timeout=30,
    )
    if r.status_code >= 400:
        return {}
    out = {}
    for item in r.json().get("data", []):
        vals = item.get("values", [])
        if vals:
            out[item.get("name", "")] = vals[-1].get("value", 0)
    return out


def fb_publish_video(page_id: str, token: str, video_url: str, description: str, title: str = "") -> str:
    """Publish a page video from a PUBLIC video URL. Returns the video id."""
    r = httpx.post(
        f"{GRAPH}/{page_id}/videos",
        data={"file_url": video_url, "description": description, "title": title, "access_token": token},
        timeout=120,
    )
    j = _check(r, "FB video publish")
    return j.get("id", "")


def parse_iso_duration(iso: str) -> float:
    """PT1M30S -> 90.0 seconds."""
    import re

    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", iso or "")
    if not m:
        return 0.0
    h, mi, s = m.groups()
    return int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)
