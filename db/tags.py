"""Tag CRUD and transaction-tag associations."""
from __future__ import annotations

from . import get_connection


def ensure_tag(name: str) -> int:
    if not name:
        raise ValueError("Tag name is required")

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM tags WHERE name = ?", (name,))
        row = cur.fetchone()
        if row:
            return row[0]

        cur.execute("INSERT INTO tags (name, archived) VALUES (?, 0)", (name,))
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def add_tag_to_transaction(transaction_id: int, tag_name: str) -> None:
    tag_id = ensure_tag(tag_name)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR IGNORE INTO transaction_tags (transaction_id, tag_id)
            VALUES (?, ?)
            """,
            (transaction_id, tag_id),
        )
        conn.commit()
    finally:
        conn.close()


def remove_tag_from_transaction(transaction_id: int, tag_name: str) -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM tags WHERE name = ?", (tag_name,))
        row = cur.fetchone()
        if not row:
            return
        tag_id = row[0]
        cur.execute(
            "DELETE FROM transaction_tags WHERE transaction_id = ? AND tag_id = ?",
            (transaction_id, tag_id),
        )
        conn.commit()
    finally:
        conn.close()


def archive_tag(tag_name: str) -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE tags SET archived = 1 WHERE name = ?",
            (tag_name,),
        )
        conn.commit()
    finally:
        conn.close()
