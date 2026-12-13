"""The equipment CSV contract: which columns we read, and what makes a row usable.

Kept free of database and Celery concerns so the rules can be tested on their own.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from inventory.models import SKU_PATTERN, Ownership

# A file must carry these, whatever else it contains.
REQUIRED_COLUMNS = (
    "sku",
    "name",
    "category",
    "manufacturer",
    "quantity",
    "unit_price",
    "ownership",
)

# Assignment details: at least one column must be present, and every row must fill
# at least one of them.
ASSIGNMENT_COLUMNS = ("assigned_to", "department", "custodian")

CANONICAL_COLUMNS = REQUIRED_COLUMNS + ASSIGNMENT_COLUMNS

MAX_LENGTHS = {
    "sku": 64,
    "name": 255,
    "category": 64,
    "manufacturer": 128,
    "assigned_to": 150,
    "department": 128,
    "custodian": 128,
}

# Headers are matched case-insensitively after spaces/hyphens become underscores.
COLUMN_ALIASES = {
    "item_code": "sku",
    "code": "sku",
    "price": "unit_price",
    "cost": "unit_price",
    "make": "manufacturer",
    "ownership_status": "ownership",
    "acquisition": "ownership",
    "acquisition_type": "ownership",
    "responsible_employee": "assigned_to",
    "assigned_employee": "assigned_to",
    "employee": "assigned_to",
    "dept": "department",
}

SKU_REGEX = re.compile(SKU_PATTERN)
HEADER_SEPARATORS = re.compile(r"[\s\-]+")


class CsvFormatError(Exception):
    """The file as a whole cannot be used: bad header, empty, wrong encoding, too big."""


@dataclass(frozen=True)
class HeaderCheck:
    positions: dict[str, int]
    ignored: tuple[str, ...] = ()

    def cell(self, row: list[str], column: str) -> str:
        index = self.positions.get(column)
        if index is None or index >= len(row):
            return ""
        return (row[index] or "").strip()


@dataclass
class ParsedRow:
    row_number: int
    sku: str
    raw: dict[str, str]
    values: dict[str, object] | None
    errors: list[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def normalize_header(name: str | None) -> str:
    cleaned = (name or "").replace("\ufeff", "").strip().lower()
    return HEADER_SEPARATORS.sub("_", cleaned).strip("_")


def check_header(header_row: list[str] | None) -> HeaderCheck:
    """Return column positions, or raise if the file cannot be imported at all."""
    if not header_row or not any((cell or "").strip() for cell in header_row):
        raise CsvFormatError("The file has no header row.")

    positions: dict[str, int] = {}
    ignored: list[str] = []
    for index, raw_name in enumerate(header_row):
        name = normalize_header(raw_name)
        if not name:
            continue
        canonical = COLUMN_ALIASES.get(name, name)
        if canonical in CANONICAL_COLUMNS:
            positions.setdefault(canonical, index)
        else:
            ignored.append(name)

    missing = [column for column in REQUIRED_COLUMNS if column not in positions]
    if missing:
        raise CsvFormatError("Missing required column(s): " + ", ".join(missing) + ".")

    if not any(column in positions for column in ASSIGNMENT_COLUMNS):
        raise CsvFormatError(
            "Missing assignment details: the file needs at least one of "
            "assigned_to, department or custodian."
        )

    return HeaderCheck(positions=positions, ignored=tuple(ignored))


def _bounded(errors: list[str], column: str, value: str) -> str:
    limit = MAX_LENGTHS.get(column)
    if limit and len(value) > limit:
        errors.append(f"{column} is longer than {limit} characters")
        return value[:limit]
    return value


def _parse_quantity(text: str, errors: list[str]) -> int | None:
    if not text:
        errors.append("quantity is required")
        return None
    cleaned = text.replace(",", "").replace(" ", "")
    if not cleaned.isdigit():
        errors.append(f"quantity must be a whole number (got {text!r})")
        return None
    return int(cleaned)


def _parse_price(text: str, errors: list[str]) -> Decimal | None:
    if not text:
        errors.append("unit_price is required")
        return None
    cleaned = text.replace(",", "").replace(" ", "")
    try:
        price = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        errors.append(f"unit_price must be a number (got {text!r})")
        return None
    if price < 0:
        errors.append(f"unit_price cannot be negative (got {text!r})")
        return None
    if price > Decimal("9999999999.99"):
        errors.append(f"unit_price is out of range (got {text!r})")
        return None
    return price.quantize(Decimal("0.01"))


def _parse_ownership(text: str, errors: list[str]) -> str | None:
    if not text:
        errors.append("ownership is required (owned, leased, rented or borrowed)")
        return None
    value = text.strip().lower()
    if value not in Ownership.values:
        allowed = ", ".join(Ownership.values)
        errors.append(f"ownership must be one of {allowed} (got {text!r})")
        return None
    return value


def parse_row(
    cells: list[str],
    header: HeaderCheck,
    row_number: int,
    seen_skus: dict[str, int],
) -> ParsedRow:
    """Validate one data row. Every problem is collected, so the user sees all of them."""
    errors: list[str] = []
    raw = {column: header.cell(cells, column) for column in CANONICAL_COLUMNS}

    sku = _bounded(errors, "sku", header.cell(cells, "sku")).upper()
    if not sku:
        errors.append("sku is required")
    elif not SKU_REGEX.match(sku):
        errors.append(f"sku must be letters, digits, . _ or - (got {raw['sku']!r})")
    elif sku in seen_skus:
        errors.append(f"sku {sku} repeats row {seen_skus[sku]}")
    else:
        seen_skus[sku] = row_number

    name = _bounded(errors, "name", header.cell(cells, "name"))
    if not name:
        errors.append("name is required")

    category = _bounded(errors, "category", header.cell(cells, "category")).upper()
    if not category:
        errors.append("category is required")

    manufacturer = _bounded(errors, "manufacturer", header.cell(cells, "manufacturer"))
    if not manufacturer:
        errors.append("manufacturer is required")

    quantity = _parse_quantity(header.cell(cells, "quantity"), errors)
    unit_price = _parse_price(header.cell(cells, "unit_price"), errors)
    ownership = _parse_ownership(header.cell(cells, "ownership"), errors)

    assigned_to = _bounded(errors, "assigned_to", header.cell(cells, "assigned_to"))
    department = _bounded(errors, "department", header.cell(cells, "department"))
    custodian = _bounded(errors, "custodian", header.cell(cells, "custodian"))
    if not (assigned_to or department or custodian):
        errors.append("assignment details are required: fill assigned_to, department or custodian")

    values: dict[str, object] | None = None
    if not errors:
        values = {
            "sku": sku,
            "name": name,
            "category": category,
            "manufacturer": manufacturer,
            "quantity": quantity,
            "unit_price": unit_price,
            "ownership": ownership,
            "assigned_to": assigned_to,
            "department": department,
            "custodian": custodian,
        }

    return ParsedRow(row_number=row_number, sku=sku, raw=raw, values=values, errors=errors)


def iter_parsed_rows(header: HeaderCheck, reader: Iterator[list[str]]) -> Iterator[ParsedRow]:
    """Yield one ParsedRow per non-blank data line, numbering rows from 1."""
    seen_skus: dict[str, int] = {}
    row_number = 0
    for cells in reader:
        if not any((cell or "").strip() for cell in cells):
            continue
        row_number += 1
        yield parse_row(cells, header, row_number, seen_skus)
