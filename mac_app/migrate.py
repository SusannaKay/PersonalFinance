"""Copia i dati del progetto nella cartella dell'app, senza toccare gli originali.

Uso: migrate.py DATABASE CARTELLA_CONFIG CARTELLA_DATI
Se l'app ha già un database non lo sovrascrive. La copia vale solo se integrità
e numero di righe di ogni tabella coincidono con l'originale.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from pathlib import Path


def row_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return {name: conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in tables}


def migrate_database(source: Path, target: Path) -> str:
    if target.exists():
        return "L'app ha già i suoi dati: li lascio come sono."
    if not source.is_file():
        return "Nessun database da copiare: l'app parte vuota."
    partial = target.with_name(target.name + ".copia")
    partial.unlink(missing_ok=True)
    original = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    copy = sqlite3.connect(partial)
    try:
        original.backup(copy)
        before, after = row_counts(original), row_counts(copy)
        intact = copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.DatabaseError:
        intact, before, after = False, {}, {}
    finally:
        copy.close()
        original.close()
    if not intact or before != after:
        partial.unlink(missing_ok=True)
        raise SystemExit("Mi fermo: non riesco a fare una copia fedele del database. L'originale non è stato toccato.")
    os.chmod(partial, 0o600)
    os.link(partial, target)  # fallisce se nel frattempo è comparso un database
    partial.unlink()
    return f"Dati copiati e controllati: {after.get('transactions', 0)} movimenti."


def migrate_config(source: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    for item in sorted(source.glob("*.json")) if source.is_dir() else []:
        if not item.name.endswith(".example.json") and not (target / item.name).exists():
            shutil.copyfile(item, target / item.name)


def main() -> None:
    database, config, data = (Path(value).expanduser() for value in sys.argv[1:4])
    data.mkdir(parents=True, exist_ok=True)
    os.chmod(data, 0o700)
    print(migrate_database(database, data / "bank_cleaner.db"))
    migrate_config(config, data / "config")


if __name__ == "__main__":
    main()
