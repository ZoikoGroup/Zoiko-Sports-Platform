"""HTTP endpoints of the reference module (P5.1): the lists the create forms offer.

Reference data belongs to no organization, so any signed-in member with a workspace may read it;
there is nothing to scope. The lists are short and change only with a new dataset version, so they
are returned whole (no pages) and may be cached briefly by the browser.
"""

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from platform_core.authorization import deny
from platform_core.filtering import parse_query_params
from platform_core.openapi import error_responses
from platform_core.workspace import HasWorkspaceContext

from .. import selectors
from .serializers import (
    CountryDetailSerializer,
    CountryListSerializer,
    CountrySerializer,
    IncludeRetiredFilter,
    SportListSerializer,
    SportSerializer,
    TimeZoneFilter,
    TimeZoneListSerializer,
)

# Browsers may reuse a list for five minutes; a new dataset version arrives with a deployment.
CACHE_CONTROL = "private, max-age=300"


def _cached(response: Response) -> Response:
    response["Cache-Control"] = CACHE_CONTROL
    return response


class SportListView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=["reference"],
        operation_id="reference_sports_list",
        summary="Sports catalogue",
        description=(
            "Doc 14's 24 sport keys with labels, aliases and participant model, by label (D-055). `enabled` "
            "marks the pilot sports (BASKETBALL, SOCCER) that a competition may be activated with. Retired keys "
            "only with `include_retired=true`. Needs a signed-in workspace; no permission beyond that."
        ),
        parameters=[IncludeRetiredFilter],
        responses={200: SportListSerializer, **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, IncludeRetiredFilter)
        rows = selectors.sports(include_retired=filters.get("include_retired", False))
        return _cached(
            Response({"version": selectors.sports_version(), "results": SportSerializer(rows, many=True).data})
        )


class CountryListView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=["reference"],
        operation_id="reference_countries_list",
        summary="Countries and areas",
        description=(
            "ISO 3166-1 countries and areas by name, each with its UN M49 region, sub-region and intermediate "
            "region, the workspace's operating region (derived, never typed in) and the IANA zones listed for "
            "it. `enabled` marks live-creation markets (the United States, D-055). A region selects records; it "
            "never grants access. Retired codes only with `include_retired=true`."
        ),
        parameters=[IncludeRetiredFilter],
        responses={200: CountryListSerializer, **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, IncludeRetiredFilter)
        rows = selectors.countries(include_retired=filters.get("include_retired", False))
        return _cached(
            Response({"version": selectors.countries_version(), "results": CountrySerializer(rows, many=True).data})
        )


class CountryDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=["reference"],
        operation_id="reference_country_retrieve",
        summary="One country or area",
        description=(
            "One country by ISO 3166-1 alpha-2 code (any case), retired or not, with its ISO 3166-2 "
            "subdivisions where imported (so far the United States: states, the district and outlying areas). "
            "Unknown codes answer 404."
        ),
        responses={200: CountryDetailSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, code: str) -> Response:
        country = selectors.country(code)
        if country is None:
            deny(visible=False)
        return _cached(Response(CountryDetailSerializer(country).data))


class TimeZoneListView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext]

    @extend_schema(
        tags=["reference"],
        operation_id="reference_time_zones_list",
        summary="IANA time zones",
        description=(
            "The canonical IANA zones the API accepts (Area/Location, plus UTC), by name, each with the "
            "countries that list it; `country` keeps only that country's zones, in IANA's order. A country is "
            "a selection aid, never a time zone. `version` is the IANA release of the pinned tzdata."
        ),
        parameters=[TimeZoneFilter],
        responses={200: TimeZoneListSerializer, **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, TimeZoneFilter)
        zones = selectors.time_zones()
        code = (filters.get("country") or "").upper()
        if code:
            order = {name: index for index, name in enumerate(selectors.time_zones_for(code))}
            zones = sorted((zone for zone in zones if zone[0] in order), key=lambda zone: order[zone[0]])
        results = [{"name": name, "countries": countries} for name, countries in zones]
        return _cached(Response({"version": selectors.time_zone_version(), "results": results}))
