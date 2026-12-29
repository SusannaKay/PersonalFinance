import pytest

from src import merchant_cleaner
from src.merchant_cleaner import clean_merchant


@pytest.mark.parametrize(
    "raw,expected",
    [
        (
            "pagamento con carta - carta*0000 visa digit-00:00-sumup *forno rossi srls milano it2025-01-15",
            "Forno Rossi Srls Milano It",
        ),
        (
            "PAGAMENTO INTERNET - SUMUP *Gelateria Test Milano 2024-12-01 Extra",
            "Gelateria Test Milano",
        ),
    ],
)
def test_clean_merchant_handles_sumup_sub_merchants(raw: str, expected: str) -> None:
    assert clean_merchant(raw) == expected


def test_own_names_come_from_the_local_config(tmp_path, monkeypatch):
    names = tmp_path / "merchant_names.json"
    monkeypatch.setattr(merchant_cleaner, "NAMES_PATH", names)
    merchant_cleaner._known_merchants.cache_clear()
    assert clean_merchant("POS MARIO ROSSI SNC 123") == "Mario Rossi Snc 123"
    names.write_text('{"Mario Rossi SNC": "Alimentari Rossi"}', encoding="utf-8")
    merchant_cleaner._known_merchants.cache_clear()
    assert clean_merchant("POS MARIO ROSSI SNC 123") == "Alimentari Rossi"
    names.write_text("non è json", encoding="utf-8")
    merchant_cleaner._known_merchants.cache_clear()
    assert clean_merchant("NETFLIX.COM") == "Netflix"
    merchant_cleaner._known_merchants.cache_clear()
