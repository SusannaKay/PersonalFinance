import hashlib

import pytest

import db
from mac_app.migrate import migrate_database


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_migration_copies_once_and_leaves_the_original_untouched(temp_db, tmp_path):
    db.create_category("Categoria di prova")
    before = _digest(temp_db)
    target = tmp_path / "app" / "bank_cleaner.db"
    target.parent.mkdir()

    assert "0 movimenti" in migrate_database(temp_db, target)
    assert _digest(temp_db) == before
    target.write_bytes(b"dati dell'app")
    assert "li lascio" in migrate_database(temp_db, target)
    assert target.read_bytes() == b"dati dell'app"


def test_migration_stops_on_a_damaged_database(tmp_path):
    source = tmp_path / "bank_cleaner.db"
    source.write_bytes(b"questo non e un database" * 100)
    target = tmp_path / "copia.db"
    with pytest.raises(SystemExit):
        migrate_database(source, target)
    assert [path.name for path in tmp_path.iterdir()] == ["bank_cleaner.db"]
