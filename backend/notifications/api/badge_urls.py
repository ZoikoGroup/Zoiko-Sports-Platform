from django.urls import path

from .views import BadgesView

# Mounted at /api/v1/me/badges/ (config/urls.py).
urlpatterns = [path("", BadgesView.as_view(), name="badges")]
