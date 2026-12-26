"""Role-based permission helpers for function-based views."""

from collections.abc import Callable
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse


def is_admin_user(user) -> bool:
    """Return True for authenticated users with the admin role or superuser flag."""
    return bool(user.is_authenticated and user.is_admin_role)


def admin_required(
    view_func: Callable[..., HttpResponse],
) -> Callable[..., HttpResponse]:
    """Allow only administrators; return 403 for authenticated customers.

    Anonymous users are redirected to the login page so they can sign in first.
    Authenticated non-admin users receive HTTP 403 instead of a login redirect.
    """

    @wraps(view_func)
    def wrapper(request: HttpRequest, *args, **kwargs) -> HttpResponse:
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not is_admin_user(request.user):
            raise PermissionDenied("Administrator access is required.")
        return view_func(request, *args, **kwargs)

    return wrapper
