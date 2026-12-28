"""Voice assistant — turns a spoken/typed command into an action.

Supports Hindi, English and Hinglish.  Intent detection is rule-based (works with no
LLM) and can be sharpened by the configured LLM.  Publishing via voice is BLOCKED by
design: an approval must come from the authenticated approval card.
"""
from __future__ import annotations

import json
import re

from sqlalchemy import select

from ..db import ContentIdea, Reel, TrendItem, Video, VoiceLog
from ..providers import llm
from . import hooks as hooks_engine, reports, strategy
from .analytics import latest_snapshot
from .viral import analyze_video

PUBLISH_WORDS = ["upload", "publish", "post kar", "post karo", "daal do", "dal do", "send kar do", "go live", "share kar do"]
CREATE_WORDS = ["banao", "banado", "banade", "make a reel", "make reel", "create reel", "create a reel", "naya reel", "new reel", "generate reel", "reel bana"]
TREND_WORDS = ["trending", "trend", "kya chal raha", "what's hot", "whats hot"]
GROWTH_WORDS = ["growth", "report", "30 din", "30 days", "7 din", "7 days", "last month", "pichle"]
WHY_WORDS = ["views kyun", "views nahi", "why no views", "why views", "kyun nahi aaye", "low views", "views down", "views kam"]
HOOK_WORDS = ["hook", "powerful karo", "strong karo", "improve hook"]
STATUS_WORDS = ["status", "kya haal", "ready hai", "kya chal raha", "what's the status"]


def classify(text: str) -> str:
    t = (text or "").lower()
    if any(w in t for w in PUBLISH_WORDS):
        return "publish"
    if any(w in t for w in WHY_WORDS):
        return "why_views"
    if any(w in t for w in HOOK_WORDS):
        return "edit_hook"
    if any(w in t for w in TREND_WORDS):
        return "trends"
    if any(w in t for w in GROWTH_WORDS):
        return "growth_report"
    if any(w in t for w in CREATE_WORDS):
        return "create_reel"
    if any(w in t for w in STATUS_WORDS):
        return "status"
    # optional LLM fallback for anything the rules miss
    if llm.is_configured():
        try:
            data = llm.complete_json(
                "Classify the user's command about their social media manager. Reply JSON {intent} where intent is one of: "
                "create_reel, trends, growth_report, why_views, edit_hook, status, publish, help.",
                text, max_tokens=60, temperature=0.1,
            )
            if isinstance(data, dict) and data.get("intent"):
                return str(data["intent"])
        except Exception:  # noqa: BLE001
            pass
    return "help"


def _latest_ready_reel(session, user_id: int) -> Reel | None:
    return session.scalar(
        select(Reel).where(Reel.user_id == user_id, Reel.status.in_(["ready", "approved", "publishing", "published"]))
        .order_by(Reel.created_at.desc()).limit(1)
    )


def handle_command(session, user, text: str) -> dict:
    intent = classify(text)
    response = ""
    data: dict = {}

    if intent == "publish":
        response = (
            "Publishing ke liye aapka explicit approval chahiye. Main voice se publish nahi kar sakta. "
            "App me reel kholiye aur 'Approve & Publish' dabaiye."
        )
        data = {"blocked": True, "reason": "voice_cannot_approve"}

    elif intent == "create_reel":
        from ..providers import trends as trends_provider
        from .daily import store_trends

        if not session.scalar(select(TrendItem).limit(1)):
            try:
                items, _errs = trends_provider.fetch_all()
                store_trends(session, items)
            except Exception:  # noqa: BLE001 — no trends is fine, strategy falls back
                pass
        ideas = strategy.generate_ideas(session, user.id, n=5)
        chosen = next((i for i in ideas if i.chosen), ideas[0] if ideas else None)
        if not chosen:
            response = "Aaj ke liye koi idea generate nahi ho paya."
        else:
            response = (
                f"Aaj ka best idea: '{chosen.topic}' (score {chosen.score}). "
                "Reel ban rahi hai — jab ready hogi main aapko approval ke liye bhej dunga."
            )
            data = {"idea_id": chosen.id, "topic": chosen.topic, "score": chosen.score}
            # Build in the background thread so the voice reply returns immediately.
            try:
                from ..scheduler import submit_build

                submit_build(user.id, chosen.id)
                data["build_submitted"] = True
            except Exception as e:  # noqa: BLE001
                data["build_submitted"] = False
                data["build_error"] = str(e)

    elif intent == "trends":
        items = session.scalars(select(TrendItem).order_by(TrendItem.fetched_at.desc(), TrendItem.score.desc()).limit(5)).all()
        if not items:
            response = "Abhi koi trend data nahi hai. Pehle trend sync chalaiye."
        else:
            top = [i.topic for i in items[:3]]
            response = "Aaj ke top trends: " + "; ".join(top)
            data = {"trends": [{"topic": i.topic, "score": i.score, "source": i.source} for i in items]}

    elif intent == "growth_report":
        rep = reports.monthly(session, user.id)
        response = (
            f"Pichle 30 din: {rep['total_views']:,} views, engagement rate {rep['engagement_rate']:.2%}, "
            f"{rep['reels_published']} reels published."
        )
        data = rep

    elif intent == "why_views":
        videos = []
        for acc in getattr(user, "accounts", []) or []:
            videos.extend(session.scalars(select(Video).where(Video.account_id == acc.id)).all())
        if not videos:
            response = "Koi video data nahi mila. Pehle accounts connect aur sync kijiye."
        else:
            v = min(videos, key=lambda x: (latest_snapshot(session, x.id).views if latest_snapshot(session, x.id) else 0))
            report = analyze_video(session, v)
            if "error" in report:
                response = report["error"]
            else:
                h = report["hypotheses"]
                response = f"'{v.title[:60]}' ke liye: {h.get('why_views', '')}"
                data = {"video_id": v.id, "report": report}

    elif intent == "edit_hook":
        reel = _latest_ready_reel(session, user.id)
        topic = reel.title if reel else "your next video"
        hs = hooks_engine.generate_hooks(topic, n=5)
        response = "Naye hook options: " + " | ".join(h["text"] for h in hs[:3])
        if reel:
            response += " (Note: content badalne par approval dobara lena hoga.)"
        data = {"hooks": hs, "reel_id": reel.id if reel else None}

    elif intent == "status":
        reel = _latest_ready_reel(session, user.id)
        if reel:
            response = f"Latest reel: '{reel.title}' — status {reel.status}."
            data = {"reel_id": reel.id, "status": reel.status}
        else:
            response = "Abhi koi reel ready nahi hai."
    else:
        response = (
            "Main yeh kar sakta hoon: reel banao, trends batao, growth report do, "
            "'views kyun nahi aaye' samjhao, hook improve karo. Publish ke liye app me approve kijiye."
        )

    log = VoiceLog(user_id=user.id, transcript=text, intent=intent, response=response)
    session.add(log)
    session.commit()
    return {"intent": intent, "response": response, "data": data}
