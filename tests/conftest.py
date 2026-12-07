import pytest

import db


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point db.DB_PATH at a throwaway sqlite file and initialize its schema."""

    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    return db_path
