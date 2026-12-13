from decimal import Decimal

import pytest

from inventory.models import Item, Ownership

pytestmark = pytest.mark.django_db


@pytest.fixture
def items(db):
    rows = [
        ("LT-0001", "ThinkPad T14 Gen 4", "LAPTOP", "Lenovo", 12, "1450.00"),
        ("MN-0042", "Dell U2723QE", "MONITOR", "Dell", 3, "520.50"),
        ("PH-0007", "Pixel 8", "PHONE", "Google", 0, "699.99"),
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


def test_the_register_is_not_public(api_client):
    assert api_client.get("/api/items/").status_code == 401


def test_viewers_see_every_item_newest_ordering_by_sku(viewer_client, items):
    response = viewer_client.get("/api/items/")

    assert response.status_code == 200
    assert response.data["count"] == 3
    assert response.data["page"] == 1
    assert response.data["num_pages"] == 1
    assert [row["sku"] for row in response.data["results"]] == ["LT-0001", "MN-0042", "PH-0007"]


def test_search_matches_sku_name_category_and_manufacturer(viewer_client, items):
    assert _skus(viewer_client.get("/api/items/", {"search": "thinkpad"})) == ["LT-0001"]
    assert _skus(viewer_client.get("/api/items/", {"search": "dell"})) == ["MN-0042"]
    assert _skus(viewer_client.get("/api/items/", {"search": "phone"})) == ["PH-0007"]
    assert _skus(viewer_client.get("/api/items/", {"search": "mn-00"})) == ["MN-0042"]


def test_category_filter_is_case_insensitive(viewer_client, items):
    assert _skus(viewer_client.get("/api/items/", {"category": "monitor"})) == ["MN-0042"]


def test_ordering_can_be_reversed(viewer_client, items):
    assert _skus(viewer_client.get("/api/items/", {"ordering": "-unit_price"})) == [
        "LT-0001",
        "PH-0007",
        "MN-0042",
    ]


def test_an_unknown_ordering_field_falls_back_instead_of_erroring(viewer_client, items):
    response = viewer_client.get("/api/items/", {"ordering": "password"})

    assert response.status_code == 200
    assert [row["sku"] for row in response.data["results"]] == [
        "LT-0001",
        "MN-0042",
        "PH-0007",
    ]


def test_an_item_is_addressed_by_sku_whatever_the_case(viewer_client, items):
    response = viewer_client.get("/api/items/mn-0042/")

    assert response.status_code == 200
    assert response.data["sku"] == "MN-0042"
    assert response.data["manufacturer"] == "Dell"
    assert response.data["total_value"] == "1561.50"


def test_unknown_sku_is_404(viewer_client, items):
    assert viewer_client.get("/api/items/ZZ-0000/").status_code == 404


def test_rows_carry_the_assignment_details(viewer_client, items):
    row = viewer_client.get("/api/items/LT-0001/").data

    assert row["ownership"] == "owned"
    assert row["assigned_to"] == "A. Mwangi"
    assert row["department"] == "IT"
    assert row["custodian"] == "A. Mwangi"


def test_pagination_is_bounded(viewer_client, items):
    response = viewer_client.get("/api/items/", {"page_size": 2})

    assert response.data["count"] == 3
    assert response.data["num_pages"] == 2
    assert len(response.data["results"]) == 2


def _skus(response):
    assert response.status_code == 200
    return [row["sku"] for row in response.data["results"]]
