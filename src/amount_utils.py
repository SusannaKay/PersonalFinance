"""Shared helpers for normalizing monetary values."""

from __future__ import annotations

from typing import Optional

import pandas as pd


def normalize_amount_value(value: object) -> Optional[float]:
    """Convert loosely formatted amount values into floats."""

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
    text = text.replace(" ", "")
    if text.count(",") == 1 and text.count(".") <= 1:
        integer_part, decimal_part = text.rsplit(",", 1)
        integer_part = integer_part.replace(".", "")
        text = f"{integer_part}.{decimal_part}"

    try:
        return float(text)
    except ValueError:
        return None


def normalize_amount_series(series: pd.Series) -> pd.Series:
    """Vectorized normalization for Pandas Series."""

    normalized = series.apply(normalize_amount_value)
    return pd.to_numeric(normalized, errors="coerce")
