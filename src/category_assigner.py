"""Category assignment helpers combining rules, history, keywords and local hints."""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from db import (
    CATEGORIES,
    CATEGORY_ALIAS_TO_ID,
    CATEGORY_LABEL_TO_ID,
    get_merchant_category_rule,
    infer_category_from_history,
    set_merchant_category_rule,
)

from .amount_utils import normalize_amount_value

logger = logging.getLogger(__name__)

HINTS_PATH = Path("config/merchant_category_hints.json")

MIN_TOKEN_LENGTH = 3
TOKEN_STOPWORDS = {
    "roma",
    "italia",
    "italy",
    "srl",
    "srls",
    "spa",
    "snc",
    "sas",
    "ltda",
    "coop",
    "roma",
    "milano",
    "torino",
    "napoli",
    "bologna",
    "ital",
}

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
        "iper",
        "gs supermercati",
        "pam",
        "ipercoop",
        "iper la grande",
        "md discount",
        "craispesa",
        "simply market",
        "alimentare",
        "tod is",
    ],
    "transport": [
        "uber",
        "taxi",
        "fuel",
        "gas station",
        "stazione di servizio",
        "benzina",
        "distributore carburante",
        "metro",
        "train",
        "trenitalia",
        "italo",
        "atac",
        "atm",
        "bus",
        "tram",
        "sharing",
        "car sharing",
        "rent a car",
        "carburante",
        "tamoil",
        "eni station",
        "shell",
        "flixbus",
        "autostrade",
        "pedaggio",
    ],
    "housing": [
        "rent",
        "enel",
        "bolletta gas",
        "gas naturale",
        "utenza gas",
        "acqua",
        "condominio",
        "utility",
        "electric",
        "energia",
        "eni",
        "hera",
        "acea",
        "illumia",
        "sorgenia",
        "luce",
        "imutari",
        "affitto",
        "condom",
        "ikea",
        "brico",
    ],
    "shopping": [
        "amazon",
        "eshop",
        "store",
        "shop",
        "boutique",
        "temu",
        "aliexpress",
        "alibaba",
        "decathlon",
        "unieuro",
        "mediaworld",
        "zalando",
        "shein",
        "coins",
        "kasanova",
    ],
    "subscriptions": [
        "netflix",
        "spotify",
        "prime",
        "subscription",
        "abbonamento",
        "cloud",
        "membership",
        "icloud",
        "onedrive",
        "storage",
        "canone",
        "gympass",
        "palestra",
    ],
    "ristoranti-delivery": [
        "alice pizza",
        "bar",
        "bistrot",
        "burger",
        "caffe",
        "delivery",
        "deliveroo",
        "food delivery",
        "forchetta",
        "gelat",
        "glovo",
        "just eat",
        "justeat",
        "kfc",
        "mcdonald",
        "mc donald",
        "mychef",
        "osteria",
        "panificio",
        "pizzeria",
        "ristorante",
        "restaurant",
        "sarni",
        "sushi",
        "trattoria",
        "ubereats",
    ],
    "entertainment": [
        "cinema",
        "concert",
        "ticket",
        "event",
        "theatre",
        "museum",
        "pub",
        "wine",
        "gaming",
        "steam",
    ],
    "tabacchi": [
        "tabacchi",
        "tabacco",
        "sigaret",
        "sisal",
        "lotto",
        "mooney",
        "snai",
        "tabaccheria",
    ],
    "health": [
        "farmacia",
        "pharmacy",
        "clinic",
        "ospedale",
        "osped",
        "medic",
        "dentist",
        "dentista",
        "doctolib",
        "psicolog",
        "fisioterap",
    ],
    "travel": [
        "hotel",
        "airbnb",
        "viagg",
        "viator",
        "booking",
        "expedia",
        "ryanair",
        "easyjet",
        "lufthansa",
        "volotea",
        "wizzair",
        "wizz air",
        "hostelworld",
        "trivago",
    ],
    "car": [
        "parking",
        "garage",
        "autolavaggio",
        "autolav",
        "norauto",
        "autofficina",
        "gommista",
        "autoricambi",
        "assicurazione auto",
    ],
    "work": [
        "stipend",
        "salary",
        "paga",
        "rimborso spese",
        "freelance",
        "fattura",
        "bonus",
    ],
    "investments": [
        "trading",
        "degiro",
        "etoro",
        "binance",
        "invest",
        "accumulo",
        "crowdfunding",
        "banca investimenti",
        "broker",
    ],
    "pets": [
        "pet",
        "animali",
        "zooplus",
        "arcaplanet",
        "monge",
        "royal canin",
    ],
}

