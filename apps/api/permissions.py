"""Custom DRF permissions enforcing role-based and ownership rules."""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsAdminRoleOrReadOnly(BasePermission):
    """Allow anyone to read; require administrator role for writes."""

    def has_permission(self, request, view) -> bool:
        if request.method in SAFE_METHODS:
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_admin_role
        )


class IsOrderOwnerOrAdmin(BasePermission):
    """Object-level permission preventing IDOR across customer orders."""

    def has_object_permission(self, request, view, obj) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and (obj.user_id == request.user.pk or request.user.is_admin_role)
        )
