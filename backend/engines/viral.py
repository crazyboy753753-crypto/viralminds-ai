"""Viral intelligence engine.

For every analysed video it produces a report that is explicit about the difference
between EVIDENCE (numbers that came from platform analytics) and HYPOTHESES (the AI's
interpretation).  Scores are computed from real metrics; nothing is invented.
"""
from __future__ import annotations

import json

from sqlalchemy import select

from ..db import MetricSnapshot, Video, ViralReport, utcnow
from ..providers import llm
from .analytics import latest_snapshot


def _safe_div(a, b, default=0.0):
    return (a / b) if b else default


def retention_stats(retention: list) -> dict:
    """retention = [[second, fraction], ...] sorted by second."""
    if not retention:
        return {"available": False}
    pts = sorted([(float(p[0]), float(p[1])) for p in retention if len(p) >= 2])
    if not pts:
        return {"available": False}
    hook_hold = None
    for sec, frac in pts:
        if sec >= 3:
            hook_hold = frac
            break
    biggest_drop = {"from_sec": 0, "to_sec": 0, "drop": 0.0}
    for i in range(1, len(pts)):
        drop = pts[i - 1][1] - pts[i][1]
        if drop > biggest_drop["drop"]:
            biggest_drop = {"from_sec": pts[i - 1][0], "to_sec": pts[i][0], "drop": round(drop, 3)}
    return {
        "available": True,
        "points": [[s, f] for s, f in pts],
        "hook_hold": hook_hold,
        "biggest_drop": biggest_drop,
        "end_fraction": pts[-1][1],
    }


def compute_scores(snap: MetricSnapshot, video: Video) -> dict:
    views = snap.views or 0
    engagement_rate = _safe_div(snap.likes + snap.comments + snap.shares + snap.saves, views)
    completion = snap.completion_rate or _safe_div(snap.avg_view_duration, video.duration_sec)

    scores = {
        "retention": round(min(100.0, completion * 100), 1) if completion else None,
        "engagement": round(min(100.0, engagement_rate * 1000), 1) if views else None,
        "hook": None,
        "packaging": None,
    }
    rstats = retention_stats(snap.retention)
    if rstats.get("available") and rstats.get("hook_hold") is not None:
        scores["hook"] = round(min(100.0, rstats["hook_hold"] * 100), 1)
    if snap.impressions:
        ctr = _safe_div(views, snap.impressions)
        scores["packaging"] = round(min(100.0, ctr * 500), 1)

    available = [v for v in scores.values() if v is not None]
    scores["overall"] = round(sum(available) / len(available), 1) if available else 0.0
    scores["completion_rate"] = round(completion, 3) if completion else None
    scores["engagement_rate"] = round(engagement_rate, 4) if views else None
    return scores


def _evidence(snap: MetricSnapshot, video: Video, scores: dict, rstats: dict) -> list[dict]:
    ev = [
        {"label": "Views", "value": f"{snap.views:,}", "note": "total views on latest snapshot"},
        {"label": "Likes", "value": f"{snap.likes:,}", "note": f"{round(scores.get('engagement_rate', 0) * 100, 2)}% of views engaged"},
        {"label": "Comments", "value": f"{snap.comments:,}", "note": "public comments"},
        {"label": "Shares", "value": f"{snap.shares:,}", "note": "platform-reported shares"},
        {"label": "Saves", "value": f"{snap.saves:,}", "note": "platform-reported saves"},
    ]
    if snap.watch_time_sec:
        ev.append({"label": "Watch time", "value": f"{round(snap.watch_time_sec / 60):,} min", "note": "total minutes watched"})
    if snap.avg_view_duration:
        ev.append({"label": "Avg view duration", "value": f"{round(snap.avg_view_duration, 1)} s", "note": f"video length {round(video.duration_sec, 1)} s"})
    if scores.get("completion_rate") is not None:
        ev.append({"label": "Completion rate", "value": f"{round(scores['completion_rate'] * 100, 1)}%", "note": "average view % (platform-reported)"})
    if rstats.get("available"):
        if rstats.get("hook_hold") is not None:
            ev.append({"label": "Hook hold (3 s)", "value": f"{round(rstats['hook_hold'] * 100, 1)}%", "note": "share still watching at 3 seconds"})
        bd = rstats["biggest_drop"]
        if bd["drop"] > 0:
            ev.append({"label": "Biggest drop", "value": f"-{round(bd['drop'] * 100, 1)}%", "note": f"between {bd['from_sec']}s and {bd['to_sec']}s"})
    if snap.impressions:
        ev.append({"label": "Impressions", "value": f"{snap.impressions:,}", "note": "times shown"})
    return ev


