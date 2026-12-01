from django.urls import path

from warehouse.resources.auth_resource import LoginResource, LogoutResource, MeResource
from warehouse.resources.dashboard_resource import DashboardResource, PalletsResource
from warehouse.resources.health_resource import health
from warehouse.resources.user_resource import (
    UserBlockResource,
    UserPasswordResource,
    UserRoleResource,
    UsersResource,
    UserUnblockResource,
)
from warehouse.resources.warehouse_resource import (
    LoadResource,
    LocationResource,
    LocationsResource,
    ShuttleResource,
    UnloadResource,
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
    path("api/locations/", LocationsResource.as_view()),
    path("api/locations/<str:code>/", LocationResource.as_view()),
    path("api/locations/<str:code>/load/", LoadResource.as_view()),
    path("api/locations/<str:code>/unload/", UnloadResource.as_view()),
    path("api/shuttle/", ShuttleResource.as_view()),
    path("api/dashboard/", DashboardResource.as_view()),
    path("api/pallets/", PalletsResource.as_view()),
]

handler404 = "warehouse.resources.error_handler.not_found"
handler500 = "warehouse.resources.error_handler.server_error"
