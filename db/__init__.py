"""Simple SQLite helpers for storing cleaned bank transactions.

This package used to be a single ~2000 line db.py module. It is now split by
domain (see merchants.py, transactions.py, tags.py, budgets.py, recurring.py,
savings.py, ai_overview.py), but the cross-cutting core (connection handling,
schema, category cache) stays here in __init__.py on purpose: get_connection()
reads DB_PATH from this module's own globals, and every test in tests/ relies
on `monkeypatch.setattr(db, "DB_PATH", ...)` swapping that exact attribute.
If DB_PATH/get_connection lived in a submodule instead, that monkeypatch
would silently stop working (it would patch the package's attribute while
get_connection() kept reading its own module's, un-patched, DB_PATH) and
tests would fall back to touching the real database.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Sequence

import pandas as pd

from src.amount_utils import normalize_amount_value

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("PERSONAL_FINANCE_DB_PATH", PROJECT_ROOT / "bank_cleaner.db")).expanduser()

BASE_CATEGORIES = {
    "housing": "Casa & Bollette",
    "groceries": "Spesa Alimentare",
    "health": "Salute & Benessere",
    "transport": "Trasporti",
    "car": "Auto & Mobilità",
    "tabacchi": "Tabacchi",
    "shopping": "Shopping & Extra",
    "pets": "Animali",
    "subscriptions": "Ricorrenze & Abbonamenti",
    "entertainment": "Intrattenimento & Tempo libero",
    "travel": "Viaggi",
    "work": "Lavoro / Formazione",
    "investments": "Investimenti & Risparmio",
    "unknown": "Non riconosciuto",
}

CATEGORIES = dict(BASE_CATEGORIES)
DEFAULT_CATEGORY_IDS = set(BASE_CATEGORIES.keys())


def _rebuild_category_mappings() -> None:
    global CATEGORY_LABEL_TO_ID
    CATEGORY_LABEL_TO_ID = {label: cat_id for cat_id, label in CATEGORIES.items()}
    CATEGORY_LABEL_TO_ID.setdefault("Non riconosciuto", "unknown")


_rebuild_category_mappings()

CATEGORY_ALIAS_TO_ID = {
    "food & groceries": "groceries",
    "food": "groceries",
    "groceries": "groceries",
    "transport": "transport",
    "transportation": "transport",
    "housing & utilities": "housing",
    "housing": "housing",
    "utilities": "housing",
    "tobacco & tabacchi": "tabacchi",
    "tabacchi": "tabacchi",
    "tobacco": "tabacchi",
    "shopping": "shopping",
    "subscriptions": "subscriptions",
    "entertainment": "entertainment",
    "other": "unknown",
}

RULE_SOURCES = {"user", "auto", "ai"}

TRANSFER_KEYWORDS = {
    "giroconto",
    "revolut",
    "conto deposito",
    "conto risparmi",
    "prelievo da pocket",
    "bon.da mario rossi",
    "mario rossi inviato",
    "trasferimento",
    "transfer",
}

INTERNAL_ACCOUNT_MOVEMENT_KEYWORDS = {
    "conto deposito",
    "conto risparmi",
    "prelievo da pocket",
}

REFUND_KEYWORDS = {
    "rimborso",
    "refund",
    "reso",
    "storno",
    "cashback",
    "riaccredito",
}


def _transaction_text(*parts: object) -> str:
    return " ".join(str(part or "") for part in parts).lower()


def is_internal_account_movement(
    *,
    merchant_clean: object = "",
    merchant_raw: object = "",
    category_id: object = "",
    source: object = "",
) -> bool:
    """Return True for internal account movements that should not be counted."""

    text = _transaction_text(merchant_clean, merchant_raw, category_id, source)
    return any(keyword in text for keyword in INTERNAL_ACCOUNT_MOVEMENT_KEYWORDS)


def classify_transaction_type(
    amount: object,
    *,
    merchant_clean: object = "",
    merchant_raw: object = "",
    category_id: object = "",
    source: object = "",
) -> str:
    """Classify a transaction as expense, income, refund, or transfer."""

    amount_value = normalize_amount_value(amount)
    text = _transaction_text(merchant_clean, merchant_raw, category_id, source)
    if amount_value is None:
        return "expense"
    if amount_value < 0:
        return "expense"
    if amount_value == 0:
        return "transfer"
    if any(keyword in text for keyword in REFUND_KEYWORDS):
        return "refund"
    if any(keyword in text for keyword in TRANSFER_KEYWORDS):
        return "transfer"
    return "income"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS categories (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                archived INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                merchant_raw TEXT NOT NULL,
                merchant_clean TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT,
                account TEXT,
                category_id TEXT NOT NULL,
                transaction_type TEXT NOT NULL DEFAULT 'expense',
                source_file TEXT,
                source TEXT NOT NULL DEFAULT 'financeapp',
                created_at TEXT NOT NULL,
                FOREIGN KEY(category_id) REFERENCES categories(id)
            );

            CREATE TABLE IF NOT EXISTS transaction_tags (
                transaction_id INTEGER NOT NULL,
                tag_id INTEGER NOT NULL,
                PRIMARY KEY (transaction_id, tag_id),
                FOREIGN KEY(transaction_id) REFERENCES transactions(id) ON DELETE CASCADE,
                FOREIGN KEY(tag_id) REFERENCES tags(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS merchant_category_overrides (
                merchant_clean TEXT PRIMARY KEY,
                category_id TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'user',
                updated_at TEXT NOT NULL,
                FOREIGN KEY(category_id) REFERENCES categories(id)
            );

            CREATE TABLE IF NOT EXISTS monthly_ai_overview (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL,
                month INTEGER NOT NULL,
                insight TEXT NOT NULL,
                recap TEXT NOT NULL,
                checklist TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(year, month)
            );

            CREATE TABLE IF NOT EXISTS behavior_goals (
                user_id TEXT NOT NULL DEFAULT 'default',
                year INTEGER NOT NULL,
                month INTEGER NOT NULL,
                goal_type TEXT NOT NULL,
                target_value INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, year, month, goal_type)
            );

            CREATE TABLE IF NOT EXISTS category_budgets (
                year INTEGER NOT NULL,
                month INTEGER NOT NULL,
                category_id TEXT NOT NULL,
                amount REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (year, month, category_id),
                FOREIGN KEY(category_id) REFERENCES categories(id)
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS savings_objectives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                target_amount REAL NOT NULL,
                start_date TEXT,
                end_date TEXT,
                account_keyword TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS objective_contributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                objective_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(objective_id) REFERENCES savings_objectives(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS recurring_rules (
                merchant_clean TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'confirmed',
                expected_amount REAL,
                expected_day INTEGER,
                category_id TEXT,
                interval_months INTEGER NOT NULL DEFAULT 1,
                note TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(category_id) REFERENCES categories(id)
            );

            CREATE TABLE IF NOT EXISTS money_coach_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                year INTEGER NOT NULL,
                month INTEGER NOT NULL,
                note TEXT,
                snapshot_path TEXT NOT NULL,
                response TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            """
        )

        try:
            cur.execute("ALTER TABLE recurring_rules ADD COLUMN interval_months INTEGER NOT NULL DEFAULT 1")
        except sqlite3.OperationalError:
            pass

        info = cur.execute("PRAGMA table_info(transactions)").fetchall()
        columns = {row[1] for row in info}
        if "source" not in columns:
            cur.execute(
                "ALTER TABLE transactions ADD COLUMN source TEXT NOT NULL DEFAULT 'financeapp'"
            )
        if "transaction_type" not in columns:
            cur.execute(
                "ALTER TABLE transactions ADD COLUMN transaction_type TEXT NOT NULL DEFAULT 'expense'"
            )
            rows = cur.execute(
                "SELECT id, amount, merchant_clean, merchant_raw, category_id, source FROM transactions"
            ).fetchall()
            for row in rows:
                cur.execute(
                    "UPDATE transactions SET transaction_type = ? WHERE id = ?",
                    (
                        classify_transaction_type(
                            row[1],
                            merchant_clean=row[2],
                            merchant_raw=row[3],
                            category_id=row[4],
                            source=row[5],
                        ),
                        row[0],
                    ),
                )

        existing = {
            row[0] for row in cur.execute("SELECT id FROM categories").fetchall()
        }
        for cat_id, label in CATEGORIES.items():
            if cat_id not in existing:
                cur.execute(
                    "INSERT INTO categories (id, label) VALUES (?, ?)", (cat_id, label)
                )
        conn.commit()
    finally:
        conn.close()


