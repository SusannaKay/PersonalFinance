from datetime import datetime

from src.output_paths import build_versioned_output_names


def test_build_versioned_output_names_include_timestamp_and_safe_stem():
    stamp = datetime(2026, 8, 1, 12, 30, 5)
    names = build_versioned_output_names(stamp)

    assert names.csv_name == "20260801_123005_merged_clean.csv"
    assert names.report_name == "20260801_123005_report.html"
