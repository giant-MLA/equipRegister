from decimal import Decimal

import pytest
from django.db import IntegrityError

from inventory.models import Item, Ownership

pytestmark = pytest.mark.django_db


def make_item(**overrides) -> Item:
    data = {
        "sku": "LT-0001",
        "name": "ThinkPad T14 Gen 4",
        "category": "LAPTOP",
        "manufacturer": "Lenovo",
        "quantity": 12,
        "unit_price": Decimal("1450.00"),
        "ownership": Ownership.OWNED,
        "assigned_to": "A. Mwangi",
        "department": "IT",
        "custodian": "A. Mwangi",
    }
    data.update(overrides)
    return Item.objects.create(**data)


def test_sku_is_stored_upper_case():
    item = make_item(sku="  lt-0001 ")
    assert item.sku == "LT-0001"


def test_sku_is_unique_across_the_register():
    make_item()
    with pytest.raises(IntegrityError):
        make_item(sku="lt-0001")


def test_unit_price_cannot_be_negative():
    with pytest.raises(IntegrityError):
        make_item(unit_price=Decimal("-0.01"))


def test_quantity_cannot_be_negative():
    with pytest.raises(IntegrityError):
        make_item(quantity=-1)


def test_an_item_must_have_some_assignment_detail():
    with pytest.raises(IntegrityError):
        make_item(assigned_to="", department="", custodian="")


def test_any_single_assignment_detail_is_enough():
    item = make_item(assigned_to="", department="Finance", custodian="")
    assert item.department == "Finance"


def test_search_covers_sku_name_category_and_manufacturer():
    make_item()
    make_item(
        sku="MN-0042",
        name="Dell U2723QE",
        category="MONITOR",
        manufacturer="Dell",
        unit_price=Decimal("520.50"),
    )

    assert list(Item.objects.search("thinkpad").values_list("sku", flat=True)) == ["LT-0001"]
    assert list(Item.objects.search("dell").values_list("sku", flat=True)) == ["MN-0042"]
    assert list(Item.objects.search("monitor").values_list("sku", flat=True)) == ["MN-0042"]
    assert Item.objects.search("").count() == 2


def test_total_value_multiplies_price_by_quantity():
    assert make_item().total_value == Decimal("17400.00")
