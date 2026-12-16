from django.urls import path

from .views import (
    NotificationAcknowledgeView,
    NotificationDetailView,
    NotificationListView,
    NotificationReadAllView,
    NotificationReadView,
)

# Mounted at /api/v1/me/notifications/ (config/urls.py).
urlpatterns = [
    path("", NotificationListView.as_view(), name="notification-list"),
    path("read-all/", NotificationReadAllView.as_view(), name="notification-read-all"),
    path("<uuid:notification_id>/", NotificationDetailView.as_view(), name="notification-detail"),
    path("<uuid:notification_id>/read/", NotificationReadView.as_view(read=True), name="notification-read"),
    path("<uuid:notification_id>/unread/", NotificationReadView.as_view(read=False), name="notification-unread"),
    path("<uuid:notification_id>/acknowledge/", NotificationAcknowledgeView.as_view(), name="notification-acknowledge"),
]
