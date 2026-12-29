"""Column names an imported statement can use for each field of a transaction."""

from __future__ import annotations

from typing import Dict, List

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
