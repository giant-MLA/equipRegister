from decimal import Decimal

import pytest

from imports.parsing import (
    CsvFormatError,
    check_header,
    iter_parsed_rows,
    parse_row,
)

HEADER = [
    "sku",
    "name",
    "category",
    "manufacturer",
    "quantity",
    "unit_price",
    "ownership",
    "assigned_to",
    "department",
    "custodian",
]


def cells(**overrides) -> list[str]:
    values = {
        "sku": "LT-0001",
        "name": "ThinkPad T14 Gen 4",
        "category": "LAPTOP",
        "manufacturer": "Lenovo",
        "quantity": "12",
        "unit_price": "1450.00",
        "ownership": "owned",
        "assigned_to": "A. Mwangi",
        "department": "IT",
        "custodian": "A. Mwangi",
    }
    values.update(overrides)
    return [values[column] for column in HEADER]


def test_header_must_carry_every_required_column():
    with pytest.raises(CsvFormatError) as excinfo:
        check_header(["sku", "name", "category", "quantity", "unit_price", "ownership"])
    assert "manufacturer" in str(excinfo.value)


def test_header_needs_at_least_one_assignment_column():
    with pytest.raises(CsvFormatError) as excinfo:
        check_header([c for c in HEADER if c not in {"assigned_to", "department", "custodian"}])
    assert "assignment" in str(excinfo.value).lower()


def test_header_accepts_aliases_and_ignores_unknown_columns():
    header = check_header(
        [
            "Item Code",
            "Name",
            "Category",
            "Make",
            "Quantity",
            "Price",
            "Ownership Status",
            "Dept",
            "notes",
        ]
    )
    assert header.positions["sku"] == 0
    assert header.positions["manufacturer"] == 3
    assert header.positions["unit_price"] == 5
    assert header.positions["ownership"] == 6
    assert header.positions["department"] == 7
    assert header.ignored == ("notes",)


def test_missing_header_row_is_a_format_error():
    with pytest.raises(CsvFormatError):
        check_header([])


def test_valid_row_is_parsed_into_typed_values():
    parsed = parse_row(cells(), check_header(HEADER), 1, {})
    assert parsed.is_valid
    assert parsed.sku == "LT-0001"
    assert parsed.values["quantity"] == 12
    assert parsed.values["unit_price"] == Decimal("1450.00")
    assert parsed.values["ownership"] == "owned"
    assert parsed.values["category"] == "LAPTOP"


def test_sku_is_upper_cased_before_it_is_checked():
    parsed = parse_row(cells(sku=" lt-0001 "), check_header(HEADER), 1, {})
    assert parsed.is_valid
    assert parsed.values["sku"] == "LT-0001"


@pytest.mark.parametrize("field", ["name", "category", "manufacturer", "quantity", "unit_price"])
def test_important_fields_are_required(field):
    parsed = parse_row(cells(**{field: ""}), check_header(HEADER), 1, {})
    assert not parsed.is_valid
    assert field in " ".join(parsed.errors)


def test_ownership_must_be_one_of_the_four_kinds():
    parsed = parse_row(cells(ownership="hired"), check_header(HEADER), 1, {})
    assert not parsed.is_valid
    assert "owned, leased, rented, borrowed" in " ".join(parsed.errors)


def test_negative_and_fractional_quantity_are_rejected():
    for bad in ["-3", "12.5", "twelve"]:
        parsed = parse_row(cells(quantity=bad), check_header(HEADER), 1, {})
        assert not parsed.is_valid, bad


def test_price_accepts_thousands_separators_and_is_quantised():
    parsed = parse_row(cells(unit_price=" 1,450.5 "), check_header(HEADER), 1, {})
    assert parsed.is_valid
    assert parsed.values["unit_price"] == Decimal("1450.50")


def test_negative_price_is_rejected():
    parsed = parse_row(cells(unit_price="-1"), check_header(HEADER), 1, {})
    assert not parsed.is_valid


def test_a_row_needs_some_assignment_detail():
    parsed = parse_row(
        cells(assigned_to="", department="", custodian=""), check_header(HEADER), 1, {}
    )
    assert not parsed.is_valid
    assert "assignment details" in " ".join(parsed.errors)


def test_duplicate_sku_in_the_same_file_is_flagged():
    header = check_header(HEADER)
    seen: dict[str, int] = {}
    first = parse_row(cells(), header, 1, seen)
    second = parse_row(cells(name="Duplicate"), header, 2, seen)
    assert first.is_valid
    assert not second.is_valid
    assert "repeats row 1" in " ".join(second.errors)


def test_blank_lines_are_skipped_and_rows_are_numbered_from_one():
    rows = iter(
        [
            cells(),
            ["", "", "", "", "", "", "", "", "", ""],
            cells(sku="MN-0042"),
        ]
    )
    parsed = list(iter_parsed_rows(check_header(HEADER), rows))
    assert [row.row_number for row in parsed] == [1, 2]
    assert [row.sku for row in parsed] == ["LT-0001", "MN-0042"]


def test_all_problems_in_a_row_are_reported_together():
    parsed = parse_row(
        cells(manufacturer="", unit_price="", ownership=""), check_header(HEADER), 1, {}
    )
    assert len(parsed.errors) == 3