def _heuristic_hypotheses(snap: MetricSnapshot, video: Video, scores: dict, rstats: dict) -> dict:
    comp = scores.get("completion_rate") or 0
    eng = scores.get("engagement_rate") or 0
    parts = []
    if comp >= 0.5:
        parts.append("High completion rate — the opening and pacing kept viewers to the end.")
    elif comp > 0:
        parts.append("Low completion rate — viewers are leaving early; the first 3 seconds likely need a stronger hook.")
    if eng >= 0.05:
        parts.append("Strong engagement rate — the content prompted likes/comments/shares.")
    elif eng > 0:
        parts.append("Modest engagement — add a clear call-to-action (question or comment prompt) to lift interaction.")
    if not parts:
        parts.append("Not enough metrics yet to explain performance; re-sync analytics after the video has some views.")
    return {
        "why_views": " ".join(parts),
        "successful_elements": [
            f"Completion rate {round(comp * 100, 1)}%" if comp else "Completion data not available",
            f"Engagement rate {round(eng * 100, 2)}%" if eng else "Engagement data not available",
        ],
        "attracted_moment": (
            f"Hook hold at 3 s was {round(rstats['hook_hold'] * 100, 1)}%." if rstats.get("available") and rstats.get("hook_hold") is not None
            else "Retention graph not available from the API — check it in the platform's analytics."
        ),
        "continued_watching": "Driven by pacing and story payoff; verify against the retention graph in-app." if comp >= 0.4 else "Likely weak pacing or a slow setup.",
        "drop_off": (
            f"Biggest drop between {rstats['biggest_drop']['from_sec']}s and {rstats['biggest_drop']['to_sec']}s." if rstats.get("available") and rstats["biggest_drop"]["drop"] > 0
            else "Retention drop point unknown (retention graph not exposed by API)."
        ),
        "improvements": [
            "Strengthen the first 3 seconds (clear promise or visual surprise).",
            "Cut any filler at the start and tighten the middle.",
            "Add on-screen text + captions to hold attention without sound.",
        ],
        "reusable_format": "Yes — this topic can be reused as a recurring series if performance holds.",
        "next_video": "Make a follow-up on the same topic with a sharper hook and a stronger ending.",
        "note": "Heuristic analysis (LLM not configured). Numbers above are real; the interpretation is rule-based.",
    }


def _llm_hypotheses(snap: MetricSnapshot, video: Video, scores: dict, rstats: dict) -> dict:
    system = (
        "You are a short-form video growth analyst. You receive ONLY real analytics numbers. "
        "Never invent numbers. Clearly separate evidence from hypothesis. Reply as strict JSON with keys: "
        "why_views, successful_elements (array of 3 short strings), attracted_moment, continued_watching, "
        "drop_off, improvements (array of 3 short strings), reusable_format, next_video."
    )
    user = json.dumps({
        "title": video.title,
        "description": (video.description or "")[:400],
        "duration_sec": video.duration_sec,
        "metrics": {
            "views": snap.views, "likes": snap.likes, "comments": snap.comments,
            "shares": snap.shares, "saves": snap.saves, "impressions": snap.impressions,
            "avg_view_duration": snap.avg_view_duration, "watch_time_sec": snap.watch_time_sec,
            "completion_rate": scores.get("completion_rate"),
            "engagement_rate": scores.get("engagement_rate"),
        },
        "retention": rstats if rstats.get("available") else "not available",
        "scores": scores,
    })
    data = llm.complete_json(system, user, max_tokens=900, temperature=0.5)
    if not isinstance(data, dict):
        raise ValueError("LLM did not return an object")
    data["note"] = "AI interpretation of real analytics (LLM)."
    return data


def analyze_video(session, video: Video, snap: MetricSnapshot | None = None) -> dict:
    snap = snap or latest_snapshot(session, video.id)
    if not snap:
        return {"error": "No analytics snapshot for this video yet. Sync the account first."}
    scores = compute_scores(snap, video)
    rstats = retention_stats(snap.retention)
    evidence = _evidence(snap, video, scores, rstats)

    source = "heuristic"
    if llm.is_configured():
        try:
            hyp = _llm_hypotheses(snap, video, scores, rstats)
            source = "llm"
        except Exception as e:  # noqa: BLE001 — fall back but keep the reason visible
            hyp = _heuristic_hypotheses(snap, video, scores, rstats)
            hyp["note"] += f" (LLM failed: {e})"
    else:
        hyp = _heuristic_hypotheses(snap, video, scores, rstats)

    report = {
        "video_id": video.id,
        "title": video.title,
        "platform": video.platform,
        "scores": scores,
        "evidence": evidence,
        "retention": rstats,
        "hypotheses": hyp,
        "hypothesis_source": source,
        "is_demo": video.is_demo,
        "generated_at": utcnow().isoformat(),
    }
    return report


def analyze_and_store(session, video: Video) -> ViralReport:
    report = analyze_video(session, video)
    if "error" in report:
        raise ValueError(report["error"])
    row = ViralReport(video_id=video.id, overall_score=report["scores"].get("overall", 0),
                      report_json=json.dumps(report, ensure_ascii=False), is_demo=video.is_demo)
    session.add(row)
    session.commit()
    return row
