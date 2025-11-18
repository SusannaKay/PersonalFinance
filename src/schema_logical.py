"""Logical schema definitions for the bank-cleaner data engine.

Defines the canonical transaction fields that ingestion, cleaning,
categorization, and reporting modules will share."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

# Logical schema definition used across ingestion, cleaning, categorization,
# and reporting. Optional fields may not exist in every raw dataset but remain
# part of the normalized shape.
LOGICAL_COLUMNS: List[str] = [
    "date",
    "merchant_raw",
    "amount",
    "currency",
    "account",
    "source_file",
]

DATE_CANDIDATES: List[str] = [
    "date",
    "bookingdate",
    "book date",
    "data",
    "data di inizio",
    "data di completamento",
    "transactiondate",
    "transaction date",
    "valuta",
    "posteddate",
]

DESCRIPTION_CANDIDATES: List[str] = [
    "description",
    "descrizione",
    "details",
    "desc",
    "merchant",
    "narrative",
    "causale",
    "transactiondetails",
    "memo",
]

AMOUNT_CANDIDATES: List[str] = [
    "amount",
    "value",
    "transactionamount",
    "importo",
    "val",
    "amount(€)",
    "amt",
    "transaction amount",
]

CURRENCY_CANDIDATES: List[str] = [
    "currency",
    "curr",
    "ccy",
    "moneda",
    "divisa",
    "valuta",
]

ACCOUNT_CANDIDATES: List[str] = [
    "account",
    "acct",
    "iban",
    "accountnumber",
    "card",
    "card number",
    "account name",
]

CANDIDATE_MAP: Dict[str, List[str]] = {
    "date": DATE_CANDIDATES,
    "merchant_raw": DESCRIPTION_CANDIDATES,
    "amount": AMOUNT_CANDIDATES,
    "currency": CURRENCY_CANDIDATES,
    "account": ACCOUNT_CANDIDATES,
}


@dataclass
class TransactionRecord:
    """Represents a normalized transaction in the future pipeline."""

    date: date
    merchant_raw: str
    amount: Decimal
    currency: Optional[str] = None
    account: Optional[str] = None
    merchant_clean: Optional[str] = None
    category: Optional[str] = None
