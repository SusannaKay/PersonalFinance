import db


def test_app_settings_default_payday_day(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    settings = db.get_app_settings()

    assert settings["payday_day"] == 1


def test_app_settings_persist_payday_day(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    db.update_app_settings(payday_day=27)

    assert db.get_app_settings()["payday_day"] == 27


def test_app_settings_reject_invalid_payday_day(tmp_path, monkeypatch):
    db_path = tmp_path / "bank.db"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    db.init_db()

    try:
        db.update_app_settings(payday_day=32)
    except ValueError as exc:
        assert "tra 1 e 31" in str(exc)
    else:
        raise AssertionError("Expected invalid payday day to raise ValueError")
