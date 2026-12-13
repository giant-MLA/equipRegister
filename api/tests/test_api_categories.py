from decimal import Decimal

import pytest

from inventory.models import Item, Ownership

pytestmark = pytest.mark.django_db


@pytest.fixture
def items(db):
    rows = [
        ("LT-0001", "ThinkPad T14 Gen 4", "LAPTOP", "Lenovo", 12, "1450.00"),
        ("LT-0002", "ThinkPad X1", "LAPTOP", "Lenovo", 4, "1900.00"),
        ("MN-0042", "Dell U2723QE", "MONITOR", "Dell", 3, "520.50"),
    ]
    return [
        Item.objects.create(
            sku=sku,
            name=name,
            category=category,
            manufacturer=manufacturer,
            quantity=quantity,
            unit_price=Decimal(price),
            ownership=Ownership.OWNED,
            assigned_to="A. Mwangi",
            department="IT",
            custodian="A. Mwangi",
        )
        for sku, name, category, manufacturer, quantity, price in rows
    ]


def test_categories_are_listed_with_counts(viewer_client, items):
    response = viewer_client.get("/api/items/categories/")

    assert response.status_code == 200
    assert response.data == [
        {"category": "LAPTOP", "count": 2},
        {"category": "MONITOR", "count": 1},
    ]


def test_categories_need_authentication(api_client):
    assert api_client.get("/api/items/categories/").status_code == 401
