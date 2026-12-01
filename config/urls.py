from django.urls import path

from warehouse.resources.auth_resource import LoginResource, LogoutResource, MeResource
from warehouse.resources.health_resource import health
from warehouse.resources.user_resource import (
    UserBlockResource,
    UserPasswordResource,
    UserRoleResource,
    UsersResource,
    UserUnblockResource,
)

urlpatterns = [
    path("", health),
    path("health/", health),
    path("api/auth/login/", LoginResource.as_view()),
    path("api/auth/logout/", LogoutResource.as_view()),
    path("api/auth/me/", MeResource.as_view()),
    path("api/users/", UsersResource.as_view()),
    path("api/users/<str:user_id>/role/", UserRoleResource.as_view()),
    path("api/users/<str:user_id>/password/", UserPasswordResource.as_view()),
    path("api/users/<str:user_id>/block/", UserBlockResource.as_view()),
    path("api/users/<str:user_id>/unblock/", UserUnblockResource.as_view()),
]

handler404 = "warehouse.resources.error_handler.not_found"
handler500 = "warehouse.resources.error_handler.server_error"
