"""Category assignment helpers combining rules, history, keywords and AI."""

from __future__ import annotations

import math
import sqlite3
from typing import Dict, List

from db import (
    CATEGORIES,
    get_merchant_category_rule,
    infer_category_from_history,
    set_merchant_category_rule,
)

from .ai_category_suggester import suggest_category_ai

KEYWORDS_PER_CATEGORY_ID: Dict[str, List[str]] = {
    "groceries": [
        "supermarket",
        "grocery",
        "coop",
        "conad",
        "esselunga",
        "lidl",
        "alimentari",
        "carrefour",
        "todis",
        "eurospin",
    ],
    "transport": [
        "uber",
        "taxi",
        "fuel",
        "gas",
        "metro",
        "train",
        "trenitalia",
        "italo",
        "atac",
        "atm",
        "bus",
    ],
    "housing": [
        "rent",
        "enel",
        "gas",
        "acqua",
        "condominio",
        "utility",
        "electric",
        "energia",
        "eni",
    ],
    "shopping": [
        "amazon",
        "data di inizio",
        "eshop",
        "store",
        "shop",
        "boutique",
        "temu",
        "aliexpress",
        "alibaba",
    ],
    "subscriptions": [
        "netflix",
        "spotify",
        "prime",
        "subscription",
        "abbonamento",
        "cloud",
        "membership",
    ],
    "entertainment": [
        "cinema",
        "concert",
        "ticket",
        "event",
        "theatre",
        "museum",
    ],
    "tabacchi": [
        "tabacchi",
        "tabacco",
        "sigaret",
        "sisal",
        "lotto",
        "mooney",
        "snai",
    ],
}


def _normalize_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    return text or None


def _normalize_text_lower(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    return text.lower() if text else None


def _coerce_amount(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(" ", "")
    if text.count(",") == 1 and text.count(".") <= 1:
        integer_part, decimal_part = text.rsplit(",", 1)
        integer_part = integer_part.replace(".", "")
        text = f"{integer_part}.{decimal_part}"
    try:
        return float(text)
    except ValueError:
        return None


def assign_category_by_keywords(
    merchant_clean: str, description: str | None
) -> str:
    """Keyword-based fallback returning a category_id or 'unknown'."""

    candidates = []
    for value in (merchant_clean, description):
        normalized = _normalize_text_lower(value)
        if normalized:
            candidates.append(normalized)

    for category_id, keywords in KEYWORDS_PER_CATEGORY_ID.items():
        for keyword in keywords:
            for text in candidates:
                if keyword in text:
                    return category_id
    return "unknown"


def assign_category_smart(
    conn: sqlite3.Connection,
    merchant_clean: str,
    merchant_raw: str | None,
    amount: float | str | None,
    description: str | None,
) -> str:
    """
    Decide the category_id for a transaction using layered fallbacks.
    """

    normalized_clean = _normalize_text(merchant_clean)
    if not normalized_clean:
        return "unknown"

    rule_id = get_merchant_category_rule(normalized_clean, conn=conn)
    if rule_id is not None:
        return rule_id

    hist_id = infer_category_from_history(normalized_clean, conn=conn)
    if hist_id is not None:
        set_merchant_category_rule(normalized_clean, hist_id, source="auto", conn=conn)
        return hist_id

    kw_id = assign_category_by_keywords(normalized_clean, description)
    if kw_id != "unknown":
        return kw_id

    amount_value = _coerce_amount(amount)
    raw_value = _normalize_text(merchant_raw)
    ai_id, _reason = suggest_category_ai(
        normalized_clean, raw_value, amount_value
    )
    if ai_id in CATEGORIES and ai_id != "unknown":
        set_merchant_category_rule(normalized_clean, ai_id, source="ai", conn=conn)
        return ai_id

    return "unknown"