DEFAULT_HINTS: Dict[str, str] = {
    "trenitalia": "transport",
    "italo": "transport",
    "flixbus": "transport",
    "uber": "transport",
    "coop": "groceries",
    "conad": "groceries",
    "lidl": "groceries",
    "amazon": "shopping",
    "ikea": "housing",
    "doctolib": "health",
    "farmacia": "health",
    "spotify": "subscriptions",
    "netflix": "subscriptions",
    "airbnb": "travel",
    "booking": "travel",
    "ryanair": "travel",
    "easyjet": "travel",
    "snai": "tabacchi",
    "mooney": "tabacchi",
    "alice pizza": "ristoranti-delivery",
    "mcdonald": "ristoranti-delivery",
    "mc donald": "ristoranti-delivery",
    "just eat": "ristoranti-delivery",
    "justeat": "ristoranti-delivery",
    "glovo": "ristoranti-delivery",
    "deliveroo": "ristoranti-delivery",
    "hostelworld": "travel",
    "adr mobility": "transport",
    "ovh": "subscriptions",
    "ikea italia": "housing",
    "esselunga": "groceries",
}

_HINTS_CACHE: Dict[str, str] | None = None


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


def _tokenize_text(value: str) -> List[str]:
    lowered = value.lower()
    tokens = re.split(r"[^a-z0-9]+", lowered)
    results: List[str] = []
    for token in tokens:
        if len(token) < MIN_TOKEN_LENGTH:
            continue
        if token in TOKEN_STOPWORDS:
            continue
        results.append(token)
    return results


