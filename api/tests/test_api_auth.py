import pytest

from tests.conftest import VIEWER_PASSWORD

pytestmark = pytest.mark.django_db


def test_login_returns_tokens_and_the_signed_in_user(api_client, viewer):
    response = api_client.post(
        "/api/auth/login/",
        {"email": viewer.email, "password": VIEWER_PASSWORD},
        format="json",
    )

    assert response.status_code == 200
    assert response.data["access"]
    assert response.data["refresh"]
    assert response.data["user"] == {
        "id": viewer.pk,
        "email": viewer.email,
        "full_name": "Vera Viewer",
        "role": "viewer",
        "can_import": False,
    }


def test_login_is_case_insensitive_on_email(api_client, editor):
    from tests.conftest import EDITOR_PASSWORD

    response = api_client.post(
        "/api/auth/login/",
        {"email": "EDITOR@Example.com", "password": EDITOR_PASSWORD},
        format="json",
    )

    assert response.status_code == 200
    assert response.data["user"]["can_import"] is True


def test_wrong_password_is_401(api_client, viewer):
    response = api_client.post(
        "/api/auth/login/", {"email": viewer.email, "password": "nope"}, format="json"
    )

    assert response.status_code == 401


def test_me_requires_a_token(api_client):
    assert api_client.get("/api/auth/me/").status_code == 401


def test_me_describes_the_caller(viewer_client, viewer):
    response = viewer_client.get("/api/auth/me/")

    assert response.status_code == 200
    assert response.data["email"] == viewer.email
    assert response.data["role"] == "viewer"
    assert response.data["can_import"] is False


def test_editor_is_told_they_can_import(editor_client):
    response = editor_client.get("/api/auth/me/")

    assert response.data["role"] == "editor"
    assert response.data["can_import"] is True
