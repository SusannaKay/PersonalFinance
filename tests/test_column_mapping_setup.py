import pandas as pd

import src.ingestion as ingestion
from src.ingestion import MappingRequiredError, get_mapping_setup, load_and_normalize


def test_mapping_setup_marks_missing_optional_account_for_dashboard():
    columns = ["Data Contabile", "Data Valuta", "Importo", "Divisa", "Causale / Descrizione", "Stato ", "Canale"]

    setup = get_mapping_setup(columns, mappings_store={})

    account_field = next(field for field in setup["fields"] if field["field"] == "account")
    assert setup["signature"] == "data contabile|data valuta|importo|divisa|causale / descrizione|stato|canale"
    assert account_field == {
        "field": "account",
        "label": "Conto",
        "required": False,
        "current_column": None,
        "needs_selection": True,
    }


def test_load_and_normalize_can_request_dashboard_setup_for_missing_optional_account(tmp_path, monkeypatch):
    monkeypatch.setattr(ingestion, "CONFIG_PATH", tmp_path / "mappings.json")
    csv_path = tmp_path / "statement.csv"
    csv_path.write_text(
        "Data Contabile,Data Valuta,Importo,Divisa,Causale / Descrizione,Stato ,Canale\n"
        "01/03/2026,01/03/2026,-12.50,EUR,CAFFE TEST,Contabilizzato,POS\n",
        encoding="utf-8",
    )

    try:
        load_and_normalize([str(csv_path)], require_mapping_setup=True)
    except MappingRequiredError as exc:
        assert exc.setups[0]["filename"] == "statement.csv"
        assert exc.setups[0]["missing_fields"] == ["account"]
    else:
        raise AssertionError("Expected MappingRequiredError")


def test_load_and_normalize_accepts_dashboard_mapping_override_with_skipped_account(tmp_path, monkeypatch):
    monkeypatch.setattr(ingestion, "CONFIG_PATH", tmp_path / "mappings.json")
    csv_path = tmp_path / "statement.csv"
    csv_path.write_text(
        "Data Contabile,Data Valuta,Importo,Divisa,Causale / Descrizione,Stato ,Canale\n"
        "01/03/2026,01/03/2026,-12.50,EUR,CAFFE TEST,Contabilizzato,POS\n",
        encoding="utf-8",
    )
    signature = "data contabile|data valuta|importo|divisa|causale / descrizione|stato|canale"

    df = load_and_normalize(
        [str(csv_path)],
        mapping_overrides={signature: {"account": ""}},
        require_mapping_setup=True,
    )

    assert len(df) == 1
    assert df.loc[0, "merchant_raw"] == "CAFFE TEST"
    assert pd.isna(df.loc[0, "account"])
