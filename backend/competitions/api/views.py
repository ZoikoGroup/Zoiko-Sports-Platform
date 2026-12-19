"""HTTP endpoints of the competitions module (resource endpoints, P5.6).

The organization a competition belongs to always comes from the verified workspace
context, never from the request body.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from organizations.selectors import acting_organization, active_venues, organization_by_public_id
from platform_core.authorization import RequirePermission, deny
from platform_core.errors import ApiError
from platform_core.filtering import parse_query_params
from platform_core.idempotency import idempotent
from platform_core.openapi import IDEMPOTENCY_KEY_PARAMETER, error_responses
from platform_core.pagination import CursorPage
from platform_core.workspace import HasWorkspaceContext, require_workspace_context

from .. import policies, selectors, services
from .serializers import (
    CompetitionFilters,
    CompetitionInputSerializer,
    CompetitionSerializer,
    EventFilters,
    EventInputSerializer,
    EventSerializer,
    VenueFilters,
    VenueOptionSerializer,
)

CanView = RequirePermission(policies.VIEW)
CanCreate = RequirePermission(policies.CREATE)
CanCreateEvent = RequirePermission(policies.CREATE_EVENT)


class CompetitionListCreateView(APIView):
    # Listing needs competition.view; creating needs competition.create (see get_permissions).
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    def get_permissions(self) -> Sequence[Any]:
        if self.request.method == "POST":
            return [IsAuthenticated(), HasWorkspaceContext(), CanCreate()]
        return super().get_permissions()

    @extend_schema(
        tags=["competitions"],
        summary="Your organization's competitions",
        description=(
            "The competitions the acting organization owns, newest first, in cursor pages, each with its "
            "event count and first and last event start. Filters: `q` (name), `sport`, `status`, `region` "
            "(has an event there). Needs an organization workspace whose role grants `competition.view`; "
            "other organizations' competitions are never included."
        ),
        parameters=[CompetitionFilters],
        responses={200: CompetitionSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        context = require_workspace_context(request)
        filters = parse_query_params(request, CompetitionFilters)
        paginator = self.pagination_class(ordering=("-created_at", "-id"))
        page = paginator.paginate_queryset(selectors.visible_competitions(context, **filters), request, view=self)
        return paginator.get_paginated_response(CompetitionSerializer(page, many=True).data)

    @extend_schema(
        tags=["competitions"],
        summary="Create a competition",
        description=(
            "Creates a competition owned by the acting organizer organization (taken from the workspace, "
            "never the body). Needs `competition.create`. Audited; publishes `competition.created`. Send a "
            "new Idempotency-Key per submission: a retry with the same key returns the same competition."
        ),
        request=CompetitionInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: CompetitionSerializer, **error_responses(400, 401, 403, 409, 422)},
    )
    @idempotent("competition.create")
    def post(self, request: Request) -> Response:
        context = require_workspace_context(request)
        organization = acting_organization(context)
        if organization is None:
            deny(visible=True)
        serializer = CompetitionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        competition = services.create_competition(
            organization=organization,
            name=serializer.validated_data["name"],
            sport=serializer.validated_data["sport"],
            actor=request.user,
        )
        # Read back through the selector so the response has the same shape as the list.
        created = selectors.visible_competition(context, competition.public_id)
        return Response(CompetitionSerializer(created).data, status=status.HTTP_201_CREATED)


class CompetitionDetailView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]

    @extend_schema(
        tags=["competitions"],
        summary="One of your organization's competitions",
        description=(
            "One competition of the acting organization, with its event count and first and last event "
            "start. Needs `competition.view`; another organization's competition answers 404."
        ),
        responses={200: CompetitionSerializer, **error_responses(401, 403, 404)},
    )
    def get(self, request: Request, competition_id: UUID) -> Response:
        competition = selectors.visible_competition(require_workspace_context(request), competition_id)
        if competition is None:
            deny(visible=False)
        return Response(CompetitionSerializer(competition).data)


class CompetitionEventListCreateView(APIView):
    # Listing needs competition.view; scheduling needs event.create (see get_permissions).
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    def get_permissions(self) -> Sequence[Any]:
        if self.request.method == "POST":
            return [IsAuthenticated(), HasWorkspaceContext(), CanCreateEvent()]
        return super().get_permissions()

    @extend_schema(
        tags=["competitions"],
        summary="A competition's events",
        description=(
            "The events of one of the acting organization's competitions, soonest first, in cursor pages. "
            "Needs `competition.view`; another organization's competition answers 404."
        ),
        responses={200: EventSerializer(many=True), **error_responses(400, 401, 403, 404)},
    )
    def get(self, request: Request, competition_id: UUID) -> Response:
        context = require_workspace_context(request)
        competition = selectors.visible_competition(context, competition_id)
        if competition is None:
            deny(visible=False)
        paginator = self.pagination_class(ordering=("starts_at", "id"))
        page = paginator.paginate_queryset(selectors.competition_events(competition), request, view=self)
        return paginator.get_paginated_response(EventSerializer(page, many=True).data)

    @extend_schema(
        tags=["competitions"],
        summary="Schedule an event",
        description=(
            "Schedules an event of one of the acting organization's competitions at a venue organization. "
            "Needs `event.create`; another organization's competition answers 404; a completed or cancelled "
            "competition answers 409 competition_closed. The country is an ISO 3166-1 code of the reference "
            "data and sets the event's region. The start is an instant with its UTC offset, plus the event's "
            "IANA time zone. Audited; publishes `event.scheduled`. Send a new Idempotency-Key per submission."
        ),
        request=EventInputSerializer,
        parameters=[IDEMPOTENCY_KEY_PARAMETER],
        responses={201: EventSerializer, **error_responses(400, 401, 403, 404, 409, 422)},
    )
    @idempotent("event.create")
    def post(self, request: Request, competition_id: UUID) -> Response:
        context = require_workspace_context(request)
        competition = selectors.visible_competition(context, competition_id)
        if competition is None:
            deny(visible=False)
        serializer = EventInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        venue = organization_by_public_id(data["venue_id"])
        if venue is None:
            raise ApiError(
                "validation_error",
                "Choose an active venue organization.",
                fields={"venue_id": ["Choose an active venue organization."]},
            )
        event = services.schedule_event(
            competition=competition,
            name=data["name"],
            venue=venue,
            city=data["city"],
            country=data["country"],
            time_zone=data["time_zone"],
            starts_at=data["starts_at"],
            actor=request.user,
        )
        return Response(EventSerializer(event).data, status=status.HTTP_201_CREATED)


class EventListView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanView]
    pagination_class = CursorPage

    @extend_schema(
        tags=["competitions"],
        summary="Your organization's events by local date",
        description=(
            "The events of all the acting organization's competitions whose start, in the event's own time "
            "zone, falls between `from` and `to` (both included, at most 92 days), soonest first, in cursor "
            "pages. Optional filters: `competition`, `region`, `status`. Needs `competition.view`."
        ),
        parameters=[EventFilters],
        responses={200: EventSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, EventFilters)
        events = selectors.organizer_events(
            require_workspace_context(request),
            date_from=filters["from"],
            date_to=filters["to"],
            competition_id=filters.get("competition"),
            region=filters.get("region", ""),
            status=filters.get("status", ""),
        )
        paginator = self.pagination_class(ordering=("starts_at", "id"))
        page = paginator.paginate_queryset(events, request, view=self)
        return paginator.get_paginated_response(EventSerializer(page, many=True).data)


class VenueOptionsView(APIView):
    permission_classes = [IsAuthenticated, HasWorkspaceContext, CanCreateEvent]
    pagination_class = CursorPage

    @extend_schema(
        tags=["competitions"],
        summary="Venues an event can be scheduled at",
        description=(
            "Active venue organizations, by name, in cursor pages; `q` searches the name. These are the "
            "`venue_id` choices for scheduling an event. Needs `event.create`. Until company decision C01, "
            "any active venue organization may host (D-047)."
        ),
        parameters=[VenueFilters],
        responses={200: VenueOptionSerializer(many=True), **error_responses(400, 401, 403)},
    )
    def get(self, request: Request) -> Response:
        filters = parse_query_params(request, VenueFilters)
        paginator = self.pagination_class(ordering=("name", "id"))
        page = paginator.paginate_queryset(active_venues(filters.get("q", "")), request, view=self)
        return paginator.get_paginated_response(VenueOptionSerializer(page, many=True).data)
