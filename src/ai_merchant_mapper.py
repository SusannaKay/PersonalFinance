"""Optional AI-assisted merchant mapping with caching.

This module is intentionally optional: the ingestion + cleaning pipeline works
fully offline, and AI lookups are only triggered when enabled via environment
variables. Each unique ``merchant_raw`` is mapped at most once and the result is
cached on disk so we never burn API calls repeatedly."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional
from urllib import error, request

from dotenv import load_dotenv

load_dotenv()

CONFIG_PATH = Path("config/merchant_ai_mappings.json")
AI_ENABLED = os.getenv("BANK_CLEANER_AI_ENABLED", "0").lower() in {"1", "true", "yes"}
API_KEY = os.getenv("BANK_CLEANER_AI_KEY") or os.getenv("OPENAI_API_KEY")
MODEL_NAME = os.getenv("BANK_CLEANER_AI_MODEL", "gpt-4o-mini")
API_ENDPOINT = os.getenv(
    "BANK_CLEANER_AI_ENDPOINT",
    "https://api.openai.com/v1/chat/completions",
)

_CACHE: Optional[Dict[str, str]] = None
_CACHE_HITS_RUN = 0
_AI_CALLS_RUN = 0


def load_ai_mappings() -> Dict[str, str]:
    """Return the cached AI suggestions from disk."""

    global _CACHE
    if _CACHE is not None:
        return _CACHE

    if CONFIG_PATH.exists():
        try:
            _CACHE = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            _CACHE = {}
    else:
        _CACHE = {}
    return _CACHE


def save_ai_mappings(mappings: Dict[str, str]) -> None:
    """Persist the AI suggestion cache."""

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(mappings, indent=2, ensure_ascii=False), encoding="utf-8")


def _call_ai(prompt: str) -> Optional[str]:
    if not API_KEY:
        return None

    global _AI_CALLS_RUN
    _AI_CALLS_RUN += 1

    payload = json.dumps(
        {
            "model": MODEL_NAME,
            "messages": [
                {
                    "role": "system",
                    "content": "You clean bank statement merchant descriptions.",
                },
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 32,
            "temperature": 0.2,
        }
    ).encode("utf-8")

    req = request.Request(
        API_ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
    )

    try:
        with request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8")
            data = json.loads(body)
    except (error.URLError, error.HTTPError, TimeoutError, json.JSONDecodeError):
        return None

    try:
        suggestion = data["choices"][0]["message"]["content"].strip()
        return suggestion or None
    except (KeyError, IndexError, AttributeError):
        return None


def suggest_merchant_clean(merchant_raw: str) -> Optional[str]:
    """Return an AI-suggested merchant name, caching by raw text."""

    if not AI_ENABLED or not merchant_raw:
        return None

    merchant_key = merchant_raw.strip()
    if not merchant_key:
        return None

    cache = load_ai_mappings()
    if merchant_key in cache:
        global _CACHE_HITS_RUN
        _CACHE_HITS_RUN += 1
        return cache[merchant_key]

    prompt = (
        "You clean bank statement merchant descriptions. From this raw text, return "
        f"a short human-readable merchant name: '{merchant_key}'."
    )
    suggestion = _call_ai(prompt)
    if suggestion:
        cache[merchant_key] = suggestion
        save_ai_mappings(cache)
    return suggestion


def log_ai_stats() -> None:
    print(f"AI calls this run: {_AI_CALLS_RUN}")
    print(f"Cached merchant mappings used: {_CACHE_HITS_RUN}")
