"""Content strategy + idea generator.

Generates several candidate ideas from live trends + the account's own performance
history, scores them, and marks the strongest as `chosen`.  Uses the configured LLM
when available; otherwise a deterministic template produces a clearly-labelled
skeleton (generated_by="template") so the pipeline never silently pretends to be AI.
"""
from __future__ import annotations

import json
import re
from datetime import timedelta

from sqlalchemy import select

from ..db import ContentIdea, MetricSnapshot, TrendItem, Video, utcnow
from ..providers import llm
from .analytics import latest_snapshot

STOPWORDS = set("the a an and or of to in on for with is are was were this that you your it at by from".split())


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z\u0900-\u097F]{3,}", (text or "").lower())
    return {w for w in words if w not in STOPWORDS}


def gather_context(session, user_id: int) -> dict:
    trends = session.scalars(
        select(TrendItem).order_by(TrendItem.fetched_at.desc(), TrendItem.score.desc()).limit(25)
    ).all()
    # top-performing videos for this user (by latest snapshot views)
    videos = session.scalars(
        select(Video).join(Video.account).filter(Video.account.has(user_id=user_id)).limit(100)
    ).all()
    top = []
    for v in videos:
        s = latest_snapshot(session, v.id)
        if s and s.views:
            top.append({"title": v.title, "views": s.views, "platform": v.platform,
                        "engagement": round((s.likes + s.comments + s.shares + s.saves) / max(s.views, 1), 4)})
    top.sort(key=lambda x: x["views"], reverse=True)
    return {
        "trends": [
            {"platform": t.platform, "kind": t.kind, "topic": t.topic, "audio": t.audio_title,
             "license": t.license, "score": t.score, "source": t.source, "is_demo": t.is_demo}
            for t in trends
        ],
        "top_videos": top[:8],
        "recent_topics": [v.title for v in videos[:20]],
    }


def _template_script(topic: str, hook: str, duration_sec: int) -> list[dict]:
    """A reusable short-form skeleton (clearly a draft)."""
    t = topic.strip().rstrip(".")
    return [
        {"scene": 1, "role": "hook", "text": hook, "on_screen": hook[:60], "visual": f"Bold text card: {t}", "duration_sec": 3.0, "sfx": "whoosh"},
        {"scene": 2, "role": "point", "text": f"Here is the first thing you need to know about {t}.", "on_screen": "1", "visual": "Talking-head or b-roll of the topic", "duration_sec": 6.0, "sfx": "pop"},
        {"scene": 3, "role": "point", "text": f"Second, most people get this part of {t} wrong.", "on_screen": "2", "visual": "Close-up / example clip", "duration_sec": 6.0, "sfx": "pop"},
        {"scene": 4, "role": "point", "text": f"And the third thing about {t} changes everything.", "on_screen": "3", "visual": "Reveal / result shot", "duration_sec": 6.0, "sfx": "whoosh"},
        {"scene": 5, "role": "cta", "text": "Follow for more like this — and comment what you think.", "on_screen": "Follow for more", "visual": "End card with profile handle", "duration_sec": 3.0, "sfx": "ding"},
    ]


def _template_idea(topic: str, trend: dict | None, audience: str) -> dict:
    hook = f"Wait — nobody tells you this about {topic}."
    return {
        "topic": topic,
        "target_audience": audience,
        "reason": f"Trending topic (source: {trend.get('source', 'n/a') if trend else 'n/a'}, score {round(trend.get('score', 0)) if trend else 0}).",
        "trend_relevance": f"Matched a current trend item: {topic}",
        "viral_potential": 62.0,
        "duration_sec": 24,
        "hook": hook,
        "hook_variants": [
            hook,
            f"Stop scrolling — this changes how you see {topic}.",
            f"3 things about {topic} you probably didn't know.",
        ],
        "script": _template_script(topic, hook, 24),
        "voiceover_notes": "Hindi/English mix, energetic, pause before the reveal.",
        "music": {"mood": "energetic", "note": "Pick a trending licensed audio in the platform library."},
        "editing_instructions": "Fast cuts every 2-3s, bold on-screen text, zoom punch on key words, captions burned in.",
        "caption": f"{topic} — watch till the end. Follow for more.",
        "hashtags": ["#viral", "#reels", "#trending", "#shorts", "#fyp"],
        "thumbnail_concept": f"Close-up of the subject with bold text: {topic[:40]}",
    }


