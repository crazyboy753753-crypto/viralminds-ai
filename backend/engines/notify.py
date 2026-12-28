"""Notifications: DB rows for the in-app bell + optional webhook (Slack/Discord/Telegram)."""
from __future__ import annotations

import httpx

from ..config import settings
from ..db import Notification


def notify(session, user_id: int, kind: str, title: str, body: str, reel_id: int | None = None) -> Notification:
    n = Notification(user_id=user_id, kind=kind, title=title, body=body, reel_id=reel_id)
    session.add(n)
    session.commit()
    if settings.notify_webhook_url:
        try:
            httpx.post(settings.notify_webhook_url, json={"text": f"*{title}*\n{body}"}, timeout=15)
        except Exception:  # noqa: BLE001 — a webhook failure must not break the workflow
            pass
    return n
