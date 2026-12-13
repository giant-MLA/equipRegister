import json
from io import StringIO
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import User, UserRole

pytestmark = pytest.mark.django_db

VIEWER = {
    "email": "viewer@example.com",
    "full_name": "Vera Viewer",
    "role": "viewer",
    "password": "ViewerPass123!",
    "is_staff": False,
}
EDITOR = {
    "email": "editor@example.com",
    "full_name": "Eddie Editor",
    "role": "editor",
    "password": "EditorPass123!",
    "is_staff": True,
}


def write(tmp_path: Path, entries: list[dict]) -> Path:
    path = tmp_path / "users.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def seed(path: Path, *args: str) -> str:
    out = StringIO()
    call_command("ensure_demo_users", "--file", str(path), *args, stdout=out)
    return out.getvalue()


def test_it_creates_the_users_listed_in_the_file(tmp_path):
    seed(write(tmp_path, [VIEWER, EDITOR]))

    assert User.objects.count() == 2
    editor = User.objects.get(email="editor@example.com")
    assert editor.role == UserRole.EDITOR
    assert editor.is_staff is True
    assert editor.check_password("EditorPass123!")

    viewer = User.objects.get(email="viewer@example.com")
    assert viewer.role == UserRole.VIEWER
    assert viewer.is_staff is False


def test_email_is_normalised(tmp_path):
    seed(write(tmp_path, [{**VIEWER, "email": "  Viewer@Example.COM "}]))

    assert User.objects.filter(email="viewer@example.com").exists()


def test_roles_default_to_viewer_when_is_staff_is_left_out(tmp_path):
    entry = {key: value for key, value in VIEWER.items() if key != "is_staff"}
    seed(write(tmp_path, [entry]))

    assert User.objects.get(email="viewer@example.com").is_staff is False


def test_running_twice_creates_nothing_the_second_time(tmp_path):
    path = write(tmp_path, [VIEWER, EDITOR])
    seed(path)
    output = seed(path)

    assert User.objects.count() == 2
    assert "0 created" in output
    assert "2 already present" in output


def test_it_never_touches_an_existing_password(tmp_path):
    path = write(tmp_path, [VIEWER])
    seed(path)
    user = User.objects.get(email="viewer@example.com")
    user.set_password("changed-by-hand")
    user.save()

    seed(path)

    user.refresh_from_db()
    assert user.check_password("changed-by-hand")


def test_force_resets_the_password(tmp_path):
    path = write(tmp_path, [VIEWER])
    seed(path)
    user = User.objects.get(email="viewer@example.com")
    user.set_password("changed-by-hand")
    user.save()

    seed(path, "--force")

    user.refresh_from_db()
    assert user.check_password("ViewerPass123!")


def test_an_unknown_role_creates_nothing_at_all(tmp_path):
    """The whole file is checked first, so a bad last line cannot leave a half-seeded database."""
    path = write(tmp_path, [VIEWER, {**EDITOR, "role": "admin"}])

    with pytest.raises(CommandError, match="unknown role 'admin'"):
        seed(path)

    assert User.objects.count() == 0


def test_a_missing_field_is_an_error(tmp_path):
    broken = {key: value for key, value in VIEWER.items() if key != "password"}

    with pytest.raises(CommandError, match="missing password"):
        seed(write(tmp_path, [broken]))

    assert User.objects.count() == 0


def test_a_missing_file_is_an_error(tmp_path):
    with pytest.raises(CommandError, match="no demo user file"):
        seed(tmp_path / "absent.json")


def test_broken_json_is_an_error(tmp_path):
    path = tmp_path / "users.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(CommandError, match="not valid JSON"):
        seed(path)


def test_seed_demo_users_zero_skips_everything(tmp_path, monkeypatch):
    monkeypatch.setenv("SEED_DEMO_USERS", "0")
    output = seed(write(tmp_path, [VIEWER]))

    assert User.objects.count() == 0
    assert "skipping" in output


def test_the_shipped_file_holds_four_valid_users():
    """Pins accounts/demo_users.json: the file the container seeds on every start."""
    path = Path(settings.BASE_DIR) / "accounts" / "demo_users.json"
    entries = json.loads(path.read_text(encoding="utf-8"))

    assert len(entries) == 4
    emails = [entry["email"] for entry in entries]
    assert len(set(emails)) == 4
    assert {entry["role"] for entry in entries} == set(UserRole.values)
    assert all(entry.get("password") for entry in entries)