def _llm_ideas(context: dict, n: int) -> list[dict]:
    system = (
        "You are a short-form video content strategist. Use ONLY the provided trends and account "
        "history. Reply as a strict JSON array of idea objects. Each object must have keys: "
        "topic, target_audience, reason, trend_relevance, viral_potential (0-100 number), "
        "duration_sec (int), hook, hook_variants (array of 3 strings), script (array of "
        "{scene,role,text,on_screen,visual,duration_sec,sfx}), voiceover_notes, music ({mood,note}), "
        "editing_instructions, caption, hashtags (array), thumbnail_concept. "
        "Write for an Indian audience, allow Hinglish. Do not promise guaranteed virality."
    )
    user = json.dumps({"context": context, "count": n}, ensure_ascii=False)
    data = llm.complete_json(system, user, max_tokens=2600, temperature=0.8)
    if isinstance(data, dict):
        data = data.get("ideas") or data.get("items") or []
    if not isinstance(data, list):
        raise ValueError("LLM did not return a list of ideas")
    return data[:n]


def _normalise_idea(d: dict) -> dict:
    def _f(v, default=0.0):
        try:
            return float(v)
        except Exception:
            return default

    script = d.get("script") or []
    if not isinstance(script, list):
        script = []
    norm_script = []
    for i, s in enumerate(script):
        if not isinstance(s, dict):
            continue
        norm_script.append({
            "scene": s.get("scene", i + 1),
            "role": s.get("role", "point"),
            "text": str(s.get("text", "")),
            "on_screen": str(s.get("on_screen", ""))[:80],
            "visual": str(s.get("visual", "")),
            "duration_sec": _f(s.get("duration_sec"), 4.0) or 4.0,
            "sfx": str(s.get("sfx", "")),
        })
    hooks = d.get("hook_variants") or []
    if not isinstance(hooks, list):
        hooks = []
    return {
        "topic": str(d.get("topic", "")).strip() or "Untitled idea",
        "target_audience": str(d.get("target_audience", "")),
        "reason": str(d.get("reason", "")),
        "trend_relevance": str(d.get("trend_relevance", "")),
        "viral_potential": max(0.0, min(100.0, _f(d.get("viral_potential"), 55.0))),
        "duration_sec": int(_f(d.get("duration_sec"), 30)),
        "hook": str(d.get("hook", "")),
        "hook_variants": [str(h) for h in hooks][:6],
        "script": norm_script,
        "voiceover_notes": str(d.get("voiceover_notes", "")),
        "music": d.get("music") if isinstance(d.get("music"), dict) else {},
        "editing_instructions": str(d.get("editing_instructions", "")),
        "caption": str(d.get("caption", "")),
        "hashtags": [str(h) for h in (d.get("hashtags") or [])][:15],
        "thumbnail_concept": str(d.get("thumbnail_concept", "")),
    }


def score_idea(session, user_id: int, idea: dict, context: dict) -> float:
    """Blend model viral_potential with trend match, audience fit and novelty."""
    trend_match = 0.0
    for t in context["trends"]:
        if _keywords(t["topic"]) & _keywords(idea["topic"]):
            trend_match = max(trend_match, t.get("score", 0) or 0)
    trend_component = min(100.0, trend_match)
    fit = 55.0
    if context["top_videos"]:
        top_kw = set()
        for v in context["top_videos"]:
            top_kw |= _keywords(v["title"])
        overlap = _keywords(idea["topic"]) & top_kw
        fit = 55.0 + (20.0 if overlap else 0.0)
    novelty = 100.0
    since = utcnow() - timedelta(days=7)
    recent = session.scalars(
        select(ContentIdea).where(ContentIdea.user_id == user_id, ContentIdea.created_at >= since)
    ).all()
    for r in recent:
        if _keywords(r.topic) & _keywords(idea["topic"]):
            novelty = 35.0
            break
    return round(
        0.45 * idea["viral_potential"] + 0.25 * trend_component + 0.20 * fit + 0.10 * novelty, 1
    )


