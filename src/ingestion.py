"""Ingestion utilities for the bank-cleaner data engine.

This module focuses on normalizing raw CSV statements into the logical schema.
It remains UI-agnostic so that future interfaces (CLI, API, etc.) can simply
call ``load_and_normalize`` and receive a clean DataFrame."""

from __future__ import annotations

import json
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Set

import pandas as pd

from .schema_logical import CANDIDATE_MAP, LOGICAL_COLUMNS
from .ingestion_paypal import normalize_paypal_csv

CONFIG_PATH = Path("config/mappings.json")
REQUIRED_FIELDS = ["date", "merchant_raw", "amount"]
FIELD_LABELS = {
    "date": "Data",
    "merchant_raw": "Descrizione / merchant",
    "amount": "Importo",
    "currency": "Valuta",
    "account": "Conto",
}
PAYPAL_REQUIRED_COLUMNS: Set[str] = {
    "TimeZone",
    "Type",
    "Status",
    "Transaction ID",
    "Amount",
    "Total",
}


def _normalize_label(label: str) -> str:
    return label.strip().lower()


def _header_signature(columns: List[str]) -> str:
    normalized = [_normalize_label(col) for col in columns]
    return "|".join(normalized)


class MappingRequiredError(ValueError):
    """Raised when a web/API caller must choose missing column mappings."""

    def __init__(self, setups: List[Dict[str, object]]) -> None:
        super().__init__("Column mapping setup required")
        self.setups = setups


def load_mappings() -> Dict[str, Dict[str, str]]:
    """Load stored column mappings keyed by header signature."""

    if not CONFIG_PATH.exists():
        return {}
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return {str(k): dict(v) for k, v in data.items()}
    except json.JSONDecodeError:
        return {}


def save_mappings(mappings: Dict[str, Dict[str, str]]) -> None:
    """Persist the signature-to-mapping registry."""

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CONFIG_PATH.open("w", encoding="utf-8") as fh:
        json.dump(mappings, fh, indent=2, sort_keys=True)


def _infer_candidate_mapping(columns: List[str]) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    normalized_columns = {col: _normalize_label(col) for col in columns}

    for logical_field, candidate_headers in CANDIDATE_MAP.items():
        normalized_candidates = [_normalize_label(candidate) for candidate in candidate_headers]
        for col, norm in normalized_columns.items():
            if any(_matches_candidate(norm, candidate) for candidate in normalized_candidates):
                mapping[logical_field] = col
                break
    return mapping


def get_mapping_setup(
    columns: List[str],
    mappings_store: Dict[str, Dict[str, str]],
) -> Dict[str, object]:
    """Return dashboard-friendly mapping state for a statement header."""

    signature = _header_signature(columns)
    stored_mapping = dict(mappings_store.get(signature, {}))
    inferred_mapping = _infer_candidate_mapping(columns)
    mapping = {**inferred_mapping, **stored_mapping}
    fields = []
    missing_fields: List[str] = []
    for field in LOGICAL_COLUMNS:
        if field == "source_file":
            continue
        current = mapping.get(field)
        has_selection = field in mapping and (current == "" or current in columns)
        needs_selection = not has_selection
        if needs_selection:
            missing_fields.append(field)
        fields.append(
            {
                "field": field,
                "label": FIELD_LABELS.get(field, field),
                "required": field in REQUIRED_FIELDS,
                "current_column": current if current else None,
                "needs_selection": needs_selection,
            }
        )
    return {
        "signature": signature,
        "columns": columns,
        "mapping": {k: v for k, v in mapping.items() if k in LOGICAL_COLUMNS and k != "source_file"},
        "fields": fields,
        "missing_fields": missing_fields,
    }


def _prompt_for_column(field: str, columns: List[str], optional: bool) -> Optional[str]:
    if optional and not sys.stdin.isatty():
        return None
    if not optional and not sys.stdin.isatty():
        raise ValueError(
            f"A column for '{field}' is required and could not be inferred from headers: {columns}"
        )
    prompt = (
        f"Which column is the {field}? Available: {columns}. "
        + ("Press Enter to skip if unavailable: " if optional else "Pick one: ")
    )
    while True:
        try:
            response = input(prompt).strip()
        except EOFError:
            if optional:
                return None
            raise ValueError(
                f"A column for '{field}' is required and could not be inferred from headers: {columns}"
            )
        if not response and optional:
            return None
        for col in columns:
            if _normalize_label(col) == _normalize_label(response):
                return col
        if optional and not response:
            return None
        print("Unrecognized column. Please type one of the available headers.")


def _matches_candidate(label: str, candidate: str) -> bool:
    label_clean = label.replace(" ", "")
    candidate_clean = candidate.replace(" ", "")
    return (
        label == candidate
        or candidate == label
        or candidate in label
        or label in candidate
        or candidate_clean in label_clean
    )


def infer_mapping(
    columns: List[str],
    mappings_store: Dict[str, Dict[str, str]],
    require_optional_setup: bool = False,
) -> Dict[str, str]:
    """Infer a logical-to-source column mapping, prompting the user if needed."""

    signature = _header_signature(columns)
    if signature in mappings_store:
        mapping = {**_infer_candidate_mapping(columns), **dict(mappings_store[signature])}
    else:
        mapping = _infer_candidate_mapping(columns)

    for field in LOGICAL_COLUMNS:
        if field == "source_file":
            continue
        if field in mapping and (mapping[field] == "" or mapping[field] in columns):
            continue
        is_optional = field not in REQUIRED_FIELDS
        if is_optional and require_optional_setup:
            continue
        selection = _prompt_for_column(field, columns, optional=is_optional)
        if selection:
            mapping[field] = selection
        elif is_optional:
            mapping[field] = ""
        else:
            raise ValueError(f"A column for '{field}' is required.")

    mappings_store[signature] = mapping
    save_mappings(mappings_store)
    return mapping


