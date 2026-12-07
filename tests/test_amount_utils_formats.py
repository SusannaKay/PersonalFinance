from src.amount_utils import normalize_amount_value


def test_italian_format_with_thousands_and_decimal_comma():
    assert normalize_amount_value("1.234,56") == 1234.56


def test_us_format_with_thousands_comma_and_decimal_dot():
    assert normalize_amount_value("1,234.56") == 1234.56


def test_plain_comma_decimal():
    assert normalize_amount_value("12,50") == 12.5


def test_plain_dot_decimal_with_two_digits():
    assert normalize_amount_value("12.50") == 12.5


def test_dot_as_italian_thousands_separator():
    assert normalize_amount_value("1.234") == 1234.0


def test_negative_with_trailing_minus():
    assert normalize_amount_value("19,90-") == -19.9


def test_leading_minus_and_euro_symbol():
    assert normalize_amount_value("-€ 1.234,56") == -1234.56


def test_multiple_thousands_groups_italian():
    assert normalize_amount_value("1.234.567,89") == 1234567.89


def test_multiple_thousands_groups_us():
    assert normalize_amount_value("1,234,567.89") == 1234567.89


def test_empty_and_none_return_none():
    assert normalize_amount_value(None) is None
    assert normalize_amount_value("") is None
    assert normalize_amount_value("   ") is None


def test_numeric_input_passthrough():
    assert normalize_amount_value(42) == 42.0
    assert normalize_amount_value(-3.5) == -3.5
