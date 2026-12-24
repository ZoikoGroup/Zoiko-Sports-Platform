"""Routes of the memberships API (Team & Access), included under /api/v1/memberships/ in config/urls.py."""

from django.urls import URLPattern, path

from . import views

app_name = "memberships"

urlpatterns: list[URLPattern] = [
    path("<uuid:membership_id>/", views.MembershipDetailView.as_view(), name="membership-detail"),
    path("<uuid:membership_id>/remove/", views.MembershipRemoveView.as_view(), name="membership-remove"),
    path(
        "<uuid:membership_id>/transfer-ownership/",
        views.OwnershipTransferView.as_view(),
        name="membership-transfer-ownership",
    ),
]