def _read_statement(path: str) -> pd.DataFrame:
    """Return a DataFrame from a CSV or Excel source."""

    suffix = Path(path).suffix.lower()
    if suffix in {".xls", ".xlsx"}:
        try:
            engine = "openpyxl" if suffix == ".xlsx" else None
            return pd.read_excel(path, engine=engine)
        except (ValueError, ImportError):
            # Some banks export pseudo-CSV or HTML files with an Excel extension.
            try:
                return _html_table_to_df(path)
            except ValueError:
                pass
    return pd.read_csv(path)


def is_paypal_statement(df: pd.DataFrame) -> bool:
    """
    Detect PayPal CSV exports via required headers.
    """

    return PAYPAL_REQUIRED_COLUMNS.issubset(set(df.columns))


def normalize_generic_csv(
    df: pd.DataFrame,
    csv_path: str,
    mappings_store: Dict[str, Dict[str, str]],
    require_mapping_setup: bool = False,
) -> pd.DataFrame:
    """Fallback normalization path for non-PayPal statements."""

    columns = list(df.columns)
    if not columns:
        return pd.DataFrame(columns=LOGICAL_COLUMNS)

    setup = get_mapping_setup(columns, mappings_store)
    if require_mapping_setup and setup["missing_fields"]:
        setup = {**setup, "filename": Path(csv_path).name}
        raise MappingRequiredError([setup])

    mapping = infer_mapping(columns, mappings_store, require_optional_setup=require_mapping_setup)
    rename_map = {raw: logical for logical, raw in mapping.items() if raw}
    normalized_df = df.rename(columns=rename_map)

    for field in LOGICAL_COLUMNS:
        if field == "source_file":
            continue
        if field not in normalized_df.columns:
            normalized_df[field] = pd.NA

    normalized_df["source_file"] = csv_path
    return normalized_df[LOGICAL_COLUMNS]


def load_and_normalize(
    csv_paths: List[str],
    mapping_overrides: Optional[Dict[str, Dict[str, str]]] = None,
    require_mapping_setup: bool = False,
) -> pd.DataFrame:
    """Load one or more CSV/Excel files and return the normalized concatenation."""

    mappings_store = load_mappings()
    if mapping_overrides:
        for signature, overrides in mapping_overrides.items():
            current = dict(mappings_store.get(signature, {}))
            for field, selected_column in overrides.items():
                if field in LOGICAL_COLUMNS and field != "source_file":
                    current[field] = selected_column or ""
            mappings_store[signature] = current
        save_mappings(mappings_store)
    dataframes: List[pd.DataFrame] = []
    setup_requests: List[Dict[str, object]] = []

    for csv_path in csv_paths:
        df = _read_statement(csv_path)
        if df.empty:
            continue

        filename = Path(csv_path).name
        if is_paypal_statement(df):
            normalized_df = normalize_paypal_csv(df, source_file=filename)
        else:
            try:
                normalized_df = normalize_generic_csv(
                    df,
                    filename,
                    mappings_store,
                    require_mapping_setup=require_mapping_setup,
                )
            except MappingRequiredError as exc:
                setup_requests.extend(exc.setups)
                continue

        if normalized_df.empty:
            continue

        dataframes.append(normalized_df)

    if setup_requests:
        raise MappingRequiredError(setup_requests)

    if not dataframes:
        return pd.DataFrame(columns=LOGICAL_COLUMNS)

    return pd.concat(dataframes, ignore_index=True)
class _HTMLTableParser(HTMLParser):
    """Minimal HTML table parser for banks exporting HTML-as-XLS."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: List[List[List[str]]] = []
        self._table_depth = 0
        self._current_table: List[List[str]] = []
        self._current_row: Optional[List[str]] = None
        self._in_cell = False
        self._cell_chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # type: ignore[override]
        if tag == "table":
            self._table_depth += 1
            if self._table_depth == 1:
                self._current_table = []
        if self._table_depth >= 1:
            if tag == "tr":
                self._current_row = []
            elif tag in {"td", "th"}:
                self._in_cell = True
                self._cell_chunks = []
            elif tag == "br" and self._in_cell:
                self._cell_chunks.append(" ")

    def handle_endtag(self, tag: str) -> None:  # type: ignore[override]
        if tag == "table" and self._table_depth >= 1:
            if self._current_row is not None:
                self._current_table.append(self._current_row)
                self._current_row = None
            if self._table_depth == 1 and self._current_table:
                self.tables.append(self._current_table)
                self._current_table = []
            self._table_depth -= 1
            return

        if self._table_depth >= 1:
            if tag in {"td", "th"} and self._in_cell:
                self._in_cell = False
                cell = "".join(self._cell_chunks).strip()
                if self._current_row is not None:
                    self._current_row.append(cell)
            elif tag == "tr" and self._current_row is not None:
                self._current_table.append(self._current_row)
                self._current_row = None

    def handle_data(self, data: str) -> None:  # type: ignore[override]
        if self._in_cell:
            self._cell_chunks.append(data)


def _html_table_to_df(path: str) -> pd.DataFrame:
    parser = _HTMLTableParser()
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        parser.feed(fh.read())
    if not parser.tables:
        raise ValueError("No HTML table found")

    table = parser.tables[0]
    if not table:
        raise ValueError("Empty HTML table")

    max_cols = max(len(row) for row in table)
    normalized_rows = [row + [""] * (max_cols - len(row)) for row in table]
    header = normalized_rows[0]
    data_rows = normalized_rows[1:]
    return pd.DataFrame(data_rows, columns=header)
