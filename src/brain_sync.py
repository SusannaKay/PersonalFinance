"""Sync helpers for exchanging expenses with the Brain server."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any, Dict, Iterable, List

from dotenv import load_dotenv

from db import CATEGORIES, get_connection, get_sync_state, update_sync_state
from src.amount_utils import normalize_amount_value
from db import _normalize_category, _normalize_date

load_dotenv()

SYNC_DEFAULT_SINCE = "1970-01-01"


def _get_brain_config() -> tuple[str, str]:
    BRAIN_URL = (os.getenv("BRAIN_URL") or "").strip().strip('"').strip("'").rstrip(
        "/"
    )
    BRAIN_SHARED_TOKEN = (
        (os.getenv("BRAIN_SHARED_TOKEN") or "").strip().strip('"').strip("'")
    )
    if not BRAIN_URL or not BRAIN_SHARED_TOKEN:
        raise RuntimeError("BRAIN_URL and BRAIN_SHARED_TOKEN must be configured")
    return BRAIN_URL, BRAIN_SHARED_TOKEN


def _request_json(
    method: str,
    url: str,
    BRAIN_URL: str,
    BRAIN_SHARED_TOKEN: str,
    payload: Any | None = None,
) -> Any:
    headers = {"Accept": "application/json", "X-BRAIN-TOKEN": BRAIN_SHARED_TOKEN}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") if exc.fp else ""
        raise RuntimeError(
            f"Brain request failed: {exc.code} {exc.reason} {body}".strip()
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Brain request failed: {exc}") from exc


def loadSyncState() -> Dict[str, Any]:
    conn = get_connection()
    try:
        return get_sync_state(conn)
    finally:
        conn.close()


def saveSyncState(state: Dict[str, Any]) -> None:
    conn = get_connection()
    try:
        update_sync_state(
            conn,
            last_sync_ts=state.get("last_sync_ts"),
            last_sync_status=state.get("last_sync_status"),
            last_sync_message=state.get("last_sync_message"),
        )
    finally:
        conn.close()


def _normalize_ts(value: Any) -> str:
    if value is None:
        raise ValueError("ts is required")
    text = str(value).strip()
    if not text:
        raise ValueError("ts is required")
    try:
        return _normalize_date(text)
    except ValueError:
        if "T" in text:
            return _normalize_date(text.split("T", 1)[0])
        raise


def _expense_signature(expense: Dict[str, Any]) -> tuple:
    return (
        expense.get("ts"),
        expense.get("amount"),
        (expense.get("note") or "").strip(),
        expense.get("category"),
        expense.get("source"),
    )


def _fetch_existing_signatures(conn) -> set[tuple]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT date, amount, merchant_clean, category_id, source
        FROM transactions
        """
    )
    signatures = set()
    for row in cur.fetchall():
        signatures.add(
            (
                row[0],
                row[1],
                row[2] or "",
                row[3],
                row[4] or "financeapp",
            )
        )
    return signatures


def _normalize_expense(expense: Dict[str, Any]) -> Dict[str, Any] | None:
    ts_raw = expense.get("ts")
    if ts_raw is None:
        return None
    amount_value = normalize_amount_value(expense.get("amount"))
    if amount_value is None:
        return None
    note = str(expense.get("note") or "").strip()
    category_raw = expense.get("category")
    category_id = _normalize_category(category_raw)
    if category_id not in CATEGORIES:
        category_id = "unknown"
    source = str(expense.get("source") or "brain").strip() or "brain"
    try:
        ts_value = _normalize_ts(ts_raw)
    except ValueError:
        return None
    return {
        "ts": ts_value,
        "amount": amount_value,
        "note": note,
        "category": category_id,
        "source": source,
    }


def pullFromBrain(sinceTs: str | None) -> List[Dict[str, Any]]:
    BRAIN_URL, BRAIN_SHARED_TOKEN = _get_brain_config()
    since_value = sinceTs or SYNC_DEFAULT_SINCE
    query = urllib.parse.urlencode({"since": since_value})
    url = f"{BRAIN_URL}/finance/export?{query}"
    payload = _request_json("GET", url, BRAIN_URL, BRAIN_SHARED_TOKEN) or []
    if not isinstance(payload, list):
        raise RuntimeError("Brain export returned unexpected payload")
    return payload


def pushToBrain(expenses: Iterable[Dict[str, Any]]) -> int:
    expenses_list = list(expenses)
    if not expenses_list:
        return 0
    BRAIN_URL, BRAIN_SHARED_TOKEN = _get_brain_config()
    url = f"{BRAIN_URL}/finance/bulk_import"
    _request_json("POST", url, BRAIN_URL, BRAIN_SHARED_TOKEN, expenses_list)
    return len(expenses_list)


def _import_expenses(expenses: Iterable[Dict[str, Any]]) -> int:
    conn = get_connection()
    conn.execute("PRAGMA foreign_keys = ON")
    inserted = 0
    try:
        existing = _fetch_existing_signatures(conn)
        cur = conn.cursor()
        now = datetime.utcnow().isoformat()
        for item in expenses:
            normalized = _normalize_expense(item)
            if not normalized:
                continue
            signature = _expense_signature(normalized)
            if signature in existing:
                continue
            note = normalized.get("note") or "Unknown"
            cur.execute(
                """
                INSERT INTO transactions (
                    date, merchant_raw, merchant_clean, amount, currency,
                    account, category_id, source_file, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized["ts"],
                    note,
                    note,
                    normalized["amount"],
                    None,
                    None,
                    normalized["category"],
                    None,
                    normalized["source"],
                    now,
                ),
            )
            existing.add(signature)
            inserted += 1
        conn.commit()
        return inserted
    finally:
        conn.close()


def _local_expenses_for_push() -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT date, amount, merchant_clean, category_id, source
            FROM transactions
            """
        )
        expenses: List[Dict[str, Any]] = []
        for row in cur.fetchall():
            ts_value = row[0]
            if not ts_value:
                continue
            amount_value = row[1]
            note = row[2] or ""
            category_id = row[3] or "unknown"
            source = row[4] or "financeapp"
            if source == "brain":
                continue
            expenses.append(
                {
                    "ts": ts_value,
                    "amount": amount_value,
                    "note": note,
                    "category": category_id,
                    "source": source or "financeapp",
                }
            )
        return expenses
    finally:
        conn.close()


def runSync() -> Dict[str, Any]:
    sync_started = datetime.utcnow().isoformat()
    saveSyncState(
        {
            "last_sync_status": "running",
            "last_sync_message": "Sync in corso...",
        }
    )
    state = loadSyncState()
    try:
        pulled = pullFromBrain(state.get("last_sync_ts"))
        imported = _import_expenses(pulled)
        outbound = _local_expenses_for_push()
        pushed = pushToBrain(outbound)
        saveSyncState(
            {
                "last_sync_ts": sync_started,
                "last_sync_status": "success",
                "last_sync_message": f"Sync completato: importate {imported}, inviate {pushed}.",
            }
        )
        return {
            "imported": imported,
            "pushed": pushed,
        }
    except Exception as exc:
        saveSyncState(
            {
                "last_sync_status": "failure",
                "last_sync_message": str(exc),
            }
        )
        return {"error": str(exc)}
