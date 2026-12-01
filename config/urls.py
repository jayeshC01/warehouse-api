from django.urls import path

from warehouse.resources.auth_resource import LoginResource, LogoutResource, MeResource
from warehouse.resources.health_resource import health

urlpatterns = [
    path("", health),
    path("health/", health),
    path("api/auth/login/", LoginResource.as_view()),
    path("api/auth/logout/", LogoutResource.as_view()),
    path("api/auth/me/", MeResource.as_view()),
]

handler404 = "warehouse.resources.error_handler.not_found"
handler500 = "warehouse.resources.error_handler.server_error"
