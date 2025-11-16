"""Reporting helpers for the bank-cleaner data engine.

Generates lightweight HTML summaries so stakeholders can inspect progress on
the MVP metrics before more sophisticated dashboards or APIs exist."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
from jinja2 import Template

from .merchant_cleaner import is_readable

REPORT_TEMPLATE = Template(
    """<!DOCTYPE html>
<html lang=\"en\">
<head>
  <meta charset=\"utf-8\" />
  <title>Bank Cleaner Report</title>
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; margin: 2rem; background: #fafafa; color: #222; }
    h1 { margin-bottom: 0.5rem; }
    h2 { margin-top: 2rem; }
    .summary { background: #fff; padding: 1rem 1.5rem; border-radius: 6px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
    .summary-item { margin: 0.3rem 0; }
    table { border-collapse: collapse; width: 100%; margin-top: 0.5rem; background: #fff; }
    th, td { border: 1px solid #ddd; padding: 0.5rem 0.6rem; text-align: left; }
    th { background-color: #f0f0f0; }
    tr:nth-child(even) { background-color: #f9f9f9; }
    .goal { font-size: 0.9rem; color: #666; }
  </style>
</head>
<body>
  <h1>Bank Cleaner Report</h1>
  <div class=\"summary\">
    <p class=\"summary-item\"><strong>Total transactions:</strong> {{ total_transactions }}</p>
    <p class=\"summary-item\"><strong>Readable merchants:</strong> {{ readable_percentage }}% <span class=\"goal\">(MVP goal ≥ 90%)</span></p>
  </div>

  <h2>Merchant before/after sample</h2>
  {% if before_after_table %}
    {{ before_after_table | safe }}
  {% else %}
    <p>No transactions available.</p>
  {% endif %}

  <h2>Category breakdown</h2>
  {% if category_summary %}
  <table>
    <thead>
      <tr><th>Category</th><th>Count</th><th>Total amount</th></tr>
    </thead>
    <tbody>
      {% for row in category_summary %}
      <tr>
        <td>{{ row.category }}</td>
        <td>{{ row.count }}</td>
        <td>{{ row.amount_sum }}</td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
  {% else %}
    <p>No category data available.</p>
  {% endif %}
</body>
</html>
"""
)


def _coerce_amounts(series: pd.Series) -> pd.Series:
    def normalize(value: Any) -> Any:
        if value is None:
            return value
        try:
            if isinstance(value, (int, float)):
                return value
            text = str(value).strip()
            if not text:
                return None
            if "," in text and text.count(",") == 1:
                # Handle continental decimal formats such as "1.234,56".
                integer_part, decimal_part = text.rsplit(",", 1)
                integer_part = integer_part.replace(".", "")
                text = f"{integer_part}.{decimal_part}"
            return float(text)
        except ValueError:
            return None

    normalized = series.apply(normalize)
    return pd.to_numeric(normalized, errors="coerce")


def _build_category_summary(df: pd.DataFrame) -> List[Dict[str, Any]]:
    if df.empty or "category" not in df.columns:
        return []
    amounts = _coerce_amounts(df.get("amount", pd.Series(dtype=float)))
    working = df.copy()
    working["amount_numeric"] = amounts
    grouped = (
        working.groupby("category")["amount_numeric"]
        .agg(count="size", amount_sum="sum")
        .reset_index()
    )
    grouped = grouped.fillna({"amount_sum": 0})
    return [
        {
            "category": str(row["category"]),
            "count": int(row["count"]),
            "amount_sum": f"{row['amount_sum']:.2f}",
        }
        for _, row in grouped.iterrows()
    ]


def generate_report(df: pd.DataFrame, output_path: str) -> None:
    """Create an HTML report summarizing readability and categories."""

    total_transactions = len(df)
    readable_count = int(df["merchant_clean"].apply(is_readable).sum()) if total_transactions else 0
    readable_ratio = readable_count / total_transactions if total_transactions else 0.0
    readable_percentage = f"{readable_ratio * 100:.2f}"
    category_summary = _build_category_summary(df)

    if total_transactions:
        columns = [
            col
            for col in ["date", "merchant_raw", "merchant_clean", "amount", "category"]
            if col in df.columns
        ]
        before_after_table = (
            df[columns].head(30).to_html(index=False, escape=True, classes="sample-table")
            if columns
            else None
        )
    else:
        before_after_table = None

    rendered = REPORT_TEMPLATE.render(
        total_transactions=total_transactions,
        readable_percentage=readable_percentage,
        before_after_table=before_after_table,
        category_summary=category_summary,
    )

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(rendered, encoding="utf-8")
