"""Entry point for the bank-cleaner data engine.

This CLI wires together the ingestion layer so engineers can experiment with
the normalization flow before merchant cleaning, categorization, and reporting
are implemented."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db import CATEGORIES, bootstrap_db, get_connection, save_transactions_from_df
from src.ai_merchant_mapper import log_ai_stats
from src.category_assigner import assign_category_smart
from src.ingestion import load_and_normalize
from src.merchant_cleaner import clean_merchant, is_readable
from src.report import generate_report


def parse_args() -> argparse.Namespace:
    """Return command-line arguments for the data engine stub."""

    parser = argparse.ArgumentParser(description="bank-cleaner core engine")
    parser.add_argument(
        "files",
        metavar="FILE",
        nargs="+",
        type=Path,
        help="Path(s) to raw statement CSV files.",
    )
    return parser.parse_args()


def main() -> int:
    """Normalize CSV statements and emit a merged output."""

    args = parse_args()
    print("Bank-cleaner starting...")

    bootstrap_db()

    csv_paths = [str(path) for path in args.files]
    if not csv_paths:
        print("Error: no input files provided.")
        return 1

    file_names = [Path(path).name for path in csv_paths]
    print(f"Loading {len(csv_paths)} CSV files: {', '.join(file_names)}")

    normalized_df = load_and_normalize(csv_paths)
    total_transactions = len(normalized_df)
    print(f"Loaded total {total_transactions} transactions.")

    if total_transactions == 0:
        print("No transactions were loaded. Exiting with error.")
        return 1

    normalized_df["merchant_clean"] = normalized_df["merchant_raw"].apply(
        clean_merchant
    )
    conn = get_connection()
    try:
        normalized_df["category_id"] = normalized_df.apply(
            lambda row: assign_category_smart(
                conn,
                merchant_clean=row.get("merchant_clean"),
                merchant_raw=row.get("merchant_raw"),
                amount=row.get("amount"),
                description=row.get("description"),
            ),
            axis=1,
        )
    finally:
        conn.close()
    normalized_df["category"] = normalized_df["category_id"].apply(
        lambda cat_id: CATEGORIES.get(cat_id, CATEGORIES["unknown"])
    )

    counts = normalized_df["source_file"].value_counts()
    for file_path in csv_paths:
        name = Path(file_path).name
        count = int(counts.get(name, 0))
        print(f"{name}: {count} rows")

    unique_merchants = int(normalized_df["merchant_raw"].nunique(dropna=True))
    readable_mask = normalized_df["merchant_clean"].apply(is_readable)
    readable_count = int(readable_mask.sum())
    readable_ratio = (
        (readable_count / total_transactions) * 100 if total_transactions else 0.0
    )

    print("--- Merchant Cleaning Metrics ---")
    print(f"Total transactions: {total_transactions}")
    print(f"Unique merchant_raw values: {unique_merchants}")
    print(
        f"Readable merchants: {readable_count}/{total_transactions} "
        f"({readable_ratio:.2f}%)"
    )
    print(f"Readable merchants: {readable_ratio:.2f}% (MVP goal: ≥ 90%)")

    output_path = Path("output/output_merged_raw.csv")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    normalized_df.to_csv(output_path, index=False)
    print(f"Normalized CSV written to {output_path}")

    clean_output_path = Path("output/merged_clean.csv")
    normalized_df.to_csv(clean_output_path, index=False)
    print(f"Clean CSV written to {clean_output_path}")

    report_path = Path("output/report.html")
    generate_report(normalized_df, str(report_path))
    print(f"Report generated at: {report_path}")

    log_ai_stats()

    try:
        inserted, skipped = save_transactions_from_df(normalized_df)
        print(
            f"Database sync complete. Inserted {inserted} rows, skipped {skipped} duplicates."
        )
    except Exception as exc:
        print(f"Warning: failed to persist transactions to DB: {exc}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