def generate_ideas(session, user_id: int, n: int = 5, audience: str | None = None) -> list[ContentIdea]:
    context = gather_context(session, user_id)
    audience = audience or "your existing followers on connected platforms"

    raw: list[dict]
    generated_by = "template"
    if llm.is_configured():
        try:
            raw = _llm_ideas(context, n)
            generated_by = "llm"
        except Exception:  # noqa: BLE001 — keep going with template, marked honestly
            raw = []
    else:
        raw = []

    if not raw:
        # deterministic template ideas from the top trend topics (or a fallback topic)
        topics = [t["topic"] for t in context["trends"][:n]] or [
            "A useful tip in your niche", "A surprising fact in your niche", "A behind-the-scenes moment",
        ]
        raw = [_template_idea(topic, context["trends"][i] if i < len(context["trends"]) else None, audience)
               for i, topic in enumerate(topics)]

    ideas: list[ContentIdea] = []
    for d in raw[:n]:
        norm = _normalise_idea(d)
        sc = score_idea(session, user_id, norm, context)
        idea = ContentIdea(
            user_id=user_id,
            topic=norm["topic"],
            target_audience=norm["target_audience"],
            reason=norm["reason"],
            trend_relevance=norm["trend_relevance"],
            viral_potential=norm["viral_potential"],
            duration_sec=norm["duration_sec"],
            hook=norm["hook"],
            hook_variants_json=json.dumps(norm["hook_variants"], ensure_ascii=False),
            script_json=json.dumps(norm["script"], ensure_ascii=False),
            voiceover_notes=norm["voiceover_notes"],
            music_json=json.dumps(norm["music"], ensure_ascii=False),
            editing_instructions=norm["editing_instructions"],
            caption=norm["caption"],
            hashtags_json=json.dumps(norm["hashtags"], ensure_ascii=False),
            thumbnail_concept=norm["thumbnail_concept"],
            score=sc,
            chosen=False,
            generated_by=generated_by,
            is_demo=False,
        )
        session.add(idea)
        ideas.append(idea)
    session.flush()
    if ideas:
        best = max(ideas, key=lambda i: i.score)
        best.chosen = True
    session.commit()
    return ideas


def rescale_scenes(scenes: list[dict], total: float) -> list[dict]:
    """Scale scene durations so they add up to `total` seconds (min 1s each)."""
    cur = sum(float(s.get("duration_sec") or 4) for s in scenes) or 1.0
    k = float(total) / cur
    out = []
    for s in scenes:
        t = dict(s)
        t["duration_sec"] = round(max(1.0, float(s.get("duration_sec") or 4) * k), 2)
        out.append(t)
    return out


def idea_from_topic(session, user_id: int, topic: str, duration_sec: int | None = None) -> ContentIdea:
    """Create a quick template idea for a topic the user typed (no LLM needed)."""
    d = _template_idea(topic.strip(), None, "your existing followers on connected platforms")
    if duration_sec:
        d["script"] = rescale_scenes(d["script"], duration_sec)
        d["duration_sec"] = duration_sec
    norm = _normalise_idea(d)
    idea = ContentIdea(
        user_id=user_id, topic=norm["topic"], target_audience=norm["target_audience"],
        reason="Created from your topic request.", trend_relevance="",
        viral_potential=norm["viral_potential"], duration_sec=norm["duration_sec"],
        hook=norm["hook"], hook_variants_json=json.dumps(norm["hook_variants"], ensure_ascii=False),
        script_json=json.dumps(norm["script"], ensure_ascii=False),
        voiceover_notes=norm["voiceover_notes"], music_json=json.dumps(norm["music"], ensure_ascii=False),
        editing_instructions=norm["editing_instructions"], caption=norm["caption"],
        hashtags_json=json.dumps(norm["hashtags"], ensure_ascii=False),
        thumbnail_concept=norm["thumbnail_concept"], score=60.0, chosen=True,
        generated_by="template", is_demo=False,
    )
    session.add(idea)
    session.commit()
    return idea
