"""Hook Lab — generate and evaluate opening-hook variants for a topic."""
from __future__ import annotations

import json

from ..providers import llm

TEMPLATES = [
    "Wait — nobody tells you this about {t}.",
    "Stop scrolling. This changes how you see {t}.",
    "3 things about {t} you probably didn't know.",
    "I tried {t} for 7 days — here's what happened.",
    "If you're doing {t} like this, you're losing views.",
    "This {t} trick got me more views than anything else.",
    "The truth about {t} that no one says out loud.",
    "POV: you just found out this about {t}.",
]

# simple heuristics for scoring a hook (no model needed)
POWER_WORDS = {"wait", "stop", "nobody", "truth", "secret", "never", "always", "this", "why", "how", "wrong", "mistake", "tried", "shocking"}


def _score_hook(hook: str) -> dict:
    h = hook.lower()
    words = h.split()
    power = sum(1 for w in words if w.strip(".,!?—") in POWER_WORDS)
    has_number = any(ch.isdigit() for ch in hook)
    has_question = "?" in hook
    length_ok = 4 <= len(words) <= 14
    score = 40 + power * 10 + (10 if has_number else 0) + (10 if has_question else 0) + (15 if length_ok else -10)
    return {"score": max(0, min(100, score)), "power_words": power, "has_number": has_number,
            "has_question": has_question, "length_words": len(words)}


def generate_hooks(topic: str, n: int = 5) -> list[dict]:
    """Return [{text, score, breakdown}] — LLM when available, templates otherwise."""
    hooks: list[str] = []
    if llm.is_configured():
        try:
            data = llm.complete_json(
                "You write scroll-stopping first-3-second hooks for short-form video. "
                "Reply as a JSON array of short hook strings (max 14 words each), for an Indian audience, Hinglish allowed.",
                json.dumps({"topic": topic, "count": n}),
                max_tokens=500, temperature=0.9,
            )
            if isinstance(data, list):
                hooks = [str(h) for h in data][:n]
            elif isinstance(data, dict) and isinstance(data.get("hooks"), list):
                hooks = [str(h) for h in data["hooks"]][:n]
        except Exception:  # noqa: BLE001
            hooks = []
    if not hooks:
        hooks = [t.format(t=topic) for t in TEMPLATES][:n]
    out = []
    for h in hooks:
        b = _score_hook(h)
        out.append({"text": h, "score": b["score"], "breakdown": b})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out
