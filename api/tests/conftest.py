import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

VIEWER_PASSWORD = "ViewerPass123!"
EDITOR_PASSWORD = "EditorPass123!"


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture(autouse=True)
def disable_login_throttle(settings):
    # Throttle counts live in the cache and would leak between tests.
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {"login": "10000/min"},
    }


@pytest.fixture
def viewer(db):
    return get_user_model().objects.create_user(
        email="viewer@example.com", password=VIEWER_PASSWORD, role="viewer", full_name="Vera Viewer"
    )


@pytest.fixture
def editor(db):
    return get_user_model().objects.create_user(
        email="editor@example.com",
        password=EDITOR_PASSWORD,
        role="editor",
        full_name="Eddie Editor",
    )


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def login():
    """Sign a client in and leave the bearer token on it."""

    def _login(client: APIClient, email: str, password: str) -> APIClient:
        response = client.post(
            "/api/auth/login/", {"email": email, "password": password}, format="json"
        )
        assert response.status_code == 200, response.data
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client

    return _login


@pytest.fixture
def viewer_client(viewer, login):
    return login(APIClient(), viewer.email, VIEWER_PASSWORD)


@pytest.fixture
def editor_client(editor, login):
    return login(APIClient(), editor.email, EDITOR_PASSWORD)
