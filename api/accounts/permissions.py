from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import UserRole


class IsEditor(BasePermission):
    """Only editors may change anything (canonically: start a CSV import)."""

    message = "This action requires the editor role."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.role == UserRole.EDITOR)


class IsEditorOrReadOnly(BasePermission):
    """Everyone signed in can read; only editors can write."""

    message = "This action requires the editor role."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return user.role == UserRole.EDITOR
