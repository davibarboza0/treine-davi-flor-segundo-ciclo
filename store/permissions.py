from rest_framework.permissions import BasePermission


class IsLojista(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        return (
            getattr(user, "role", None) == "lojista"
            or user.is_staff
            or user.is_superuser
        )