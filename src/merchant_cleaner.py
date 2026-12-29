"""Turns the raw description of a bank movement into a readable merchant name.

Prefixes, card numbers and other noise are stripped, then the result is matched
against known names: the built-in ones and those in config/merchant_names.json.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional


NAMES_PATH = Path("config/merchant_names.json")

# Common prefixes and suffixes found in raw statements. Stored uppercase for a
# quick case-insensitive comparison.
PREFIXES = (
    "STRP*",
    "AMZ*",
    "POS ",
    "CARD ",
    "TRN ",
    "ECOM ",
    "ECOMMERCE ",
    "PAYPAL *",
    "PAGAMENTO CON CARTA -",
    "PAGAMENTO CON CARTA",
    "PAGAMENTO INTERNET -",
    "PAGAMENTO INTERNET",
    "ADDEBITO DIRETTO SDD -",
    "ADDEBITO DIRETTO SDD",
    "ADDEBITO DIRETTO",
)

NOISE_WORDS = (
    "ONLINE PAYMENT",
    "E-COMMERCE",
    "ECOMMERCE",
    "PURCHASE",
    "CARDMEMBER SERV",
    "SUBSCRIPTION",
    "SDD CORE",
    "DIGIT",
)

PHRASES_TO_STRIP = (
    "PAGAMENTO CON CARTA",
    "PAGAMENTO INTERNET",
    "ADDEBITO DIRETTO SDD",
    "ADDEBITO DIRETTO",
)

PATTERN_REPLACEMENTS = [
    re.compile(r"CARTA\*\d+"),
    re.compile(r"VISA DIGIT[- ]?\d{2}[: ]?\d{2}"),
    re.compile(r"DIGIT[- ]?\d{2}[: ]?\d{2}"),
    re.compile(r"SDD CORE[: ]+[A-Z0-9]+"),
    re.compile(r"HTTPS?://\S+"),
]

LONG_DIGIT_PATTERN = re.compile(r"\d{7,}")
NON_ALNUM_PATTERN = re.compile(r"[^A-Z0-9 '&/.,-]")
WHITESPACE_PATTERN = re.compile(r"\s+")
SUMUP_MARKER_PATTERN = re.compile(r"SUMUP\s*\*")
DATE_AFTER_SUMUP_PATTERN = re.compile(r"\d{4}[-/.]\d{2}[-/.]\d{2}")

KNOWN_MERCHANTS: Dict[str, str] = {
    "uber": "Uber",
    "amz": "Amazon",
    "amazon": "Amazon",
    "netflix": "Netflix",
    "spotify": "Spotify",
    "apple": "Apple",
    "google": "Google",
    "starbucks": "Starbucks",
    "mcdonald": "McDonald's",
    "stripe": "Stripe",
    "trenitalia": "Trenitalia",
    "todis": "Todis",
    "eurospin": "Eurospin",
    "cooltra": "Cooltra",
    "tabacchi": "Tabacchi",
    "alice pizza": "Alice Pizza",
    "paypal": "PayPal",
    "primark": "Primark",
    "sumup": "SumUp",
    "openai": "OpenAI",
}


@lru_cache(maxsize=1)
def _known_merchants() -> Dict[str, str]:
    """Built-in names plus the user's own, read from config/merchant_names.json."""

    try:
        own = json.loads(NAMES_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        own = {}
    if not isinstance(own, dict):
        own = {}
    return {**KNOWN_MERCHANTS, **{str(needle).strip().lower(): str(name) for needle, name in own.items() if str(needle).strip()}}


def _normalize_casing(value: str) -> str:
    """Return a human-friendly title case without breaking acronyms."""

    if not value:
        return value
    acronym_allowlist = {"ATM", "SDD", "POS", "SEPA", "IBAN"}
    normalized_parts = []
    for part in value.split():
        clean_part = part.strip()
        if clean_part.upper() in acronym_allowlist:
            normalized_parts.append(clean_part.upper())
        else:
            normalized_parts.append(clean_part.lower().title())
    return " ".join(normalized_parts)


def _extract_sumup_submerchant(value: str) -> Optional[str]:
    """Return the merchant portion that follows 'SUMUP *' up to the date, if any."""

    match = SUMUP_MARKER_PATTERN.search(value)
    if not match:
        return None

    start = match.end()
    date_match = DATE_AFTER_SUMUP_PATTERN.search(value, start)
    end = date_match.start() if date_match else len(value)
    candidate = value[start:end].strip(" -_/.,")
    return candidate or None


def clean_merchant(merchant_raw: str) -> str:
    """Return a cleaned merchant name suitable for reporting."""

    if merchant_raw is None:
        return ""
    try:
        if merchant_raw != merchant_raw:  # Handles NaN-like objects.
            return ""
    except Exception:
        pass

    text = str(merchant_raw).strip()
    if not text:
        return ""

    working = text.upper()

    for prefix in PREFIXES:
        if working.startswith(prefix):
            working = working[len(prefix) :].lstrip()
            break

    for noise in NOISE_WORDS:
        working = working.replace(noise, " ")

    for phrase in PHRASES_TO_STRIP:
        working = working.replace(phrase, " ")

    for pattern in PATTERN_REPLACEMENTS:
        working = pattern.sub(" ", working)

    sumup_candidate = _extract_sumup_submerchant(working)
    if sumup_candidate:
        working = sumup_candidate

    parts = [part.strip() for part in working.split("-") if part.strip()]
    if parts:
        selected = None
        for part in reversed(parts):
            letters = sum(1 for ch in part if ch.isalpha())
            if letters >= 3 and len(part) >= 4:
                selected = part
                break
        working = selected or parts[-1]

    working = LONG_DIGIT_PATTERN.sub(" ", working)
    working = NON_ALNUM_PATTERN.sub(" ", working)
    working = WHITESPACE_PATTERN.sub(" ", working).strip()

    if not working:
        return ""

    working_lower = working.lower()
    for needle, canonical in _known_merchants().items():
        if needle in working_lower:
            return canonical

    return _normalize_casing(working)


def is_readable(merchant_clean: str) -> bool:
    """Determine whether a cleaned merchant name counts as readable."""

    if not merchant_clean:
        return False

    text = merchant_clean.strip()
    if not text:
        return False

    if not any(char.isalpha() for char in text):
        return False

    if len(text) < 3 or len(text) > 40:
        return False

    if LONG_DIGIT_PATTERN.search(text):
        return False

    return True
