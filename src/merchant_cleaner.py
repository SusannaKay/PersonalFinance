"""Merchant normalization helpers for the bank-cleaner data engine.

The cleaning logic focuses on readable merchant names, stripping prefixes,
noise, and random identifiers before mapping to canonical names. Keeping this
module generic ensures it can evolve independently of any specific bank feed."""

from __future__ import annotations

import re
from typing import Dict

import pandas as pd

from .ai_merchant_mapper import suggest_merchant_clean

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


def _normalize_casing(value: str) -> str:
    """Return a human-friendly title case without breaking acronyms."""

    if not value:
        return value
    parts = value.split()
    normalized_parts = [part if part.isupper() else part.title() for part in parts]
    return " ".join(normalized_parts)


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
    for needle, canonical in KNOWN_MERCHANTS.items():
        if needle in working_lower:
            return canonical

    final_value = _normalize_casing(working)
    if is_readable(final_value):
        return final_value

    score = readability_score(final_value)
    if score < 50:
        ai_suggestion = suggest_merchant_clean(text)
        if ai_suggestion:
            cleaned = ai_suggestion.strip()
            if cleaned:
                return cleaned

    return final_value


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


def readability_score(value: str) -> float:
    """Return a coarse readability score between 0 and 100."""

    if not value:
        return 0.0

    text = value.strip()
    if not text:
        return 0.0

    length = len(text)
    if not length:
        return 0.0

    letters = sum(1 for ch in text if ch.isalpha())
    digits = sum(1 for ch in text if ch.isdigit())
    punctuation = sum(1 for ch in text if ch in "-_/\'&")

    letter_ratio = letters / length
    digit_ratio = digits / length
    punctuation_ratio = punctuation / length

    score = letter_ratio * 100
    if 4 <= length <= 30:
        score += 10
    elif length > 45:
        score -= 15
    score -= digit_ratio * 40
    score -= punctuation_ratio * 20
    score = max(0.0, min(100.0, score))
    return score


def debug_top_merchants(df: pd.DataFrame, n: int = 30) -> None:
    """Print the most frequent merchant_raw values and readability info."""

    if df.empty or "merchant_raw" not in df.columns:
        print("No merchant data available for debugging.")
        return

    sample = df.groupby("merchant_raw").size().sort_values(ascending=False).head(n)
    print("\nTop merchant occurrences (raw -> clean -> readable):")
    print("Count | Merchant Raw -> Merchant Clean | Readable")
    for merchant_raw, count in sample.items():
        mask = df["merchant_raw"] == merchant_raw
        merchant_clean_value = df.loc[mask, "merchant_clean"].mode(dropna=False)
        merchant_clean_str = merchant_clean_value.iloc[0] if not merchant_clean_value.empty else ""
        readable_flag = is_readable(merchant_clean_str)
        print(
            f"{count:<5} | {merchant_raw} -> {merchant_clean_str} | {'Yes' if readable_flag else 'No'}"
        )
