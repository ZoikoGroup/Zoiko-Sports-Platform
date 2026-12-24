"""Routes of the access requests API (Team & Access, P12.3), included under /api/v1/access-requests/."""

from django.urls import URLPattern, path

from . import views

app_name = "access_requests"

urlpatterns: list[URLPattern] = [
    path("", views.AccessRequestCreateView.as_view(), name="access-request-create"),
    path("<uuid:request_id>/approve/", views.AccessRequestApproveView.as_view(), name="access-request-approve"),
    path("<uuid:request_id>/decline/", views.AccessRequestDeclineView.as_view(), name="access-request-decline"),
    path("<uuid:request_id>/cancel/", views.AccessRequestCancelView.as_view(), name="access-request-cancel"),
    path("<uuid:request_id>/accept/", views.AccessRequestAcceptView.as_view(), name="access-request-accept"),
]
