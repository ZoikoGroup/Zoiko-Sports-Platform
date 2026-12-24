"""Routes of the invitations API, included under /api/v1/invitations/ in config/urls.py."""

from django.urls import URLPattern, path

from . import views

app_name = "organizations"

urlpatterns: list[URLPattern] = [
    path("", views.InvitationCreateView.as_view(), name="invitation-create"),
    path("<uuid:invitation_id>/revoke/", views.InvitationRevokeView.as_view(), name="invitation-revoke"),
    path("<uuid:invitation_id>/resend/", views.InvitationResendView.as_view(), name="invitation-resend"),
    path("preview/", views.InvitationPreviewView.as_view(), name="invitation-preview"),
    path("accept/", views.InvitationAcceptView.as_view(), name="invitation-accept"),
]
