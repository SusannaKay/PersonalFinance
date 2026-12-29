import os
import tempfile

import pytest

# Importing the API creates the database: keep it away from the real one.
os.environ["PERSONAL_FINANCE_DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="pf-tests-"), "bank.db")

import db  # noqa: E402


@pytest.fixture(autouse=True)
def default_categories():
    """Every test starts from the built-in categories, not from those another test (or the real DB) loaded."""

    def reset():
        db.CATEGORIES.clear()
        db.CATEGORIES.update(db.BASE_CATEGORIES)
        db._rebuild_category_mappings()

    reset()
    yield
    reset()


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point db.DB_PATH at a throwaway sqlite file and initialize its schema."""

    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()
    return db_path
