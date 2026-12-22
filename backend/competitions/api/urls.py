"""Routes of the competitions API, included under /api/v1/competitions/ in config/urls.py."""

from django.urls import URLPattern, path

from .views import (
    CompetitionActivateView,
    CompetitionArchiveView,
    CompetitionCancelPreviewView,
    CompetitionCancelView,
    CompetitionCompleteView,
    CompetitionDetailView,
    CompetitionEventListCreateView,
    CompetitionListCreateView,
)

app_name = "competitions"

urlpatterns: list[URLPattern] = [
    path("", CompetitionListCreateView.as_view(), name="competitions"),
    path("<uuid:competition_id>/", CompetitionDetailView.as_view(), name="competition"),
    path("<uuid:competition_id>/events/", CompetitionEventListCreateView.as_view(), name="events"),
    # Status moves (P5.3).
    path("<uuid:competition_id>/activate/", CompetitionActivateView.as_view(), name="activate"),
    path("<uuid:competition_id>/complete/", CompetitionCompleteView.as_view(), name="complete"),
    path("<uuid:competition_id>/cancel-preview/", CompetitionCancelPreviewView.as_view(), name="cancel-preview"),
    path("<uuid:competition_id>/cancel/", CompetitionCancelView.as_view(), name="cancel"),
    path("<uuid:competition_id>/archive/", CompetitionArchiveView.as_view(), name="archive"),
]
