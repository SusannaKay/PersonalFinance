from src.category_assigner import KEYWORDS_PER_CATEGORY_ID, assign_category_by_keywords


def test_generic_ambiguous_gas_keyword_was_removed():
    assert "gas" not in KEYWORDS_PER_CATEGORY_ID["transport"]
    assert "gas" not in KEYWORDS_PER_CATEGORY_ID["housing"]


def test_gas_station_wording_resolves_to_transport():
    assert assign_category_by_keywords("Eni Gas Station Roma", None) == "transport"
    assert assign_category_by_keywords("Distributore Carburante Q8", None) == "transport"


def test_gas_bill_wording_resolves_to_housing():
    assert assign_category_by_keywords("Pagamento Bolletta Gas Eni", None) == "housing"
    assert assign_category_by_keywords("Utenza Gas Naturale", None) == "housing"


def test_metro_keyword_is_not_duplicated():
    assert KEYWORDS_PER_CATEGORY_ID["transport"].count("metro") == 1


def test_csv_header_leftover_removed_from_shopping_keywords():
    assert "data di inizio" not in KEYWORDS_PER_CATEGORY_ID["shopping"]
