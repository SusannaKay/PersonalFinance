"""Helpers for naming generated report artifacts without overwriting history."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OutputNames:
    csv_name: str
    report_name: str


def build_versioned_output_names(stamp: datetime | None = None) -> OutputNames:
    """Return timestamped filenames for a single import/export run."""

    active_stamp = stamp or datetime.now()
    prefix = active_stamp.strftime("%Y%m%d_%H%M%S")
    return OutputNames(
        csv_name=f"{prefix}_merged_clean.csv",
        report_name=f"{prefix}_report.html",
    )
