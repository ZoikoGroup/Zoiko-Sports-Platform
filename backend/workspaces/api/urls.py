"""Routes of the screen endpoints, included under /api/v1/ in config/urls.py."""

from django.urls import URLPattern, path

from ..organizer.venues import VenuesScreenView
from ..venue.readiness import VenueReadinessDetailView, VenueReadinessScreenView

app_name = "workspaces"

urlpatterns: list[URLPattern] = [
    path("organizer/venues/", VenuesScreenView.as_view(), name="organizer-venues"),
    path("venue/readiness/", VenueReadinessScreenView.as_view(), name="venue-readiness"),
    path("venue/readiness/<uuid:readiness_id>/", VenueReadinessDetailView.as_view(), name="venue-readiness-detail"),
]
