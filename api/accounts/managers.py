from django.contrib.auth.base_user import BaseUserManager


class UserManager(BaseUserManager):
    """Email is the login identifier, so there is no username to normalise."""

    use_in_migrations = True

    def _clean_email(self, email: str) -> str:
        if not email:
            raise ValueError("An email address is required.")
        return self.normalize_email(email).strip().lower()

    def get_by_natural_key(self, username: str):
        """Sign-in is case-insensitive, like every other modern login form."""
        return self.get(**{f"{self.model.USERNAME_FIELD}__iexact": (username or "").strip()})

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        email = self._clean_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", "editor")

        if extra_fields.get("is_staff") is not True:
            raise ValueError("A superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("A superuser must have is_superuser=True.")

        return self.create_user(email, password, **extra_fields)
