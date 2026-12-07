"""Shared helpers for normalizing monetary values."""

from __future__ import annotations

from typing import Optional

import pandas as pd


def normalize_amount_value(value: object) -> Optional[float]:
    """Convert loosely formatted amount values (Italian or US style) into floats.

    Handles thousands/decimal separators unambiguously: when both '.' and ','
    are present, whichever appears last is treated as the decimal separator
    (so both "1.234,56" and "1,234.56" resolve to 1234.56). When only '.' is
    present with exactly three trailing digits (e.g. "1.234"), it is treated
    as an Italian thousands separator rather than a decimal point, since
    three-decimal EUR amounts do not occur in this data.
    """

    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            if pd.isna(value):
                return None
        except TypeError:
            # Non-numeric values will reach the string branch below.
            pass
        return float(value)

    text = str(value).strip()
    if not text:
        return None
    text = text.replace(" ", "").replace("\xa0", "").replace("€", "")
    if not text:
        return None

    negative = False
    if text.startswith("-"):
        negative = True
        text = text[1:]
    elif text.endswith("-"):
        negative = True
        text = text[:-1]
    text = text.lstrip("+")

    has_comma = "," in text
    has_dot = "." in text
    if has_comma and has_dot:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif has_comma:
        text = text.replace(",", ".")
    elif has_dot:
        integer_part, _, fractional_part = text.rpartition(".")
        if integer_part.isdigit() and len(fractional_part) == 3:
            text = integer_part + fractional_part

    try:
        number = float(text)
    except ValueError:
        return None
    return -number if negative else number


def normalize_amount_series(series: pd.Series) -> pd.Series:
    """Vectorized normalization for Pandas Series."""

    normalized = series.apply(normalize_amount_value)
    return pd.to_numeric(normalized, errors="coerce")
