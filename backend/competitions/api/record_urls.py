"""The organizer's records of venues and teams not on the platform yet (P5.2), under /api/v1/ in config/urls.py."""

from django.urls import URLPattern, path

from .views import TeamListCreateView, VenueRecordListCreateView

app_name = "competition-records"

urlpatterns: list[URLPattern] = [
    path("venue-records/", VenueRecordListCreateView.as_view(), name="venue-records"),
    path("team-records/", TeamListCreateView.as_view(), name="team-records"),
]
