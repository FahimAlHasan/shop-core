"""Core site-wide views for the foundation module."""

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render


def home_view(request: HttpRequest) -> HttpResponse:
    """Render the public storefront landing page."""
    return render(request, "pages/home.html")


def health_check_view(request: HttpRequest) -> JsonResponse:
    """Lightweight liveness endpoint used by Docker/monitoring checks."""
    return JsonResponse({"status": "ok"})
