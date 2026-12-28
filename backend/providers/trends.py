"""Trend discovery providers.

Real sources wired:
  • YouTube most-popular (needs YOUTUBE_API_KEY)  — regions: IN by default
  • Google Trends daily RSS (no key)              — https://trends.google.com/trending/rss
When no source is reachable the caller gets an empty list plus the reason; we never
fabricate trends.  DEMO_MODE adds clearly-labelled sample rows for exploring the UI.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime

import httpx

from ..config import settings


class TrendSourceError(Exception):
    pass


def _yt_trending(region: str = "IN", max_results: int = 25) -> list[dict]:
    if not settings.youtube_api_key:
        raise TrendSourceError("YOUTUBE_API_KEY is not set; YouTube trending is unavailable.")
    r = httpx.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": region,
            "maxResults": max_results,
            "key": settings.youtube_api_key,
        },
        timeout=30,
    )
    if r.status_code >= 400:
        raise TrendSourceError(f"YouTube trending {r.status_code}: {r.text[:300]}")
    out = []
    for it in r.json().get("items", []):
        sn = it.get("snippet", {})
        st = it.get("statistics", {})
        views = int(st.get("viewCount", 0) or 0)
        out.append(
            {
                "platform": "youtube",
                "kind": "topic",
                "topic": sn.get("title", ""),
                "audio_title": "",
                "license": "unknown",
                "momentum": min(100.0, round(views / 100000, 1)),
                "score": min(100.0, round(views / 100000, 1)),
                "source": "youtube_most_popular",
                "url": f"https://www.youtube.com/watch?v={it.get('id','')}",
                "notes": sn.get("channelTitle", ""),
            }
        )
    return out


def _google_trends_rss(geo: str = "IN") -> list[dict]:
    r = httpx.get(f"https://trends.google.com/trending/rss?geo={geo}", timeout=30, follow_redirects=True)
    if r.status_code >= 400:
        raise TrendSourceError(f"Google Trends RSS {r.status_code}")
    try:
        root = ET.fromstring(r.content)
    except ET.ParseError as e:
        raise TrendSourceError(f"Google Trends RSS parse error: {e}")
    ns = {"ht": "https://trends.google.com/trending/rss"}
    out = []
    for item in root.iter("item"):
        title_el = item.find("title")
        title = (title_el.text or "").strip() if title_el is not None else ""
        if not title:
            continue
        traffic = item.findtext("ht:approx_traffic", default="", namespaces=ns)
        try:
            n = float(str(traffic).replace("+", "").replace(",", ""))
            momentum = min(100.0, round((n ** 0.5) * 1.2, 1))
        except Exception:
            momentum = 30.0
        link = item.findtext("link", default="")
        out.append(
            {
                "platform": "all",
                "kind": "topic",
                "topic": title,
                "audio_title": "",
                "license": "unknown",
                "momentum": min(100.0, round(momentum, 1)),
                "score": min(100.0, round(momentum, 1)),
                "source": "google_trends_rss",
                "url": link,
                "notes": f"approx traffic: {traffic}" if traffic else "",
            }
        )
    return out[:25]


def demo_trends() -> list[dict]:
    """Clearly-labelled sample rows for DEMO_MODE only."""
    samples = [
        ("instagram", "audio", "Slow-mo transition with trending desi beat", "Demo Track A", "platform_licensed", 82),
        ("youtube", "format", "60-second mystery story with a twist ending", "", "unknown", 76),
        ("instagram", "topic", "Small shop before/after transformation", "", "unknown", 71),
        ("facebook", "topic", "Behind the scenes of a local business", "", "unknown", 64),
        ("all", "format", "POV: customer reaction to a surprise discount", "", "unknown", 69),
        ("youtube", "format", "3 things you didn't know about a common object", "", "unknown", 58),
    ]
    return [
        {
            "platform": p,
            "kind": k,
            "topic": t,
            "audio_title": a,
            "license": lic,
            "momentum": m,
            "score": m,
            "source": "demo_sample",
            "url": "",
            "notes": "SAMPLE DATA — DEMO_MODE",
        }
        for (p, k, t, a, lic, m) in samples
    ]


def fetch_all(geo: str = "IN") -> tuple[list[dict], list[str]]:
    """Return (items, errors). Never raises for a single source failure."""
    items: list[dict] = []
    errors: list[str] = []
    for fn, label in ((_yt_trending, "YouTube trending"), (_google_trends_rss, "Google Trends RSS")):
        try:
            items.extend(fn(geo) if fn is _yt_trending else fn(geo))
        except Exception as e:  # noqa: BLE001 - surface to the caller, keep other sources
            errors.append(f"{label}: {e}")
    if settings.demo_mode and not items:
        items.extend(demo_trends())
    # de-duplicate by topic
    seen, deduped = set(), []
    for it in items:
        key = (it["topic"] or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            deduped.append(it)
    deduped.sort(key=lambda x: x.get("score", 0), reverse=True)
    return deduped, errors