def _load_hint_map() -> Dict[str, str]:
    global _HINTS_CACHE
    if _HINTS_CACHE is not None:
        return _HINTS_CACHE

    hint_map: Dict[str, str] = {}
    for key, category_id in DEFAULT_HINTS.items():
        normalized_key = (key or "").strip().lower()
        if normalized_key and category_id in CATEGORIES:
            hint_map[normalized_key] = category_id

    if HINTS_PATH.exists():
        try:
            payload = json.loads(HINTS_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        if isinstance(payload, dict):
            for raw_hint, raw_category in payload.items():
                hint_key = str(raw_hint or "").strip().lower()
                category_candidate = str(raw_category or "").strip()
                if not hint_key:
                    continue
                candidate_lower = category_candidate.lower()
                normalized_category = None
                if category_candidate in CATEGORIES:
                    normalized_category = category_candidate
                elif candidate_lower in CATEGORY_ALIAS_TO_ID:
                    normalized_category = CATEGORY_ALIAS_TO_ID[candidate_lower]
                else:
                    for label, cat_id in CATEGORY_LABEL_TO_ID.items():
                        if label.lower() == candidate_lower:
                            normalized_category = cat_id
                            break
                if normalized_category and normalized_category in CATEGORIES:
                    hint_map[hint_key] = normalized_category
    _HINTS_CACHE = hint_map
    return hint_map


def _collect_text_candidates(values: Sequence[object | None]) -> List[str]:
    candidates: List[str] = []
    for value in values:
        normalized = _normalize_text_lower(value)
        if normalized:
            candidates.append(normalized)
    return candidates


def assign_category_by_keywords(
    merchant_clean: str, description: str | None
) -> str:
    """Keyword-based fallback returning a category_id or 'unknown'."""

    candidates = _collect_text_candidates((merchant_clean, description))

    for category_id, keywords in KEYWORDS_PER_CATEGORY_ID.items():
        for keyword in keywords:
            for text in candidates:
                if keyword in text:
                    return category_id
    return "unknown"


def assign_category_by_hints(
    merchant_clean: str, merchant_raw: str | None, description: str | None
) -> str:
    """
    Match against the local merchant hint map to emulate manual research.
    """

    hint_map = _load_hint_map()
    if not hint_map:
        return "unknown"
    candidates = _collect_text_candidates(
        (
            merchant_clean,
            merchant_raw,
            description,
        )
    )
    for hint, category_id in hint_map.items():
        for text in candidates:
            if hint in text:
                return category_id
    return "unknown"


def _infer_from_transactions(
    conn: sqlite3.Connection,
    merchant_clean: str,
    min_ratio: float = 0.7,
    min_count: int = 2,
) -> Optional[str]:
    """
    Search transactions that contain any of the merchant tokens as substring.
    """

    tokens = _tokenize_text(merchant_clean)
    if not tokens:
        return None

    checked: set[str] = set()
    best_match: Optional[str] = None
    best_count = 0
    cur = conn.cursor()
    for token in tokens:
        if token in checked:
            continue
        checked.add(token)
        pattern = f"%{token}%"
        cur.execute(
            """
            SELECT category_id, COUNT(*) as usage_count
            FROM transactions
            WHERE merchant_clean LIKE ?
            GROUP BY category_id
            ORDER BY usage_count DESC
            """,
            (pattern,),
        )
        rows = cur.fetchall()
        if not rows:
            continue
        total = sum(row[1] or 0 for row in rows)
        if total < min_count:
            continue
        category_id, count = rows[0]
        if not category_id:
            continue
        ratio = count / total if total else 0.0
        if ratio >= min_ratio and count > best_count:
            best_match = category_id
            best_count = count
    return best_match


def _infer_from_overrides(
    conn: sqlite3.Connection,
    merchant_clean: str,
) -> Optional[str]:
    tokens = _tokenize_text(merchant_clean)
    if not tokens:
        return None
    checked: set[str] = set()
    cur = conn.cursor()
    for token in tokens:
        if token in checked:
            continue
        checked.add(token)
        pattern = f"%{token}%"
        cur.execute(
            """
            SELECT category_id
            FROM merchant_category_overrides
            WHERE merchant_clean LIKE ?
            LIMIT 1
            """,
            (pattern,),
        )
        row = cur.fetchone()
        if row and row[0] in CATEGORIES:
            return row[0]
    return None


def infer_category_from_similar_names(
    conn: sqlite3.Connection,
    merchant_clean: str,
) -> Optional[str]:
    """
    Combine fuzzy lookups on previous transactions and manual overrides.
    """

    match = _infer_from_transactions(conn, merchant_clean)
    if match:
        return match
    return _infer_from_overrides(conn, merchant_clean)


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
        logger.debug("category decided by rule: merchant=%r -> %s", normalized_clean, rule_id)
        return rule_id

    hist_id = infer_category_from_history(normalized_clean, conn=conn)
    if hist_id is not None:
        set_merchant_category_rule(normalized_clean, hist_id, source="auto", conn=conn)
        logger.debug("category decided by history: merchant=%r -> %s", normalized_clean, hist_id)
        return hist_id

    hint_id = assign_category_by_hints(
        normalized_clean,
        merchant_raw,
        description,
    )
    if hint_id in CATEGORIES and hint_id != "unknown":
        logger.debug("category decided by hint: merchant=%r -> %s", normalized_clean, hint_id)
        return hint_id

    kw_id = assign_category_by_keywords(normalized_clean, description)
    if kw_id != "unknown":
        logger.debug("category decided by keyword: merchant=%r -> %s", normalized_clean, kw_id)
        return kw_id

    similar_id = infer_category_from_similar_names(conn, normalized_clean)
    if similar_id in CATEGORIES and similar_id != "unknown":
        set_merchant_category_rule(
            normalized_clean, similar_id, source="auto", conn=conn
        )
        logger.debug("category decided by similarity: merchant=%r -> %s", normalized_clean, similar_id)
        return similar_id

    amount_value = normalize_amount_value(amount)
    if amount_value is not None and amount_value > 0:
        logger.debug("category decided by amount sign fallback: merchant=%r -> work", normalized_clean)
        return "work"

    logger.debug("category unresolved: merchant=%r -> unknown", normalized_clean)
    return "unknown"
