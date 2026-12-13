import json
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User, UserRole

DEFAULT_FILE = Path(settings.BASE_DIR) / "accounts" / "demo_users.json"


class Command(BaseCommand):
    """Create the accounts the README documents, from a data file rather than from code.

    The list lives in accounts/demo_users.json, so adding a person, changing a role or a
    password is a data edit — no Python changed, no migration. entrypoint.sh runs this on
    every container start, which is why the command has to stay idempotent.
    """

    help = "Create the demo accounts listed in accounts/demo_users.json (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default=str(DEFAULT_FILE),
            help=f"JSON file of users to seed. Default: {DEFAULT_FILE}",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Reset the password of accounts that already exist.",
        )

    def read_users(self, path: str) -> list[dict]:
        try:
            raw = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise CommandError(f"no demo user file at {path}") from exc
        try:
            entries = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CommandError(f"{path} is not valid JSON: {exc}") from exc
        if not isinstance(entries, list) or not entries:
            raise CommandError(f"{path} must contain a non-empty list of users")
        return entries

    def normalise(self, entries: list[dict]) -> list[dict]:
        """Validate the whole file before touching the database, so a typo on line 4 cannot
        leave accounts 1-3 created and the rest missing."""
        users = []
        for entry in entries:
            missing = [key for key in ("email", "password", "role") if not entry.get(key)]
            if missing:
                raise CommandError(f"user entry is missing {', '.join(missing)}: {entry}")

            email = str(entry["email"]).strip().lower()
            role = str(entry["role"])
            if role not in UserRole.values:
                raise CommandError(
                    f"{email}: unknown role {role!r}, expected one of {list(UserRole.values)}"
                )

            users.append(
                {
                    "email": email,
                    "password": str(entry["password"]),
                    "role": role,
                    "full_name": str(entry.get("full_name", "")),
                    "is_staff": bool(entry.get("is_staff", role == UserRole.EDITOR)),
                }
            )
        return users

    def handle(self, *args, **options):
        if os.environ.get("SEED_DEMO_USERS", "1").strip() == "0" and not options["force"]:
            self.stdout.write("SEED_DEMO_USERS=0 - skipping demo accounts.")
            return

        entries = self.normalise(self.read_users(options["file"]))
        created = reset = 0

        for entry in entries:
            user = User.objects.filter(email=entry["email"]).first()
            if user is None:
                User.objects.create_user(
                    email=entry["email"],
                    password=entry["password"],
                    full_name=entry["full_name"],
                    role=entry["role"],
                    is_staff=entry["is_staff"],
                )
                created += 1
                self.stdout.write(f"created {entry['email']} ({entry['role']})")
            elif options["force"]:
                user.set_password(entry["password"])
                user.save(update_fields=["password"])
                reset += 1
                self.stdout.write(f"password reset for {entry['email']}")

        self.stdout.write(
            self.style.SUCCESS(
                f"demo accounts ready from {Path(options['file']).name}: {created} created, "
                f"{reset} password(s) reset, {len(entries) - created} already present"
            )
        )
