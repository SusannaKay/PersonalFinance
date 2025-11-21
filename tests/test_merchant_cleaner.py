import pytest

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
