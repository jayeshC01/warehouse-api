from django.http import JsonResponse
from django.urls import path


def health(request):
    """Unauthenticated readiness probe used by the evaluator and the host."""
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("", health),
    path("health/", health),
]
