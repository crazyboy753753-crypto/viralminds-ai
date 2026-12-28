"""DEMO_MODE seeding — clearly-labelled sample data so the UI is explorable with no keys.

Every seeded row carries is_demo=True and the UI shows a DEMO badge.  It is never
merged with real analytics and the daily workflow ignores demo accounts (status='demo').
"""
from __future__ import annotations

import json
from datetime import timedelta

from sqlalchemy import select

from .db import Account, FollowerSnapshot, MetricSnapshot, TrendItem, User, Video, utcnow


def _retention(dur: float, hook_hold: float = 0.72) -> list:
    pts = []
    for i in range(11):
        sec = round(dur * i / 10, 1)
        if sec <= 3:
            frac = 1.0 - (1 - hook_hold) * (sec / 3)
        else:
            frac = hook_hold * (1 - 0.55 * (sec - 3) / max(dur - 3, 1))
        pts.append([sec, round(max(frac, 0.05), 3)])
    return pts


SAMPLE_VIDEOS = [
    ("Mystery of the locked shop", 34, 48000, 3200, 210, 180, 420, 0.61),
    ("3 things about passport photos", 28, 21000, 1400, 95, 60, 190, 0.48),
    ("Before / after print shop makeover", 41, 9200, 700, 44, 30, 90, 0.39),
    ("Why your reel isn't getting views", 38, 15000, 980, 130, 70, 210, 0.52),
]


def seed_demo(db, user: User) -> dict:
    existing = db.scalars(select(Account).where(Account.user_id == user.id, Account.is_demo == True)).all()  # noqa: E712
    if existing:
        return {"seeded": False, "reason": "demo accounts already exist"}

    now = utcnow()
    accounts = []
    for platform, handle, name, followers in [
        ("youtube", "@democreator", "Demo Creator Channel", 12400),
        ("instagram", "@demo.creator", "Demo Creator", 8600),
        ("facebook", "Demo Page", "Demo Page", 5300),
    ]:
        acc = Account(
            user_id=user.id, platform=platform, external_id=f"demo-{platform}", handle=handle,
            display_name=name, status="demo", is_demo=True, access_token="",
            meta_json=json.dumps({"subscribers": followers, "followers": followers}),
            last_synced_at=now,
        )
        db.add(acc)
        accounts.append(acc)
    db.flush()

    for acc in accounts:
        for i in range(7):
            db.add(FollowerSnapshot(account_id=acc.id, captured_at=now - timedelta(days=6 - i),
                                    followers=int((acc.meta.get("followers", 1000)) * (0.9 + 0.02 * i)), is_demo=True))

    for acc in accounts:
        for title, dur, views, likes, comments, shares, saves, comp in SAMPLE_VIDEOS:
            v = Video(account_id=acc.id, platform=acc.platform, external_id=f"demo-{acc.platform}-{title[:20]}",
                      title=title, description="Demo sample video", url="", published_at=now - timedelta(days=3),
                      duration_sec=dur, is_demo=True)
            db.add(v)
            db.flush()
            db.add(MetricSnapshot(
                video_id=v.id, captured_at=now, views=views, likes=likes, comments=comments,
                shares=shares, saves=saves, impressions=int(views * 1.8), reach=views,
                watch_time_sec=views * dur * comp / 60, avg_view_duration=round(dur * comp, 1),
                completion_rate=comp, retention_json=json.dumps(_retention(dur)),
                source="demo", is_demo=True,
            ))

    from .providers.trends import demo_trends

    for t in demo_trends():
        db.add(TrendItem(platform=t["platform"], kind=t["kind"], topic=t["topic"], audio_title=t["audio_title"],
                         license=t["license"], momentum=t["momentum"], score=t["score"], source="demo_sample",
                         notes=t["notes"], is_demo=True))
    db.commit()
    return {"seeded": True, "accounts": len(accounts), "videos": len(SAMPLE_VIDEOS) * len(accounts)}
