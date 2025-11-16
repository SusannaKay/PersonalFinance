"""Core data engine package for the bank-cleaner MVP.

This module tree powers ingestion, merchant cleaning, categorization, and
reporting, which will be layered with a separate interface later on."""

__all__ = [
    "schema_logical",
    "ingestion",
    "merchant_cleaner",
    "category_assigner",
    "report",
]
