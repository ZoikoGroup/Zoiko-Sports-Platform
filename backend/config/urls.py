from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/me/notifications/", include("notifications.api.urls")),
    path("api/v1/me/badges/", include("notifications.api.badge_urls")),
    path("api/v1/me/notification-preferences/", include("notifications.api.preference_urls")),
    path("api/v1/me/", include("accounts.me_urls")),
    path("api/v1/invitations/", include("organizations.api.urls")),
    path("api/v1/memberships/", include("organizations.api.membership_urls")),
    path("api/v1/access-requests/", include("organizations.api.request_urls")),
    path("api/v1/activity/", include("activity.api.urls")),
    path("api/v1/venue-readiness/", include("readiness.api.urls")),
    path("api/v1/readiness-checks/", include("readiness.api.check_urls")),
    path("api/v1/competitions/", include("competitions.api.urls")),
    path("api/v1/events/", include("competitions.api.event_urls")),
    path("api/v1/", include("competitions.api.record_urls")),
    path("api/v1/reference/", include("reference.api.urls")),
    # Screen endpoints: one read per page (/api/v1/organizer/<page>/).
    path("api/v1/", include("workspaces.api.urls")),
    path("api/v1/health/", include("platform_core.urls")),
]

if settings.ADMIN_ENABLED:
    # Zoiko staff only (is_staff), at a configurable path; off by default outside development (P3.9).
    urlpatterns.append(path(settings.ADMIN_PATH, admin.site.urls))

if settings.DEBUG:
    # The OpenAPI schema, for local tooling only; production does not publish its API map.
    from drf_spectacular.views import SpectacularAPIView

    urlpatterns.append(path("api/v1/schema/", SpectacularAPIView.as_view(), name="openapi-schema"))

# /api/ paths answer in the platform error envelope; other paths keep Django's pages.
handler400 = "platform_core.errors.bad_request"
handler403 = "platform_core.errors.permission_denied"
handler404 = "platform_core.errors.not_found"
handler500 = "platform_core.errors.server_error"
