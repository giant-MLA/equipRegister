import os

from django.core.management.base import BaseCommand

from accounts.models import User, UserRole

DEMO_USERS = [
    ("viewer@example.com", "ViewerPass123!", "Vera Viewer", UserRole.VIEWER),
    ("editor@example.com", "EditorPass123!", "Eddie Editor", UserRole.EDITOR),
]


class Command(BaseCommand):
    help = "Create the demo accounts the web app documents (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Reset the password of existing demo accounts.",
        )

    def handle(self, *args, **options):
        if os.environ.get("SEED_DEMO_USERS", "1").strip() == "0" and not options["force"]:
            self.stdout.write("SEED_DEMO_USERS=0 - skipping demo accounts.")
            return

        created = 0
        reset = 0
        for email, password, full_name, role in DEMO_USERS:
            user = User.objects.filter(email=email).first()
            if user is None:
                User.objects.create_user(
                    email=email,
                    password=password,
                    full_name=full_name,
                    role=role,
                    is_staff=role == UserRole.EDITOR,
                )
                created += 1
                self.stdout.write(f"created {email} ({role})")
            elif options["force"]:
                user.set_password(password)
                user.save(update_fields=["password"])
                reset += 1
                self.stdout.write(f"password reset for {email}")

        self.stdout.write(
            self.style.SUCCESS(
                f"demo accounts ready: {created} created, {reset} password(s) reset, "
                f"{len(DEMO_USERS) - created} already present"
            )
        )
