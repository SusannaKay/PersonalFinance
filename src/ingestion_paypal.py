"""Helpers for normalizing PayPal CSV exports into the logical schema."""

from __future__ import annotations

import pandas as pd

from .amount_utils import normalize_amount_value

TARGET_COLUMNS = ["date", "merchant_raw", "amount", "currency", "account", "source_file"]
PURCHASE_TYPES = [
    "Express Checkout Payment",
    "PreApproved Payment Bill User Payment",
    "Mobile Payment",
]


def _parse_eur(value: str | float | int | None) -> float | None:
    """Convert loosely formatted PayPal amount values into floats.

    Delegates to the shared amount-parsing heuristic in ``amount_utils`` so
    PayPal exports and bank statement CSVs are normalized the same way.
    """

    return normalize_amount_value(value)


def _safe_get(df: pd.DataFrame, column: str, default: str = "") -> pd.Series:
    if column in df.columns:
        return df[column]
    return pd.Series([default] * len(df))


def normalize_paypal_csv(df_raw: pd.DataFrame, source_file: str | None = None) -> pd.DataFrame:
    """
    Normalize a PayPal CSV export into the logical transaction schema.
    """

    if df_raw.empty:
        return pd.DataFrame(columns=TARGET_COLUMNS)

    df = df_raw.copy()
    df["__amount"] = df["Amount"].map(_parse_eur)

    status = _safe_get(df, "Status").astype(str).str.strip()
    tx_type = _safe_get(df, "Type").astype(str).str.strip()

    purchase_mask = tx_type.isin(PURCHASE_TYPES) & (status == "Completed") & (df["__amount"] < 0)
    refund_mask = (tx_type == "Payment Refund") & (status == "Completed")

    core = df[purchase_mask | refund_mask].copy()
    if core.empty:
        return pd.DataFrame(columns=TARGET_COLUMNS)

    dates = pd.to_datetime(core["Date"], dayfirst=True, errors="coerce").dt.strftime("%Y-%m-%d")
    merchant = _safe_get(core, "Name").fillna("").astype(str)

    currency = _safe_get(core, "Currency").fillna("EUR").replace("", "EUR")
    source = source_file or "paypal.csv"

    normalized = pd.DataFrame(
        {
            "date": dates,
            "merchant_raw": merchant,
            "amount": core["__amount"],
            "currency": currency,
            "account": "paypal",
            "source_file": source,
        }
    )
    return normalized[TARGET_COLUMNS]
