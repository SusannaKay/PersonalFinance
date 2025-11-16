"""Sanity check for the merchant readability metric.

Loads sample CSVs from ``data/`` using the existing ingestion + cleaning logic
and asserts that at least 90% of the merchants are readable. This script is
meant for manual validation until we wire the pipeline into an automated test
runner."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.ingestion import load_and_normalize
from src.merchant_cleaner import clean_merchant, is_readable


def run_readability_test(threshold: float = 0.90) -> None:
    data_dir = Path("data")
    csv_paths = sorted(data_dir.glob("*.csv"))
    if not csv_paths:
        raise AssertionError("No CSV files found in data/ for readability test.")

    df = load_and_normalize([str(path) for path in csv_paths])

    if "merchant_clean" not in df.columns:
        df["merchant_clean"] = df["merchant_raw"].apply(clean_merchant)

    total = len(df)
    if total == 0:
        raise AssertionError("No transactions loaded, cannot compute readability.")

    readable_flags = df["merchant_clean"].apply(is_readable)
    readable_count = int(readable_flags.sum())
    ratio = readable_count / total

    print(f"Total transactions: {total}")
    print(f"Readable merchants: {readable_count} ({ratio:.2%})")
    print(f"Threshold: {threshold:.0%}")

    assert ratio >= threshold, (
        f"Readability ratio {ratio:.2%} is below threshold {threshold:.0%}"
    )

    print(f"READABILITY TEST OK – {ratio:.2%} (>= {threshold:.0%})")


if __name__ == "__main__":
    run_readability_test()
