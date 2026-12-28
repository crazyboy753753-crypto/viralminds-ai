"""LLM provider abstraction.

Supports any OpenAI-compatible chat-completions endpoint (OpenAI, Sarvam, Groq,
local Ollama, ...) and Anthropic's Messages API.  When no provider is configured
we raise LLMNotConfigured instead of inventing output — callers fall back to a
clearly-labelled deterministic template.
"""
from __future__ import annotations

import json
import re

import httpx

from ..config import settings


class LLMError(Exception):
    pass


class LLMNotConfigured(LLMError):
    pass


def is_configured() -> bool:
    return settings.capabilities()["llm"]


def _openai_style(system: str, user: str, max_tokens: int, temperature: float) -> str:
    base = settings.llm_base_url.rstrip("/")
    if settings.llm_provider == "sarvam" and "sarvam" not in base:
        base = "https://api.sarvam.ai/v1"
    headers = {"Content-Type": "application/json"}
    if settings.llm_provider == "sarvam":
        headers["api-subscription-key"] = settings.llm_api_key
    else:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    if not settings.llm_model:
        raise LLMNotConfigured("LLM_MODEL is not set. Add the model id your provider gave you to .env")
    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    try:
        r = httpx.post(f"{base}/chat/completions", headers=headers, json=payload, timeout=90)
    except httpx.HTTPError as e:
        raise LLMError(f"LLM request failed: {e}") from e
    if r.status_code >= 400:
        raise LLMError(f"LLM {r.status_code}: {r.text[:400]}")
    data = r.json()
    try:
        return data["choices"][0]["message"]["content"] or ""
    except Exception as e:
        raise LLMError(f"Unexpected LLM response shape: {str(data)[:300]}") from e


def _anthropic(system: str, user: str, max_tokens: int, temperature: float) -> str:
    if not settings.llm_model:
        raise LLMNotConfigured("LLM_MODEL is not set. Add the Anthropic model id to .env")
    headers = {
        "x-api-key": settings.llm_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": settings.llm_model,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    try:
        r = httpx.post("https://api.anthropic.com/v1/messages", headers=headers, json=payload, timeout=90)
    except httpx.HTTPError as e:
        raise LLMError(f"LLM request failed: {e}") from e
    if r.status_code >= 400:
        raise LLMError(f"LLM {r.status_code}: {r.text[:400]}")
    data = r.json()
    parts = data.get("content", [])
    return "".join(p.get("text", "") for p in parts if p.get("type") == "text")


def complete(system: str, user: str, max_tokens: int = 1200, temperature: float = 0.8) -> str:
    if not is_configured():
        raise LLMNotConfigured(
            "LLM is not configured. Set LLM_PROVIDER, LLM_API_KEY and LLM_MODEL in .env."
        )
    if settings.llm_provider == "anthropic":
        return _anthropic(system, user, max_tokens, temperature)
    return _openai_style(system, user, max_tokens, temperature)


def _extract_json(text: str):
    """Pull the first JSON object/array out of a model reply."""
    text = text.strip()
    # strip code fences
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        i = text.find(open_c)
        j = text.rfind(close_c)
        if i != -1 and j > i:
            try:
                return json.loads(text[i : j + 1])
            except Exception:
                continue
    raise LLMError("Model reply was not valid JSON")


def complete_json(system: str, user: str, max_tokens: int = 1600, temperature: float = 0.7):
    raw = complete(system, user, max_tokens=max_tokens, temperature=temperature)
    return _extract_json(raw)
