"""Routes of readiness checks, included under /api/v1/readiness-checks/ in config/urls.py."""

from django.urls import URLPattern, path

from .views import CheckReviewView

app_name = "readiness-checks"

urlpatterns: list[URLPattern] = [
    path("<uuid:check_id>/review/", CheckReviewView.as_view(), name="review"),
]