def bootstrap_db() -> None:
    """Initialize the schema and refresh the in-memory category cache.

    This is the single entrypoint application processes should call once at
    startup (the FastAPI server and the CLI), instead of relying on import-time
    side effects that fire on every bare `import db` (including in tests).
    """

    init_db()
    reload_categories_from_db()


def _ensure_override_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS merchant_category_overrides (
            merchant_clean TEXT PRIMARY KEY,
            category_id TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'user',
            updated_at TEXT NOT NULL,
            FOREIGN KEY(category_id) REFERENCES categories(id)
        )
        """
    )
    info = conn.execute("PRAGMA table_info(merchant_category_overrides)").fetchall()
    columns = {row[1] for row in info}
    if "source" not in columns:
        conn.execute(
            "ALTER TABLE merchant_category_overrides ADD COLUMN source TEXT NOT NULL DEFAULT 'user'"
        )


def _ensure_app_settings_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


DEFAULT_EXCLUDED_IMPORT_MERCHANTS = ["paypal"]


def _read_excluded_import_merchants(conn: sqlite3.Connection) -> set[str]:
    _ensure_app_settings_table(conn)
    row = conn.execute(
        "SELECT value FROM app_settings WHERE key = 'excluded_import_merchants'"
    ).fetchone()
    if row is None:
        return set(DEFAULT_EXCLUDED_IMPORT_MERCHANTS)
    try:
        parsed = json.loads(row[0])
    except (TypeError, ValueError):
        return set(DEFAULT_EXCLUDED_IMPORT_MERCHANTS)
    if isinstance(parsed, list) and all(isinstance(item, str) for item in parsed):
        return {item.strip().lower() for item in parsed}
    return set(DEFAULT_EXCLUDED_IMPORT_MERCHANTS)


def _ensure_category_exists(cur: sqlite3.Cursor, category_id: str) -> None:
    label = CATEGORIES.get(category_id)
    if not label:
        raise ValueError(f"Unknown category_id: {category_id}")
    cur.execute(
        "INSERT OR IGNORE INTO categories (id, label) VALUES (?, ?)",
        (category_id, label),
    )


def _reload_categories_from_rows(rows: Iterable[sqlite3.Row]) -> None:
    CATEGORIES.clear()
    for row in rows:
        cat_id = str(row["id"])
        label = str(row["label"] or cat_id)
        CATEGORIES[cat_id] = label
    _rebuild_category_mappings()


def reload_categories_from_db() -> None:
    """
    Refresh the in-memory category mappings from the SQLite database, if present.
    """

    if not DB_PATH.exists():
        return
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, label FROM categories")
        rows = cur.fetchall()
    except sqlite3.OperationalError:
        # Database/tables not initialised yet; keep default categories.
        return
    finally:
        conn.close()

    if rows:
        _reload_categories_from_rows(rows)


def _slugify_category_label(label: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    candidate = normalized or "categoria"
    suffix = 2
    while candidate in CATEGORIES:
        candidate = f"{normalized or 'categoria'}-{suffix}"
        suffix += 1
    return candidate


def create_category(label: str) -> Dict[str, str]:
    normalized_label = (label or "").strip()
    if not normalized_label:
        raise ValueError("label is required")

    category_id = _slugify_category_label(normalized_label)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT 1 FROM categories WHERE LOWER(label) = LOWER(?)",
            (normalized_label,),
        )
        if cur.fetchone():
            raise ValueError("Categoria già esistente")
        cur.execute(
            "INSERT INTO categories (id, label) VALUES (?, ?)",
            (category_id, normalized_label),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise ValueError("Categoria già esistente") from exc
    finally:
        conn.close()

    CATEGORIES[category_id] = normalized_label
    _rebuild_category_mappings()
    return {"id": category_id, "label": normalized_label}


def update_category_label(category_id: str, label: str) -> Dict[str, str]:
    normalized_id = (category_id or "").strip()
    normalized_label = (label or "").strip()
    if not normalized_id:
        raise ValueError("category_id is required")
    if not normalized_label:
        raise ValueError("label is required")
    if normalized_id not in CATEGORIES:
        raise ValueError("Categoria non trovata")

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM categories WHERE LOWER(label) = LOWER(?) AND id != ?",
            (normalized_label, normalized_id),
        )
        if cur.fetchone():
            raise ValueError("Esiste già una categoria con questo nome")

        cur.execute(
            "UPDATE categories SET label = ? WHERE id = ?",
            (normalized_label, normalized_id),
        )
        if cur.rowcount == 0:
            raise ValueError("Categoria non trovata")
        conn.commit()
    finally:
        conn.close()

    CATEGORIES[normalized_id] = normalized_label
    _rebuild_category_mappings()
    return {"id": normalized_id, "label": normalized_label}


def delete_category(category_id: str) -> None:
    normalized_id = (category_id or "").strip()
    if not normalized_id:
        raise ValueError("category_id is required")
    if normalized_id == "unknown":
        raise ValueError("Impossibile eliminare la categoria 'unknown'")
    if normalized_id in DEFAULT_CATEGORY_IDS:
        raise ValueError("Impossibile eliminare una categoria predefinita")

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT COUNT(1) FROM transactions WHERE category_id = ?",
            (normalized_id,),
        )
        if cur.fetchone()[0]:
            raise ValueError("Categoria utilizzata da transazioni esistenti")
        cur.execute(
            "SELECT COUNT(1) FROM merchant_category_overrides WHERE category_id = ?",
            (normalized_id,),
        )
        if cur.fetchone()[0]:
            raise ValueError("Categoria collegata a regole merchant, rimuovile prima")
        cur.execute(
            "SELECT COUNT(1) FROM category_budgets WHERE category_id = ?",
            (normalized_id,),
        )
        if cur.fetchone()[0]:
            raise ValueError("Categoria collegata a un budget mensile, rimuovilo prima")
        cur.execute(
            "SELECT COUNT(1) FROM recurring_rules WHERE category_id = ?",
            (normalized_id,),
        )
        if cur.fetchone()[0]:
            raise ValueError("Categoria collegata a una regola ricorrente, rimuovila prima")
        cur.execute("DELETE FROM categories WHERE id = ?", (normalized_id,))
        if cur.rowcount == 0:
            raise ValueError("Categoria non trovata")
        conn.commit()
    finally:
        conn.close()

    CATEGORIES.pop(normalized_id, None)
    _rebuild_category_mappings()


def get_category_label(category_id: str) -> str:
    return CATEGORIES.get(category_id, category_id)


def get_categories() -> Dict[str, str]:
    """Return a snapshot of the in-memory category id -> label map.

    A copy is returned so callers cannot mutate the shared CATEGORIES dict
    directly; use create_category/update_category_label/delete_category.
    """

    return dict(CATEGORIES)


def category_exists(category_id: str) -> bool:
    return category_id in CATEGORIES


def _ensure_moneycoach_feature_tables(conn: sqlite3.Connection) -> None:
    """Deprecated: all schema creation now lives in init_db(). Kept as a thin
    alias so existing defensive call sites keep working during the transition
    to a single schema entrypoint. The `conn` argument is unused: init_db()
    opens and commits on its own connection, which is safe to call here since
    callers invoke this before starting a write transaction on their own conn.
    """
    init_db()


def get_app_settings() -> Dict[str, Any]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    finally:
        conn.close()

    settings: Dict[str, Any] = {}
    for row in rows:
        key = str(row["key"])
        value = row["value"]
        if key == "payday_day":
            try:
                settings[key] = int(value)
            except (TypeError, ValueError):
                settings[key] = 1
        elif key == "excluded_import_merchants":
            try:
                parsed = json.loads(value)
            except (TypeError, ValueError):
                parsed = None
            if isinstance(parsed, list) and all(isinstance(item, str) for item in parsed):
                settings[key] = parsed
            else:
                settings[key] = list(DEFAULT_EXCLUDED_IMPORT_MERCHANTS)
        else:
            settings[key] = value
    settings.setdefault("payday_day", 1)
    settings.setdefault("excluded_import_merchants", list(DEFAULT_EXCLUDED_IMPORT_MERCHANTS))
    return settings


def update_app_settings(
    *,
    payday_day: Optional[int] = None,
    excluded_import_merchants: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    updates: Dict[str, str] = {}
    if payday_day is not None:
        if payday_day < 1 or payday_day > 31:
            raise ValueError("Il giorno di paga deve essere tra 1 e 31")
        updates["payday_day"] = str(payday_day)
    if excluded_import_merchants is not None:
        normalized_merchants = sorted(
            {str(item).strip().lower() for item in excluded_import_merchants if str(item).strip()}
        )
        updates["excluded_import_merchants"] = json.dumps(normalized_merchants)

    conn = get_connection()
    try:
        cur = conn.cursor()
        for key, value in updates.items():
            cur.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (key, value),
            )
        conn.commit()
    finally:
        conn.close()
    return get_app_settings()


def _normalize_category(label: str | None) -> str:
    if not label:
        return "unknown"
    normalized = str(label).strip()
    if not normalized:
        return "unknown"
    if normalized in CATEGORIES:
        return normalized
    return CATEGORY_LABEL_TO_ID.get(normalized, CATEGORY_ALIAS_TO_ID.get(normalized.lower(), "unknown"))


def _normalize_date(value: object) -> str:
    if value is None:
        raise ValueError("date is required")
    text = str(value).strip()
    if not text:
        raise ValueError("date is empty")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unsupported date format: {text}")


def _coerce_amount_value(value) -> float:
    if value is None:
        raise ValueError("amount is required")
    normalized = normalize_amount_value(value)
    if normalized is None:
        raise ValueError("amount is empty or invalid")
    return normalized


def _clean_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


# --- Domain submodules ------------------------------------------------------
# Imported after the core above so `from . import X` inside each submodule
# resolves correctly (the `db` package is already registered in sys.modules
# with these core names bound by the time each submodule is loaded).

from .merchants import (  # noqa: E402
    get_merchant_category_rule,
    infer_category_from_history,
    set_merchant_category_rule,
    set_merchant_category_override,
)
from .transactions import (  # noqa: E402
    get_transaction_by_id,
    save_transactions_from_df,
    update_transactions_category,
    delete_transaction,
    get_category_monthly_trend,
)
from .tags import (  # noqa: E402
    ensure_tag,
    add_tag_to_transaction,
    remove_tag_from_transaction,
    archive_tag,
)
from .budgets import (  # noqa: E402
    upsert_category_budget,
    delete_category_budget,
    get_monthly_budgets_with_actuals,
    suggest_budget_cuts,
    apply_budget_cut_suggestions,
)
from .recurring import (  # noqa: E402
    upsert_recurring_rule,
    delete_recurring_rule,
    get_fixed_variable_breakdown,
    get_recurring_expense_candidates,
)
from .savings import (  # noqa: E402
    upsert_savings_objective,
    get_savings_objectives,
    add_objective_contribution,
    delete_savings_objective,
)
from .ai_overview import (  # noqa: E402
    get_monthly_ai_overview,
    upsert_monthly_ai_overview,
    upsert_behavior_goal,
    get_behavior_goal,
)


def _load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(path)
    return pd.read_csv(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="bank-cleaner DB helper")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Initialise the SQLite database and seed categories")

    import_parser = sub.add_parser(
        "import_csv", help="Import cleaned transactions from a CSV"
    )
    import_parser.add_argument("csv_path", type=Path)

    args = parser.parse_args()

    if args.command == "init":
        bootstrap_db()
        print("Database initialised at", DB_PATH)
    elif args.command == "import_csv":
        df = _load_csv(args.csv_path)
        inserted, skipped = save_transactions_from_df(df)
        print(
            f"Import completed. Inserted {inserted} transactions, skipped {skipped} duplicates."
        )
