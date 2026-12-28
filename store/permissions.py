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


class IsCliente(BasePermission):
    message = "Apenas clientes autenticados podem acessar este recurso."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        return (
            getattr(user, "role", None) == "cliente"
            and not user.is_staff
            and not user.is_superuser
        )