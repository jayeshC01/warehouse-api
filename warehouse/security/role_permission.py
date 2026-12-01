from rest_framework.permissions import BasePermission


class HasRole(BasePermission):
    """Allows the request when the role in the security context is in the view's allowed_roles."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.role in view.allowed_roles)
