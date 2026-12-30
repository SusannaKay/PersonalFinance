"""What a movement is: spending, income, refund, transfer or money set aside.

One rule for the whole app, so that Dashboard, budgets and Analysis agree.
"""
from __future__ import annotations

import sqlite3
from typing import Callable, Iterable

from . import (
    REFUND_KEYWORDS,
    TRANSFER_KEYWORDS,
    get_account_holder,
    own_transfer_keywords,
)

SAVINGS_CATEGORIES = {"investments"}
# Parole troppo generiche per escludere un'uscita: un bonifico per l'affitto
# contiene "trasferimento" ma resta una spesa.
OUTGOING_TRANSFER_KEYWORDS = TRANSFER_KEYWORDS - {"transfer", "trasferimento"}


def movement_kind(
    amount: float,
    transaction_type: str,
    category_id: str,
    text: str,
    is_rule: bool,
    own_keywords: Iterable[str] = (),
) -> str | None:
    """Return spend, income, refund, transfer or saved (None for a zero amount)."""

    if amount == 0:
        return None
    if amount > 0:
        if transaction_type in {"refund", "transfer"}:
            return transaction_type
        if any(word in text for word in own_keywords):
            return "transfer"
        if transaction_type == "income":
            return "income"
        return "refund" if any(word in text for word in REFUND_KEYWORDS) else "income"
    if transaction_type == "transfer":
        return "transfer"
    # Una ricorrenza confermata dall'utente è sempre una spesa.
    if not is_rule and any(word in text for word in (*OUTGOING_TRANSFER_KEYWORDS, *own_keywords)):
        return "transfer"
    if category_id in SAVINGS_CATEGORIES:
        return "saved"
    return "spend"


def movement_classifier(conn: sqlite3.Connection) -> Callable[..., str | None]:
    """Build the classifier with the account holder and the confirmed recurring costs of this database."""

    own_keywords = own_transfer_keywords(get_account_holder(conn))
    confirmed = {
        row[0] for row in conn.execute("SELECT merchant_clean FROM recurring_rules WHERE status = 'confirmed'")
    }

    def classify(amount, transaction_type, category_id, merchant_clean, merchant_raw) -> str | None:
        merchant = str(merchant_clean or merchant_raw or "")
        return movement_kind(
            float(amount or 0.0),
            str(transaction_type or ""),
            str(category_id or "unknown"),
            f"{merchant} {merchant_raw or ''}".lower(),
            merchant in confirmed,
            own_keywords,
        )

    return classify


def register_movement_kind(conn: sqlite3.Connection) -> None:
    """Make the rule available to SQL as movement_kind(amount, type, category, merchant, raw)."""

    conn.create_function("movement_kind", 5, movement_classifier(conn))


def kind_sql(alias: str = "") -> str:
    """SQL expression with the kind of each row of `transactions`."""

    prefix = f"{alias}." if alias else ""
    columns = ("amount", "transaction_type", "category_id", "merchant_clean", "merchant_raw")
    return f"movement_kind({', '.join(prefix + column for column in columns)})"
