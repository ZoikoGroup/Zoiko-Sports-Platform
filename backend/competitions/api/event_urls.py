"""Routes across competitions, included under /api/v1/events/ in config/urls.py (P5.8)."""

from django.urls import URLPattern, path

from .views import (
    EventAbandonView,
    EventCancelView,
    EventCompleteView,
    EventCorrectTimesView,
    EventListView,
    EventScheduleView,
    EventStartView,
    VenueOptionsView,
)

app_name = "events"

urlpatterns: list[URLPattern] = [
    path("", EventListView.as_view(), name="events"),
    path("venue-options/", VenueOptionsView.as_view(), name="venue-options"),
    # Status moves and the event lead's commands (P5.3, D-057).
    path("<uuid:event_id>/schedule/", EventScheduleView.as_view(), name="schedule"),
    path("<uuid:event_id>/cancel/", EventCancelView.as_view(), name="cancel"),
    path("<uuid:event_id>/start/", EventStartView.as_view(), name="start"),
    path("<uuid:event_id>/complete/", EventCompleteView.as_view(), name="complete"),
    path("<uuid:event_id>/abandon/", EventAbandonView.as_view(), name="abandon"),
    path("<uuid:event_id>/correct-times/", EventCorrectTimesView.as_view(), name="correct-times"),
]
