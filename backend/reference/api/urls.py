from django.urls import path

from .views import CountryDetailView, CountryListView, SportListView, TimeZoneListView

urlpatterns = [
    path("sports/", SportListView.as_view(), name="reference-sports"),
    path("countries/", CountryListView.as_view(), name="reference-countries"),
    path("countries/<str:code>/", CountryDetailView.as_view(), name="reference-country"),
    path("time-zones/", TimeZoneListView.as_view(), name="reference-time-zones"),
]
