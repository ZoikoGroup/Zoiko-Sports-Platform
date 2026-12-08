"""Routes across competitions, included under /api/v1/events/ in config/urls.py (P5.8)."""

from django.urls import URLPattern, path

from .views import EventListView, VenueOptionsView

app_name = "events"

urlpatterns: list[URLPattern] = [
    path("", EventListView.as_view(), name="events"),
    path("venue-options/", VenueOptionsView.as_view(), name="venue-options"),
]
