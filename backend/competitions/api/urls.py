"""Routes of the competitions API, included under /api/v1/competitions/ in config/urls.py."""

from django.urls import URLPattern, path

from .views import CompetitionDetailView, CompetitionEventListCreateView, CompetitionListCreateView

app_name = "competitions"

urlpatterns: list[URLPattern] = [
    path("", CompetitionListCreateView.as_view(), name="competitions"),
    path("<uuid:competition_id>/", CompetitionDetailView.as_view(), name="competition"),
    path("<uuid:competition_id>/events/", CompetitionEventListCreateView.as_view(), name="events"),
]
