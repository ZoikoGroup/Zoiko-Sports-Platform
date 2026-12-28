from django.urls import path

from .views import NotificationPreferencesView

# Mounted at /api/v1/me/notification-preferences/ (config/urls.py).
urlpatterns = [path("", NotificationPreferencesView.as_view(), name="notification-preferences")]
